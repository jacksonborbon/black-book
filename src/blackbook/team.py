"""Work out who on the team is best placed to reach someone."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from blackbook.graph import INTRO_ODDS, WORTH_ASKING, Route, best_routes, build_graph, routes_to_all
from blackbook.notes import ME, Contact


@dataclass(frozen=True)
class Coverage:
    member: str
    knows: int  # people they have met
    reaches: int  # people whose best route from them is worth asking for
    only_link: int  # people nobody else on the team has met
    strongest: str  # the industry where they know the most people


def members(contacts: Mapping[str, Contact]) -> list[str]:
    """You first, then every teammate named in a note."""
    teammates = {name for contact in contacts.values() for name in contact.team}
    return [ME, *sorted(teammates)]


def who_should_ask(
    contacts: Mapping[str, Contact], target: str, odds: Mapping[int, float] = INTRO_ODDS
) -> list[tuple[str, Route | None]]:
    """Each member's best route to one person, strongest first."""
    found = []
    for member in members(contacts):
        routes = best_routes(build_graph(contacts, member, odds), target)
        found.append((member, routes[0] if routes else None))
    return sorted(found, key=lambda pair: -pair[1].score if pair[1] else 1)


def team_routes(
    contacts: Mapping[str, Contact], odds: Mapping[int, float] = INTRO_ODDS
) -> dict[str, dict[str, Route]]:
    """Every member's best route to every person they can reach."""
    return {
        member: routes_to_all(build_graph(contacts, member, odds)) for member in members(contacts)
    }


def coverage(
    contacts: Mapping[str, Contact], odds: Mapping[int, float] = INTRO_ODDS
) -> list[Coverage]:
    """Compare what each member brings to the team."""
    rows = []
    for member, routes in team_routes(contacts, odds).items():
        known = [contact for contact in contacts.values() if contact.rating_from(member)]
        by_industry: dict[str, int] = {}
        for contact in known:
            if contact.industry:
                by_industry[contact.industry] = by_industry.get(contact.industry, 0) + 1
        rows.append(
            Coverage(
                member=member,
                knows=len(known),
                reaches=sum(1 for route in routes.values() if route.score >= WORTH_ASKING),
                only_link=sum(1 for contact in known if len(contact.known_by) == 1),
                strongest=min(by_industry, key=lambda name: (-by_industry[name], name), default=""),
            )
        )
    return rows
