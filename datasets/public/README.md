# Public German texts with labelled personal data

German parts of public datasets, converted to one format (`<source>/{train,test}.jsonl.gz`, one
`{id, text, entities: [{start, end, label}]}` per line). Used to measure the detector and as NER training data:

```bash
python packages/core/scripts/public_pii.py download     # rebuild the files from Hugging Face (same bytes)
python packages/core/scripts/public_pii.py eval         # all sources; --source smartdata|mapa|e3jsi|urchade
python packages/core/scripts/ner_train.py ... --public datasets/public [--public-limit N]
```

| Source | Licence | Content | German docs train / test |
|---|---|---|---|
| [DFKI-SLT/smartdata-corpus](https://huggingface.co/datasets/DFKI-SLT/smartdata-corpus) | CC BY 4.0 | News, tweets, traffic reports; companies (`ORGANIZATION_COMPANY`) are their own type | 1,861 / 230 |
| [joelniklaus/mapa](https://huggingface.co/datasets/joelniklaus/mapa) (MAPA project) | CC BY 4.0 | EUR-Lex judgments and opinions annotated for anonymisation, one sentence per doc | 1,457 / 558 |
| [E3-JSI/synthetic-multi-pii-ner-v1](https://huggingface.co/datasets/E3-JSI/synthetic-multi-pii-ner-v1) | MIT | Synthetic texts: banking, finance, health, legal, general | 333 / 99 |
| [urchade/synthetic-pii-ner-mistral-v1](https://huggingface.co/datasets/urchade/synthetic-pii-ner-mistral-v1) | Apache-2.0 | Synthetic texts with many identifiers; German ones picked by function words | 2,644 / 671 |

| [naeyn/nobody-pii-synth-de](https://huggingface.co/datasets/naeyn/nobody-pii-synth-de) | Apache-2.0 | Template texts with Faker values (mails, tickets, chats, letters, contracts); companies include bare surnames | 5,649 / 296 |
| [Wismut/nym-pii-multilingual-data](https://huggingface.co/datasets/Wismut/nym-pii-multilingual-data) | MIT | Synthetic support, IT and finance texts, ~20 % with OCR noise; German rows by function words, without documents holding keys or passwords | 24,995 / 1,305 |
| [masterofaudio2077/medical-pii-multilingual](https://huggingface.co/datasets/masterofaudio2077/medical-pii-multilingual) | Apache-2.0 | LLM-written German letters, forms, reports over a generated fact sheet; hospitals are `public_body` | 2,228 / 543 |

| [GraSCCo_PII v2](https://zenodo.org/records/15747389) (Graz Synthetic Clinical text Corpus, GeMTeX) | CC BY 4.0 | Synthetic German clinical letters (discharge summaries) with hand-made PII annotations; hospitals are `public_body`, titles and ages dropped | – / 63 |
| [DataikuNLP/kiji-pii-training-data](https://huggingface.co/datasets/DataikuNLP/kiji-pii-training-data) | Apache-2.0 | LLM-written texts from Germany, Austria and Switzerland; German rows without broken umlauts and without passwords/tokens | 5,148 / 592 |
| [gretelai/synthetic_pii_finance_multilingual](https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual) | Apache-2.0 | German train split: bank and finance documents, rows with keys, passwords or PINs dropped (test split: `finance_data.py`) | 2,363 / – |

| silver (own, `packages/core/scripts/silver_data.py`) | CC BY 4.0 (TEDEUTenders) / CC BY 2.5 (Wikinews), via [German Commons](https://huggingface.co/datasets/coral-nlp/german-commons) | 400 EU procurement notices and 600 Wikinews snippets, PER/ORG/LOC plus public bodies and addresses labelled by Claude Haiku subagents (`packages/core/scripts/silver/GUIDE.md`); raw texts and labels in `packages/core/scripts/silver/raw/` | 908 / 92 |

| [DFKI-SLT/mobie](https://huggingface.co/datasets/DFKI-SLT/mobie) | CC BY 4.0 | German tweets and traffic reports (gold); companies as `organization`, other organisations as `public_body`; documents also in the smartdata test split dropped | 2,525 / 547 |
| [joelbarmettler/gheim-ch-pii-212k](https://huggingface.co/datasets/joelbarmettler/gheim-ch-pii-212k) | CC BY 4.0 | Swiss German court decisions, parliament, web and synthetic business documents, private persons, addresses and identifiers labelled by three LLMs plus regexes (silver, no organisations or places: for NER only persons count, capitalised words outside a span are left out of the loss) | 12,159 / 2,000 |
| [EasyOctopus/german-ticket-privacy-data](https://huggingface.co/datasets/EasyOctopus/german-ticket-privacy-data) | Apache-2.0 | Short support replies; public names are deliberately not labelled, so test only | – / 121 |

GraSCCo is test only (an outside check of medical text); gretel is train only here. silver's test split measures
agreement with LLM labels, not the truth (Cato 1.1 on it, 26.11.2026: persons 0.946, companies 0.331, places 0.875).
E3-JSI, urchade and medical have no test split upstream: every fifth document (by text hash) is held out.
nym labels companies only sometimes: in NER training, unlabelled names with a legal form ("RideSharePlus AG") are
left out of the loss instead of being taught as O.

Searched on Hugging Face (25.11.2026) and not used: ai4privacy openpii-1m/1.5m and their CC BY 4.0 "mini" subsets
(own licence upstream), abubasith86/pii-dataset-de-v1 (licence "other", mostly ai4privacy rows), Babelscape
multinerd/wikineural (CC BY-NC-SA), nvidia/Nemotron-PII and gravitee-io/pii-detection-dataset (English only),
betterdataai/gliner-multilingual-ner-silver-v1 (LLM silver labels, "high recall, some noise expected"),
tudarmstadt-lt/germaner (GermEval 2014, already used).
Not used: ai4privacy/open-pii-masking-500k (Llama Community License, commercial use needs written permission).

## Conversion

- Labels are mapped to OpenAnonymizer types (`person`, `organization`, `location`, `address`, `date`, `email`, …,
  `LABELS` in `public_pii.py`). Labels without personal data (professions, diseases, traffic triggers, numbers)
  are dropped.
- Courts, authorities, EU institutions, hospitals and SmartData's plain `ORGANIZATION` become `public_body`:
  measured (masked only), never taught as ORG, as in LER. urchade's `organization` is also `public_body`, because
  it mixes companies and institutions.
- Person spans lose a leading salutation or title ("Frau Dr. Anna Müller" → "Anna Müller"); MAPA titles, roles
  and nationalities are not part of a person.
- Tokenized sources are detokenized ("15 . Mai" → "15. Mai", "max . muster @ web . de" → "max.muster@web.de"),
  otherwise dates, e-mails and phone numbers could not be found. A hyphen or slash is joined only before a
  lower-case word or a digit ("123-45", "Schmidt-mueller"), so "Berlin - Hamburg" and "Commerzbank - Konto" stay split.
- NER training (`--public`): `person` → PER, `organization` → ORG, `location` → LOC; `public_body` and `address`
  are left out of the loss; everything else is O. Overlapping spans: the longer one wins.

SmartData's `LOCATION_STREET` includes road names ("A8", "B217"), counted as `address`.

## Results (24.11.2026, `de_core_news_lg` with the default detector; `eval.json` holds every label)

| | Masked recall | Precision (lower bound) | Persons | Companies | Locations | Dates |
|---|---|---|---|---|---|---|
| smartdata (news) | 0.587 | 0.702 | 0.91 | **0.50** | 0.73 | 0.24 |
| mapa (EUR-Lex) | 0.591 | 0.451 | 0.87 | – | – | 0.87 |
| e3jsi (synthetic) | 0.938 | 0.733 | 0.97 | 0.81 | 0.96 | 0.97 |
| urchade (synthetic) | 0.911 | 0.622 | 0.96 | (0.77) | 0.91 | 1.00 |

Companies in real news text are found half the time, which matches the company recall on LER (0.54). Public bodies
are masked in 24 % (MAPA) to 71 % (urchade) of cases; for legal texts that is wanted, since courts stay visible.
Precision is a lower bound: the gold sets do not label everything (amounts, public companies in MAPA).
