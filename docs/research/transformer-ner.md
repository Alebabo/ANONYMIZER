# Transformer statt CNN als deutsche NER (Experiment)

Stand: 26.11.2026, Branch `feature/transformer-ner`. Ergebnisse: siehe „Ergebnisse“ (Kaggle, T4).

## Frage

Cato 1.1 ist eine spaCy-Pipeline mit CNN-Tok2Vec (Breite 96, Tiefe 4, 20.000 Vektorzeilen). Drei weitere
Trainingsläufe hoben den Firmen-Recall nicht (LER-Test 0,52, Ziel ≥ 0,65 bei Präzision ≥ 0,90,
`org-ner-results.md`). GLiNER scheiterte zero-shot an der Abgrenzung Firma/Behörde (`gliner-results.md`); das
spricht nicht gegen ein **feinjustiertes** Transformer-Modell, das dieselben Labels und Konventionen lernt wie Cato.

Frage: Hebt ein feinjustierter deutscher Encoder (`deepset/gbert-base`, MIT, 110 M Parameter) Firmen- und
Personen-Recall, ohne Präzision zu verlieren, auf denselben Daten und mit denselben Regeln?

## Aufbau

- `packages/core/scripts/tf_train.py`: Token-Klassifikation (BIO für PER, ORG, LOC, MISC). Daten kommen aus
  `ner_train.collect()`, also exakt der Cato-Mix (LER, Gerichtsentscheidungen, GermEval, MultiCoNER,
  `datasets/public`, synthetische Support-Texte); fehlende Tokens („-“) bleiben aus dem Loss. Tokenisierung mit
  Cato, damit Training und Laufzeit dieselben Wörter sehen. Modellauswahl wie bei Cato auf LER dev mit der kompletten
  Pipeline.
- `packages/core/src/anonymizer/detect/hf_ner.py`: tauscht in der Cato-Pipeline nur die Komponente `ner`.
  Tagger, Morphologizer und alle Regeln danach (Behörden, Bereinigung, Unterschriftszeilen, Chat) bleiben gleich;
  die Messung vergleicht also nur die NER. Aktivieren: `ANONYMIZER_NER_MODEL_DE="<cato-1.1>+<hf-ordner>"`.
  Lange Texte in Fenstern von 512 Subwords mit 128 Überlappung; je Wort zählt das Fenster, in dem es am weitesten
  vom Rand liegt.
- Neue öffentliche Trainingsdaten (Hugging Face, `datasets/public/README.md`): nobody-pii-synth-de (Apache-2.0),
  nym-pii-multilingual-data DE-Teil (MIT), medical-pii-multilingual DE (Apache-2.0).
- `notebooks/tf_train_kaggle.ipynb`: Training und Messung auf Kaggle/Colab-GPU.

## Aufwand

Voller Datenmix: 45.860 Beispiele, 54.689 Fenster à höchstens 256 Subwords, 6,7 Mio. Subword-Tokens. Laptop-CPU
(i5-1145G7, 4 Kerne): ca. 10 s pro Schritt (Batch 16), 3.419 Schritte pro Epoche, also ca. 9,5 h pro Epoche.
Darum Training auf GPU.

Nach 100 Schritten (3 % einer Epoche, CPU) LER-dev-F1 0,496 auf 100 Dokumenten: nur ein Funktionstest, kein Ergebnis.

## Abnahme

Wie bei Cato (AGENTS.md, STATUS.md): Test-Splits mit `ler_data.py`, `court_data.py`, `finance_data.py`,
`public_pii.py`; übernehmen nur, wenn Präzision und Personen-Recall nicht sinken. Zusätzlich messen: Latenz auf CPU
pro Dokument gegen Cato und Speicherbedarf (gbert-base ca. 420 MB in float32; ONNX/int8 als nächster Schritt).

## Ergebnisse (26.11.2026)

Ein Notebook-Lauf auf Kaggle (Tesla T4): Cato 1.1 als Vergleich, dann `gbert-base` mit Seed 24 und 7 und
`gelectra-base` mit Seed 24, je 3 Epochen (10.299 Schritte, ca. 25 min pro Lauf auf T4, nicht 9,5 h wie auf CPU).
Alle Läufe ohne Fehler. Messung mit der kompletten Pipeline auf den Test-Splits; die Transformer ersetzen nur `ner`.

| Messung | Cato 1.1 | gbert s24 | gbert s7 | gelectra s24 |
|---|---|---|---|---|
| LER Präzision | 0,917 | 0,925 | 0,925 | 0,923 |
| LER Recall | 0,775 | 0,803 | 0,787 | 0,792 |
| LER F1 | 0,840 | 0,860 | 0,850 | 0,852 |
| LER Fehltreffer auf öffentlichen Referenzen | 21 | 14 | 12 | 18 |
| LER Rechtsprechung (RS) / Gerichte (GRT) / Gesetze (GS) gefunden | 0,964 / 0,972 / 0,919 | gleich | gleich | gleich |
| Gerichtsentscheidungen: Personen | 814/818 | 817/818 | 817/818 | 817/818 |
| Gerichtsentscheidungen: Firmen | 9/9 | 9/9 | 9/9 | 9/9 |
| Gerichtsentscheidungen: Orte | 13/13 | 12/13 | 13/13 | 11/13 |
| Gerichtsentscheidungen: alles | 0,995 | 0,998 | 0,999 | 0,997 |
| public smartdata R / P | 0,528 / 0,812 | 0,593 / 0,817 | 0,577 / 0,850 | 0,571 / 0,836 |
| public mapa R / P | 0,484 / 0,431 | 0,552 / 0,465 | 0,578 / 0,470 | 0,519 / 0,458 |
| public e3jsi R / P | 0,884 / 0,728 | 0,894 / 0,737 | 0,897 / 0,738 | 0,899 / 0,736 |
| public urchade R / P | 0,831 / 0,690 | 0,825 / 0,701 | 0,819 / 0,701 | 0,824 / 0,703 |
| public nobody R / P | 0,910 / 0,760 | 0,958 / 0,771 | 0,958 / 0,772 | 0,959 / 0,773 |
| public nym R / P | 0,708 / 0,785 | 0,770 / 0,887 | 0,770 / 0,890 | 0,770 / 0,891 |
| public medical R / P | **0,900** / 0,718 | **0,821** / 0,776 | **0,821** / 0,782 | **0,821** / 0,788 |
| Finanz gretel R / P | 0,697 / 0,306 | 0,715 / 0,322 | 0,697 / 0,316 | 0,717 / 0,331 |
| Finanz gretel Namen | 0,817 | 0,828 | **0,806** | 0,834 |
| Finanz gretel Firmen | 0,722 | 0,695 | 0,686 | 0,704 |
| Finanz syntriq R / P | 0,948 / 0,540 | 0,956 / 0,547 | 0,955 / 0,544 | 0,956 / 0,554 |
| Finanz syntriq Personen | 0,946 | 0,968 | 0,966 | 0,968 |
| Finanz easyoctopus R / P | 0,891 / 0,814 | 0,891 / 0,832 | 0,891 / 0,829 | 0,887 / 0,822 |
| Finanz easyoctopus Personen | 0,844 | 0,875 | 0,875 | 0,844 |
| Zeit Gerichts-Test (56 Dok., T4) | 28,7 s | 77,0 s | 75,6 s | 76,3 s |

public: maskierter Recall, Präzision als Untergrenze (`public_pii.py`). Die LER-Auswertung gibt Firmen und Orte nicht
einzeln aus; das Firmen-Ziel (LER-Recall ≥ 0,65) ist damit nicht direkt prüfbar.

Seeds gegen Gewinn (gbert s24 gegen s7):

- Präzision: überall höher als Cato, in beiden Seeds gleich (LER +0,008, public und Finanz durchgehend). Stabil.
- LER-Recall: Gewinn +0,012 bzw. +0,028, Seed-Abstand 0,016. Der Gewinn liegt in der Größenordnung des Seed-Rauschens.
- public smartdata, mapa, nobody, nym: Gewinne von 5–9 Punkten, Seed-Abstand höchstens 2,6. Echter Gewinn.
- public medical: −7,9 Punkte Recall in allen drei Läufen gleich. Echter, systematischer Verlust.
- Finanz-Namen (gretel): Seed 24 +1,1, Seed 7 −1,1. Hier ist der Seed-Abstand größer als der Gewinn.
- Firmen in Finanztexten (gretel): in allen drei Läufen 2–4 Punkte schlechter.

Bewertung nach der Regel „nur übernehmen, wenn Präzision und Personen-Recall nicht sinken“:

- Präzision: erfüllt, alle drei Läufe.
- Personen-Recall: gbert erfüllt sie nicht stabil (Seed 7 verliert Namen in gretel). gelectra erfüllt sie in einem
  Seed (Personen nirgends schlechter), ist aber nur einmal gelaufen.
- Unabhängig von der Regel: Recall auf medizinischen Texten −7,9 Punkte bei allen Transformern; Firmen in
  Finanztexten schlechter; Laufzeit ca. 2,7× länger schon auf GPU.

Entscheidung: **nicht übernehmen.** Cato 1.1 bleibt. Weiter nur mit gelectra (zweiter Seed) und erst, wenn der
Verlust auf medizinischen Texten erklärt und behoben ist.

## Offen

- Medizinischer Verlust: Welche Arten (Personen, Orte, Daten?) fehlen in `public medical`? Ursache vor jedem
  weiteren Lauf klären.
- gelectra mit zweitem Seed (z. B. 7), bevor eine Übernahme erwogen wird.
- LER-Auswertung um Recall je Typ (PER, ORG, LOC) erweitern, damit das Firmen-Ziel messbar wird.
- Notebook: `MODELS` anlegen, bevor der erste Lauf `tee` aufruft (fehlt, wenn der Cato-Vergleich übersprungen wird);
  Kaggle entpackt `.gz`-Dateien im Dataset, die Skripte erwarten sie gepackt; `tail` in `measure()` schneidet die
  LER-Gesamtwerte ab.
- Bei späterem Gewinn: CPU-Latenz senken (ONNX-Export mit int8, oder Destillation in ein kleineres Modell).
