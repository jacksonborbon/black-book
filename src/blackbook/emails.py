"""Draft the emails that get you from the first person on a route to the last.

There is one email per step. The first asks someone you know for an introduction, any in
the middle ask the next person along, and the last one goes to whoever you wanted to meet.
Nothing is sent. page/talk.js writes the same drafts in the browser.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import networkx as nx

from blackbook.graph import Route
from blackbook.notes import ME, Contact
from blackbook.talk import QUIET_DAYS, article, both_know, is_role, join, lower, shared, short

ACQUAINTANCE = 2  # at this rating or below, remind them where you met
SIGNATURE = "[Your name]"


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


def draft_emails(
    contacts: Mapping[str, Contact],
    profiles: Mapping[str, Contact],
    graph: nx.Graph,
    route: Route,
    today: date,
    about: str = "",
) -> list[Email]:
    """Every email the route needs, in the order they would go out."""
    asker = route.people[0]
    mine = profiles.get(asker, Contact(asker))
    about = about.strip().rstrip(".")
    target = contacts[route.target]
    emails = []
    for step, name in enumerate(route.people[1:], start=1):
        person = contacts[name]
        if step == 1:
            opening = _catch_up(asker, person, route.strengths[0], today)
        else:
            introducer = short(route.people[step - 1], name)
            mutual = both_know(contacts, graph, asker, name, route.people[step - 1])
            met = graph.has_edge(asker, name)
            how = "put us back in touch" if met else "introduce us"
            opening = f"Thanks for letting {introducer} {how}. "
            opening += _in_common(mine, person, mutual)

        if name == route.target:
            subject = f"{introducer}'s introduction" if step > 1 else "Do you have a few minutes?"
            request = _meet(person, about)
        else:
            following = contacts[route.people[step + 1]]
            subject = f"Introduction to {following.name}?"
            met = graph.has_edge(asker, following.name)
            request = _introduce(person, following, target, about, met)
        paragraphs = [f"Hi {short(name)},", opening.strip(), *request]
        paragraphs.append(f"Thanks,\n{SIGNATURE if asker == ME else asker}")
        emails.append(Email(name, subject, "\n\n".join(filter(None, paragraphs))))
    return emails


def _catch_up(asker: str, person: Contact, rating: int, today: date) -> str:
    if asker == ME and rating <= ACQUAINTANCE and person.met_at:
        return f"We met at {person.met_at}, and I hope you've been doing well."
    if person.last_contact and (today - person.last_contact).days > QUIET_DAYS:
        return "It's been a while, and I hope you've been doing well."
    return "I hope you're doing well."


def _in_common(mine: Contact, person: Contact, mutual: list[str]) -> str:
    """One thing to break the ice with somebody new."""
    both = shared(mine.categories, person.categories)
    if both and is_role(both[0]):
        return f"I hear you're {article(both[0])} too."
    if both:
        return f"I hear you do {lower(both[0])} too."
    topics = shared(mine.topics, person.topics)
    if topics:
        return f"I hear you're into {join(topics)}, and so am I."
    if mutual:
        return f"I think we both know {join(mutual)}."
    if person.topics:
        return f"I hear you're into {join(person.topics)}."
    return ""


def _introduce(
    person: Contact, following: Contact, target: Contact, about: str, met: bool
) -> list[str]:
    projects = shared(person.projects, following.projects)
    how = f" from {join(projects)}" if projects else ""
    who = f"{target.name}{_job(target)}"
    goal = f" about {about}" if about else ""
    favor = f"Would you be open to {'putting us back in touch' if met else 'introducing us'}?"
    if following.name == target.name:
        ask = f"I'm hoping to talk with {who}{goal}. I think you two know each other{how}. {favor}"
    else:
        ask = (
            f"I'm trying to get in touch with {who}{goal}, and I think {following.name} could "
            f"help. I believe you two know each other{how}. {favor}"
        )
    return [ask, "No pressure if it's not a good time. If it is, feel free to forward this along."]


def _meet(person: Contact, about: str) -> list[str]:
    place = f" at {person.company}" if person.company else ""
    goal = f"talk with you about {about}" if about else f"hear more about what you're doing{place}"
    return [f"I'd like to {goal}. Do you have 20 minutes for a call in the next week or two?"]


def _job(contact: Contact) -> str:
    if contact.role and contact.company:
        return f" ({contact.role} at {contact.company})"
    return f" ({contact.role or contact.company})" if contact.role or contact.company else ""
