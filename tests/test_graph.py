import random

import networkx as nx
import pytest

from blackbook.graph import (
    CHANCES,
    FAVOR_COST,
    INTRO_ODDS,
    best_routes,
    build_graph,
    chance,
    connector_scores,
    fewest_steps,
    routes_to_all,
    steps_from,
    without,
)
from blackbook.notes import ME, Contact


def test_stronger_relationships_always_have_better_odds():
    odds = [INTRO_ODDS[strength] for strength in range(1, 6)]
    assert odds == sorted(odds)
    assert all(0 < value < 1 for value in odds)


def test_better_scores_never_earn_fewer_stars():
    stars = [chance(score / 100)[0] for score in range(101)]
    assert stars == sorted(stars)
    assert set(stars) == {1, 2, 3, 4, 5}
    assert [row[0] for row in CHANCES] == sorted((row[0] for row in CHANCES), reverse=True)


def test_score_multiplies_every_step_and_charges_for_introductions(people):
    graph = build_graph(people(Ana=(5, {"Ben": 4}), Ben=(0, {"Cy": 3}), Cy=(0, {})))
    route = best_routes(graph, "Cy")[0]
    assert route.people == (ME, "Ana", "Ben", "Cy")
    assert route.introductions == 2
    assert route.score == pytest.approx(0.90 * 0.75 * 0.55 * FAVOR_COST**2)


def test_strong_introduction_beats_a_weak_direct_contact(people):
    graph = build_graph(people(Ana=(5, {"Ben": 5}), Ben=(1, {})))
    assert best_routes(graph, "Ben")[0].people == (ME, "Ana", "Ben")


def test_good_direct_contact_beats_an_introduction(people):
    graph = build_graph(people(Ana=(5, {"Ben": 5}), Ben=(4, {})))
    assert best_routes(graph, "Ben")[0].people == (ME, "Ben")


def test_a_link_in_either_note_works_both_ways(people):
    graph = build_graph(people(Ana=(3, {}), Ben=(0, {"Ana": 4})))
    assert best_routes(graph, "Ben")[0].strengths == (3, 4)


def test_the_lower_rating_wins_when_notes_disagree(people):
    for first, second in ((5, 2), (2, 5)):
        graph = build_graph(people(Ana=(1, {"Ben": first}), Ben=(0, {"Ana": second})))
        assert graph.edges["Ana", "Ben"]["strength"] == 2


def test_no_route(people):
    graph = build_graph(people(Ana=(3, {}), Ben=(0, {"Cy": 5}), Cy=(0, {})))
    assert best_routes(graph, "Ben") == []
    assert set(routes_to_all(graph)) == {"Ana"}
    assert fewest_steps(graph, ME, "Ben") == []


def test_links_to_people_without_notes_are_left_out(people):
    graph = build_graph(people(Ana=(3, {"Ghost": 5})))
    assert set(graph) == {ME, "Ana"}


def test_avoiding_someone_finds_the_next_best_route(people):
    contacts = people(Ana=(5, {"Cy": 5}), Ben=(3, {"Cy": 3}), Cy=(0, {}))
    graph = build_graph(contacts)
    assert best_routes(graph, "Cy")[0].people == (ME, "Ana", "Cy")
    assert best_routes(without(graph, ["Ana"]), "Cy")[0].people == (ME, "Ben", "Cy")
    assert "Ana" in graph, "the original network should not change"


def test_routes_never_go_through_someone_marked_do_not_ask(people):
    contacts = people(
        Ana=(5, {"Cy": 5}, {"do_not_ask": True}),
        Ben=(3, {"Cy": 3}),
        Cy=(0, {"Dee": 5}),
        Dee=(0, {}),
    )
    graph = build_graph(contacts)
    assert best_routes(graph, "Cy")[0].people == (ME, "Ben", "Cy")
    assert routes_to_all(graph)["Dee"].people == (ME, "Ben", "Cy", "Dee")
    # They can still be the person you want to reach.
    assert best_routes(graph, "Ana")[0].people == (ME, "Ana")
    assert routes_to_all(graph)["Ana"].people == (ME, "Ana")


def test_someone_reachable_only_through_an_off_limits_person_has_no_route(people):
    graph = build_graph(people(Ana=(5, {"Ben": 5}, {"do_not_ask": True}), Ben=(0, {})))
    assert best_routes(graph, "Ben") == []
    assert "Ben" not in routes_to_all(graph)


def test_routes_can_start_from_a_teammate(people):
    contacts = people(Ana=(1, {"Ben": 5}, {"team": {"Brenda": 5}}), Ben=(0, {}), Cy=(5, {"Ben": 1}))
    assert best_routes(build_graph(contacts, "Brenda"), "Ben")[0].people == ("Brenda", "Ana", "Ben")
    assert "Cy" not in build_graph(contacts, "Brenda")["Brenda"], "Brenda has not met Cy"


def test_fewest_steps_ignores_strength_except_to_break_ties(people):
    contacts = people(
        A=(0, {"B": 5, "E": 1, "F": 4}),
        B=(0, {"C": 5}),
        C=(0, {"D": 5}),
        D=(0, {"E": 1, "F": 4}),
        E=(0, {}),
        F=(0, {}),
    )
    graph = build_graph(contacts)
    assert fewest_steps(graph, "A", "D") == ["A", "F", "D"]
    assert steps_from(graph, "A") == {"A": 0, "B": 1, "E": 1, "F": 1, "C": 2, "D": 2}


def test_best_routes_match_a_brute_force_search():
    """Score every possible route in small random networks and compare."""
    rng = random.Random(1)
    checked = 0
    for _ in range(40):
        names = list("ABCDEFG")
        contacts = {}
        for i, name in enumerate(names):
            links = {other: rng.randint(1, 5) for other in names[:i] if rng.random() < 0.45}
            contacts[name] = Contact(
                name=name,
                closeness=rng.choice((0, 0, 1, 2, 3, 4, 5)),
                do_not_ask=rng.random() < 0.1,
                connections=links,
            )
        graph = build_graph(contacts)

        for target in names:
            scores = []
            for path in nx.all_simple_paths(graph, ME, target):
                if any(contacts[name].do_not_ask for name in path[1:-1]):
                    continue
                score = FAVOR_COST ** (len(path) - 2)
                for a, b in zip(path, path[1:], strict=False):
                    score *= INTRO_ODDS[graph.edges[a, b]["strength"]]
                scores.append(score)
            scores.sort(reverse=True)

            found = [route.score for route in best_routes(graph, target, limit=3)]
            assert found == pytest.approx(scores[:3])
            if found:
                assert routes_to_all(graph)[target].score == pytest.approx(scores[0])
                checked += 1
            else:
                assert target not in routes_to_all(graph)
    assert checked > 100


def test_the_person_bridging_two_groups_ranks_first(people):
    contacts = people(
        A=(0, {"B": 4, "Bridge": 4}),
        B=(0, {"Bridge": 4}),
        Bridge=(0, {"C": 4, "D": 4}),
        C=(0, {"D": 4}),
        D=(5, {}),
    )
    scores = connector_scores(build_graph(contacts))
    assert max(scores, key=scores.get) == "Bridge"
    assert ME not in scores
