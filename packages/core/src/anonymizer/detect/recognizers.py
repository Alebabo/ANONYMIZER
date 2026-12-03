"""Built-in recognizers for German and English legal text.

All recognizers are deterministic. Known limitations are documented in
``docs/detection.md`` and in the test corpus (``known_false_negatives`` /
``known_false_positives``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from anonymizer.detect import validators as v
from anonymizer.detect.base import Pattern, RegexRecognizer, lexicon
from anonymizer.detect.temporal import TEMPORAL_PHRASE
from anonymizer.models import DEFAULT_CATEGORIES, Category, Detection, EntityType as E, make_detection

I = re.IGNORECASE

# --------------------------------------------------------------------------
# Contact data
# --------------------------------------------------------------------------

EMAIL = RegexRecognizer(
    "email", E.EMAIL,
    [Pattern(r"(?<![\w.+%-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])", 0.95)],
)

PHONE = RegexRecognizer(
    "phone", E.PHONE,
    # Blocks are separated by spaces only: a number never runs into the next line ("+43 664 1234567\n10:10 Agent").
    [
        # German international: +49 30 1234567, 0049 (0)171 123 4567
        # Single digits only as a block of their own: +49 160 9 77 42 103
        Pattern(r"(?<![\w/.+])(?:\+49|0049)[ ]?(?:\(0\)[ ]?)?\(?\d{2,5}\)?(?:[ /-]?\d{2,}|[ ]\d){1,5}(?![\w/])", 0.8),
        # German national with separator after area code: 030 12345678, 0171/1234567
        Pattern(r"(?<![\w/.,])(?<!\d-)0\d{2,5}(?:[ ]?/[ ]?|[ ]|-)\d{2,}(?:[ -]\d{2,})*(?![\w/.,]\d)", 0.7),
        # Slash or dash after the area code, then short blocks: 089 – 6 90 12 34, 0911 / 7 89 01 23, 0171 – 4482910
        Pattern(r"(?<![\w/.,])(?<!\d-)0\d{2,5}[ ]?[-–—/][ ]?\d{1,8}(?:[ ]\d{1,4}){0,5}(?![\w/.,]\d)", 0.7),
        # Dots between the blocks: 0911.23456.399
        Pattern(r"(?<![\w/.,])(?<!\d-)0\d{2,5}\.\d{3,8}(?:\.\d{1,5})?(?![\w/.,]\d)", 0.6),
        # Area code in brackets, also in pairs of digits: (030) 1234567, (0 92 74) 88-41 07, (09 11) 2 34 56-0
        Pattern(r"(?<![\w(])\(0\d{2,5}\)[ ]?\d{2,}(?:[ /-]\d{2,})*(?![\w/])", 0.75),
        Pattern(r"(?<![\w(])\(0\d?(?:[ ]\d{1,3}){1,3}\)[ ]?\d{1,4}(?:[ -]\d{1,4}){0,5}(?![\w/])", 0.7),
        # Other international numbers
        Pattern(r"(?<![\w+])\+(?!49)\d{1,3}[ -]?\(?\d{1,4}\)?(?:[ -]?\d{2,}){2,5}(?!\w)", 0.75),
        # US: (555) 123-4567, 555-123-4567
        Pattern(r"(?<![\w(])(?:\(\d{3}\)[ ]?|\d{3}[ .-])\d{3}[ .-]\d{4}(?!\w)", 0.6),
    ],
    validator=v.phone_digit_count_ok,
    checksum=False,
    context_words=[r"tel\.?", r"telefon", r"phone", r"mobil", r"mobile", r"handy", r"fax", r"rufnummer"],
    context_boost=0.15,
)

# --------------------------------------------------------------------------
# Financial
# --------------------------------------------------------------------------


class IbanRecognizer:
    """Finds IBANs and trims greedy matches to the country-specific length."""

    name = "iban"
    languages: frozenset[str] = frozenset()
    _candidate = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,32}")
    _lower = re.compile(r"(?<![A-Za-z0-9])[a-z]{2}\d{2}(?:[ ]?[a-z0-9]){11,32}")
    _label = re.compile(r"iban|konto|account", I)

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._candidate.finditer(text):
            raw = m.group(0)
            country = raw[:2]
            length = v.IBAN_LENGTHS.get(country)
            end = self._cut(raw, length) if length else len(raw.rstrip())
            if end is None:
                continue
            value = raw[:end]
            start = m.start()
            valid = v.iban_is_valid(value)
            labeled = self._label.search(text[max(0, start - 40):start]) is not None
            if not valid and not labeled:
                continue
            yield make_detection(
                E.IBAN, Category.FINANCIAL_DATA, start, start + end, value,
                0.99 if valid else 0.5, self.name, validated=valid,
            )
        for m in self._lower.finditer(text):  # chats in lower case: only with a valid checksum
            raw = m.group(0).upper()
            length = v.IBAN_LENGTHS.get(raw[:2])
            end = self._cut(raw, length) if length else None
            if end is not None and v.iban_is_valid(raw[:end]):
                yield make_detection(E.IBAN, Category.FINANCIAL_DATA, m.start(), m.start() + end, m.group(0)[:end],
                                     0.95, self.name, validated=True)

    @staticmethod
    def _cut(raw: str, length: int) -> int | None:
        count = 0
        for i, ch in enumerate(raw):
            if ch != " ":
                count += 1
                if count == length:
                    return i + 1
        return None


IBAN = IbanRecognizer()

BIC = RegexRecognizer(
    "bic", E.BIC,
    [Pattern(r"(?i:\b(?:BIC|SWIFT)(?:[- ]?Code)?\s*:?\s*)(?P<v>[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)\b", 0.9, group="v")],
)

CREDIT_CARD = RegexRecognizer(
    "credit_card", E.CREDIT_CARD,
    # Not the digits of a phone number after "+" ("+49 160 9 77 42 103" passes the Luhn check).
    [Pattern(r"(?<![\d+-])(?:\d[ -]?){12,18}\d(?![\d-])", 0.9)],
    validator=v.luhn_is_valid,
    context_words=[r"kreditkarte", r"karte", r"credit card", r"card", r"visa", r"mastercard", r"amex"],
)

_AMOUNT = r"\d+(?:[.,\u00a0 ]\d{3})*(?:[.,]\d{1,2})?"
MONEY = RegexRecognizer(
    "money", E.MONEY,
    [
        Pattern(rf"(?:€|EUR|USD|CHF|GBP|£|\$)\s?{_AMOUNT}(?!\d)", 0.85),
        Pattern(rf"(?<![\d.,]){_AMOUNT}\s?(?:€|EUR\b|Euro\b|USD\b|CHF\b|GBP\b|US-Dollar\b|Dollar\b)", 0.85),
        # Deal values in millions, with or without currency, and further ISO currencies (M&A, second red-team run).
        Pattern(rf"(?:(?:PLN|SEK|DKK|NOK|CZK|HUF|JPY|CNY)\s?)?(?<![\d.,]){_AMOUNT}\s?(?i:Mio\.?|Mrd\.?|Millionen|Milliarden|"
                rf"Tsd\.?)(?:\s?(?:€|EUR|Euro|USD|CHF|GBP|PLN|SEK|DKK|NOK|CZK)\b)?", 0.8),
        Pattern(rf"(?:PLN|SEK|DKK|NOK|CZK|HUF|JPY|CNY)\s?{_AMOUNT}(?!\d)", 0.8),
    ],
)

TAX_ID = RegexRecognizer(
    "de_tax_id", E.TAX_ID,
    [Pattern(r"(?<![\d/])[1-9]\d(?: ?\d{3}){3}(?![\d/])", 0.95)],
    languages=["de", "en"],
    validator=v.german_tax_id_is_valid,
    context_words=[r"steuer-?id", r"steueridentifikationsnummer", r"identifikationsnummer", r"idnr\.?", r"tin\b", r"tax id"],
    context_boost=0.04,
    invalid_confidence=0.6,
)

TAX_NUMBER = RegexRecognizer(
    "de_tax_number", E.TAX_NUMBER,
    [Pattern(r"(?i:\b(?:Steuernummer|St\.?-?Nr\.?)\s*:?\s*)(?P<v>\d{2,3}/\d{3,4}/\d{4,5})", 0.95, group="v")],
)

VAT_ID = RegexRecognizer(
    "vat_id", E.VAT_ID,
    [Pattern(r"\b(?:DE ?\d{9}|DE ?\d{3}(?: \d{3}){2}|ATU ?\d{8}|FR[A-Z0-9]{2}\d{9}|NL\d{9}B\d{2}|CHE[- ]?\d{3}\.\d{3}\.\d{3})\b", 0.85)],
    context_words=[r"ust-?id(?:nr)?\.?", r"umsatzsteuer", r"vat"],
)

SOCIAL_SECURITY = RegexRecognizer(
    "social_security", E.SOCIAL_SECURITY_NUMBER,
    [
        # German Rentenversicherungsnummer: 12 150385 M 012
        Pattern(r"\b\d{2}\s?\d{6}\s?[A-Z]\s?\d{3}\b", 0.85),
    ],
    context_words=[r"sozialversicherungs?(?:nummer|-nr\.?)", r"rentenversicherungsnummer", r"sv-nr\.?", r"svnr"],
)

US_SSN = RegexRecognizer(
    "us_ssn", E.SOCIAL_SECURITY_NUMBER,
    [Pattern(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])", 0.6)],
    languages=["en"],
    validator=v.us_ssn_is_plausible,
    checksum=False,
    context_words=[r"ssn", r"social security"],
    context_boost=0.3,
)

# --------------------------------------------------------------------------
# Addresses
# --------------------------------------------------------------------------

_CAP = r"[A-ZÄÖÜ][a-zäöüß]+"
_STREET_SUFFIX = r"(?:straße|strasse|str\.?|weg|platz|allee|gasse|ring|damm|ufer|chaussee|steig|stieg|pfad|markt|hof|höhe|halde|kamp)"
_STREET_WORD = r"(?:Straße|Strasse|Str\.|Weg|Platz|Allee|Gasse|Ring|Damm|Ufer|Chaussee)"
# Parking spaces and playgrounds are no streets ("Stellplatz 7", "Spielplatz 2").
_NO_STREET = r"(?:Stell|Park|Spiel|Arbeits|Abstell|Tief|Sitz|Liege|Camping|Fest|Zelt|Steh|Sport)platz\b"
# "12", "12a", "12 a", "12a-c", "3-7", "21/1", "47/3/12"
_HOUSE_NO = r"\d{1,4}\s?[a-z]?(?:\s?[-–]\s?(?:\d{1,4}[a-z]?|[a-z]))?(?:/\d{1,3}){0,2}"
# Capitalised function words that start the next sentence, never part of a city name or a file number.
_SENTENCE_START = (r"(?:Der|Die|Das|Den|Dem|Des|Ein|Eine|Einer|Es|Er|Sie|Wir|Ich|In|Im|Am|An|Auf|Aus|Bei|Mit|Nach|"
                   r"Von|Vom|Zu|Zum|Zur|Und|Für|Gegen|Wie|The|A|On|At|And|For)\b")
# The second part of a city stays on the same line ("Frankfurt am Main", "Berlin-Mitte"); a line break or the
# next sentence ("10115 Berlin\n\nIn der Sache") ends it.
# A second capitalised word only with a hyphen, a particle or after a prefix ("Bad Kreuznach", "Halle an der Saale"):
# "Amtsgericht Marion Seidelbast" is the court followed by a judge's name, and courts are sent unchanged.
_NOT_CITY = (r"(?:Euro|EUR|Mitarbeiter\w*|Stück|Personen|Einwohner\w*|Tonnen|Kilometer|Jahre[n]?|Tage[n]?|"
             r"Menschen|Nutzer\w*|Kunden|Fälle[n]?|Exemplare[n]?|Besucher\w*|Seiten|Mal|Uhr)\b")
_DE_CITY = (rf"(?:(?:Bad|Sankt|St\.|Neu|Alt|Groß|Klein|Hohen|Bergisch|Schwäbisch|Hann\.)[ \t])?{_CAP}"
            rf"(?:-{_CAP}|[ \t](?:am|an der|im|a\.\s?d\.)[ \t]?(?!{_SENTENCE_START}){_CAP})?")

ADDRESS = RegexRecognizer(
    "address", E.ADDRESS,
    [
        Pattern(
            # Start only at a token start: with a plain \b every part of a long
            # hyphenated chain is a start and the scan becomes quadratic.
            # Streets named after people are hyphenated throughout ("Elzbieta-Rogge-Straße 329").
            rf"(?<![\w-])(?!{_NO_STREET})(?:{_CAP}(?:-{_CAP})*{_STREET_SUFFIX}|{_CAP}(?:-{_CAP})+-{_STREET_WORD}"
            rf"|{_CAP}(?:\s{_CAP})?\s{_STREET_WORD})"
            rf"\s{_HOUSE_NO}(?:,?\s+\d{{5}}[ \t]+{_DE_CITY})?(?!\w)",
            0.85,
        ),
        Pattern(
            # With a preposition but without postcode, after a cue for a home ("wohnt jetzt Am Kapellenfeld 6").
            rf"(?<![\w-])(?i:wohn\w{{0,6}}|lebt|leben|zieht|gezogen|anschrift|adresse|lage)[ ]?:?[ ]"
            rf"(?:(?i:jetzt|nun|seit \w+)[ ])?(?:in[ ](?=der |den ))?"
            rf"(?P<v>(?i:am|an der|an den|im|in der|in den|der|den|auf der|auf dem|zum|zur|hinter der|hinter dem|"
            rf"unter den|vor dem)\s{_CAP}(?:[ -]{_CAP})?\s{_HOUSE_NO})(?!\w)",
            0.75, group="v",
        ),
        Pattern(
            # Streets without a street word, named with a preposition ("Am Wall 112", "An der Alster 5",
            # "Im Tal 3"). Only with postcode and city right after it, so "Im Jahr 2025" or "Am Ende 3
            # Wochen" never match. Separators include OCR and letterhead forms ("Am Wall 112 · 28195 Bremen").
            rf"(?<![\w-])(?:Am|An der|An den|Im|In der|In den|Auf der|Auf dem|Auf den|Zum|Zur|Hinter der|"
            rf"Hinter dem|Unter den|Vor dem|Bei der|Beim)\s{_CAP}(?:[ -]{_CAP})?\s{_HOUSE_NO}"
            rf"(?:\s*[,·•|–-]\s*|\s+)\d{{5}}[ \t]+{_DE_CITY}(?!\w)",
            0.8,
        ),
        Pattern(
            # Streets without a street word, with postcode and city: "Rosenhang 3-7, 72762 Reutlingen",
            # "Neuer Wall 54 | 20354 Hamburg", "Unterdorf 12, 6430 Schwyz" (4 digits only after a comma).
            rf"(?<![\w-])(?![\w-]*{_STREET_SUFFIX}\s){_CAP}(?:[ -]{_CAP})?\s{_HOUSE_NO}(?:\s*[,·•|–]\s*(?:(?:A|CH|FL|D)-)?\d{{4,5}}|\s+\d{{5}})"
            rf"[ \t]+(?!{_NOT_CITY}){_DE_CITY}(?!\w)",
            0.75,
        ),
        Pattern(
            # Streets named after a date or a place: "Straße des 17. Juni 112", "Platz der Republik 1".
            r"(?<![\w-])(?:Straße|Platz|Allee|Ufer|Brücke)\s(?:des|der|am|an der)\s[^\n,;]{2,25}?\s\d{1,4}[a-z]?(?![\w.])",
            0.75,
        ),
        Pattern(r"(?<![\w-])Postfach\s\d{1,3}(?:\s?\d{2,3}){0,3}(?![\w])", 0.8),
        Pattern(
            r"\b\d{1,5}\s(?:[A-Z][a-z]+\s){1,3}(?:Street|St\.|Avenue|Ave\.|Road|Rd\.|Lane|Ln\.|Boulevard|Blvd\.|Drive|Way|Place)"
            r"(?:,\s[A-Z][a-z]+(?:\s[A-Z][a-z]+)?(?:,\s[A-Z]{2}\s\d{5})?)?",
            0.8,
        ),
    ],
)

# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

_MONTHS = {
    "jan": 1, "jän": 1, "feb": 2, "mär": 3, "mae": 3, "mar": 3, "apr": 4, "mai": 5, "may": 5,
    "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12,
}
_MONTH_NAMES = (
    r"(?:Januar|Jänner|Februar|Feber|März|Maerz|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
    r"|January|February|March|May|June|July|October|December"
    r"|Jan|Feb|Mär|Mar|Apr|Jun|Jul|Aug|Sept?|Okt|Oct|Nov|Dez|Dec)\.?"
)
_DOB_LABEL = re.compile(
    r"(?:geb\.|geboren(?:\s+am)?|geburtsdatum|geburtstag|born(?:\s+on)?|date of birth|d\.?o\.?b\.?|(?<![\w*])\*)\s*[:,]?\s*$",
    I,
)


class DateRecognizer:
    """Calendar dates. Promoted to ``date_of_birth`` when labelled as such."""

    name = "date"
    languages: frozenset[str] = frozenset()
    _patterns = [
        # A following time of day belongs to the date ("19.10.2026 00:09", "2026-11-09T23:23:34.118546047Z").
        re.compile(r"(?<![\d.])(?P<d>\d{1,2})\.\s?(?P<m>\d{1,2})\.\s?(?P<y>\d{4}|\d{2})(?![\d.]\d)"
                   # Same cell only: "04.11.2026\t06:10" keeps the time column.
                   r"(?:,?[ ](?:um[ ])?\d{1,2}:\d{2}(?::\d{2})?(?:[ ]?Uhr)?(?!\d))?"),
        re.compile(r"(?<!\d)(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})(?!\d)"
                   r"(?:[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d{1,9})?)?(?:Z|[+-]\d{2}:?\d{2})?(?![\d:]))?"),
        re.compile(rf"(?<!\d)(?P<d>\d{{1,2}})\.?\s(?P<mn>{_MONTH_NAMES})\s(?P<y>\d{{4}})(?!\d)"),
        re.compile(rf"\b(?P<mn>{_MONTH_NAMES})\s(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,\s(?P<y>\d{{4}})(?!\d)"),
        re.compile(r"(?<![\d/])(?P<m>\d{1,2})/(?P<d>\d{1,2})/(?P<y>\d{4})(?![\d/])"),
        # German order with slashes ("15/06/1968"); "05/06/1968" fits both patterns with the same span.
        re.compile(r"(?<![\d/])(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})(?![\d/])"),
        # Without a year: "Entlassung: 03.11.", "am 2.3.", "20. Oktober", "14. mai". Not at the start of a line
        # ("2.3. Ergebnisse" is a heading) and not after a reference word ("Nr. 3.2.", "Ziff. 1.4.", "Version 4.2.").
        re.compile(r"(?<![\d.§/])(?<!^)(?<!\n)(?<![Nn]r\. )(?<!Ziff\. )(?<!Rn\. )(?<!Tz\. )(?<!Version )"
                   r"(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?![\d.]|[ ]?\d{2,4}(?!\d))"),
        re.compile(rf"(?<![\d.§])(?P<d>\d{{1,2}})\.[ ](?P<mn>(?i:Januar|Jänner|Februar|Feber|März|April|Mai|Juni|Juli|"
                   rf"August|September|Oktober|November|Dezember))(?!\w|[ ]\d{{4}})"),
    ]

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for regex in self._patterns:
            for m in regex.finditer(text):
                groups = m.groupdict()
                month = int(groups["m"]) if groups.get("m") else _MONTHS.get(groups["mn"].lower()[:3])
                day = int(groups["d"])
                if not month or not 1 <= month <= 12 or not 1 <= day <= 31:
                    continue
                start, end = m.span()
                is_dob = _DOB_LABEL.search(text[max(0, start - 30):start]) is not None
                yield make_detection(
                    E.DATE_OF_BIRTH if is_dob else E.DATE,
                    Category.PERSONAL_DATA, start, end, m.group(0),
                    0.95 if is_dob else 0.85, self.name,
                )


DATE = DateRecognizer()

# --------------------------------------------------------------------------
# Legal references
# --------------------------------------------------------------------------

_SHORT_TOKEN = r"[A-Z][A-Za-z]{0,3}"
CASE_NUMBER = RegexRecognizer(
    "case_number", E.CASE_NUMBER,
    [
        # Labelled reference: "Az.: 2 O 123/24", "Case No. 1:23-cv-01234"
        Pattern(
            r"(?i:\b(?:Az\.|AZ:|Aktenzeichen|Gesch(?:äfts)?zeichen|Gz\.|Unser Zeichen|Ihr Zeichen|"
            r"Case No\.|Case Number|Docket No\.|File No\.|Matter No\.))\s*:?\s*"
            # Further parts only on the same line, not after a full stop and not the first word of the next
            # sentence ("Az.: 12 C 345/24. Der Kläger", "Az.: 12 C 345/24\nDer").
            r"(?P<v>[A-Z0-9](?:[\w./:-]*[\w/:-])?(?:[ \t](?=[\w./:-]*\d|(?!" + _SENTENCE_START + r")[A-Z][A-Za-z]{0,3}\b)"
            r"[A-Z0-9](?:[\w./:-]*[\w/:-])?){0,4})",
            0.92, group="v",
        ),
        # German court files: "2 O 123/24", "VI ZR 12/23", "1 StR 123/22"
        Pattern(rf"(?<![\w/])(?:\d{{1,3}}|[IVX]{{1,5}})\s?{_SHORT_TOKEN}\s\d{{1,5}}/\d{{2}}(?![\w/])", 0.8),
        # Federal Administrative Court (year after a dot): "6 C 6.15", "1 WB 42.09", "1 WDS-VR 9.17"
        Pattern(r"(?<![\w/.])\d{1,2}\s(?:A|AV|B|BN|C|CN|D|ER|F|KSt|P|PB|PKH|VR|WB|WD|WDB|WDS-VR|WNB|WRB)"
                r"\s\d{1,4}\.\d{2}(?![\w.])", 0.85),
        # Federal Patent Court: "25 W (pat) 14/14", "4 Ni 12/16 (EP)"
        Pattern(r"(?<![\w/])\d{1,2}\s[A-Z][a-z]?\s\((?:pat|Vas|EU)\)\s\d{1,5}/\d{2}(?![\w/])", 0.9),
        # Prosecutor files: "123 Js 4567/24"
        Pattern(r"(?<![\w/])\d{1,4}\s(?:Js|Ds|Ls|Cs|UJs|VRs)\s\d{1,6}/\d{2}(?![\w/])", 0.9),
        # US federal docket: "1:23-cv-01234"
        Pattern(r"(?<![\w:])\d:\d{2}-[a-z]{2}-\d{3,5}(?![\w-])", 0.9),
    ],
    validator=v.contains_digit,
    checksum=False,
)

_LAWS = (
    r"BGB|StGB|ZPO|StPO|GG|HGB|AO|GmbHG|AktG|VwGO|VwVfG|ArbGG|KSchG|BetrVG|InsO|UWG|UrhG|MarkenG|"
    r"PatG|BDSG|DSGVO|DS-GVO|GDPR|TMG|TTDSG|GWB|EStG|UStG|SGB\s?[IVX]+|FamFG|WEG|BRAO|AEUV|EUV|EMRK|GRCh"
)
# Any statute abbreviation after a § or Art. reference: at least two capitals ("TzBfG", "SGG", "BVerfGG",
# "SächsPersVG", "DesignG", "AO"), optionally a book number ("SGB V") or year ("StVereinfG 2011").
_LAW_ABBR = r"(?:SGB\s?[IVX]+|[A-ZÄÖÜ][a-zäöüß]*[A-ZÄÖÜ][A-Za-zÄÖÜäöüß]{0,12}(?:\s(?:19|20)\d{2})?)"
# Subdivisions, with or without dots (federal social court style "Abs 2 S 3"), and lists ("§§ 7, 8").
_SUBDIV = (r"(?:,?\s(?:Abs\.?|Absatz|S\.?|Satz|Nr\.?|Halbs(?:atz|\.)?|Hs\.?|Buchst\.?|lit\.?|Alt\.?|Var\.?|"
           r"Unterabs\.?|UAbs\.?)\s?\d*[a-z]?)")
_PARA = rf"\d+\s?[a-z]?(?:\s?(?:ff?\.|-\s?\d+[a-z]?))?{_SUBDIV}*"
_AUTHOR = r"(?:(?:v\.|von|de|van)\s)?[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?"
_AUTHORS = rf"{_AUTHOR}(?:\s?/\s?{_AUTHOR}){{0,5}}"
_CITATION_GAP = r"(?:(?![.!?]\s+[A-ZÄÖÜ]|€|EUR\b|Euro\b|Herrn?\b|Frau\b)[^;()<>\n])"
LEGAL_CITATION = RegexRecognizer(
    "legal_citation", E.LEGAL_CITATION,
    [
        Pattern(rf"§§?\s?{_PARA}(?:(?:,|\sund|\sbis|\si\.\s?V\.\s?m\.)\s§?\s?{_PARA})*\s(?:{_LAW_ABBR})(?![\w-])", 0.95),
        Pattern(rf"\bArt(?:\.|ikel)\s?{_PARA}\s(?:{_LAW_ABBR}|EU-?GRCharta|GRC)(?![\w-])", 0.95),
        # Named statutes: "Grundgesetz", "des Atomgesetzes", "Bewertungsgesetzes", "Wahlordnung".
        Pattern(r"\b[A-ZÄÖÜ][a-zäöüß]*(?:gesetz(?:es|buch(?:es|s)?)?|ordnung|verordnung)\b", 0.7),
        # Case reporters and journals: "BVerfGE 76, 253", "BGHZ 140, 1", "Buchholz 251.7", "NJW 2019, 123".
        Pattern(r"\b(?:BVerfGE|BVerfGK|BVerwGE|BGHZ|BGHSt|BAGE|BFHE|BSGE|BFH/NV|SozR\s?\d(?:-\d+)?|Buchholz|"
                r"NJW(?:-RR)?|NVwZ(?:-RR)?|NZA(?:-RR)?|GRUR(?:\sInt|-RR|-Prax)?|NStZ(?:-RR)?|ZIP|DStR|DStRE|MDR|WM|"
                r"JZ|FamRZ|ZfBR|BauR|LVerfGE|Slg\.)\s\d{1,4}(?:\.\d+)?(?:,\s?(?:I-)?\d+)?", 0.9),
        # Legal literature: author(s), optionally "in: editors", then edition, "a. a. O.", "§ x Rn." or a journal
        # with year. Only with one of these markers, so a name in running text is never taken for an author.
        # The gap before the edition never crosses a sentence, an amount or a salutation: "Die Klägerin Anna Peters
        # zahlte 900 EUR. Vgl. Schmidt, 12. Aufl." must not become one citation (citations are sent unchanged).
        Pattern(rf"\b(?!{_SENTENCE_START}){_AUTHORS}(?:,?\sin:?\s{_AUTHORS})?,?\s(?:a\.\s?a\.\s?O\.|aaO|"
                rf"{_CITATION_GAP}{{0,60}}?(?:\d+\.\sAufl(?:\.|age)?|§\s?\d+[a-z]?(?:\s[A-Z][\w-]{{1,10}})?\s(?:Rn|RdNr|Rdn|Rz)\b)|"
                rf"[A-Z][A-Za-z]{{1,6}}\s(?:19|20)\d{{2}},\s(?:S\.\s)?\d+)", 0.85),
        # A bare reference without statute ("§ 5 Abs. 1") is public, but it may also be a contract clause.
        Pattern(rf"§§?\s?\d+\s?[a-z]?{_SUBDIV}+", 0.6),
        Pattern(r"\b\d+\s(?:U\.S\.C\.|USC)\s§+\s?\d+[a-z]?\b", 0.9),
    ],
)

_COURT_LONG = (
    r"Amtsgericht|Landgericht|Oberlandesgericht|Verwaltungsgericht|Oberverwaltungsgericht|Arbeitsgericht|"
    r"Landesarbeitsgericht|Sozialgericht|Landessozialgericht|Finanzgericht|Kammergericht"
)
# "LG Tobi", "VG Anna Berger" alone on a line: a greeting ("Liebe/Viele Grüße"), not the Landgericht.
_GREETING_LINE_END = re.compile(r"[ \t]*[!.]?[ \t]*(?:\n|$)")


def _is_greeting(text: str, start: int, end: int) -> bool:
    line_start = text.rfind("\n", 0, start) + 1
    return (text[start:start + 3] in ("LG ", "VG ") and not text[line_start:start].strip()
            and _GREETING_LINE_END.match(text, end) is not None)


COURT = RegexRecognizer(
    "court", E.COURT,
    [
        Pattern(r"\b(?:Bundesgerichtshof|Bundesverfassungsgericht|Bundesarbeitsgericht|Bundesverwaltungsgericht|"
                r"Bundessozialgericht|Bundesfinanzhof|Bundespatentgericht|Bundesdisziplinargericht)(?:e?s)?\b", 0.9),
        Pattern(r"\b(?:(?:Europäische|Internationale)[nr]?\s)?Gerichtshof(?:e?s)?(?:\sfür\sMenschenrechte|"
                r"\sder\sEuropäischen\sUnion)?\b", 0.85),
        # Unambiguous court abbreviations, also without a city. "AG", "KG", "LG", "SG", "FG", "VG" alone are
        # company forms or other words too often; they only count with a city (pattern below).
        Pattern(r"\b(?:BGH|BVerfG|BAG|BVerwG|BSG|BFH|BPatG|EuGH|EuG|EGMR|IGH|BayObLG|BayVGH|VGH|VerfGH|OVG|OLG|LSG|LAG|"
                r"ArbG|StGH|LVerfG)\b(?!-)", 0.8),
        Pattern(r"\bTruppendienstgericht(?:e?s)?(?:\s(?:Nord|Süd))?\b", 0.85),
        Pattern(rf"\b(?:{_COURT_LONG})(?:\s{_DE_CITY})?", 0.9),
        Pattern(rf"\b(?:(?:Bay|Sächs|Hess|Nds|Thür|Bbg)?(?:AG|LG|OLG|VG|OVG|VGH|VerfGH|ArbG|LAG|SG|LSG|FG))[ \t]{_DE_CITY}", 0.75),
        Pattern(r"\b(?:Supreme Court|Court of Appeals?|High Court|Crown Court|County Court|"
                r"(?:United States )?District Court)(?:\sfor the\s[A-Z][a-z]+(?:\s(?:of\s(?:the\s)?)?[A-Z][a-z]+){0,4})?", 0.85),
    ],
    postprocess=lambda text, start, end: None if _is_greeting(text, start, end) else (start, end),
)

# --------------------------------------------------------------------------
# Special categories (Art. 9 / Art. 10 GDPR) and confidentiality markers
# --------------------------------------------------------------------------

HEALTH = RegexRecognizer(
    "health_lexicon", E.HEALTH_DATA,
    [
        Pattern(lexicon([
            r"Diagnosen?", r"diagnostiziert\w*", r"Depressionen?", r"depressiv\w*", r"Krebserkrankung", r"Krebs",
            r"Tumor\w*", r"psychotherap\w*", r"HIV", r"AIDS", r"Diabetes", r"Schwangerschaft", r"schwanger", r"Psychotherapie\w*",
            r"psychiatrisch\w*", r"Psychiatrie", r"Arbeitsunfähigkeit\w*", r"arbeitsunfähig", r"Krankschreibung\w*",
            r"Schwerbehinderung", r"Behinderung", r"Grad der Behinderung", r"Medikation", r"Alkoholabhängigkeit",
            r"Drogenabhängigkeit", r"Suchterkrankung", r"Burn-?out", r"Bandscheibenvorfall", r"Herzinfarkt",
            r"Schlaganfall", r"Demenz", r"Reha(?:bilitation)?", r"Klinikaufenthalt", r"Krankheit", r"erkrankt",
            r"Erkrankung",
            # Named conditions and care data (red-team 02.12.2026, docs/research/indirect-leaks).
            r"[Mm]ultiple[rn]? Sklerose", r"Down-Syndrom", r"Trisomie(?: \d+)?", r"Progerie", r"Mukoviszidose",
            r"Epilepsie", r"epileptisch\w*", r"Parkinson", r"Alzheimer", r"Autismus", r"autistisch\w*", r"ADHS",
            r"Schizophrenie", r"schizophren\w*", r"bipolar\w*", r"Morbus [A-ZÄÖÜ][a-zäöüß]+", r"HIV-positiv",
            r"Hepatitis(?: [A-E])?", r"Chemotherapie", r"Bestrahlung", r"Dialyse", r"dialysepflichtig",
            r"Spender(?:niere|herz|leber|organ)", r"(?:Nieren|Herz|Leber|Lungen|Organ)transplantation",
            r"transplantiert", r"Blutgruppe [ABO0]{1,2}(?: ?(?:positiv|negativ|[+-]))?", r"schwerbehindert\w*",
            r"\d{2,3}\s?%\s(?:schwer)?behindert", r"GdB(?:\svon)?\s\d{2,3}", r"Pflegegrad(?:\s\d)?",
            r"Querschnittslähmung", r"querschnittsgelähmt", r"Fehlgeburt", r"Schwangerschaftsabbruch",
            r"Suizidversuch", r"suizidal", r"Essstörung", r"Magersucht", r"Anorexie", r"Bulimie",
            r"Angststörung", r"Panikattacken?", r"Posttraumatische Belastungsstörung", r"PTBS",
            # Second red-team run (medicine, employment, tax law): diagnoses, compounds, addiction, care, drugs.
            r"\w*(?:depression|psychiatrie|diabetes|karzinom|lymphom|leukämie|metastasen?|infarkt|insuffizienz|"
            r"zirrhose|sklerose|arthrose|psychose|neurose|demenz)\w*", r"\w*[Ee]rkrankung(?:en)?",
            r"(?:Angst|Zwangs|Persönlichkeits|Anpassungs|Schlaf|Belastungs|Ess|Sucht|Panik|Aufmerksamkeits)störung\w*",
            r"krankheitsbedingt\w*", r"Krankheitskosten", r"AU-(?:Bescheinigung|Tage|Zeiten)", r"BEM-\w+",
            r"Eingliederungsmanagement", r"Wiedereingliederung\w*", r"Apoplex", r"Synkope", r"Divertikulitis",
            r"Pankreatitis", r"Migräne", r"Tinnitus", r"Adipositas", r"Hypertonie", r"Hypertonus", r"Rheuma\w*",
            r"Asthma", r"Epilepsie", r"Phobie", r"Borderline", r"lebensmüde", r"Eigengefährdung", r"Rückenleiden",
            r"Herzleiden", r"Alkoholmissbrauch", r"Drogenmissbrauch", r"\w+abusus", r"Entzug(?:stherapie|sklinik)?",
            r"Drogenkonsum", r"Opiat\w*", r"Methadon", r"Substitutionstherapie", r"Strahlentherapie",
            r"Radiochemotherapie", r"Zahnimplantat\w*", r"Hörgerät\w*", r"Hörbehinderung", r"Sehbehinderung",
            r"pflegebedürftig\w*", r"Merkzeichen\s(?:aG|Bl|H|Gl|TBl|G|B|RF)", r"Insulin\w*",
            # Drug names by their INN stem ("Ramipril", "Metformin", "Apixaban").
            r"[A-Za-z]{3,}(?:pril|sartan|olol|statin|prazol|xaban|formin|cillin|mycin|azepam|oxetin|alopram)",
            r"\d+\s?(?:mg|µg|IE)\s\d(?:[-–]\d){2,3}",
            # Operations and findings by their medical ending ("Hysterektomie", "Fußheberparese", "Kreuzbandruptur").
            r"\w+(?:ektomie|otomie)", r"(?!desinfekt)\w*(?:parese|läsion|ruptur|fraktur|stenose|embolie|thrombose|infekt)\w*",
            r"\w{4,}itis", r"(?:Gastro|Kolo|Arthro|Endo|Laparo|Broncho|Zysto|Kolpo)skopie",
            r"(?:Mammo|Sono|Szinti|Angio|Myelo)gra(?:ph|f)ie", r"Stanzbiopsie", r"Biopsie", r"BI-RADS\s?\d?",
            r"BRCA\d?(?:-Mutation)?", r"\w*genetische[nr]?\s(?:Beratung|Untersuchung|Befund|Disposition)",
            r"[A-Z]{2,4}-Plastik", r"\w+-TEP",
            r"pancreatitis", r"alcohol use disorder", r"insulin", r"rehab",
            r"diagnos(?:is|ed)", r"depression", r"cancer", r"tumou?r", r"pregnan(?:t|cy)", r"psychiatric",
            r"psychotherapy", r"disability", r"medication", r"addiction", r"sick leave",
            r"medical condition", r"illness", r"heart attack", r"stroke", r"dementia", r"chemotherapy",
        ]), 0.8, flags=I),
        Pattern(r"(?i:\bICD(?:-10)?(?:-Code)?\s*:?\s*)(?P<v>[A-TV-Z]\d{2}(?:\.\d{1,2})?)\b", 0.95, group="v"),
        # Codes in a list after a diagnosis label: "Nebendiagnosen E11.9, I10.90", "F32.1 G, F41.1 G".
        Pattern(r"(?i:\b(?:ICD(?:-10)?|(?:Haupt|Neben|Entlass|Aufnahme)?diagnosen?|Dx|AU)\s*:?\s*)(?P<v>[A-TV-Z]\d{2}"
                r"(?:\.\d{1,2})?(?:\s?[GVAZ])?(?:,\s?[A-TV-Z]\d{2}(?:\.\d{1,2})?(?:\s?[GVAZ])?)*)(?![\w.])", 0.9,
                group="v"),
        # Medical abbreviations, case-sensitive ("KHK", "COPD", "Mamma-Ca", "V. a. MS").
        Pattern(r"(?<![\w-])(?:KHK|COPD|N?STEMI|pAVK|CKD|NSCLC|MRSA|SSW|TEP|HWS-Syndrom|LWS-Syndrom|DM Typ [12]|"
                r"[A-Z][a-z]+-Ca|V\.\s?a\.\s[A-Z][\w-]+|Z\.\s?n\.\s[A-Z][\w-]+)(?![\w-])", 0.8),
    ],
)

BIOMETRIC = RegexRecognizer(
    "biometric_lexicon", E.BIOMETRIC_DATA,
    [Pattern(lexicon([
        r"biometrisch\w*", r"Fingerabdr(?:uck|ücke)\w*", r"Gesichtserkennung", r"Iris-?Scan", r"DNA-?(?:Analyse|Probe|Profil)",
        r"genetisch\w*", r"Gentest", r"biometric\w*", r"fingerprints?", r"facial recognition", r"DNA (?:sample|profile|test)",
        r"genetic\w*",
    ]), 0.8, flags=I)],
)


def _special(subtype: str, terms: list[str]) -> RegexRecognizer:
    return RegexRecognizer(
        f"special_{subtype}", E.SPECIAL_CATEGORY,
        [Pattern(lexicon(terms), 0.75, flags=I)],
        attributes={"subtype": subtype},
    )


SPECIAL = [
    _special("religion", [r"Religionszugehörigkeit", r"Konfession", r"konfessionslos", r"muslimisch", r"jüdisch", r"katholisch",
                          r"evangelisch", r"religious (?:belief|affiliation)", r"muslim", r"jewish", r"catholic",
                          # Church tax marks and faiths from tax and asylum files; "Evangelisches Krankenhaus" is a
                          # name, so the adjectives only count after a label or before "Kirche".
                          r"(?:Konfession|Religion|KiSt|Kirchensteuer(?:merkmal)?)\s?:?\s?(?:rk|ev|ak|lt|rf|fr|is|jd|"
                          r"röm\.?-kath\.|ev\.(?:-luth\.)?)", r"röm\.?-kath\.", r"(?:katholische|evangelische)[nr]? Kirche",
                          r"Kultussteuer", r"Kirchgeld", r"Kirchenaustritt", r"aus der Kirche ausgetreten",
                          r"jesidisch\w*", r"yezidisch\w*", r"sunnitisch\w*", r"schiitisch\w*", r"alevitisch\w*",
                          r"konvertiert", r"Konversion (?:zum|zur) \w+", r"Apostasie", r"religiöse[nr]? (?:Gründe[n]?|Überzeugung\w*)",
                          r"protestant\w*"]),
    _special("political_opinion", [r"Parteimitglied\w*", r"politische (?:Meinung|Überzeugung|Gesinnung)",
                                   r"political (?:opinion|affiliation)", r"party member\w*",
                                   r"(?:Mitglied|Mitgliedschaft|Spende|Beitrag|Zuwendung)\w* (?:der|in der|an die|bei der) "
                                   r"(?:CDU|CSU|SPD|FDP|AfD|Grünen|Linken|BSW|HDP|PKK|NPD|DKP)"]),
    _special("trade_union", [r"Gewerkschaftsmitglied\w*", r"Gewerkschaftszugehörigkeit", r"trade union member\w*",
                             r"union membership", r"Gewerkschaftsbeitr\w*",
                             r"(?:Mitglied|Mitgliedschaft|Beitr\w+)\w* (?:der|bei der|in der|zur|an die) "
                             r"(?:IG Metall|IG BCE|IG BAU|ver\.di|Verdi|NGG|GEW|EVG|GdP|Marburger Bund)"]),
    _special("sexual_orientation", [r"sexuelle Orientierung", r"homosexuell\w*", r"Homosexualität", r"bisexuell\w*",
                                    r"Bisexualität", r"transgender", r"schwul\w*", r"lesbisch\w*", r"LGBT\w*",
                                    r"sexual orientation", r"gay", r"lesbian"]),
    # "Abstammung" alone is kinship in inheritance law (§ 1924 BGB), not ethnic origin.
    _special("ethnic_origin", [r"ethnische Herkunft", r"(?:ethnische|völkische|rassische)[nr]? Abstammung",
                               r"Volkszugehörigkeit", r"(?:Stamm|Clan|Unterclan|Teip)\s(?:der\s)?[A-Z][\w-]+",
                               r"ethnic origin", r"racial origin"]),
]

CRIMINAL_RECORD = RegexRecognizer(
    "criminal_record", E.CRIMINAL_RECORD,
    [Pattern(lexicon([
        r"vorbestraft", r"Vorstrafen?", r"Bundeszentralregister", r"Führungszeugnis", r"Strafregister",
        r"Haftstrafe", r"Bewährungsstrafe", r"festgenommen", r"Festnahme", r"Untersuchungshaft", r"Haftbefehl",
        r"angeklagt", r"Anklageschrift", r"Strafbefehl\w*", r"tatverdächtig\w*", r"Tatverdacht", r"JVA",
        r"Justizvollzugsanstalt", r"Häftling\w*", r"inhaftiert", r"verhaftet", r"U-Haft", r"Bewährungshelfer\w*",
        r"Bewährungszeit", r"Maßregelvollzug", r"erkennungsdienstlich\w*", r"polizeibekannt", r"Strafanzeige\w*",
        r"Selbstanzeige", r"Steuerstrafverfahren", r"Steuerhinterziehung", r"Steuerfahndung", r"Strafsachenstelle",
        r"arrested", r"charged with", r"sentenced", r"indicted", r"on probation", r"on parole",
        r"criminal record", r"prior conviction\w*", r"convicted", r"previous convictions?",
    ]), 0.8, flags=I),
     # "verurteilt" only with a penalty in the same sentence: civil judgments "verurteilen" to pay or to vacate
     # ("Die Beklagten werden verurteilt, die Wohnung zu räumen").
     Pattern(r"(?i:(?:freiheitsstrafe|geldstrafe|jugendstrafe|tagessätze|haft|bewährung|wegen\s(?:des\s)?(?:\w+\s)?"
             r"(?:betrug|diebstahl|körperverletzung|totschlag|mord|raub|untreue|unterschlagung|fahrens|vergewaltigung|"
             r"erpressung|nötigung|urkundenfälschung|hehlerei|steuerhinterziehung))\w*[^.\n]{0,120}?"
             r"(?P<v>verurteilt|Verurteilung(?:en)?))", 0.8, flags=I, group="v"),
     Pattern(r"(?i:(?:verurteilt|Verurteilung(?:en)?)(?=[^.\n]{0,80}(?:freiheitsstrafe|geldstrafe|jugendstrafe|"
             r"tagessätze|haft\b|bewährung)))", 0.8, flags=I)],
)

PRIVILEGE = RegexRecognizer(
    "privilege_marker", E.PRIVILEGE_MARKER,
    [Pattern(lexicon([
        r"Mandatsgeheimnis", r"anwaltliche Schweigepflicht", r"Verschwiegenheitspflicht", r"Berufsgeheimnis",
        r"Anwaltsgeheimnis", r"streng vertraulich", r"vertrauliche Mandanteninformation\w*", r"Verteidigerpost",
        r"attorney[- ]client privilege\w*", r"privileged(?: (?:and|&) confidential)?", r"legal(?:ly)? privilege\w*",
        r"attorney work product", r"without prejudice",
    ]), 0.9, flags=I)],
)

BUSINESS_SECRET = RegexRecognizer(
    "business_secret_marker", E.BUSINESS_SECRET_MARKER,
    [Pattern(lexicon([
        r"Geschäftsgeheimnis\w*", r"Betriebsgeheimnis\w*", r"nur für den internen Gebrauch", r"interne Preis\w*",
        r"Preiskalkulation", r"Übernahmepläne", r"Geschäftsstrategie", r"vertraulich",
        r"trade secrets?", r"internal use only", r"confidential", r"internal pricing", r"business strategy",
    ]), 0.75, flags=I)],
)

# --------------------------------------------------------------------------
# Organizations and persons (rule-based; spaCy NER can be added on top)
# --------------------------------------------------------------------------

# Latin letters of names common in Germany, not only German ones: García, Yıldız, Şahin, Wójcik, Đorđević,
# Nguyễn. A narrower class silently dropped such names after "Herr"/"Zeugin", a gap that hits migrants hardest.
_UPPER = "A-ZÀ-ÖØ-ÞĀĂĄĆĈĊČĎĐĒĖĘĚĞĠĢĪĮİĶĹĻĽŁŃŅŇŌŐŒŔŘŚŜŞŠŢŤŪŮŰŲŹŻŽ"
_LOWER = "a-zß-öø-ÿāăąćĉċčďđēėęěğġģīįıķĺļľłńņňōőœŕřśŝşšţťūůűųźżžơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ"
_LEADING_NOISE = {
    "Der", "Die", "Das", "Den", "Dem", "Des", "Ein", "Eine", "Einer", "Unsere", "Unser", "Ihre", "Ihr", "Mandantin",
    "Mandant", "Klägerin", "Kläger", "Beklagte", "Beklagten", "Gegen", "Für", "Von", "Mit", "Bei", "Firma", "Fa.",
    "The", "A", "An", "Our", "Your", "Client", "Defendant", "Plaintiff", "Against", "For", "By", "With",
    "Tochter", "Muttergesellschaft", "Zwischenholding", "Neueintragung", "Eintragung", "Löschung", "Veränderung",
    "Holding", "Gesellschafterin", "Käuferin", "Verkäuferin", "Zielgesellschaft",
}
# Longer forms first: "GmbH & Co. KG" must not stop at "GmbH" and leave "Co. KG" as a second company.
_LEGAL_FORMS = (
    r"(?:GmbH|AG|SE|UG \(haftungsbeschränkt\)) & Co\.? (?:KGaA|KG|OHG)|GmbH & atypisch [Ss]till|"
    r"gGmbH|GmbH|mbH|AG|KGaA|KG|OHG|GbR|EWIV|PartG mbB|PartGmbB|PartG|UG \(haftungsbeschränkt\)|UG|"
    r"e\.\s?V\.|e\.\s?K(?:fm|fr)?\.|eG|SE|Aktiengesellschaft|Kommanditgesellschaft|"
    r"Inc\.|Ltd\.|LLC|LLP|PLC|plc|Corp\.|B\.\s?V\.|N\.\s?V\.|S\.\s?A\.|S\.p\.A\.|Co\.? KG|Co\.? OHG|"
    # Foreign forms from M&A and asylum files (second red-team run); Austrian and Swiss ones too.
    r"S\.à\s?r\.l\.|S\.a\.r\.l\.|Sàrl|SCSp|SCS(?: SICAV(?:-RAIF)?)?|SICAV(?:-RAIF)?|[Ss]p\. z o\.o\.|s\.r\.o\.|a\.s\.|"
    r"Oyj?|ApS|A/S|S\.r\.l\.|S\.L\.|S\.A\.S\.|SAS|Kft\.|d\.o\.o\.|e\.\s?U\.|KEG|reg\. Gen\.m\.b\.H\."
)
# Attached with a hyphen: "Hartmann-GmbH", "X-EWIV", "Wójcik Kondensatoren-GmbH", "Mansour-Gruppe", "VW-Konzern".
_HYPHEN_FORMS = (
    r"(?:GmbH|AG|SE|UG) & Co\.? (?:KGaA|KG|OHG)|GmbH & atypisch [Ss]till|"
    r"gGmbH|GmbH|AG|KGaA|KG|OHG|GbR|EWIV|UG|SE|BV|KAG|Holding|Gruppe|Konzern|Werke"
)
# Hyphen compounds with "Gruppe"/"Konzern"/"Holding" that are no company ("Facebook-Gruppe", "Alters-Gruppe").
_GROUP_STEM_STOP = {
    "Facebook", "WhatsApp", "Telegram", "Signal", "Chat", "Ziel", "Alters", "Fall", "Arbeits", "Projekt", "Berufs",
    "Personen", "Risiko", "Vergleichs", "Entgelt", "Lohn", "Gehalts", "Tarif", "Wohn", "Fach", "Selbsthilfe",
    "Kontroll", "Test", "Ländern", "Länder", "Spiel", "Lern", "Eltern", "Jugend", "Kinder", "Senioren",
}
# A role, not a name: "die Holding-KG", "die Komplementär-GmbH", "eine Vorrats-GmbH".
_GENERIC_ORG_STEMS = {
    "Holding", "Komplementär", "Komplementärin", "Objekt", "Betriebs", "Besitz", "Grundstücks", "Verwaltungs",
    "Beteiligungs", "Vorrats", "Mantel", "Tochter", "Mutter", "Schwester", "Organ", "Ziel", "Erwerber", "Ein-Mann",
    "Familien", "Publikums", "Fonds", "Immobilien", "Service", "Personal", "Projekt", "Gründungs", "Auffang",
}
_ORG_TOKEN = rf"[{_UPPER}0-9][\w&.'’-]*"


def _strip_leading_noise(text: str, start: int, end: int) -> tuple[int, list[str]]:
    tokens = text[start:end].split(" ")
    offset = start
    while len(tokens) > 1 and tokens[0].strip(",") in _LEADING_NOISE:
        offset += len(tokens[0]) + 1
        tokens = tokens[1:]
    return offset, tokens


# "Mahnbescheid AG Coburg", "Urteil AG München": "AG" is the local court, not a stock corporation.
_COURT_AG = re.compile(r"[  ][A-ZÄÖÜ][a-zäöüß]")
_BEFORE_COURT_AG = {"Mahnbescheid", "Vollstreckungsbescheid", "Urteil", "Beschluss", "Verfügung", "Vorinstanz",
                    "Klage", "Antrag", "Verfahren", "Az", "Aktenzeichen", "Ladung", "Termin", "Protokoll", "Sache",
                    "Sachen", "Rechtssache", "Rechtsstreit", "Streitsache"}


def _trim_org(text: str, start: int, end: int) -> tuple[int, int] | None:
    offset, tokens = _strip_leading_noise(text, start, end)
    if len(tokens) < 2 or (len(tokens) == 2 and tokens[0] in _GENERIC_ORG_STEMS):
        return None
    if len(tokens) == 2 and tokens[1] == "AG" and tokens[0] in _BEFORE_COURT_AG and _COURT_AG.match(text, end):
        return None
    return offset, end


def _trim_hyphen_org(text: str, start: int, end: int) -> tuple[int, int] | None:
    offset, tokens = _strip_leading_noise(text, start, end)
    if tokens[0] in _LEADING_NOISE:
        return None
    value = text[offset:end]
    group = re.search(r"([^\s-]+)-(?:Gruppe|Konzern|Holding)$", value)
    if group and group.group(1) in _GROUP_STEM_STOP:
        return None
    if " " not in value and value.split("-")[0] in _GENERIC_ORG_STEMS:
        return None
    return offset, end


# "Firma Schreiber", "Fa. SCHÜCO", "der Firma Lorenz GmbH": a name after "Firma" is a company. Courts and
# authorities never follow "Firma". The name ends at the first lower-case word or a stop word.
_FIRM_CUE = re.compile(rf"(?<![\w-])(?:Firma|Fa\.)\s(?P<name>{_ORG_TOKEN}(?:\s(?:&\s)?{_ORG_TOKEN}){{0,3}})")
_FIRM_STOP = {"Firma", "Gesellschaft", "Unternehmen", "In", "Im", "Und", "Oder", "Mit", "Bei", "Von", "Vom", "Zu",
              "Zur", "Am", "An", "Auf", "Für", "Nach", "Seit", "Der", "Die", "Das", "Den", "Dem", "Des", "Ein",
              "Eine", "Es", "Er", "Sie", "Wir", "Ich", "Herr", "Herrn", "Frau"}


class FirmCueRecognizer:
    """Company names without a legal form, introduced by "Firma" or "Fa."."""

    name = "organization_cue"
    languages: frozenset[str] = frozenset({"de"})

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in _FIRM_CUE.finditer(text):
            tokens = m.group("name").split(" ")
            kept: list[str] = []
            for tok in tokens:
                if tok in _FIRM_STOP or tok in NAME_STOPWORDS:
                    break
                kept.append(tok)
            while kept and kept[-1] == "&":
                kept.pop()
            if not kept:
                continue
            value = " ".join(kept)
            # A sentence-final full stop is no part of the name; an initial ("Firma B.") keeps its dot.
            if value.endswith(".") and not re.search(rf"(?:^|[\s-])[{_UPPER}]{{1,3}}\.$", value):
                value = value.rstrip(".")
            if len(value) < 2:
                continue
            start = m.start("name")
            yield make_detection(E.ORGANIZATION, Category.PERSONAL_DATA, start, start + len(value), value, 0.8,
                                 self.name)


FIRM_CUE = FirmCueRecognizer()


ORGANIZATION = RegexRecognizer(
    "organization_legal_form", E.ORGANIZATION,
    # Token-start lookbehind instead of \b keeps the scan linear on long
    # unbroken runs such as "1.000.000..." (see test_scan_scales_linearly).
    # Words separated by spaces only: a tab or line break ends the name (table cells, "Betrag\n01.10.\tBMW AG").
    [Pattern(rf"(?<![\w&.'-]){_ORG_TOKEN}[  ](?:(?:{_ORG_TOKEN}|[&+])[  ]){{0,4}}(?:{_LEGAL_FORMS})(?![\w])", 0.85)],
    postprocess=_trim_org,
)

ORGANIZATION_HYPHEN = RegexRecognizer(
    "organization_legal_form", E.ORGANIZATION,
    [Pattern(rf"(?<![\w&.'’-])(?:{_ORG_TOKEN}[  ]){{0,2}}[{_UPPER}0-9][\w&.'’]*(?:-[{_UPPER}][\w.'’]*)*"
             rf"-(?:{_HYPHEN_FORMS})(?![\w-])", 0.85)],
    postprocess=_trim_hyphen_org,
)

# "O'Brien", "Dell'Aquila", "McAllister", "DiStefano", "Müller-Lüdenscheidt"; a name ends with its word, so an OCR
# error inside it ("MüIler") never leaves the rest of the word standing.
_NAME = (rf"(?:[{_UPPER}][{_LOWER}]{{0,3}}['’])?[{_UPPER}][{_LOWER}]+(?:[{_UPPER}][{_LOWER}]+)?"
         rf"(?:-[{_UPPER}][{_LOWER}]+)?(?!\w)")
_PARTICLE = r"(?:von der|van der|von|van|v\.|de la|de los|de|zu|del|da|dos|al|el|bin|binti|ibn|abu|y)"
# Name words on one line: "Dr. Vogt\nRichterin am Amtsgericht" is no name "Vogt Richterin".
_FULL_NAME = rf"{_NAME}(?:[  ](?:{_PARTICLE}[  ])?{_NAME}){{0,2}}"
_TITLES = (r"(?:(?:Dr\.|Prof\.|Dipl\.-[A-Za-z]+\.?|med\.|dent\.|jur\.|phil\.|rer\.\s?nat\.|habil\.|h\.\s?c\.|mult\.|"
           r"Mag\.(?:a)?|MMag\.|DI|DDr\.|Ing\.|Dkfm\.|KR|OStR|Hofrat|lic\.\s?(?:iur|oec|phil)\.|iur\.)"
           r"\s)*")

ROLE_TERMS: dict[str, str] = {
    r"Mandant(?:in|en)?": "client",
    r"Kläger(?:in)?": "plaintiff",
    r"Beklagte[rn]?": "defendant",
    r"Beschuldigte[rn]?": "accused",
    r"Angeklagte[rn]?": "accused",
    r"Angeschuldigte[rn]?": "accused",
    r"Zeug(?:e|in|en)": "witness",
    r"Geschädigte[rn]?": "injured_party",
    r"Antragsteller(?:in)?": "applicant",
    r"Antragsgegner(?:in)?": "respondent",
    r"Erblasser(?:in)?": "decedent",
    r"Arbeitnehmer(?:in)?": "employee",
    r"Arbeitgeber(?:in)?": "employer",
    r"(?:Rechtsanw(?:alt|ältin)|RAin|RA|Verteidiger(?:in)?|Prozessbevollmächtigte[rn]?)": "counsel",
    r"(?:Richter(?:in(?:nen)?)?|Vorsitzende[rn]?|V?Rin?(?:BGH|BAG|BFH|BSG|BVerwG|BVerfG|OLG|LG|AG|LAG|LSG|FG|VG|OVG))": "judge",
    # Swiss rubrum: "Bundesrichter Chaix", "Sozialversicherungsrichterin Daubenmeyer", "Gerichtsschreiber Schetty"
    r"(?:Bundes|Ober|Ersatz|Kantons|Bezirks|Amts|Verwaltungs|Sozialversicherungs|Versicherungs|Straf|Zivil|Jugend|"
    r"Handels|Laien|Einzel|Fach)richter(?:in)?|Gerichts(?:schreiber|sekretär)(?:in)?|Gerichtspräsident(?:in)?": "judge",
    r"Fürsprecher(?:in)?|Advokat(?:in)?|lic\. iur\.": "counsel",
    r"[Cc]lient": "client",
    r"[Pp]laintiff": "plaintiff",
    r"[Cc]laimant": "plaintiff",
    r"[Dd]efendant": "defendant",
    r"[Rr]espondent": "respondent",
    r"(?:the )?[Aa]ccused": "accused",
    r"[Ww]itness": "witness",
    r"[Vv]ictim": "injured_party",
    r"(?:[Cc]ounsel|[Aa]ttorney|[Ll]awyer|[Ss]olicitor)": "counsel",
    r"[Jj]udge": "judge",
    r"[Ee]mployee": "employee",
}
_HONORIFICS = r"Herrn?|Frau|Hr\.|Fr\.|Mr\.?|Mrs\.?|Ms\.?|Mx\.?|Dr\.|Prof\."
_ROLE_ALT = "|".join(ROLE_TERMS)
_ROLE_LOOKUP = [(re.compile(rf"^(?:{k})$"), r) for k, r in ROLE_TERMS.items()]

# Capitalised German nouns frequently following role words; never names.
NAME_STOPWORDS = {
    "Firma", "Gesellschaft", "Kanzlei", "Partei", "Parteien", "Gericht", "Klage", "Vertrag", "Anwalt", "Rechtsanwalt",
    "Mandant", "Mandantin", "Beklagte", "Kläger", "Zeuge", "Staatsanwaltschaft", "Unternehmen", "Bank", "Kollege",
    "Kollegin", "Richter", "Richterin", "Vorsitzende", "Verteidiger", "Polizei", "Antrag", "Schreiben", "Seite",
    "Mutter", "Vater", "Ehefrau", "Ehemann", "Sohn", "Tochter", "Erben", "Erbin", "Herr", "Frau", "Herrn",
    "Urteil", "Beschluss", "Entscheid", "Verfügung", "Verfahrensbeteiligte", "Gerichtsschreiber", "Gerichtsschreiberin",
    "Ihnen", "Sie", "Ihr", "Ihre", "Wir", "Uns", "Es", "Er", "Sein", "Seine", "Am", "Im", "In", "Zu", "Bei", "Nach",
    "Vom", "Laut", "Gemäß", "Wegen", "Und", "Oder", "Aber", "Hat", "Ist", "War", "Wird", "Wurde", "Habe", "Haben",
    "Company", "Court", "The", "This", "That", "Client", "Party", "Counsel", "Defendant", "Plaintiff", "Witness",
    "Mandantschaft", "Gegenseite", "Gegner", "Verfahren", "Strafverfahren", "Ermittlungsverfahren", "Akte",
    # Academic titles before an initial ("Prof. Dr. G. Wołowiec", "Dr. phil. Benali"): never the name itself.
    "Dr", "Prof", "Dipl",
    # Relatives and professions between a cue and a name ("namens Ihrer Halbschwester Irina Weller"), second run.
    "Ihrer", "Seiner", "Meiner", "Halbschwester", "Halbbruder", "Schwester", "Bruder", "Neffe", "Nichte", "Enkel",
    "Enkelin", "Onkel", "Tante", "Witwe", "Witwer", "Notar", "Notarin", "Steuerberater", "Steuerberaterin",
    "Nachlasspfleger", "Miterbe", "Miterbin", "Nacherbe", "Rechtsanwältin", "Statement", "Richters", "Richterinnen", "Vorsitzenden", "Gefangener", "Gefangene",
}


# Stop words that are also frequent German surnames ("Joanna Richter", "Herr Vogt" is not affected).
_SURNAME_STOPWORDS = {"Richter"}


def _role_for(term: str) -> str | None:
    for regex, role in _ROLE_LOOKUP:
        if regex.match(term):
            return role
    return None


# Capitalised words that can follow a comma after a judge's name and are not names.
_BENCH_STOP = {"Der", "Die", "Das", "Den", "Dem", "Des", "Ein", "Eine", "Einer", "Dieser", "Diese", "Dieses", "Als",
               "Auch", "Auf", "Aus", "Mit", "Von", "Vor", "Für", "Dass", "Da", "So", "Ob", "Wie", "Weil", "Wenn"}


class PersonRecognizer:
    """Names introduced by an honorific or a procedural role.

    Bare names without such a cue are only found by the optional spaCy NER
    recognizer or by mention propagation (``anonymizer.detect.engine``).
    """

    name = "person_rules"
    languages: frozenset[str] = frozenset()
    _pattern = re.compile(
        # A comma at the end of a line ends the role: "als Vorsitzende,\nJustizsekretärin Wagner".
        rf"(?<![\w-])(?P<trigger>{_HONORIFICS}|Familie|Eheleute|namens|{_ROLE_ALT})(?:[^\S\n]?[,:][^\S\n]?|\s)(?:(?:{_HONORIFICS})\s)?{_TITLES}(?P<name>{_FULL_NAME})"
    )
    _role_before = re.compile(rf"(?<![\w-])(?P<role>{_ROLE_ALT})(?![\w-])[^.\n;]{{0,25}}$")
    _role_after = re.compile(rf"^\s?(?:\(|,\s?(?:die|der|the|our|unsere?r?)?\s?)(?P<role>{_ROLE_ALT})(?![\w-])")
    # Rubrum style: name and address, then a line such as "– Kläger –"
    _role_rubrum = re.compile(rf"^[^\n]{{0,80}}\n\s*[–—-]\s*(?P<role>{_ROLE_ALT})\s*[–—-]")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._pattern.finditer(text):
            tokens = m.group("name").split(" ")
            start = m.start("name")
            # Strip leading/trailing stop words ("Klage", "Sie", ...)
            trigger = m.group("trigger")
            role = _role_for(trigger)
            while tokens and tokens[0] in NAME_STOPWORDS and not (len(tokens) == 1
                                                                  and self._surname_kept(tokens, trigger, role)):
                start += len(tokens[0]) + 1
                tokens = tokens[1:]
            while tokens and tokens[-1] in NAME_STOPWORDS and not self._surname_kept(tokens, trigger, role):
                tokens = tokens[:-1]
            if not tokens or all(re.fullmatch(_PARTICLE, t) for t in tokens):
                continue
            value = " ".join(tokens)
            end = start + len(value)
            if role is None:
                before = self._role_before.search(text[max(0, m.start() - 40):m.start()])
                after = self._role_after.search(text[end:end + 40]) or self._role_rubrum.search(text[end:end + 120])
                hit = before or after
                role = _role_for(hit.group("role")) if hit else None
            attributes = {"role": role} if role else {}
            confidence = 0.85 if len(tokens) > 1 else 0.75
            yield make_detection(E.PERSON, Category.PERSONAL_DATA, start, end, value, confidence, self.name,
                                 attributes=attributes)
            if role == "judge" and self._bench_start.search(text, max(0, m.start() - 5), m.start()) \
                    and not text[m.end("trigger"):m.start("name")].startswith(","):
                yield from self._bench(text, end, attributes)

    @staticmethod
    def _surname_kept(tokens: list[str], trigger: str, role: str | None) -> bool:
        """A stop word that is also a common surname stays part of the name: after a first name ("der Angeklagte
        Krzysztof Richter"), after Herr/Frau ("Herr Richter") or after a party role ("des Angeklagten Richter").
        After a judge role it stays a job title ("Vorsitzende Richter")."""
        if tokens[-1] not in _SURNAME_STOPWORDS:
            return False
        if len(tokens) > 1 and tokens[-2] not in NAME_STOPWORDS:
            return True
        return re.fullmatch(r"Herrn?|Frau|Hr\.|Fr\.", trigger) is not None or role not in (None, "judge")

    # The rest of a bench after the first judge: "der Richter Jacobi und Schödel", "die Richter Merzbach,
    # Dr. Meiser und Schödel". Only after an article ("für Richter, Staatsanwälte und Rechtspfleger" is no bench).
    _bench_start = re.compile(r"(?:^|\s)d(?:er|ie|en|es)\s\Z")
    _bench_next = re.compile(rf"(?:,\s?|\s(?:und|sowie)\s){_TITLES}(?P<name>{_NAME})(?![\w-])")

    def _bench(self, text: str, pos: int, attributes: dict) -> Iterable[Detection]:
        while (m := self._bench_next.match(text, pos)) is not None:
            name = m.group("name")
            if name in NAME_STOPWORDS or name in _BENCH_STOP or _role_for(name) is not None \
                    or text.startswith(".", m.end()) or name.endswith("richter"):  # "Dipl. - Phys.", "Proberichter"
                return
            yield make_detection(E.PERSON, Category.PERSONAL_DATA, m.start("name"), m.end("name"), name, 0.75,
                                 self.name, attributes=attributes)
            pos = m.end()


PERSON = PersonRecognizer()


class SelfIntroductionRecognizer:
    """Names in self-introductions, typical for chats: "mein Name ist Anna Müller", "ich heiße anna",
    "my name is John Doe", "ich bin Anna Müller", "this is John Doe".

    Strong cues ("mein Name ist", "ich heiße", "my name is") also accept lowercase names, because chat
    users often do not capitalise. Weak cues ("ich bin", "I am", "this is") need at least two
    capitalised tokens, otherwise "ich bin Kunde" would be a name. False positives cost readability;
    misses leak a name, so the strong cues are deliberately generous."""

    name = "person_self_intro"
    languages: frozenset[str] = frozenset()
    _word = r"[A-Za-zÄÖÜäöüßéèáàç]+(?:-[A-Za-zÄÖÜäöüßéèáàç]+)?"
    _strong = re.compile(
        rf"(?i:\b(?:mein\s+name\s+ist|ich\s+hei(?:ß|ss)e|my\s+name\s+is|my\s+name's|name\s*:)\s+)"
        rf"(?P<name>{_word}(?:\s(?:{_PARTICLE}\s)?{_word}){{0,2}})")
    _weak = re.compile(
        rf"(?i:\b(?:ich\s+bin|hier\s+ist|hier\s+spricht|i\s+am|i'm|this\s+is)\s+)"
        rf"(?P<name>{_NAME}(?:\s(?:{_PARTICLE}\s)?{_NAME}){{1,2}})")
    # Words that end a lowercase name ("mein name ist anna und ich ...").
    _stop = {"und", "and", "ich", "i", "aus", "from", "bei", "mit", "with", "habe", "have", "hatte", "bin", "am",
             "wohne", "live", "komme", "come", "möchte", "would", "want", "will", "wollte", "brauche", "need",
             "der", "die", "das", "the", "ein", "eine", "a", "an", "kunde", "kundin", "customer", "hier", "here",
             "nicht", "not", "auch", "also", "aber", "but", "oder", "or", "zu", "to", "für", "for", "es", "it"}

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for regex, strong in ((self._strong, True), (self._weak, False)):
            for m in regex.finditer(text):
                tokens = m.group("name").split(" ")
                kept: list[str] = []
                for tok in tokens:
                    if tok.lower() in self._stop or tok in NAME_STOPWORDS:
                        break
                    kept.append(tok)
                while kept and re.fullmatch(_PARTICLE, kept[-1]):
                    kept.pop()
                if not kept or (not strong and len(kept) < 2):
                    continue
                value = " ".join(kept)
                start = m.start("name")
                confidence = 0.85 if len(kept) > 1 else 0.7
                yield make_detection(E.PERSON, Category.PERSONAL_DATA, start, start + len(value), value, confidence,
                                     self.name)


SELF_INTRO = SelfIntroductionRecognizer()


# --------------------------------------------------------------------------
# Identifiers announced by a label ("Kundennummer: KD/1934232-WY", "Reisepass-Nr.: HVTH16F0K")
# --------------------------------------------------------------------------
# The label fixes the type, so the value pattern can be generic; it must contain a digit and ends at a line
# break, comma, semicolon or a following lower-case word. Measured on datasets/finance (finance_data.py).
# Optional owner between label and value: "Steuernummer der Kanzlei: …", "Kundennummer bei uns: …".
_LABEL_SEP = (r"(?:\s(?:der|des|von|für|bei|unserer?|Ihrer?|meiner?|seiner?)\s[\wÄÖÜäöüß.-]{2,30})?"
              r"\s*(?:[:#]|Nr\.?|-Nr\.?)?\s*:?\s*")
_ID_TOKEN = r"[A-Z0-9](?:[A-Z0-9/.\-]*[A-Z0-9])?"  # ends with a letter or digit, never with a full stop
# Further tokens only with a digit ("B2 213 546"), so a following capitalised field name ("KVNR=E550364058 ANSCHRIFT")
# stays out.
_ID_VALUE = rf"(?P<v>{_ID_TOKEN}(?:\s(?=[A-Z/.\-]*\d){_ID_TOKEN}){{0,3}})"


def _labelled(name: str, entity_type: str, labels: str, value: str = _ID_VALUE, confidence: float = 0.85,
              validator=v.contains_digit, category: Category | None = None) -> RegexRecognizer:
    return RegexRecognizer(name, entity_type, [Pattern(rf"(?:{labels}){_LABEL_SEP}{value}(?![\w/-])", confidence, group="v")],
                           validator=validator, checksum=False, category=category)


LABELLED_IDS = [
    _labelled("customer_number_label", "customer_number",
              r"\b(?:Kunden(?:nummer|-?Nr\.?|kennung|-?ID|konto)|Mitgliedsnummer|Mitglieds-Nr\.?|Personalnummer|"
              r"Versichertennummer|Vertragsnummer|Vertrags-Nr\.?|Policennummer|Kontonummer|Konto-Nr\.?|Mandatsreferenz|"
              r"Customer (?:ID|No\.?|number)|Client (?:ID|number)|CUSTOMER_ID|kundennummer=|(?i:kunden-?nr\.?|kd\.-?nr\.?))"),
    # Invoices, orders, claims and the firm's own client numbers; with the label even a number like a year
    # ("Rechnungsnummer 2031") is an identifier.
    _labelled("reference_number_label", "reference_number",
              r"\b(?:Rechnungs(?:nummer|-?Nr\.?)|Rechnung|Auftrags(?:nummer|-?Nr\.?)|Bestell(?:nummer|-?Nr\.?)|"
              r"Schadens?(?:nummer|-?Nr\.?)|Mandanten(?:nummer|-?Nr\.?)|Mandant|Mandats(?:nummer|-?Nr\.?)|"
              r"Vorgangs-?Nr\.?|Ticket(?:nummer|-?Nr\.?)?|Invoice (?:No\.?|number)|Order (?:No\.?|number))"),
    # Register numbers: "HRB 12345 B", "VR 2045", "GnR 312".
    _labelled("register_label", "register_number", r"\b(?:HRB|HRA|VR|GnR|PR|PartR)\b",
              value=r"(?P<v>\d{1,7}(?:\s[A-Z]{1,2}(?![\w]))?)"),
    # Patients and cases in medical and insurance records ("Fallnummer: P5345664", "Patientenkennung: MRN80839162").
    _labelled("patient_number_label", "patient_number",
              r"\b(?:Fall(?:nummer|-?Nr\.?|zahl)|FALLNUMMER=?|Patienten(?:akten)?(?:nummer|-?Nr\.?|kennung|-?ID|zeichen)|"
              r"Patienten-?ID|PIZ|Vorgangsnummer|Aufnahmenummer|Medical record number|MEDICAL_RECORD_NUMBER|MRN)"),
    _labelled("employee_number_label", "employee_number",
              r"\b(?:Mitarbeiter(?:nummer|-?Nr\.?|-?ID|kennung)|Employee[- ]?(?:ID|No\.?|number)|Dienstausweis(?:e|nummer)?|"
              r"Personal-Nr\.?|Pers\.-?Nr\.?|PNr\.?|Badge(?:-?Nr\.?)?|Transponder(?:-?Nr\.?)?)"),
    # Notarial, register and safe numbers, short ones too: "UR-Nr. 873/2023", "Verwahrbuch-Nr. 118/2016",
    # "Schließfach Nr. 214", "Heiratsregister Nr. E 412/2011", "AZR-Nummer 123456".
    _labelled("register_entry_label", "register_number",
              r"\b(?:UR-?Nr\.?|URNr\.?|Urkundenrolle(?:n?-?Nr\.?)?|Registernummer|(?:Sterbe|Geburten|Heirats|Ehe)register(?:-?Nr\.?)?|"
              r"Verwahrbuch(?:-?Nr\.?)?|ZTR-Nr\.?|Schließfach(?:-?Nr\.?)?|Depot(?:-?Nr\.?)?|AZR(?:-?Nummer|-?Nr\.?)?|"
              r"Aufenthaltstitel(?:-?Nr\.?)?|eAT(?:-?Nr\.?)?|Duldung(?:sbescheinigung)?(?:-?Nr\.?)?|Ausweisersatz|"
              r"Ankunftsnachweis|Tazkira|Eurodac|BAMF-Az\.?|SAFE-ID)",
              value=r"(?P<v>[A-Z0-9](?:[A-Z0-9./\-]*[A-Z0-9])?(?:\s(?=[A-Z/.\-]*\d)[A-Z0-9][A-Z0-9./\-]*)?)",
              validator=v.contains_digit),
    # Claim and policy numbers with "lautet": "Schadennummer lautet 01-26-K-004.512", "Policen-Nr. KF-338.221".
    _labelled("insurance_claim_label", "insurance_number",
              r"\b(?:Schaden(?:s)?(?:nummer|-Nummer|-?Nr\.?)|Policen-?(?:Nr\.?|nummer)|Vers\.-?Nr\.?|VS-Nr\.?|"
              r"Versicherungsschein-?(?:Nr\.?|nummer))(?:\s(?:lautet|ist))?"),
    _labelled("imei_label", "device_id", r"\b(?:IMEI|Seriennummer|Serial(?: No\.?| number)?)",
              value=r"(?P<v>\d(?:[ -]?\d){13,15})"),
    _labelled("sort_code_label", "bank_code", r"(?i:\bsort\s?code)", value=r"(?P<v>\d{2}-\d{2}-\d{2})"),
    # Health and pension insurance numbers in any format once labelled ("Versicherungskennung G729557000",
    # "Krankenkasse-Nummer 345.678.123-001").
    _labelled("insurance_number_label", "insurance_number",
              r"\b(?:Versicherungs(?:nummer|-?Nr\.?|kennung|schein(?:nummer)?)|Versicherten(?:kennung|-?ID)|KV-?Nr\.?|KVNR=?|"
              r"(?:Kranken|Gesundheits|Renten)(?:versicherungs|versicherten|kassen?(?:versicherten)?)-?(?:nummer|Nr\.?)|"
              r"Krankenkasse-Nummer|Insurance (?:ID|No\.?|number)|Polic(?:y|e) (?:No\.?|number))(?:\s(?:lautet|ist))?",
              value=rf"(?![A-Z]\d{{9}}(?!\w)){_ID_VALUE}"),
    _labelled("id_document_label", "id_document",
              r"\b(?:Personalausweis(?:es|nummer)?(?:\s(?:mit der|Nr\.))?(?:\sNummer)?|Ausweis(?:es|nummer|-?Nr\.?)?|"
              r"Reisepass(?:es|nummer)?|Pass(?:nummer|-Nr\.?)|Passport(?:nummer)?|Führerschein(?:s|nummer)?|"
              r"Fahrerlaubnis(?:nummer)?|ID-?Kartennummer|Passport (?:No\.?|number)|ID card (?:No\.?|number)|"
              r"Driver.?s? licen[cs]e (?:No\.?|number))(?:\s(?:mit\s)?(?:der|die)\s(?:Nummer|ID))?(?:\s(?:lautet|ist|war))?"),
    # Document numbers without a digit ("Personalausweis CFMXKJMTH"): nine or ten capitals right after the label.
    _labelled("id_document_label", "id_document",
              r"\b(?:Personalausweis(?:es|nummer|-Nr\.)?|Ausweis(?:nummer|nr\.|-Nr\.)?|Reisepass(?:es|nummer)?)"
              r"(?:\s(?:mit\s)?der\sNummer)?(?:\s(?:lautet|ist))?",
              value=r"(?P<v>[A-Z0-9]{9,10})", validator=None),
    # User names after a label; chat users do not capitalise, so the value is any handle-like token.
    RegexRecognizer("username_label", "username", [Pattern(
        r"\b(?:Benutzer(?:name|kennung|konto)|Nutzername|Login(?:name)?|Username|brugernavn|user_name)(?![a-zäöüß])"
        r"(?:\s(?:ist|lautet|für))?\s?[:=]?\s?[\"'„‚‘“]?"
        r"(?!(?:für|von|mit|der|die|das|den|und|oder|ist|war|wird|wurde|lautet|bei|im|in|am|an|auf|zu|per|via|fehlgeschlagen)\b)"
        r"(?P<v>(?=@?[a-z]|[\w@.\-]*[\d._])@?[A-Za-z][\w.\-]{2,39})(?![\w/-])",
        0.85, group="v"), Pattern(
        r"\b(?:Benutzer|Nutzers?|User)(?![a-zäöüß])\s?[:=]?\s?[\"'„‚‘“]?(?P<v>(?=[\w@.\-]*[\d._])@?[A-Za-z][\w.\-]{2,39})(?![\w/-])",
        0.8, group="v"),
        # Messenger and gaming accounts after a colon: "Skype: felix.gruenwald.berlin", "Discord: xX_Dark_Xx".
        Pattern(r"\b(?:Skype|Discord|Steam(?:-ID)?|Nick(?:name)?|Gamertag|Threema(?:-ID)?|Telegram|Xbox|PSN|Twitch|"
                r"Snapchat|Signal)\s?[:=]\s?(?P<v>@?[A-Za-z][\w.\-]{2,39})(?![\w/-])", 0.8, group="v"),
        # Log and URL parameters: "user=jmeier", "uid=tkraus".
        Pattern(r"(?<![\w-])(?i:user(?:name)?|login|uid|benutzer)[ \t]*=[ \t]*(?P<v>[A-Za-z][\w.\-]{2,39})(?![\w/-])", 0.8,
                group="v"),
        Pattern(r"(?m)^\S+ \S+ (?P<v>[A-Za-z][\w.\-]{1,39}) \[\d{1,2}/\w{3}/\d{4}:", 0.8, group="v")],
        validator=v.looks_like_handle, checksum=False),
    _labelled("health_insurance_label", "health_insurance_number",
              r"\b(?:Krankenversichertennummer|Krankenversicherungsnummer|KVNR=?|Versicherten-?Nr\.?|Krankenversicherten-Nr\.?|"
              r"Krankenkassenversichertennummer|KV-?Nr\.?|Versichertenkennung|Versicherungsnummer|Versicherungskennung)"
              r"(?:\s(?:lautet|ist))?",
              value=r"(?P<v>[A-Z]\d{9})"),
    _labelled("license_plate_label", "license_plate",
              r"\b(?:(?:Fahrzeug|amtliche[sn]?\s)?[Kk]ennzeichen|Kfz-Kennzeichen|License plate)",
              value=r"(?P<v>[A-ZÄÖÜ]{1,3}[-\s][A-Z]{1,2}[-\s]?\d{1,4}[EH]?)"),
    # Foreign plates after a label: "PO 4KX72", "92-XKN-7", "ZH 482 117", "LK19 XWP", "GU 123 AB".
    _labelled("license_plate_label", "license_plate",
              r"\b(?:(?:Fahrzeug|amtliche[sn]?\s)?[Kk]ennzeichen|Kontrollschild|Nummernschild|[Vv]ehicle reg(?:istration|\.)?|"
              r"[Rr]egistration(?: number)?)",
              value=r"(?P<v>(?=[A-Z0-9 -]*\d)(?=[A-Z0-9 -]*[A-Z])[A-Z0-9]{1,5}(?:[- ][A-Z0-9]{1,5}){1,3})"),
    _labelled("tax_number_label", E.TAX_NUMBER, r"\b(?:Steuernummer|St\.-?Nr\.?|Steuer-Nr\.?)",
              value=r"(?P<v>\d{2,3}/\d{3}/\d{4,5}|\d{10,13})"),
    # A labelled IBAN with a failed checksum is kept by the IBAN recognizer itself (validated=False, so a policy
    # can send it to review); BIC has no checksum, so a label is enough here.
    _labelled("bic_label", E.BIC, r"\b(?:BIC|SWIFT(?:-Code)?|Bankcode)", value=r"(?P<v>[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)",
              confidence=0.75, validator=None),
]

# German number plates written with two hyphens ("LWL-BF-478", "KG-E-748E"); without hyphens they are too close
# to product codes.
LICENSE_PLATE = RegexRecognizer(
    "license_plate", "license_plate",
    # "M-AB-1234" and, as written on the plate, "M-AB 1234", "B-XY 12E"
    # Not a journal citation ("NJW-RR 2009, 462", "WDS-VR 9.17").
    [Pattern(r"(?<![\w-])[A-ZÄÖÜ]{1,3}-[A-Z]{1,2}[- ]\d{1,4}[EH]?(?![\w-]|[.,]\s?\d)", 0.7)],
    checksum=False,
)

# Birth names: "Jana Kowalczyk, geb. Pflügl", "geborene Haddad" ("geb. am 17.06.1994" is a date of birth).
BIRTH_NAME = RegexRecognizer(
    "birth_name", E.PERSON,
    # "geborene" only after a comma: "die 1964 geborene Klägerin" is an adjective.
    [Pattern(rf"(?:(?<![\w-])(?:geb\.|verw\.|gesch\.|vorm\.)|(?<=, )(?:geborene[r]?|née|verwitwete[r]?|geschiedene[r]?|"
             rf"vormals|jetzt|früher))\s(?!am\b|in\b)(?P<v>{_NAME})(?![\w-])", 0.8, group="v")],
    validator=lambda x: x not in NAME_STOPWORDS,
    checksum=False,
)

# Amounts in words next to the figure: "(sechshundertfünfundachtzigtausend Euro)", "dreitausend Euro".
_NUMBER_WORD = (r"(?:ein|eine|zwei|drei|vier|fünf|sechs|sech|sieben|sieb|acht|neun|zehn|elf|zwölf|zwanzig|dreißig|"
                r"zig|ßig|hundert|tausend|und|millionen|million|milliarden|milliarde)")
MONEY_WORDS = RegexRecognizer(
    "money_words", E.MONEY,
    [Pattern(rf"(?<![\w-])(?i:{_NUMBER_WORD}{{2,}}(?:[ ]{_NUMBER_WORD}{{1,}}){{0,3}})[ ](?:Euro|EUR|€|Dollar|Franken)\b",
             0.8)],
    checksum=False,
)

# Card verification code and expiry next to a card number: "ablauf 09/28 cvc 123".
CARD_DETAILS = RegexRecognizer(
    "card_details", "card_details",
    [Pattern(r"(?i:\b(?:cvc|cvv2?|cvn|kartenprüfnummer|prüfziffer|sicherheitscode))\s?:?\s?(?P<v>\d{3,4})(?!\d)", 0.85,
             group="v"),
     Pattern(r"(?i:\b(?:ablauf(?:datum)?|gültig bis|exp(?:iry|\.)?|valid (?:thru|until)|läuft ab))\s?:?\s?"
             r"(?P<v>(?:0[1-9]|1[0-2])\s?/\s?(?:\d{2}|20\d{2}))(?![\d/])", 0.8, group="v")],
    checksum=False,
)

# Passwords after a label, also without digits: "Ihr neues Passwort lautet: Xk9#mP2q", "Kennwort FritzBox!7590".
PASSWORD = RegexRecognizer(
    "password_label", "password",
    [Pattern(r"(?i:\b(?:passwort|kennwort|password|passwd|pw|zugangscode|wlan-schlüssel|wlan-key))(?:\s(?:lautet|ist|war|"
             r"is))?\s?[:=]?\s?[\"'„‚‘“]?(?!(?:ist|lautet|war|vergessen|zurücksetzen|ändern|geändert|falsch|neu|nicht)\b)"
             r"(?P<v>[^\s\"'“”‚‘]{4,40}?)[\"'“”‚‘.,;!?]*(?=\s|$)", 0.85, group="v")],
    validator=lambda x: any(not ch.isalpha() for ch in x) or not x.islower(),
    checksum=False,
)

# Lower-case addresses in chats: "hauptstrasse 12 80331 münchen", "gartenweg 3, 12345 musterstadt".
LOWER_ADDRESS = RegexRecognizer(
    "address_lower", E.ADDRESS,
    [Pattern(r"(?<![\w-])[a-zäöüß][a-zäöüß-]*(?:straße|strasse|str\.|weg|gasse|platz|allee|ring|damm|ufer|steig|chaussee)"
             r"[ ]\d{1,4}[ ]?[a-z]?,?[ ]\d{5}[ ][a-zäöüß][a-zäöüß-]+(?![\w])", 0.75)],
    checksum=False,
)

# Form fields and record exports: "Vorname: Regina", "Nachname Trub", "Patientin: Tiina Ahonen", "nachname=Kummer",
# "Von: Gebhard Wilms". The label says it is a name, so one capitalised word is enough.
_PERSON_FIELD = (r"(?:Vor-?name|Nach-?name|Familienname|Geburtsname|Rufname|Vor- und Nachname|Name des (?:Kunden|"
                 r"Patienten|Versicherten|Antragstellers|Empfängers)|Patient(?:in)?|Versicherte[rn]?|Kontoinhaber(?:in)?|"
                 r"Ansprechpartner(?:in)?|Sachbearbeiter(?:in)?|Freigabe|Dokumentiert durch|Bearbeiter(?:in)?|Von|An|"
                 r"Absender(?:in)?|Empfänger(?:in)?|NAME|bearbeiter|vorname|nachname|PATIENT(?:_NAME)?|Mitarbeit(?:er(?:in)?|"
                 r"ende[r]?)|Kunde|Kundin|Kunden-?name|Inhaber(?:in)?|Antragsteller(?:in)?|Unterzeichner(?:in)?|"
                 r"Verfasser(?:in)?|Verantwortlich(?:e[r]?)?|Arzt|Ärztin|Name|Navn|von|an|name|kunde|patient|verantwortlich)")
_FIELD_WORDS = {"Vorname", "Nachname", "Name", "Familienname", "Mit", "Bitte", "Hallo", "Sehr", "Liebe", "Lieber",
                "Datum", "Betreff", "Telefon", "Adresse", "Anschrift", "Geburtsdatum", "Kundennummer", "Herr", "Frau"}
PERSON_FIELD = RegexRecognizer(
    "person_field", E.PERSON,
    [Pattern(rf"(?<![\w-])(?:{_PERSON_FIELD})\s?[:=]\s?[\"']?(?P<v>{_FULL_NAME})(?![\w-])", 0.75, group="v"),
     Pattern(rf"(?<![\w-])(?:Vorname|Nachname|Familienname)\s(?P<v>{_NAME})(?![\w-])", 0.75, group="v"),
     # lower case or foreign letters after the colon ("von: senna-myrthe amalrada-dekker", "Navn: Христо Живков")
     Pattern(r"(?<![\w-])(?:von|an|Von|An|Name|Navn|name|Vorname|Nachname|Patient(?:in)?|Kunde|Kundin)\s?:\s?"
             r"(?P<v>[^\W\d_][^\W\d_'’-]*(?:[-'’][^\W\d_]+)*(?:\s[^\W\d_][^\W\d_'’-]*(?:[-'’][^\W\d_]+)*){1,2})(?=\s*(?:<|\n|$|,))",
             0.7, group="v")],
    validator=lambda x: x.split()[0] not in NAME_STOPWORDS and x.split()[0] not in _FIELD_WORDS,
    checksum=False,
)

# Signatures: the line after a closing formula, or after "gez." ("Viele Grüße\nAndiç Şener", "beste grüße\ndagmara
# buś-łepek", "gez. Anđa Tomičić"). Any letters and any case, two to four words, the line ends after the name or a comma.
_CLOSING = (r"(?i:mit freundlichen grüßen|mit freundlichen grüssen|freundliche grüße|freundliche grüsse|viele grüße|"
            r"viele grüsse|beste grüße|beste grüsse|liebe grüße|liebe grüsse|herzliche grüße|herzliche grüsse|"
            r"schöne grüße|schöne grüsse|lg|vg|mfg|grüße|grüsse|gruß|gruss|best regards|kind regards|regards)")
_SIG_WORD = r"[^\W\d_][^\W\d_'’.-]*(?:[-'’][^\W\d_]+)*\.?"
SIGNATURE = RegexRecognizer(
    "signature", E.PERSON,
    [Pattern(rf"(?m)^[ \t]*{_CLOSING}[,!.]?[ \t]*\n(?:[ \t]*\n)?[ \t]*(?:(?:{_ROLE_ALT}|{_HONORIFICS}|i\.\s?[AV]\.)\s)*"
             rf"(?P<v>{_SIG_WORD}(?:[ \t]{_SIG_WORD}){{1,3}})[ \t]*(?=,|\n|$)", 0.7, group="v"),
     # Closing and name on one line, typical for chats: "LG Tobi", "lg jule", "Cheers, Sarah"
     Pattern(rf"(?m)^[ \t]*(?i:lg|vg|cheers|gruß|gruss|grüße|grüsse)[,]?[ \t]+(?P<v>{_SIG_WORD}(?:[ \t]{_SIG_WORD}){{0,2}})"
             rf"[ \t]*[!.]?[ \t]*$", 0.7, group="v"),
     Pattern(rf"(?<![\w-])gez\.\s(?:(?:Dr\.|Prof\.)\s)?(?P<v>{_SIG_WORD}(?:\s{_SIG_WORD}){{1,3}})(?=\s*(?:,|\n|$))", 0.7,
             group="v")],
    validator=lambda x: x.split()[0].rstrip(".").capitalize() not in NAME_STOPWORDS and not any(
        w.lower() in {"team", "ihr", "ihre", "ihr team", "kundenservice", "support", "abteilung", "der", "die", "das", "und",
                       "aus", "an", "von", "nach", "zurück", "euch", "dich", "dir", "ihnen", "alle", "allen", "und"}
        for w in x.split()),
    checksum=False,
)

# Tables and CSV exports: a header with a name column ("Name;E-Mail;...", "| Kunde | IBAN |"); every value in that
# column of the following rows is a person.
class TableNameRecognizer:
    name = "table_name_column"
    languages: frozenset[str] = frozenset()
    _header_word = re.compile(r"^(?:(?:vor|nach|familien|kunden|full|first|last|user|display|contact|kontakt)[ _-]?)?"
                              r"(?:name|vorname|nachname)$|^(?:kunde|kundin|verantwortlich|bearbeiter(?:in)?|mitarbeiter(?:in)?|"
                              r"inhaber(?:in)?|ansprechpartner(?:in)?|patient(?:in)?|firstname|lastname|fullname|"
                              r"teilnehmer(?:in)?|empfänger(?:in)?|absender(?:in)?|mandant(?:in)?|gegner(?:in)?|kläger(?:in)?|"
                              r"beklagte[rn]?|zeuge|zeugin|mieter(?:in)?|vermieter(?:in)?|eigentümer(?:in)?|bewohner(?:in)?|"
                              r"partei|vorgesetzte[rn]?|manager(?:in)?|supervisor|teamleit(?:er|erin|ung)|sachbearbeiter(?:in)?|"
                              r"gesellschafter(?:in)?|geschäftsführer(?:in)?|erbe|erbin|kind|ehegatte|ehegattin)$", I)

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        lines = text.split("\n")
        pos, starts = 0, []
        for line in lines:
            starts.append(pos)
            pos += len(line) + 1
        for i, line in enumerate(lines):
            # Two columns are enough when the next row has the same shape ("Name,Telefon").
            delim = next((d for d in (";", "|", "\t", ",") if line.count(d) >= 2), None) or next(
                (d for d in (";", "|", "\t", ",") if line.count(d) == 1 and i + 1 < len(lines)
                 and lines[i + 1].count(d) == 1), None)
            if delim is None:
                continue
            # A header opens the table: a row after another row of the same shape is data ("| 1 | X | Zeuge |").
            if i and lines[i - 1].count(delim) == line.count(delim) and lines[i - 1].strip():
                continue
            cells = [c.strip().strip('"').strip() for c in line.split(delim)]
            cols = [j for j, c in enumerate(cells) if self._header_word.match(c)]
            if not cols:
                continue
            for k in range(i + 1, min(len(lines), i + 500)):
                row = lines[k]
                if row.count(delim) < line.count(delim) - 1 or not row.strip():
                    break
                parts, off = _split_cells(row, delim), 0
                for j, cell in enumerate(parts):
                    value = cell.strip().strip('"').strip()
                    if j in cols and value and re.fullmatch(r"[^\W\d_][^\W\d_ .,'’-]*(?:[ .,'’-]+[^\W\d_][^\W\d_'’-]*){0,3}\.?",
                                                             value) and len(value) <= 60:
                        start = starts[k] + off + cell.index(value)
                        yield make_detection(E.PERSON, Category.PERSONAL_DATA, start, start + len(value), value, 0.7,
                                             self.name)
                    off += len(cell) + len(delim)


def _split_cells(row: str, delim: str) -> list[str]:
    """Cells of a row; a delimiter inside double quotes ("Brettschneider, Ulrike") does not split."""
    if '"' not in row:
        return row.split(delim)
    cells, cell, quoted = [], [], False
    for ch in row:
        if ch == '"':
            quoted = not quoted
        if ch == delim and not quoted:
            cells.append("".join(cell))
            cell = []
        else:
            cell.append(ch)
    cells.append("".join(cell))
    return cells


TABLE_NAMES = TableNameRecognizer()


class JsonFieldRecognizer:
    """Values of JSON and key-value fields whose key says what they are: {"firstName": "Lars"}, "street": "Am Hang 4",
    "city": "Kiel". The key decides, so a free-text field next to it ("notes": "kunde sehr nett") changes nothing."""

    name = "json_field"
    languages: frozenset[str] = frozenset()
    _field = re.compile(r'\\?"(?P<k>[A-Za-z_][\w-]{0,40})\\?"\s*:\s*\\?"(?P<v>[^"\\\n{\[][^"\\\n]{0,79})\\?"')
    # key="value" and key='value' in logs, URLs and SQL ("customer=\"Petra Kühn\"", "nachname='Grabowski'")
    _assign = re.compile(r"(?<![\w-])(?P<k>[A-Za-z_][\w-]{0,40})\s?=\s?(?P<q>[\"'])(?P<v>[^\"'\n]{1,80})(?P=q)")
    # XML elements: "<surname>Tegeler</surname>", "<cbc:Name>…</cbc:Name>"
    _xml = re.compile(r"<(?:\w+:)?(?P<k>[A-Za-z_][\w-]{0,40})>(?P<v>[^<>\n]{1,80})</(?:\w+:)?(?P=k)>")
    # {"key": "Vorname", "value": "Ingeborg"}
    _kv = re.compile(r'"(?:key|label|field|name)"\s*:\s*"(?P<k>[^"\n]{1,40})"\s*,\s*"(?:value|wert|val)"\s*:\s*"(?P<v>[^"\\\n]{1,80})"')
    _keys = {
        E.PERSON: {"firstname", "lastname", "fullname", "name", "vorname", "nachname", "familienname", "givenname",
                   "surname", "familyname", "customername", "contactname", "displayname", "kundenname", "kunde",
                   "ansprechpartner", "author", "owner", "inhaber", "patient", "patientname", "middlename",
                   "vorgesetzter", "vorgesetzte", "manager", "supervisor", "teamleiter", "sachbearbeiter", "customer",
                   "client", "mandant", "gegner", "kläger", "beklagter", "zeuge", "mieter", "vermieter", "erbe"},
        E.ADDRESS: {"street", "strasse", "straße", "address", "adresse", "addressline", "addressline1", "addressline2",
                    "streetaddress", "anschrift", "wohnanschrift", "line1", "addressline1", "addresslineone"},
        E.LOCATION: {"city", "ort", "stadt", "town", "wohnort", "geburtsort", "placeofbirth"},
        "username": {"username", "login", "loginname", "benutzername", "nutzername", "user", "handle", "nickname"},
    }
    _name_value = re.compile(r"[^\W\d_][^\W\d_'’.-]*(?:[ '’.-]+[^\W\d_][^\W\d_'’-]*){0,3}\.?")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        matches = [*self._field.finditer(text), *self._assign.finditer(text), *self._xml.finditer(text),
                   *self._kv.finditer(text)]
        for m in matches:
            key = re.sub(r"[_\s-]", "", m.group("k")).casefold()
            kind = next((k for k, keys in self._keys.items() if key in keys), None)
            value = m.group("v").strip()
            if kind is None or not value or (kind in (E.PERSON, E.LOCATION) and not self._name_value.fullmatch(value)):
                continue
            start = m.start("v") + m.group("v").index(value)
            yield make_detection(kind, DEFAULT_CATEGORIES.get(kind, Category.PERSONAL_DATA), start, start + len(value), value, 0.8, self.name)


JSON_FIELDS = JsonFieldRecognizer()


class SqlInsertRecognizer:
    name = "sql_insert"
    languages: frozenset[str] = frozenset()
    _insert = re.compile(r"(?i:INSERT\s+INTO)\s+[\w.`\"]+\s*\((?P<cols>[^)]{1,400})\)\s*(?i:VALUES)\s*(?P<rows>(?:\([^)]{1,800}\)\s*,?\s*)+)")
    _row = re.compile(r"\(([^)]{1,800})\)")
    _value = re.compile(r"'((?:[^'\n]|'')*)'|([^,\s][^,]*)")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._insert.finditer(text):
            cols = [re.sub(r"[`\"\s_-]", "", c).casefold() for c in m.group("cols").split(",")]
            kinds = [next((k for k, keys in JsonFieldRecognizer._keys.items() if c in keys), None) for c in cols]
            if not any(kinds):
                continue
            for row in self._row.finditer(text, m.start("rows"), m.end("rows")):
                for kind, v in zip(kinds, self._value.finditer(row.group(1))):
                    if kind is None or v.group(1) is None or not v.group(1).strip():
                        continue
                    start = row.start(1) + v.start(1)
                    yield make_detection(kind, DEFAULT_CATEGORIES.get(kind, Category.PERSONAL_DATA), start,
                                         start + len(v.group(1)), v.group(1), 0.8, self.name)


SQL_INSERT = SqlInsertRecognizer()

# Code names of deals and matters: "Projekt Falke", "Project Nightingale", Deckname „Saphir". Every mention of the
# name is replaced through the anonymizer's sweep.
_PROJECT_STOP = {"Nord", "Süd", "Ost", "West", "Alpha", "Beta", "Phase", "Team", "Plan", "Planung", "Management"}
PROJECT_NAME = RegexRecognizer(
    "project_name", "project_name",
    [Pattern(r"(?<![\w-])(?:Projekt|Project|Projektname|Codename|Code-Name|Deckname|Arbeitstitel|Transaktion|"
             r"Operation)\s?:?\s+[„\"»‚'“]?(?P<v>[A-ZÄÖÜ][\w-]{2,25})[“\"«‘'”]?(?![\w-])", 0.75, group="v")],
    validator=lambda x: x not in _PROJECT_STOP and not _plain_word(x),
    checksum=False,
)

# Defined short names in contracts: "Trevanto GmbH (nachfolgend „Trevanto“)", "(im Folgenden "VFT")", "(hereinafter
# "Kesselbrink")". A role ("Verkäuferin", "Seller", "die Gesellschaft") is no name.
_DEFINED_ROLES = {"Verkäufer", "Verkäuferin", "Käufer", "Käuferin", "Gesellschaft", "Zielgesellschaft", "Parteien",
                  "Partei", "Vertrag", "Seller", "Buyer", "Purchaser", "Company", "Target", "Parties", "Party",
                  "Agreement", "Mieter", "Vermieter", "Auftraggeber", "Auftragnehmer", "Darlehensgeber",
                  "Darlehensnehmer", "Garant", "Bürge", "Erwerber", "Veräußerer", "Investor", "Investoren"}


class DefinedTermRecognizer:
    name = "defined_term"
    languages: frozenset[str] = frozenset()
    _term = re.compile(r"\((?:nachfolgend|im Folgenden|nachstehend|hereinafter|hiernach)(?:\s(?:auch|kurz|als|"
                       r"(?:referred to )?as|the|die|der|das))*\s*:?\s*[„\"“»'‚]?(?P<v>[A-ZÄÖÜ][\w&.+-]{1,30})"
                       r"[“\"”«'‘]?\s?\)")
    _legal = re.compile(rf"(?:{_LEGAL_FORMS})[^()]{{0,40}}$")
    # "Tarifvertrag für die Beschäftigten der X GmbH (im Folgenden: LTV)" defines the agreement, not the company.
    _document = re.compile(r"(?i:vertrag|vereinbarung|abkommen|satzung|bedingungen|ordnung|richtlinie|statut)\w*[^()]*$")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._term.finditer(text):
            value = m.group("v").rstrip(".")
            if value in _DEFINED_ROLES or _plain_word(value):
                continue
            # Only after a company with a legal form: in decisions "(im Folgenden: Antragsgegnerin)" names a role.
            before = text[max(0, m.start() - 120):m.start()]
            if not self._legal.search(before) or self._document.search(before):
                continue
            yield make_detection(E.ORGANIZATION, Category.PERSONAL_DATA, m.start("v"), m.start("v") + len(value), value, 0.75,
                                 self.name)


DEFINED_TERMS = DefinedTermRecognizer()

# Names in their own script inside a Latin text: "احمد الحسيني", "Коваленко Олена", "王小明", "ፍሬሕይወት". Rules and the
# German model see no capital letters there; one to four words of such a script stand for a name.
_SCRIPT = r"[\u0600-\u06ff\u0750-\u077f\u0400-\u04ff\u0590-\u05ff\u1200-\u137f\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]"
FOREIGN_SCRIPT_NAMES = RegexRecognizer(
    "person_script", E.PERSON,
    [Pattern(rf"(?<!\w){_SCRIPT}+(?:[ \u200c]{_SCRIPT}+){{0,3}}(?!\w)", 0.7)],
    checksum=False,
)

# Dialect articles before a first name: "d'Vroni", "d’Rösle", "et Marieche", "dä Pitter".
DIALECT_NAMES = RegexRecognizer(
    "person_dialect", E.PERSON,
    [Pattern(r"(?<![\w'’])(?:d['’]|[Ee]t\s|[Dd]ä\s)(?P<v>[A-ZÄÖÜ][a-zäöüß]{2,}(?:-[A-ZÄÖÜ][a-zäöüß]+)?)(?![\w-])", 0.7,
             group="v")],
    validator=lambda x: _chat_name_ok(x),  # defined further down
    checksum=False,
)

# Handles without a label: "@hoang.lan", "@jonas_wbr_" (not inside an e-mail address), "tuning_vik94",
# "tbrandner_81539" (lower case, one underscore, at least two digits; "Shipment_123456" is an identifier).
HANDLE = RegexRecognizer(
    "username_handle", "username",
    [Pattern(r"(?<![\w.@/+-])@(?P<v>[A-Za-z][\w.-]{1,30}[\w])(?![\w@-]|\.[A-Za-z]{2,})", 0.75, group="v"),
     Pattern(r"(?<![\w@./-])(?P<v>[a-z][a-z0-9]{2,}_[a-z]*\d{2,}[a-z]?)(?![\w@-])", 0.7, group="v"),
     # Gamertags with two underscores or more and a lower-case letter before a capital ("xX_DarkSlayer_Xx");
     # field names ("File_Creation_Date", "Standard_Version_ID") capitalise only the start of each part.
     Pattern(r"(?<![\w@./<\"'-])(?=[A-Za-z0-9_]*[a-z][A-Z])(?P<v>[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,})(?![\w@-])", 0.65,
             group="v")],
    checksum=False,
)

# Profile pages name the person in the path: linkedin.com/in/jakub-szczepanski-7a3b91, github.com/kuba-szcz.
PROFILE_URL = RegexRecognizer(
    "profile_url", "username",
    [Pattern(r"(?<![\w-])(?:https?://)?(?:www\.|[a-z]{2}\.)?(?:linkedin\.com/in|xing\.com/profile|github\.com|"
             r"gitlab\.com|instagram\.com|facebook\.com|tiktok\.com|twitter\.com|x\.com|threads\.net|youtube\.com)"
             r"/@?[\w.%~-]+/?", 0.85)],
    checksum=False,
)

# Chat transcripts: "[15:48] sylvie: das sepa-mandat ...". The speaker is a name, often lowercase.
CHAT_SPEAKER = RegexRecognizer(
    "chat_speaker", E.PERSON,
    [Pattern(r"(?m)\[\d{1,2}:\d{2}(?::\d{2})?\]\s?(?P<v>[A-Za-zÄÖÜäöüß][\w.\-]{1,30}(?:\s[A-Za-zÄÖÜäöüß][\w.\-]{1,30})?):",
             0.75, group="v"),
     # WhatsApp exports with the date ("[05.06.24, 21:00:01] Ole:", Android "05.06.24, 21:00 - Ole K.:"); an emoji may
     # follow the name ("Lukas 🎸:").
     Pattern(r"(?m)^\[?\d{1,2}[./]\d{1,2}[./]\d{2,4},?\s\d{1,2}:\d{2}(?::\d{2})?\]?\s?(?:-\s)?"
             r"(?P<v>[^\W\d_][\w.'’\-]{0,30}(?:\s[^\W\d_][\w.'’\-]{0,30}){0,2})[^\w:\n]{0,4}:", 0.75, group="v"),
     # Teams and Slack headers: "Okonkwo, Chidi 10:44", "jasmin.oberhuber  11:03 AM".
     Pattern(r"(?m)^(?P<v>[A-ZÄÖÜ][\w'’-]+,\s[A-ZÄÖÜ][\w'’-]+)[ \t]+\d{1,2}:\d{2}(?:\s?[AP]M)?[ \t]*$", 0.75, group="v"),
     Pattern(r"(?m)^(?P<v>[a-z][a-z'-]+\.[a-z][a-z'-]+)[ \t]+\d{1,2}:\d{2}(?:\s?[AP]M)?[ \t]*$", 0.7, group="v")],
    checksum=False,
)

# Mail headers, invitations and address lists: "Cc: Oltmanns, Frauke <f.o@x.de>; Hesselbach, Till", "Teilnehmer:
# Vollmer, Gernot", and every display name before an address ("Svenja Lorbeer-Kantig <s.l@x.de>", "CN=Fenja Rautenberg").
_LIST_LABEL = (r"(?:Von|An|Cc|CC|Bcc|BCC|From|To|Teilnehmer(?:in|innen)?|Organisator(?:in)?|Erforderlich|Optional|"
               r"Antwort an|Im Auftrag von|Gesendet von|Reply-To|Attendees|Required|Zeugen|Beteiligte)")
_INVERTED = rf"{_NAME},\s{_NAME}(?:\s{_NAME})?"


class HeaderNameRecognizer:
    name = "person_header"
    languages: frozenset[str] = frozenset()
    _line = re.compile(rf"(?m)^[ \t>]*{_LIST_LABEL}\s?:[ \t]*(?P<list>[^\n]+)$")
    _item = re.compile(rf"\"?(?P<v>{_INVERTED})\"?")
    _display = re.compile(rf"(?:\"(?P<q>{_INVERTED})\"|(?P<n>{_FULL_NAME}))[ \t]?<[^@\s<>]+@[^\s<>]+>")
    _cn = re.compile(r"\bCN=\"?(?P<v>[^;:\"\n]{3,60}?)\"?(?=[;:])")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for line in self._line.finditer(text):
            offset = line.start("list")
            for part in re.finditer(r"[^;]+", line.group("list")):
                m = self._item.match(part.group(0).strip())
                if m:
                    start = offset + part.start() + part.group(0).index(m.group("v"))
                    yield make_detection(E.PERSON, Category.PERSONAL_DATA, start, start + len(m.group("v")),
                                         m.group("v"), 0.8, self.name)
        for m in self._display.finditer(text):
            group = "q" if m.group("q") else "n"
            if m.group(group).split()[0] not in NAME_STOPWORDS:
                yield make_detection(E.PERSON, Category.PERSONAL_DATA, m.start(group), m.end(group), m.group(group),
                                     0.8, self.name)
        for m in self._cn.finditer(text):
            yield make_detection(E.PERSON, Category.PERSONAL_DATA, m.start("v"), m.end("v"), m.group("v"), 0.75,
                                 self.name)


HEADER_NAMES = HeaderNameRecognizer()

# Aliases and nicknames in criminal files and chats: alias "Bocki", genannt „Bulle", a.k.a. Messer-Jo.
ALIAS_NAMES = RegexRecognizer(
    "person_alias", E.PERSON,
    [Pattern(r"(?<![\w-])(?<!oben )(?<!unten )(?<!so )(?<!zuvor )(?<!bereits )(?:alias|genannt|a\.k\.a\.|Spitzname:?|"
             r"Rufname:?|Kampfname:?)\s*[„\"»‚']?(?P<v>[A-ZÄÖÜ][\w-]{1,25}(?:\s[A-ZÄÖÜ][\w-]+)?)[\"“”«‘']?", 0.75,
             group="v")],
    validator=lambda x: x.split()[0] not in NAME_STOPWORDS,
    checksum=False,
)

# An address announced by a label, also foreign ones ("Adresse: Rue du Midi 21, Brüssel", "Anschrift: Mainschleife 12").
ADDRESS_FIELD = RegexRecognizer(
    "address_field", E.ADDRESS,
    [Pattern(r"(?<![\w-])(?:Anschrift|Adresse|Wohnanschrift|Wohnadresse|Rechnungsadresse|Lieferadresse|Postanschrift|"
             r"Straße und Hausnummer|Straßenadresse|Address|Street Address|Wohnsitz)(?:\s(?:lautet|ist))?\s?:?\s"
             r"(?P<v>(?=[A-ZÄÖÜ0-9])[^\n:;]{3,60}?\d{1,5}[a-z]?(?:[,\s]+(?:Apt\.|Hausnummer|Nummer|Piano|Etage|Stock)\s?\d{1,4})?"
             r"(?:,\s\d{4,5}\s[A-ZÄÖÜ][\w-]+(?:\s[A-ZÄÖÜ][\w-]+)?|,\s[A-ZÄÖÜ][\w-]+(?:\s[A-ZÄÖÜ][\w-]+)?)?)"
             r"(?=[\s,.;)\]\"]|$)", 0.7, group="v")],
    checksum=False,
)

_FOREIGN_STREET = (r"(?:straat|laan|singel|gracht|plein|kade|baan|dreef|gatan|vägen|stigen|torget|gränd|backen|gade|vej|"
                   r"allé|vei|veien|gata|katu|ulica|utca|weg|straße|strasse|gasse|platz|allee)")
_ROMANCE_STREET = (r"(?:Calle|Via|Viale|Vicolo|Piazza|Corso|Strada|Rue|Avenue|Boulevard|Chemin|Paseo|Pasaje|Avenida|"
                   r"Carrer|Plaza|Rua|Travessa|Largo|Borgo|Contrada|Incrocio|Rotonda|Ronda|Camino)")
# Word parts never contain the separator, so long hyphen chains stay linear (test_scan_scales_linearly).
_STREET_NAME = rf"(?:{_ROMANCE_STREET}\s(?:(?:de|del|de la|di|della|du|des|da|do|dos|das|d')\s?)?[{_UPPER}][\w'’]+(?:\s[{_UPPER}][\w'’]+){{0,2}}"
_STREET_NAME += rf"|(?!{_NO_STREET})[{_UPPER}][\w'’]*(?:[ -][{_UPPER}][\w'’]*){{0,2}}{_FOREIGN_STREET}|[{_UPPER}][\w'’]+\s(?:Allé|Alle|Park|Square))"
FOREIGN_ADDRESS = RegexRecognizer(
    "address_foreign", E.ADDRESS,
    [Pattern(rf"(?<![\w-])(?:{_STREET_NAME})(?:\s\d{{1,4}}|,\s\d{{1,3}})[a-zA-Z]?(?:,?\s(?:Apt\.?|Piano|Etage|Stock)\s?\d{{1,4}})?(?![\w])", 0.7),
     Pattern(rf"(?<![\w.,/-])\d{{1,4}}[a-zA-Z]?,?\s(?:{_STREET_NAME})(?:,?\s(?:Apt\.?|Piano|Etage)\s?\d{{1,4}})?(?![\w])", 0.7),
     Pattern(r"(?<![\w-])(?i:apt|apartment|wohnung)\.?\s\d{1,4}(?![\w])", 0.65)],
    checksum=False,
)

IP_ADDRESS = RegexRecognizer(
    "ip_address", "ip_address",
    [
        Pattern(r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\w.]\d|\.\d)", 0.8),
        Pattern(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(?![\w:])", 0.85),
        # Shortened IPv6: "2001:db8:85a3::8a2e:370:7334", "fe80::1"
        Pattern(r"(?<![\w:])(?=[0-9a-fA-F:]*[a-fA-F])(?:[0-9a-fA-F]{1,4}:){1,6}:(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}(?![\w:])",
                0.8),
    ],
    checksum=False,
)


MAC_ADDRESS = RegexRecognizer(
    "mac_address", "mac_address",
    [Pattern(r"(?<![\w:-])[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])", 0.8)],
    checksum=False,
)

# Spelled-out e-mail addresses: "laura.feldkamp [at] web [punkt] de", "max (at) firma (dot) com".
OBFUSCATED_EMAIL = RegexRecognizer(
    "email_obfuscated", E.EMAIL,
    [Pattern(r"(?<![\w.+-])[\w.+-]+\s?[\[(]\s?(?i:at|ät|@)\s?[\])]\s?[\w-]+(?:\s?(?:[\[(]\s?(?i:dot|punkt|\.)\s?[\])]|\.)"
             r"\s?[\w-]+)+", 0.85)],
    checksum=False,
)

_BIC_COUNTRIES = {"DE", "AT", "CH", "LI", "LU", "NL", "BE", "FR", "IT", "ES", "PT", "PL", "CZ", "DK", "SE", "NO", "FI",
                  "GB", "IE", "GR", "HU", "SK", "SI", "HR", "RO", "BG", "TR", "US"}
_BANK_CUE = re.compile(r"(?i:bank|sparkasse|iban|konto|überweis|swift|kreditinstitut|zahlungsempfänger|empfänger)")


class BicRecognizer:
    """BICs without a label ("Volksbank Rheintal, COBADEFFXXX"): bank, country and location code, next to a bank word.
    Capitalised words of the same shape ("COMMERZBANK") are no BIC."""

    name = "bic_context"
    languages: frozenset[str] = frozenset()
    _candidate = re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}(?P<cc>[A-Z]{2})[A-Z0-9]{2}(?:[A-Z0-9]{3})?(?![A-Za-z0-9])")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._candidate.finditer(text):
            value = m.group(0)
            if m.group("cc") not in _BIC_COUNTRIES or re.search(r"BANK|KASSE|VERSICHER|GESELLSCHAFT", value):
                continue
            if not (any(ch.isdigit() for ch in value) or value.endswith("XXX") or m.group("cc") in ("DE", "AT", "CH")):
                continue
            if _BANK_CUE.search(text[max(0, m.start() - 80):m.end() + 40]):
                yield make_detection(E.BIC, Category.FINANCIAL_DATA, m.start(), m.end(), value, 0.7, self.name)


BIC_CONTEXT = BicRecognizer()

_PLATE_CUE = re.compile(r"(?i:kennzeichen|kfz|fahrzeug|auto\b|pkw|lkw|wagen\b|motorrad|transporter|halter(?:in)?\b|"
                        r"zugelassen|geblitzt|geparkt|parkt|nummernschild|unfallgegner)")


class PlateRecognizer:
    """Number plates without hyphens ("HD XY 12", "B KL 555H") or in lower case ("ka-mm 4021"). Only near a word
    about a vehicle: without one, such shapes are product codes or file numbers."""

    name = "license_plate_context"
    languages: frozenset[str] = frozenset()
    _shapes = (re.compile(r"(?<![\w-])[A-ZÄÖÜ]{1,3}[ ·][A-Z]{1,2}[ ]?\d{1,4}[EH]?(?![\w/-]|[.,]\d)"),
               re.compile(r"(?<![\w-])[a-zäöü]{1,3}[- ][a-z]{1,2}[- ]?\d{1,4}[eh]?(?![\w/-]|[.,]\d)"))

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for regex in self._shapes:
            for m in regex.finditer(text):
                if _PLATE_CUE.search(text[max(0, m.start() - 60):m.end() + 40]):
                    yield make_detection("license_plate", Category.PERSONAL_DATA, m.start(), m.end(), m.group(0), 0.7,
                                         self.name)


PLATE_CONTEXT = PlateRecognizer()

# Lower-case streets without postcode in chats: "wohne jetzt in der gartenstraße 12 in hürth", "schillerstr 4".
LOWER_STREET = RegexRecognizer(
    "address_lower_street", E.ADDRESS,
    [Pattern(r"(?<![\w-])(?=[a-zäöüß]{3})[a-zäöüß-]+?(?:straße|strasse|str\.?|weg|gasse|platz|allee|damm|ufer|steig|chaussee)"
             r"[ ]\d{1,4}[ ]?[a-z]?(?![\w])(?!\s?(?i:uhr|mal|euro|€|min|std|tage|jahre|wochen|personen|stück)\b)", 0.7)],
    checksum=False,
)


def _plain_word(word: str) -> bool:
    """An ordinary German word or a stop word ("danke schön", "Hallo zusammen", "Mit freundlichen Grüßen\nAnlagen")."""
    from anonymizer.detect.ner import common_nouns, common_words  # noqa: PLC0415 - ner imports this module's peers

    w = word.strip(".,!?")
    return (w.lower() in common_words() or w.capitalize() in common_nouns() or w.capitalize() in NAME_STOPWORDS
            or w.lower() in _CHAT_STOP)


_CHAT_STOP = {"team", "zusammen", "alle", "allen", "leute", "ihr", "euch", "dich", "dir", "du", "sie", "ihnen", "und",
              "schön", "sehr", "vielmals", "nochmal", "nochmals", "auch", "so", "mal", "bis", "dann", "morgen", "später",
              "bald", "gerne", "gern", "herr", "frau", "kollegen", "kolleginnen", "liebe", "lieber", "ihre", "ihr",
              "euer", "eure", "dein", "deine", "mein", "meine", "von", "aus", "an", "zurück", "für", "im", "voraus",
              "kunde", "kundin", "support", "service", "abteilung", "die", "der", "das", "ein", "eine", "nicht", "jetzt",
              "everyone", "all", "you", "guys", "team!", "a", "to"}
_CHAT_NAME = r"[^\W\d_][^\W\d_'’-]*(?:-[^\W\d_]+)?"


def _chat_name_ok(value: str) -> bool:
    words = value.split()
    return bool(words) and not _plain_word(words[0]) and all(len(w.strip(".!,")) >= 2 for w in words)


# Short sign-offs and greetings in chats and mails that the signature rules miss: a sign-off after the end of a
# sentence on the same line ("… bis 2031. lg elif", "danke!! jenny", "xoxo moni"), a one-word name on the line
# after a closing formula ("LG\nJannik") and a greeting with a first name ("Hi Steffi,").
_SIGN_OFF = (r"(?i:lg|vg|mfg|liebe grüße|liebe grüsse|viele grüße|viele grüsse|gruß|gruss|grüße|grüsse|danke(?: dir| euch)?|"
             r"xoxo|cheers|servus|bussi|ciao|tschüss|tschau)")
CHAT_NAMES = RegexRecognizer(
    "person_chat", E.PERSON,
    [Pattern(rf"(?m)(?:^|(?<=[.!?),]\s))[ \t]*{_SIGN_OFF}[ \t]*[,!.]*[ \t]+(?P<v>{_CHAT_NAME}(?:[ \t]{_CHAT_NAME})?)"
             rf"[ \t]*[!.]*[ \t]*$", 0.7, group="v"),
     Pattern(rf"(?m)^[ \t]*{_CLOSING}[,!.]?[ \t]*\n(?:[ \t]*\n)?[ \t]*(?P<v>{_CHAT_NAME})[ \t]*$", 0.7, group="v"),
     Pattern(rf"(?m)^[ \t]*(?i:hi|hey|hallo|moin|servus|huhu|hej|liebe|lieber)[ \t]+(?P<v>{_CHAT_NAME})(?=[ \t]*(?:[,!]|[^\w\s.,;:?*/_-]|$)|[ \t]+[a-zäöüß])", 0.7,
             group="v")],
    validator=_chat_name_ok,
    checksum=False,
)

# Relatives and people close to the writer with a first name: "meine Tochter Lea (7)", "mein mann jürgen".
_KIN = (r"(?i:(?:mein|meine|meinem|meinen|meiner|unser|unsere|unserem|unseren|unserer|dein|deine)\s+(?:mann|frau|ehemann|"
        r"ehefrau|ex-?mann|ex-?frau|sohn|tochter|bruder|schwester|mutter|vater|mama|papa|oma|opa|freund|freundin|partner|"
        r"partnerin|lebensgefährte|lebensgefährtin|verlobte[rn]?|enkel|enkelin|neffe|nichte|cousin|cousine|onkel|tante|"
        r"schwager|schwägerin|schwiegermutter|schwiegervater|schwiegersohn|schwiegertochter|stiefsohn|stieftochter|"
        r"kollege|kollegin|chef|chefin|nachbar|nachbarin|kleine|kleiner|große|großer|älteste|ältester|jüngste|jüngster))")
# Family law and asylum files name relatives without "mein": "den Sohn Kevin-Luca", "dessen Mutter Chen-Liu Meihua",
# "Oma Fatima", "Kind Lasse Petersen-Jöns". Capitalised kin word and name, so "der Sohn des Klägers" stays.
_KIN_WORD = (r"(?:Kind|Sohn|Tochter|Bruder|Schwester|Halbbruder|Halbschwester|Zwillingsbruder|Zwillingsschwester|Mutter|"
             r"Vater|Großmutter|Großvater|Oma|Opa|Enkel|Enkelin|Neffe|Nichte|Onkel|Tante|Cousin|Cousine|Pflegekind|"
             r"Pflegesohn|Pflegetochter|Adoptivsohn|Adoptivtochter|Stiefsohn|Stieftochter|Stiefvater|Stiefmutter|Ehemann|"
             r"Ehefrau|Ehegatte|Ehegattin|Lebensgefährte|Lebensgefährtin|Witwe|Witwer|Verlobte[rn]?)")
_KIN_DET = (r"(?:der|die|das|den|dem|des|dessen|deren|ihr|ihre|ihrem|ihren|ihrer|sein|seine|seinem|seinen|seiner|"
            r"ein|eine|einen|einem)")
KIN_NAMES = RegexRecognizer(
    "person_kin", E.PERSON,
    [Pattern(rf"(?<![\w-]){_KIN}\s+(?P<v>{_CHAT_NAME}(?:\s{_NAME})?)(?![\w-])", 0.7, group="v"),
     Pattern(rf"(?<![\w-])(?:(?i:{_KIN_DET})\s)?{_KIN_WORD}\s(?P<v>{_NAME}(?:\s{_NAME})?)", 0.7, group="v"),
     # Salutation in lower case: "der frau brandstätter", "hr. pohlmann".
     Pattern(r"(?<![\w-])(?i:herrn?|frau|hr\.|fr\.)\s(?P<v>[a-zäöüß][a-zäöüß'’]{2,}(?:-[a-zäöüß]{2,})?)(?![\w-])", 0.7,
             group="v")],
    validator=lambda x: _chat_name_ok(x) and not (len(x.split()) > 1 and _plain_word(x.split()[1])),
    checksum=False,
)

# A child's first name with its age: "Finn (9) und Paula (6)", "Leonie (12 J.)", "Leon Haddad (6 J.)". Without "J."
# only a short word and an age up to 18: patents number their parts the same way ("Antriebseinrichtung (2)").
AGE_NAMES = RegexRecognizer(
    "person_age", E.PERSON,
    [Pattern(rf"(?<![\w-])(?P<v>{_NAME}(?:\s{_NAME})?)\s?\(\d{{1,2}}\s?(?:J\.|J|Jahre(?: alt)?)\)", 0.7, group="v"),
     Pattern(rf"(?<![\w-])(?P<v>{_NAME})\s?\((?:[1-9]|1[0-8])\)", 0.65, group="v")],
    validator=lambda x: _chat_name_ok(x) and len(x.split()[0]) <= 10,
    checksum=False,
)


# Family law (second red-team run): foster families, names chosen or kept on marriage, call names, contact with a
# child. "Pflegefamilie Hüsing", "Geburtsnamen des Mannes, Ahlbrecht", "ihren bisherigen Namen Kowalewski",
# "heißt nun Kowalewski-Ahlbrecht", "Rufnamen Lotte und Matti", "Umgang des Vaters mit Ben", "Aufenthalt von Greta".
FAMILY_NAMES = RegexRecognizer(
    "person_family", E.PERSON,
    [Pattern(rf"(?<![\w-])\w*[Ff]amilie\s(?P<v>{_NAME})(?![\w-])", 0.75, group="v"),
     Pattern(rf"(?<![\w-])(?:Geburts|Familien|Ehe|Nach|Vor|Ruf)?[Nn]amens?\s(?:(?:des|der)\s\w+,?\s|(?:ihren|seinen|den|"
             rf"bisherigen|neuen|alten)\s(?:\w+\s)?)?(?P<v>{_NAME})(?=[\s,.;]|$)", 0.7, group="v"),
     Pattern(rf"(?<![\w-])heißt\s(?:nun|jetzt|seitdem|fortan)?\s?(?P<v>{_NAME})(?![\w-])", 0.7, group="v"),
     Pattern(rf"(?<![\w-])Rufnamen?\s(?P<v>{_NAME})(?:\sund\s(?P<w>{_NAME}))?", 0.7, group="v"),
     Pattern(rf"(?<=\sund\s)(?P<v>{_NAME})(?=\sbezeichnet)", 0.7, group="v"),
     Pattern(rf"(?<![\w-])(?:Umgang|Aufenthalt|Umgangsrecht|Umgangskontakt)(?:s|es)?\s(?:des\s\w+\s|der\s\w+\s)?"
             rf"(?:mit|von|für|zu)\s(?P<v>{_NAME})(?![\w-])", 0.7, group="v")],
    validator=lambda x: not _plain_word(x) and x not in NAME_STOPWORDS
    and not (len(x) > 6 and re.search(r"(?:en|ern|ungen|ten)$", x)),
    checksum=False,
)

# Pet names and call names in quotes after a verb of naming: nennt sie "Papa-Tom", ruft das Kind "Lenchen",
# unterschreibt mit "Dein Bärchen Olli". The quoted words are kept only if one of them is no ordinary word.
class QuotedNicknameRecognizer:
    name = "person_nickname"
    languages: frozenset[str] = frozenset()
    _cue = re.compile(r"(?i:\b(?:nennt|nannte|ruft|rief|unterschreibt mit|unterschrieb mit|Spitzname|Kosename|"
                      r"Rufname)\b)[^„\"“\n.;]{0,40}?[„\"“](?P<v>[^„\"“”\n]{2,40})[“\"”]")
    _more = re.compile(r"\s(?:bzw\.|oder|und)\s[„\"“](?P<v>[^„\"“”\n]{2,40})[“\"”]")
    _shape = re.compile(r"[A-ZÄÖÜ][\w-]*(?:\s[A-ZÄÖÜ][\w-]*){0,2}")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._cue.finditer(text):
            found = [m]
            while (nxt := self._more.match(text, found[-1].end())) is not None:
                found.append(nxt)
            for f in found:
                value = f.group("v").strip()
                words = re.findall(r"[^\W\d_]+", value)
                if self._shape.fullmatch(value) and any(not _plain_word(w) and w not in NAME_STOPWORDS for w in words):
                    start = f.start("v") + f.group("v").index(value)
                    yield make_detection(E.PERSON, Category.PERSONAL_DATA, start, start + len(value), value, 0.7,
                                         self.name)


NICKNAMES = QuotedNicknameRecognizer()

# Schools and day care name the child's neighbourhood: "Kita Sonnenkäfer", "Grundschule am Rosenhügel",
# "Kita Kleine Strolche", "Ratsgymnasium Goslar".
_SCHOOL_STOP = {"Leitung", "Gebühr", "Gebühren", "Platz", "Plätze", "Besuch", "Zeit", "Zeiten", "Ferien", "Jahr",
                "Anmeldung", "Wechsel", "Kinder", "Pflicht", "Bus", "Weg", "Aufnahme", "Beitrag", "Beiträge"}
SCHOOLS = RegexRecognizer(
    "organization_school", E.ORGANIZATION,
    [Pattern(r"(?<![\w-])(?:Kita|KiTa|Kindergarten|Kindertagesstätte|Kinderkrippe|Krippe|Hort|Grundschule|Gesamtschule|"
             r"Realschule|Oberschule|Hauptschule|Förderschule|Gemeinschaftsschule|Sekundarschule|Mittelschule|"
             r"Waldorfschule|Montessori-Schule|Gymnasium|[A-ZÄÖÜ][a-zäöüß]+gymnasium|[A-ZÄÖÜ][a-zäöüß]+-Gymnasium)"
             r"\s(?:(?:am|an der|im|in der|auf dem|zum|zur)\s)?(?P<v>[A-ZÄÖÜ][\w-]+(?:\s[A-ZÄÖÜ][\w-]+)?)", 0.75, group="v")],
    validator=lambda x: not any(w in _SCHOOL_STOP for w in re.findall(r"\w+", x)),
    checksum=False,
)

# M&A (second red-team run): register extracts "Okonkwo, Tobias, Düsseldorf, *30.11.1985", signatures "ppa. Zühlsdorf",
# "i.V. Okonkwo", firms without a legal form ("Steinhaus Kälte", "Schulte + Wessel", "Gebr. Tiedemann"), word marks
# ("Wortmarke "KRAVIQ""), and code names assigned in a list ('Decknamen: Käuferin = "Bergkristall"').
REGISTER_PERSONS = RegexRecognizer(
    "person_register", E.PERSON,
    [Pattern(rf"(?<![\w-])(?P<v>{_NAME},\s{_NAME}(?:\s{_NAME})?),\s{_CAP}(?:[ -]{_CAP})?,\s\*\d", 0.85, group="v"),
     Pattern(rf"(?<![\w-])(?:ppa\.|p\.\s?p\.|i\.\s?V\.|i\.\s?A\.)\s(?P<v>{_FULL_NAME})", 0.8, group="v")],
    validator=lambda x: x.split()[0].strip(",") not in NAME_STOPWORDS,
    checksum=False,
)
_INDUSTRY = (r"(?:Kälte(?:technik)?|Thermotechnik|Haustechnik|Gebäudetechnik|Elektrotechnik|Metallbau|Maschinenbau|Stahlbau|"
             r"Logistik|Spedition|Transporte?|Consulting|Ventures|Automotive|Analytics|Systems|Solutions|Technologies|"
             r"Software|Industries|Partners|Capital|Immobilien|Handel|Agrartechnik|Medizintechnik|Fördertechnik|Werkzeugbau|"
             r"Kunststofftechnik|Antriebstechnik|Bauunternehmung|Dienstleistungen)")
FIRMS_WITHOUT_FORM = RegexRecognizer(
    "organization_trade", E.ORGANIZATION,
    [Pattern(rf"(?<![\w-]){_NAME}\s{_INDUSTRY}(?![\w-])", 0.7),
     Pattern(rf"(?<![\w-]){_NAME}\s[&+]\s(?:{_NAME}|Partner|Söhne|Sohn)(?![\w-])", 0.7),
     Pattern(rf"(?<![\w-]){_NAME}\sund\s(?:Partner|Söhne|Sohn)(?![\w-])", 0.7),
     Pattern(rf"(?<![\w-])Gebr(?:\.|üder)\s{_NAME}(?![\w-])", 0.75),
     Pattern(r"(?<![\w-])(?:Wort|Bild|Wort-/Bild|Unions|Gemeinschafts)?[Mm]arke\s[„\"](?P<v>[^„\"“”\n]{2,30})[“\"”]", 0.75,
             group="v")],
    validator=lambda x: x.split()[0] not in NAME_STOPWORDS and x.split()[0] not in _LEADING_NOISE
    and not any(_plain_word(w) for w in x.split() if w not in _TRADE_JOINERS and not re.fullmatch(_INDUSTRY, w))
    and not any(w.lower() in _ENGLISH_WORDS for w in x.split())
    and not re.search(r"(?:ung|heit|keit|schaft|tion|marke|folge|fern|weise|ismus)$", x.split()[0]),
    checksum=False,
    # Names of published decisions ("[ECLI: …], Sydhavens Sten & Grus - Rn. 48") are public.
    postprocess=lambda text, start, end: None if _CITATION_NEAR.search(text, max(0, start - 80), min(len(text), end + 15))
    else (start, end),
)
_CITATION_NEAR = re.compile(r"ECLI|\bRn\.|\bRs\.|\bC-\d+/\d+|\bT-\d+/\d+|\bGRUR\b|\bNJW\b|\bjuris\b|\bAufl\.|\bFestschrift\b|\bBPatG\b|\bEuGH\b|\bBGH\b")
_TRADE_JOINERS = {"&", "+", "und", "Partner", "Söhne", "Sohn", "Gebr.", "Gebrüder"}
_ENGLISH_WORDS = {"safety", "industrial", "global", "general", "advanced", "digital", "smart", "data", "green", "blue",
                  "new", "international", "european", "german", "national", "united", "first", "best", "power", "energy",
                  "privileged", "confidential", "private", "strictly", "terms", "conditions", "research", "development",
                  "mergers", "acquisitions", "sales", "marketing", "health", "legal", "trade", "secrets"}


class CodenameListRecognizer:
    """Code names in an assignment list after "Decknamen"/"Codenamen": 'Käuferin = "Bergkristall"'."""

    name = "project_name_list"
    languages: frozenset[str] = frozenset()
    _cue = re.compile(r"(?i:\b(?:Deck|Code|Projekt)namen?\b)")
    _assign = re.compile(r"[=:]\s?[„\"“](?P<v>[A-ZÄÖÜ][\w-]{2,25})[“\"”]")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for cue in self._cue.finditer(text):
            end = text.find("\n\n", cue.end())
            end = len(text) if end < 0 else min(end, cue.end() + 400)
            for m in self._assign.finditer(text, cue.end(), end):
                yield make_detection("project_name", Category.PERSONAL_DATA, m.start("v"), m.end("v"), m.group("v"), 0.75,
                                     self.name)


CODENAME_LIST = CodenameListRecognizer()


# A first name standing alone ("Sophie möchte beim Papa wohnen", "Termin mit Svenja", "Umgang mit Ben"). The list
# (detect/data/first_names_de.txt, scripts/build_first_names.py) holds names of children born in Berlin since 2012
# and first names from GermEval 2014. A name that is also an ordinary word ("Rose", "Ernst"), a month or weekday
# ("August", "Mai") or better known as a place or brand ("Paris", "Mercedes") is never matched alone.
_NOT_FIRST_NAME = {"Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                   "November", "Dezember", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag",
                   "Sonntag", "Paris", "Mercedes", "Jordan", "Lima", "Siena", "Florenz", "Elba", "Adria", "Porsche",
                   "Ferrari", "Sydney", "London", "Berlin", "Sahara", "Afrika", "Amerika", "Indien", "China",
                   "Georgia", "Virginia", "Florida", "Kenia", "Jamaica", "Santiago", "Carolina", "Lourdes", "Victoria",
                   "Dakota", "Montana", "Nevada", "Savannah", "Brooklyn", "Phoenix", "Austin", "Dallas", "Orlando",
                   "Madison", "Chelsea", "Kent", "Lincoln", "Bismarck", "Luther", "Kant", "Goethe", "Schiller",
                   "Bach", "Mozart", "Diesel", "Golf", "Polo", "Fiesta", "Corsa", "Clio", "Mini", "Smart", "Nova",
                   "Alpha", "Delta", "Sigma", "Omega", "Gamma", "Beta", "Iris", "Prof", "Amen", "Sankt", "Sophia",
                   "Mark", "Fee", "Fini", "Lilly", "Eli", "Dior", "Chanel", "Gucci", "Lacoste", "Hermes"}
_FIRST_NAMES: frozenset[str] | None = None


def first_names() -> frozenset[str]:
    global _FIRST_NAMES
    if _FIRST_NAMES is None:
        path = Path(__file__).parent / "data" / "first_names_de.txt"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        _FIRST_NAMES = frozenset(w for w in lines if w and not w.startswith("#"))
    return _FIRST_NAMES


class FirstNameRecognizer:
    name = "person_first_name"
    languages: frozenset[str] = frozenset({"de"})
    _word = re.compile(r"(?<![\w.'’-])[A-ZÄÖÜ][a-zäöüßéèëçñ]{2,}(?:-[A-ZÄÖÜ][a-zäöüßéèëç]+)?(?![\w'’-])")
    # Church and street names, saints: "St. Marien", "Sankt Georg"; authors and case names in citations
    # ("Horst / Bußmann", "in: Umbach / Clemens", "- Karl May").
    _before = re.compile(r"(?:St\.|Sankt|Hl\.|Heilige[rn]?|Bad|Kloster|Kirche|Dom|/|in:|vgl\.|für|[–-])\s*\Z")
    _after = re.compile(r"(?:\s*/|\.\s?/|\s*,\s*(?:in:|[A-Z]{2,}\b|\d)|\s+(?:von|van|de|zu|and|&)\s)")
    # A first name is only taken alone: next to another proper name it is part of a full name, a company ("Eli
    # Lilly") or a title ("Karl May"), which NER and the other rules decide.
    _next = re.compile(r"[ \t]+[A-ZÄÖÜ][\w-]*")
    _prev = re.compile(r"[A-ZÄÖÜ][\w-]*[ \t]+\Z")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        names = first_names()
        if not names:
            return
        for m in self._word.finditer(text):
            word = m.group(0)
            if word not in names or word in _NOT_FIRST_NAME or word in NAME_STOPWORDS or _plain_word(word):
                continue
            if (self._before.search(text, max(0, m.start() - 12), m.start())
                    or self._after.match(text, m.end()) or _CITATION_NEAR.search(text, max(0, m.start() - 60), m.end() + 20)):
                continue
            nxt = self._next.match(text, m.end())
            if nxt and not _plain_word(nxt.group(0).strip()):
                continue
            prev = self._prev.search(text, max(0, m.start() - 30), m.start())
            # A capitalised word before it makes a full name ("Albert René"), unless it only opens the sentence
            # ("Hab Lukas vom Kindergarten abgeholt").
            if prev and not _plain_word(prev.group(0).strip()) and prev.group(0).strip() not in NAME_STOPWORDS \
                    and not _SENTENCE_OPEN.search(text, max(0, prev.start() - 3), prev.start()):
                continue
            yield make_detection(E.PERSON, Category.PERSONAL_DATA, m.start(), m.end(), word, 0.6, self.name)


FIRST_NAME = FirstNameRecognizer()
_SENTENCE_OPEN = re.compile(r"(?:\A|[.!?:]\s+|\n\s*)\Z")

# Parties of a matter: "Lindqvist ./. Hartmannsgruber", "Hans Meier ./. Petra Kurz", "In Sachen Wolf ./. Bach".
_PARTY_SIDE = rf"(?:{_NAME}[ ])?{_NAME}"


def _trim_party(text: str, start: int, end: int) -> tuple[int, int]:
    """"In Sachen Lindqvist ./.": an ordinary word before the name is no first name."""
    space = text.find(" ", start, end)
    if space > 0 and _plain_word(text[start:space]):
        return space + 1, end
    return start, end
PARTY_NAMES = RegexRecognizer(
    "person_parties", E.PERSON,
    [Pattern(rf"(?<![\w-])(?P<v>{_PARTY_SIDE})(?=\s?\./\.)", 0.75, group="v"),
     Pattern(rf"(?<=\./\.)\s?(?P<v>{_PARTY_SIDE})(?![\w-])", 0.75, group="v")],
    validator=lambda x: not _plain_word(x.split()[-1]) and x.split()[-1] not in _LEADING_NOISE,
    checksum=False,
    postprocess=lambda text, start, end: _trim_party(text, start, end),
)

# Place of birth: "geb. 5.7.63 in Wanne-Eickel", "geboren am 3. Mai 1981 in Bad Kreuznach".
BIRTH_PLACE = RegexRecognizer(
    "birth_place", E.LOCATION,
    [Pattern(rf"(?<![\w-])(?:geb\.|geboren)(?:\s(?:am|den))?[ ][^\n]{{0,25}}?\bin[ ](?P<v>(?:Bad[ ])?{_CAP}(?:-{_CAP})*"
             rf"(?:[ ](?:am|an der|im|ob der)[ ]{_CAP})?)(?![\w-])", 0.75, group="v")],
    checksum=False,
)


class NumberRecognizer:
    """Catch-all for other numbers (account, transaction, customer, card ids, ...): any run of at least 4 digits.
    Entity type ``number`` has no specificity rank, so every other detection (date, phone, IBAN, amount, ...)
    wins an overlap. A bare year (1900-2099) is not a number here; dates are handled by the date rules."""

    name = "number"
    languages: frozenset[str] = frozenset()
    _candidate = re.compile(r"(?<![\w])\d{4,}(?![\w])")
    _year = re.compile(r"(?:19|20)\d{2}")
    # Identifiers that mix letters and digits ("P5345664", "MRN80839162", "KD78576-JJ", "EMP468380"): at least four
    # digits in one token. Letter-digit names such as "B217" or "MP3" have fewer digits.
    _mixed = re.compile(r"(?<![\w/.-])(?=[\w/.-]*(?:[A-Za-z]\d|\d[A-Za-z]))(?=(?:[A-Za-z/.-]*\d){4})[A-Za-z0-9](?:[A-Za-z0-9/.\-]*[A-Za-z0-9])?(?![\w/-])")
    # Digit groups ("123.456.789-10", "PN 77 807 9", "VN/665.287.16"): seven digits or more in groups of up to four.
    _unit = re.compile(r"[\d.,-]+(?:mg|ml|µg|mcg|g|kg|sec|min|mm|cm|km|kb|mb|gb|kw|kwh|mah|ps|hz|ie|iu|ccm)", I)
    _date = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{2}-\d{2}")
    _grouped = re.compile(r"(?<![\w.,/-])(?:[A-Z]{1,3}[ /])?\d{2,4}(?:[ ./-]\d{1,4}){2,5}(?![\w]|[.,]\d)")

    # The digit parts of a compound identifier around the number: "98-765432-1", "UR-Nr. 1834/2026"; a letter prefix
    # stays readable ("K-NUMBER_001", "KH-NUMBER_002").
    _left = re.compile(r"(?:[A-Za-z]*\d[A-Za-z0-9]*[-/])+$")
    _right = re.compile(r"(?:[-/][A-Za-z]*\d[A-Za-z0-9]*)+")
    # Land register parcels and sheets have short numbers: "Flurstück 403/17", "Blatt 11872".
    _parcel = re.compile(r"(?<![\w-])(?:Flurstücke?s?|Flst\.|Flur|Fl\.|Blatt|Bl\.|Grundbuchblatt)(?:-?Nr\.?)?\s"
                         r"(?P<v>\d{1,6}(?:/\d{1,4})?)(?![\w/])")
    # Coordinates after a label: "GPS 48.1702, 11.5861" (without one, "0.8723, 0.9012" are exchange rates).
    _coords = re.compile(r"(?i:gps|koordinaten|standort|position|lat(?:itude)?|coordinates?|geo)\W{1,4}"
                         r"(?P<v>-?\d{1,3}\.\d{3,8}°?\s?[NS]?,\s?-?\d{1,3}\.\d{3,8}°?\s?[EOW]?)(?![\w]|\.\d)")

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        for m in self._candidate.finditer(text):
            if self._year.fullmatch(m.group(0)):
                continue
            start, end = m.span()
            left = self._left.search(text[max(0, start - 30):start])
            right = self._right.match(text, end)
            if left and not text[start - len(left.group(0)) - 1:start - len(left.group(0))].isalnum():
                start -= len(left.group(0))
            if right:
                end = right.end()
            value = text[start:end]
            if self._date.fullmatch(value):
                start, end, value = m.start(), m.end(), m.group(0)
            yield make_detection("number", Category.PERSONAL_DATA, start, end, value, 0.6, self.name)
        for m in self._parcel.finditer(text):
            yield make_detection("number", Category.PERSONAL_DATA, m.start("v"), m.end("v"), m.group("v"), 0.7, self.name)
        for m in self._coords.finditer(text):
            yield make_detection(E.LOCATION, Category.PERSONAL_DATA, m.start("v"), m.end("v"), m.group("v"), 0.75, self.name)
        for m in self._mixed.finditer(text):
            if not m.group(0).isdigit() and not self._unit.fullmatch(m.group(0)):
                yield make_detection("number", Category.PERSONAL_DATA, m.start(), m.end(), m.group(0), 0.55, self.name)
        for m in self._grouped.finditer(text):
            if sum(c.isdigit() for c in m.group(0)) >= 7 and not self._date.fullmatch(m.group(0)):
                yield make_detection("number", Category.PERSONAL_DATA, m.start(), m.end(), m.group(0), 0.5, self.name)


NUMBER = NumberRecognizer()


def builtin_recognizers() -> list:
    return [
        EMAIL, PHONE, IBAN, BIC, CREDIT_CARD, MONEY, TAX_ID, TAX_NUMBER, VAT_ID, SOCIAL_SECURITY, US_SSN,
        ADDRESS, DATE, CASE_NUMBER, LEGAL_CITATION, COURT, HEALTH, BIOMETRIC, *SPECIAL, CRIMINAL_RECORD,
        PRIVILEGE, BUSINESS_SECRET, ORGANIZATION, ORGANIZATION_HYPHEN, FIRM_CUE, PERSON, SELF_INTRO, *LABELLED_IDS,
        LICENSE_PLATE, PERSON_FIELD, SIGNATURE, TABLE_NAMES, JSON_FIELDS, HANDLE, PROFILE_URL, BIRTH_NAME, MONEY_WORDS, CARD_DETAILS, PASSWORD,
        LOWER_ADDRESS, CHAT_SPEAKER, ADDRESS_FIELD, FOREIGN_ADDRESS, IP_ADDRESS,
        MAC_ADDRESS, OBFUSCATED_EMAIL, BIC_CONTEXT, PLATE_CONTEXT, LOWER_STREET, CHAT_NAMES, KIN_NAMES, PARTY_NAMES,
        BIRTH_PLACE, TEMPORAL_PHRASE, HEADER_NAMES, ALIAS_NAMES, AGE_NAMES, SQL_INSERT, PROJECT_NAME, DEFINED_TERMS, FOREIGN_SCRIPT_NAMES, DIALECT_NAMES, FAMILY_NAMES, NICKNAMES, SCHOOLS,
        REGISTER_PERSONS, FIRMS_WITHOUT_FORM, CODENAME_LIST, FIRST_NAME,
        NUMBER,
    ]


def custom_recognizer(spec: dict) -> RegexRecognizer:
    """Build a recognizer from config, e.g. ``{"name": "client_number", "pattern": "MDT-\\d{6}",
    "category": "legal_data", "confidence": 0.9, "context_words": ["Mandantennr"]}``."""
    entity_type = spec.get("entity_type", spec["name"])
    category = Category(spec["category"]) if "category" in spec else DEFAULT_CATEGORIES.get(entity_type, Category.PERSONAL_DATA)
    flags = I if spec.get("ignore_case") else 0
    return RegexRecognizer(
        f"custom:{spec['name']}", entity_type,
        [Pattern(spec["pattern"], float(spec.get("confidence", 0.8)), flags=flags)],
        category=category,
        languages=spec.get("languages", ()),
        context_words=spec.get("context_words", ()),
    )
