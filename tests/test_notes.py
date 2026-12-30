from datetime import date

import pytest

from blackbook.notes import Contact, NoteError, load_vault, parse_note, render_note

FULL_NOTE = """---
company: Copperfinch Records
role: Staff Producer
profession: Producer
also: [Guitarist, producer]
industry: Music
city: Everett
skills: [mixing, arranging]
topics: vinyl, chess
projects:
- Ferry Tapes
met_on: 2024-05-02
met_at: Backline Social
closeness: 4
last_contact: 2026-08-30
do_not_ask: true
---

Anything outside the section is ignored, even a [[Stray Link]].

## Connections

- [[Laura Porter]] (5)
* [[Owen Birch|Owen]] (2)
- [[Fern Gray]]

## Team

- Brenda (3)
- Theo

## Notes

- [[Not A Connection]] (5)
"""


def test_reads_every_field():
    contact = parse_note("Amy Price", FULL_NOTE)
    assert contact == Contact(
        name="Amy Price",
        company="Copperfinch Records",
        role="Staff Producer",
        profession="Producer",
        also=("Guitarist",),  # the profession is not counted a second time
        industry="Music",
        city="Everett",
        skills=("mixing", "arranging"),
        topics=("vinyl", "chess"),
        projects=("Ferry Tapes",),
        met_on=date(2024, 5, 2),
        met_at="Backline Social",
        closeness=4,
        do_not_ask=True,
        last_contact=date(2026, 8, 30),
        connections={"Laura Porter": 5, "Owen Birch": 2, "Fern Gray": 2},
        team={"Brenda": 3, "Theo": 2},
    )
    assert contact.categories == ("Producer", "Guitarist")
    assert contact.known_by == {"You": 4, "Brenda": 3, "Theo": 2}


def test_a_rendered_note_reads_back_the_same():
    original = parse_note("Amy Price", FULL_NOTE)
    assert parse_note("Amy Price", render_note(original, "Some remarks.")) == original


def test_special_characters_survive_a_round_trip():
    contact = Contact(name="Zoë O'Neil", company="Oak: Birch & Sons #2", role="yes", city="Québec")
    assert parse_note("Zoë O'Neil", render_note(contact)) == contact


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Just some text", "no front matter"),
        ("---\ncloseness: 3\n", "never closed"),
        ("---\nskills: [a, b\n---\n", "not valid YAML"),
        ("---\nlast_contact: 2026-02-30\n---\n", "not valid YAML"),
        ("---\n- a\n- b\n---\n", "field: value"),
        ("---\ncloseness: 9\n---\n", "0 to 5"),
        ("---\ncloseness: high\n---\n", "0 to 5"),
        ("---\ncloseness: true\n---\n", "0 to 5"),
        ("---\nlast_contact: last week\n---\n", "should be a date"),
        ("---\nskills: {a: 1}\n---\n", "should be a list"),
        ("---\n---\n## Connections\n- Brenda Ruiz\n", "cannot read this line under Connections"),
        ("---\n---\n## Connections\n- [[Brenda Ruiz]] (7)\n", "expected 1 to 5"),
        ("---\n---\n## Connections\n- [[A B]] (1)\n- [[A B]] (2)\n", "listed twice"),
        ("---\n---\n## Connections\n- [[Amy Price]] (1)\n", "connected to themselves"),
        ("---\n---\n## Team\n- [[Brenda]] (2)\n", "cannot read this line under Team"),
        ("---\n---\n## Team\n- You (2)\n", "use closeness"),
        ("---\ndo_not_ask: maybe\n---\n", "true or false"),
    ],
)
def test_bad_notes_say_what_is_wrong(text, message):
    with pytest.raises(NoteError, match=message):
        parse_note("Amy Price", text)


def test_the_owner_name_is_reserved():
    with pytest.raises(NoteError, match="reserved"):
        parse_note("You", "---\n---\n")


def test_a_bad_note_is_skipped_and_the_rest_still_load(write_note):
    write_note("Good One", "closeness: 0")
    vault = load_vault(write_note("Bad One", "closeness: 12"))
    assert list(vault.contacts) == ["Good One"]
    assert [(p.note, p.level) for p in vault.problems] == [("Bad One.md", "error")]


def test_warnings_keep_the_contact(write_note):
    write_note("Ana", "closeness: 0\nphone: 555-0100", ["[[Ben]] (4)", "[[Nobody]] (1)"])
    vault = load_vault(write_note("Ben", "closeness: 3", ["[[Ana]] (2)"]))
    assert set(vault.contacts) == {"Ana", "Ben"}
    assert not vault.errors
    messages = " / ".join(p.message for p in vault.warnings)
    assert len(vault.warnings) == 4
    assert "unknown field 'phone'" in messages
    assert "links to Nobody" in messages
    assert "rates Ben 4/5, but Ben rates them 2/5" in messages
    assert "last_contact is empty" in messages


def test_the_same_name_in_two_folders_is_an_error(write_note):
    folder = write_note("Ana")
    (folder / "clients").mkdir()
    (folder / "clients" / "ana.md").write_text("---\n---\n", encoding="utf-8")
    vault = load_vault(folder)
    assert len(vault.contacts) == 1
    assert "same contact name" in vault.errors[0].message


def test_two_people_can_share_a_name(write_note):
    write_note("Chris Lee (Everett)", links=["[[Ana]] (4)"])
    write_note("Ana", links=["[[Chris Lee (Seattle)]] (2)"])
    vault = load_vault(write_note("Chris Lee (Seattle)"))
    assert not vault.problems
    assert vault.contacts["Ana"].connections == {"Chris Lee (Seattle)": 2}


def test_a_teammate_cannot_also_be_a_contact(write_note):
    write_note("Brenda")
    front = "last_contact: 2026-01-01"
    vault = load_vault(write_note("Ana", front, team=["Brenda (4)"]))
    assert set(vault.contacts) == {"Brenda"}
    assert "listed as a teammate" in vault.errors[0].message


def test_obsidian_settings_and_trash_are_ignored(write_note):
    folder = write_note("Ana")
    (folder / ".trash").mkdir()
    (folder / ".trash" / "Old.md").write_text("not a contact", encoding="utf-8")
    vault = load_vault(folder)
    assert list(vault.contacts) == ["Ana"]
    assert not vault.problems


def test_accents_match_however_they_were_typed(tmp_path):
    # The same name can be stored as one character or as a letter plus an accent.
    (tmp_path / "Zoe\u0308.md").write_text("---\n---\n", encoding="utf-8")
    note = "---\n---\n## Connections\n- [[Zo\u00eb]] (3)\n"
    (tmp_path / "Ana.md").write_text(note, encoding="utf-8")
    vault = load_vault(tmp_path)
    assert not vault.problems
    assert vault.contacts["Ana"].connections == {"Zo\u00eb": 3}


def test_missing_folder():
    with pytest.raises(FileNotFoundError):
        load_vault("no/such/folder")
