"""Turn contacts into a network and find the best way to reach someone.

People are nodes and relationships are edges. Each relationship is rated 1 to 5, and
each rating maps to a rough chance that asking for help works. A route is only as good
as all of its steps together, so its score is those chances multiplied. One strong
friend of a strong friend can beat a direct contact who barely remembers you.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import islice, pairwise

import networkx as nx

from blackbook.notes import ME, Contact

# Starting estimates. Logged introductions replace them over time (see intros.py).
INTRO_ODDS = {1: 0.15, 2: 0.35, 3: 0.55, 4: 0.75, 5: 0.90}

# Every introduction uses up a favor, so each one marks the score down. This is a cost,
# not a chance. Without it, long chains of close friends look better than they are.
FAVOR_COST = 0.8

# Routes below this chance exist on paper, but nobody would ask for them.
WORTH_ASKING = 0.10

# Scores are rough, so people see stars and a few words instead of decimals. Each row is
# the lowest score that earns those stars.
CHANCES = (
    (0.65, 5, "very likely"),
    (0.45, 4, "good chance"),
    (0.25, 3, "worth a try"),
    (WORTH_ASKING, 2, "long shot"),
    (0.00, 1, "unlikely"),
)


@dataclass(frozen=True)
class Route:
    people: tuple[str, ...]  # from the person asking to the person they want to reach
    strengths: tuple[int, ...]  # one rating per step, so one shorter than people
    score: float

    @property
    def target(self) -> str:
        return self.people[-1]

    @property
    def introductions(self) -> int:
        """How many favors the route needs. Zero means they already know each other."""
        return len(self.strengths) - 1


def chance(score: float) -> tuple[int, str]:
    """Turn a score into one to five stars and what they mean."""
    return next((stars, words) for lowest, stars, words in CHANCES if score >= lowest)


def build_graph(
    contacts: Mapping[str, Contact], start: str = ME, odds: Mapping[int, float] = INTRO_ODDS
) -> nx.Graph:
    """Build the network as one member of the team sees it. Routes begin at start."""
    off_limits = frozenset(name for name, contact in contacts.items() if contact.do_not_ask)
    graph = nx.Graph(start=start, odds=dict(odds), off_limits=off_limits)
    graph.add_node(start)
    graph.add_nodes_from(contacts)
    for contact in contacts.values():
        rating = contact.rating_from(start)
        if rating:
            _connect(graph, start, contact.name, rating)
        for other, strength in contact.connections.items():
            if other in contacts:
                _connect(graph, contact.name, other, strength)
    return graph


def _connect(graph: nx.Graph, a: str, b: str, strength: int) -> None:
    """Add a relationship. If two notes disagree about it, trust the lower rating."""
    if graph.has_edge(a, b):
        strength = min(strength, graph.edges[a, b]["strength"])
    value = graph.graph["odds"][strength]
    if a != graph.graph["start"]:
        value *= FAVOR_COST
    # Dijkstra adds distances and looks for the smallest total. Scores multiply and
    # bigger is better. The negative log turns one problem into the other, because
    # log(x * y) = log(x) + log(y).
    graph.add_edge(a, b, strength=strength, value=value, distance=-math.log(value))


def _route(graph: nx.Graph, people: Iterable[str]) -> Route:
    people = tuple(people)
    steps = [graph.edges[a, b] for a, b in pairwise(people)]
    return Route(
        people,
        tuple(step["strength"] for step in steps),
        math.prod(step["value"] for step in steps),
    )


def without(graph: nx.Graph, names: Iterable[str]) -> nx.Graph:
    """Copy the network with some people removed, to route around them."""
    smaller = graph.copy()
    smaller.remove_nodes_from(names)
    return smaller


def best_routes(graph: nx.Graph, target: str, limit: int = 1) -> list[Route]:
    """The highest scoring routes to one person, best first. Empty if there are none."""
    start = graph.graph["start"]
    graph = without(graph, graph.graph["off_limits"] - {target})
    if not nx.has_path(graph, start, target):
        return []
    paths = nx.shortest_simple_paths(graph, start, target, weight="distance")
    return [_route(graph, path) for path in islice(paths, limit)]


def routes_to_all(graph: nx.Graph) -> dict[str, Route]:
    """The best route to every person who can be reached at all."""
    start = graph.graph["start"]
    off_limits = graph.graph["off_limits"]
    askable = without(graph, off_limits)
    paths = nx.single_source_dijkstra_path(askable, start, weight="distance")
    routes = {name: _route(graph, path) for name, path in paths.items() if name != start}
    # People who are off limits can only be the end of a route, so they are added last.
    for name in off_limits:
        found = best_routes(graph, name)
        if found:
            routes[name] = found[0]
    return routes


def fewest_steps(graph: nx.Graph, first: str, second: str) -> list[str]:
    """The shortest chain between any two people, or an empty list if there is none.

    When several chains are equally short, the one with stronger relationships wins.
    """

    def cost(a: str, b: str, edge: dict) -> float:
        return 1000 + edge["distance"]  # one more step always costs more than a weak link

    if not nx.has_path(graph, first, second):
        return []
    return nx.dijkstra_path(graph, first, second, weight=cost)


def steps_from(graph: nx.Graph, name: str) -> dict[str, int]:
    """How many steps away everyone is from one person. Someone they know is 1 step."""
    return dict(nx.single_source_shortest_path_length(graph, name))


def connector_scores(graph: nx.Graph) -> dict[str, float]:
    """How often each person sits on the best route between two other people.

    This is betweenness centrality. You are left out first, so the result shows who
    holds the network together without you.
    """
    others = without(graph, [graph.graph["start"]])
    return nx.betweenness_centrality(others, weight="distance")
