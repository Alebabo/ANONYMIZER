"""Build the first-name list detect/data/first_names_de.txt.

    python packages/core/scripts/build_first_names.py

Sources (both cited in THIRD_PARTY_NOTICES.md):
- Häufige Vornamen in Berlin, BerlinOnline GmbH auf Basis von Daten des LABO, CC BY 3.0 DE,
  https://github.com/berlin/haeufige-vornamen-berlin (children born since 2012).
- GermEval 2014 NER (CC BY 4.0), local/ner/public/germeval14/train.tsv: first words of person names, for the names of
  adults ("Jürgen", "Sabine"), which the Berlin list of newborns lacks. Skipped if the file is missing.

A name is kept if it is frequent enough (Berlin: given 20 times or more since 2012; GermEval: first word of at least
four different person names) and is no ordinary German word: the rule that uses the list checks that again at runtime
(common nouns, months, weekdays), so "Rose", "August" or "Mai" are written to the list but never matched alone.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "packages" / "core" / "src" / "anonymizer" / "detect" / "data" / "first_names_de.txt"
API = "https://api.github.com/repos/berlin/haeufige-vornamen-berlin/contents/data"
RAW = "https://raw.githubusercontent.com/berlin/haeufige-vornamen-berlin/master/data"
MIN_BERLIN = 20
MIN_GERMEVAL = 4


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - fixed https URLs
        return r.read()


def berlin_names() -> Counter[str]:
    counts: Counter[str] = Counter()
    years = [x["name"] for x in json.loads(_get(API)) if x["name"].isdigit()]
    for year in years:
        files = [x["name"] for x in json.loads(_get(f"{API}/{year}")) if x["name"].endswith(".csv")
                 and x["name"] != "rare_names.csv"]
        for name in files:
            text = _get(f"{RAW}/{year}/{name}").decode("utf-8-sig")
            for row in csv.DictReader(io.StringIO(text)):
                counts[row["vorname"].strip()] += int(row["anzahl"])
        print(f"{year}: {len(files)} districts", file=sys.stderr)
    return counts


def germeval_names() -> Counter[str]:
    path = ROOT / "local" / "ner" / "public" / "germeval14" / "train.tsv"
    if not path.exists():
        return Counter()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from ner_train import germeval_names as full_names  # noqa: PLC0415

    return Counter(n.split()[0] for n in full_names(path) if " " in n)


def main() -> int:
    names: set[str] = set()
    for name, count in berlin_names().items():
        if count >= MIN_BERLIN:
            names.add(name)
    for name, count in germeval_names().items():
        if count >= MIN_GERMEVAL:
            names.add(name)
    # One word, capitalised, letters (and an inner hyphen) only, three letters or more.
    keep = sorted(n for n in names if 3 <= len(n) <= 20 and n[0].isupper() and n.replace("-", "").isalpha()
                  and not n.isupper())
    OUT.write_text("# First names: Berlin open data (CC BY 3.0 DE, BerlinOnline GmbH/LABO) and GermEval 2014 "
                   "(CC BY 4.0); scripts/build_first_names.py\n" + "\n".join(keep) + "\n", encoding="utf-8")
    print(f"{len(keep)} names -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
