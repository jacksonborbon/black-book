"""Save the network as one interactive web page.

The page holds its own data, styles and scripts, so it opens without a server or an
internet connection. Python prepares the data and the account ratings. Routes are worked
out in the browser by page/routes.js, because a visitor can pick any two people.
"""

from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from datetime import date
from importlib.resources import files

from blackbook.graph import CHANCES, FAVOR_COST, WORTH_ASKING, build_graph
from blackbook.leads import Match
from blackbook.notes import CLOSENESS, ME, Contact
from blackbook.risk import Account
from blackbook.team import members


def payload(
    contacts: Mapping[str, Contact],
    accounts: Sequence[Account],
    odds: Mapping[int, float],
    today: date | None = None,
    profiles: Mapping[str, Contact] | None = None,
    leads: Sequence[Match] = (),
) -> dict:
    """Everything the page needs. People are listed once and referred to by position."""
    names = sorted(contacts)
    position = {name: index for index, name in enumerate(names)}
    team = members(contacts)
    graph = build_graph(contacts, odds=odds)
    mates = [(profiles or {}).get(name, Contact(name)) for name in team]
    return {
        "today": str(today or date.today()),
        "team": team,
        "profiles": [
            {
                "name": mate.name,
                "profession": mate.profession,
                "also": list(mate.also),
                "city": mate.city,
                "topics": list(mate.topics),
            }
            for mate in mates
        ],
        "odds": [odds[rating] for rating in range(1, 6)],
        "favorCost": FAVOR_COST,
        "worthAsking": WORTH_ASKING,
        "chances": [list(row) for row in CHANCES],
        "closeness": [CLOSENESS[rating] for rating in range(1, 6)],
        "people": [
            {
                "name": name,
                "role": contact.role,
                "company": contact.company,
                "industry": contact.industry,
                "city": contact.city,
                "profession": contact.profession,
                "also": list(contact.also),
                "projects": list(contact.projects),
                "topics": list(contact.topics),
                "metAt": contact.met_at,
                "knownBy": [contact.rating_from(member) for member in team],
                "lastContact": str(contact.last_contact or ""),
                "email": contact.email,
                "doNotAsk": contact.do_not_ask,
            }
            for name in names
            for contact in [contacts[name]]
        ],
        "links": [
            [position[a], position[b], edge["strength"]]
            for a, b, edge in graph.edges(data=True)
            if ME not in (a, b)
        ],
        "accounts": [
            {
                "company": account.company,
                "level": account.level,
                "good": [position[name] for name in account.good_contacts],
                "holders": [team.index(name) for name in account.holders],
                "quietDays": account.quiet_days,
                "quiet": account.quiet,
                "backup": {
                    "member": team.index(account.backup.people[0]),
                    "target": position[account.backup.target],
                }
                if account.backup
                else None,
            }
            for account in accounts
        ],
        "leads": [
            {
                "name": match.lead.name,
                "company": match.lead.company,
                "found": match.found,
                "member": team.index(match.route.people[0]) if match.route else None,
                "target": position[match.route.target] if match.route else None,
            }
            for match in leads
        ],
    }


def render(
    contacts: Mapping[str, Contact],
    accounts: Sequence[Account],
    odds: Mapping[int, float],
    note: str = "",
    back_to: str = "",
    **extras,
) -> str:
    """Fill in the page. Extras are the optional arguments of payload."""
    back = (
        f'<a id="back" class="back" href="{html.escape(back_to)}" aria-label="Back to website">'
        '<b aria-hidden="true">&larr;</b><span>Back to website</span></a>'
    )
    page = files("blackbook") / "page"
    everything = payload(contacts, accounts, odds, **extras)
    data = json.dumps(everything, ensure_ascii=False, separators=(",", ":"))
    parts = {
        "{{note}}": html.escape(note),
        "{{back}}": back if back_to else "",
        "{{style}}": (page / "style.css").read_text("utf-8"),
        "{{routes}}": (page / "routes.js").read_text("utf-8"),
        "{{talk}}": (page / "talk.js").read_text("utf-8"),
        "{{app}}": (page / "app.js").read_text("utf-8"),
        # A name containing "</script>" must not be able to end the data early.
        "{{data}}": data.replace("<", "\\u003c"),
    }
    # The data goes in last, so nothing inside it can be mistaken for a placeholder.
    text = (page / "index.html").read_text("utf-8")
    for placeholder, value in parts.items():
        text = text.replace(placeholder, value)
    return text
