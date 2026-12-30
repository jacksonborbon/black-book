"""Suggest what to bring up when asking for an introduction, and when it happens.

Everything comes from the notes: what two people share, who they both know, what someone
likes to talk about, and how long it has been. page/talk.js says the same things in the
browser, and the tests hold the two together.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import networkx as nx

from blackbook.graph import Route
from blackbook.notes import ME, Contact

MOST = 4  # points per person, so there is something to pick from but nothing to recite
QUIET_DAYS = 180

# Words that name a person, such as "Guitarist", as opposed to a thing, like "Photography".
ROLE_ENDINGS = ("er", "or", "ist", "ian", "yst", "ant", "gent", "dent", "tect", "man")
ROLE_WORDS = ("artist", "chef", "clerk", "coach", "cook", "dj", "mc", "nurse", "pilot")


@dataclass(frozen=True)
class Talk:
    person: str
    asking: bool  # True when asking them for an introduction, False when meeting them
    points: tuple[str, ...]


def talking_points(
    contacts: Mapping[str, Contact],
    profiles: Mapping[str, Contact],
    graph: nx.Graph,
    route: Route,
    today: date,
) -> list[Talk]:
    """What the person asking could say to their first contact, then to the person they want."""
    asker = route.people[0]
    mine = profiles.get(asker, Contact(asker))
    target = contacts[route.target]
    talks = []
    if route.introductions:
        first, following = contacts[route.people[1]], contacts[route.people[2]]
        points = [*_history(asker, first, today), *_common(mine, first), *_link(first, following)]
        talks.append(Talk(first.name, True, tuple(points[:MOST])))
        before = []
    else:
        before = _history(asker, target, today)
    points = [
        *before,
        *_common(mine, target),
        *_mutual(contacts, graph, route),
        *_about(mine, target),
    ]
    talks.append(Talk(target.name, False, tuple(points[:MOST])))
    return talks


def _history(asker: str, contact: Contact, today: date) -> list[str]:
    points = []
    last = contact.last_contact
    if last and (today - last).days > QUIET_DAYS:
        points.append(f"Last talked in {last:%B %Y}, so catch up first.")
    if asker == ME and contact.met_at:
        points.append(f"You met at {contact.met_at}.")
    return points


def _common(one: Contact, two: Contact) -> list[str]:
    a, b = short(one.name, two.name), short(two.name, one.name)
    points = []
    both = shared(one.categories, two.categories)
    roles = [_plural(name) for name in both if is_role(name)]
    things = [lower(name) for name in both if not is_role(name)]
    if roles:
        points.append(f"{a} and {b} are both {join(roles)}.")
    if things:
        points.append(f"{a} and {b} both do {join(things)}.")
    topics = shared(one.topics, two.topics)
    if topics:
        points.append(f"{a} and {b} are both into {join(topics)}.")
    if one.city and one.city.casefold() == two.city.casefold():
        points.append(f"{a} and {b} are both in {two.city}.")
    return points


def _link(first: Contact, following: Contact) -> list[str]:
    """How the person being asked knows the next person along."""
    projects = shared(first.projects, following.projects)
    if projects:
        a, b = short(first.name, following.name), short(following.name, first.name)
        return [f"{a} worked with {b} on {join(projects)}."]
    return _common(first, following)[:1]


def both_know(
    contacts: Mapping[str, Contact], graph: nx.Graph, asker: str, target: str, introducer: str
) -> list[str]:
    """Up to two other people they both know, closest first."""
    names = [
        name
        for name in set(graph[asker]) & set(graph[target]) - {asker, target, introducer}
        if not contacts[name].do_not_ask
    ]
    names.sort(
        key=lambda n: (-graph.edges[asker, n]["strength"], -graph.edges[n, target]["strength"], n)
    )
    return names[:2]


def _mutual(contacts: Mapping[str, Contact], graph: nx.Graph, route: Route) -> list[str]:
    asker, target = route.people[0], route.target
    names = both_know(contacts, graph, asker, target, route.people[-2])
    return [f"{asker} and {short(target, asker)} both know {join(names)}."] if names else []


def _about(mine: Contact, target: Contact) -> list[str]:
    """Something they would enjoy being asked about."""
    name = short(target.name)
    points = []
    topics = _others(mine.topics, target.topics)
    if topics:
        points.append(f"{name} is into {join(topics)}.")
    also = _others(mine.categories, target.also)
    if also and all(map(is_role, also)):
        points.append(f"On the side, {name} is {join([article(word) for word in also])}.")
    elif also:
        points.append(f"On the side: {join([lower(word) for word in also])}.")
    if target.projects:
        points.append(f"{name} worked on {join(target.projects[:2])}.")
    return points


def shared(one: Sequence[str], two: Sequence[str]) -> list[str]:
    theirs = {value.casefold() for value in two}
    return [value for value in one if value.casefold() in theirs]


def _others(mine: Sequence[str], theirs: Sequence[str]) -> list[str]:
    known = {value.casefold() for value in mine}
    return [value for value in theirs if value.casefold() not in known]


def short(name: str, other: str = "") -> str:
    """A first name, unless the other person has the same one."""
    first = name.split()[0]
    return name if other and first == other.split()[0] else first


def join(words: Sequence[str]) -> str:
    if len(words) < 3:
        return " and ".join(words)
    return f"{', '.join(words[:-1])}, and {words[-1]}"


def is_role(text: str) -> bool:
    word = text.split()[-1].lower()
    return word in ROLE_WORDS or word.endswith(ROLE_ENDINGS)


def lower(text: str) -> str:
    """Lower case, apart from initials like CRM."""
    return " ".join(word if word.isupper() else word.lower() for word in text.split())


def _plural(text: str) -> str:
    text = lower(text)
    if text.endswith("man"):
        return f"{text[:-3]}men"
    return f"{text}es" if text.endswith(("s", "x", "ch", "sh")) else f"{text}s"


def article(text: str) -> str:
    text = lower(text)
    return f"{'an' if text[0] in 'aeiou' else 'a'} {text}"
