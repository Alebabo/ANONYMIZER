"""Synthetic training texts for the cases the rules cannot cover (red-team runs of 02.12.2026).

    python packages/core/scripts/synth_hard.py --out local/ner/synth_hard.jsonl --n 3000

Writes the feedback format that ner_train.py reads with --feedback: {"text", "spans": [{start, end, label}],
"reject": [{start, end}]}. Classes: first names without a cue ("Termin mit Svenja"), lower-case chat ("der timo hat
angerufen"), German names behind an English job title, companies without a legal form ("Wettbewerber sind Trevanto
und Quellwerk"), children with their age, small places. Every fifth text is a negative: the same frames with an
ordinary noun ("Termin mit Team") marked as "reject", so precision is trained as well.

Names come from GermEval 2014 (local/ner/public/germeval14/train.tsv) and the lists in ner_train.py. Every name that
occurs in a red-team or evaluation file (datasets/redteam, LER dev/test) is left out, so the test sets stay unseen.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ner_train import FIRST_EXTRA, LAST_EXTRA, LOCS, germeval_names, synthetic_company  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]

_FRAMES_FIRST = [
    "Termin mit {P} am Donnerstag ist bestätigt.", "Hab {P} vom Kindergarten abgeholt.", "{P} hat heute angerufen.",
    "Kannst du {P} Bescheid geben?", "Gestern war {P} wieder krank.", "Ich treffe mich morgen mit {P}.",
    "Bitte richte {P} schöne Grüße aus.", "Die Unterlagen hat {P} schon unterschrieben.", "Ist {P} noch im Büro?",
    "Laut {P} ist die Frist abgelaufen.", "Ohne {P} können wir nicht entscheiden.", "Für {P} ist das zu spät.",
]
_FRAMES_LOWER = [
    "der {p} hat angerufen wegen dem termin", "hab grad mit {p} telefoniert, alles gut", "sag {p} bitte bescheid",
    "die {p} kommt später, sie steckt im stau", "ich und {p} sind am wochenende weg", "frag mal {p} ob das passt",
    "{p} meint wir sollen klagen", "war heute bei {p} wegen der wohnung",
]
_FRAMES_EN = [
    "Please forward the draft to our paralegal {P} by Friday.", "As discussed with senior associate {P}, we agree.",
    "The witness statement of {P} was filed yesterday.", "Our client contact {P} will join the call.",
    "Counsel for the claimant, {P}, objected to the timeline.", "The managing director {P} signed the NDA.",
]
_FRAMES_ORG = [
    "Wettbewerber der Zielgesellschaft sind vor allem {O} und {O2}.", "Hauptkunde ist {O} mit 40 % des Umsatzes.",
    "Der Liefervertrag mit {O} läuft Ende 2027 aus.", "{O} hat das Angebot am Montag zurückgezogen.",
    "Die Gespräche mit {O} über eine Übernahme ruhen.", "Bitte die Cap Table nicht an {O} weiterleiten.",
]
_FRAMES_CHILD = [
    "Die Kinder {P} ({a}) und {P2} ({b}) leben bei der Mutter.", "Für {P} ({a}) wird Unterhalt geschuldet.",
    "{P} ({a} J.) besucht die zweite Klasse.", "Der Umgang mit {P} ({a}) findet alle zwei Wochen statt.",
]
_FRAMES_LOC = [
    "Die Mandantin wohnt seit Jahren in {L}.", "Der Unfall geschah kurz vor {L}.", "Er stammt aus {L} bei Kassel.",
    "Das Grundstück liegt in der Gemarkung {L}.",
]
# Ordinary words in the same slots: no entities.
_NEGATIVE = ["Team", "Zeit", "Hilfe", "Vorsicht", "Kunden", "Kollegen", "Gericht", "Bank", "Mama", "Papa", "Chef",
             "Arzt", "Post", "Verwaltung", "Versicherung", "Familie", "Schule", "Recht", "Ruhe"]


def _excluded() -> set[str]:
    """Every word of every value in the evaluation files (red-team gold, LER dev/test entities)."""
    words: set[str] = set()
    for path in (ROOT / "datasets" / "redteam").rglob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                for g in json.loads(line).get("gold", []):
                    words.update(w.lower() for w in re.findall(r"[^\W\d_]{2,}", g["value"]))
    for split in ("dev", "test"):
        path = ROOT / "datasets" / "ler" / f"ler_{split}.jsonl.gz"
        if path.exists():
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    for s in json.loads(line)["spans"]:
                        words.update(w.lower() for w in re.findall(r"[^\W\d_]{2,}", s["text"]))
    return words


def _fill(frame: str, values: dict[str, tuple[str, str]]) -> tuple[str, list[dict]]:
    """Replace {X} placeholders; values maps key -> (text, label or "" for a rejected word)."""
    out, spans, pos = [], [], 0
    for m in re.finditer(r"\{(\w+)\}", frame):
        out.append(frame[pos:m.start()])
        start = sum(len(x) for x in out)
        text, label = values[m.group(1)]
        out.append(text)
        if label is not None:
            spans.append({"start": start, "end": start + len(text), "label": label})
        pos = m.end()
    out.append(frame[pos:])
    return "".join(out), spans


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    excluded = _excluded()
    ge = ROOT / "local" / "ner" / "public" / "germeval14" / "train.tsv"
    full = [x for x in (germeval_names(ge) if ge.exists() else []) + [f"{f} {l}" for f in FIRST_EXTRA for l in LAST_EXTRA]
            if " " in x and not any(w.lower() in excluded for w in x.split())]
    # Only first names that start several different full names ("Thomas" yes, "Nag" from "Nag Hammadi" no).
    starts: dict[str, int] = {}
    for x in full:
        starts[x.split()[0]] = starts.get(x.split()[0], 0) + 1
    firsts = sorted(f for f, c in starts.items() if c >= 4 and f.isalpha() and f[0].isupper() and len(f) >= 3)
    full = [x for x in full if x.split()[0] in firsts]
    lasts = sorted({x.split()[-1] for x in full})
    places = [p for p in LOCS if p.lower() not in excluded]
    rows: list[dict] = []
    for i in range(n):
        negative = i % 5 == 4
        kind = rng.choice(["first", "lower", "en", "org", "child", "loc"])
        if negative:
            word = rng.choice(_NEGATIVE)
            frame = rng.choice(_FRAMES_FIRST)
            text, spans = _fill(frame, {"P": (word, "O")})
            rows.append({"text": text, "spans": [], "reject": [{"start": s["start"], "end": s["end"]} for s in spans]})
            continue
        if kind == "first":
            text, spans = _fill(rng.choice(_FRAMES_FIRST), {"P": (rng.choice(firsts), "PER")})
        elif kind == "lower":
            text, spans = _fill(rng.choice(_FRAMES_LOWER), {"p": (rng.choice(firsts).lower(), "PER")})
        elif kind == "en":
            text, spans = _fill(rng.choice(_FRAMES_EN), {"P": (rng.choice(full), "PER")})
        elif kind == "org":
            text, spans = _fill(rng.choice(_FRAMES_ORG), {"O": (synthetic_company(rng, lasts).split(" GmbH")[0], "ORG"),
                                                         "O2": (synthetic_company(rng, lasts).split(" GmbH")[0], "ORG")})
        elif kind == "child":
            text, spans = _fill(rng.choice(_FRAMES_CHILD), {"P": (rng.choice(firsts), "PER"), "P2": (rng.choice(firsts), "PER"),
                                                           "a": (str(rng.randint(2, 16)), None),
                                                           "b": (str(rng.randint(2, 16)), None)})
        else:
            text, spans = _fill(rng.choice(_FRAMES_LOC), {"L": (rng.choice(places), "LOC")})
        rows.append({"text": text, "spans": [s for s in spans if s["label"] != "O"], "reject": []})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "local" / "ner" / "synth_hard.jsonl")
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=20261203)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} texts -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
