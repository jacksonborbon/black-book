from datetime import date

import pytest

from blackbook.emails import draft_emails
from blackbook.graph import best_routes, build_graph
from blackbook.notes import ME, Contact, load_vault
from blackbook.talk import article, is_role, talking_points

TODAY = date(2026, 12, 1)
MINE = {ME: Contact(ME, profession="Drummer", also=("Photography",), city="Everett")}


def look(contacts, target, member=ME, profiles=MINE):
    graph = build_graph(contacts, member)
    return contacts, profiles, graph, best_routes(graph, target)[0], TODAY


def test_what_to_bring_up_when_asking(people):
    contacts = people(
        Ana=(
            4,
            {"Ben": 5},
            {
                "met_at": "The Mixer",
                "last_contact": date(2026, 1, 5),
                "also": ("drummer", "Photography"),
                "projects": ("Long Tour",),
            },
        ),
        Ben=(0, {}, {"projects": ("Long Tour",)}),
    )
    asking, meeting = talking_points(*look(contacts, "Ben"))
    assert (asking.person, asking.asking) == ("Ana", True)
    assert asking.points == (
        "Last talked in January 2026, so catch up first.",
        "You met at The Mixer.",
        "You and Ana are both drummers.",
        "You and Ana both do photography.",
    )
    assert (meeting.person, meeting.asking) == ("Ben", False)
    assert meeting.points == ("Ben worked on Long Tour.",)


def test_how_two_people_know_each_other_and_who_you_both_know(people):
    contacts = people(
        Ana=(5, {"Ben": 5}, {"projects": ("Long Tour",)}),
        Ben=(0, {"Cy": 2, "Dee": 2}, {"projects": ("Long Tour",), "topics": ("chess", "vinyl")}),
        Cy=(2, {}),
        Dee=(5, {}, {"do_not_ask": True}),
    )
    asking, meeting = talking_points(*look(contacts, "Ben"))
    assert asking.points == ("Ana worked with Ben on Long Tour.",)
    assert meeting.points[:2] == ("You and Ben both know Cy.", "Ben is into chess and vinyl.")


def test_notes_with_nothing_in_them_suggest_nothing(people):
    (talk,) = talking_points(*look(people(Ana=(3, {})), "Ana"))
    assert talk.points == ()


@pytest.mark.parametrize("word", ["Guitarist", "Audio Engineer", "DJ", "Booking Agent"])
def test_words_for_people(word):
    assert is_role(word)


@pytest.mark.parametrize("word", ["Photography", "Project Management", "Woodwork"])
def test_words_for_things(word):
    assert not is_role(word)


def test_article_keeps_initials():
    assert article("Audio Engineer") == "an audio engineer"
    assert article("DJ") == "a DJ"


@pytest.fixture
def chain(people):
    return people(
        Ana=(5, {"Ben": 5}, {"projects": ("Long Tour",)}),
        Ben=(0, {"Cy": 5}, {"projects": ("Long Tour",), "profession": "Drummer"}),
        Cy=(0, {}, {"role": "Buyer", "company": "Acme"}),
    )


def test_there_is_an_email_for_every_step(chain):
    first, second, last = draft_emails(*look(chain, "Cy"), about=" a new record. ")
    assert [first.to, second.to, last.to] == ["Ana", "Ben", "Cy"]
    assert first.subject == "Introduction to Ben?"
    assert "Cy (Buyer at Acme) about a new record, and I think Ben could help" in first.body
    assert "know each other from Long Tour." in first.body
    assert second.subject == "Introduction to Cy?"
    assert "Thanks for letting Ana introduce us. I hear you're a drummer too." in second.body
    assert last.subject == "Ben's introduction"
    assert "talk with you about a new record." in last.body
    assert last.body.endswith("Thanks,\n[Your name]")


def test_emails_without_a_subject_still_read_properly(chain):
    last = draft_emails(*look(chain, "Cy"))[-1]
    assert "I'd like to hear more about what you're doing at Acme." in last.body
    assert "\n\n\n" not in last.body and "  " not in last.body


def test_someone_you_have_met_is_a_reintroduction(people):
    contacts = people(Ana=(5, {"Ben": 5}), Ben=(1, {}))
    first, last = draft_emails(*look(contacts, "Ben"))
    assert "putting us back in touch" in first.body
    assert "Thanks for letting Ana put us back in touch." in last.body


def test_an_acquaintance_gets_a_reminder(people):
    contacts = people(Ana=(2, {}, {"met_at": "The Mixer"}))
    (email,) = draft_emails(*look(contacts, "Ana"))
    assert "We met at The Mixer" in email.body


def test_a_teammate_signs_their_own_name(people):
    contacts = people(Ana=(0, {}, {"team": {"Brenda": 4}}))
    (email,) = draft_emails(*look(contacts, "Ana", "Brenda"))
    assert email.body.endswith("Thanks,\nBrenda")


def test_somebody_without_an_email_gets_a_text(chain):
    first, *_ = draft_emails(*look(chain, "Cy"), about="a new record")
    assert first.address == ""
    assert first.note == "There's no email saved for Ana, so text or message them instead."
    assert first.text == (
        "Hi Ana, it's [Your name]. I hope you're doing well. I'm trying to get in touch with Cy "
        "(Buyer at Acme) about a new record, and I think Ben could help. Would you be up for "
        "introducing us? No pressure if not."
    )


def test_a_saved_email_is_used(people):
    contacts = people(Ana=(4, {}, {"email": "ana@example.com"}))
    (draft,) = draft_emails(*look(contacts, "Ana"))
    assert (draft.address, draft.note) == ("ana@example.com", "")


def test_you_do_not_need_an_email_for_the_person_you_are_meeting(chain):
    last = draft_emails(*look(chain, "Cy"))[-1]
    assert last.note == "Once Ben introduces you, reply to that message. You won't need Cy's email."
    assert last.text.startswith("Hi Cy, it's [Your name]. Thanks for letting Ben introduce us. I'd")


def test_profiles_load_from_the_vault(write_note, tmp_path):
    write_note("Ana", "closeness: 3\nlast_contact: 2026-01-01", team=["Brenda (3)"])
    (tmp_path / "team.yaml").write_text(
        "You: {also: [Drummer]}\nBrenda: {city: Everett}\n", "utf-8"
    )
    vault = load_vault(tmp_path)
    assert vault.problems == []
    assert vault.profiles[ME].also == ("Drummer",)
    assert vault.profiles["Brenda"].city == "Everett"


@pytest.mark.parametrize(
    ("text", "level", "message"),
    [
        ("Zed: {city: Everett}", "warning", "Zed is not listed under Team"),
        ("You: {shoe: 9}", "warning", "unknown field 'shoe'"),
        ("You: Drummer", "error", "indented"),
        ("You: {", "error", "not valid YAML"),
    ],
)
def test_a_bad_team_file_is_reported_and_nothing_else_breaks(
    write_note, tmp_path, text, level, message
):
    write_note("Ana", "closeness: 3\nlast_contact: 2026-01-01")
    (tmp_path / "team.yaml").write_text(text, "utf-8")
    vault = load_vault(tmp_path)
    assert list(vault.contacts) == ["Ana"]
    (problem,) = vault.problems
    assert problem.level == level and message in problem.message
