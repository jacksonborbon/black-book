from datetime import date

import pytest

from blackbook.notes import Contact
from blackbook.queries import (
    LookupFailed,
    Shared,
    count_categories,
    find_name,
    for_a_living,
    going_stale,
    in_common,
    search,
    shared_categories,
)

NAMES = ["Amy Price", "Amy Gray", "Owen Birch"]

ENGINEER = Contact("Ana", profession="Audio Engineer", also=("Guitarist",))
GUITARIST = Contact("Ben", profession="guitarist", also=("Teacher",))
TEACHER = Contact("Cy", profession="Teacher", also=("Guitarist", "Audio Engineer"))


@pytest.mark.parametrize("text", ["Owen Birch", "owen birch", "  Owen   Birch ", "owen", "BIRCH"])
def test_find_name(text):
    assert find_name(NAMES, text) == "Owen Birch"


def test_an_exact_name_wins_over_partial_matches():
    assert find_name(["Ana", "Ana Birch"], "ana") == "Ana"


@pytest.mark.parametrize(
    ("text", "message"),
    [("amy", "matches 2 people"), ("Owen Burch", "Did you mean Owen Birch"), (" ", "no name")],
)
def test_find_name_explains_failures(text, message):
    with pytest.raises(LookupFailed, match=message):
        find_name(NAMES, text)


def test_search_needs_every_filter_to_match():
    contacts = {
        "Ana": Contact("Ana", city="Everett", skills=("mixing", "live sound")),
        "Ben": Contact("Ben", city="Everett", skills=("booking",)),
        "Cy": Contact("Cy", city="Tacoma", skills=("mixing",)),
    }
    found = search(contacts, {"city": "everett", "skill": "MIX"})
    assert [contact.name for contact in found] == ["Ana"]
    assert len(search(contacts, {})) == 3


def test_searching_what_people_do_covers_jobs_and_side_pursuits():
    contacts = {contact.name: contact for contact in (ENGINEER, GUITARIST, TEACHER)}
    assert len(search(contacts, {"does": "guitar"})) == 3
    assert [for_a_living(c, "guitar") for c in contacts.values()] == [False, True, False]


def test_overlap_is_found_even_when_it_is_nobodys_day_job():
    assert shared_categories(ENGINEER, GUITARIST) == [Shared("Guitarist", False, True)]
    assert shared_categories(ENGINEER, TEACHER) == [
        Shared("Audio Engineer", True, False),
        Shared("Guitarist", False, False),
    ]
    assert shared_categories(ENGINEER, Contact("Dee", profession="Buyer")) == []


def test_categories_count_jobs_and_side_pursuits_separately():
    contacts = {contact.name: contact for contact in (ENGINEER, GUITARIST, TEACHER)}
    assert count_categories(contacts) == [
        ("Guitarist", 1, 2),
        ("Audio Engineer", 1, 1),
        ("Teacher", 1, 1),
    ]


def test_stale_contacts_are_sorted_by_closeness_then_silence():
    today = date(2026, 12, 1)
    contacts = {
        "Recent": Contact("Recent", closeness=5, last_contact=date(2026, 11, 1)),
        "On The Line": Contact("On The Line", closeness=5, last_contact=date(2026, 6, 4)),
        "Quiet": Contact("Quiet", closeness=3, last_contact=date(2026, 1, 1)),
        "Quieter": Contact("Quieter", closeness=3, last_contact=date(2025, 1, 1)),
        "Never": Contact("Never", closeness=3),
        "Close": Contact("Close", closeness=5, last_contact=date(2026, 5, 1)),
        "Distant": Contact("Distant", closeness=1, last_contact=date(2020, 1, 1)),
    }
    found = going_stale(contacts, today, days=180, min_closeness=3)
    assert [contact.name for contact, _ in found] == ["Close", "Never", "Quieter", "Quiet"]
    assert [days for _, days in found] == [214, None, 699, 334]


def test_in_common_ignores_case_and_blanks():
    first = Contact("Ana", city="", industry="Music", topics=("Vinyl", "chess"))
    second = Contact("Ben", city="", industry="music", topics=("vinyl",))
    assert in_common(first, second) == {"industry": ["Music"], "topics": ["Vinyl"]}
