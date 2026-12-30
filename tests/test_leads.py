import pytest

from blackbook.leads import Lead, LeadError, load_leads, rank_leads


@pytest.fixture
def save(tmp_path):
    def write(text, encoding="utf-8"):
        path = tmp_path / "leads.csv"
        path.write_text(text, encoding=encoding)
        return path

    return write


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("name,company\nAna,Acme\n", [Lead("Ana", "Acme")]),
        ("Company Name\nAcme\n", [Lead("", "Acme")]),
        ("Email,First Name,Last Name\na@b.c,Ana,Birch\n", [Lead("Ana Birch", "")]),
        ("Name,Company\n Ana  Birch ,\n\n,\nAna Birch,\n", [Lead("Ana Birch", "")]),
        ("Name,Company\nAna\n", [Lead("Ana", "")]),
    ],
)
def test_reads_the_columns_people_export(save, text, expected):
    assert load_leads(save(text)) == expected


def test_reads_the_csv_excel_saves(save):
    assert load_leads(save("Name\nZoë\n", "utf-8-sig")) == [Lead("Zoë", "")]


@pytest.mark.parametrize("text", ["", "Phone,Fax\n1,2\n"])
def test_a_list_with_nothing_to_look_up_is_refused(save, text):
    with pytest.raises(LeadError, match="name or company"):
        load_leads(save(text))


def test_an_old_encoding_gets_a_clear_message(save):
    with pytest.raises(LeadError, match="UTF-8"):
        load_leads(save("Name\nZoë\n", "latin-1"))


@pytest.fixture
def contacts(people):
    return people(
        Ana=(5, {"Cy": 5}, {"company": "Acme"}),
        Ben=(1, {}, {"company": "Beta", "team": {"Brenda": 4}}),
        Cy=(0, {}, {"company": "Gamma"}),
        Dee=(0, {}, {"company": "Delta"}),
    )


def ranked(contacts, *leads):
    return {match.lead: match for match in rank_leads(contacts, leads)}


def test_the_best_person_on_the_team_asks(contacts):
    match = ranked(contacts, Lead("Ben", "Beta"))[Lead("Ben", "Beta")]
    assert match.route.people == ("Brenda", "Ben")
    assert match.found


def test_a_stranger_is_reached_through_someone_at_their_company(contacts):
    lead = Lead("New Person", "gamma")
    match = ranked(contacts, lead)[lead]
    assert match.route.people == ("You", "Ana", "Cy")
    assert not match.found


def test_the_same_name_at_another_company_is_someone_else(contacts):
    lead = Lead("Ana", "Beta")
    match = ranked(contacts, lead)[lead]
    assert match.route.target == "Ben"
    assert not match.found
    assert ranked(contacts, Lead("Ana", ""))[Lead("Ana", "")].found


def test_the_best_chance_comes_first_and_dead_ends_last(contacts):
    leads = [Lead("", "Nowhere"), Lead("Dee", ""), Lead("Cy", ""), Lead("Ana", "")]
    order = [match.lead.label for match in rank_leads(contacts, leads)]
    assert order == ["Ana", "Cy", "Dee", "Nowhere"]
