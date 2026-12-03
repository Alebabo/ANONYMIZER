"""spaCy NER recognizer (enabled by default).

German uses Cato 1.1 (``packages/core/models/cato-1.1``, Git LFS, shipped in the Docker image); English needs
``python -m spacy download en_core_web_lg``. If spaCy or a model is missing, the engine records a warning and
continues with rule-based detection only.

NER results never override rule-based detections (see ``engine._rank``).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from anonymizer.detect.hf_ner import is_hf_model, replace_ner
from anonymizer.detect.orgs import headed_orgs, known_orgs, legal_entities
from anonymizer.models import Category, Detection, EntityType as E, make_detection

# German: Cato, a standalone spaCy pipeline of about 43 MB (see its README). Location: ANONYMIZER_CATO_PATH, else
# packages/core/models/cato-1.1 next to the source (editable install, repository checkout).
# ANONYMIZER_NER_MODEL_DE overrides the German model only to measure a candidate (training scripts, evaluations).
# ANONYMIZER_NER_MODEL_EN selects another English model, e.g. "en_core_web_sm" (15 MB instead of 425 MB).
CATO = Path(os.environ.get("ANONYMIZER_CATO_PATH") or Path(__file__).resolve().parents[3] / "models" / "cato-1.1")
DEFAULT_MODELS = {"de": os.environ.get("ANONYMIZER_NER_MODEL_DE") or str(CATO),
                  "en": os.environ.get("ANONYMIZER_NER_MODEL_EN") or "en_core_web_lg"}

_LABELS = {
    "PER": (E.PERSON, Category.PERSONAL_DATA, 0.8),
    "PERSON": (E.PERSON, Category.PERSONAL_DATA, 0.8),
    "ORG": (E.ORGANIZATION, Category.PERSONAL_DATA, 0.6),
    "LOC": (E.LOCATION, Category.PERSONAL_DATA, 0.45),
    "GPE": (E.LOCATION, Category.PERSONAL_DATA, 0.45),
}

# Case-insensitive: chat writes "herr magerramow".
_LEADING_HONORIFIC = re.compile(r"^(?:(?:Herrn?|Frau|Hr\.|Fr\.|Mr\.|Mrs\.|Ms\.|Dr\.|Prof\.)\s+)+", re.IGNORECASE)
# Quotes around a name ("‚Maria Schmidt‘", "»Rewe«") are not part of it.
_EDGE = " ,.;:()\"'‚‘’„“”»«"
# Account models of the bank: a one-word "Max" or "Smart" is the product, not a person.
_PRODUCT_WORDS = {"Max", "Smart", "Plus", "Basic", "Pro"}
# Field labels in forms and mails ("Schaden-Nr.", "FS-Nr", "Passnr", "UID-Nr.", "Kto.").
_FIELD_LABEL = re.compile(r"[\w-]*(?:\s?-?[Nn]r\.?|nummer)|Kto\.?")
# JSON, markup or escapes inside a span: serialised data, never a name ("angezeigt.\",\"links\":[").
# Bullets join list items ("Kongo⦁ Laos⦁") into one span that is never a single name.
_CODE_CHARS = re.compile(r'["{}\[\]\\<>=|_•⦁·▪●◦]')
_CODE_LIKE = re.compile(r"^[A-Z]{1,4}\d*$|\d")
# Reference numbers such as "K-1001", "AB12345", "INC-42/7": letters, optional separator, digits.
ID_LIKE = re.compile(r"[A-Za-z]{1,4}[-_./ ]?\d[\d\-_./]*")
_HONORIFICS = {"Herr", "Herrn", "Frau", "Hr.", "Fr.", "Hr", "Fr", "Mr.", "Mrs.", "Ms.", "Mr", "Mrs", "Ms", "Dr.",
               "Prof.", "Dr", "Prof"}
# Statistical NER readily labels capitalised common nouns ("Dispolimit", "Karte") as names or organisations.
# A person/organisation span from NER alone is kept only if the model's own tagger sees a proper noun in it
# or a title stands right before it. Real names in hinted columns or with rule cues do not depend on this.
_PROPER = {"PROPN", "X"}
# Types whose NER spans must look like a name. Locations too: German compounds ("Karteneinstellungen",
# "Dispozinsen") are tagged NOUN, real places ("Deutschland", "London") PROPN.
_TAGGED = (E.PERSON, E.ORGANIZATION, E.LOCATION)
_NAME_PARTICLES = {"von", "van", "vom", "zu", "zum", "zur", "de", "da", "di", "du", "del", "della", "der", "den",
                   "ten", "ter", "le", "la", "al", "el", "bin", "ibn", "y", "und", "and", "of", "&"}


# Courts and authorities are organisations even when NER calls "Amtsgericht Frankfurt" a place. A register
# abbreviation glued to the end ("Amtsgericht Frankfurt HRB: 123 456") is not part of the name.
_AUTHORITY = re.compile(r"^(?:Amts|Land|Oberlandes|Arbeits|Sozial|Finanz|Verwaltungs)gerichts?\b|^Staatsanwaltschaft\b"
                        r"|^Finanzamt(?:es|s)?\b|^Jobcenter\b|^Polizeipräsidium\b|^Bundesanstalt\b|^Bundesamt\b")
_REGISTER_TAIL = re.compile(r"(?:\s+(?:HRB|HRA|GnR|PR|VR|UST))+$")


# Markup around names in bot answers and JSON ("<strong>Hausverwaltung Schmidt</strong>", "\\n\\n⦁ Rewe",
# "\"counterpartyName\":\"Max\"") glues to the words, so the tokenizer never sees the name as its own token.
# It is blanked out with spaces of the same length before NER; offsets stay those of the original text.
# JSON quotes stay: values such as chart labels ("Weitere Ausgaben") would otherwise read like a list of names.
# Long runs of punctuation ("((((...") make the spaCy tokenizer quadratic; they are never part of a name.
_MARKUP = re.compile(r"</?[A-Za-z][^<>\n]{0,40}>|\\[nrt]|[⦁•▪●◦]|[^\w\s]{33,}")


def mask_markup(text: str) -> str:
    return _MARKUP.sub(lambda m: " " * len(m.group()), text)


# Words that start an organisation name and belong to it ("Kanzlei Becker & Partner", "Hausverwaltung Schmidt").
# Courts and authorities ("Amtsgericht", "Staatsanwaltschaft", "Finanzamt", "Jobcenter", "Polizeipräsidium") are
# public bodies, not organisations to pseudonymise (legal-default, LER guidelines); they are deliberately not heads.
ORG_HEADS = {"Kanzlei", "Notariat", "Hausverwaltung", "Autohaus", "Stadtwerke", "Sparkasse", "Volksbank",
             # Trades before an owner's name or a made-up name ("Möbelhaus Müller", "Pizzeria Da Mario").
             "Möbelhaus", "Bäckerei", "Metzgerei", "Zahnarztpraxis", "Arztpraxis", "Tierarztpraxis", "Physiotherapie",
             "Friseursalon", "Blumenhaus", "Getränkemarkt", "Fahrschule", "Malerbetrieb", "Reisebüro",
             "Steuerberatung", "Schreinerei", "Fitnessstudio", "Pizzeria", "Ristorante", "Trattoria", "Osteria",
             "Restaurant", "Café", "Bistro", "Imbiss", "Gasthaus", "Hotel", "Apotheke", "Optik"}
# File names ("Meldebestaetigung.pdf") are attachments, not organisations.
_FILE_NAME = re.compile(r"\.(?:pdf|jpe?g|png|gif|heic|docx?|xlsx?|txt|zip)$", re.IGNORECASE)
# Endings of German common nouns from banking ("Kartensperrung", "Dispokredit", "Überweisungslimit").
_COMMON_TAIL = re.compile(r"(?:ung|ungen|kredit|konto|konten|karte|karten|limit|zahlung|gebühr|gebühren|zinsen"
                          r"|nummer|auftrag|antrag|vertrag|überweisung|buchung|sperre|status|daten)$")
# "Google Pay", "Apple Wallet": a wallet product, not the company.
_PRODUCT_TAIL = re.compile(r"\s(?:Pay|Wallet)\b")


def _lowered(words: set[str]) -> set[str]:
    return {w.lower() for w in words}


_NOUNS: frozenset[str] | None = None


def common_nouns() -> frozenset[str]:
    """German common nouns ("Geld", "Dank", "Betrag"); built by scripts/build_common_nouns.py from GermEval 2014."""
    global _NOUNS
    if _NOUNS is None:
        path = Path(__file__).parent / "data" / "common_nouns_de.txt"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        _NOUNS = frozenset(w for w in lines if w and not w.startswith("#"))
    return _NOUNS


_WORDS: frozenset[str] | None = None


def common_words() -> frozenset[str]:
    """Lower-case German words ("wechseln", "gefällt", "bitte"); same source as ``common_nouns``."""
    global _WORDS
    if _WORDS is None:
        path = Path(__file__).parent / "data" / "common_words_de.txt"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        _WORDS = frozenset(w for w in lines if w and not w.startswith("#"))
    return _WORDS


def authority_type(text: str, entity_type: str) -> tuple[str, str]:
    """(entity_type, text) with courts and authorities typed as organisations, register suffix removed."""
    if entity_type in (E.LOCATION, E.ORGANIZATION, E.PERSON) and _AUTHORITY.match(text):
        return E.ORGANIZATION, _REGISTER_TAIL.sub("", text)
    return entity_type, text


def is_casual(text: str) -> bool:
    """A span of plain lower-case words, as typed in chat."""
    return text.islower() and all(t.isalpha() for t in text.split(" "))


def clean_entity(text: str, start: int, entity_type: str, stopwords: set[str],
                 allow_casual: bool = False) -> tuple[int, str] | None:
    """Normalise or reject a raw NER span. Returns (start, text) or None.

    Statistical NER is noisy on legal text: it marks role words
    ("Beklagte"), headings spanning line breaks, abbreviations ("Az", "NDA")
    and code fragments ("DE00") as entities.
    """
    if "\n" in text or "@" in text or "/" in text or _CODE_CHARS.search(text) or _FILE_NAME.search(text):
        return None
    m = _LEADING_HONORIFIC.match(text)
    if m:
        start += m.end()
        text = text[m.end():]
    stripped = text.lstrip(_EDGE)
    start += len(text) - len(stripped)
    text = stripped.rstrip(_EDGE)
    if text in _PRODUCT_WORDS or _FIELD_LABEL.fullmatch(text):
        return None
    tokens = text.split(" ")
    while len(tokens) > 1 and tokens[0] in stopwords and not (  # "Akte Mustermann" -> "Mustermann"
            entity_type == E.ORGANIZATION and tokens[0] in ORG_HEADS):  # "Kanzlei Becker & Partner" stays whole
        start += len(tokens[0]) + 1
        tokens = tokens[1:]
    text = " ".join(tokens)
    lowered = _lowered(stopwords)
    if len(text) < 3 or not tokens or all(t.lower() in lowered or t in _NAME_PARTICLES for t in tokens):
        return None
    # Single German compounds of banking vocabulary ("Kartensperrung", "Überweisungslimit") are no names.
    if len(tokens) == 1 and len(text) > 7 and _COMMON_TAIL.search(text):
        return None
    # Chat is often written in lower case ("überweisung an schepers", "bei der volksbank"). With a model trained
    # on such chat (allow_casual), plain lower-case words are kept; the stock model is too noisy on them.
    # Lower-case spans with digits, hyphens or dots are code ("drawable-xxxhdpi"), never names.
    if allow_casual and is_casual(text):
        # Ordinary words at either end are not part of the name ("überweisung an schepers bitte"); a span made
        # only of ordinary words ("kontomodell wechseln", "werd delulu") is no name at all.
        plain = lowered | common_words()
        while tokens and (tokens[0] in plain or tokens[0].capitalize() in common_nouns()):
            start += len(tokens[0]) + 1
            tokens = tokens[1:]
        # An organisation keeps its institution word at the end ("lea bank", "würzburger versicherung").
        while entity_type != E.ORGANIZATION and tokens and (
                tokens[-1] in plain or tokens[-1].capitalize() in common_nouns()):
            tokens = tokens[:-1]
        return (start, " ".join(tokens)) if tokens and len(" ".join(tokens)) >= 3 else None
    if not any(ch.isupper() for ch in text):
        return None
    # camelCase identifiers ("cardSettings", "creditComparison") start lower-case; name particles may.
    if text[0].islower() and tokens[0] not in _NAME_PARTICLES:
        return None
    # A single all-caps word of 5+ letters is an enum or status value (GREETING, TRANSACTION), not a name.
    if len(tokens) == 1 and len(text) >= 5 and text.isupper():
        return None
    if entity_type == E.PERSON and any(ch.isdigit() for ch in text):
        return None
    # "sein Dispolimit", "nach Urlaub": a plain lower-case word is not part of a name (particles are).
    lower = [t for t in tokens if t.isalpha() and t.islower() and t not in _NAME_PARTICLES]
    if lower and (entity_type == E.PERSON or (entity_type == E.ORGANIZATION and tokens[0] in lower)):
        return None
    if entity_type != E.LOCATION and (_CODE_LIKE.fullmatch(text) or ID_LIKE.fullmatch(text)):
        return None
    if entity_type == E.LOCATION and re.fullmatch(r"[A-Z]{2}\d+|[A-Z][a-z]?", text):
        return None
    return start, text


def _name_like(doc: Any, start: int, end: int, pos: dict[int, str] | None = None) -> bool:
    """A proper noun inside the span, or a title right before it. Without a tagger: keep the span.

    ``pos`` maps token index to POS when the tagger ran on windows only (see ``_window_pos``);
    otherwise the POS is read from ``doc``."""
    span = doc.char_span(start, end, alignment_mode="expand")
    if span is None or not len(span):
        return True
    tags = [pos.get(t.i, "") if pos is not None else t.pos_ for t in span]
    if not any(tags):
        return True
    if any(p in _PROPER for p in tags):
        return True
    return span.start > 0 and doc[span.start - 1].text in _HONORIFICS


# The tagger only matters for PERSON/ORGANIZATION candidates (``_name_like``), yet its shared tok2vec costs about
# as much as NER itself. So NER runs alone and the tagging pipes run only on small windows around candidates.
# The CNN tok2vec sees 4 tokens to each side (window 1, depth 4); a margin of 8 keeps the POS identical.
_TAG_MARGIN = 8


def model_label(model: str) -> str:
    """Display name: "Cato 1.1" for a pipeline directory with name and version in meta.json, else the model id."""
    meta = Path(model) / "meta.json"
    try:
        data = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else {}
    except (OSError, ValueError):
        data = {}
    name, version = str(data.get("name") or ""), str(data.get("version") or "")
    if name and version:
        return f"{name[:1].upper()}{name[1:]} {'.'.join(version.split('.')[:2])}"
    return Path(model).name if Path(model).is_dir() else model


def _casual_meta(model: str) -> bool:
    """True for a pipeline directory whose meta.json marks it as fine-tuned on chat text (see ner_compact.py)."""
    meta = Path(model) / "meta.json"
    if not meta.is_file():
        return False
    try:
        return bool(json.loads(meta.read_text(encoding="utf-8")).get("anonymizer", {}).get("casual"))
    except (OSError, ValueError, AttributeError):
        return False


def _ner_only(nlp: Any) -> list[str]:
    """Pipes to skip for the NER pass; empty if NER listens to the shared tok2vec and cannot run alone."""
    if "ner" not in nlp.pipe_names:
        return []
    arch = nlp.get_pipe_config("ner").get("model", {}).get("tok2vec", {}).get("@architectures", "")
    if "Listener" in arch:
        return []
    return [n for n in nlp.pipe_names if n != "ner"]


def _window_pos(nlp: Any, doc: Any, spans: list[tuple[int, int]]) -> dict[int, str]:
    """POS for the tokens of ``spans`` (token ranges), tagging only merged windows around them."""
    pipes = [(n, p) for n, p in nlp.pipeline if n != "ner"]
    windows: list[list[int]] = []
    for s, e in sorted(spans):
        lo, hi = max(0, s - _TAG_MARGIN), min(len(doc), e + _TAG_MARGIN)
        if windows and lo <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], hi)
        else:
            windows.append([lo, hi])
    pos: dict[int, str] = {}
    for lo, hi in windows:
        part = doc[lo:hi].as_doc()
        for _, proc in pipes:
            part = proc(part)
        for t in part:
            pos[lo + t.i] = t.pos_
    return pos


# A name standing alone as a sentence or line: the signature block of a decision ("Raum", "Fieback", "Hayen"),
# one judge per line or, in LER, one judge per sentence. In running text the model reads it as the start of the
# next sentence and often misses it ("… entschieden. Fieback bb) Aus den …"). Such a word is checked once more
# on its own, the way it stands in the signature block; only if NER then calls it a person is it kept. Headings
# ("Tatbestand", "Geltungsbereich", "Urlaub") are not persons to the model even on their own.
_ISOLATED_WORD = r"[A-ZÄÖÜ][a-zäöüßàáâãçćčéèêëğíìîıïłńñóòôõøšśşúùûžźż]+(?:-[A-ZÄÖÜ][a-zäöüßéèóçćčšž]+)?"
# Before it: line or text start, or the end of a sentence; not an abbreviation or enumeration ("u. a.", "2.").
# After it: line or text end, an enumeration ("bb)", "(1)", "2.", "III.", "A."), or the capitalised first word of
# the next sentence.
_ISOLATED = re.compile(
    rf"(?:^|(?<=[\w)]{{2}}[.;!?]\s))(?P<name>{_ISOLATED_WORD})"
    rf"(?=[ \t]*$|\s(?:\(?[a-z]{{1,3}}\)|\(\d+\)|\d+(?:\.\d+)*\.?|[IVX]+\.|[A-H]\.)\s|\s[A-ZÄÖÜ])",
    re.MULTILINE,
)
# Adjectives opening a sentence ("Statthafte Klageart", "Gleichheitsrechtliche Anforderungen").
_ADJECTIVE_END = re.compile(r"(?:lich|haft|isch|ig|bar|sam|los|end)(?:e[nmrs]?)?$")
# Only models trained on such lines check isolated words: Cato (and the former de_legal_ner) learnt from LER, where a judge's signature is a
# sentence of its own. The stock and the support model call almost any single word a person ("Kreditkartenauszug",
# "Loan"); with them the check would only add false positives.
_ISOLATED_MODELS = ("de_legal_ner", "cato")
# Words that appear alone in signature blocks and court copies and that the model takes for names on their own.
_ISOLATED_STOP = {"Beglaubigt", "Ausgefertigt", "Siegel", "Urkundsbeamter", "Urkundsbeamtin", "Justizangestellte",
                  "Justizbeschäftigte", "Justizsekretärin", "Justizsekretär"}


class NERUnavailable(RuntimeError):
    pass


# Process-wide model cache: loading a large model takes seconds.
_MODEL_CACHE: dict[str, Any] = {}
# Documents prepared by prefetch() and not yet analysed; bounded so a huge result cannot pile them up.
_DOC_CACHE_MAX = 5000


class SpacyRecognizer:
    name = "spacy_ner"

    def __init__(self, models: dict[str, str] | None = None, stopwords: set[str] | None = None,
                 keep: list[str] | None = None) -> None:
        self.models = models or DEFAULT_MODELS
        self.stopwords = stopwords or set()
        # "ACME" matches "ACME Bank" and "ACME-Konto", not "ACME5".
        terms = [re.escape(t.strip()) for t in keep or [] if t.strip()]
        self._keep = re.compile(rf"^(?:{'|'.join(terms)})(?![^\W_])", re.IGNORECASE) if terms else None
        self.languages = frozenset(self.models)
        # Fine-tuned support models ("base+ner_dir") were trained on lower-case chat; their lower-case spans are kept.
        # Compact standalone pipelines from ner_compact.py mark this in meta.json ("anonymizer": {"casual": true}).
        self._casual = {lang for lang, model in self.models.items() if "+" in model or _casual_meta(model)}
        self._docs: dict[tuple[str, str], Any] = {}
        self._isolated = {lang for lang, model in self.models.items() if any(k in model for k in _ISOLATED_MODELS)}

    def _nlp(self, language: str) -> Any:
        model = self.models[language]
        if model not in _MODEL_CACHE:
            try:
                import spacy  # noqa: PLC0415
            except ImportError as exc:  # pragma: no cover - depends on environment
                raise NERUnavailable("spaCy is not installed") from exc
            # "base+ner_dir": base model with fine-tuned NER weights; vectors, tagger etc. come from the base model.
            base, _, ner_dir = model.partition("+")
            weights = Path(base) / "ner" / "model"
            if weights.is_file() and weights.stat().st_size < 10_000:
                raise NERUnavailable(f"model '{base}' holds only Git LFS pointers (run 'git lfs pull')")
            try:
                nlp = spacy.load(base, disable=["parser", "lemmatizer"])
            except OSError as exc:
                raise NERUnavailable(f"spaCy model '{base}' is not installed") from exc
            if ner_dir and is_hf_model(ner_dir):  # experimental transformer NER (detect/hf_ner.py)
                try:
                    replace_ner(nlp, ner_dir)
                except (ImportError, OSError, ValueError) as exc:
                    raise NERUnavailable(f"transformer NER '{ner_dir}' could not be loaded: {exc}") from exc
            elif ner_dir:
                try:
                    nlp.get_pipe("ner").from_disk(ner_dir, exclude=["vocab"])
                except (OSError, ValueError) as exc:
                    raise NERUnavailable(f"NER weights '{ner_dir}' could not be loaded: {exc}") from exc
            _MODEL_CACHE[model] = nlp
        return _MODEL_CACHE[model]

    def prefetch(self, texts: Iterable[str], language: str) -> None:
        """Run the model over many texts in one batch (much faster than one call per text); analyze()
        then takes the prepared document instead of running the model again. Results are identical."""
        texts = list(dict.fromkeys(mask_markup(t) for t in texts))
        for lang in [language] if language in self.models else list(self.models):
            model = self.models[lang]
            todo = [t for t in texts if (model, t) not in self._docs]
            if not todo:
                continue
            if len(self._docs) + len(todo) > _DOC_CACHE_MAX:
                self._docs.clear()
            nlp = self._nlp(lang)
            docs = nlp.pipe(todo[:_DOC_CACHE_MAX], batch_size=64, disable=_ner_only(nlp))
            for t, doc in zip(todo[:_DOC_CACHE_MAX], docs):
                self._docs[(model, t)] = doc

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        languages = [language] if language in self.models else list(self.models)
        masked = mask_markup(text)
        for lang in languages:
            nlp = self._nlp(lang)
            skipped = _ner_only(nlp)
            doc = self._docs.pop((self.models[lang], masked), None)
            if doc is None:
                doc = nlp(masked, disable=skipped)
            dets = list(self._detections(nlp, doc, text, lang, skipped))
            yield from dets
            if lang in self._isolated:
                yield from self._isolated_names(nlp, text, [(d.start, d.end) for d in dets], skipped)

    def _detections(self, nlp: Any, doc: Any, text: str, lang: str, skipped: list[str]) -> Iterable[Detection]:
        found = []
        for ent in doc.ents:
            mapped = _LABELS.get(ent.label_)
            if mapped is None:
                continue
            entity_type, category, confidence = mapped
            entity_type, ent_text = authority_type(ent.text, entity_type)
            if entity_type == E.ORGANIZATION and mapped[0] != E.ORGANIZATION:
                category, confidence = _LABELS["ORG"][1], _LABELS["ORG"][2]
            cleaned = clean_entity(ent_text, ent.start_char, entity_type, self.stopwords, lang in self._casual)
            # A span that reached into blanked-out markup is not the original text: drop it.
            if cleaned is None or text[cleaned[0]:cleaned[0] + len(cleaned[1])] != cleaned[1]:
                continue
            if not (self._keep and self._keep.match(cleaned[1])):
                found.append((entity_type, category, confidence, *cleaned))
        pos = None
        if skipped:
            spans = []
            for entity_type, _, _, start, value in found:
                span = doc.char_span(start, start + len(value), alignment_mode="expand")
                if entity_type in _TAGGED and span is not None and len(span):
                    # The title before it and the word after it (a surname, see _with_surname) count too.
                    spans.append((max(0, span.start - 1), min(len(doc), span.end + 1)))
            pos = _window_pos(nlp, doc, spans) if spans else {}
        # A longer organisation from NER ("McFIT Global Group", "Telekom Deutschland") wins over the known name
        # inside it; otherwise the known name wins ("Hilton" as a person, "Schufa-Daten" as a whole).
        # Company names with a legal form ("ACME Software GmbH") come first, then known organisations outside them.
        legal = legal_entities(text, _lowered(self.stopwords))
        # Bank-group words are no reliable head ("Sparkasse Kontostand"); NER decides there.
        legal += [(s, e) for s, e in headed_orgs(text, ORG_HEADS - {"Sparkasse", "Volksbank"}, common_nouns())
                  if not any(ls < e and s < le for ls, le in legal)]
        ner_orgs = [(s, s + len(v)) for t, _, _, s, v in found if t == E.ORGANIZATION]
        known = legal + [(s, e) for s, e in known_orgs(text)
                         if not any(ls <= s and e <= le for ls, le in legal)
                         and not any(ns <= s and e <= ne and (ns, ne) != (s, e) for ns, ne in ner_orgs)]
        taken = list(known)
        out = []
        for entity_type, category, confidence, start, value in found:
            # The tagger reads lower-case chat words as common nouns, so the proper-noun check does not apply.
            casual = lang in self._casual and is_casual(value)
            if entity_type in _TAGGED and not casual and not _name_like(doc, start, start + len(value), pos):
                continue
            if _PRODUCT_TAIL.match(text, start + len(value)):
                continue
            # One German common noun ("Geld", "Dank", "geld") is no name, unless a title stands before it.
            if " " not in value and value[:1].upper() + value[1:] in common_nouns() \
                    and not re.search(r"(?:Herrn?|Frau|Dr\.|Familie) $", text[max(0, start - 8):start]):
                continue
            named = self._with_surname(doc, text, entity_type, start, value, pos)
            if named:
                entity_type, category, confidence, value = E.PERSON, *_LABELS["PER"][1:], named
            head = re.search(r"(\w+) $", text[max(0, start - 30):start])
            if head and head.group(1) in ORG_HEADS and entity_type in _TAGGED:
                # "Staatsanwaltschaft" + "Köln", "Kanzlei" + "Becker & Partner": the head belongs to the name.
                start -= len(head.group(0))
                value = text[start:start + len(head.group(0)) + len(value)]
                entity_type, category, confidence = E.ORGANIZATION, *_LABELS["ORG"][1:]
            end = start + len(value)
            if any(s < end and start < e for s, e in taken):
                continue
            taken.append((start, end))
            out.append(make_detection(entity_type, category, start, end, value, confidence, self.name))
        category, confidence = _LABELS["ORG"][1], _LABELS["ORG"][2]
        for s, e in known:
            if not (self._keep and self._keep.match(text[s:e])):
                out.append(make_detection(E.ORGANIZATION, category, s, e, text[s:e], confidence, self.name))
        yield from sorted(out, key=lambda d: d.start)

    def _with_surname(self, doc: Any, text: str, entity_type: str, start: int, value: str,
                      pos: dict[int, str] | None) -> str | None:
        """"Jonas" + "Becker", "Sydney" + "Decher": a one-word person, or a one-word place at the start of a line
        (a signature), followed by a capitalised proper noun on the same line is a full name. Returns the name."""
        if " " in value or entity_type not in (E.PERSON, E.LOCATION):
            return None
        if entity_type == E.LOCATION and start > 0 and text[start - 1] != "\n":
            return None
        span = doc.char_span(start, start + len(value), alignment_mode="expand")
        if span is None or span.end >= len(doc):
            return None
        nxt = doc[span.end]
        tag = pos.get(nxt.i, "") if pos is not None else nxt.pos_
        gap = text[start + len(value):nxt.idx]
        # A line with just two words ("Sydney Decher" above a signature): the tagger often calls the rare surname
        # a noun, so a noun counts there too.
        after = text[nxt.idx + len(nxt.text):nxt.idx + len(nxt.text) + 1]
        line_start = start == 0 or text[start - 1] == "\n"
        if tag == "NOUN" and line_start and after in ("", "\n", "\r"):
            tag = "PROPN"
        if (gap != " " or tag != "PROPN" or not nxt.text.isalpha() or len(nxt.text) < 2 or not nxt.text[0].isupper()
                or nxt.text.isupper() or nxt.text in self.stopwords or nxt.text in _HONORIFICS):
            return None
        return text[start:nxt.idx + len(nxt.text)]

    def _isolated_names(self, nlp: Any, text: str, taken: list[tuple[int, int]],
                        skipped: list[str]) -> Iterable[Detection]:
        """Names standing alone as a sentence or line that NER missed in context (see ``_ISOLATED``). The
        tagger reads unknown surnames there as common nouns ("Fieback", "Hayen"), so ``_name_like`` drops them
        even where NER found them; the check on the word alone replaces the proper-noun check."""
        cands = [m for m in _ISOLATED.finditer(text)
                 if m.group("name") not in self.stopwords and m.group("name") not in _ISOLATED_STOP
                 and not _ADJECTIVE_END.search(m.group("name"))
                 and not any(s < m.end() and m.start() < e for s, e in taken)]
        if not cands:
            return
        for m, alone in zip(cands, nlp.pipe([m.group("name") for m in cands], disable=skipped)):
            if any(e.label_ in ("PER", "PERSON") and e.start_char == 0 and e.end_char == len(alone.text)
                   for e in alone.ents):
                yield make_detection(E.PERSON, Category.PERSONAL_DATA, m.start(), m.end(), m.group("name"), 0.7,
                                     self.name)
