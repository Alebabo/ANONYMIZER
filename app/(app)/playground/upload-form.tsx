"use client";
import { useEffect, useRef, useState, useTransition } from "react";
import { Columns3, Download, Upload } from "lucide-react";
import { cancelExport, deleteDataset, exportStatus, setHiddenColumns, startExport, uploadDataset, type ExportStatus } from "@/app/actions";
import { ActionForm, InlineAction, Submit } from "@/components/forms";
import { Button } from "@/components/ui/button";

// Must match the API limit (playground.MAX_BYTES). Checked in the browser so an oversized file
// never reaches the server action, whose body limit would otherwise answer with a 500.
const MAX_BYTES = 100 * 1024 * 1024;

function checkSize(e: React.ChangeEvent<HTMLInputElement>) {
  const input = e.currentTarget;
  const file = input.files?.[0];
  input.setCustomValidity(file && file.size > MAX_BYTES
    ? `File has ${(file.size / 1024 / 1024).toFixed(1)} MB, the playground accepts up to 100 MB. Upload a smaller export (fewer days or columns).`
    : "");
  input.reportValidity();
}

export function UploadForm() {
  return (
    <ActionForm action={uploadDataset} className="space-y-2">
      <label className="border-border-contrast hover:bg-muted/50 flex cursor-pointer flex-col items-center gap-1 rounded-md border border-dashed px-3 py-4 text-center text-xs">
        <Upload className="text-muted-foreground h-4 w-4" />
        <span>Choose a CSV file</span>
        <span className="text-muted-foreground text-2xs">Header row · , ; or tab · max 100 MB · e.g. a sessions export</span>
        <input type="file" name="file" accept=".csv,text/csv,text/plain" required onChange={checkSize}
               className="file:bg-muted mt-1 w-full text-2xs file:mr-2 file:rounded-sm file:border-0 file:px-2 file:py-1" />
      </label>
      <Submit size="sm" className="w-full" pendingText="Uploading…">Upload</Submit>
    </ActionForm>
  );
}

export function DeleteDataset({ id }: { id: string }) {
  return <InlineAction action={deleteDataset} fields={{ id }} label="Delete" variant="ghost"
                       confirm="Delete this dataset? The uploaded rows are removed from the playground store." />;
}

/**
 * Choose which columns are visible. Hidden ones are left out everywhere, including Claude's MCP queries.
 * The ticks are React state (not defaultChecked): after Apply the page re-renders with the saved columns, and
 * uncontrolled checkboxes then showed and sent a mix of old and new ticks.
 */
export function ColumnPicker({ id, columns, hidden }: { id: string; columns: string[]; hidden: string[] }) {
  const saved = hidden.join("\x1f");
  // Remount per dataset and per saved state, so the ticks always start from what the server stored.
  return <ColumnPickerForm key={`${id}\x1e${saved}`} id={id} columns={columns} hidden={hidden} />;
}

function ColumnPickerForm({ id, columns, hidden }: { id: string; columns: string[]; hidden: string[] }) {
  const [off, setOff] = useState(() => new Set(hidden));
  const [pending, start] = useTransition();
  const [error, setError] = useState("");
  const ref = useRef<HTMLDetailsElement>(null);
  const allOff = off.size >= columns.length;
  const toggle = (c: string) => setOff(prev => {
    const next = new Set(prev);
    if (next.has(c)) next.delete(c); else next.add(c);
    return next;
  });
  const apply = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (allOff) return;
    const data = new FormData();
    data.set("id", id);
    for (const c of columns) { data.append("column", c); if (!off.has(c)) data.append("show", c); }
    setError("");
    start(async () => {
      const state = await setHiddenColumns({}, data);
      if (state.error) setError(state.error);
      else if (ref.current) ref.current.open = false;
    });
  };
  return (
    <details ref={ref} className="relative">
      <summary className="border-input bg-background hover:bg-muted/50 inline-flex h-8 cursor-pointer list-none items-center gap-1.5 rounded-md border px-3 text-sm [&::-webkit-details-marker]:hidden">
        <Columns3 className="h-3.5 w-3.5" />Columns{hidden.length ? ` (${hidden.length} hidden)` : ""}
      </summary>
      <div className="bg-popover text-popover-foreground absolute right-0 z-20 mt-1 w-64 rounded-lg border p-3 shadow-md">
        <form onSubmit={apply} className="space-y-2">
          <p className="text-muted-foreground text-2xs">Unticked columns are not shown, searched or sent to Claude. The upload keeps them.</p>
          <ul className="max-h-64 space-y-1 overflow-auto">
            {columns.map(c => (
              <li key={c}>
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={!off.has(c)} onChange={() => toggle(c)} disabled={pending} />
                  <span className="truncate font-mono" title={c}>{c}</span>
                </label>
              </li>
            ))}
          </ul>
          {allOff && <p className="text-dark-red text-2xs">Keep at least one column.</p>}
          {error && <p role="alert" className="text-dark-red text-xs">{error}</p>}
          <Button type="submit" size="sm" className="w-full" disabled={allOff} loading={pending} loadingText="Saving…">Apply</Button>
        </form>
      </div>
    </details>
  );
}

const mb = (n: number) => (n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const num = (n: number) => n.toLocaleString("en-US");

function eta(s: ExportStatus) {
  const secs = Date.now() / 1000 - s.started_at;
  if (s.done < 50 || secs < 3) return "";
  const left = ((s.total - s.done) / s.done) * secs;
  return left < 60 ? " · <1 min left" : ` · ~${Math.round(left / 60)} min left`;
}

/**
 * Download of the whole upload as Claude would get it: every matching row (current search, visible columns),
 * protected in the background with one placeholder per value across the file. Polls the API while it runs.
 */
export function ExportButton({ id, query }: { id: string; query: string }) {
  const [status, setStatus] = useState<ExportStatus | null>(null);
  const [error, setError] = useState("");
  const [busy, start] = useTransition();
  const running = status?.state === "running";

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      const r = await exportStatus(id);
      if (stop) return;
      if (r.error) setError(r.error); else setStatus(r.status ?? null);
      if (r.status?.state === "running") timer = setTimeout(poll, 2000);
    };
    if (!status || running) void poll();
    return () => { stop = true; clearTimeout(timer); };
    // Deliberately keyed on "running" only: polling restarts when an export starts, not on every status update.
  }, [id, running]);

  const run = (fn: () => Promise<{ status?: ExportStatus | null; error?: string }>) => start(async () => {
    setError("");
    const r = await fn();
    if (r.error) setError(r.error); else setStatus(r.status ?? null);
  });
  const begin = () => run(() => startExport(id, query));
  const forOther = status && status.query !== query.trim().toLowerCase();

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {running ? (
        <>
          <span className="bg-muted relative h-1.5 w-28 overflow-hidden rounded-full" aria-hidden>
            <span className="bg-primary absolute inset-y-0 left-0" style={{ width: `${status.total ? (100 * status.done) / status.total : 0}%` }} />
          </span>
          <span className="text-muted-foreground tabular-nums" role="status">
            Anonymizing {num(status.done)} of {num(status.total)} rows{eta(status)}
          </span>
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => cancelExport(id))}>Cancel</Button>
        </>
      ) : status?.state === "done" ? (
        <>
          <a href={`/api/playground-export/${encodeURIComponent(id)}`} download
             className="bg-primary text-primary-foreground hover:bg-primary/90 inline-flex h-7 items-center gap-1.5 rounded-md px-2.5"
             title={`${num(status.total)} rows · ${status.columns.length} columns${status.query ? ` · search "${status.query}"` : ""}`}>
            <Download className="h-3.5 w-3.5" />Download CSV{status.size ? ` (${mb(status.size)})` : ""}
          </a>
          {forOther && <span className="text-muted-foreground">for {status.query ? `search "${status.query}"` : "all rows"}</span>}
          <Button size="sm" variant="ghost" loading={busy} onClick={begin}>Export again</Button>
        </>
      ) : (
        <Button size="sm" variant="outline" loading={busy} loadingText="Starting…" onClick={begin}
                title="Anonymize every matching row (visible columns) and download it as CSV">
          <Download className="h-3.5 w-3.5" />Export CSV
        </Button>
      )}
      {status?.state === "error" && <span className="text-dark-red">Export failed: {status.error}</span>}
      {error && <span role="alert" className="text-dark-red">{error}</span>}
    </span>
  );
}
