from datetime import date

import pytest

from blackbook.graph import INTRO_ODDS, build_graph
from blackbook.intros import (
    LOG_NAME,
    LogError,
    Step,
    append_log,
    learned_odds,
    load_log,
    recent_asks,
    results,
    steps_of,
)
from blackbook.notes import ME

DAY = date(2026, 6, 1)


def tries(rating, worked, failed):
    return [Step(DAY, "A", "B", rating, True)] * worked + [
        Step(DAY, "A", "B", rating, False)
    ] * failed


def test_without_results_the_estimates_stand():
    assert learned_odds([]) == pytest.approx(INTRO_ODDS)


def test_results_pull_the_odds_toward_what_happened():
    # Ten tries weigh the same as the estimate, so the answer lands halfway between.
    odds = learned_odds(tries(3, worked=10, failed=0))
    assert odds[3] == pytest.approx((1.0 + INTRO_ODDS[3]) / 2)
    assert odds[4] == pytest.approx(INTRO_ODDS[4]), "other ratings should not move"


def test_a_few_tries_barely_matter_and_many_take_over():
    assert learned_odds(tries(5, 0, 1))[5] > 0.80
    assert learned_odds(tries(5, 0, 200))[5] < 0.05


def test_odds_never_reach_zero_or_one():
    assert 0 < learned_odds(tries(1, 0, 1000))[1]
    assert learned_odds(tries(5, 1000, 0))[5] < 1


def test_a_route_that_worked_counts_every_step(people):
    graph = build_graph(people(Ana=(5, {"Ben": 4}), Ben=(0, {"Cy": 3}), Cy=(0, {})))
    steps = steps_of(graph, [ME, "Ana", "Ben", "Cy"], DAY)
    assert [(s.first, s.second, s.rating, s.worked) for s in steps] == [
        (ME, "Ana", 5, True),
        ("Ana", "Ben", 4, True),
        ("Ben", "Cy", 3, True),
    ]


def test_nothing_is_recorded_past_the_person_who_said_no(people):
    graph = build_graph(people(Ana=(5, {"Ben": 4}), Ben=(0, {"Cy": 3}), Cy=(0, {})))
    steps = steps_of(graph, [ME, "Ana", "Ben", "Cy"], DAY, stopped_at="Ben")
    assert [(s.second, s.worked) for s in steps] == [("Ana", True), ("Ben", False)]


def test_impossible_routes_are_refused(people):
    graph = build_graph(people(Ana=(5, {}), Ben=(0, {})))
    with pytest.raises(LogError, match="no note says that Ana knows Ben"):
        steps_of(graph, [ME, "Ana", "Ben"], DAY)
    with pytest.raises(LogError, match="not on that route"):
        steps_of(graph, [ME, "Ana"], DAY, stopped_at="Ben")


def test_the_log_reads_back_what_was_written(tmp_path):
    assert load_log(tmp_path) == []
    first, second = tries(4, 1, 0), [Step(DAY, "Ana, Jr.", 'Ben "B" Gray', 2, False)]
    append_log(tmp_path, first)
    append_log(tmp_path, second)
    assert load_log(tmp_path) == first + second
    assert results(load_log(tmp_path))[2] == (1, 0)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("when,who\n", "should start with"),
        ("date,asked,about,rating,worked\n2026-01-01,A,B,9,yes\n", "line 2"),
        ("date,asked,about,rating,worked\n2026-01-01,A,B,3,maybe\n", "line 2"),
        ("date,asked,about,rating,worked\nlast week,A,B,3,yes\n", "line 2"),
        ("date,asked,about,rating,worked\n2026-01-01,A,B\n", "line 2"),
    ],
)
def test_a_damaged_log_says_where(tmp_path, text, message):
    (tmp_path / LOG_NAME).write_text(text, encoding="utf-8")
    with pytest.raises(LogError, match=message):
        load_log(tmp_path)


def test_recent_asks_counts_one_person_within_the_window():
    log = [
        Step(date(2026, 5, 1), ME, "Ana", 4, True),
        Step(date(2026, 5, 20), ME, "Ana", 4, False),
        Step(date(2025, 1, 1), ME, "Ana", 4, True),  # too long ago
        Step(date(2026, 5, 20), "Brenda", "Ana", 4, True),  # someone else asked
        Step(date(2026, 5, 1), "Ana", "Ben", 4, True),  # Ana did the asking
    ]
    assert recent_asks(log, ME, DAY) == {"Ana": 2}
