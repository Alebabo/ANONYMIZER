# Third-party notices

## Langfuse (MIT)

The dashboard design tokens (`app/globals.css`) and the UI primitives in
`components/ui/` (button, card, table, input) are derived from
https://github.com/langfuse/langfuse (`web/src/styles/globals.css`,
`web/src/components/ui/`). Only files outside Langfuse's `ee/` directories
were used. The audit log record shape (`packages/core/src/anonymizer/audit.py`:
resource type/id, action, before/after, actor) follows Langfuse's
`web/src/features/audit-logs/auditLog.ts` (MIT). The audit log viewer is OpenAnonymizer's
own implementation; Langfuse's viewer lives in `ee/` and was not used.
License text as distributed by Langfuse:

```
Copyright (c) 2023-2026 ClickHouse, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## German LER dataset (CC BY 4.0)

`datasets/ler/` is derived from the German Legal Entity Recognition dataset by Elena Leitner, Georg Rehm and
Julián Moreno-Schneider (2019), https://github.com/elenanereiss/Legal-Entity-Recognition, licensed under
CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: tokens joined into running text, sentences
grouped into documents, labels mapped to OpenAnonymizer's types, and anonymized names, companies and places in
the published decisions replaced by synthetic values (`packages/core/src/anonymizer/ler.py`). The underlying
court decisions are official works without copyright (§ 5 UrhG).

## Open Legal Data (ODbL 1.0)

`datasets/courts/` is derived from court decisions retrieved through the Open Legal Data API
(https://de.openlegaldata.io). The decisions themselves are official works without copyright (§ 5 UrhG); the
Open Legal Data database is licensed under the Open Database License 1.0
(https://opendatacommons.org/licenses/odbl/1-0/). The derived dataset in `datasets/courts/` is therefore made
available under ODbL 1.0 as well. Changes: HTML converted to text, and the courts' anonymization placeholders
("…") replaced by synthetic names, companies, places, dates, case numbers and IBANs
(`packages/core/src/anonymizer/courts.py`). The rest of this repository is not affected by this license.

`datasets/outcome/` (Machbarkeitsexperiment Kündigungsschutz-Prognose) is derived from the Hugging Face dataset
`openlegaldata/court-decisions-germany` (dump-20260520), i.e. the same Open Legal Data database, and is likewise
made available under ODbL 1.0. Access to the source dataset on Hugging Face is gated (a Hugging Face account
that has accepted the dataset's conditions is required). `datasets/outcome/raw/decisions.jsonl.gz` contains 3,226
labour court judgments in derived form: ids, court, date, file number, the operative part (ArbG) or the summary of
the first-instance judgment (LAG), a cleaned statement of facts (dates, file numbers and outcome sentences
removed), the extracted outcome label and the split assignment. `labels.csv` and `results.json` are derived from
it. Changes: HTML converted to text, sections cut, sentences removed, labels added
(`packages/core/scripts/outcome_experiment.py`).

## Financial PII datasets (Apache-2.0)

`datasets/finance/raw/` contains unchanged copies (German parts) of two synthetic datasets licensed under the
Apache License 2.0, each with its license or dataset card next to the data: syntriq/german-pii-benchmark
(Syntriq) and EasyOctopus/german-support-pii-data (EasyOctopus; see its NOTICE file). A third,
gretelai/synthetic_pii_finance_multilingual (Gretel.ai, Apache-2.0), is downloaded on demand and not committed.

## GermEval 2014 NER (CC BY 4.0)

`packages/core/src/anonymizer/detect/data/common_nouns_de.txt` and `common_words_de.txt` are word lists derived
from the train split of the GermEval 2014 NER dataset (Benikova, Biemann, Reznicek 2014,
https://sites.google.com/site/germeval2014ner/), licensed under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). Changes: only word forms with their frequency outside entities
were kept (`packages/core/scripts/build_common_nouns.py`); no sentences are included. GermEval 2014 sentences
were also used to train the NER weights in `packages/core/models/cato-1.1/` (not distributed as text).
`packages/core/src/anonymizer/detect/data/first_names_de.txt` contains, among others, first names taken from the
person entities of the same train split (first words of at least four different names; no sentences).

## Häufige Vornamen in Berlin (CC BY 3.0 DE)

`packages/core/src/anonymizer/detect/data/first_names_de.txt` also contains first names given at least 20 times since
2012 from "Häufige Vornamen in Berlin": BerlinOnline GmbH, auf Basis von Daten des Berliner Landesamtes für Bürger-
und Ordnungsangelegenheiten (LABO), https://github.com/berlin/haeufige-vornamen-berlin, licensed under CC BY 3.0 DE
(https://creativecommons.org/licenses/by/3.0/de/). Changes: counts summed over years and districts, names only
(no counts, genders or districts), built by `packages/core/scripts/build_first_names.py`.

## MultiCoNER v2 (CC BY 4.0)

The NER weights in `packages/core/models/cato-1.1/` were trained, among other data, on 4,000 sentences of the
German part of MultiCoNER v2 (Fetahu, Chen, Kar, Rokhlenko, Malmasi 2023, https://multiconer.github.io,
https://huggingface.co/datasets/MultiCoNER/multiconer_v2), licensed under CC BY 4.0. Changes: fine-grained labels
mapped to PER/ORG/LOC (`load_multiconer` in `packages/core/scripts/ner_train.py`). The data itself is not part of
this repository. CoNLL-2003 is not used anywhere in this repository (licence for research only).

## Public PII and NER datasets (CC BY 4.0, MIT, Apache-2.0)

`datasets/public/` contains the German parts of the datasets below in converted form (`{id, text, entities}` per
document, labels mapped to OpenAnonymizer types, person spans without salutation or title, labels without personal
data dropped; `packages/core/scripts/public_pii.py`). They are used to measure the detector and, through
`ner_train.py --public`, as NER training data.

- SmartData Corpus (Schiersch, Mironova, Schmitt, Thomas, Gabryszak, Hennig 2018, DFKI,
  https://huggingface.co/datasets/DFKI-SLT/smartdata-corpus), CC BY 4.0. Changes: tokens detokenized,
  labels mapped; validation split not included.
- MAPA EUR-Lex corpus (MAPA project 2022, https://mapa-project.eu,
  Hugging Face conversion https://huggingface.co/datasets/joelniklaus/mapa), CC BY 4.0. Changes: German sentences
  only, tokens detokenized, coarse labels mapped, titles/roles/nationalities removed from person spans.
- E3-JSI/synthetic-multi-pii-ner-v1 (Jožef Stefan Institute, https://huggingface.co/datasets/E3-JSI/synthetic-multi-pii-ner-v1),
  MIT License. Changes: German documents only, token spans converted to character offsets, labels mapped, every
  fifth document (by text hash) held out as test split.
- urchade/synthetic-pii-ner-mistral-v1 (Urchade Zaratiana, https://huggingface.co/datasets/urchade/synthetic-pii-ner-mistral-v1),
  Apache License 2.0. Changes: German documents only (picked by function words), tokens detokenized, labels
  mapped, every fifth document (by text hash) held out as test split.
- naeyn/nobody-pii-synth-de (https://huggingface.co/datasets/naeyn/nobody-pii-synth-de), Apache License 2.0
  (LICENSE and NOTICE in the dataset repository). Changes: German rows only, token spans converted to character
  offsets, labels mapped; train and validation split used as train.
- Wismut/nym-pii-multilingual-data (https://huggingface.co/datasets/Wismut/nym-pii-multilingual-data), MIT License.
  Changes: German rows only (picked by function words), labels mapped, given name and surname joined to one person
  span; train and validation split used as train.
- masterofaudio2077/medical-pii-multilingual (https://huggingface.co/datasets/masterofaudio2077/medical-pii-multilingual),
  Apache License 2.0. Changes: German file only, labels mapped (hospitals and practices as public bodies), every
  fifth document (by text hash) held out as test split.
- GraSCCo_PII v2 (Graz Synthetic Clinical text Corpus with PII annotations, GeMTeX project; Modersohn, Lohr,
  Hahn et al., https://zenodo.org/records/15747389), CC BY 4.0. Changes: INCEpTION JSON converted to character
  spans, labels mapped (hospitals and organisations as public bodies; titles, ages and professions dropped);
  used as test split only.
- DataikuNLP/kiji-pii-training-data (Dataiku, https://huggingface.co/datasets/DataikuNLP/kiji-pii-training-data),
  Apache License 2.0. Changes: German rows only, rows with control characters (broken umlauts) or with passwords
  and security tokens dropped, labels mapped, given name and surname joined to one person span.
- gretelai/synthetic_pii_finance_multilingual (Gretel.ai, https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual),
  Apache License 2.0. Changes: German train split only, rows with API keys, passwords, PINs or card security
  codes dropped, labels mapped.
- silver (`datasets/public/silver/`, raw files in `packages/core/scripts/silver/raw/`): snippets taken from
  German Commons (coral-nlp, https://huggingface.co/datasets/coral-nlp/german-commons, version 1.1), namely
  TEDEUTenders (EU procurement notices, PleIAs, https://huggingface.co/datasets/PleIAs/TEDEUTenders), CC BY 4.0,
  and Wikinews German (https://de.wikinews.org, Wikinews contributors), CC BY 2.5. Changes: snippets of about
  600–1,400 characters cut from the documents, whitespace normalised, named entities added by an LLM.
- MobIE (DFKI-SLT, Hennig et al., https://huggingface.co/datasets/DFKI-SLT/mobie), CC BY 4.0. Changes: BIO tags
  converted to character spans, labels mapped (companies as organisations, other organisations as public bodies,
  streets as addresses; routes, stops and events dropped), documents also in the smartdata test split dropped.
- gheim-ch-pii-212k (Joel Barmettler, https://huggingface.co/datasets/joelbarmettler/gheim-ch-pii-212k), CC BY 4.0
  (texts partly from swiss-ai/apertus-pretrain-sources, Apache-2.0). Changes: German (de_ch) chunks only, a
  deterministic sample of 12,159 training and 2,000 test chunks, labels mapped (private persons, addresses,
  account numbers, e-mail, phone, dates).
- EasyOctopus/german-ticket-privacy-data (https://huggingface.co/datasets/EasyOctopus/german-ticket-privacy-data),
  Apache License 2.0. Changes: test split only, labels mapped.

Not used: ai4privacy/open-pii-masking-500k (Llama Community License terms and written permission for commercial use),
ai4privacy openpii-1m/1.5m and subsets (own licence), Babelscape multinerd/wikineural (CC BY-NC-SA 4.0).

## Optional transformer encoders (not distributed)

`packages/core/scripts/tf_train.py` fine-tunes a Hugging Face encoder that the user downloads; no weights are part
of this repository. Measured: `deepset/gbert-base` (MIT). Libraries `torch` (BSD-3-Clause) and `transformers`
(Apache-2.0) are not part of the default install.

## Optional GLiNER models (not distributed)

`packages/core/src/anonymizer/detect/gliner_ner.py` can use a GLiNER model as an optional second NER detector
(off by default; extra `anonymizer-core[gliner]`, library `gliner`, Apache-2.0). No model weights are included in
this repository; a model is downloaded by the user from Hugging Face or loaded from a local path. Models measured in
`docs/research/gliner-results.md`, all Apache-2.0: `urchade/gliner_multi-v2.1` and `urchade/gliner_multi_pii-v1`
(base encoder `microsoft/mdeberta-v3-base`, MIT), `knowledgator/gliner-x-small` (base encoder `google/mt5-small`,
Apache-2.0; needs `stanza` and `langdetect`, both Apache-2.0). Do not use `urchade/gliner_multi` (v0, CC BY-NC 4.0).

## spaCy de_core_news_lg (MIT)

`packages/core/models/cato-1.1/` is derived from the spaCy pipeline `de_core_news_lg` 3.8.0 (Explosion AI,
https://github.com/explosion/spacy-models, MIT licence, Copyright (c) Explosion AI). Changes: word vectors pruned
from 500,000 to 20,000 rows (`packages/core/scripts/ner_prune_base.py`), parser, lemmatizer and senter removed,
string store emptied (`packages/core/scripts/ner_compact.py`), NER component fine-tuned. The tok2vec, tagger,
morphologizer and attribute_ruler components and the remaining vectors are unchanged from the original. The MIT
licence text: https://github.com/explosion/spacy-models/blob/master/LICENSE.

## OCR: Tesseract, pdfium, xterm.js, node-pty

- Tesseract OCR and its German language data (`tesseract-ocr`, `tesseract-ocr-deu`), Apache-2.0,
  https://github.com/tesseract-ocr/tesseract. Installed as a system package, not redistributed in this repository.
- pypdfium2 (Apache-2.0 / BSD-3-Clause) with PDFium (BSD-3-Clause/Apache-2.0), used to render scanned PDF pages.
- Pillow (MIT-CMU / HPND), image conversion for OCR.
- Arca prototype: node-pty (MIT, only for the Claude sign-in), ws (MIT).
