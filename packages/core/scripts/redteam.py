"""Red-team suite: synthetic requests with the values that must not reach the model.

    python packages/core/scripts/redteam.py                      # all files in datasets/redteam/*.jsonl
    python packages/core/scripts/redteam.py datasets/redteam/mail.jsonl --policy support-default -v

Each line: {"id", "category", "text", "gold": [{"value", "type"}], "keep": [str]}. A gold value counts as protected
when it no longer occurs in the output; "keep" lists words that should stay (over-redaction). Partial leaks (a prefix
of an IBAN, the rest of a company name) are not counted; the files under datasets/redteam/indirect/ describe indirect
identifiers that the rules do not cover yet (docs/research/indirect-leaks/).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
POLICIES = ROOT / "packages" / "core" / "src" / "anonymizer" / "policy" / "builtin"


def main() -> int:
    from anonymizer.pipeline import Pipeline  # noqa: PLC0415
    from anonymizer.policy import Policy  # noqa: PLC0415

    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--policy", default="legal-default")
    parser.add_argument("-v", "--verbose", action="store_true", help="list leaks and over-redactions per case")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    files = args.files or sorted((ROOT / "datasets" / "redteam").glob("*.jsonl"))
    pipe = Pipeline(Policy.from_file(POLICIES / f"{args.policy}.yaml"))
    total = {"cases": 0, "full": 0, "gold": 0, "hit": 0, "keep": 0, "kept": 0}
    for path in files:
        n = {k: 0 for k in total}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            out = pipe.protect(case["text"], "external").text or ""
            leaks = [g["value"] for g in case.get("gold", []) if g["value"] in out]
            lost = [k for k in case.get("keep", []) if k not in out]
            n["cases"] += 1
            n["full"] += not leaks
            n["gold"] += len(case.get("gold", []))
            n["hit"] += len(case.get("gold", [])) - len(leaks)
            n["keep"] += len(case.get("keep", []))
            n["kept"] += len(case.get("keep", [])) - len(lost)
            if args.verbose and (leaks or lost):
                print(f"  {case['id']} ({case.get('category')}): leaked={leaks} over={lost}")
        print(f"{path.name:20} cases {n['cases']:4}  protected {n['full'] / max(n['cases'], 1):6.1%}  "
              f"values {n['hit']}/{n['gold']} ({n['hit'] / max(n['gold'], 1):.1%})  kept {n['kept']}/{n['keep']}")
        for k in total:
            total[k] += n[k]
    print(f"{'total':20} cases {total['cases']:4}  protected {total['full'] / max(total['cases'], 1):6.1%}  "
          f"values {total['hit']}/{total['gold']} ({total['hit'] / max(total['gold'], 1):.1%})  "
          f"kept {total['kept']}/{total['keep']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
