# Indirekte Identifikatoren: modellbasierte Erkennung und Angreifer-Evaluation

Stand: 02.12.2026. Nur Analyse und Prototyp im Scratchpad, Repo unverändert. Nur synthetische Daten.

## 1. Recherche

| Arbeit | Kernaussage für uns |
|---|---|
| Staab et al. 2023/ICLR 2024, „Beyond Memorization“ (arXiv 2310.07298) | GPT-4 leitet aus Reddit-Texten Ort, Alter, Einkommen, Geschlecht ab: 85 % Top-1, 95 % Top-3. Auch nach Anonymisierung mit gängigen PII-Werkzeugen bleiben Ort und Alter oft ableitbar. Kleinere offene Modelle deutlich schwächer (Genauigkeit steigt mit Modellgröße). |
| Staab et al. 2024/ICLR 2025, „Language Models are Advanced Anonymizers“ (arXiv 2402.13846) | Schleife Angreifer-LLM (rät Attribute) -> Anonymisierer-LLM (schreibt um). Schlägt kommerzielle Anonymisierer in Privatsphäre und Nutzen; auch kleinere lokale Modelle schlagen kommerzielle Werkzeuge. Ergebnis ist aber umgeschriebener Text, nicht deterministisch. |
| SynthPAI (NeurIPS 2024, github.com/eth-sri/SynthPAI) | Synthetischer Datensatz, 300 Profile, 8 Attribute (Alter, Bildung, Einkommen, Ort, Beruf, Geburtsort, Beziehung, Geschlecht). Gutes Vorbild für unseren Testsuite-Aufbau, Englisch. |
| TAB, Pilán et al. 2022 (CL, 1.268 EGMR-Urteile) | Spannen mit DIRECT/QUASI/NO_MASK; 63 % der markierten Tokens sind Quasi-Identifikatoren, nur 4,4 % direkt. Übereinstimmung der Annotatoren nur mäßig (Kappa 0,46 auf Spannen) -> „indirekt“ ist auch für Menschen unscharf. |
| Charpentier/Lison 2025 (arXiv 2510.09184) | Re-Identifikations-Angriff auf TAB; Reasoning-Modelle deutlich stärker, aber ca. 25-fache Inferenzkosten. |
| RAT-Bench 2026 (arXiv 2602.12806) | Benchmark mit synthetischen direkten und indirekten Identifikatoren, Risiko = was ein LLM-Angreifer korrekt ableitet. Beste Werkzeuge weit von perfekt, v. a. bei indirekten Identifikatoren; LLM-Anonymisierer besseres Privatsphäre/Nutzen-Verhältnis bei höheren Kosten. Benchmark angekündigt, Code noch nicht verlinkt. |
| Niklaus et al. 2023 (arXiv 2308.11103) | Re-Identifikation in (Schweizer) Gerichtsentscheidungen mit Sprachmodellen gelang kaum; Risiko steigt mit Eingabelänge, Modellgröße, Instruction-Tuning. |
| Repo: `docs/research/gliner-results.md` | GLiNER zero-shot scheitert an der Abgrenzung (Behörde vs. Firma), 25- bis 125-fache Latenz. Gleiche Erwartung für zero-shot „indirekter Identifikator“: hohe Fehlalarmrate. |

Was ein kleines lokales Modell (1–8 B, Q4) voraussichtlich zuverlässig kann:
- Weltwissen-Auflösung bekannter Anker: „Tag der Deutschen Einheit“ -> 03.10., „Mauerfall“ -> 09.11.1989, „WM-Sieg von Bern“ -> 1954. Arithmetik darauf („13. Jahrestag“ -> 2002, „ein Jahr älter als das Grundgesetz“) ist bei 1–4 B fehleranfällig.
- Beruf/Funktion und Einzigartigkeitsmuster erkennen („die einzige …“, „Witwe des Chefarztes …“) als Spanne.

Was nicht zuverlässig: Re-Identifikation echter Personen (fehlendes Lokalwissen, z. B. wer in Hürth Kinderärztin ist), Zählen/Rechnen, stabile Spannen-Offsets (Modelle zitieren Text ungenau), deterministische Ausgabe über Versionen/Threads hinweg, deutsche Feinheiten bei 1 B.

Ressourcen (Richtwerte, nicht selbst gemessen, siehe 5.): GGUF Q4_K_M: 1,5 B ca. 1 GB, 3–4 B ca. 2–2,5 GB, 7–8 B ca. 4,5–5 GB Datei, plus KV-Cache. Auf 4 Kernen typisch Prompt-Verarbeitung einige 10 Token/s, Generierung ca. 5–15 Token/s (3–4 B). Ein Absatz (300 Token) + JSON-Antwort (100 Token) -> grob 10–30 s pro Prüfung auf Kanzlei-CPU. **Der Server (1 vCPU, 1 GB RAM) kann kein brauchbares generatives Modell betreiben**; höchstens ein Encoder-Klassifikator (< 100 MB) oder Regeln.

Lizenzen (für kommerzielle Nutzung relevant): Qwen3 (0,6/1,7/4/8 B) Apache-2.0 (Modellkarte geprüft). Aus Erinnerung, vor Nutzung prüfen: Qwen2.5-3B eigene Research-Lizenz (nicht Apache), Qwen2.5-1,5B/7B Apache-2.0; Phi-3.5/Phi-4-mini MIT; Llama 3.x Community License (Attribution, AUP); Gemma eigene Nutzungsbedingungen mit Verbotsliste. Empfehlung: Qwen3-4B oder Phi-4-mini (MIT) als Kandidaten.

## 2. Architektur-Optionen

| Option | Nutzen | Aufwand | Risiken | Bewertung |
|---|---|---|---|---|
| (a) Offline-Angreifer-Evaluation: lokales LLM rät Attribute aus dem anonymisierten Output, Metrik Attribut-Trefferquote und Re-Identifikationsrate (k >= 2 Attribute) | Macht das Problem messbar, steuert Regelarbeit, keine Laufzeitkosten im Produkt, kein Einfluss auf Policy-Determinismus | gering-mittel: Harness (Prototyp vorhanden), synthetischer Datensatz 100–300 Fälle, Gold-Attribute | Angreifer selbst nichtdeterministisch/halluziniert -> temperature 0, fester Seed, Modell-Hash und Prompt versionieren, Mehrfachläufe; Werte nur relativ zwischen Versionen vergleichen | **zuerst umsetzen** |
| (b) Online-Zweitprüfer nur bei Verdacht (Trigger) mit Spannen-Output | Erfasst Umschreibungen, die Regeln nicht kennen | mittel | Latenz 10–30 s auf CPU, auf Server nicht lauffähig; Spannen-Halluzination (zitierte Spanne nicht im Text); Nichtdeterminismus kollidiert mit `policy/engine.py` („No LLM and no randomness“) | Trigger-Stufe allein deterministisch umsetzen; LLM-Stufe nur als optionaler Hinweis (Warnung/Review), nie als stille Policy-Entscheidung |
| (c) Umschreiben/Generalisieren durch lokales Modell (Staab 2024) | Stärkste Privatsphäre laut Literatur | hoch | Verändert juristischen Inhalt (Fristen, Daten, Tatsachen), nicht reversibel über Vault, nicht auditierbar, Halluzination im Text an die KI | **nicht empfohlen** für Kanzleitexte; allenfalls deterministische Generalisierung (z. B. Datum -> Jahr) per Regel |
| (d) Distillation: großes Modell (nur auf synthetischen Texten!) erzeugt Spannen „INDIRECT_ID“, Cato bzw. kleiner Klassifikator lernt neuen Typ | Läuft schnell, offline, auf 1 vCPU; deterministisch nach dem Training; passt zu bestehendem Trainingsweg (`ner_train.py`, `silver_data.py`) | mittel-hoch: Datengenerator, Annotationsrichtlinie (TAB-Definition), Messung | Unscharfes Label (TAB-Kappa 0,46) -> niedrige Präzision; NER-Spannenmodell passt schlecht zu langen Umschreibungen (eher Satz-/Teilsatz-Klassifikator); Gefahr, Präzision der bestehenden Typen zu senken -> eigener Kopf/eigenes Modell, nicht in Cato-NER mischen | zweiter Schritt, wenn (a) zeigt, dass Trigger nicht reichen |

## 3. Andockstellen im Repo (nur gelesen)

- `packages/core/src/anonymizer/detect/engine.py`, `Detector.__init__`/`scan()`: Muster für optionalen zweiten Detektor ist `GlinerRecognizer` (`detect/gliner_ner.py`): Konfig in `DetectorConfig` + Umgebungsvariable, Standard aus, Warnung statt Abbruch bei fehlendem Paket. Ein `IndirectRecognizer` (Trigger oder Klassifikator) gehört genau dorthin, eigene Rangstufe in `engine._rank`, damit Regeln und NER bei Überlappung gewinnen.
- `packages/core/src/anonymizer/detect/context.py` (`SIGNALS`): Dokument-Signale sind bereits ein „Hinweis ohne Entscheidung“-Konzept. Verdachtsspannen (Option b) passen konzeptionell als neue Signalart oder als Detektion mit eigener Kategorie, die die Policy (`policy/builtin/legal-default`) entweder maskiert, generalisiert oder nur warnt.
- `ScanResult.warnings` / Traces (`tracing.py`): Ort für Hinweise „möglicher indirekter Identifikator“ ohne Textinhalt; im Dashboard als Review-Hinweis.
- Messung: neues Skript neben `scripts/finance_data.py`/`public_pii.py`, z. B. `scripts/reid_eval.py` mit Datensatz `datasets/indirect/` (synthetisch, Apache-2.0); `scripts/local_eval.py` für echte Kanzleitexte nur lokal (Angreifer-LLM dann zwingend lokal, URL-Sperre wie im Prototyp).
- `detect/ner.py` selbst eignet sich nicht als Einbaustelle für (b)/(c): reine spaCy-Pipeline mit Nachfiltern; für (d) wäre ein separates Modell neben Cato sauberer.
- `policy/engine.py` dokumentiert ausdrücklich Determinismus („No LLM and no randomness“) -> LLM-Ergebnisse dürfen nicht unmittelbar in die Policy-Entscheidung fließen.

## 4. Prototyp (Scratchpad)

Dateien: `scratchpad/indirect/reid_eval.py`, `scratchpad/indirect/cases.jsonl` (12 synthetische Lecks-Fälle, 6 Negativtexte mit harten Fallen wie „einziger Gesellschafter“, „Jahrestag der Vertragsunterzeichnung“). Läuft gegen einen Snapshot von HEAD (`git archive` nach `scratchpad/indirect/snap`), weil die Arbeitskopie gerade von einer anderen Sitzung geändert wird (`engine.py` war zwischenzeitlich nicht lauffähig).

- `python reid_eval.py triggers`: deterministische Verdachtsspannen (7 Mustergruppen: Einzigartigkeit, Datums-Umschreibung, relatives Alter, Verwandtschaft+Funktion, Amt/Funktion, Seltenheit, Nachbarschaft) auf dem **anonymisierten** Output. Ergebnis: Leck-Recall 14/19, 0 Fehlalarme auf 6 Negativtexten (nach 3 Ausnahmen), 1,6 s für 18 Texte inkl. Pipeline. Auf eigenen Beispielen entwickelt, also optimistisch; nur Funktionsnachweis.
- `python reid_eval.py attack --backend openai --url http://127.0.0.1:8080/v1`: Angreifer über lokalen llama-server (OpenAI-kompatibel), temperature 0, seed 42, JSON-Ausgabe; nicht-lokale URLs werden abgelehnt. `--backend rule` ist ein tabellenbasierter Pseudo-Angreifer (Weltwissen als Tabelle) zum Testen des Harness: Attribut-Trefferquote 10/27, Re-Identifikationsrate (>= 2 Attribute) 2/12. Diese Zahl ist **kein** LLM-Messwert.
- **Echte LLM-Messung nicht möglich**: `llama-cpp-python` (CPU-Wheel) ließ sich installieren, die `llama.dll` wurde aber von der Windows-Anwendungssteuerung blockiert (WinError 4551); kein Ollama/llama.cpp vorhanden. Nicht umgangen. Nächster Schritt: auf einem freigegebenen Rechner `llama-server -m Qwen3-4B-Q4_K_M.gguf -t 4` starten und `attack --backend openai` laufen lassen; `llama-bench -t 4` für Latenz.

Nebenbefunde der aktuellen Pipeline (HEAD 94253eb, synthetisch), für die Regel-Sitzung:
- c06: „Pulheim-Stommeln“ (Ortsteil mit Bindestrich) wird nicht erkannt -> direktes Leck.
- c09: „Mutter von Drillingen“ -> „Mutter PERSON_001“ (Fehltreffer, „von Drillingen“ als Name).
- c12: „Jahrgang des WM-Siegs“ -> „PERSON_001 des WM-Siegs“ (Fehltreffer auf „Jahrgang“).
- c08: „Inhaber der Apotheke am Marktplatz in Brühl“ -> „PERSON_001 der ORGANIZATION_001 in LOCATION_001“ („Inhaber“ als Person); „arbeitsunfähig“ -> `[REDACTED]`.
- Unverändert durchgereicht: „13. Jahrestag des Mauerfalls“, „Tag der Deutschen Einheit 1985“, „ein Jahr älter als das Grundgesetz“, „die einzige Kinderärztin in …“, „Bruder des amtierenden Landrats“, „2016 als jüngster Abgeordneter in den Landtag“.

## 5. Empfehlung

1. **Jetzt (gering, hoher Nutzen):** Angreifer-Evaluation (a) als Mess-Skript mit synthetischem Datensatz (150–300 Fälle, Typen wie oben, plus harte Negative) und lokalem Qwen3-4B/Phi-4-mini über llama-server. Kennzahlen Attribut-Trefferquote und Re-Identifikationsrate (k = 2) neben den bestehenden Evals berichten; Modelldatei-SHA-256, Prompt-Version, Seed im Bericht. Nur Vergleich zwischen Pipeline-Versionen, keine absolute Sicherheitsaussage.
2. **Danach (mittel):** Deterministische Trigger-Stufe (b) als optionaler Recognizer/Signal, Policy entscheidet: in `legal-default` Datums-Umschreibungen generalisieren oder maskieren, Einzigartigkeits-Spannen als Review-Hinweis. Regeln wie bisher mit den drei Pflicht-Evals plus neuer Re-ID-Eval abnehmen.
3. **Optional, nur Kanzlei-Rechner:** LLM-Zweitprüfer nur für Trigger-Absätze, Ausgabe als Hinweis mit Spanne, Spanne per exaktem Textabgleich validieren (sonst verwerfen), Ergebnis im Audit-Log mit Modell-Hash. Nie auf dem 1-GB-Server, nie automatische Policy-Wirkung.
4. **Später:** Distillation (d) mit synthetischen Daten, die ein großes Modell erzeugt (keine echten Texte an Cloud), separater kleiner Klassifikator auf Teilsatzebene; Übernahme nur, wenn Präzision und Personen-Recall der bestehenden Evals nicht sinken.
5. **Nicht:** LLM-Umschreiben (c) im Produktpfad.

Risiken: Halluzination (erfundene Spannen/Attribute), Nichtdeterminismus (Threads, Versionen, Quantisierung) vs. deterministische, auditierbare Policy; Audit-Pflicht (§ 203 StGB, DSGVO Art. 5 Abs. 2) verlangt reproduzierbare Entscheidungen -> LLM nur messend oder beratend. Angreifer-Messung unterschätzt reale Angreifer (größere Modelle, Lokalwissen, Websuche); Ergebnis als Untergrenze des Risikos lesen.

## Quellen

- https://arxiv.org/abs/2310.07298 (Staab et al., Beyond Memorization)
- https://arxiv.org/abs/2402.13846 (Staab et al., Language Models are Advanced Anonymizers)
- https://github.com/eth-sri/SynthPAI
- https://arxiv.org/abs/2202.00443 (TAB)
- https://arxiv.org/abs/2510.09184 (Charpentier/Lison)
- https://arxiv.org/abs/2602.12806 (RAT-Bench)
- https://arxiv.org/abs/2308.11103 (Re-Identification in Court Decisions)
- https://huggingface.co/Qwen/Qwen3-4B (Lizenz Apache-2.0)
