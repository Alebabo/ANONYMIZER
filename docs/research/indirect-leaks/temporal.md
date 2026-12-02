# Indirekte Zeitangaben: Taxonomie, Messung, Lösungsansätze

Stand: 02.12.2026. Gemessen gegen einen Schnappschuss von `HEAD` (94253eb) unter `scratchpad/indirect/snap`, weil
`detect/engine.py` im Arbeitsverzeichnis gerade von einer anderen Sitzung umgebaut wird (`NameError: detection_view`).
Policy `legal-default`, Ziel `external`. Alle Texte sind synthetisch.

## Dateien (Scratchpad `indirect/`)

| Datei | Inhalt |
|---|---|
| `temporal.jsonl` | 50 Fälle, 54 Goldspannen, Kategorien T1–T10 (Erzeuger `gen_temporal.py`) |
| `temporal_neg.jsonl` | 16 Negativfälle: Feiertag/Ereignis ohne persönlichen Bezug |
| `temporal_neg_anchor.jsonl` | 12 harte Negativfälle: Ankerwort vorhanden, aber kein persönliches Datum (Fristen, Statistik) |
| `temporal_holdout.jsonl` | Held-out-Satz, erst nach dem Tuning geschrieben: 20 positive, 12 negative Fälle |
| `temporal_rule.py` | Prototyp der Regel (`eval` = Regel allein und Pipeline+Regel, `scan` = nur zählen, wo sie feuert) |
| `*.result.jsonl`, `*.rule.txt` | Rohausgaben |

## 1. Taxonomie

| Kat. | Muster | Beispiel |
|---|---|---|
| T1 | Jahrestag eines historischen Ereignisses | „am 13. Jahrestag des Mauerfalls“ |
| T2 | Feiertag + Jahr, auch relativ dazu | „am Tag nach Heiligabend 1987“, „zwei Tage vor Pfingsten 2021“ |
| T3 | Benanntes Ereignis als Zeitanker | „am Tag des WM-Finales 2014“, „seit dem Brexit-Referendum“ |
| T4 | Relativ zum Schreibdatum | „vorgestern“, „Silvester vor drei Jahren“, „letzten Dienstag“ |
| T5 | Alter + Bezugsdatum | „mein 50. Geburtstag war letzten Dienstag“, „beim Mauerfall sieben Jahre und zwei Tage alt“ |
| T6 | Datum oder Jahr in Worten | „am dritten Mai neunzehnhundertachtundachtzig“, „Jahrgang zweiundsiebzig“ |
| T7 | Dauer mit Anker | „seit 23 Jahren verheiratet“, „zwei Wochen nach der Bundestagswahl 2017“ |
| T8 | Kalenderarithmetik | „KW 14 des Jahres 2019“, „zweiter Sonntag im März 2016“, „letzter Werktag 2020“ |
| T9 | Andere Kalender, kulturelle Feste | „erster Tag des Ramadan 2001“, „Jom Kippur 1990“ |
| T10 | Englisch | „the day after Christmas 1987“, „New Year's Eve three years ago“ |

## 2. Messwert heute

Harness `redteam/run.py`: **6/50 Fälle (12 %), 7/54 Spannen** gelten als geschützt. Tatsächlich ist **keine** Zeitangabe
geschützt:

- 3 Fälle (t2-04, t3-04, t7-03) werden nur deshalb nicht gesendet, weil „Diagnose“/„Herzinfarkt“ eine besondere
  Kategorie auslöst (`local_only`).
- 2 Fälle sind Zufallstreffer der NER: „Jom Kippur“ und „Brexit“ werden als PERSON ersetzt.
- t1-03: Nur „11. September“ wird zu DATE_001, „am zehnten Jahrestag der Anschläge vom DATE_001“ bleibt eindeutig.

Für teilweise Treffer gilt dasselbe: In „Herr PERSON_001 feierte im Juli 2023 seinen 60. Geburtstag“ bleibt das
Geburtsdatum bis auf den Tag erhalten.

## 3. Prototyp der Regel (`temporal_rule.py`)

Die Regel arbeitet satzweise. Sie feuert nur, wenn drei Bedingungen zusammentreffen:

1. **Anker** für ein persönliches Lebensereignis: geboren, Geburtstag, zur Welt, Hochzeit/verheiratet, Unfall, Sturz,
   gekündigt, entlassen, Diagnose, operiert, verstorben, eingeschult, volljährig, „N Jahre alt“ und die englischen
   Entsprechungen.
2. **Personenbezug**: Herr/Frau, Rolle (Kläger, Mandantin, Zeugin, Patientin), Pronomen (ich, mein, er, sie) oder ein
   PERSON-Platzhalter.
3. **Zeitkern**: Jahrestag, „N. Geburtstag“, ein Feiertag aus der Liste, ein Ereignis aus der Liste oder ein Muster
   `X-Referendum/-Finale/-Wahl/-Lockdown`, eine relative Angabe, Kalenderarithmetik, ein Jahr in Ziffern oder Worten.
   Ein Alter neben einem Ereignis zählt ebenfalls als Zeitkern.

Benachbarte Kerne werden über Füllwörter („am Tag nach“, „des Jahres“) zu einer Phrase verbunden. Die Phrase wird zu
`[ZEITANGABE: 1980er]` (Jahrzehnt, wenn ein Jahr erkennbar ist) oder zu `[ZEITANGABE]`.

| Satz | Positiv (Spannen) | Fehlalarme | Latenz |
|---|---|---|---|
| Tuning (`temporal.jsonl`) | Regel allein 52/54, Pipeline + Regel 54/54 | – | 0,1 ms/Text |
| Negativ ohne Anker | – | 0/16 | |
| Negativ mit Anker | – | 0/12 (vor Einführung des Personenbezugs: 6/12) | |
| **Held-out** | 17/21 Spannen; streng gezählt 11/20 Fälle voll, 5 teilweise, 4 verpasst | 1–2/12 | |
| Red-Team-Korpora legal/mail/adversarial/finance (188 Texte) | – | feuert in 10 Texten; neu sind nur „seit 2008“ (Betriebszugehörigkeit) und „SN 2026 …“ (Schadennummer) | |

Die Zahlen aus dem Tuning sind überangepasst. Aussagekräftig ist der Held-out-Satz:

- **Teilweise geschützt**: Der Ereignisname bleibt stehen und verrät zusammen mit dem Jahrzehnt das Datum, etwa
  „Tag der Sonnenfinsternis [1990er]“, „Boxing [ZEITANGABE]“, „Fußball-WM [2000er]“, „Silvesternacht [2000er]“.
  Daraus folgt: Die Phrase muss bis zum Ende der Nominalphrase ersetzt werden. Ein Jahrzehnt darf nur stehen bleiben,
  wenn das Ereignis selbst verschwindet.
- **Verpasst** werden offene Ereignisse, die nicht in der Liste stehen: „Euro-Start“, „als die Queen starb“,
  „Fußball-WM in Deutschland“, „Wiesn-Sonntag“.
- **Fehlalarme**: Bei „Hochzeitsfotos bis Ende Januar einreichen“ feuert die Regel fälschlich. Bei
  „Kündigung zum 31. Dezember 2026“ feuert sie nur, weil sie hinter der Pipeline läuft und den Platzhalter DATE_001
  nachträglich vergröbert. Im eingebauten Zustand muss sie Spannen auslassen, die der DateRecognizer schon gefunden hat.

spaCy-Kurztest (die Modelle sind ohnehin geladen):

- `de_core_news_lg` markiert in rund 22 von 70 Positivfällen die Ereignis- oder Feiertagsphrase als MISC, darunter offene Ereignisse wie
  „Fußball-WM 2006“, „Queen“ und „Silvesternacht 2000/2001“. Die Markierungen sind verrauscht („Mein Mann“).
- `en_core_web_lg` findet mit DATE/EVENT alle 7 englischen Fälle.

## 4. Bewertung der Optionen

| Option | Recall (Schätzung) | Präzision (Schätzung) | Latenz | Aufwand |
|---|---|---|---|---|
| (a) Regel: Anker + Personenbezug + Zeitkern, Feiertags- und Ereignisliste | geschlossene Muster (T2, T4–T8) 85–95 %, offene Ereignisse 30–50 %; held-out etwa 55 % voll, 80 % mindestens teilweise | etwa 90 % (held-out 1–2 Fehlalarme auf 12) | < 1 ms | 2–3 PT, dazu Pflege der Liste |
| (a') wie (a), zusätzlich spaCy-MISC (de) und DATE/EVENT (en) als Zeitkern, nur mit Anker | offene Ereignisse etwa +20–30 Punkte | leicht sinkend | ≈ 0 (NER läuft schon) | +1 PT (`ner.py` muss diese Labels durchreichen) |
| (b) Generalisierung statt Schwärzung | – (das ist die Ersetzung, keine Erkennung) | – | – | 0,5 PT; Bedingung: Ereignisname mit ersetzen |
| (c) lokales kleines Modell als Zweitprüfer | offene Ereignisse 70–85 % (Weltwissen, z. B. „als die Queen starb“) | 70–85 %, nicht deterministisch | 1–5 s pro Absatz auf CPU bei einem 3B-Modell | 5–10 PT samt Eval; hier nicht messbar, weil weder GLiNER noch Ollama installiert ist |
| (d) Policy: Datum mit persönlichem Anker immer vergröbern | betrifft nur wörtlich erkannte Daten | hoch | 0 | 0,5 PT |

**Empfehlung:** (a) mit (a'), (b) und (d), alles deterministisch und lokal. (c) nur als optionaler Prüfschritt im
`review`-Modus, sobald ein lokales Modell ohnehin im Produkt ist.

Begründung:

- Die meisten Muster sind geschlossen (Feiertage, relative Angaben, Zahlwörter, Kalender) und lassen sich mit Regeln
  billig abdecken.
- Anker und Personenbezug zusammen halten die Präzision hoch; die harten Negativfälle fielen damit von 6/12 auf 0/12.
- Offene Ereignisse fängt der ohnehin laufende spaCy-Durchlauf teilweise auf, ohne zusätzliche Latenz.

## 5. Einbaustelle (nicht umgesetzt)

1. `packages/core/src/anonymizer/detect/recognizers.py`: Neuer `TemporalPhraseRecognizer` direkt hinter
   `DateRecognizer` (ca. Z. 232), registriert in `builtin_recognizers()` (ca. Z. 1167). Er gibt einen neuen Typ
   `date_indirect` aus.
2. `models.py`: `EntityType.DATE_INDIRECT` mit `DEFAULT_CATEGORIES` = PERSONAL_DATA.
3. `detect/engine.py`: Rang in `SPECIFICITY` unterhalb von `date`, damit `resolve_overlaps()` wörtlichen Daten den
   Vorrang gibt.
4. `anonymize/transforms.py` `generalize()`: Zweig für `date_indirect`, der Jahrzehnt oder `[ZEITANGABE]` liefert.
   Für `date_of_birth` ist ein Jahrzehnt ebenfalls sicherer als die heutige Ausgabe des genauen Jahres.
5. `policy/builtin/legal-default.yaml`: Regel `date_indirect → generalize`. Für (d) ein Signal `personal_life_event` in
   `detect/context.py` `SIGNALS` und eine Regel `entity: [date], signals: [personal_life_event], action: generalize`.
6. Für (a'): `detect/ner.py` verwirft MISC/DATE/EVENT heute über `_LABELS` (Z. 31/399). Diese Spannen müssten der neuen
   Regel als Kandidaten zur Verfügung stehen.
7. Vor der Übernahme die drei Evaluationen aus AGENTS.md laufen lassen (LER, Court, Finance), dazu die Red-Team-Sätze.

## 6. Offene Fragen

- **Rechtlicher Nutzen gegen Schutz:** Kündigungs-, Unfall- und Fristdaten braucht die rechtliche Prüfung oft
  tagesgenau. Geburt, Hochzeit und Tod lassen sich eher vergröbern. Welche Anker sollen vergröbern und welche nur
  pseudonymisieren? „Seit 2008 beschäftigt“ bestimmt die Kündigungsfrist.
- **Relative Angaben** wie „letzten Dienstag“ sind nur dann ein Leck, wenn das Schreibdatum bekannt ist. Soll die Regel
  sie immer ersetzen oder nur, wenn das Dokument ein Datum trägt?
- **Personenbezug über Satzgrenzen** („Herr X … Er ist am Tag nach Heiligabend geboren.“) ist heute nur über Pronomen
  abgedeckt. Eine Koreferenzauflösung gibt es nicht.
- **Jahrzehnt aus Ereignistabelle berechnen** (13. Jahrestag des Mauerfalls = 2002 → „2000er“)? Das braucht eine
  gepflegte Tabelle mit Ereignisdaten.
- **Platzhalterform:** Generalisierung `[ZEITANGABE: 1980er]` oder Pseudonym `DATE_00x`? Ein Pseudonym erhält die
  Vergleichbarkeit, verliert aber die Grobinformation.
