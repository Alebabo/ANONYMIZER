"""Build the Kaggle dataset ZIP from the checked-out repository (tracked files only, LFS files as checked out).

    python notebooks/kaggle/make_dataset.py              # -> local/kaggle/anonymizer-tf/anonymizer-tf.zip
    cd local/kaggle && python -m kaggle datasets version -p anonymizer-tf -m "<what changed>"

The ZIP holds the same layout as the repository root, so the notebooks find packages/ and datasets/.
"""

import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "local" / "kaggle" / "anonymizer-tf"
SKIP = ("node_modules/", "app/", "components/", "public/", "lib/", "sdk/", "examples/")

files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
OUT.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(OUT / "anonymizer-tf.zip", "w", zipfile.ZIP_DEFLATED) as z:
    n = 0
    for f in files:
        p = ROOT / f
        if f and p.is_file() and not f.startswith(SKIP):
            head = p.read_bytes()[:100]
            if head.startswith(b"version https://git-lfs"):
                raise SystemExit(f"{f} is an LFS pointer: run git lfs pull first")
            z.write(p, f)
            n += 1
(OUT / "dataset-metadata.json").write_text(json.dumps(
    {"title": "anonymizer-tf", "id": "alessandrobonanno/anonymizer-tf", "licenses": [{"name": "other"}]}), encoding="utf-8")
print(f"{OUT / 'anonymizer-tf.zip'}: {n} files, {(OUT / 'anonymizer-tf.zip').stat().st_size // 1_000_000} MB")
