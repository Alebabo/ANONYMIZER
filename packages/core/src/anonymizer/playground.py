"""Playground: upload a CSV, query it, and see exactly what an AI client would receive.

A dataset is a CSV file stored in SQLite (``ANONYMIZER_PLAYGROUND_DB``, default ``data/playground.db``),
scoped to one organization. Queries run the structured-result protection (:class:`~anonymizer.result_filter.ResultFilter`):
rows are sent as a JSON array, column names act as field hints (``vorname``, ``email``, ``iban`` ...),
and values learned from hinted columns are also found in free-text columns.

* ``query(..., include_original=True)`` is for the dashboard only: it returns each row before and after
  protection, so a person can compare. The API exposes it to dashboard sessions, never to API keys.
* The MCP tools only ever get the protected rows.
* Every query writes a trace (route ``/v1/playground``; resource = dataset id) and an audit entry.
  With content traces on, the trace keeps the original and the protected value of every changed cell.

Playground data is meant for test data. The stored CSV is personal data in clear text if you upload
real data; delete datasets when done.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import mcp_types as types

from anonymizer.accounts import Principal
from anonymizer.result_filter import DEFAULT_FIELD_HINTS, KnownValues, ResultFilter
from anonymizer.tracing import Trace, TraceStep, TraceStore
from anonymizer.vault import InMemoryVault, VaultKey

MAX_BYTES = 100 * 1024 * 1024  # a full chatbot sessions export (one row per message) is about 100 MB
MAX_ROWS = 2_000_000
MAX_COLUMNS = 100
MAX_LIMIT = 100
# Part of the stored dashboard views' key: bump it when detection or filtering changes, so pages anonymized
# by an older version are computed again instead of shown from the store.
EXPORT_CHUNK = 200      # rows read from the store per step
EXPORT_CHUNK_CHARS = 200_000  # JSON characters per filter call (the filter withholds results above 500k)
_CACHE_REV = 4
_SEP = "\x1f"

csv.field_size_limit(MAX_BYTES)  # chat messages with widget JSON exceed the default 128 KB per field


def _search_text(row: dict[str, str], columns: list[str]) -> str:
    """Lower-cased values joined by a separator a query cannot contain: lets SQLite filter rows."""
    return _SEP.join((row.get(c) or "").lower() for c in columns)


class PlaygroundError(RuntimeError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class PlaygroundStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        if self.path != ":memory:":  # faster bulk inserts, readers do not block the writer
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, columns TEXT NOT NULL,
                rows INTEGER NOT NULL, created_at REAL NOT NULL, created_by TEXT);
            CREATE TABLE IF NOT EXISTS query_cache (
                dataset_id TEXT NOT NULL, key TEXT NOT NULL, result TEXT NOT NULL, created_at REAL NOT NULL,
                PRIMARY KEY (dataset_id, key));
            CREATE TABLE IF NOT EXISTS dataset_rows (
                dataset_id TEXT NOT NULL, idx INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY (dataset_id, idx));
        """)
        if "hidden" not in {r[1] for r in self._db.execute("PRAGMA table_info(datasets)")}:
            self._db.execute("ALTER TABLE datasets ADD COLUMN hidden TEXT NOT NULL DEFAULT '[]'")
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(dataset_rows)")}
        if "search" not in cols:  # stores from before text search ran in SQLite
            self._db.execute("ALTER TABLE dataset_rows ADD COLUMN search TEXT")
            for ds_id, columns in self._db.execute("SELECT id, columns FROM datasets").fetchall():
                cs = json.loads(columns)
                rows = self._db.execute("SELECT idx, data FROM dataset_rows WHERE dataset_id = ?", (ds_id,)).fetchall()
                self._db.executemany("UPDATE dataset_rows SET search = ? WHERE dataset_id = ? AND idx = ?",
                                     [(_search_text(json.loads(d), cs), ds_id, i) for i, d in rows])
        self._db.commit()

    def add(self, org_id: str, name: str, columns: list[str], rows: list[dict[str, str]], created_by: str) -> dict:
        ds = {"id": f"ds_{uuid.uuid4().hex[:10]}", "org_id": org_id, "name": name, "columns": columns,
              "rows": len(rows), "created_at": time.time(), "created_by": created_by, "hidden": []}
        with self._lock:
            self._db.execute("INSERT INTO datasets (id, org_id, name, columns, rows, created_at, created_by, hidden) "
                             "VALUES (?,?,?,?,?,?,?,'[]')",
                             (ds["id"], org_id, name, json.dumps(columns), len(rows), ds["created_at"], created_by))
            self._db.executemany("INSERT INTO dataset_rows (dataset_id, idx, data, search) VALUES (?,?,?,?)",
                                 ((ds["id"], i, json.dumps(r, ensure_ascii=False), _search_text(r, columns))
                                  for i, r in enumerate(rows)))
            self._db.commit()
        return ds

    def list(self, org_id: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, org_id, name, columns, rows, created_at, created_by, hidden FROM datasets "
                                    "WHERE org_id = ? ORDER BY created_at DESC", (org_id,)).fetchall()
        return [self._head(r) for r in rows]

    def get(self, org_id: str, dataset_id: str) -> dict | None:
        with self._lock:
            r = self._db.execute("SELECT id, org_id, name, columns, rows, created_at, created_by, hidden FROM datasets "
                                 "WHERE org_id = ? AND id = ?", (org_id, dataset_id)).fetchone()
        return self._head(r) if r else None

    def set_hidden(self, org_id: str, dataset_id: str, hidden: list[str]) -> bool:
        with self._lock:
            n = self._db.execute("UPDATE datasets SET hidden = ? WHERE org_id = ? AND id = ?",
                                 (json.dumps(hidden), org_id, dataset_id)).rowcount
            if n:
                self._db.execute("DELETE FROM query_cache WHERE dataset_id = ?", (dataset_id,))
            self._db.commit()
        return bool(n)

    def rows(self, dataset_id: str) -> list[tuple[int, dict[str, str]]]:
        with self._lock:
            rows = self._db.execute("SELECT idx, data FROM dataset_rows WHERE dataset_id = ? ORDER BY idx",
                                    (dataset_id,)).fetchall()
        return [(i, json.loads(d)) for i, d in rows]

    def search(self, dataset_id: str, needle: str, columns: list[str] | None,
               offset: int, limit: int) -> tuple[int, list[dict[str, str]]]:
        """(number of matching rows, one page of them). ``needle`` is lower-case; empty matches all rows.
        Filtering, counting and paging run in SQLite, so a 100 MB dataset is never loaded as a whole.
        With ``columns`` (a subset) SQLite pre-filters on all columns and Python checks the subset."""
        needle = needle.replace(_SEP, "")
        where, args = "dataset_id = ?", [dataset_id]
        if needle:
            where += " AND instr(search, ?) > 0"
            args.append(needle)
        with self._lock:
            if not needle and columns is None:
                # rows are numbered 0..n-1: count from the dataset header and page by index (no scan, no OFFSET)
                row = self._db.execute("SELECT rows FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
                page = self._db.execute("SELECT data FROM dataset_rows WHERE dataset_id = ? AND idx >= ? "
                                        "ORDER BY idx LIMIT ?", (dataset_id, offset, limit)).fetchall()
                return (row[0] if row else 0), [json.loads(d) for (d,) in page]
            if not needle or columns is None:
                total = self._db.execute(f"SELECT COUNT(*) FROM dataset_rows WHERE {where}", args).fetchone()[0]
                page = self._db.execute(f"SELECT data FROM dataset_rows WHERE {where} ORDER BY idx LIMIT ? OFFSET ?",
                                        [*args, limit, offset]).fetchall()
                return total, [json.loads(d) for (d,) in page]
            total, out = 0, []
            for (d,) in self._db.execute(f"SELECT data FROM dataset_rows WHERE {where} ORDER BY idx", args):
                r = json.loads(d)
                if any(needle in (r.get(c) or "").lower() for c in columns):
                    if offset <= total < offset + limit:
                        out.append(r)
                    total += 1
            return total, out

    def scan(self, dataset_id: str, needle: str, columns: list[str], after: int,
             limit: int) -> list[tuple[int, dict[str, str]]]:
        """Up to ``limit`` matching rows with ``idx > after``, in upload order (for exports page by page).
        Like ``search``: SQLite pre-filters on all columns, Python checks ``columns``."""
        needle = needle.replace(_SEP, "")
        where, args = "dataset_id = ? AND idx > ?", [dataset_id, after]
        if needle:
            where += " AND instr(search, ?) > 0"
            args.append(needle)
        out: list[tuple[int, dict[str, str]]] = []
        while len(out) < limit:
            with self._lock:
                batch = self._db.execute(f"SELECT idx, data FROM dataset_rows WHERE {where} ORDER BY idx LIMIT ?",
                                         [*args, limit]).fetchall()
            if not batch:
                break
            for i, d in batch:
                r = json.loads(d)
                if not needle or any(needle in (r.get(c) or "").lower() for c in columns):
                    out.append((i, r))
            args[1] = batch[-1][0]
            if not needle:
                break
        return out[:limit]

    def count(self, dataset_id: str, needle: str, columns: list[str]) -> int:
        if not needle:
            with self._lock:
                row = self._db.execute("SELECT rows FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
            return row[0] if row else 0
        return self.search(dataset_id, needle, columns, 0, 1)[0]

    def delete(self, org_id: str, dataset_id: str) -> bool:
        with self._lock:
            n = self._db.execute("DELETE FROM datasets WHERE org_id = ? AND id = ?", (org_id, dataset_id)).rowcount
            if n:
                self._db.execute("DELETE FROM dataset_rows WHERE dataset_id = ?", (dataset_id,))
                self._db.execute("DELETE FROM query_cache WHERE dataset_id = ?", (dataset_id,))
            self._db.commit()
        return bool(n)

    def cached(self, dataset_id: str, key: str) -> dict | None:
        """A stored dashboard result: shown again without running detection."""
        with self._lock:
            r = self._db.execute("SELECT result FROM query_cache WHERE dataset_id = ? AND key = ?",
                                 (dataset_id, key)).fetchone()
        return json.loads(r[0]) if r else None

    def cache(self, dataset_id: str, key: str, result: dict) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO query_cache VALUES (?,?,?,?)",
                             (dataset_id, key, json.dumps(result, ensure_ascii=False), time.time()))
            self._db.commit()

    @staticmethod
    def _head(r) -> dict:
        return {"id": r[0], "name": r[2], "columns": json.loads(r[3]), "rows": r[4], "created_at": r[5],
                "created_by": r[6], "hidden": json.loads(r[7] or "[]")}


def parse_csv(data: bytes | str) -> tuple[list[str], list[dict[str, str]]]:
    """CSV with a header row; delimiter , ; or tab is detected. UTF-8 (with or without BOM) or cp1252."""
    if isinstance(data, bytes):
        if len(data) > MAX_BYTES:
            raise PlaygroundError(f"file larger than {MAX_BYTES // (1024 * 1024)} MB", 413)
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    else:
        text = data
    if not text.strip():
        raise PlaygroundError("empty file")
    sample = text[:20_000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if not header:
        raise PlaygroundError("no header row")
    columns, seen = [], set()
    for i, h in enumerate(header[:MAX_COLUMNS]):
        name = (h or "").strip() or f"column_{i + 1}"
        while name in seen:
            name += "_"
        seen.add(name)
        columns.append(name)
    rows = []
    for rec in reader:
        if not any((c or "").strip() for c in rec):
            continue
        if len(rows) >= MAX_ROWS:
            raise PlaygroundError(f"more than {MAX_ROWS} rows", 413)
        rows.append({c: (rec[i] if i < len(rec) else "") for i, c in enumerate(columns)})
    if not rows:
        raise PlaygroundError("no data rows")
    return columns, rows


class PlaygroundService:
    def __init__(self, store: PlaygroundStore, pipeline_factory: Callable[[Any], Any], policy: str,
                 traces: TraceStore | None = None, audit=None, destination: str = "external",
                 export_dir: str | Path | None = None) -> None:
        self.store = store
        # Finished exports live here until replaced, cancelled or their upload is deleted; leftovers from an
        # earlier run are removed (the job list is in memory only).
        self.export_dir = Path(export_dir) if export_dir else Path(tempfile.mkdtemp(prefix="anonymizer-exports-"))
        if self.export_dir.exists():
            for old in self.export_dir.glob("*.csv"):
                old.unlink(missing_ok=True)
        self._exports: dict[str, _Export] = {}
        self._exports_lock = threading.Lock()
        self.pipeline_factory = pipeline_factory
        self.policy = policy
        self.traces = traces
        self.audit = audit
        self.destination = destination

    # -- datasets ------------------------------------------------------------------------------
    def upload(self, principal: Principal, name: str, data: bytes | str) -> dict:
        columns, rows = parse_csv(data)
        name = (name or "dataset.csv").strip()[:120]
        ds = self.store.add(principal.org_id, name, columns, rows, principal.label)
        self._audit(principal, "create", ds["id"], {"name": name, "rows": len(rows), "columns": columns})
        ds.pop("org_id", None)
        try:  # warm the default dashboard view (first 20 rows) so the first click is instant
            self.query(principal, ds["id"], None, None, 20, 0, include_original=True, client="dashboard")
        except Exception:  # noqa: BLE001 - the upload itself succeeded; the view is computed on first open instead
            pass
        return ds

    def list(self, principal: Principal) -> list[dict]:
        """Hidden columns are left out of ``columns``; dashboard sessions also get ``all_columns`` and ``hidden``."""
        out = []
        for ds in self.store.list(principal.org_id):
            head = {**ds, "columns": _visible(ds)}
            if principal.kind == "session":
                head["all_columns"] = ds["columns"]
            else:
                head.pop("hidden", None)
            out.append(head)
        return out

    def set_hidden(self, principal: Principal, dataset_id: str, hidden: list[str]) -> dict:
        """Hide columns: they stay stored but are never searched, shown or sent (dashboard and MCP)."""
        ds = self.store.get(principal.org_id, dataset_id)
        if ds is None:
            raise PlaygroundError("dataset not found", 404)
        unknown = sorted(set(hidden) - set(ds["columns"]))
        if unknown:
            raise PlaygroundError(f"unknown column(s): {', '.join(unknown)}")
        hidden = [c for c in ds["columns"] if c in set(hidden)]  # upload order, no duplicates
        if len(hidden) == len(ds["columns"]):
            raise PlaygroundError("at least one column must stay visible")
        self.store.set_hidden(principal.org_id, dataset_id, hidden)
        self._audit(principal, "update", dataset_id, {"hidden_columns": hidden})
        return {"id": dataset_id, "columns": [c for c in ds["columns"] if c not in hidden], "hidden": hidden}

    def delete(self, principal: Principal, dataset_id: str) -> None:
        if not self.store.delete(principal.org_id, dataset_id):
            raise PlaygroundError("dataset not found", 404)
        self._drop_export(dataset_id)
        self._audit(principal, "delete", dataset_id, None)

    # -- export (the whole protected upload as CSV) --------------------------------------------
    def start_export(self, principal: Principal, dataset_id: str, query: str | None = None) -> dict:
        """Protect every matching row (visible columns) in the background and write it as CSV. One vault for
        the whole file, so the same value gets the same placeholder in every row. One export per dataset
        (a new one replaces the old file) and one running at a time, so the dashboard stays responsive."""
        ds = self.store.get(principal.org_id, dataset_id)
        if ds is None:
            raise PlaygroundError("dataset not found", 404)
        with self._exports_lock:
            running = [e for e in self._exports.values() if e.state == "running"]
            if running:
                same = running[0].dataset_id == dataset_id
                raise PlaygroundError("an export of this upload is already running" if same else
                                      "another export is running; wait for it or cancel it first", 409)
            self._drop_export(dataset_id, locked=True)
            cols = _visible(ds)
            needle = (query or "").strip().lower()
            job = _Export(org_id=principal.org_id, dataset_id=dataset_id, name=ds["name"], query=needle,
                          columns=cols, path=self.export_dir / f"{dataset_id}-{uuid.uuid4().hex[:8]}.csv",
                          total=self.store.count(dataset_id, needle, cols))
            self._exports[dataset_id] = job
        self._audit(principal, "export", dataset_id, {"query": bool(needle), "rows": job.total, "columns": cols})
        threading.Thread(target=self._run_export, args=(principal, job), daemon=True,
                         name=f"playground-export-{dataset_id}").start()
        return job.status()

    def export_status(self, principal: Principal, dataset_id: str) -> dict | None:
        job = self._exports.get(dataset_id)
        return job.status() if job and job.org_id == principal.org_id else None

    def cancel_export(self, principal: Principal, dataset_id: str) -> None:
        job = self._exports.get(dataset_id)
        if not job or job.org_id != principal.org_id:
            raise PlaygroundError("no export for this upload", 404)
        if job.state == "running":
            job.cancel = True  # the worker stops after the current chunk and removes the file
        else:
            self._drop_export(dataset_id)

    def export_file(self, principal: Principal, dataset_id: str) -> tuple[Path, str]:
        job = self._exports.get(dataset_id)
        if not job or job.org_id != principal.org_id or job.state != "done" or not job.path.exists():
            raise PlaygroundError("no finished export for this upload", 404)
        stem = job.name[:-4] if job.name.lower().endswith(".csv") else job.name
        return job.path, f"{stem}-anonymized.csv"

    def _drop_export(self, dataset_id: str, locked: bool = False) -> None:
        if not locked:
            with self._exports_lock:
                return self._drop_export(dataset_id, locked=True)
        job = self._exports.get(dataset_id)
        if job is None:
            return
        if job.state == "running":
            job.cancel = True
            return  # the worker removes its own file
        self._exports.pop(dataset_id, None)
        job.path.unlink(missing_ok=True)

    def _run_export(self, principal: Principal, job: _Export) -> None:
        t0 = time.perf_counter()
        pipeline = self.pipeline_factory(InMemoryVault(VaultKey.generate()))
        filt = ResultFilter(pipeline, self.destination, f"{principal.org_id}\x1fplayground:{job.dataset_id}",
                            observe=False, hints=DEFAULT_FIELD_HINTS, known=KnownValues())
        values = changed = withheld = 0
        entities: dict[str, int] = {}
        try:
            self.export_dir.mkdir(parents=True, exist_ok=True)
            # utf-8-sig and ";" like the chatbot sessions export, so Excel opens it directly.
            with job.path.open("w", encoding="utf-8-sig", newline="") as f:
                out = csv.writer(f, delimiter=";")
                out.writerow(job.columns)
                after = -1
                while not job.cancel:
                    page = self.store.scan(job.dataset_id, job.query, job.columns, after, EXPORT_CHUNK)
                    if not page:
                        break
                    after = page[-1][0]
                    # Chunks stay well below the filter's size limit; a single huge row is protected alone.
                    for chunk in _chunks([{c: r.get(c, "") for c in job.columns} for _, r in page]):
                        raw = types.CallToolResult(content=[types.TextContent(
                            type="text", text=json.dumps(chunk, ensure_ascii=False))])
                        result, report = filt.apply(raw)
                        values += report.values
                        changed += report.changed
                        withheld += report.withheld
                        for part in report.parts:
                            for c in part.content:
                                for rep in c.replacements:
                                    entities[rep.type] = entities.get(rep.type, 0) + 1
                        text = result.content[0].text if result.content and isinstance(
                            result.content[0], types.TextContent) else ""
                        try:
                            protected = json.loads(text)
                        except ValueError:
                            protected = None
                        if not isinstance(protected, list) or len(protected) != len(chunk):
                            protected = [{c: "[WITHHELD]" for c in job.columns} for _ in chunk]
                        for row in protected:
                            out.writerow([_cell(row.get(c)) if isinstance(row, dict) else "[WITHHELD]"
                                          for c in job.columns])
                        job.done += len(chunk)
            if job.cancel:
                job.state = "cancelled"
                job.path.unlink(missing_ok=True)
                with self._exports_lock:
                    if self._exports.get(job.dataset_id) is job:
                        self._exports.pop(job.dataset_id, None)
            else:
                job.size = job.path.stat().st_size
                job.state = "done"
        except Exception as exc:  # noqa: BLE001 - reported to the dashboard; the file is incomplete
            job.state, job.error = "error", f"{type(exc).__name__}: {exc}"[:300]
            job.path.unlink(missing_ok=True)
        job.finished_at = time.time()
        latency = round((time.perf_counter() - t0) * 1000, 1)
        if self.traces is not None:
            trace = Trace(
                route="/v1/playground",
                provider="playground", model=job.name, mode="enforce", latency_ms=latency,
                entity_counts=entities, upstream="playground", tool="export", resource=job.dataset_id,
                client="dashboard", actor=principal.label,
                steps=[TraceStep(name="Export", detail=f"{job.done} of {job.total} row(s) · {len(job.columns)} column(s)"
                                                       f"{' for ' + repr(job.query) if job.query else ''} · {job.state}",
                                 status="ok" if job.state == "done" else "warning"),
                       TraceStep(name="Privacy detection", detail=f"{values} values analysed · {changed} changed"),
                       TraceStep(name="Policy evaluation", detail=f"{self.policy} · {withheld} value(s) withheld",
                                 status="blocked" if withheld else "ok")])
            try:
                self.traces.add(trace, principal.org_id)
            except Exception:  # noqa: BLE001 - the export itself is done
                pass

    # -- query ---------------------------------------------------------------------------------
    def query(self, principal: Principal, dataset_id: str, query: str | None = None,
              columns: list[str] | None = None, limit: int = 20, offset: int = 0,
              include_original: bool = False, client: str = "api") -> dict[str, Any]:
        """Filter rows (case-insensitive substring over all or the given columns), protect them as one JSON
        result and return what the client receives. Protection is the structured-result filter (ResultFilter)."""
        t0 = time.perf_counter()
        ds = self.store.get(principal.org_id, dataset_id)
        if ds is None:
            raise PlaygroundError("dataset not found; list datasets first", 404)
        visible = _visible(ds)
        cols = [c for c in (columns or visible) if c in visible] or visible
        limit = max(1, min(int(limit), MAX_LIMIT))
        offset = max(0, int(offset))
        needle = (query or "").strip().lower()
        # Dashboard views are stored: once an upload page was anonymized it is shown again from the store.
        # The key covers everything that changes the result (query, columns, page, policy).
        cache_key = (json.dumps([_CACHE_REV, needle, cols, limit, offset, self.policy, self.destination])
                     if include_original and client == "dashboard" else None)
        if cache_key and (hit := self.store.cached(dataset_id, cache_key)) is not None:
            return hit
        n_matched, page = self.store.search(dataset_id, needle, None if cols == ds["columns"] else cols,
                                            offset, limit)
        originals = [{c: r.get(c, "") for c in cols} for r in page]

        pipeline = self.pipeline_factory(InMemoryVault(VaultKey.generate()))
        filt = ResultFilter(pipeline, self.destination, f"{principal.org_id}\x1fplayground:{dataset_id}",
                            observe=False, hints=DEFAULT_FIELD_HINTS, known=KnownValues())
        raw = types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(originals, ensure_ascii=False))])
        result, report = filt.apply(raw)
        sent_text = result.content[0].text if result.content and isinstance(result.content[0], types.TextContent) else "[]"
        try:
            protected = json.loads(sent_text)
        except ValueError:  # whole result withheld (too large): keep the notice
            protected = None

        latency = round((time.perf_counter() - t0) * 1000, 1)
        trace = report.trace(upstream="playground", tool="query_dataset" if client == "mcp" else "dashboard",
                             mode="enforce", provider="playground", model=ds["name"], latency_ms=latency)
        trace.route = "/v1/playground"
        trace.resource = dataset_id
        trace.client, trace.actor = client, principal.label
        trace.steps = [
            TraceStep(name="Tool call", detail=f"playground · {client} · {ds['name']}"),
            TraceStep(name="Query", detail=f"{n_matched} matching row(s) of {ds['rows']}"
                                           f"{' for ' + repr(query) if needle else ''} · returned {len(page)}"),
            TraceStep(name="Privacy detection", detail=f"{report.values} values analysed · {report.changed} changed · "
                                                       f"{report.hinted} by column name · {report.learned} known value(s)",
                      status="warning" if report.warnings else "ok"),
            TraceStep(name="Policy evaluation", detail=f"{self.policy} · {report.withheld} value(s) withheld",
                      status="blocked" if report.withheld else "ok"),
        ]
        if self.traces is not None:
            self.traces.add(trace, principal.org_id)
        self._audit(principal, "query", dataset_id, {"query": bool(needle), "rows": len(page), "client": client})

        out: dict[str, Any] = {
            "dataset": {k: ds[k] for k in ("id", "name", "rows")},
            "columns": cols, "matched": n_matched, "offset": offset, "limit": limit,
            "rows": protected if protected is not None else sent_text,
            "trace_id": trace.id,
        }
        if include_original:
            out["original"] = originals
            out["sent"] = sent_text
            out["replacements"] = _replacements(report)
            out["entities"] = dict(trace.entity_counts)
            out["withheld"] = report.withheld
        if cache_key:
            self.store.cache(dataset_id, cache_key, out)
        return out

    def _audit(self, principal: Principal, action: str, dataset_id: str, after: Any) -> None:
        if self.audit is not None:
            self.audit.record(principal.org_id, action, "playground_dataset", dataset_id, principal, after=after)


def _visible(ds: dict) -> list[str]:
    hidden = set(ds.get("hidden") or [])
    return [c for c in ds["columns"] if c not in hidden]


def _replacements(report) -> list[dict[str, Any]]:
    """Original value -> placeholder per changed value, from the per-value traces of the filter."""
    seen, out = set(), []
    for part in report.parts:
        for c in part.content:
            for r in c.replacements:
                key = (r.type, r.original, r.replacement)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"type": r.type, "original": r.original, "replacement": r.replacement,
                            "field": c.label, "method": r.method})
    return out


@dataclass
class _Export:
    org_id: str
    dataset_id: str
    name: str
    query: str
    columns: list[str]
    path: Path
    total: int
    done: int = 0
    state: str = "running"  # running | done | error | cancelled
    error: str | None = None
    size: int | None = None
    cancel: bool = False
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def status(self) -> dict[str, Any]:
        return {"dataset_id": self.dataset_id, "state": self.state, "done": self.done, "total": self.total,
                "query": self.query, "columns": self.columns, "error": self.error, "size": self.size,
                "started_at": self.started_at, "finished_at": self.finished_at}


def _chunks(rows: list[dict[str, str]]):
    """Rows in groups that stay below EXPORT_CHUNK_CHARS as JSON (at least one row per group)."""
    group: list[dict[str, str]] = []
    size = 0
    for r in rows:
        n = len(json.dumps(r, ensure_ascii=False)) + 1
        if group and size + n > EXPORT_CHUNK_CHARS:
            yield group
            group, size = [], 0
        group.append(r)
        size += n
    if group:
        yield group


def _cell(v: Any) -> str:
    return "" if v is None else v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
