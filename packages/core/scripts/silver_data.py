"""Silver NER labels: open-licence German texts labelled by an LLM, converted for ner_train.py --public.

    python packages/core/scripts/silver_data.py build --texts <texts.jsonl> --labels <dir with labels_*.jsonl>

Texts: 1,000 snippets from German Commons (coral-nlp/german-commons): 400 EU procurement notices
(TEDEUTenders, CC BY 4.0) and 600 Wikinews articles (CC BY 2.5), fetched with ``silver/fetch.py``.
Labels: Claude Haiku subagents (Claude Code, 26.11.2026), 40 texts each, following ``silver/GUIDE.md`` (PER, ORG, PUB, LOC, ADDR);
the model returns strings, not offsets. Every occurrence of a string is labelled, longer strings first, only
at word boundaries; strings not found in the text are dropped.

Output: datasets/public/silver/{train,test}.jsonl.gz in the public_pii.py format; every tenth document (by text
hash) is held out as test split, which measures agreement with the silver labels, not the truth. PUB becomes
public_body and ADDR address, so both stay out of the NER loss as in the other sources.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

LABELS = {"PER": "person", "ORG": "organization", "LOC": "location", "PUB": "public_body", "ADDR": "address"}


def spans(text: str, ents: list[dict]) -> list[dict]:
    out: list[dict] = []
    for e in sorted(ents, key=lambda e: -len(e["text"])):
        s, label = e["text"], LABELS.get(e["label"])
        if not s.strip() or not label:
            continue
        i = text.find(s)
        while i >= 0:
            j = i + len(s)
            boundary = (i == 0 or not text[i - 1].isalnum()) and (j == len(text) or not text[j].isalnum())
            if boundary and not any(i < o["end"] and o["start"] < j for o in out):
                out.append({"start": i, "end": j, "label": label})
            i = text.find(s, i + 1)
    return sorted(out, key=lambda o: o["start"])


def build(texts: Path, labels: Path, data: Path) -> None:
    docs = {d["id"]: d for d in map(json.loads, texts.read_text(encoding="utf-8").splitlines())}
    out: dict[str, list[dict]] = {"train": [], "test": []}
    for path in sorted(labels.glob("labels_*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            text = docs[r["id"]]["text"]
            split = "test" if int(hashlib.sha1(text.encode()).hexdigest(), 16) % 10 == 0 else "train"
            out[split].append({"id": r["id"], "text": text, "entities": spans(text, r["entities"])})
    for split, rows in out.items():
        path = data / "silver" / f"{split}.jsonl.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
            gz.write("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in rows).encode("utf-8"))
        print(f"{path}: {len(rows)} docs, {sum(len(d['entities']) for d in rows)} spans")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--texts", type=Path, required=True)
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=Path("datasets/public"))
    a = ap.parse_args()
    build(a.texts, a.labels, a.data)


if __name__ == "__main__":
    main()
