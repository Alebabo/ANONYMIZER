# Kaggle-Notebooks (Training auf Kaggle)

Konto: `alessandrobonanno` (Kaggle CLI: `python -m pip install --user kaggle`, Anmeldung einmal mit
`python -m kaggle auth login` durch den Projektinhaber). Das Konto ist per Telefon verifiziert, sonst gibt Kaggle
weder GPU noch Internet frei (Notebook läuft dann ohne Fehlermeldung „leer“ durch).

| Ordner | Kaggle-Notebook | Wofür | Hardware |
|---|---|---|---|
| `cato-train/` | `alessandrobonanno/anonymizer-cato-train` | Cato (spaCy) ab Cato 1.1 weitertrainieren und messen | CPU (`enable_gpu: false`) |
| `tf-train/` | `alessandrobonanno/anonymizer-tf-train` | Transformer-NER (gbert, gelectra), `docs/research/transformer-ner.md` | GPU T4 |

Daten: privates Kaggle-Dataset `alessandrobonanno/anonymizer-tf`, eine ZIP des Repos (getrackte Dateien, LFS
ausgecheckt). Kaggle entpackt die ZIP und darin auch alle `.gz`-Dateien; das Notebook packt `datasets/**/*.jsonl`
und `*.conll` wieder ein.

Ablauf:

```bash
python notebooks/kaggle/make_dataset.py                                   # ZIP bauen
(cd local/kaggle && python -m kaggle datasets version -p anonymizer-tf -m "...")  # neue Dataset-Version
# warten bis "ready": python -m kaggle datasets status alessandrobonanno/anonymizer-tf
python -m kaggle kernels push -p notebooks/kaggle/cato-train               # startet einen Lauf (CPU)
python -m kaggle kernels push -p notebooks/kaggle/tf-train --accelerator NvidiaTeslaT4
python -m kaggle kernels status alessandrobonanno/anonymizer-cato-train
python -m kaggle kernels logs alessandrobonanno/anonymizer-cato-train     # erst nach Ende vollständig
python -m kaggle kernels output alessandrobonanno/anonymizer-cato-train -p <leerer ordner>  # results.zip
```

Ein früh beendeter Lauf (Status COMPLETE nach wenigen Minuten) ist fast immer gescheitert: Logs lesen
(`kernels logs ... | JSON-Feld "data"`, mit `PYTHONIOENCODING=utf-8`). Bekannte Ursachen: keine GPU/kein Internet
(Konto), `.gz` entpackt, fehlender Ordner für `tee`.

`results.zip` enthält pro Lauf `eval/ler_test.txt`, `courts_test.txt`, `public_test.txt`, `finance.txt`,
`train.log`, `training.json` (beste Epoche) und das Modell; `cato-1.1-baseline/eval/` ist der Vergleich auf
derselben Maschine. Modelle nie ungeprüft nach `packages/core/models/` kopieren (Regel: Präzision und
Personen-Recall dürfen nicht sinken, AGENTS.md).
