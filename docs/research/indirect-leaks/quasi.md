# Quasi-Identifikatoren und Kombinationsrisiko

Stand 02.12.2026. Nur Analyse und Prototyp im Scratchpad; Repo unverändert. Gemessen gegen eine Kopie von HEAD
`94253eb` (`git archive` nach `indirect/head/`), weil `detect/engine.py` im Arbeitsbaum während der Messung von der
parallelen Sitzung geändert wurde und nicht importierbar war (`NameError: detection_view`).

Dateien (alle unter `C:\Users\User\AppData\Local\Temp\claude\C--Users-User-ANONYMIZER\08daeb5d-3775-41ca-8d78-a9a31e96b0c2\scratchpad\indirect\`):
`quasi.jsonl` (48 Fälle, 128 Gold-Spannen), `gen_quasi.py`, `quasi.result.jsonl`, `eval_quasi.py`
(Kombinationsmetrik), `quasi_risk.py` (Prototyp), `eval_proto.py` (Messung Prototyp).

## 1. Taxonomie und Ist-Messung

Gold = Bestandteile, die nur zusammen identifizieren. 36 Merkmalsklassen, gruppiert:

| Gruppe | Beispiele (synthetisch) |
|---|---|
| Amt/Funktion + Ort | Bürgermeister von Kleinkleckersdorf, Ortsvorsteher, Pfarrer in Ahrenshoop, Leiter des Ordnungsamts |
| Einzigartigkeit/Superlativ | „die einzige Kinderärztin in Hürth“, „älteste Einwohner von Nordstrand“, „erste Pilotin“, „only female partner“ |
| Beruf + Arbeitgeber + Abteilung | Chefarzt der Kardiologie am Kreiskrankenhaus Erbach, Teamleiter IT-Sicherheit der Volksbank …, Mathelehrer der 7b |
| Verein/Sport | Schatzmeister des TSV …, Torwart mit Rückennummer 1, Kapitänin + Olympiateilnehmerin 2024 |
| Gesundheit + Alter + Ort | 34-jähriger Kläger, Bad Wildungen, Morbus Fabry; 9-jährige mit Progerie; Spenderniere |
| Familie | Mutter der Fünflinge, Vater von Drillingen + Witwer + Feuerwehrkommandant, Witwe des Bäckermeisters |
| Wohnlage/Beschreibung | 3. OG, Hausnummer 12; Dachgeschoss links im Hinterhaus; grüne Villa mit Leuchtturm |
| Medien/Ereignis | Kläger aus dem Fernsehbericht vom März; Sturz vom Festwagen Rosenmontag 2025; Influencerin mit 1,2 Mio. Followern |
| Politik/Justiz | Landtagsabgeordneter, Partei, Wahlkreis; Vorsitzender Richter der 3. Großen Strafkammer |

Ergebnis `redteam/run.py`, Policy `legal-default`, Ziel `external`:

- Gold-Spannen entfernt: 31/128 (24 %). Nur 1/48 Fall komplett geschützt (q31, wegen „HIV“ als `local_only`).
- Kombination vollständig erhalten (alle Bestandteile im Ausgabetext): 20/48 (42 %); teilweise: 27; ganz entfernt: 1.
- Durchgerutscht nach Typ: ROLE 22/22, UNIQUENESS 8/8, AGE 5/5, ADDRESS_FRAGMENT 5/5, FAMILY 3/3, PROFESSION 5/6,
  EMPLOYER 5/9, PLACE 6/24 (Orte werden meist schon zu `LOCATION_001`; das bricht viele Kombinationen bereits).
- Entscheidung: 47× `allow`, 1× `local_only`. **Kein einziger Hinweis/Review** – das System weiß nicht, dass ein Risiko besteht.
- Nebenbefunde (Erkennung, nicht Quasi-ID): „Down-Syndrom“, „Progerie“, „Spenderniere“ werden nicht als Gesundheitsdatum
  (Art. 9) erkannt; „Morbus Fabry“ wird zu „Morbus PERSON_001“ (Zufallstreffer über NER); erfundene Kleinorte
  (Kleinkleckersdorf, Ostrhauderfehn, Lauterecken, Nordstrand) bleiben stehen; „2024“/„Mai“ ohne Tag bleiben (gewollt).

Einschränkung: Gold ist eine Einschätzung; ob „Bürgermeister von LOCATION_001“ noch identifiziert, hängt vom übrigen Text ab.

## 2. Stand der Forschung (kurz)

- **TAB** (Pilán, Lison, Øvrelid u. a., Computational Linguistics 48(4), 2022): 1.268 EGMR-Urteile, annotiert nach
  direkten Identifikatoren und Quasi-Identifikatoren; getrennte Recall-Maße (R_di, R_qi) plus gewichtete Präzision für
  den Nutzen. Kernbefund: Quasi-Identifikatoren sind die Mehrheit der zu maskierenden Spannen und unter Annotatoren
  strittig; NER-Systeme erreichen dort deutlich weniger Recall als bei Namen.
- **Kombinationsrisiko klassisch:** Sweeney (2000): PLZ + Geburtsdatum + Geschlecht identifizieren ~87 % der US-Bevölkerung;
  Rocher, Hendrickx, de Montjoye (Nat. Commun. 2019): 15 demografische Merkmale reichen für 99,98 %.
  k-Anonymität/l-Diversität (Sweeney 2002; Machanavajjhala 2007) sind für Tabellen definiert; für Freitext gibt es
  nur Näherungen (z. B. Sánchez/Batet: Informationsgehalt eines Terms über Web-Trefferzahlen, „C-sanitized“).
- **LLM als Angreifer:** Staab u. a. (ICLR 2024, „Beyond Memorization“): LLMs leiten Ort, Alter, Beruf aus
  unauffälligem Text mit hoher Trefferquote ab. Neuere Arbeiten (INTACT/„Truthful Text Sanitization Guided by Inference
  Attacks“ 2024; RAT-Bench 2026; Subject-level Inference ACL 2026: ~66 % Attribute nach NER-Anonymisierung weiter
  ableitbar) messen Risiko über einen Angreifer statt über Spannen. Pilán u. a. 2023 („Neural Text Sanitization with
  Privacy Risk Indicators“): Risiko-Indikatoren pro Spanne (LM-Wahrscheinlichkeit, Web-Suche, Klassifikator) als Entscheidungshilfe.
- **Recht:** Art. 4 Nr. 1 und Nr. 5 DSGVO, ErwG 26 („alle Mittel …, die nach allgemeinem Ermessen wahrscheinlich
  genutzt werden“, Kosten, Zeit, Technik). EuGH C-582/14 Breyer (2016) und EuGH C-413/23 P EDSB/SRB (2025): relative
  Sicht – entscheidend ist, ob der Empfänger mit vernünftigen Mitteln re-identifizieren kann. Für ein externes LLM mit
  Weltwissen und ggf. Websuche ist „Bürgermeister eines 800-Einwohner-Orts“ damit klar personenbezogen. EDPB-Leitlinien
  01/2025 zur Pseudonymisierung; WP29 Stellungnahme 05/2014 (Herausgreifen, Verknüpfen, Inferenz). § 203 StGB verlangt
  zusätzlich, dass das Mandatsgeheimnis nicht offenbart wird – auch eine Identifizierung über Umstände genügt.

## 3. Bewertung der Lösungsansätze

| Ansatz | Schutz | Nutzen für die KI | Fehlalarm/Präzision | Urteil |
|---|---|---|---|---|
| Einzigartigkeits-Trigger („einzige/erste/letzte/älteste“ + Nomen) | hoch, da fast immer identifizierend | Streichen kostet kaum Sinn | ohne Ausschlussliste viele FP („erste Instanz“, „letzten Jahren“) | übernehmen, mit Stoppliste |
| Amt/Funktion-Lexikon + Ort im selben Satz | hoch | Generalisieren („Amtsträger“) kann juristisch relevant sein (Amtshaftung, Befangenheit) | Rolle allein FP-trächtig („Vorsitzende Richter“, „Geschäftsführer der Beklagten“) → nur in Kombination werten | übernehmen als Merkmal, nicht als Entity |
| Ortsgröße als Faktor | mittel–hoch | Großstadt bleibt lesbar | gut; braucht Daten | Destatis Gemeindeverzeichnis (GV-ISys, dl-de/by-2-0), ~11.000 Gemeinden, offline, Lizenz in `THIRD_PARTY_NOTICES.md` |
| Generalisierungsstufen (Ort → Landkreis → Bundesland; Amt → Oberbegriff; Arbeitgeber → Branche; Alter → Band) | hoch | mittel: erhält Typ und Größenordnung, besser als Platzhalter `LOCATION_001` für die Sachprüfung | Risiko falscher Fakten, wenn Zuordnung (Ort→Kreis) fehlt | als Option, nicht Standard; zuerst nur Ort und Alter (deterministisch über Tabellen) |
| Risiko-Score pro Dokument + Warnung im Dashboard | indirekt (Mensch entscheidet) | voll erhalten | Fehlalarme kosten Aufmerksamkeit | **Standard** für `legal-default` |
| Policy „strikt“ (Review/Generalisieren bei hohem Score) | hoch | geringer | – | als `legal-strict` anbieten |
| LLM-Angreifer lokal (Inferenz-Test) | am besten belegt (Forschung) | – | teuer, lokales Modell nötig | später, als Mess-/Prüfwerkzeug, nicht im Pfad |

Prototyp `quasi_risk.py` (Regeln: 11 Merkmalsklassen mit Gewichten, Wertung nur ab 2 verschiedenen Klassen im selben
Satz; Orte aus LOCATION/ORGANIZATION-Detections plus Fallback „Präposition + Eigenname, kein Allerweltsnomen“
über `common_nouns_de.txt`; Großstadtliste als Platzhalter für Destatis; Stufen: medium ≥ 3,5, high ≥ 5):

- Positivfälle: 36/48 gewarnt (19 high, 17 medium). Verfehlt u. a. reine Wohnlage (q04, q27), Arzt + Ort + HIV (q31,
  dort greift aber schon `local_only`), Medienbezug ohne Rolle.
- 20 synthetische, harmlose Kanzleisätze („Der Kläger aus Berlin …“, „Der Notar hat beurkundet“, „Die erste Rate …“): 0 Fehlalarme.
- 56 Gerichtsentscheidungen (Test-Split, Gold-Orte): 7 Dokumente gewarnt (2 high, 5 medium), 19 von 12.528 Sätzen (0,15 %).
  Ein Teil davon ist echt („lebte bei seinen Eltern in Wilhelmshaven … Maßregelvollzug in Eickelborn“), ein Teil
  Fehlalarm („Deutscher Fernsehpreis“, „Vereinigte Staaten“).
- Vorbehalt: Lexika wurden an denselben 48 Fällen entwickelt (Überanpassung). Belastbar wird es erst mit einem
  getrennten Satz (z. B. TAB-QUASI-Spannen, englisch; deutsch: eigene Annotation von 100 Sätzen aus `datasets/courts`).

Empfehlung: Warnen statt automatisch schwärzen. Score und markierte Spannen im Dashboard (Chat und Traces) mit
Vorschlag „generalisieren“ per Klick; automatische Generalisierung nur in `legal-strict` und nur für Ort (über
Gemeindetabelle), Alter (Band) und Einzigartigkeitswort (streichen). Nebenbei die Gesundheitslexik erweitern
(Down-Syndrom/Trisomie, Progerie, Transplantationen, Spenderorgane) – das ist Art. 9 und gehört in `HEALTH`.

## 4. Einbaustelle im Code

1. **`detect/quasi.py` (neu)**: Merkmalsmuster wie im Prototyp, liefert `Signal`-Objekte (`qi_uniqueness`, `qi_role`,
   `qi_age`, `qi_address_fragment`, `qi_public`, `qi_family_rare`, `qi_detail`, `qi_institution`) über denselben
   Mechanismus wie `detect/context.py::find_signals` (Signale entscheiden nichts, passt zum bestehenden Grundsatz).
   Ortsgröße: `detect/data/gemeinden_de.tsv` (Destatis), Lookup für LOCATION-Detections → Attribut `population`.
   Keine neuen Entity-Typen: Quasi-Merkmale sind keine eigenständigen personenbezogenen Werte, sonst sinkt die
   gemessene Präzision auf LER/Gerichte.
2. **`classify/config.py`**: `QuasiRule`/`quasi: {weights, min_classes: 2, medium: 3.5, high: 5.0, scope: sentence}`
   in `ClassifierConfig` – Daten, deterministisch, wie `SignalRule`/`LinkRule`.
3. **`classify/engine.py::classify`**: nach `document:max` neuer Schritt: Sätze (Absatzgrenzen gibt es schon über
   `paragraph_breaks`) mit Signalen + LOCATION/ORGANIZATION-Detections bewerten; Ergebnis als
   `DocumentClassification.quasi_risk` (Score, Stufe, Spannen ohne Rohwert, analog `EntityClassification`),
   Grund `document:quasi_identifiers`, und Dokument-Signal `quasi_identifiers_high`/`_medium` an `signals` anhängen.
   Entity-Risiko bleibt unverändert; optional `LinkRule`-ähnlich: Person/Ort im selben Satz → mindestens SENSITIVE.
4. **`policy/model.py` / Builtin-YAML**: ohne Engine-Änderung nutzbar, weil `DocumentRule` schon auf
   `doc.signals` matcht: in `legal-strict.yaml` `document_rules: - {signals: [quasi_identifiers_high], destinations: [external], action: review}`;
   in `legal-default` nur Warnung (kein Rule-Eintrag, Dashboard zeigt `quasi_risk`).
   Generalisierung später als neue Aktion `generalize` in `anonymize/` (Ort→Landkreis über dieselbe Tabelle).
5. **Dashboard**: `quasi_risk` in Chat-Ansicht und Traces anzeigen (gelbe Markierung, Begründung, Knopf „vergröbern“).
6. **Messung**: `quasi.jsonl` als Red-Team-Satz (Metrik „Kombination erhalten“) und die drei Pflicht-Evals; da
   keine Detections hinzukommen, dürfen Präzision und Personen-Recall sich nicht ändern – zusätzlich FP-Rate pro
   Satz auf `courts`-Test (Ziel < 0,3 %) berichten.

Quellen: [TAB, arXiv 2202.00443](https://arxiv.org/abs/2202.00443), [ACL Anthology 2022.cl-4.19](https://aclanthology.org/2022.cl-4.19),
[TAB GitHub](https://github.com/NorskRegnesentral/text-anonymization-benchmark),
[Neural Text Sanitization with Privacy Risk Indicators, arXiv 2310.14312](https://arxiv.org/pdf/2310.14312),
[Truthful Text Sanitization Guided by Inference Attacks, arXiv 2412.12928](https://arxiv.org/html/2412.12928v1),
[RAT-Bench, arXiv 2602.12806](https://arxiv.org/html/2602.12806v1), [ACL 2026 long.778](https://aclanthology.org/2026.acl-long.778.pdf),
[arXiv 2504.21035](https://arxiv.org/pdf/2504.21035v3), [Agentic Re-Identification, arXiv 2605.30848](https://arxiv.org/pdf/2605.30848).
Aus Vorwissen, nicht neu geprüft: Sweeney 2000/2002, Rocher u. a. 2019, Staab u. a. 2024, EuGH C-582/14, C-413/23 P, EDPB 01/2025, WP29 05/2014.
