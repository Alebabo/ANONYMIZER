# Cato weitertrainieren (Cato 1.2 / 1.3) – Stand und Übergabe

Stand: 26.11.2026, 15:30, Branch `feature/transformer-ner` (nur lokal, nicht gepusht). Kaggle-Ablauf:
`notebooks/kaggle/README.md`.

## Warum

Die Transformer (`transformer-ner.md`) wurden nicht übernommen. Stattdessen wird Cato 1.1 (spaCy, CNN) mit mehr
öffentlichen Daten weitertrainiert, ab Cato 1.1 (`ner_train.py --init`), damit das Wissen aus den internen
Support-Daten (nicht im Repo) erhalten bleibt. Nur Epochen, die auf LER dev besser sind als der Start, werden
gespeichert.

## Lauf 1: Cato 1.2 (läuft)

- Kaggle-Notebook `alessandrobonanno/anonymizer-cato-train`, Version 1, CPU, gestartet 26.11.2026 ca. 14:15.
  Erwartetes Ende grob 18 Uhr (Schätzung).
- Daten: wie Cato 1.1 (LER, Gerichtsentscheidungen, GermEval, MultiCoNER, synthetische Support-Texte) plus
  `datasets/public` mit smartdata, mapa, e3jsi, urchade, nobody, medical, nym (`--public-limit 16000`).
- Zwei Seeds (24, 7), je 4 Epochen. Ausgabe `cato-1.2-s24`, `cato-1.2-s7`, Vergleich `cato-1.1-baseline`.
- Das Notebook dieser Version liegt nicht mehr im Repo-Stand von `notebooks/kaggle/cato-train/` (das ist schon
  auf Lauf 2 umgestellt); es unterscheidet sich nur in `RUNS`, `EPOCHS` und den `--public-sources`.

Auswerten, sobald `kernels status` COMPLETE zeigt:

1. `python -m kaggle kernels output alessandrobonanno/anonymizer-cato-train -p <leerer ordner>`, `results.zip`
   entpacken.
2. Pro Lauf `eval/ler_test.txt`, `courts_test.txt`, `public_test.txt`, `finance.txt` gegen
   `cato-1.1-baseline/eval/` vergleichen (Tabelle wie in `transformer-ner.md`: LER P/R, Gerichte Personen/Firmen/
   Orte, public je Quelle R/P, Finanz gretel/syntriq/easyoctopus R/P und Personen/Namen/Firmen). Fehlt `eval/`,
   war keine Epoche besser als Cato 1.1 auf LER dev: als Ergebnis festhalten.
3. Seed-Abstand gegen Gewinn bewerten. Regel (AGENTS.md): nur übernehmen, wenn Präzision und Personen-Recall nicht
   sinken.
4. `training.json` → `best_epoch`. **Entscheidung des Projektinhabers (26.11.2026): Ist die beste Epoche die letzte
   (4), läuft Lauf 2 mit `EPOCHS = 8`, sonst mit 4.**
5. Ergebnis unten eintragen, lokal committen. Kein Push, nichts auf `main`, Modell nicht nach
   `packages/core/models/` kopieren.

## Neue Daten seit Lauf 1 (Commit 534ea92 und folgende)

| Quelle | Zweck | Umfang | Cato 1.1 darauf |
|---|---|---|---|
| `grascco` (GraSCCo_PII v2, CC BY 4.0) | nur Test: echte Arztbrief-Formate | 63 Briefe | masked recall 0,718, Personen 0,894 |
| `kiji` (Apache-2.0) | Training + Test | 5.148 / 592 | – |
| `gretel` (Apache-2.0, deutscher Train-Teil, nur deutschsprachige Dokumente) | nur Training | 2.363 | (Test über `finance_data.py`) |
| `silver` (eigene Labels, siehe unten) | Training + Test | 908 / 92 | Personen 0,946, **Firmen 0,331**, Orte 0,875 |

### silver: selbst gelabelt

- Texte: 400 EU-Ausschreibungen (TEDEUTenders, CC BY 4.0) und 600 Wikinews-Ausschnitte (CC BY 2.5) aus German
  Commons 1.1, Ausschnitte von 600–1.400 Zeichen (`packages/core/scripts/silver/fetch.py`). Gerichtstexte, EUR-Lex
  und Bundestag bewusst nicht: Überschneidung mit LER/Courts/MAPA-Tests bzw. zu große Dateien.
- Labels: 25 Claude-Haiku-Subagenten à 40 Texte nach `packages/core/scripts/silver/GUIDE.md` (PER, ORG, PUB, LOC,
  ADDR; Behörden/Gerichte/öffentliche Medien als PUB, nicht ORG). Die Modelle liefern Zeichenketten;
  `silver_data.py build` sucht jedes Vorkommen (längere zuerst, nur an Wortgrenzen). 4.756 Zeichenketten, davon
  14 nicht im Text gefunden (verworfen); 6.533 Spannen.
- Rohdaten: `packages/core/scripts/silver/raw/texts.jsonl`, `labels.jsonl`.
- Nicht von Menschen geprüft. Stichprobe vor einer Übernahme empfohlen (z. B. 50 Texte).

## Lauf 2: Cato 1.3 (vorbereitet, nicht gestartet)

`notebooks/kaggle/cato-train/` ist eingestellt auf: Start Cato 1.1, `RUNS` = `cato-1.3-s24`, `cato-1.3-s7`,
`PUBLIC_SOURCES` = alle aus Lauf 1 plus `kiji gretel silver`, `EPOCHS = 4` (nach Schritt 4 oben ggf. 8).
Vor dem Start:

1. Ergebnis von Lauf 1 auswerten (oben), `EPOCHS` setzen. Falls Cato 1.2 klar besser und regelkonform ist, prüfen,
   ob Lauf 2 von Cato 1.2 statt 1.1 starten soll (`CATO` im Notebook); sonst ab 1.1.
2. Erledigt am 26.11.2026: Kaggle-Dataset `alessandrobonanno/anonymizer-tf` hat eine neue Version mit kiji,
   gretel, grascco und silver (Stand Commit 8954845). Nur bei weiteren Änderungen neu bauen:
   `python notebooks/kaggle/make_dataset.py`, dann aus `local/kaggle` heraus
   `python -m kaggle datasets version -p anonymizer-tf -m "..."` (mit `-p local/kaggle/anonymizer-tf` scheitert
   der Upload unter Windows), Status `ready` abwarten.
3. `python -m kaggle kernels push -p notebooks/kaggle/cato-train` (CPU). Nach 10 Minuten Status prüfen: COMPLETE
   so früh heißt gescheitert (Logs).
4. Auswerten wie Lauf 1, zusätzlich `grascco` und `silver` in `public_test.txt` beachten.

## Offen

- Medizin: Transformer verloren 7,9 Punkte Recall auf `medical`; mit `grascco` jetzt an echten Arztbrief-Formaten
  messbar.
- Englisch: eigenes Projekt (Cato ist nur deutsch); Kandidat nvidia/Nemotron-PII (CC BY 4.0).
- Weitere Kandidaten mit Lizenzfrage: CodE Alltag (CC BY-SA 4.0, Share-Alike klären).
- LER-Auswertung gibt Firmen/Orte nicht einzeln aus (Firmen-Ziel ≥ 0,65 nicht direkt prüfbar).

## Ergebnisse

(Lauf 1 und Lauf 2 hier eintragen.)
