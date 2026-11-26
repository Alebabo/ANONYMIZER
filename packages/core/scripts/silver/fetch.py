"""1000 German snippets from German Commons (open licenses), for silver labelling."""
import json, random, re, time, urllib.request, urllib.parse

API = "https://datasets-server.huggingface.co/rows"
PLAN = [("economic", "tedeutenders", 400), ("news", "wikinews", 600)]
rng = random.Random(24)

def rows(config, split, offset, length=5):
    q = urllib.parse.urlencode({"dataset": "coral-nlp/german-commons", "config": config, "split": split,
                                "offset": offset, "length": length})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(f"{API}?{q}", timeout=60) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(3 * (attempt + 1))
    return {"rows": [], "num_rows_total": 0}  # some offsets fail (huge rows): try another

def snippet(text):
    """~600-1400 chars starting at a sentence or line start."""
    text = re.sub(r"[ \t]+", " ", text)
    if len(text) <= 1400:
        return text.strip()
    start = rng.randrange(0, len(text) - 1400)
    m = re.search(r"(?<=[.!?\n])\s+(?=[A-ZÄÖÜ])", text[start:start + 400])
    start += m.end() if m else 0
    chunk = text[start:start + 1400]
    end = max(chunk.rfind(". "), chunk.rfind("\n"))
    return (chunk[:end + 1] if end > 600 else chunk).strip()

import os
out = [json.loads(l) for l in open("texts.jsonl", encoding="utf-8")] if os.path.exists("texts.jsonl") else []
fh = open("texts.jsonl", "a", encoding="utf-8")
for config, split, n in PLAN:
    total = {"tedeutenders": 57214, "wikinews": 23266}[split]
    seen = {d["id"].split(":", 1)[1] for d in out if d["source"] == split}
    got = len(seen)
    while got < n:
        off = rng.randrange(0, max(1, total - 5))
        for r in rows(config, split, off)["rows"]:
            row = r["row"]
            if row["id"] in seen or got >= n:
                continue
            s = snippet(row["text"])
            if len(s) < 300 or sum(c.isalpha() for c in s) < 0.6 * len(s):
                continue
            seen.add(row["id"])
            d = {"id": f"{split}:{row['id']}", "source": split, "license": row["license"], "text": s}
            out.append(d)
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
            fh.flush()
            got += 1
    print(split, got, flush=True)
fh.close()
print("total", len(out))
