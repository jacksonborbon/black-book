"""Run a list of leads past the network, and put the ones with a way in first.

A lead list is a CSV with a name column, a company column, or both, which is what most
CRMs and spreadsheets export. A lead does not need a note. If the team can reach someone
at their company, that person is the place to start.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from blackbook.graph import INTRO_ODDS, Route
from blackbook.notes import Contact, clean_name
from blackbook.team import team_routes

NAME_COLUMNS = ("name", "full name", "contact", "contact name", "lead", "lead name")
COMPANY_COLUMNS = ("company", "company name", "organization", "account", "account name")


class LeadError(Exception):
    """A lead list that cannot be read."""


@dataclass(frozen=True)
class Lead:
    name: str = ""
    company: str = ""

    @property
    def label(self) -> str:
        return ", ".join(part for part in (self.name, self.company) if part)


@dataclass(frozen=True)
class Match:
    lead: Lead
    route: Route | None  # the team's best way in, if there is one
    found: bool  # True if the route leads to the lead, False if to someone at their company

    @property
    def score(self) -> float:
        return self.route.score if self.route else 0.0


def load_leads(path: Path | str) -> list[Lead]:
    """Read a CSV of leads. Empty rows and repeats are left out."""
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
    except UnicodeDecodeError as error:
        raise LeadError(f"{path} is not UTF-8 text. Export it as a UTF-8 CSV") from error
    except csv.Error as error:
        raise LeadError(f"{path} is not a CSV file ({error})") from error

    header = [" ".join(cell.split()).casefold() for cell in rows[0]] if rows else []
    names = [header.index(column) for column in NAME_COLUMNS if column in header][:1]
    if not names and {"first name", "last name"} <= set(header):
        names = [header.index("first name"), header.index("last name")]
    companies = [header.index(column) for column in COMPANY_COLUMNS if column in header][:1]
    if not names and not companies:
        raise LeadError(f"{path} needs a column called name or company")

    def read(row: list[str], columns: list[int]) -> str:
        return clean_name(" ".join(row[i] for i in columns if i < len(row)))

    found = (Lead(read(row, names), read(row, companies)) for row in rows[1:])
    return list(dict.fromkeys(lead for lead in found if lead.label))


def rank_leads(
    contacts: Mapping[str, Contact],
    leads: Iterable[Lead],
    odds: Mapping[int, float] = INTRO_ODDS,
) -> list[Match]:
    """The best way in to each lead from anyone on the team, strongest first."""
    by_name = {name.casefold(): contact for name, contact in contacts.items()}
    by_company: dict[str, list[str]] = {}
    for contact in contacts.values():
        by_company.setdefault(contact.company.casefold(), []).append(contact.name)
    by_member = team_routes(contacts, odds)

    def best(targets: Iterable[str]) -> Route | None:
        routes = [
            routes[name] for name in targets for routes in by_member.values() if name in routes
        ]
        return min(routes, key=lambda r: (-r.score, r.introductions, r.target), default=None)

    matches = []
    for lead in leads:
        contact = by_name.get(lead.name.casefold()) if lead.name else None
        # The same name at another company could easily be someone else.
        if contact and lead.company and contact.company:
            contact = contact if contact.company.casefold() == lead.company.casefold() else None
        route = best([contact.name]) if contact else None
        if route or not lead.company:
            matches.append(Match(lead, route, found=route is not None))
        else:
            route = best(by_company.get(lead.company.casefold(), []))
            matches.append(Match(lead, route, found=False))
    return sorted(matches, key=lambda match: (-match.score, match.lead.label.casefold()))
