"""Keep a log of introductions and learn from it.

Route scores start from estimates. Every time you ask for an introduction, the log
records which steps worked, and the estimates move toward what really happened.

The log is a CSV file named intros.csv in the vault, with one row per step.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import networkx as nx

from blackbook.graph import INTRO_ODDS

LOG_NAME = "intros.csv"
COLUMNS = ("date", "asked", "about", "rating", "worked")

# An estimate counts as much as this many real results. Two or three lucky asks barely
# move a score. After a few dozen, the results matter more than the estimate.
ESTIMATE_WEIGHT = 10


class LogError(Exception):
    """An introduction log that cannot be read or added to."""


@dataclass(frozen=True)
class Step:
    """One person asking another. On a route from You to Ana to Ben, there are two."""

    day: date
    first: str
    second: str
    rating: int
    worked: bool


def load_log(folder: Path | str) -> list[Step]:
    path = Path(folder) / LOG_NAME
    if not path.exists():
        return []
    steps = []
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        if tuple(next(reader, ())) != COLUMNS:
            raise LogError(f"{LOG_NAME} should start with: {','.join(COLUMNS)}")
        for row in reader:
            if not row:
                continue
            try:
                day, first, second, rating, worked = row
                step = Step(
                    date.fromisoformat(day),
                    first,
                    second,
                    int(rating),
                    {"yes": True, "no": False}[worked],
                )
                if step.rating not in INTRO_ODDS:
                    raise ValueError(rating)
            except (ValueError, KeyError) as error:
                raise LogError(f"{LOG_NAME} line {reader.line_num} cannot be read") from error
            steps.append(step)
    return steps


def append_log(folder: Path | str, steps: Iterable[Step]) -> None:
    path = Path(folder) / LOG_NAME
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        if new:
            writer.writerow(COLUMNS)
        for step in steps:
            worked = "yes" if step.worked else "no"
            writer.writerow([step.day, step.first, step.second, step.rating, worked])


def steps_of(
    graph: nx.Graph, people: Sequence[str], day: date, stopped_at: str | None = None
) -> list[Step]:
    """Turn an ask into steps. Nothing is recorded past the person who said no,
    because nobody found out whether the rest would have worked."""
    if stopped_at is not None and stopped_at not in people[1:]:
        raise LogError(f"{stopped_at} is not on that route")
    steps = []
    for first, second in pairwise(people):
        if not graph.has_edge(first, second):
            raise LogError(f"no note says that {first} knows {second}")
        worked = second != stopped_at
        steps.append(Step(day, first, second, graph.edges[first, second]["strength"], worked))
        if not worked:
            break
    return steps


def recent_asks(log: Iterable[Step], asker: str, today: date, days: int = 90) -> dict[str, int]:
    """How many times one member of the team asked each person for help lately."""
    counts: dict[str, int] = {}
    for step in log:
        if step.first == asker and today - timedelta(days=days) <= step.day <= today:
            counts[step.second] = counts.get(step.second, 0) + 1
    return counts


def results(log: Iterable[Step]) -> dict[int, tuple[int, int]]:
    """How many steps were tried and how many worked, for each rating."""
    counts = dict.fromkeys(INTRO_ODDS, (0, 0))
    for step in log:
        tried, worked = counts[step.rating]
        counts[step.rating] = (tried + 1, worked + step.worked)
    return counts


def learned_odds(
    log: Iterable[Step], estimates: Mapping[int, float] = INTRO_ODDS
) -> dict[int, float]:
    """Blend the estimates with real results. With no results, the estimates stand."""
    return {
        rating: (worked + ESTIMATE_WEIGHT * estimates[rating]) / (tried + ESTIMATE_WEIGHT)
        for rating, (tried, worked) in results(log).items()
    }
