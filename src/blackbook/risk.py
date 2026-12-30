"""Find accounts that depend on too few people.

An account is any company where someone on the team has met at least one person. Three
things make an account fragile, and each one found raises its risk:

  1. Only one good contact there. If they leave, so does the relationship.
  2. Only one teammate holds the good contacts. If the teammate leaves, same problem.
  3. Nobody has been in touch for a while.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from blackbook.graph import INTRO_ODDS, Route
from blackbook.notes import ME, Contact
from blackbook.team import team_routes

# A rating of 3 or more counts as a good contact, someone who would take a call.
GOOD_CONTACT = 3
LEVELS = ("Low", "Medium", "High")


@dataclass(frozen=True)
class Account:
    company: str
    people: tuple[str, ...]  # everyone in the vault who works there
    good_contacts: tuple[str, ...]
    holders: tuple[str, ...]  # members of the team who hold those good contacts
    quiet_days: int | None  # None if no contact was ever logged
    quiet: bool  # nobody has been in touch for too long
    reasons: tuple[str, ...]
    level: str
    backup: Route | None  # the easiest new relationship that would lower the risk


def assess(
    contacts: Mapping[str, Contact],
    today: date,
    quiet_after: int = 180,
    odds: Mapping[int, float] = INTRO_ODDS,
) -> list[Account]:
    """Rate every account, riskiest first."""
    companies: dict[str, list[Contact]] = {}
    for contact in contacts.values():
        if contact.company:
            companies.setdefault(contact.company, []).append(contact)

    routes = team_routes(contacts, odds)
    accounts = [
        _rate(company, people, today, quiet_after, routes)
        for company, people in companies.items()
        if any(person.known_by for person in people)
    ]
    order = {level: rank for rank, level in enumerate(reversed(LEVELS))}
    return sorted(accounts, key=lambda a: (order[a.level], -len(a.reasons), a.company))


def _rate(
    company: str,
    people: list[Contact],
    today: date,
    quiet_after: int,
    routes: dict[str, dict[str, Route]],
) -> Account:
    good = [p for p in people if max(p.known_by.values(), default=0) >= GOOD_CONTACT]
    holders = sorted(
        {member for p in good for member, rating in p.known_by.items() if rating >= GOOD_CONTACT}
    )
    dates = [p.last_contact for p in people if p.known_by and p.last_contact]
    quiet_days = (today - max(dates)).days if dates else None

    reasons = []
    if not good:
        reasons.append("no good contact")
    elif len(good) == 1:
        reasons.append(f"only {good[0].name}")
    if len(holders) == 1:
        reasons.append(f"all through {'you' if holders[0] == ME else holders[0]}")
    quiet = quiet_days is None or quiet_days > quiet_after
    if quiet:
        reasons.append(
            "no contact logged" if quiet_days is None else f"quiet for {quiet_days} days"
        )

    # Having no good contact at all is as fragile as an account gets.
    level = "High" if not good else LEVELS[min(len(reasons), 2)]
    candidates = [
        found[p.name]
        for found in routes.values()
        for p in people
        if p not in good and not p.do_not_ask and p.name in found
    ]
    return Account(
        company=company,
        people=tuple(sorted(p.name for p in people)),
        good_contacts=tuple(sorted(p.name for p in good)),
        holders=tuple(holders),
        quiet_days=quiet_days,
        quiet=quiet,
        reasons=tuple(reasons),
        level=level,
        backup=max(candidates, key=lambda route: (route.score, route.target), default=None),
    )
