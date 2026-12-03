"""Detection engine: runs recognizers, resolves overlaps, links mentions."""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from collections import defaultdict

from pydantic import BaseModel, Field

from anonymizer.detect.base import Recognizer, supports
from anonymizer.detect.context import SignalIndex, find_signals
from anonymizer.detect.gliner_ner import GlinerRecognizer, from_env as _gliner_env, parse_types
from anonymizer.detect.ner import NERUnavailable, SpacyRecognizer
from anonymizer.detect.recognizers import _BIC_COUNTRIES, NAME_STOPWORDS, builtin_recognizers, custom_recognizer
from anonymizer.models import (
    INNER_WS, Category, Detection, EntityType as E, ScanResult, Signal, Suppressed, make_detection,
)

# Higher rank wins an overlap. Validated checksums beat everything; custom
# entity types rank high because users define them deliberately.
SPECIFICITY: dict[str, int] = {
    E.IBAN: 100, E.CREDIT_CARD: 95, E.EMAIL: 95, E.TAX_ID: 90, E.SOCIAL_SECURITY_NUMBER: 90,
    E.VAT_ID: 85, E.BIC: 85, E.TAX_NUMBER: 85, E.CASE_NUMBER: 80, E.DATE_OF_BIRTH: 78, E.ADDRESS: 75,
    E.LEGAL_CITATION: 72, E.ORGANIZATION: 70, E.PERSON: 65, E.COURT: 60, E.PHONE: 55, E.MONEY: 50,
    E.DATE: 45, E.HEALTH_DATA: 40, E.BIOMETRIC_DATA: 40, E.SPECIAL_CATEGORY: 40, E.CRIMINAL_RECORD: 40,
    E.PRIVILEGE_MARKER: 30, E.BUSINESS_SECRET_MARKER: 30, E.LOCATION: 20,
}
CUSTOM_RANK = 88
# Statistical detectors in order of trust: on an overlap rules beat spaCy, spaCy beats GLiNER.
STATISTICAL_RECOGNIZERS = {"spacy_ner": 1, "gliner": 0}
RULE_TIER = 2

# Extra tokens that statistical NER mislabels in legal text.
NER_STOPWORDS = {
    "Az", "Tel", "Fax", "IBAN", "BIC", "NDA", "Mandatsgeheimnis", "Beklagten", "Klägerin", "Zeugin", "Sehr",
    "Geehrte", "Damen", "Herren", "Kündigungsschutzklage", "Rubrum", "Anlage", "Schriftsatz", "Grüßen",
    "PRIVILEGED", "CONFIDENTIAL", "Re", "Dear", "Sincerely",
    # Chat greetings and thanks that German NER labels as names.
    "Danke", "Vielen", "Hallo", "Hi", "Hey", "Moin", "Servus", "Gruß", "Grüße", "LG", "VG", "MfG", "Thanks",
    "Thank", "Hello", "Cheers",
    # Short answers from chat buttons ("Ja", "Nein") that NER labels as places or organisations.
    "Ja", "Nein", "Yes", "No", "Ok", "Okay", "Jein",
    # Mail headers ("Subject: ...", "Body: ...") and sign-off words before a name ("Freundliche Grüße Anna X").
    "Subject", "Body", "Betreff", "Freundliche", "Freundlichen", "Beste", "Liebe", "Herzliche", "Viele",
    # Names of the bank's own chatbots and chat personas.
    "Babo", "Mabo", "Sophie",
    # Banking terms and product names that NER reads as names in short chat messages.
    "Karte", "Virtuelle", "Team", "Smartkonto", "Maxkonto", "Pluskonto", "Girokonto", "Dispokredit", "BLZ",
    "Kundenberatung", "Kundenservice", "Servicebank", "Regression", "Referenz", "Umgezogen", "Dann",
    # Products and mail client footers ("Gesendet von Outlook für Mac").
    "Mastercard", "MasterCard", "Girocard", "girocard", "Visa", "iPhone", "iPad", "Android", "Outlook", "Mac",
    "Gesendet",
    # Platforms and field labels that NER reads as organisations or names ("Skype: …", "Kto.", "Jahrgang 1961").
    "Twitter", "Instagram", "Skype", "WhatsApp", "Facebook", "LinkedIn", "Xing", "TikTok", "YouTube", "Discord", "Mobil",
    "Amex", "Kto", "Morbus", "Jahrgang", "Inhaber", "Inhaberin",
    # Second red-team run: documents, places, tax and greeting words that NER takes for names.
    "Aufenthaltstitel", "Duldungsbescheinigung", "Tazkira", "Heiratsregister", "Geburtenregister", "Sterberegister",
    "Grüezi", "Grüsse", "Baba", "Debugge", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag",
    "Sonntag", "Google",
    "Microsoft", "Amazon", "eBay", "Escrow", "KiSt", "Krankentage", "Sportkurse", "Schatz", "Schatzi",
}

# Entity types whose text is a value (name, address, ...). Context words
# inside such values are not document cues.
VALUE_TYPES = {E.EMAIL, E.ADDRESS, E.ORGANIZATION, E.PERSON, E.LOCATION}

# Only words that are frequent in one language and rare in the other: "in", "an", "was", "will" are both
# German and English and would tip short German texts towards English.
_STOP_DE = {"der", "die", "das", "und", "ist", "nicht", "mit", "von", "den", "dem", "ein", "eine", "wir", "sie",
            "zu", "auf", "für", "im", "des", "wird", "wurde", "sehr", "geehrte", "unser", "bei", "aus", "auch",
            "ich", "mich", "mir", "mein", "meine", "sein", "seine", "ihr", "ihre", "nach", "zur", "zum", "vom",
            "oder", "aber", "noch", "nur", "schon", "kein", "keine", "bitte", "möchte", "habe", "hat", "sind",
            "über", "wie", "wenn", "dass", "kann", "es", "er"}
_STOP_EN = {"the", "and", "is", "of", "to", "that", "with", "for", "our", "we", "this", "on", "are",
            "be", "by", "has", "have", "dear", "from", "which", "not", "at", "as", "you", "your", "my", "it",
            "please", "would", "can", "there", "what", "been", "were"}


_UMLAUT = re.compile(r"[äöüß]")


# Header lines of a forwarded mail are in the language of the mail client, not of the message.
_MAIL_HEADER = re.compile(r"(?im)^[ \t>]*(?:from|sent|to|cc|bcc|subject|date|von|an|gesendet|betreff|datum)\s?:.*$")


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zäöüß]+", _MAIL_HEADER.sub("", text).lower())
    de = sum(w in _STOP_DE or bool(_UMLAUT.search(w)) for w in words)
    en = sum(w in _STOP_EN for w in words)
    if de == en:
        # Telegraphic German prompts ("Zusammenfassung Akte Brenninkmeyer.") have no function words; running the
        # English model on them as well only adds false names. Umlauts or German nouns decide for German.
        return "de" if re.search(r"[äöüßÄÖÜ]|\b[A-ZÄÖÜ][a-zäöüß]+(?:ung|keit|heit|schaft|recht|vertrag|klage)\b", text) else "unknown"
    return "de" if de > en else "en"


# ----------------------------------------------------------------------
# Detection view: the text as the recognizers should see it. Invisible characters split names ("Bal​thasar"),
# markup glues to them ("**Max Muster**", "[Max Muster](mailto:…)"), letter-spacing hides them ("M e i e r") and
# capitals defeat both rules and NER ("KLÄGER: HANS MEIER"). The view removes these; spans are mapped back, so
# replacements always cover the original characters.
_INVISIBLE = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f\u00ad\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
# Lone surrogates (valid in JSON, fatal for the tokenizer) become U+FFFD, same length.
_SURROGATE = re.compile("[\ud800-\udfff]")
_WIDE = re.compile("[！-～　]")
_EMPHASIS = re.compile(r"(?<![*\w])\*\*(?=[^\s*])|(?<=[^\s*])\*\*(?![*\w])|(?<![_\w])__(?=[^\s_])|(?<=[^\s_])__(?![_\w])")
_LINK_OPEN = re.compile(r"\[(?=[^\]\n]{1,80}\]\()")
_LINK_CLOSE = re.compile(r"(?<=[^\s\[])\](?=\()")
_URL_SPACE = re.compile(r"(?<=[A-Za-zÄÖÜäöüß])%20(?=[A-Za-zÄÖÜäöüß])")
# Percent-encoded UTF-8 in URLs and logs: "J%C3%BCrgen", "juergen.schaefer%40gmx.de".
_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2})+")


def _percent_edits(view: str) -> list[tuple[int, int, str]]:
    edits = []
    for m in _PERCENT.finditer(view):
        try:
            decoded = bytes.fromhex(m.group(0).replace("%", "")).decode("utf-8")
        except UnicodeDecodeError:
            continue
        if decoded.isprintable() and decoded != " ":
            edits.append((m.start(), m.end(), decoded))
    return edits
_SPACED = re.compile(r"(?<!\w)(?<!\s\w )[A-ZÄÖÜ](?: [a-zäöüßA-ZÄÖÜ]){3,}(?![\w])")
_CAPS = re.compile(r"(?<![\w.])[A-ZÄÖÜ]{2,}(?:-[A-ZÄÖÜ]{2,})*\.?(?![\w])")
_VOWEL = re.compile(r"[AEIOUÄÖÜY]")
# Written in capitals on purpose: statutes, registers, formats. They stay as they are.
_CAPS_KEEP = {"IBAN", "SEPA", "SCHUFA", "DSGVO", "GDPR", "BDSG", "HTML", "JSON", "UTF", "EURO", "AKTE", "ANLAGE",
              "ANLAGEN", "BAFIN", "NATO", "UNO", "OECD", "ADAC", "HUK", "AOK", "DAX", "GEMA", "IHK", "FIFA", "UEFA",
              "COVID", "AIDS", "HIV", "ICD", "ID", "PIN", "TAN", "PUK", "USA", "EU", "UK"}
_CAPS_FORMS = {"GMBH": "GmbH", "GGMBH": "gGmbH", "MBH": "mbH", "KGAA": "KGaA", "GBR": "GbR", "CO.": "Co.", "CO": "Co",
               "UG": "UG", "KG": "KG", "AG": "AG", "OHG": "OHG", "SE": "SE", "EG": "eG", "INC.": "Inc.", "LTD.": "Ltd."}
_CASE_NAME = re.compile(r"\d[ \t]*[–-][ \t]*\Z")
_CAPS_GAP = re.compile(r"[ \t]*[,:;&/]?[ \t]*|[ \t]+(?:und|u\.|von|vom|der|des)[ \t]+")
# A code after its label stays as written: "BIC: COBADEFFXXX", "Ref.: ABCDEF".
_CAPS_CODE = re.compile(r"(?<![\w])(?i:bic|swift|iban|code|id|nr\.?|kennung|kennzeichen|ref\.?|passwort|kennwort)\s*[:#=]?\s*\Z")
_CAPS_LOWER = {"DER", "DIE", "DAS", "DES", "DEN", "DEM", "UND", "VON", "VOM", "ZUM", "ZUR", "GEGEN", "WEGEN", "FÜR", "MIT",
               "BEI", "AUS", "EIN", "EINE", "EINES", "EINER", "IM", "AM", "IN", "AN", "ZU", "AUF", "ODER", "GEB."}


def _caps_edits(view: str) -> list[tuple[int, int, str]]:
    """Title case for runs of capitalised words; a single capitalised word ("BGB", "URTEIL") stays."""
    edits: list[tuple[int, int, str]] = []
    pos = 0
    for line in view.split("\n"):
        # Runs of neighbouring capitalised words ("KLÄGER: HANS MEIER, BIRKENALLEE 9"); a word on its own between
        # figures ("GRUR 2010, 933 – BARBARA BECKER; GRUR") is a citation and stays.
        runs: list[list[re.Match[str]]] = []
        for m in _CAPS.finditer(line):
            if runs and _CAPS_GAP.fullmatch(line, runs[-1][-1].end(), m.start()):
                runs[-1].append(m)
            else:
                runs.append([m])
        for words in runs:
            long = [m for m in words if len(m.group(0).rstrip(".")) >= 3 and m.group(0).rstrip(".") not in _CAPS_KEEP]
            # The name of a decision after its citation ("GRUR 2010, 933 Rn. 32 – BARBARA BECKER") is public.
            if _CASE_NAME.search(line, max(0, words[0].start() - 8), words[0].start()):
                continue
            if len(long) < 2 or not any(len(m.group(0).rstrip(".")) >= 4 and _VOWEL.search(m.group(0))
                                        and m.group(0) not in _CAPS_FORMS for m in long):
                continue
            for m in words:
                word = m.group(0)
                if word in _CAPS_FORMS:
                    new = _CAPS_FORMS[word]
                elif word in _CAPS_LOWER:
                    new = word.lower()
                elif (len(word.rstrip(".")) >= 3 and _VOWEL.search(word) and word.rstrip(".") not in _CAPS_KEEP
                      and not _CAPS_CODE.search(line, max(0, m.start() - 20), m.start())
                      and not (len(word) in (8, 11) and word[4:6] in _BIC_COUNTRIES)):
                    new = "-".join(part.capitalize() for part in word.split("-"))
                else:
                    continue
                if len(new) == len(word) and new != word:
                    edits.append((pos + m.start(), pos + m.end(), new))
        pos += len(line) + 1
    return edits


# Scans and PDF text: a word split at the line end ("Brecht-\nmann", "Kastanien-\nallee"), ligatures ("Hoﬀmann"),
# replacement boxes inside a word ("Kl■ger"), page numbers between two halves of a sentence ("- 2 -", "Seite 2 von 5").
_HYPHEN_BREAK = re.compile(r"(?<=[a-zäöüß])-[ \t]*\r?\n[ \t]*(?=[a-zäöüß])")
_LIGATURE = re.compile("[\ufb00-\ufb06]")
_BOX = re.compile(r"(?<=[^\W\d_])[■�\ufffd](?=[^\W\d_])")
_PAGE_LINE = re.compile(r"[ \t]*\r?\n[ \t]*(?:-[ \t]*\d{1,4}[ \t]*-|Seite[ \t]+\d{1,4}(?:[ \t]+(?:von|/)[ \t]+\d{1,4})?)"
                        r"[ \t]*\r?\n[ \t]*")
# Emojis glued to a name ("❤️Annika❤️", "Lukas🎸") are blanked, same length.
_PICTO = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]")


def _regex_edits(regex: re.Pattern[str], repl: str | None = None):
    def edits(view: str) -> list[tuple[int, int, str]]:
        return [(m.start(), m.end(), repl if repl is not None else "") for m in regex.finditer(view)]
    return edits


def _spaced_edits(view: str) -> list[tuple[int, int, str]]:
    return [(m.start() + i, m.start() + i + 1, "") for m in _SPACED.finditer(view)
            for i, ch in enumerate(m.group(0)) if ch == " "]


# Cyrillic and Greek letters that look like Latin ones, inside a Latin word ("Fеuerstein" with a Cyrillic "е").
_HOMOGLYPHS = str.maketrans("аеорсухіјѕАВЕКМНОРСТХІЈЅΑΒΕΗΙΚΜΝΟΡΤΧΥΖ", "aeopcyxijsABEKMHOPCTXIJSABEHIKMNOPTXYZ")
_MIXED_WORD = re.compile(r"(?<!\w)(?=\w*[A-Za-z])(?=\w*[Ͱ-ϿЀ-ӿ])\w+")


def _homoglyph_edits(view: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group(0).translate(_HOMOGLYPHS)) for m in _MIXED_WORD.finditer(view)]


_VIEW_PASSES = (
    lambda view: [(m.start(), m.end(), "") for m in _INVISIBLE.finditer(view)],
    lambda view: [(m.start(), m.end(), "�") for m in _SURROGATE.finditer(view)],
    _homoglyph_edits,
    lambda view: [(m.start(), m.end(), "") for m in _HYPHEN_BREAK.finditer(view)],
    lambda view: [(m.start(), m.end(), unicodedata.normalize("NFKC", m.group(0))) for m in _LIGATURE.finditer(view)],
    lambda view: [(m.start(), m.end(), "") for m in _BOX.finditer(view)],
    lambda view: [(m.start(), m.end(), " ") for m in _PAGE_LINE.finditer(view)],
    lambda view: [(m.start(), m.end(), " " * len(m.group(0))) for m in _PICTO.finditer(view)],
    lambda view: [(m.start(), m.end(), unicodedata.normalize("NFKC", m.group(0))) for m in _WIDE.finditer(view)],
    _regex_edits(_EMPHASIS), _regex_edits(_LINK_OPEN), _regex_edits(_LINK_CLOSE, " "), _regex_edits(_URL_SPACE, " "),
    _percent_edits,
    _spaced_edits, _caps_edits,
)


def detection_view(text: str) -> tuple[str, list[int] | None]:
    """The cleaned text and, per character of it, the offset in ``text``; None if nothing changed."""
    view, origin = text, None
    for make_edits in _VIEW_PASSES:
        edits = make_edits(view)
        if not edits:
            continue
        index = origin or list(range(len(view)))
        parts: list[str] = []
        new_origin: list[int] = []
        pos = 0
        for start, end, rep in sorted(edits):
            if start < pos:
                continue
            parts.append(view[pos:start])
            new_origin.extend(index[pos:start])
            parts.append(rep)
            # Same length: character by character; otherwise every new character stands for the first old one.
            new_origin.extend(index[start:end] if len(rep) == end - start else [index[start]] * len(rep))
            pos = end
        parts.append(view[pos:])
        new_origin.extend(index[pos:])
        view, origin = "".join(parts), new_origin
    if origin is not None and view == text:
        return text, None
    return view, origin


def _map_back(result: ScanResult, text: str, origin: list[int]) -> ScanResult:
    def span(start: int, end: int) -> tuple[int, int]:
        s = origin[start] if start < len(origin) else len(text)
        e = origin[end - 1] + 1 if 0 < end <= len(origin) else (len(text) if end > len(origin) else s)
        return s, max(s, e)

    def det(d: Detection) -> Detection:
        s, e = span(d.start, d.end)
        return d.model_copy(update={"start": s, "end": e, "text": text[s:e]})

    return result.model_copy(update={
        "detections": [det(d) for d in result.detections],
        "suppressed": [x.model_copy(update={"detection": det(x.detection)}) for x in result.suppressed],
        "signals": [s.model_copy(update=dict(zip(("start", "end"), span(s.start, s.end)))) for s in result.signals],
    })


class DetectorConfig(BaseModel):
    min_confidence: float = Field(0.3, ge=0.0, le=1.0)
    context_window: int = Field(150, ge=0)
    enable_ner: bool = True
    ner_models: dict[str, str] | None = None
    custom_entities: list[dict] = Field(default_factory=list)
    disabled_recognizers: list[str] = Field(default_factory=list)
    # Own brands and products ("ACME" keeps "ACME Bank", "ACME Mastercard"): NER spans starting with one of
    # these words are not personal data and stay unchanged. Rule-based detections are not affected.
    keep_terms: list[str] = Field(default_factory=list)
    # Optional second NER (GLiNER, see detect/gliner_ner.py). Off unless a model is set; defaults come from
    # ANONYMIZER_GLINER_MODEL / ANONYMIZER_GLINER_TYPES / ANONYMIZER_GLINER_THRESHOLD.
    gliner_model: str | None = Field(default_factory=lambda: _gliner_env()["gliner_model"])
    gliner_types: str = Field(default_factory=lambda: _gliner_env()["gliner_types"])
    gliner_threshold: float = Field(default_factory=lambda: _gliner_env()["gliner_threshold"], ge=0.0, le=1.0)


class Detector:
    def __init__(self, config: DetectorConfig | None = None, recognizers: list[Recognizer] | None = None) -> None:
        self.config = config or DetectorConfig()
        base = recognizers if recognizers is not None else builtin_recognizers()
        base = [r for r in base if r.name not in self.config.disabled_recognizers]
        base += [custom_recognizer(spec) for spec in self.config.custom_entities]
        self._ner = (
            SpacyRecognizer(self.config.ner_models, NAME_STOPWORDS | NER_STOPWORDS, keep=self.config.keep_terms)
            if self.config.enable_ner and "spacy_ner" not in self.config.disabled_recognizers else None
        )
        stop = NAME_STOPWORDS | NER_STOPWORDS
        self._gliner = (
            GlinerRecognizer(self.config.gliner_model, parse_types(self.config.gliner_types),
                             self.config.gliner_threshold, stop)
            if self.config.gliner_model and "gliner" not in self.config.disabled_recognizers else None
        )
        self.recognizers: list[Recognizer] = base

    # ------------------------------------------------------------------
    def prefetch(self, texts: list[str], language: str) -> None:
        """Prepare NER for texts that are about to be scanned one by one (see SpacyRecognizer.prefetch)."""
        if self._ner is not None and texts:
            try:
                self._ner.prefetch(texts, language)
            except NERUnavailable:
                pass  # scan() reports it

    def scan(self, text: str, language: str | None = None) -> ScanResult:
        view, origin = detection_view(text)
        if origin is None:
            return self._scan(text, language)
        # Detection runs on the cleaned view; every span is mapped back to the original text.
        return _map_back(self._scan(view, language), text, origin)

    def _scan(self, text: str, language: str | None = None) -> ScanResult:
        lang = language or detect_language(text)
        warnings: list[str] = []
        candidates: list[Detection] = []
        for recognizer in self.recognizers:
            if supports(recognizer, lang):
                candidates.extend(recognizer.analyze(text, lang))
        if self._ner is not None:
            try:
                candidates.extend(self._ner.analyze(text, lang))
            except NERUnavailable as exc:
                warnings.append(f"NER disabled: {exc}")
        if self._gliner is not None:
            try:
                candidates.extend(self._gliner.analyze(text, lang))
            except NERUnavailable as exc:
                warnings.append(f"GLiNER disabled: {exc}")

        candidates = [cut for det in candidates if (cut := split_at_breaks(text, det)) is not None]
        candidates = extend_names_by_ner(courts_yield_to_names(candidates))
        accepted, _ = resolve_overlaps(candidates)
        candidates.extend(propagate_mentions(text, accepted))
        accepted, suppressed = resolve_overlaps(candidates)
        accepted = assign_refs(accepted)

        # Cues inside a detected span (e.g. "example" in an e-mail domain)
        # describe the value, not the document.
        values = [d for d in accepted if d.entity_type in VALUE_TYPES]  # sorted, non-overlapping
        value_starts = [d.start for d in values]

        def inside_value(s: Signal) -> bool:
            i = bisect_right(value_starts, s.start)
            return i > 0 and s.end <= values[i - 1].end

        signals = [s for s in find_signals(text) if not inside_value(s)]
        index = SignalIndex(signals)
        final: list[Detection] = []
        for det in accepted:
            det = det.model_copy(update={
                "signals": index.near(text, det.start, det.end, self.config.context_window),
            })
            if det.confidence < self.config.min_confidence:
                suppressed.append(Suppressed(detection=det, overlapped_by="", reason="below_min_confidence"))
                continue
            final.append(det)
        return ScanResult(language=lang, detections=final, suppressed=suppressed, signals=signals, warnings=warnings)


# ----------------------------------------------------------------------
# A name never runs across a table cell ("Apotheke am Harras\tRezept") and, from statistical NER, not across a
# line ("Sabine Wolf-Kaya\nGesendet:", "Dr. Vogt\nRichterin"). Addresses may run across lines and are left alone.
_NAME_TYPES = {E.PERSON, E.ORGANIZATION, E.LOCATION}
_CELL_BREAK = re.compile(r"[^\S\n]*\t\s*")
_LINE_BREAK = re.compile(r"\s*[\t\n]\s*")


def split_at_breaks(text: str, det: Detection) -> Detection | None:
    """The first part of a name span that crosses a tab (from NER also a line break); None if nothing is left."""
    if det.entity_type not in _NAME_TYPES:
        return det
    statistical = det.recognizer in STATISTICAL_RECOGNIZERS
    value = text[det.start:det.end]
    if "\t" not in value and not (statistical and "\n" in value):
        return det
    first = (_LINE_BREAK if statistical else _CELL_BREAK).split(value.strip(), 1)[0]
    if len(first) < 2:
        return None
    start = det.start + value.index(first)
    return make_detection(det.entity_type, det.category, start, start + len(first), first, det.confidence,
                          det.recognizer, det.validated, det.attributes)


def extend_names_by_ner(candidates: list[Detection]) -> list[Detection]:
    """A rule name that stops early ("Beklagter: Marlene" before an unusual letter, "Jason Mc" before "Allister") loses
    the rest to its own higher rank. A statistical person starting inside it and reaching further on the same line
    shows where the name ends; the rule span takes that end."""
    ner = [d for d in candidates if d.entity_type == E.PERSON and d.recognizer in STATISTICAL_RECOGNIZERS]
    if not ner:
        return candidates
    out: list[Detection] = []
    for det in candidates:
        if det.entity_type == E.PERSON and det.recognizer not in STATISTICAL_RECOGNIZERS:
            longer = [n for n in ner if det.start <= n.start < det.end < n.end and "\n" not in n.text]
            if longer:
                best = max(longer, key=lambda n: n.end)
                full = det.text + best.text[det.end - best.start:]
                det = make_detection(det.entity_type, det.category, det.start, best.end, full, det.confidence,
                                     det.recognizer, det.validated, det.attributes)
        out.append(det)
    return out


def courts_yield_to_names(candidates: list[Detection]) -> list[Detection]:
    """"Richterin am Amtsgericht Marion Seidelbast": the court rule takes "Marion" for the city, but a person reaching
    past the court's end shows that the court ends before it. Courts stay readable, so the name must not be inside."""
    persons = [d for d in candidates if d.entity_type == E.PERSON]
    out: list[Detection] = []
    for det in candidates:
        if det.entity_type == E.COURT and " " in det.text:
            clash = [p for p in persons if det.start < p.start < det.end < p.end]
            if clash:
                cut = min(p.start for p in clash)
                head = det.text[:cut - det.start].rstrip()
                if not head or " " in head:
                    pass
                elif head.isupper() or len(head) <= 5:
                    continue  # "LG Anna Berger": a greeting with a name, "LG" alone is no court
                else:
                    det = make_detection(det.entity_type, det.category, det.start, det.start + len(head), head,
                                         det.confidence, det.recognizer, det.validated, det.attributes)
        out.append(det)
    return out


def _rank(det: Detection) -> tuple:
    rank = SPECIFICITY.get(det.entity_type, CUSTOM_RANK if det.recognizer.startswith("custom:") else 0)
    # Deterministic rules beat statistical NER on any overlap.
    return (det.validated is True, STATISTICAL_RECOGNIZERS.get(det.recognizer, RULE_TIER), rank, det.end - det.start,
            det.confidence)


def resolve_overlaps(candidates: list[Detection]) -> tuple[list[Detection], list[Suppressed]]:
    """Greedy, deterministic: best-ranked span wins, losers are reported."""
    # Collapse identical spans of the same type (several recognizers agree).
    unique: dict[tuple[str, int, int], Detection] = {}
    for det in candidates:
        key = (det.entity_type, det.start, det.end)
        if key not in unique or _rank(det) > _rank(unique[key]):
            unique[key] = det
    ordered = sorted(unique.values(), key=lambda d: (_rank(d), -d.start), reverse=True)
    # Accepted spans never overlap, so they are kept sorted by start and an
    # overlap can only involve the neighbours found by bisect.
    starts: list[int] = []
    accepted: list[Detection] = []
    order: dict[str, int] = {}
    suppressed: list[Suppressed] = []
    for det in ordered:
        i = bisect_right(starts, det.start)
        blockers = [accepted[i - 1]] if i and accepted[i - 1].end > det.start else []
        j = i
        while j < len(starts) and starts[j] < det.end:
            blockers.append(accepted[j])
            j += 1
        if not blockers:
            starts.insert(i, det.start)
            accepted.insert(i, det)
            order[det.id] = len(order)
        else:
            blocker = min(blockers, key=lambda a: order[a.id])  # the best-ranked one
            suppressed.append(Suppressed(detection=det, overlapped_by=blocker.id, reason="overlap"))
    return accepted, suppressed


def _surname(name: str) -> str | None:
    last = name.split(" ")[-1]
    if len(last) < 3 or last in NAME_STOPWORDS:
        return None
    return last


def propagate_mentions(text: str, accepted: list[Detection]) -> list[Detection]:
    """Find further mentions of already detected persons.

    "Max Mustermann ... Herr Mustermann ... Mustermann" -> all three are
    marked. Surnames are only propagated when they are unambiguous in the
    document (two different people called Mustermann -> no surname matches).
    """
    out_orgs = _propagate_companies(text, accepted)
    persons = [d for d in accepted if d.entity_type == E.PERSON]
    full_names = {d.text for d in persons if " " in d.text}
    surname_owners: dict[str, set[str]] = defaultdict(set)
    for name in full_names:
        if (s := _surname(name)) is not None:
            surname_owners[s].add(name)
    roles = {d.text: d.attributes.get("role") for d in persons if d.attributes.get("role")}

    out: list[Detection] = []
    targets: dict[str, float] = {name: 0.8 for name in full_names}
    for surname, owners in surname_owners.items():
        if len(owners) == 1:
            targets.setdefault(surname, 0.7)
            if (owner := next(iter(owners))) in roles:
                roles.setdefault(surname, roles[owner])
    for d in persons:  # single-token anchors such as "Herr Mustermann"
        # A first name from the list stands alone by definition and is found by its rule wherever it is alone;
        # spreading it would reach full names of other people and places ("Ben" -> "Ben Guerdane").
        if d.recognizer == "person_first_name":
            continue
        if " " not in d.text and _surname(d.text) and len(surname_owners.get(d.text, ())) <= 1:
            targets.setdefault(d.text, 0.7)
    # The first name of exactly one full name ("Claudia Bergmann ... Claudia möchte").
    first_owners: dict[str, set[str]] = defaultdict(set)
    for name in full_names:
        tokens = name.split(" ")
        if (len(tokens) > 1 and _FIRST_NAME.fullmatch(tokens[0]) and tokens[0] not in NAME_STOPWORDS
                and _surname(name) is not None):
            first_owners[tokens[0]].add(name)
    firsts: set[str] = set()
    for first, owners in first_owners.items():
        if len(owners) == 1 and first not in surname_owners:
            targets.setdefault(first, 0.6)
            firsts.add(first)
    for value, confidence in targets.items():
        attrs = {"role": roles[value]} if value in roles else {}
        # Also the spelling used in a rubrum or signature block ("MAX MUSTERMANN").
        # Arbitrary case is not matched: "Weiß" must not hit the verb "weiß".
        variants = [value]
        if (upper := value.upper()) != value and upper.split()[0] in text:
            variants.append(upper)
        single = " " not in value
        for variant in variants:
            pattern = INNER_WS.join(re.escape(token) for token in variant.split())
            # Genitive and possessive belong to the name: "Brenningers Aussage", "Müller's Anwalt", "Strauß' Anwalt".
            # A bare apostrophe only after s/x/z/ß, otherwise it closes a quote ('Grabowski').
            for m in re.finditer(rf"(?<![\w-]){pattern}(?:s|['’]s|(?<=[sxzß])['’])?(?![\w-])", text):
                # After an article a single word is the noun, not the person: "nach dem Sommer", "der Richter am
                # Amtsgericht" next to a "Frau Sommer" or "Herr Richter".
                # A first name keeps it in speech ("hier is der Gerd") unless it is a noun as well ("der Rose").
                if single and _ARTICLE_BEFORE.search(text, max(0, m.start() - 8), m.start()) and not (
                        value in firsts and value not in _nouns()):
                    continue
                # A genitive of a surname that is also a noun is the noun: "des Richters Knoll" next to "Herr Richter".
                if single and len(m.group(0)) > len(value) and value in _nouns():
                    continue
                out.append(make_detection(E.PERSON, Category.PERSONAL_DATA, m.start(), m.end(), m.group(0),
                                          confidence, "person_propagation", attributes=attrs))
    return out + out_orgs


_COMPANY_FORM = re.compile(r"\s(?:GmbH(?:\s&\sCo\.\sKG)?|AG|SE|KG|KGaA|OHG|GbR|UG|eG|Ltd\.?|LLC|LLP|Inc\.|B\.V\.|"
                           r"S\.à\s?r\.l\.|S\.A\.|Oyj?|AB|ApS|A/S)\b.*$")


def _propagate_companies(text: str, accepted: list[Detection]) -> list[Detection]:
    """"Trevanto GmbH ... Trevanto zahlt": the distinctive first word of a company with a legal form names the company
    on its own later in the document. Ordinary words ("Deutsche", "Bau", "Holding") are no such name."""
    from anonymizer.detect.ner import common_nouns, common_words  # noqa: PLC0415

    # A surname of a person in the text is not taken for the company: "Frau Keller ... Keller Logistik AG".
    surnames = {w for d in accepted if d.entity_type == E.PERSON for w in d.text.split()}
    heads: set[str] = set()
    for d in accepted:
        if d.entity_type != E.ORGANIZATION or not _COMPANY_FORM.search(d.text):
            continue
        head = d.text.split()[0].strip(",")
        if (len(head) >= 4 and head[0].isupper() and head.isalpha() and head not in NAME_STOPWORDS
                and head not in common_nouns() and head.lower() not in common_words() and head not in surnames):
            heads.add(head)
    out: list[Detection] = []
    for head in heads:
        for m in re.finditer(rf"(?<![\w-]){re.escape(head)}(?:s|['’]s)?(?![\w-])", text):
            if _SALUTATION_BEFORE.search(text, max(0, m.start() - 12), m.start()):
                continue
            out.append(make_detection(E.ORGANIZATION, Category.PERSONAL_DATA, m.start(), m.end(), m.group(0), 0.6,
                                      "organization_propagation"))
    return out


_SALUTATION_BEFORE = re.compile(r"(?<![\w-])(?:Herrn?|Frau|Hr\.|Fr\.|Dr\.|Prof\.|Mr\.?|Mrs\.?|Ms\.?)\s+\Z")


def _nouns() -> frozenset[str]:
    from anonymizer.detect.ner import common_nouns  # noqa: PLC0415

    return common_nouns()


_FIRST_NAME = re.compile(r"[A-ZÄÖÜ][a-zäöüßéèáàçğşı]{2,}(?:-[A-ZÄÖÜ][a-zäöüß]+)?")
_ARTICLE_BEFORE = re.compile(r"(?<![\w-])(?i:der|die|das|dem|den|des|ein|eine|einem|einen|eines|einer|im|am|vom|zum|zur|"
                             r"beim|ins|kein|keine|jeder|jede|jedes|dieser|diese|dieses)\s+\Z")


def _squash(text: str) -> str:
    return " ".join(text.split())


_FOLD = str.maketrans({"ı": "i", "ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d", "ß": "ss"})
_NAME_TITLES = {"dr", "prof", "dipl", "med", "phil", "jur", "herr", "herrn", "frau", "hr", "fr"}


def _fold(word: str) -> str:
    """Case and accents do not make another name: "Yılmaz" = "yilmaz", "Müller" = "muller"."""
    decomposed = unicodedata.normalize("NFKD", word.translate(_FOLD))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def _name_tokens(text: str) -> list[str]:
    """Folded name words without titles and salutations ("Dr. med. Ömer Doğan" -> ["omer", "dogan"])."""
    tokens = [_fold(t.strip(",;:")) for t in text.split()]
    return [t for t in tokens if t and t.rstrip(".") not in _NAME_TITLES]


def _is_initial(token: str) -> bool:
    return len(token.rstrip(".")) == 1 and token.endswith(".")


def assign_refs(detections: list[Detection]) -> list[Detection]:
    """Attach opaque, document-local reference ids (``person_1``) that group
    mentions of the same entity. Used for consistent pseudonymization. The
    ref is never derived from the raw value."""
    persons = [d for d in detections if d.entity_type == E.PERSON]
    # "MAX MUSTERMANN", "Max\nMustermann", "max mustermann" and "Ömer Yılmaz"/"Yilmaz" are spelled alike.
    full: set[str] = set()                                  # folded full names: first name(s) and surname
    by_surname: dict[str, set[str]] = defaultdict(set)
    by_first: dict[str, set[str]] = defaultdict(set)
    for det in persons:
        tokens = _name_tokens(det.text)
        if len(tokens) > 1 and not _is_initial(tokens[0]) and len(tokens[-1]) >= 3:
            name = " ".join(tokens)
            full.add(name)
            by_surname[tokens[-1]].add(name)
            by_first[tokens[0]].add(name)

    def person_key(det: Detection) -> str:
        tokens = _name_tokens(det.text)
        name = " ".join(tokens)
        if name in full or not tokens:
            return name
        if len(tokens) == 1:
            # A surname ("Herr Schneider") or a first name ("Kevin") that belongs to exactly one full name.
            for index in (by_surname, by_first):
                if len(owners := index.get(tokens[0], ())) == 1:
                    return next(iter(owners))
            return name
        # Initials before the surname: "K. Wiesböck", "J. Hoffmann-Öztürk".
        if all(_is_initial(t) for t in tokens[:-1]):
            owners = {n for n in by_surname.get(tokens[-1], ()) if n[0] == tokens[0][0]}
            if len(owners) == 1:
                return next(iter(owners))
        return name

    # "Trevanto" and "Trevanto's" after "Trevanto GmbH" are the same company (see _propagate_companies).
    companies: dict[str, str] = {}
    for det in detections:
        if det.entity_type == E.ORGANIZATION and _COMPANY_FORM.search(det.text):
            companies.setdefault(det.text.split()[0].strip(","), _squash(det.text))

    def canonical(det: Detection) -> str:
        if det.entity_type == E.PERSON:
            return person_key(det)
        short = re.sub(r"(?:s|['’]s)$", "", det.text)
        return companies.get(det.text) or companies.get(short) or _squash(det.text)

    counters: dict[str, int] = defaultdict(int)
    refs: dict[tuple[str, str], str] = {}
    out: list[Detection] = []
    for det in detections:
        if det.entity_type not in (E.PERSON, E.ORGANIZATION):
            out.append(det)
            continue
        key = (det.entity_type, canonical(det))
        if key not in refs:
            counters[det.entity_type] += 1
            refs[key] = f"{det.entity_type}_{counters[det.entity_type]}"
        out.append(det.model_copy(update={"attributes": {**det.attributes, "ref": refs[key]}}))
    # Propagate roles across all mentions of the same ref.
    role_by_ref = {d.attributes["ref"]: d.attributes["role"] for d in out if "ref" in d.attributes and "role" in d.attributes}
    return [
        d.model_copy(update={"attributes": {**d.attributes, "role": role_by_ref[d.attributes["ref"]]}})
        if d.attributes.get("ref") in role_by_ref and "role" not in d.attributes else d
        for d in out
    ]
