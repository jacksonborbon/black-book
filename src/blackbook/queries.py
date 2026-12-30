"""Questions to ask the vault that do not need a route."""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from blackbook.notes import Contact

FILTERS = ("does", "company", "role", "industry", "city", "skill", "topic", "project")
_MANY_VALUES = {
    "does": "categories",
    "skill": "skills",
    "topic": "topics",
    "project": "projects",
}


class LookupFailed(Exception):
    """A name that matches nobody, or more than one person."""


def find_name(contacts: Iterable[str], text: str) -> str:
    """Match what someone typed to one contact. Part of a name is enough if it is unique."""
    names = list(contacts)
    wanted = " ".join(text.split()).casefold()
    if not wanted:
        raise LookupFailed("no name given")

    for name in names:
        if name.casefold() == wanted:
            return name

    partial = sorted(name for name in names if wanted in name.casefold())
    if len(partial) == 1:
        return partial[0]
    if partial:
        shown = ", ".join(partial[:5])
        more = f" and {len(partial) - 5} more" if len(partial) > 5 else ""
        raise LookupFailed(f"{text!r} matches {len(partial)} people: {shown}{more}")

    close = difflib.get_close_matches(text, names, n=3)
    hint = f" Did you mean {' or '.join(close)}?" if close else ""
    raise LookupFailed(f"no contact named {text!r}.{hint}")


def matches(contact: Contact, filters: Mapping[str, str]) -> bool:
    """True if the contact passes every filter. Filters ignore case and accept part of a word."""
    for key, wanted in filters.items():
        wanted = wanted.casefold()
        if key in _MANY_VALUES:
            values = getattr(contact, _MANY_VALUES[key])
        else:
            values = (getattr(contact, key),)
        if not any(wanted in value.casefold() for value in values):
            return False
    return True


def search(contacts: Mapping[str, Contact], filters: Mapping[str, str]) -> list[Contact]:
    return sorted((c for c in contacts.values() if matches(c, filters)), key=lambda c: c.name)


def for_a_living(contact: Contact, category: str) -> bool:
    """True if a category is their profession, false if it is something they also do."""
    return category.casefold() in contact.profession.casefold()


@dataclass(frozen=True)
class Shared:
    """Something two people both do."""

    category: str
    first_for_a_living: bool
    second_for_a_living: bool


def shared_categories(first: Contact, second: Contact) -> list[Shared]:
    """What two people both do, whether or not it is anyone's profession."""
    theirs = {name.casefold() for name in second.categories}
    return [
        Shared(
            name,
            name.casefold() == first.profession.casefold(),
            name.casefold() == second.profession.casefold(),
        )
        for name in first.categories
        if name.casefold() in theirs
    ]


def count_categories(contacts: Mapping[str, Contact]) -> list[tuple[str, int, int]]:
    """Every category with how many people do it for a living and how many also do it."""
    labels: dict[str, str] = {}
    counts: dict[str, list[int]] = {}
    for contact in contacts.values():
        for position, name in enumerate(contact.categories):
            key = name.casefold()
            labels.setdefault(key, name)
            professional = position == 0 and bool(contact.profession)
            counts.setdefault(key, [0, 0])[0 if professional else 1] += 1
    rows = [(labels[key], work, also) for key, (work, also) in counts.items()]
    return sorted(rows, key=lambda row: (-(row[1] + row[2]), row[0]))


def going_stale(
    contacts: Mapping[str, Contact], today: date, days: int, min_closeness: int
) -> list[tuple[Contact, int | None]]:
    """Good relationships that have gone quiet, closest first, then longest silence.

    The number is days since last contact, or None if no contact was ever logged.
    """
    quiet = []
    for contact in contacts.values():
        if contact.closeness < min_closeness:
            continue
        silence = (today - contact.last_contact).days if contact.last_contact else None
        if silence is None or silence > days:
            quiet.append((contact, silence))
    return sorted(
        quiet,
        key=lambda pair: (
            -pair[0].closeness,
            -(pair[1] if pair[1] is not None else float("inf")),
            pair[0].name,
        ),
    )


def in_common(first: Contact, second: Contact) -> dict[str, list[str]]:
    """What two people share, apart from who they know and what they do."""
    shared = {}
    for key in ("industry", "company", "city"):
        value = getattr(first, key)
        if value and value.casefold() == getattr(second, key).casefold():
            shared[key] = [value]
    for key in ("projects", "skills", "topics"):
        theirs = {value.casefold() for value in getattr(second, key)}
        both = [value for value in getattr(first, key) if value.casefold() in theirs]
        if both:
            shared[key] = both
    return shared
