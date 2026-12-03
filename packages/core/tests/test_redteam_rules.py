"""Gaps found by the red-team run of 02.12.2026 (synthetic data, datasets/redteam): text normalisation before
detection, chat names, parties, identifiers, and fewer replacements of ordinary nouns."""

import pytest

from anonymizer.anonymize import OpenAnonymizer
from anonymizer.detect import Detector, DetectorConfig
from anonymizer.detect.engine import detect_language, detection_view


@pytest.fixture(scope="module")
def rules() -> Detector:
    return Detector(DetectorConfig(enable_ner=False))


def found(detector: Detector, text: str, entity_type: str | None = None) -> list[str]:
    return [d.text for d in detector.scan(text, "de").detections if entity_type is None or d.entity_type == entity_type]


def protect(detector: Detector, text: str) -> str:
    return OpenAnonymizer().anonymize(text, detector.scan(text, "de")).text


# --- detection view -----------------------------------------------------------

def test_view_removes_invisible_characters_and_maps_spans_back(rules):
    text = "Herr Bal​thasar Wenzel­mann hat angerufen."
    view, origin = detection_view(text)
    assert view == "Herr Balthasar Wenzelmann hat angerufen."
    assert found(rules, text, "person") == ["Bal​thasar Wenzel­mann"]
    assert "thasar" not in protect(rules, text)


def test_view_joins_letter_spacing_and_drops_markdown(rules):
    assert detection_view("Zeuge K r ö n i n g e r sagte")[0] == "Zeuge Kröninger sagte"
    assert detection_view("an **Frau Anna Weber** und [Max Ott](mailto:m@x.de)")[0] == \
        "an Frau Anna Weber und Max Ott (mailto:m@x.de)"
    assert detection_view("?name=Lotte%20Brenner")[0] == "?name=Lotte Brenner"


def test_view_title_cases_runs_of_capitals_only(rules):
    view, _ = detection_view("KLÄGER: HANS-JÜRGEN MEIERHOFF\ngegen SONNENTAL BAU GMBH & CO. KG")
    assert view == "Kläger: Hans-Jürgen Meierhoff\ngegen Sonnental Bau GmbH & Co. KG"
    # One capitalised word, statutes and codes after a label stay as written.
    assert detection_view("§ 823 BGB, § 253 ZPO")[1] is None
    assert detection_view("URTEIL")[1] is None
    assert "COBADEFFXXX" in detection_view("BANKVERBINDUNG HAMBURG BIC: COBADEFFXXX")[0]
    text = "KLÄGER: HANS-JÜRGEN MEIERHOFF, BIRKENALLEE 9"
    assert "HANS-JÜRGEN MEIERHOFF" in found(rules, text, "person")


def test_mail_header_does_not_decide_the_language():
    text = "From: a@b.de\nSent: Monday\nTo: c@d.de\nSubject: Termin\n\nServus Bene, ich komme morgen nicht."
    assert detect_language(text) == "de"


# --- names ---------------------------------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("bis 2031 ist das erledigt. lg elif", "elif"),
    ("post bitte dahin schicken, danke!! jenny", "jenny"),
    ("Viele Grüße\nJannik", "Jannik"),
    ("Hi Steffi 😊 kannst du mir helfen", "Steffi"),
    ("mein mann jürgen hat das unterschrieben", "jürgen"),
    ("meine Tochter Lea (7) wohnt bei mir", "Lea"),
    ("Die Familie Achterberg zieht aus.", "Achterberg"),
])
def test_chat_and_family_names(rules, text, name):
    assert name in found(rules, text, "person")


@pytest.mark.parametrize("text", ["Hallo zusammen, wie geht's?", "danke schön", "Mit freundlichen Grüßen\nAnlagen",
                                  "meine Frau hat angerufen", "Hallo Team,"])
def test_no_names_in_ordinary_greetings(rules, text):
    assert found(rules, text, "person") == []


def test_parties_of_a_matter(rules):
    assert set(found(rules, "In Sachen Lindqvist ./. Hartmannsgruber wegen Schadensersatz", "person")) == \
        {"Lindqvist", "Hartmannsgruber"}


def test_genitive_and_first_name_mentions(rules):
    text = "Frau Claudia Brenninger hat ausgesagt. Brenningers Aussage ist glaubhaft. Claudia möchte bleiben."
    out = protect(rules, text)
    assert "Brenninger" not in out and "Claudia" not in out


def test_citation_never_swallows_a_sentence(rules):
    for text in ("Die Klägerin Anna Peters zahlte 900 EUR. Vgl. Schmidt, 12. Aufl.",
                 "Am 3. März 2021 zahlte er an Frau Peters 1.250,00 EUR. Vgl. Palandt/Grüneberg, 80. Aufl."):
        out = protect(rules, text)
        assert "Peters" not in out and "Aufl." in out


def test_quote_after_name_stays(rules):
    text = "Herr Grabowski ruft an. INSERT INTO t VALUES ('Grabowski', 'x');"
    assert "('PERSON_" in protect(rules, text) and "', 'x')" in protect(rules, text)


def test_noun_after_article_is_no_mention(rules):
    text = "Frau Sommer will erst nach dem Sommer entscheiden. Herr Richter ist Zeuge; der Richter am Amtsgericht lädt."
    out = protect(rules, text)
    assert "nach dem Sommer" in out and "der Richter am Amtsgericht" in out
    assert "Frau Sommer" not in out and "Herr Richter" not in out


def test_titles_and_sache_ag(rules):
    assert "Wolfram Ebersbach" in found(rules, "Herr Prof. Dr. med. habil. Wolfram Ebersbach", "person")
    assert found(rules, "In der Sache AG Charlottenburg", "organization") == []


# --- addresses, dates, places ------------------------------------------------------

@pytest.mark.parametrize("text, value", [
    ("Der Kläger wohnt in der Gartenstadt 31 in Bottrop.", "der Gartenstadt 31"),
    ("Sie wohnt jetzt Am Kapellenfeld 6.", "Am Kapellenfeld 6"),
    ("Die Wohnung liegt Hölderlinhöhe 9, 70176 Stuttgart.", "Hölderlinhöhe 9, 70176 Stuttgart"),
    ("Post an Schillerstr 4 bitte", "Schillerstr 4"),
    ("wohne bei meiner mutter in der gartenstraße 12 in hürth", "gartenstraße 12"),
])
def test_addresses_without_street_word_or_postcode(rules, text, value):
    assert value in found(rules, text, "address")


def test_dates_and_place_of_birth(rules):
    assert found(rules, "Herr Ott, *15/06/1968, erschien", "date_of_birth") == ["15/06/1968"]
    assert "Wanne-Eickel" in found(rules, "geb. 5.7.63 in Wanne-Eickel", "location")


# --- identifiers --------------------------------------------------------------------

@pytest.mark.parametrize("text, entity_type, value", [
    ("Volksbank Rheintal, COBADEFFXXX", "bic", "COBADEFFXXX"),
    ("Das Auto mit dem Kennzeichen HD XY 12 parkte", "license_plate", "HD XY 12"),
    ("der pkw ka-mm 4021 stand dort", "license_plate", "ka-mm 4021"),
    ("Rechnungsnummer 2031 vom Mai", "reference_number", "2031"),
    ("eingetragen im Vereinsregister VR 2045", "register_number", "2045"),
    ("Kundennr. K-882 bitte angeben", "customer_number", "K-882"),
    ("mac=3C:52:82:AF:10:7E", "mac_address", "3C:52:82:AF:10:7E"),
    ("GET /login?user=jmeier", "username", "jmeier"),
    ("Skype: felix.gruenwald.berlin", "username", "felix.gruenwald.berlin"),
    ("Im Discord hat xX_DarkSlayer_Xx gedroht", "username", "xX_DarkSlayer_Xx"),
    ("UID CHE-123.456.789 MWST", "vat_id", "CHE-123.456.789"),
    ("schreib an laura.feldkamp [at] web [punkt] de", "email", "laura.feldkamp [at] web [punkt] de"),
])
def test_identifiers(rules, text, entity_type, value):
    assert value in found(rules, text, entity_type)


@pytest.mark.parametrize("text, term", [
    ("ich leide an Multipler Sklerose", "Multipler Sklerose"),
    ("Sie ist zu 70 % schwerbehindert.", "70 % schwerbehindert"),
    ("dialysepflichtig, Blutgruppe AB negativ", "Blutgruppe AB negativ"),
    ("Der Sohn hat das Down-Syndrom.", "Down-Syndrom"),
    ("Er wurde gestern festgenommen.", "festgenommen"),
])
def test_special_categories(rules, text, term):
    assert term in [d.text for d in rules.scan(text, "de").detections
                    if d.entity_type in ("health_data", "criminal_record")]


# --- dates told through events ------------------------------------------------------

@pytest.mark.parametrize("text, phrase, out", [
    ("Ich habe Geburtstag am 13. Jahrestag des Mauerfalls.", "13. Jahrestag des Mauerfalls", "[ZEITANGABE]"),
    ("Herr Ott wurde am Tag nach Heiligabend 1987 geboren.", "Tag nach Heiligabend 1987", "[ZEITANGABE: 1980er]"),
    ("Wir haben am Tag des Brexit-Referendums geheiratet.", "Tag des Brexit-Referendums", "[ZEITANGABE]"),
])
def test_indirect_dates_are_coarsened(rules, text, phrase, out):
    assert found(rules, text, "date_indirect") == [phrase]
    assert out in protect(rules, text) and phrase not in protect(rules, text)


@pytest.mark.parametrize("text", [
    "Der Kläger ist seit 2008 bei der Beklagten beschäftigt.",  # deadlines are computed from it
    "Weihnachten 1990 wurde die Firma gegründet.",              # no personal life event
    "Am Heiligabend ist die Kanzlei geschlossen.",
])
def test_plain_periods_and_impersonal_events_stay(rules, text):
    assert found(rules, text, "date_indirect") == []


def test_no_plate_or_bic_without_context(rules):
    assert found(rules, "Siehe Produkt HD XY 12 im Katalog", "license_plate") == []
    assert found(rules, "Die COMMERZBANK ist zuständig", "bic") == []
    assert found(rules, "Im Discord hat jemand geschrieben", "username") == []


# --- robustness (second red-team run) ------------------------------------------------

def test_typed_placeholder_is_never_handed_out(rules):
    from anonymizer.anonymize.engine import restore
    from anonymizer.vault import InMemoryVault, VaultKey

    vault = InMemoryVault(VaultKey.generate())
    text = "Schreib an PERSON_002: Herr Erich Brandt und Frau Eva Kern."
    out = OpenAnonymizer(vault=vault).anonymize(text, rules.scan(text, "de"), namespace="m").text
    assert out.count("PERSON_002") == 1 and "Brandt" not in out
    back = restore("Antwort an Person_001s Adresse und PERSON_002.", vault, "m")
    assert back.text == "Antwort an Erich Brandts Adresse und PERSON_002." and back.unresolved == ["PERSON_002"]


def test_control_characters_and_surrogates(rules):
    assert "Müller" not in protect(rules, "Herr Max\x07 Müller kam.")
    assert "Kern" not in protect(rules, "Frau ⁦Eva Kern⁩ kam.")
    rules.scan("Text \ud800 mit Herrn Brandt", "de")  # no exception


# --- family law and M&A (round 11) ------------------------------------------------------

@pytest.mark.parametrize("text, value, entity_type", [
    ("Das Kind lebt in der Pflegefamilie Hüsing in Coesfeld.", "Hüsing", "person"),
    ("Frau Ingeborg Lammert verw. Pohlschröder begehrt Umgang.", "Pohlschröder", "person"),
    ("Der Umgang des Vaters mit Ben findet 14-tägig statt.", "Ben", "person"),
    ("Die Übergabe erfolgt an der Kita Sonnenkäfer.", "Sonnenkäfer", "organization"),
    ("Geschäftsführer: Brandstätter, Ilona, Neuss, *14.02.1979", "Brandstätter, Ilona", "person"),
    ("ppa. Zühlsdorf", "Zühlsdorf", "person"),
    ("Der Rahmenvertrag mit Steinhaus Kälte läuft bis 2027.", "Steinhaus Kälte", "organization"),
    ("Lieferanten sind Gebr. Tiedemann und Schulte + Wessel.", "Schulte + Wessel", "organization"),
])
def test_family_and_deal_names(rules, text, value, entity_type):
    assert value in found(rules, text, entity_type)


@pytest.mark.parametrize("text", [
    "Ein Ingenieur der Fachrichtung Elektrotechnik.",            # no company
    "Die Bezeichnung „Diesel“ oder „Matrix“ ist beschreibend.",   # quoted terms in decisions
    "Ein leichtfertiger Umgang mit Grundrechten.",               # plural noun after "Umgang mit"
    "Mitglied von Haus & Grund Deutschland.",                    # association name of ordinary words
])
def test_no_family_or_deal_false_positives(rules, text):
    assert found(rules, text, "person") == [] and found(rules, text, "organization") == []


# --- first names standing alone (round 12) -----------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("Sophie möchte beim Papa wohnen.", "Sophie"),
    ("Termin mit Svenja am Donnerstag.", "Svenja"),
    ("Hab Lukas vom Kindergarten abgeholt.", "Lukas"),
])
def test_first_name_alone(rules, text, name):
    assert name in found(rules, text, "person")


@pytest.mark.parametrize("text", [
    "Im August 2014 in Deutscher Mark berechnet.",           # month, currency
    "Die Carl von Ossietzky Universität Oldenburg.",          # part of a longer proper name
    "Vgl. Horst / Bußmann, in: Festschrift, S. 291.",        # authors in a citation
    "Ein Mercedes parkte vor der Kirche St. Peter in Paris.",  # brand, saint, city
])
def test_first_name_not_in_other_names(rules, text):
    assert [d for d in rules.scan(text, "de").detections if d.recognizer == "person_first_name"] == []
