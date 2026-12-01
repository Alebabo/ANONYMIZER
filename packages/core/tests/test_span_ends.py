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


def _found(text, kind):
    from anonymizer.detect import Detector

    return [d.text for d in Detector(DetectorConfig(enable_ner=False)).scan(text).detections if d.entity_type == kind]


# Probe texts of 01.12.2026 (health, support, civil law, HR).
@pytest.mark.parametrize("text, value", [
    ("Kunde: +43 664 1234567\n10:10 Agent", "+43 664 1234567"),
    ("ruf an 0151 2345678\n11 Uhr passt", "0151 2345678"),
    ("Tel. (0 92 74) 88-41 07", "(0 92 74) 88-41 07"),
    ("Zentrale (09 11) 2 34 56-0, Durchwahl", "(09 11) 2 34 56-0"),
    ("Praxis 0911 / 7 89 01 23", "0911 / 7 89 01 23"),
    ("Fax 0911.23456.399", "0911.23456.399"),
    ("Telefon:\t0171 – 4482910", "0171 – 4482910"),
])
def test_phone_stays_on_its_line_and_in_group_forms(text, value):
    assert _found(text, "phone") == [value]


@pytest.mark.parametrize("text, values", [
    ("04.11.2026\t06:10\tBKr", ["04.11.2026"]),
    ("Entlassung: 03.11. Am 18.10. um 14:30 Uhr.", ["03.11.", "18.10."]),
    ("EEG am 20. Oktober. Geplant am 14. mai.", ["20. Oktober", "14. mai"]),
    ("2.3. Ergebnisse\nsiehe Nr. 3.2. und Ziff. 1.4., Version 4.2.", []),
])
def test_dates_without_year_and_cells(text, values):
    assert _found(text, "date") == values


def test_titles_are_no_names():
    found = _found("Prof. Dr. G. Wołowiec und Herr Dr. phil. Abdelkader Benali.\nvon: Dr. med. Ömer Doğan", "person")
    assert "Dr" not in found and "Ömer Doğan" in found


def test_greeting_lg_is_no_court():
    assert _found("danke!\nLG Tobi\n\nLG Anna Berger", "court") == []
    assert _found("danke!\nLG Tobi\n\nLG Anna Berger", "person") == ["Tobi", "Anna Berger"]
    assert _found("Urteil des LG München I vom", "court") == ["LG München"]


def test_court_ag_after_procedure_word_is_no_company():
    assert _found("Mahnbescheid AG Coburg vom 3. Mai 2026", "organization") == []
    assert _found("Mahnbescheid AG Coburg vom 3. Mai 2026", "court") == ["AG Coburg"]


def test_json_fields_by_key():
    text = '{"firstName": "Lars", "lastName": "Meier", "notes": "kunde sehr nett", "street": "Am Hang 4", "city": "Kiel"}'
    assert _found(text, "person") == ["Lars", "Meier"]
    assert _found(text, "address") == ["Am Hang 4"] and _found(text, "location") == ["Kiel"]


@pytest.mark.parametrize("text, values", [
    ("das Nutzerkonto „tuning_vik94“ und tbrandner_81539", ["tuning_vik94", "tbrandner_81539"]),
    ("@hoang.lan schick mir das, Mail an anna@example.org", ["hoang.lan"]),
    ("https://www.linkedin.com/in/jakub-szczepanski-7a3b91/ und github.com/kuba-szcz",
     ["https://www.linkedin.com/in/jakub-szczepanski-7a3b91/", "github.com/kuba-szcz"]),
    ("first_name, user_id und Version v2_10", []),
])
def test_handles_and_profile_urls(text, values):
    assert _found(text, "username") == values


def test_same_person_one_ref():
    from anonymizer.detect import Detector

    text = ("Sehr geehrte Frau Julia Schneider, hier ist julia schneider. Der Zeuge Korbinian Wiesböck; K. Wiesböck. "
            "Herr Ömer Yılmaz und Herr Yilmaz. Kevin Wagner schrieb. Danke Kevin.")
    refs = {}
    for d in Detector().scan(text).detections:  # with NER: lower-case and initial forms come from propagation
        if d.entity_type == "person":
            refs.setdefault(d.attributes["ref"], set()).add(d.text)
    assert len(refs) == 4, refs


@pytest.mark.parametrize("text, value", [
    ("Schaden-Nr. KH-2026-0447812-03, weiter", "2026-0447812-03"),
    ("BSNR 98-765432-1.", "98-765432-1"),
    ("Tgb.-Nr. 2611-004471/26.", "2611-004471/26"),
    ("Flurstück 403/17.", "403/17"),
])
def test_compound_identifier_whole(text, value):
    assert _found(text, "number") == [value]


def test_coordinates_are_a_location():
    assert _found("Unfallort GPS 48.1702, 11.5861.", "location") == ["48.1702, 11.5861"]


@pytest.mark.parametrize("text, kind, values", [
    ("Der Wagen M-AB 1234 fuhr weiter, Gegner B-XY 12E.", "license_plate", ["M-AB 1234", "B-XY 12E"]),
    ("Jana Kowalczyk, geb. Pflügl, geb. am 17.06.1994", "person", ["Pflügl"]),
    ("ca. 685.000 EUR (sechshundertfünfundachtzigtausend Euro), Ein Euro ist ein Euro.", "money",
     ["685.000 EUR", "sechshundertfünfundachtzigtausend Euro"]),
    ("Karte ablauf 09/28 cvc 123.", "card_details", ["09/28", "123"]),
    ("Passwort lautet: Xk9#mP2q. Kennwort FritzBox!7590. Passwort vergessen?", "password", ["Xk9#mP2q", "FritzBox!7590"]),
    ("ich wohne hauptstrasse 12 80331 münchen.", "address", ["hauptstrasse 12 80331 münchen"]),
    ("Server 2001:db8:85a3::8a2e:370:7334 um 10:10 Uhr", "ip_address", ["2001:db8:85a3::8a2e:370:7334"]),
])
def test_round3_values(text, kind, values):
    assert _found(text, kind) == values


def test_civil_judgment_is_no_criminal_record():
    assert _found("Die Beklagten werden verurteilt, die Wohnung zu räumen.", "criminal_record") == []
    assert _found("Er wird zu einer Freiheitsstrafe von 2 Jahren verurteilt.", "criminal_record") == ["verurteilt"]


def test_amount_in_words_is_masked():
    from anonymizer.anonymize.transforms import mask

    assert mask("dreitausend Euro", "money") == "*** Euro"
