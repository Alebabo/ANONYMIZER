# Verkettung und Restinformation im Output – Analyse und Messmethodik

Stand: 2026-12-02, Code-Stand `94253eb` (HEAD per `git archive` in `scratchpad/snap` entpackt, weil der Arbeitsbaum
parallel geändert wird und `detect/engine.py` dort zeitweise nicht lauffähig war). Policy `legal-default`, Ziel `external`.
Nur synthetische Daten. Repo nicht verändert.

Dateien (alle unter `C:\Users\User\AppData\Local\Temp\claude\C--Users-User-ANONYMIZER\08daeb5d-3775-41ca-8d78-a9a31e96b0c2\scratchpad\`):

- `indirect\gen_linkage.py` erzeugt `indirect\linkage.jsonl` (38 Fälle, davon 2 Mosaik-Gruppen à 3 Anfragen)
- `redteam\run2.py` – erweiterter Harness (wörtlich, Teil, Restinformation, Bits/Ratequote, Verkettung)
- `indirect\postfilter.py` – Prototyp Nachfilter (Anrede, Rollen, Alter, ID-Präfix)
- `indirect\dateshift.py` – Prototyp Date-Shifting
- Ergebnisse: `indirect\base.txt`, `indirect\ns.txt` (ein Vault-Namespace), `indirect\post.txt` (mit Nachfilter),
  dazu `*.result2.jsonl` mit allen Outputs

Aufruf: `PYTHONPATH=<snap>\packages\core\src ANONYMIZER_CATO_PATH=<repo>\packages\core\models\cato-1.1 python redteam\run2.py indirect\linkage.jsonl [--namespace akte-4711] [--post indirect\postfilter.py]`

## 1. Befunde aus dem Code

**Platzhaltervergabe** (`vault/__init__.py:189-195`, `anonymize/engine.py:222-246`):

- Ohne Vault/Namespace: `InMemoryVault` pro Aufruf, Namespace `ephemeral`. Jede Anfrage beginnt bei `PERSON_001`.
  Folge: Der Platzhalter selbst verkettet nichts (Kollision: `PERSON_001` meint in jeder Anfrage jemand anderen),
  dafür ist auch keine Rückübersetzung möglich.
- Mit Vault + Namespace (CLI `--namespace`, API `scoped()` in `api/app.py:225`): Zähler pro Namespace und Präfix,
  stabil über Sitzungen. Gleicher Wert → gleicher Platzhalter über alle Prompts der Akte. Der Anbieter kann alle
  Anfragen zu `PERSON_023` zusammenführen (gewollt für Nutzbarkeit, aber Grundlage des Mosaik-Effekts).
- Fortlaufende Nummern verraten zusätzlich die **Anzahl** bereits gesehener Entitäten der Akte und die
  **Reihenfolge des ersten Auftretens** (im Test: `PERSON_023`, Zählerstand 31 nach 38 Dokumenten).
  `include_role` hängt die Prozessrolle an (`PERSON_001 (Mandant)`).
- Namespaces sind per HMAC getrennt (`_store`, Index über `namespace, type, value`): keine Verkettung über Akten hinweg. Gut.
- Die Ref-Auflösung („Brodersen“ → „Okke Brodersen“) wirkt nur innerhalb eines Dokuments (`_canonical_values`).
  Über Anfragen hinweg bekommt der Nachname allein einen neuen Platzhalter (M1c: `PERSON_024` statt `PERSON_023`).
  Datenschutzseitig zufällig günstig, für Nutzbarkeit und Rückübersetzung inkonsistent.
- `TOKENIZE` (`TKN_…`) ist zufällig, aber pro Namespace ebenso stabil – gleiche Verkettbarkeit, nur keine Zählerinfo.

**Formerhalt / Teilwerte**: `MASK` behält per Design Präfix/Suffix (`DEFAULT_MASK_KEEP`, `transforms.py:14`: IBAN 4+4,
Telefon 0+2, Kreditkarte 0+4). Für externe Ziele ist das ein bewusstes Teil-Leck. `legal-default` nutzt MASK nur für
Beträge (`*** €`, längenneutral – gut).

**Leak-Check** (`engine.py:273`) prüft nur, ob der *ganze* transformierte Wert wieder auftaucht. Teilwerte (Präfix,
Nachname aus einem nicht erkannten Zweitnamen, Ziffernblöcke) und Kontext werden nicht geprüft.

## 2. Messung (38 Fälle, `base.txt`)

| Metrik | ohne Nachfilter | mit `postfilter.py` |
|---|---|---|
| Dok. mit wörtlichem Leck | 3 (7,9 %) | 3 |
| Dok. mit Teil-Leck | 2 (5,3 %) | 1 (2,6 %) |
| Dok. mit Restinformation | 32 (84,2 %) | 24 (63,2 %) |
| kuratierte Merkmale überlebt | 55/68 (80,9 %) | 36/68 (52,9 %) |
| mittlere Ratequote 1/max(k,1) | 0,0218 | 0,0068 |

Wörtlich: `Hein Jürgens` (Plattdeutsch-Kontext), `Grundschule Tönning`, `Kalle`/`KaHe`/`Karl-Heinz Wohlert`.
Teil: `DE12 NUMBER_001 PHONE_001` (IBAN mit ungültiger Prüfziffer nicht als IBAN erkannt, zerfällt in Teile, Länderpräfix
bleibt und das Format verrät „IBAN“); `Jahrgang 1979` neben `DATE_OF_BIRTH_001` (Geburtsjahr steckt im Kontext).

Restinformation, die im Output bleibt (Auswahl, Outputs in `linkage.result2.jsonl`):

- **Geschlecht**: 19 von 38 Dokumenten („Frau PERSON_001“, „Herrn“, „Ms.“, „Mandantin“, „Halterin“, „Ehefrau“).
  Grammatisches Geschlecht bleibt auch nach Nachfilter („Sehr geehrte“, „Die Beklagte“, „Sie heißt“, „her divorce“).
- **Titel**: „Frau Prof. Dr. PERSON_001, Inhaberin des Lehrstuhls für Agrarökonomie an der Universität Hohenheim“ –
  Organisation nicht erkannt, zusammen mit Rolle praktisch eindeutig (k≈7).
- **Alter/Jahrgang**: „47-jährige“, „83 Jahre alt“, „Jahrgang 1979“, englisch „PERSON_001, 61,“.
- **Datum**: `DATE_001` + „Montag“ + „7:45 Uhr“ + „Drei Tage später, am Donnerstag“; „Heiligabend 2025“ bleibt;
  „am 19. Tag der Frist“ verrät den Abstand DATE_001→DATE_002. Gleichzeitig ist die Pseudonymisierung von Daten für
  Fristberechnung durch das Modell nutzlos (DATE_001/DATE_002 ohne Abstand).
- **Gesundheit**: „Multipler Sklerose … zu 70 % schwerbehindert“, „dialysepflichtig, Blutgruppe AB negativ“ gehen
  mit Outcome `allow` raus. Die Regel `special_categories_external → local_only` greift nicht, weil nichts erkannt wird.
  Das ist das schwerste Einzelergebnis. Ebenso „festgenommen“ (Art. 10 DSGVO).
- **Eindeutige Rollen**: „Bürgermeister von LOCATION_001“, „Vorstandsvorsitzende der ORGANIZATION_001“,
  „einziger Linkshänder“ – eine Websuche genügt.
- **Ort**: PLZ wird mit der Adresse bzw. als `NUMBER_001` ersetzt (gut); „einzige Apotheke der LOCATION_001“
  (Hallig), Dialekt, „Erdgeschoss links“ bleiben.
- **Fehlerbilder mit Nebenwirkung**: „Torwart“ → `PERSON_001` (Malte Behrens wird `PERSON_002`), „E-Mail“ und
  „Personalausweis-Nr“ → `ORGANIZATION_00x` – verfälscht den Text für das Modell.

**Mosaik/Verkettung** (`ns.txt`, alle Fälle in einem Namespace):
ohne Vault Verkettungspräzision über Platzhalter 6/435 = 0,01 (Platzhalter nutzlos zum Verketten); mit einem
Namespace 2/2 = 1,00. M2: einzeln max. 8 Bit (Frau, Lehrerin), verkettet 12 Bit (+ zwei Kinder, Eilantrag) → k sinkt
von ≈324 000 auf ≈20 000. Mit Alter/PLZ (M1) wächst das schnell in den eindeutigen Bereich. Inhaltliche Verkettung
ohne gleichen Platzhalter (gleiche Akte, gleicher Porsche) misst der Harness noch nicht.

Einschränkung: Die Bit-Tabelle in `run2.py` (`BITS`) ist eine grobe Schätzung, kein Populationsmodell. Sie taugt zum
Vergleich von Varianten (vorher/nachher), nicht als absolute Re-Identifikationswahrscheinlichkeit. Der generische
Alters-Detektor zählt auch generalisierte Buckets („40-49-jährige“) noch als Alter.

## 3. Vorschläge

1. **Platzhalterstrategie** (Abwägung Nutzbarkeit/Verkettung):
   - Standard: Namespace = **Konversation/Thread**, nicht Akte. Innerhalb eines Chats braucht das Modell Konsistenz;
     über Chats hinweg nicht. Aktenweiter Namespace nur für Workflows, die es brauchen (Schriftsatz in mehreren Teilen).
   - Optional `placeholder_style: random` → `PERSON_K7Q2` statt Zähler: verbirgt Anzahl und Reihenfolge,
     bleibt lesbar. Restore unverändert über Vault; `PLACEHOLDER_RE` (`engine.py:65`) erweitern.
   - Optional `epoch`/Rotation: Namespace intern `akte\x1fepoch`, Rotation pro Tag oder pro N Anfragen.
   - Kein `include_role` für externe Ziele, außer die Rolle wird ausdrücklich gebraucht.
2. **Anrede/Geschlecht neutralisieren** als Policy-Option (`salutation: keep|drop|neutral`): „Frau Dr. PERSON_001“ →
   „PERSON_001“, gegenderte Rollen (Mandantin, Klägerin, Halterin …) → neutrale Form. Prototyp senkt Geschlechtstreffer
   von 19 auf 3 Dokumente. Restgrammatik (Artikel, Pronomen) lässt sich regelbasiert nicht sauber entfernen – als
   bekannte Restinformation (≈1 Bit) dokumentieren.
3. **Teil-Treffer zu Ganz-Treffern erweitern**: Spanne nach links/rechts über Anrede+Titel, ID-Präfixe (`DE12` vor
   Platzhalter), Kennzeichen-Ortskürzel, angrenzende Platzhalter gleicher Kennung (`NUMBER_001 PHONE_001` direkt
   hintereinander in einer IBAN-Form → eine Kennung) zusammenführen. Für externe Ziele `mask_keep` auf (0,0) bzw. REDACT.
4. **Alter generalisieren**: Altersangaben als eigene Entität, 10-Jahres-Buckets, Top-Coding ab 80 (HIPAA Safe Harbor:
   ≥ 90). „Jahrgang 1979“ wie Geburtsdatum behandeln.
5. **Date-Shifting** (Prototyp `dateshift.py`): ein geheimer Versatz je Namespace (HMAC aus Vault-Key, Vielfaches von
   7 Tagen, damit Wochentage stimmen), Daten bleiben als echte Daten lesbar → Modell kann Fristen rechnen, Ankerdatum
   verborgen, Rückweg über negativen Versatz. Grenzen: Feiertage („Heiligabend“), Jahrgänge, § 193 BGB mit Feiertagen.
   Alternative für `legal-default`: Daten mit Versatz statt `DATE_001`, weil `DATE_001` sowohl Nutzbarkeit kostet als
   auch durch Wochentag/Relativangaben teilweise rekonstruierbar ist.
6. **Besondere Kategorien**: Gesundheitslexikon (ICD-Klartexte, „schwerbehindert“, „GdB“, „Pflegegrad“, „Blutgruppe“,
   „dialysepflichtig“) und Strafverfolgungsbegriffe als Signal in die Erkennung, damit `local_only` überhaupt greift.
   Änderung an `detect/` nur mit den in AGENTS.md vorgeschriebenen Messungen.
7. **Risiko-Metriken** für die Testsuite (in `run2.py` umgesetzt):
   - Anteil Dokumente mit wörtlichem Leck / Teil-Leck / Restinformation
   - Überlebensquote kuratierter Merkmale je Klasse (`residual.kind`)
   - Identifizierungsbits je Dokument, k = N·2^-Bits, mittlere Ratequote 1/max(k,1), Anzahl Dok. mit k<1
   - Verkettungspräzision über Platzhalter und Mosaik-Bits je Gruppe (vereinigt über verkettete Anfragen)
   - höchster Platzhalterzähler (Informationsabfluss über Nummerierung)

## 4. Erweiterung der Red-Team-Suite

- Fall-Schema abwärtskompatibel erweitern: `residual: [{value, kind}]`, `group` (dieselbe Person über mehrere Anfragen).
  `run2.py` liest alte Dateien unverändert (fehlende Felder = leer).
- Teil-Lecks automatisch: Namens-/Worttoken ≥ 4 Zeichen eines Gold-Werts (Stoppliste für GmbH, Straße …), Ziffernfolge
  ≥ 4 aus dem Wert, Präfix direkt vor Platzhalter.
- Indirekte Lecks ohne Gold: generische Detektoren (Anrede vor Platzhalter, Alter, Wochentag, Relativzeit, Uhrzeit,
  Zahlwort, PLZ, Vorwahl vor Platzhalter, IBAN-/Kennzeichen-Präfix, Gesundheits-/Strafbegriffe, Dialektmarker).
- Modus `--namespace`: alle Fälle durch einen Vault-Namespace, misst Verkettung; `--post` misst Nachfilter-Varianten.
- Gate für CI: wie bei Präzision/Recall – eine Änderung darf „Dok. mit Teil-Leck“ und „mittlere Ratequote“ nicht
  erhöhen. Absolutwerte der Bits nicht als Schwelle nutzen.
- Offene Erweiterungen: inhaltliche Verkettung (Jaccard über Restmerkmale zwischen Anfragen), echtes Populationsmodell
  (synthetische Bevölkerung mit Geschlecht/Alter/PLZ/Beruf, k = passende Einträge), Angreifer-LLM als Rater
  (nur lokal, nur synthetische Daten).

## 5. Einbaustellen im Code

| Thema | Stelle |
|---|---|
| Platzhalterstil zufällig/fortlaufend | `vault/__init__.py:189` `pseudonym.make`; Option in `AnonymizerConfig` (`anonymize/engine.py:72`); `PLACEHOLDER_RE` `engine.py:65` |
| Namespace pro Konversation / Epoche | `api/app.py:225` `scoped()`, CLI `--namespace` (`cli.py:31`), MCP-Server analog |
| Anrede/Titel/Präfix-Erweiterung | neuer Schritt in `OpenAnonymizer.anonymize` nach dem Sweep, vor `_apply` (`engine.py:160`): Spannen der aktiven Detektionen erweitern; alternativ in `detect/` (dann messpflichtig) |
| gegenderte Rollen neutralisieren | Nachbearbeitung im Ausgabetext in `anonymize()` vor `_leaks`, Option in `AnonymizerConfig` |
| Alter-Buckets, Jahrgang | `transforms.py:91` `generalize()` um Alters-Typ erweitern; Erkennung als Entität in `detect/` |
| Date-Shifting | neue `Method.SHIFT` (`engine.py` Enum), Versatz aus `VaultKey._derive` (`vault/__init__.py:93`) je Namespace; `restore()` (`engine.py:300`) um Rückverschiebung erweitern |
| Policy-Schalter | `Policy` (`policy/model.py:157ff.`), z. B. Block `output_hardening: {salutation, age, dates, placeholder_style}`; Übergabe an `AnonymizerConfig` in `pipeline.py:46` |
| MASK für externe Ziele | `DEFAULT_MASK_KEEP` (`transforms.py:14`) bzw. pro Policy/Ziel (0,0) |
| Teil-Leck-Check zur Laufzeit | `_leaks` (`engine.py:273`) um Token-/Ziffernblock-Prüfung erweitern, als Warnung (nicht strict), sonst zu viele Fehlalarme |
| Gesundheit/Strafe erkennen | `detect/` (Lexikon), Policy `special_categories_external` greift dann automatisch |
