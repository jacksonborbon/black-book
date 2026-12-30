"""Read contact notes from a folder of Markdown files.

Each contact is one file, and the file name is the contact's name. Details sit in
YAML front matter. Who they know sits in a "Connections" section as [[wiki links]],
so the same folder also works as an Obsidian vault.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

# Used when a connection is listed without a strength, e.g. "- [[Brenda Ruiz]]".
DEFAULT_STRENGTH = 2

# What each rating means.
CLOSENESS = {
    1: "barely know each other",
    2: "acquaintances",
    3: "friendly",
    4: "close",
    5: "very close",
}

# The name used for the owner of the vault, so no contact can use it.
ME = "You"

TEXT_FIELDS = ("company", "role", "profession", "industry", "city", "email", "met_at")
LIST_FIELDS = ("also", "skills", "topics", "projects")
DATE_FIELDS = ("met_on", "last_contact")
KNOWN_FIELDS = {*TEXT_FIELDS, *LIST_FIELDS, *DATE_FIELDS, "closeness", "do_not_ask"}
# Teammates have no contact notes. This optional file in the vault says a little about each
# of them (and you), so the program can spot what they have in common with someone.
TEAM_FILE = "team.yaml"
PROFILE_FIELDS = ("profession", "also", "city", "topics")
# The order fields are written in when the program creates a note.
NOTE_ORDER = (
    "company",
    "role",
    "profession",
    "also",
    "industry",
    "city",
    "email",
    "skills",
    "topics",
    "projects",
    "met_on",
    "met_at",
)

HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")
# Matches "- [[Name]]", "- [[Name]] (4)" and "- [[Name|nickname]] (4)".
CONNECTION = re.compile(r"^[-*]\s+\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]\s*(?:\((\d+)\))?$")
# Matches "- Brenda (4)". Teammates have no notes of their own, so they are not links.
TEAMMATE = re.compile(r"^[-*]\s+([^\[\]()]+?)\s*(?:\((\d+)\))?$")


class NoteError(Exception):
    """A note that cannot be read as a contact."""


@dataclass(frozen=True)
class Contact:
    name: str
    company: str = ""
    role: str = ""  # job title, such as "Mixing Engineer"
    profession: str = ""  # what they do for a living, such as "Audio Engineer"
    also: tuple[str, ...] = ()  # what else they do, such as "Guitarist"
    industry: str = ""
    city: str = ""
    email: str = ""
    met_at: str = ""
    met_on: date | None = None
    last_contact: date | None = None
    # 1 (barely know them) to 5 (would do me a favor). 0 means we have never met.
    closeness: int = 0
    # True keeps routes from going through them. They can still be the person you want.
    do_not_ask: bool = False
    skills: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    projects: tuple[str, ...] = ()
    connections: dict[str, int] = field(default_factory=dict)
    team: dict[str, int] = field(default_factory=dict)  # teammates who know them, and how well
    unknown_fields: tuple[str, ...] = ()

    @property
    def categories(self) -> tuple[str, ...]:
        """Everything they do, profession first."""
        return tuple(name for name in (self.profession, *self.also) if name)

    @property
    def known_by(self) -> dict[str, int]:
        """Everyone on the team who has met them, including you."""
        return ({ME: self.closeness} if self.closeness else {}) | self.team

    def rating_from(self, member: str) -> int:
        return self.known_by.get(member, 0)


@dataclass(frozen=True)
class Problem:
    note: str
    level: str  # "error" means the note was skipped, "warning" means it was kept
    message: str


@dataclass
class Vault:
    contacts: dict[str, Contact]
    problems: list[Problem]
    profiles: dict[str, Contact] = field(default_factory=dict)  # you and your teammates

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "error"]

    @property
    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "warning"]


def clean_name(text: str) -> str:
    """Tidy a name so accented letters match no matter which system typed them."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def split_note(text: str) -> tuple[dict, str]:
    """Separate the YAML front matter from the body of a note."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        raise NoteError("no front matter at the top of the note")
    end = next((i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
    if end is None:
        raise NoteError("front matter is never closed with ---")

    try:
        data = yaml.safe_load("\n".join(lines[1:end])) or {}
    except (yaml.YAMLError, ValueError) as error:
        raise NoteError(f"front matter is not valid YAML ({_first_line(error)})") from error
    if not isinstance(data, dict):
        raise NoteError("front matter should be a list of 'field: value' lines")
    return data, "\n".join(lines[end + 1 :])


def parse_ratings(body: str, section: str, pattern: re.Pattern) -> dict[str, int]:
    """Read a list of names and ratings from one section of a note."""
    ratings: dict[str, int] = {}
    in_section = False
    for raw in body.splitlines():
        line = raw.strip()
        heading = HEADING.match(line)
        if heading:
            in_section = heading.group(1).lower() == section.lower()
            continue
        if not in_section or not line:
            continue

        match = pattern.match(line)
        if not match:
            raise NoteError(f"cannot read this line under {section}: {line!r}")
        name = clean_name(match.group(1))
        rating = int(match.group(2)) if match.group(2) else DEFAULT_STRENGTH
        if not 1 <= rating <= 5:
            raise NoteError(f"{name} is rated {rating} under {section}, expected 1 to 5")
        if name in ratings:
            raise NoteError(f"{name} is listed twice under {section}")
        ratings[name] = rating
    return ratings


def parse_note(name: str, text: str) -> Contact:
    """Turn the text of one note into a Contact."""
    name = clean_name(name)
    if name == ME:
        raise NoteError(f'"{ME}" is reserved for the owner of the vault')
    data, body = split_note(text)
    values = _details(data)

    for key in DATE_FIELDS:
        value = data.get(key)
        if isinstance(value, datetime):
            value = value.date()
        if value is not None and not isinstance(value, date):
            raise NoteError(f"{key} should be a date like 2026-03-14, found {value!r}")
        values[key] = value

    closeness = data.get("closeness")
    closeness = 0 if closeness is None else closeness
    if type(closeness) is not int or not 0 <= closeness <= 5:
        raise NoteError(f"closeness should be a whole number from 0 to 5, found {closeness!r}")

    do_not_ask = data.get("do_not_ask") or False
    if not isinstance(do_not_ask, bool):
        raise NoteError(f"do_not_ask should be true or false, found {do_not_ask!r}")

    connections = parse_ratings(body, "Connections", CONNECTION)
    if name in connections:
        raise NoteError("contact is connected to themselves")
    team = parse_ratings(body, "Team", TEAMMATE)
    if ME in team:
        raise NoteError(f'use closeness for how well you know them, not "{ME}" under Team')
    return Contact(
        name=name,
        closeness=closeness,
        do_not_ask=do_not_ask,
        connections=connections,
        team=team,
        unknown_fields=tuple(str(key) for key in data if key not in KNOWN_FIELDS),
        **values,
    )


def _details(data: Mapping) -> dict:
    """The plain text and list fields of a note."""
    values: dict = {}
    for key in TEXT_FIELDS:
        values[key] = "" if data.get(key) is None else str(data[key]).strip()

    for key in LIST_FIELDS:
        value = data.get(key) or []
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, list):
            raise NoteError(f"{key} should be a list")
        values[key] = tuple(str(item).strip() for item in value if str(item).strip())
    # Listing the profession again under "also" would count the person twice.
    values["also"] = tuple(
        item for item in values["also"] if item.casefold() != values["profession"].casefold()
    )
    return values


def load_vault(folder: Path | str) -> Vault:
    """Load every note in a folder. Bad notes are reported and skipped, never guessed at."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"no such folder: {folder}")

    contacts: dict[str, Contact] = {}
    problems: list[Problem] = []
    seen: dict[str, str] = {}

    for path in sorted(folder.rglob("*.md")):
        relative = path.relative_to(folder)
        if any(part.startswith(".") for part in relative.parts):
            continue  # Obsidian keeps settings and deleted notes in hidden folders
        try:
            contact = parse_note(path.stem, path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            problems.append(Problem(str(relative), "error", "file is not UTF-8 text"))
            continue
        except NoteError as error:
            problems.append(Problem(str(relative), "error", str(error)))
            continue

        key = contact.name.casefold()
        if key in seen:
            message = f"same contact name as {seen[key]}"
            problems.append(Problem(str(relative), "error", message))
            continue
        seen[key] = str(relative)
        contacts[contact.name] = contact
        for key in contact.unknown_fields:
            message = f"unknown field {key!r} is ignored"
            problems.append(Problem(str(relative), "warning", message))

    # A teammate and a contact with one name would look like the same person in a route.
    for name, contact in list(contacts.items()):
        clash = next((mate for mate in contact.team if mate.casefold() in seen), None)
        if clash:
            message = f"{clash} is listed as a teammate but also has a contact note"
            problems.append(Problem(f"{name}.md", "error", message))
            del contacts[name]

    problems.extend(_check_links(contacts))
    try:
        profiles = _load_profiles(folder / TEAM_FILE)
    except NoteError as error:
        problems.append(Problem(TEAM_FILE, "error", str(error)))
        profiles = {}
    team = {ME, *(mate for contact in contacts.values() for mate in contact.team)}
    for name, profile in profiles.items():
        if name not in team:
            message = f"{name} is not listed under Team in any note"
            problems.append(Problem(TEAM_FILE, "warning", message))
        for key in profile.unknown_fields:
            message = f"unknown field {key!r} for {name} is ignored"
            problems.append(Problem(TEAM_FILE, "warning", message))
    return Vault(contacts, problems, profiles)


def _load_profiles(path: Path) -> dict[str, Contact]:
    """Read what you and your teammates do and like. The file is optional."""
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except UnicodeDecodeError as error:
        raise NoteError("file is not UTF-8 text") from error
    except (yaml.YAMLError, ValueError) as error:
        raise NoteError(f"not valid YAML ({_first_line(error)})") from error
    if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
        raise NoteError("each name should be followed by indented 'field: value' lines")

    profiles = {}
    for key, fields in data.items():
        name = clean_name(str(key))
        known = _details({field: fields.get(field) for field in PROFILE_FIELDS})
        unknown = tuple(str(field) for field in fields if field not in PROFILE_FIELDS)
        profiles[name] = Contact(name=name, unknown_fields=unknown, **known)
    return profiles


def _check_links(contacts: dict[str, Contact]) -> list[Problem]:
    """Look for links that go nowhere and pairs of notes that disagree."""
    problems = []
    for contact in contacts.values():
        note = f"{contact.name}.md"
        for other, strength in contact.connections.items():
            if other not in contacts:
                problems.append(Problem(note, "warning", f"links to {other}, who has no note"))
                continue
            theirs = contacts[other].connections.get(contact.name)
            if theirs is not None and theirs != strength and contact.name < other:
                message = f"rates {other} {strength}/5, but {other} rates them {theirs}/5"
                problems.append(Problem(note, "warning", message))
        if contact.known_by and contact.last_contact is None:
            message = "someone knows them, but last_contact is empty"
            problems.append(Problem(note, "warning", message))
    return problems


def _first_line(error: Exception) -> str:
    return str(getattr(error, "problem", None) or error).splitlines()[0]


def render_note(contact: Contact, remarks: str = "") -> str:
    """Write a Contact back out as the text of a note. Empty fields are left out."""
    data: dict = {}
    for key in NOTE_ORDER:
        value = getattr(contact, key)
        if value:
            data[key] = list(value) if isinstance(value, tuple) else value
    data["closeness"] = contact.closeness
    if contact.last_contact:
        data["last_contact"] = contact.last_contact
    if contact.do_not_ask:
        data["do_not_ask"] = True

    front = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000)
    parts = [f"---\n{front}---\n", "## Connections\n"]
    if contact.connections:
        lines = [f"- [[{name}]] ({n})" for name, n in sorted(contact.connections.items())]
        parts.append("\n".join(lines) + "\n")
    if contact.team:
        lines = [f"- {name} ({n})" for name, n in sorted(contact.team.items())]
        parts.append("## Team\n\n" + "\n".join(lines) + "\n")
    if remarks:
        parts.append(f"## Notes\n\n{remarks}\n")
    return "\n".join(parts)
