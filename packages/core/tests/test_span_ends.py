"""Rule detections end at the line or sentence: a case number or address never takes the next sentence."""

import pytest

from anonymizer.detect import DetectorConfig
from anonymizer.detect.recognizers import ADDRESS, CASE_NUMBER


@pytest.mark.parametrize("text, value", [
    ("Az.: 12 C 345/24\nDer Kläger", "12 C 345/24"),
    ("Az.: 12 C 345/24. Der Kläger", "12 C 345/24"),
    ("Aktenzeichen 2 O 123/24 Die Beklagte", "2 O 123/24"),
    ("Case No. 1:23-cv-01234 The court", "1:23-cv-01234"),
    ("Az.: 123 Js 4567/24 X", "123 Js 4567/24 X"),
    ("Unser Zeichen: MDT-2024/0815 KS", "MDT-2024/0815 KS"),
])
def test_case_number_does_not_swallow_the_next_sentence(text, value):
    assert max((d.text for d in CASE_NUMBER.analyze(text, "de")), key=len) == value


@pytest.mark.parametrize("text, value", [
    ("Hauptstraße 12, 10115 Berlin\n\nIn der Sache", "Hauptstraße 12, 10115 Berlin"),
    ("Hauptstraße 12, 10115 Berlin\nDer Kläger", "Hauptstraße 12, 10115 Berlin"),
    ("Hauptstraße 12, 10115 Berlin In der Sache", "Hauptstraße 12, 10115 Berlin"),
    ("Hauptstraße 12, 60311 Frankfurt am Main. Der", "Hauptstraße 12, 60311 Frankfurt am Main"),
    ("Hauptstraße 12\n10115 Frankfurt am Main", "Hauptstraße 12\n10115 Frankfurt am Main"),
    ("Lindenweg 3, 12345 Berlin-Mitte", "Lindenweg 3, 12345 Berlin-Mitte"),
])
def test_address_ends_at_the_line(text, value):
    assert [d.text for d in ADDRESS.analyze(text, "de")] == [value]


# Tables and headers (test texts of 29.11.2026): names never run across a cell or a line.
@pytest.mark.parametrize("text, values", [
    ("Verwendungszweck\tBetrag\n01.10.\tBMW AG\tLOHN", ["BMW AG"]),
    ("01.10.\tUnterhalt\t−412,00\n02.10.\tHausverwaltung Kern GmbH\tMiete", ["Hausverwaltung Kern GmbH"]),
])
def test_organization_stays_in_its_cell(text, values):
    from anonymizer.detect import Detector

    found = [d.text for d in Detector(DetectorConfig(enable_ner=False)).scan(text).detections if d.entity_type == "organization"]
    assert found == values


def test_person_rule_stays_on_its_line():
    from anonymizer.detect import Detector

    text = "Dr. Hanna Vogt als Vorsitzende,\nJustizsekretärin Wagner als Urkundsbeamtin\n\nDr. Vogt\nRichterin am Amtsgericht"
    found = {d.text for d in Detector(DetectorConfig(enable_ner=False)).scan(text).detections if d.entity_type == "person"}
    assert "Vogt" in found and not any("\n" in v or "Justizsekretärin" in v or "Richterin" in v for v in found)


@pytest.mark.parametrize("text, value", [
    ("Festnetz 089 – 6 90 12 34.", "089 – 6 90 12 34"),
    ("Handy 0176 – 55 1 23 98 7", "0176 – 55 1 23 98 7"),
    ("Mobil erreichbar unter +49 160 9 77 42 103.", "+49 160 9 77 42 103"),
])
def test_phone_with_dash_and_short_blocks(text, value):
    from anonymizer.detect import Detector

    dets = Detector(DetectorConfig(enable_ner=False)).scan(text).detections
    assert [(d.entity_type, d.text) for d in dets] == [("phone", value)]


def test_small_amount_is_masked_without_digits():
    from anonymizer.anonymize.transforms import mask

    assert mask("30 €", "money") == "*** €" and mask("1.234,56 €", "money") == "*** €"
