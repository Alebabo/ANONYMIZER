# Cato weitertrainieren (Cato 1.2 / 1.3) – Stand und Übergabe

Stand: 26.11.2026, 15:30, Branch `feature/transformer-ner` (nur lokal, nicht gepusht). Kaggle-Ablauf:
`notebooks/kaggle/README.md`.

## Warum

Die Transformer (`transformer-ner.md`) wurden nicht übernommen. Stattdessen wird Cato 1.1 (spaCy, CNN) mit mehr
öffentlichen Daten weitertrainiert, ab Cato 1.1 (`ner_train.py --init`), damit das Wissen aus den internen
Support-Daten (nicht im Repo) erhalten bleibt. Nur Epochen, die auf LER dev besser sind als der Start, werden
gespeichert.

## Lauf 1: Cato 1.2 (fertig, Ergebnis unten)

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

## Lauf 2: Cato 1.3 (fertig, Ergebnis unten; ab Cato 1.1, EPOCHS = 4)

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

### Lauf 1: Cato 1.2 (Kaggle Version 1, fertig 26.11.2026 ca. 16:45)

Ohne Fehler durchgelaufen (ca. 2,5 Stunden statt der geschätzten 4).

- Seed 7: **keine Epoche besser als Cato 1.1 auf LER dev** (F1 0,726 / 0,727 / 0,730 / 0,726 gegen 0,730),
  `best_epoch` 0, kein Modell, keine Messung.
- Seed 24: beste Epoche 3 (LER dev F1 0,734 gegen 0,730; P 0,855, R 0,643). Gewinn auf dev: 4 Fehltreffer weniger,
  gleicher Recall.

| Messung | Cato 1.1 | Cato 1.2 s24 |
|---|---|---|
| LER Präzision | 0,917 | 0,918 |
| LER Recall | 0,775 | **0,767** |
| LER F1 | 0,840 | 0,836 |
| LER Fehltreffer auf öffentlichen Referenzen | 21 | 18 |
| LER Rechtsprechung (RS) / Gerichte (GRT) / Gesetze (GS) gefunden | 0,964 / 0,972 / 0,919 | gleich |
| Gerichtsentscheidungen: Personen / Firmen / Orte | 814/818, 9/9, 13/13 | gleich |
| public smartdata R / P | 0,528 / 0,812 | 0,535 / **0,783** |
| public mapa R / P | 0,484 / 0,431 | 0,471 / 0,429 |
| public e3jsi R / P | 0,884 / 0,728 | 0,884 / 0,723 |
| public urchade R / P | 0,831 / 0,690 | 0,844 / 0,679 |
| public nobody R / P | 0,910 / 0,760 | 0,956 / 0,790 |
| public nym R / P | 0,708 / 0,785 | 0,766 / 0,893 |
| public medical R / P | **0,900** / 0,718 | **0,864** / 0,799 |
| Finanz gretel R / P | 0,697 / 0,306 | 0,696 / 0,318 |
| Finanz gretel Namen | 0,817 | 0,811 |
| Finanz gretel Firmen | 0,722 | 0,690 |
| Finanz syntriq R / P | 0,948 / 0,540 | 0,952 / 0,552 |
| Finanz syntriq Personen | 0,946 | 0,957 |
| Finanz easyoctopus R / P | 0,891 / 0,814 | 0,887 / 0,833 |
| Finanz easyoctopus Personen | 0,844 | 0,844 |

Seed-Abstand gegen Gewinn: Nur einer von zwei Seeds hat überhaupt ein Modell gespeichert, und dessen Vorsprung auf
LER dev (F1 +0,004) ist kleiner als der Abstand zwischen den Epochen desselben Laufs. Kein stabiler Gewinn.

Regel (Präzision und Personen-Recall dürfen nicht sinken):

- Präzision: **nicht erfüllt.** Besser auf LER, nobody, nym, medical und Finanz; schlechter auf smartdata (−2,9),
  urchade (−1,1), e3jsi und mapa (je < 1 Punkt).
- Personen-Recall: **nicht erfüllt.** Gerichte gleich, syntriq +1,1, aber gretel Namen −0,6 und LER-Recall −0,8.
- Daneben: medical-Recall −3,6, Firmen in gretel −3,2 (wie bei den Transformern); Gewinne bei nobody und nym
  (+4,6 / +5,8 Recall, je mit höherer Präzision), also auf den neu hinzugekommenen Trainingsquellen.

Entscheidung: **nicht übernehmen.** Cato 1.1 bleibt. Lauf 2 startet weiter ab Cato 1.1 (nicht ab 1.2).
`best_epoch` = 3 (s24) bzw. 0 (s7), also nicht die letzte Epoche: **Lauf 2 mit `EPOCHS = 4`**.

### Lauf 2: Cato 1.3 (Kaggle Version 2, fertig 26.11.2026 ca. 18:45)

Ohne Fehler durchgelaufen (ca. 1 h 50 min). Ab Cato 1.1, 4 Epochen, public-Quellen wie Lauf 1 plus kiji, gretel,
silver.

**Beide Seeds: keine Epoche besser als Cato 1.1 auf LER dev** (`best_epoch` 0, kein Modell, keine Messung):

| Epoche | s24 P / R / F1 | s7 P / R / F1 |
|---|---|---|
| Cato 1.1 (Start) | 0,846 / 0,643 / 0,730 | 0,846 / 0,643 / 0,730 |
| 1 | 0,842 / 0,637 / 0,725 | 0,843 / 0,637 / 0,725 |
| 2 | 0,842 / 0,633 / 0,723 | 0,842 / 0,625 / 0,718 |
| 3 | 0,848 / 0,628 / 0,722 | 0,843 / 0,630 / 0,721 |
| 4 | 0,848 / 0,627 / 0,721 | 0,842 / 0,628 / 0,720 |

Der LER-dev-Recall sinkt mit jeder Epoche, in beiden Seeds gleich: die neuen Quellen ziehen das Modell von
Rechtstexten weg. Mehr Epochen würden nichts bringen.

Cato 1.1 auf den neuen Test-Splits (Baseline, jetzt mitgemessen): grascco R 0,730 / P ≥ 0,648, kiji 0,843 / 0,818,
silver 0,645 / 0,597.

Hinweis: `--public-limit 16000` wird nach dem Mischen über alle zehn Quellen gezogen (`ner_train.py`), die neuen
Quellen verdrängen also alte, statt hinzuzukommen.

Entscheidung: **nicht übernehmen, es gibt kein Modell.** Cato 1.1 bleibt. Weiterführen nur mit geänderter
Auswahl (z. B. dev-Satz, der nicht nur LER ist, oder höherer LER-Anteil), nicht mit mehr Epochen.

## Lauf 3: Cato 1.4 (gestartet 26.11.2026 abends)

Ursachen aus Lauf 1 und 2: Das Modell vergisst LER (Recall auf LER dev sinkt jede Epoche), und nym (25.000 Dokumente)
stellt über die Hälfte der gezogenen public-Texte. Änderungen (`ner_train.py`, neue Optionen; Standard unverändert):

- `--learn-rate 0.0002` statt spaCy-Standard 0,001: kleinere Schritte ab Cato 1.1, weniger Vergessen.
- `--public-per-source 2500 --public-limit 0`: jede Quelle höchstens 2.500 Dokumente, zusammen 19.150 (nym 2.500
  statt ca. 8.400; kiji, gretel, silver vollständig bzw. 2.500).
- `--ler-repeat 2`: LER-Train doppelt gewichtet.
- Sonst wie Lauf 2 (ab Cato 1.1, 4 Epochen, Seeds 24 und 7, Auswahl auf LER dev).

### Ergebnis Lauf 3: Cato 1.4 (Kaggle Version 4, fertig 26.11.2026 ca. 21:25)

Version 3 brach ohne Log mit ERROR ab (vermutlich direkt nach dem Dataset-Upload gestartet); Version 4 lief ohne
Fehler (ca. 2 h 20 min). 19.148 public-Dokumente, LER doppelt, Lernrate 0,0002.

| Epoche (LER dev P / R / F1) | s24 | s7 |
|---|---|---|
| Cato 1.1 (Start) | 0,846 / 0,643 / 0,730 | 0,846 / 0,643 / 0,730 |
| 1 | 0,850 / 0,633 / 0,726 | **0,855 / 0,639 / 0,731** |
| 2 | 0,849 / 0,630 / 0,723 | 0,854 / 0,635 / 0,729 |
| 3 | 0,852 / 0,632 / 0,725 | 0,855 / 0,634 / 0,728 |
| 4 | 0,852 / 0,633 / 0,726 | 0,850 / 0,630 / 0,724 |

s24: keine Epoche besser, kein Modell. s7: Epoche 1 knapp besser (F1 +0,001), gemessen:

| Messung | Cato 1.1 | Cato 1.4 s7 |
|---|---|---|
| LER P / R / F1 | 0,917 / 0,775 / 0,840 | 0,919 / 0,778 / 0,843 |
| LER Fehltreffer auf öffentlichen Referenzen | 21 | 19 |
| LER RS / GRT / GS gefunden | 0,964 / 0,972 / 0,919 | gleich |
| Gerichtsentscheidungen: Personen / Firmen / Orte | 814/818, 9/9, 13/13 | 815/818, 9/9, 13/13 |
| public smartdata R / P | 0,528 / 0,812 | 0,527 / 0,815 |
| public mapa R / P | 0,484 / 0,431 | gleich |
| public e3jsi R / P | 0,884 / 0,728 | 0,884 / 0,730 |
| public urchade R / P | 0,831 / 0,690 | 0,840 / 0,687 |
| public nobody R / P | 0,910 / 0,760 | 0,942 / 0,783 |
| public nym R / P | 0,708 / 0,785 | 0,744 / 0,858 |
| public medical R / P | **0,900** / 0,718 | **0,862** / 0,797 |
| public grascco R / P | 0,730 / 0,648 | 0,717 / 0,709 |
| public kiji R / P | 0,843 / 0,818 | 0,885 / 0,823 |
| public silver R / P | 0,645 / 0,597 | 0,643 / 0,605 |
| Finanz gretel R / P | 0,697 / 0,306 | 0,682 / 0,321 |
| Finanz gretel Namen / Firmen | 0,817 / 0,722 | 0,817 / 0,686 |
| Finanz syntriq R / P, Personen | 0,948 / 0,540, 0,946 | 0,947 / 0,553, 0,944 |
| Finanz easyoctopus R / P, Personen | 0,891 / 0,814, 0,844 | 0,879 / 0,812, **0,781** |

Seed-Abstand gegen Gewinn: Gewinn auf LER dev (+0,001) liegt weit unter dem Seed-Abstand (s24 ohne Modell).

Regel: Präzision fast überall gleich oder besser, aber urchade (−0,3) und easyoctopus (−0,2) knapp schlechter;
Personen-Recall: Gerichte +1, LER-Recall +0,3, aber easyoctopus −6,3 (2 von 32 Personen) und syntriq −0,2.
**Nicht erfüllt** (knapp). Daneben wie in Lauf 1: medical −3,8, Firmen gretel −3,6; Gewinne bei nym, nobody, kiji.

Entscheidung: **nicht übernehmen.** Näher an Cato 1.1 als Lauf 1/2 (kleinere Lernrate wirkt), aber kein stabiler
Gewinn. Beste Epoche 1, also früher als die letzte: Lauf 4 (Cato 1.5) mit Lernrate 0,0001, sonst gleich, 4 Epochen.

### Ergebnis Lauf 4: Cato 1.5 (Kaggle Version 5, fertig 26.11.2026 ca. 23:50)

Ohne Fehler (ca. 2 h 20 min). Wie Lauf 3, Lernrate 0,0001.

| Epoche (LER dev P / R / F1) | s24 | s7 |
|---|---|---|
| Cato 1.1 (Start) | 0,846 / 0,643 / 0,730 | 0,846 / 0,643 / 0,730 |
| 1 | 0,851 / 0,635 / 0,728 | 0,851 / 0,635 / 0,728 |
| 2 | **0,859 / 0,638 / 0,732** | **0,855 / 0,639 / 0,731** |
| 3 | 0,858 / 0,633 / 0,728 | 0,858 / 0,634 / 0,729 |
| 4 | 0,853 / 0,633 / 0,727 | 0,855 / 0,633 / 0,727 |

Erstmals liefern beide Seeds ein Modell (beste Epoche jeweils 2).

| Messung | Cato 1.1 | Cato 1.5 s24 | Cato 1.5 s7 |
|---|---|---|---|
| LER P / R / F1 | 0,917 / 0,775 / 0,840 | 0,919 / 0,778 / 0,843 | 0,917 / 0,778 / 0,842 |
| LER Fehltreffer auf öffentlichen Referenzen | 21 | 19 | 19 |
| Gerichtsentscheidungen: Personen / Firmen / Orte | 814/818, 9/9, 13/13 | 815/818, 9/9, 13/13 | 815/818, 9/9, 13/13 |
| public smartdata R / P | 0,528 / 0,812 | 0,519 / 0,821 | 0,524 / 0,813 |
| public mapa R / P | 0,484 / 0,431 | 0,471 / 0,429 | 0,481 / 0,436 |
| public e3jsi R / P | 0,884 / 0,728 | 0,881 / 0,730 | 0,879 / 0,729 |
| public urchade R / P | 0,831 / 0,690 | 0,839 / 0,688 | 0,840 / 0,688 |
| public nobody R / P | 0,910 / 0,760 | 0,941 / 0,781 | 0,941 / 0,783 |
| public nym R / P | 0,708 / 0,785 | 0,742 / 0,860 | 0,745 / 0,860 |
| public medical R / P | **0,900** / 0,718 | **0,864** / 0,797 | **0,863** / 0,797 |
| public grascco R / P | 0,730 / 0,648 | 0,724 / 0,714 | 0,717 / 0,709 |
| public kiji R / P | 0,843 / 0,818 | 0,886 / 0,824 | 0,885 / 0,824 |
| public silver R / P | 0,645 / 0,597 | 0,646 / 0,606 | 0,645 / 0,604 |
| Finanz gretel R / P | 0,697 / 0,306 | 0,681 / 0,320 | 0,681 / 0,320 |
| Finanz gretel Namen / Firmen | 0,817 / 0,722 | 0,815 / 0,688 | 0,815 / 0,686 |
| Finanz syntriq R / P, Personen | 0,948 / 0,540, 0,946 | 0,948 / 0,553, 0,947 | 0,948 / 0,553, 0,946 |
| Finanz easyoctopus R / P, Personen | 0,891 / 0,814, 0,844 | 0,879 / 0,812, **0,781** | 0,879 / 0,812, **0,781** |

Seed-Abstand gegen Gewinn: Die Seeds liegen jetzt fast überall innerhalb von 0,01 – die Ergebnisse sind stabil, Gewinne
und Verluste sind echt.

- Stabile Gewinne: LER (+0,3 Recall), Gerichte (+1 Person), nobody (+3,1), nym (+3,5 R, +7,5 P), kiji (+4,3),
  Präzision auf medical, grascco, nym, gretel, syntriq.
- Stabile Verluste: medical-Recall −3,7 (wie in allen Läufen), Firmen gretel −3,5, gretel-Recall −1,6,
  easyoctopus Personen −6,3 (dieselben 2 von 32 Personen in Lauf 3 und beiden Seeds von Lauf 4).

Regel: Präzision sinkt knapp bei urchade (−0,2) und easyoctopus (−0,2), s24 auch bei mapa (−0,2); Personen-Recall
sinkt bei easyoctopus (−6,3) und gretel Namen (−0,2). **Nicht erfüllt.**

Entscheidung: **nicht übernehmen.** Weitere Lernraten-/Epochen-Läufe bringen voraussichtlich nichts: Lauf 3 und 4
zeigen dieselben Verluste, unabhängig von Seed und Lernrate. Nächster Schritt ist eine Fehleranalyse (welche Spannen
auf medical, gretel-Firmen und easyoctopus-Personen verloren gehen), bevor ein Lauf 5 sinnvoll ist.

## Fehleranalyse nach Lauf 4 und Lauf 5: Cato 1.6

Lokaler Vergleich Cato 1.1 gegen Cato 1.5 s24, Stelle für Stelle (gefunden von 1.1, verpasst von 1.5):

- medical: 244 verloren, davon **227 Kliniknamen** (`public_body`: „KLINIKUM STUTTGART“, „Evangelisches Krankenhaus
  Hamburg“), die Cato 1.1 als ORG erkennt; 10 Adressen. grascco ebenso (8 Kliniken, 9 Orte).
  Ursache: medical markiert Kliniken als `public_body` → im Training „unbekannt“, während andere Quellen
  (urchade, kiji, gretel, silver) Kliniknamen ungelabelt (O) enthalten. Das Modell lernt, sie zu übergehen.
- Adressen: Straßennamen mit Bindestrich („Elzbieta-Rogge-Straße 329“) erkannte die Adressregel nie; Cato 1.1
  traf sie nur zufällig über NER. **Regel korrigiert** (Commit 60d920c), mit Cato 1.1 gemessen: medical
  0,900 → 0,932, nym 0,708 → 0,729, kiji 0,843 → 0,852, grascco 0,730 → 0,735, gretel Straßen 0,401 → 0,418,
  syntriq Adressen typisiert 0,956 → 0,978; LER, Gerichte, Personen unverändert. Präzision als Untergrenze bei
  urchade/syntriq/medical −0,1 bis −0,2, aber Fehltreffer gleich (syntriq 6.935 gegen 6.934, medical gleich): Eine
  ganze Adresse ist jetzt ein Treffer statt mehrerer Teiltreffer. Die 2 neuen Treffer ohne Gold auf urchade sind echte
  Adressen.
- gretel: 17 Firmen, 13 Straßen (meist ausländische Adressen), 4 Namen; easyoctopus: 2 Personen (eine in
  französischem Satz).

Lauf 5 (Cato 1.6): wie Lauf 4, dazu in `public_pii.ner_spans` medical-`public_body` mit Klinik-Wort
(Klinik, Krankenhaus, Hospital, Spital, Praxis, Ambulanz, Zentrum) als ORG (2.819 von 2.822 Spannen).
Vergleich `cato-1.1-baseline` wird auf Kaggle mit dem Adress-Fix neu gemessen.

### Ergebnis Lauf 5: Cato 1.6 (Kaggle Version 6, fertig 27.11.2026 nachts)

Ohne Fehler. Wie Lauf 4, dazu Kliniken aus medical als ORG; Vergleich `cato-1.1-baseline` jetzt mit Adress-Fix.

| Epoche (LER dev P / R / F1) | s24 | s7 |
|---|---|---|
| Cato 1.1 (Start) | 0,846 / 0,643 / 0,730 | 0,846 / 0,643 / 0,730 |
| 1 | 0,850 / 0,635 / 0,727 | 0,851 / 0,640 / 0,731 |
| 2 | 0,854 / 0,638 / 0,730 | **0,856 / 0,640 / 0,733** |
| 3 | 0,850 / 0,632 / 0,725 | 0,854 / 0,634 / 0,728 |
| 4 | 0,854 / 0,634 / 0,728 | 0,854 / 0,635 / 0,729 |

s24: Epoche 2 nur gleich gut wie der Start (0,730), daher kein Modell. s7: Epoche 2, gemessen:

| Messung | Cato 1.1 + Adress-Fix | Cato 1.6 s7 |
|---|---|---|
| LER P / R / F1 | 0,917 / 0,775 / 0,840 | **0,915** / 0,778 / 0,841 |
| LER Fehltreffer auf öffentlichen Referenzen | 21 | 20 |
| LER RS / GRT / GS gefunden | 0,964 / 0,972 / 0,919 | gleich |
| Gerichtsentscheidungen: Personen / Firmen / Orte | 814/818, 9/9, 13/13 | 815/818, 9/9, 13/13 |
| public smartdata R / P | 0,528 / 0,812 | 0,527 / 0,817 |
| public mapa R / P | 0,484 / 0,431 | **0,461 / 0,423** |
| public e3jsi R / P | 0,884 / 0,728 | 0,894 / 0,731 |
| public urchade R / P | 0,831 / 0,689 | 0,842 / **0,685** |
| public nobody R / P | 0,910 / 0,762 | 0,941 / 0,783 |
| public nym R / P | 0,729 / 0,788 | 0,765 / 0,862 |
| public medical R / P | 0,932 / 0,717 | **0,940** / 0,805 |
| public grascco R / P | 0,735 / 0,649 | 0,726 / 0,713 |
| public kiji R / P | 0,852 / 0,819 | 0,894 / 0,824 |
| public silver R / P | 0,645 / 0,597 | 0,646 / 0,604 |
| Finanz gretel R / P | 0,700 / 0,307 | 0,683 / 0,321 |
| Finanz gretel Namen / Firmen / Straßen | 0,817 / 0,722 / 0,418 | 0,815 / 0,690 / 0,369 |
| Finanz syntriq R / P, Personen | 0,948 / 0,538, 0,946 | 0,948 / 0,549, 0,945 |
| Finanz easyoctopus R / P, Personen | 0,891 / 0,814, 0,844 | 0,883 / 0,813, **0,812** |

- Kliniken: wirkt. medical-Recall erstmals über Cato 1.1 (0,940 gegen 0,932, Präzision +8,8). grascco noch −0,9.
- easyoctopus Personen: 1 statt 2 Personen verloren.
- Neu schlechter: mapa (R −2,3, P −0,8), LER-Präzision −0,2, urchade-Präzision −0,4.
- Nur ein Seed mit Modell.

Regel: **nicht erfüllt** (Präzision LER, mapa, urchade; Personen easyoctopus, gretel, syntriq).

Entscheidung: **nicht übernehmen.** Über fünf Läufe gleicht jeder Gewinn auf den neuen Quellen einen kleinen Verlust
woanders aus; LER dev als Auswahl lässt nur Modelle durch, die auf LER gleichauf liegen. Weiteres Nachtraining auf
Kaggle mit öffentlichen Daten wird nicht empfohlen. Übernehmen: der Adress-Fix (Regel statt Modell, wirkt mit Cato 1.1).

## Ziel > 99 % Recall: Regeln und neue Daten (27.11.2026)

Regeln (Commit 36a8625), gemessen mit Cato 1.1, maskierter Recall vorher → nachher:
medical 0,932 → 0,988, easyoctopus 0,891 → 0,980, syntriq 0,948 → 0,976, nobody 0,910 → 0,951, kiji 0,852 → 0,896,
urchade 0,831 → 0,881, nym 0,729 → 0,847, gretel 0,700 → 0,756; LER und Gerichte unverändert. Präzision (Untergrenze)
meist ±1 Punkt, e3jsi −2,2 und easyoctopus −1,8: die neuen Treffer ohne Gold sind dort fast alle echte Kennnummern
(Pass-, Ausweis-, Versicherungsnummern, IBAN), die der Datensatz nicht labelt.

Neue offene Daten (Recherche eines Subagenten, Lizenzen geprüft; `datasets/public/README.md`,
`THIRD_PARTY_NOTICES.md`): MobIE (DFKI, CC BY 4.0, gold), gheim-ch-pii (CC BY 4.0, Schweizer Urteile, Parlament,
Geschäftsdokumente, silver, nur Personen), EasyOctopus Tickets (Apache-2.0, nur Test). Verworfen: ai4privacy
200k/300k/400k/500k (NC oder eigene Lizenz), openpii-1.5m (Lizenzangabe widersprüchlich: Tag „other“, Card „CC BY 4.0“
– vor Nutzung schriftlich klären), WikiNER/Wikipedia (CC BY-SA), Babelscape (NC), WikiANN (Lizenz unklar).

Cato 1.1 mit den neuen Regeln auf den neuen Tests: gheim 0,753 (Personen 0,765), MobIE 0,551 (Orte 0,826,
Firmen 0,396), Tickets 0,708 (Personen 0,75). Echte Texte zeigen die Lücke bei Namen deutlich.

Lauf 6 (Cato 1.7): wie Lauf 5, dazu mobie und gheim, 3.000 Dokumente je Quelle.

### Ergebnis Lauf 6: Cato 1.7 (Kaggle Version 8, fertig 27.11.2026 ca. 14:10)

Version 7 brach bei beiden Seeds sofort mit spaCy-Fehler E024 ab. Ursache: verstümmelte MobIE-Tweets („S törung …
W ichenstörung“), deren Spannen der NER-Übergangsautomat nicht erreichen kann. Seit Commit 687cb96 überspringt
`ner_train.py` solche Beispiele einzeln (Lauf 6: je Seed 1 Beispiel). Version 8 ohne Fehler, ca. 3 h.
26.317 public-Dokumente (je Quelle bis 3.000, dazu mobie und gheim), Lernrate 0,0001, LER doppelt.

| Epoche (LER dev P / R / F1) | s24 | s7 |
|---|---|---|
| Cato 1.1 (Start) | 0,846 / 0,643 / 0,730 | 0,846 / 0,643 / 0,730 |
| 1 | 0,851 / 0,634 / 0,727 | 0,852 / 0,634 / 0,727 |
| 2 | 0,851 / 0,634 / 0,727 | 0,851 / 0,635 / 0,728 |
| 3 | 0,853 / 0,638 / 0,730 | **0,857 / 0,638 / 0,731** |
| 4 | **0,853 / 0,639 / 0,731** | 0,858 / 0,637 / 0,731 |

Beide Seeds mit Modell (s24 Epoche 4, s7 Epoche 3). Vergleich mit Cato 1.1, beide mit den Recall-Regeln:

| Messung (maskierter Recall / Präzision ≥) | Cato 1.1 | Cato 1.7 s24 | Cato 1.7 s7 | Abstand zu 99 % (bester) |
|---|---|---|---|---|
| LER P / R / F1 | 0,917 / 0,775 / 0,840 | 0,916 / 0,777 / 0,841 | 0,918 / 0,776 / 0,841 | −21,3 |
| LER Fehltreffer öffentliche Referenzen | 21 | 20 | 19 | |
| Gerichte Personen / Firmen / Orte | 814/818, 9/9, 13/13 | 815/818, 9/9, 13/13 | 815/818, 9/9, 13/13 | Personen 99,6 % ✓ |
| smartdata | 0,529 / 0,812 | 0,518 / 0,823 | 0,518 / 0,823 | −46,1 |
| mapa | 0,484 / 0,431 | **0,461 / 0,426** | **0,448 / 0,417** | −50,6 |
| e3jsi | 0,884 / 0,706 | 0,891 / 0,709 | 0,889 / 0,709 | −9,9 |
| urchade | 0,881 / 0,687 | 0,887 / 0,683 | 0,887 / 0,683 | −10,3 |
| nobody | 0,951 / 0,754 | 0,958 / 0,772 | 0,955 / 0,772 | −3,2 |
| nym | 0,847 / 0,803 | 0,872 / 0,871 | 0,872 / 0,872 | −11,8 |
| medical | 0,988 / 0,715 | **0,995** / 0,802 | **0,995** / 0,801 | ✓ |
| grascco | 0,749 / 0,640 | 0,746 / 0,712 | 0,750 / 0,708 | −24,0 |
| kiji | 0,896 / 0,824 | 0,941 / 0,831 | 0,939 / 0,831 | −4,9 |
| silver | 0,645 / 0,584 | 0,645 / 0,589 | 0,645 / 0,591 | −34,5 |
| mobie | 0,551 / 0,908 | 0,539 / 0,921 | 0,537 / 0,924 | −45,1 |
| gheim (echte CH-Texte) | 0,753 / 0,465 | 0,781 / 0,475 | 0,780 / 0,476 | −20,9 |
| ticket | 0,708 / 0,750 | 0,708 / 0,761 | 0,708 / 0,761 | −28,2 |
| Finanz gretel | 0,756 / 0,312 | 0,745 / 0,331 | 0,744 / 0,329 | −23,4 |
| gretel Namen / Firmen / Straßen | 0,825 / 0,722 / 0,550 | 0,823 / 0,697 / 0,525 | 0,823 / 0,695 / 0,521 | |
| Finanz syntriq, Personen | 0,976 / 0,539, 0,952 | 0,976 / 0,553, 0,951 | 0,976 / 0,552, 0,952 | −1,4 |
| Finanz easyoctopus, Personen | 0,980 / 0,796, 0,844 | 0,977 / 0,795, **0,812** | 0,977 / 0,795, **0,812** | −1,0 |

Seeds liegen fast überall innerhalb von 0,005: Gewinne und Verluste sind stabil.

- Gewinne: medical 0,995, kiji +4,5, nym +2,5 (Präzision +6,9), gheim +2,8, nobody, e3jsi; Präzision auf
  medical, grascco, nym, gheim, mobie, gretel, syntriq deutlich höher.
- Verluste: mapa −2,3/−3,6 (Präzision −0,5/−1,4), smartdata −1,1, mobie −1,2 (trotz Training darauf), gretel −1,1
  (Firmen −2,5, Straßen −2,5), easyoctopus eine Person weniger (wie Lauf 3–5).

Regel: **nicht erfüllt** (Präzision mapa, urchade −0,4, LER s24 −0,1; Personen easyoctopus −3,2, gretel −0,2).

Entscheidung: **nicht übernehmen.** Gleiches Muster wie Lauf 4 und 5. Übernommen (auf main, 0051b3a) sind die
Regeln; sie bringen mehr als jedes Nachtraining.

Was bis 99 % fehlt: Kennnummern, Kontakt- und Kontodaten sind mit den Regeln nahe dran (medical 0,99, syntriq 0,98,
easyoctopus 0,98). Die großen Lücken sind (1) Namen in echten Texten (gheim 0,78, LER Personen 0,90, Tickets
Personen 0,75), (2) Firmen (LER 0,52, MobIE 0,40, gretel 0,72) und (3) Kategorien, die nicht sensibel sein müssen
(öffentliche Stellen, Daten, allgemeine Orte: smartdata, mapa, mobie, silver). Ohne Festlegung, was als sensibel
zählt, ist der Abstand bei (3) nicht sinnvoll messbar.

## Sensibler Recall (Festlegung 27.11.2026)

Als sensibel zählt alles außer Firmen, öffentlichen Stellen, Orten, Daten und Uhrzeiten, Beträgen sowie Bank- und
Praxiskennungen (BIC, BSNR); bei smartdata und MobIE (Nachrichten, Verkehrsmeldungen) auch Straßen. Das Ziel
> 99 % gilt für den sensiblen Recall (`finance_data.py` / `public_pii.py eval`, Zeile „sensitive recall“ je Quelle
und „all“ über alle Quellen).

Cato 1.1 mit den Recall-Regeln (main, 0051b3a):

| Quelle | sensibler Recall | Quelle | sensibler Recall |
|---|---|---|---|
| medical | **0,996** | nym | 0,877 |
| syntriq | 0,976 | grascco | 0,888 |
| easyoctopus | 0,978 | gheim (echte CH-Texte) | 0,788 |
| e3jsi | 0,975 | gretel | 0,771 |
| nobody | 0,970 | mobie | 0,714 |
| urchade | 0,959 | ticket | 0,708 |
| kiji | 0,945 | mapa | 0,557 |
| silver | 0,916 | smartdata | 0,900 |
| **alle public zusammen** | **0,914** (1.902 von 21.997 verpasst) | **alle Finanz zusammen** | **0,952** (452 von 9.331) |

Cato 1.7 s7 statt 1.1 (gemessen noch ohne die Straßen-Ausnahme): public zusammen 0,898 → 0,909 (+1,1 Punkte),
Finanz 0,952 → 0,951. Das Nachtraining bringt also gut einen Punkt, die Regeln brachten ein Vielfaches.

Größte verbleibende Lücken (verpasste sensible Stellen, Cato 1.1): gheim Personen 579, nym Adressen 258, gheim
Adressen 239, nym Personen 159, syntriq Personen 142, gretel Straßen 127, kiji Adressen 101, gretel Namen 93, nym
Benutzernamen 84, urchade Personen 70. Kennnummern sind bis auf wenige Reste erledigt; was fehlt, sind **Namen und
Adressen** – vor allem in echten Texten (gheim) und in Formaten ohne Hinweiswort (Tabellen, CSV, Chats, ausländische
Adressen).

## Fehleranalyse sensibler Recall und Regeln Runde 2 (27.11.2026)

Verpasste sensible Stellen (Cato 1.1 + Regeln Runde 1), nach Muster: Personen 1.227, Adressen 799.
- Personen: einzelnes Wort 588 (davon gheim 281, meist Richter und Gerichtsschreiber im Schweizer Rubrum:
  „Gerichtsschreiberin Meier-Wiesner“), voller Name im Fließtext 238, Tabellen/CSV 142, Formularfeld ohne bekanntes
  Label 78 („PATIENT_NAME=“, „Mitarbeitender:“), Platzhalter 74 („X.________“, „[Arbeitgebername]“: keine
  Personendaten, Rauschen im Gold), fremde Schrift 39 (gheim enthält auch thailändische, arabische, russische
  Absätze), kleingeschrieben 38, nach Rolle/Titel 30.
- Adressen: ohne Hausnummer 351 (gheim: Wohnorte „à Pampigny“), Hausnummer zuerst 223, deutsches Format 128
  (oft ausländische Straßennamen: „Duukbaan 94“, „Birkedommervej 47“), ausländisch 94 („Apt 711“, „Calle …“).

Neue Regeln: Schweizer Gerichtsrollen (Bundes-/Ersatz-/Sozialversicherungsrichter, Gerichtsschreiber,
Fürsprecher), weitere Formularfelder (auch klein und in fremder Schrift nach „von:“/„Name:“), Unterschriften nach
Grußformel und „gez.“, Namensspalten in Tabellen und CSV, ausländische Straßen (vorne oder hinten Hausnummer,
„Apt 711“).

Messung (Cato 1.1), sensibler Recall: public zusammen 0,914 → **0,930**, Finanz 0,952 → **0,966**; gretel
0,771 → 0,839, gheim 0,788 → 0,832, nym 0,877 → 0,913, syntriq 0,976 → 0,984, nobody 0,970 → 0,978, kiji 0,945 →
0,952. LER P 0,917 → 0,916 (Personen-Präzision 0,904 → 0,902), Recall gleich; Gerichte gleich. Präzision sonst
nym −1,4, gheim −1,1, medical −0,7, smartdata −0,6, gretel +1,4. Tests 423 grün.
