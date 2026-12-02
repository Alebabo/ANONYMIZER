# Red-Team und indirekte Lecks (02.12.2026)

Alle Fälle sind synthetisch. Messung: `python packages/core/scripts/redteam.py [dateien]` (Policy `legal-default`).

## 1. Wörtliche Lecks: Red-Team mit 188 Anfragen

Vier Bereiche in `datasets/redteam/`: Schriftsätze (`legal`), Mandantenmails und Chats (`mail`), Kennungen in
Finanz- und Behördentexten (`finance`), adversariale Eingaben (`adversarial`). Ein Fall gilt als geschützt, wenn kein
Goldwert mehr im Output steht.

| | vorher (94253eb) | nachher |
|---|---|---|
| Fälle ohne Leck | 136/188 (72,3 %) | 174/188 (92,6 %) |
| Werte geschützt | 641/723 (88,7 %) | 705/723 (97,5 %) |
| erhaltene „keep“-Wörter | 227/257 | 230/257 |

Pflichtmessungen: LER-Test unverändert (P 0,918 / R 0,775, Personen 0,907 / 0,904), Gerichte 814 -> 815/818,
syntriq 0,985 -> 0,990, EasyOctopus unverändert. Gretel: Recall unverändert, Präzisions-Untergrenze 0,326 -> 0,324;
von den 25 zusätzlichen Treffern ohne Gold-Überlappung sind 20 echte, in Gretel nicht annotierte Kennungen (BIC in
SWIFT-Nachrichten, Rechnungs- und HRB-Nummern), Treffer auf Gold +1.

Behoben (Regeln und Normalisierung, kein Training):
- Erkennungsansicht (`detect/engine.py`, `detection_view`): unsichtbare Zeichen, Vollbreite, Markdown-Fettdruck und
  -Links, `%20`, gesperrte Schrift, zusammenhängende Großbuchstaben-Folgen (Rubrum) werden vor der Erkennung
  bereinigt; Fundstellen werden auf den Originaltext zurückgerechnet. Einzelne Großbuchstabenwörter (BGB, GRUR,
  URTEIL), Fundstellennamen nach „Rn. 32 –“ und Codes nach einem Label bleiben unverändert.
- Spracherkennung ignoriert Mail-Header (From/Sent/To).
- Namen: Parteien „X ./. Y“, Genitiv („Brenningers“), Vorname einer bekannten Person, Grüße mitten in der Zeile
  („… lg elif“, „danke!! jenny“), Ein-Wort-Signatur, „Hi Steffi“, Verwandte („meine Tochter Lea“), „Familie X“,
  Rolle mit Doppelpunkt („KLÄGER: …“), Titel habil./h. c.
- Kein Ersatz nach Artikel: „nach dem Sommer“, „der Richter am Amtsgericht“ bleiben, auch wenn es Frau Sommer gibt.
- Adressen ohne Straßenwort oder PLZ nach Wohn-Hinweis, „str“ ohne Punkt, -höhe/-halde/-kamp, Hausnummer „21/1“,
  kleingeschriebene Straßen ohne PLZ; Geburtsort nach „geb. … in“; Datum TT/MM/JJJJ; „*“ als Geburtsdatum.
- Kennungen: BIC ohne Label (mit Bankwort), Kennzeichen ohne Bindestrich (mit Fahrzeugwort), Rechnungs-, Auftrags-,
  Mandanten- und Registernummern, „Kundennr.“, MAC-Adresse, `user=`, Messenger-Konten, Gamertags, CHE-UID,
  verschleierte Mailadressen.
- Weniger Fehltreffer: „Sache AG“, Feldlabels („Schaden-Nr.“, „Kto.“), Plattformnamen.

Noch offen: Zahlen in Worten (Telefon, Datum), Vornamen in reiner Kleinschreibung ohne Hinweiswort („der ralle“),
englischer Text mit deutschem Namen hinter einem Berufswort, erfundene Kleinorte, Name über drei Zeilen,
Koordinaten in Grad/Minuten/Sekunden, Policy-Fragen (Behörden, Banken, Haustiernamen).

## 2. Indirekte Lecks: vier Untersuchungen

Fälle in `datasets/redteam/indirect/`, Berichte in diesem Ordner. Heute geschützt (gleiche Zählweise):

| Datei | Thema | Fälle ohne Leck | Spannen geschützt |
|---|---|---|---|
| `temporal.jsonl` | Datum über Ereignisse („13. Jahrestag des Mauerfalls“) | 12 % | 13 % |
| `quasi.jsonl` | Quasi-Identifikatoren („einzige Kinderärztin in Hürth“) | 2 % | 24 % |
| `linkage.jsonl` | Restinformation und Verkettung im Output | 92 % | 94 % |

- [temporal.md](temporal.md): Taxonomie T1–T10. Prototyp-Regel (Anker wie „geboren“ + Personenbezug + Zeitkern aus
  Ereignis-/Feiertagsliste) schützt im nachträglich geschriebenen Testsatz 11/20 voll, 5 teilweise, kaum Fehlalarme.
  Empfehlung: deterministische Regel mit Generalisierung („[ZEITANGABE: 2000er]“), spaCy-MISC/EVENT als Zeitkern.
- [quasi.md](quasi.md): Amt + Ort, Einzigartigkeit, Alter, Wohnlage werden nicht erkannt; 47/48 Fälle gehen ohne
  Warnung durch. Empfehlung: Merkmale als Signale (`detect/quasi.py`), Risiko-Score im Klassifikator, Policy
  `legal-strict` mit Review; Ort -> Landkreis, Alter -> Altersband. Gesundheits-Lexikon erweitern (Down-Syndrom,
  Multiple Sklerose, Schwerbehinderung in Prozent).
- [model.md](model.md): Ein lokales Sprachmodell als Angreifer zur Messung (Re-Identifikationsrate je Version), als
  Zweitprüfer nur mit Spannen und Audit, kein Umschreiben von Kanzleitexten. Der Server (1 vCPU, 1 GB) kann kein
  generatives Modell betreiben; Messung auf einem Arbeitsrechner mit `llama-server`.
- [linkage.md](linkage.md): Stabile Platzhalter je Akte erlauben dem Anbieter, Merkmale über viele Anfragen zu
  verketten; Anrede verrät das Geschlecht; `DATE_001` verhindert Fristberechnung. Vorschläge: Namespace pro
  Konversation, Anrede neutralisieren (Policy-Option), Datumsverschiebung um einen geheimen Versatz, Teil-Treffer zu
  Ganz-Treffern erweitern.

## 3. Umgesetzt am 02.12.2026 (zweite Runde)

- Gesundheits-Lexikon (Art. 9) erweitert: benannte Erkrankungen (Multiple Sklerose, Down-Syndrom, Epilepsie,
  Morbus X …), Dialyse, Transplantation, Blutgruppe, „70 % schwerbehindert“, GdB, Pflegegrad, psychische Erkrankungen;
  Strafbezug „festgenommen“, Haftbefehl, Untersuchungshaft. Diese Texte bleiben nach `legal-default` lokal.
- Neuer Typ `date_indirect` (`detect/temporal.py`): Ereignis, Feiertag, Jahrestag, n. Geburtstag oder Jahr in Worten
  in einem Satz mit persönlichem Lebensereignis und Personenbezug. `legal-default` generalisiert zu
  `[ZEITANGABE: 1980er]` bzw. `[ZEITANGABE]`. Bewusst nicht erfasst: bloße Jahre und Zeiträume („seit 2008
  beschäftigt“, „vor drei Jahren gekündigt“), weil Fristen daraus berechnet werden.

| Datei | vorher | nachher |
|---|---|---|
| `temporal.jsonl` (Spannen) | 13 % | 72 % |
| `temporal_holdout.jsonl` (Spannen) | – | 90 % (Ereignisliste danach ergänzt, also nicht mehr unabhängig) |
| Negativfälle (`temporal_neg*`) | – | kein Fehlalarm durch die neue Regel |
| `quasi.jsonl` (Spannen) | 24 % | 32 % |

LER, Gerichte und Finanzdaten unverändert gegenüber Runde 5 (die Regel feuert auf LER-Test kein einziges Mal).

Offen: Quasi-Identifikator-Signal mit Review-Hinweis (`detect/quasi.py`, Policy `legal-strict`), Policy-Optionen
aus linkage.md (Anrede neutralisieren, Datumsverschiebung, Namespace pro Konversation), Angreifer-Messung mit
lokalem Modell, ein neuer unabhängiger Hold-out-Satz für Zeitangaben.
