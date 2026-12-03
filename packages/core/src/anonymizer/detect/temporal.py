"""Dates told through events: "an meinem Geburtstag, dem 13. Jahrestag des Mauerfalls", "am Tag nach Heiligabend
1987 geboren", "seit dem Brexit-Referendum verheiratet".

No calendar date is written, so the date rules see nothing, yet the phrase pins a birthday or a wedding to one day.
Such a phrase is found only in a sentence that names a personal life event (born, married, dismissed, ...) and
refers to a person; it becomes ``date_indirect`` and the policy coarsens it (``[ZEITANGABE: 1980er]``).

Plain years and periods ("seit 2008 beschäftigt", "vor drei Jahren gekündigt") stay readable: legal deadlines are
computed from them. They only join a phrase that already holds an event ("Silvester vor drei Jahren").
Background and measurements: docs/research/indirect-leaks/temporal.md.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable

from anonymizer.models import Category, Detection, make_detection

I = re.IGNORECASE

ENTITY_TYPE = "date_indirect"

_ANCHOR = re.compile(
    r"\b(?:geboren|geb\.|zur\s+Welt|Geburt\w*|Geburtstag\w*|Jahrgang|entbunden|(?:Mutter|Vater|Eltern)\s+geworden|"
    r"\w{0,20}[Hh]ochzeit\w*|geheiratet|verheiratet|getraut|trauen\s+lassen|Ehe\w*schließung|geschieden|Scheidung|"
    r"\w{0,20}[Uu]nfall(?:s|es)?\b|Sturz|gestürzt|verletzt|verunglückt|gekündigt|Kündigung\b|entlassen|Entlassung\b|"
    r"eingestellt|Arbeitstag|starb|gebrochen|erlitten|auf\s+die\s+Welt|Ja-Wort|"
    r"Diagnose|diagnostiziert|operiert|Operation|Herzinfarkt|Schlaganfall|erkrankt|verstorben|gestorben|Tod\b|"
    r"Todestag|eingeschult|Einschulung|Abitur|volljährig|\d+\s+(?:Jahre\s+alt|geworden)|(?:Jahre|Monate)\s+alt|"
    r"born|birthday|married|wedding|divorced|dismissed|fired|accident|diagnos\w+|died|passed\s+away)", I)

_ORD_W = (r"(?:erste|zweite|dritte|vierte|fünfte|sechste|siebte|achte|neunte|zehnte|elfte|zwölfte|"
          r"\w{1,12}zehnte|\w{0,12}(?:zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig|hundert)ste)[nrsm]?")
_CARD_W = (r"(?:ein|eine|einem|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|\w{1,12}zehn|"
           r"\w{0,12}(?:zwanzig|dreißig|vierzig|fünfzig|sechzig|siebzig|achtzig|neunzig)|hundert)")
_MONTH = (r"(?:Januar|Jänner|Februar|Feber|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|"
          r"January|February|March|May|June|July|October|December)")
_WDAY = (r"(?:Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonnabend|Sonntag|Monday|Tuesday|Wednesday|"
         r"Thursday|Friday|Saturday|Sunday)")
_HOLIDAY = (r"(?:Heiligabend|Heiligen\s+Abend|Weihnacht(?:en|sabend|stag|sfeiertag|snacht)?\b|Silvester\w*|Neujahr\w*|Oster(?:n|sonntag|montag|feiertage?n?)\b|Karfreitag|Gründonnerstag|"
            r"Pfingst\w*|Himmelfahrt|Fronleichnam|Rosenmontag|Fasching\w*|Karneval\w*|Allerheiligen|"
            r"Reformationstag|Tag\s+der\s+Deutschen\s+Einheit|Tag\s+der\s+Arbeit|Valentinstag|Muttertag|Vatertag|"
            r"Nikolaus\w*|Ramadan|Zuckerfest|Opferfest|Jom\s+Kippur|Rosch\s+ha-?Schana|Chanukka|Pessach|"
            r"Schalttag\w*|Christmas(?:\s+Day|\s+Eve)?|New\s+Year'?s(?:\s+Eve|\s+Day)?|Easter\w*|Thanksgiving|"
            r"Halloween)")
_EVENT = (r"(?:Mauerfall\w*|Fall\s+der\s+Mauer|Wiedervereinigung|Mondlandung|Brexit\S*|Anschläge?n?\s+vom|"
          r"[\w.]{1,30}-(?:Referendum|Finale?s?|Wahl|Lockdown\w*)|(?:Bundestags|Europa|Präsidentschafts)wahl\w*|"
          r"Lockdown\w*|Fukushima|Tschernobyl|Euro-Bargeld\w*|Euro-Einführung|Euro-Start|Jahrhunderthochwasser|"
          r"Sonnenfinsternis|(?:Fußball-)?(?:WM|EM|Weltmeisterschaft|Europameisterschaft)(?:\s(?:19|20)\d{2})?|"
          r"Oktoberfest\w*|Wiesn\S*|Olympi\w*|Olympics|Boxing\s+Day|"
          r"World\s+Cup\s+final|Brexit\s+referendum|moon\s+landing|fall\s+of\s+the\s+Berlin\s+Wall|9/11)")
_ANNIVERSARY = r"(?:\d{1,3}\.|" + _ORD_W + r")\s+Jahrestag\w*"
_NTH_BIRTHDAY = r"(?:\d{1,3}\.|" + _ORD_W + r")\s+Geburtstag|\d{1,3}(?:st|nd|rd|th)\s+birthday"
_YEAR_WORDS = r"(?:neunzehnhundert|zweitausend)\w*"
# Cores that are a date in disguise: enough on their own.
_INDIRECT = re.compile(rf"\b(?:{_ANNIVERSARY}|{_NTH_BIRTHDAY}|{_HOLIDAY}|{_EVENT})\b", I)
# Plain time words: only part of a phrase that holds an indirect core.
_REL = (r"(?:vorgestern|gestern|übermorgen|heute\s+vor(?:\s+genau)?\s+(?:\d+|" + _CARD_W + r")\s+(?:Jahr|Monat|Woche|Tag)\w*|"
        r"(?:letzte|vergangene|vorige|kommende|nächste|diese)[nmrs]?\s+(?:Woche|Monats?|Jahr(?:es)?|Wochenende|"
        + _WDAY + "|" + _MONTH + r")|"
        r"(?:vor|seit|nach|in)\s+(?:genau\s+|knapp\s+|fast\s+)?(?:\d+|" + _CARD_W + r")\s+(?:Jahr|Monat|Woche|Tag)\w*|"
        r"last\s+(?:week|month|year|" + _WDAY + r")|(?:\w{1,15}\s+)?(?:years?|months?|weeks?|days?)\s+ago)")
_PLAIN = re.compile(rf"\b(?:{_REL}|{_ORD_W}\s+(?:{_MONTH}|{_WDAY})|(?:Anfang|Mitte|Ende)\s+{_MONTH})\b"
                    r"|(?<!\d)(?:19|20)\d{2}(?!\d)|\b" + _YEAR_WORDS + r"", I)
_AGE = re.compile(rf"\b(?:\d{{1,3}}|{_CARD_W})\s+(?:Jahre|Monate)\s+alt\b", I)
_FILL = (r"(?:am|an|im|in|der|des|dem|den|die|das|vom|von|nach|vor|seit|zum|zur|genau|im\s+Jahre?|des\s+Jahres|"
         r"Jahres|Jahr|Tag|Tage|Tages|Nacht|Morgen|Abend|Woche|Monats|ersten?|letzten?|zweiten?|"
         r"\d{1,3}\.|" + _CARD_W + r"|" + _ORD_W + r"|war|seinen|ihren|meinen|the|of|on|day|after|before|"
         r"kommenden|Tag,\s+an\s+dem)")
_GAP = re.compile(r"(?:[\s,]*(?:" + _FILL + r")\b)*[\s,]*", I)
_LEFT = re.compile(r"(?:\b(?:" + _FILL + r")[\s,]+)+$", I)
_KEEP_HEAD = re.compile(r"(?:am|an|im|in|seit|vom|zum|zur|on|the)\s+", I)
# A sentence does not end after a digit and a dot ("13. Jahrestag") or common abbreviations.
_SENTENCE_END = re.compile(r"[!?;\n]|(?<!\d)(?<!geb)(?<!Nr)(?<!Dr)(?<!Mr)(?<!Ms)(?<!Mrs)(?<!bzw)(?<!ca)\.(?=\s|$)")
# The sentence speaks about a person: title, role, pronoun. Without one ("Weihnachten 1990 wurde die Firma
# gegründet") nobody is identified.
_PERSON = re.compile(
    r"\b(?:Herrn?|Frau|Mr|Mrs|Ms|ich|mein\w*|mir|mich|wir|uns\w*|er|sie|ihr\w*|sein\w*|ihm|Kläger\w*|Beklagte[nr]?|"
    r"Mandant\w*|Zeug\w*|Patient\w*|Betroffene\w*|Sohn|Tochter|Mann|Eheleute|Ehemann|Ehefrau|my|me|we|our|he|she|his)"
    r"\b|\bI\b", I)
_DECADE_WORDS = (("neunzig", "9"), ("achtzig", "8"), ("siebzig", "7"), ("sechzig", "6"), ("fünfzig", "5"),
                 ("vierzig", "4"), ("dreißig", "3"), ("zwanzig", "2"))


def decade(span: str) -> str | None:
    """"1987" or "neunzehnhundertsiebenundachtzig" -> "1980er"."""
    if m := re.search(r"(?<!\d)((?:19|20)\d)\d(?!\d)", span):
        return m.group(1) + "0er"
    low = span.lower()
    if "neunzehnhundert" in low:
        rest = low.split("neunzehnhundert", 1)[1]
        return next((f"19{d}0er" for word, d in _DECADE_WORDS if word in rest), "1900er")
    if "zweitausend" in low:
        rest = low.split("zweitausend", 1)[1]
        return "2010er" if any(w in rest for w in ("zehn", "elf", "zwölf")) else "2000er"
    return None


class TemporalPhraseRecognizer:
    name = "temporal_phrase"
    languages: frozenset[str] = frozenset()

    def analyze(self, text: str, language: str) -> Iterable[Detection]:
        # Only the sentences around an event or holiday are read; the rest of a long document is never split.
        ends = [m.end() for m in _SENTENCE_END.finditer(text)] if _INDIRECT.search(text) else []
        done = -1
        for hit in _INDIRECT.finditer(text):
            i = bisect_right(ends, hit.start())
            start, end = (ends[i - 1] if i else 0), (ends[i] if i < len(ends) else len(text))
            if start <= done:
                continue
            done = start
            yield from self._sentence(text, start, end)

    def _sentence(self, text: str, offset: int, end: int) -> Iterable[Detection]:
        sent = text[offset:end]
        if not _ANCHOR.search(sent) or not _PERSON.search(sent):
            return
        cores = sorted([(m.start(), m.end(), True) for m in _INDIRECT.finditer(sent)]
                       + [(m.start(), m.end(), False) for m in _PLAIN.finditer(sent)]
                       + [(m.start(), m.end(), False) for m in _AGE.finditer(sent)])
        groups: list[list] = []
        for a, b, indirect in cores:
            if groups and (a <= groups[-1][1] or _GAP.fullmatch(sent, groups[-1][1], a)):
                groups[-1][1] = max(groups[-1][1], b)
                groups[-1][2] |= indirect
            else:
                groups.append([a, b, indirect])
        for a, b, indirect in groups:
            if not indirect:
                continue
            if left := _LEFT.search(sent[:a]):
                # A leading preposition stays, so the sentence still reads ("am [ZEITANGABE] geboren").
                head = _KEEP_HEAD.match(sent, left.start(), a)
                a = head.end() if head else left.start()
            value = sent[a:b]
            attributes = {"decade": d} if (d := decade(value)) else {}
            yield make_detection(ENTITY_TYPE, Category.PERSONAL_DATA, offset + a, offset + b, value, 0.75, self.name,
                                 attributes=attributes)


TEMPORAL_PHRASE = TemporalPhraseRecognizer()
