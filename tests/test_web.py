"""The page finds routes in JavaScript. These tests hold it to the Python answers."""

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

import blackbook
from blackbook.emails import draft_emails
from blackbook.graph import build_graph, fewest_steps, routes_to_all
from blackbook.intros import learned_odds, load_log
from blackbook.notes import load_vault
from blackbook.risk import assess
from blackbook.talk import talking_points
from blackbook.web import payload, render

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "sample_vault"
PAGE = Path(blackbook.__file__).parent / "page"
TODAY = date(2026, 12, 1)
ABOUT = "a new record."

COMPARE = """
const Routes = require(process.argv[1]);
const data = JSON.parse(require("fs").readFileSync(0, "utf8"));
const answer = data.team.map((_, member) => {
  const net = Routes.network(data, { member });
  const best = Routes.best(net);
  const shortest = Routes.shortest(net);
  return data.people.map((_, i) => [best(i)?.score ?? null, shortest(i)?.steps ?? null]);
});
const between = Routes.shortest(Routes.network(data, { person: 0 }));
console.log(JSON.stringify([answer, data.people.map((_, i) => between(i)?.steps ?? null)]));
"""

WORDS = """
const [Routes, Talk] = [require(process.argv[1]), require(process.argv[2])];
const data = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(data.team.map((_, member) => {
  const net = Routes.network(data, { member });
  const best = Routes.best(net);
  return data.people.map((_, i) => {
    const route = best(i);
    if (!route) return null;
    const mine = data.profiles[member];
    return [
      route.people.slice(1).map((n) => data.people[n].name),
      Talk.points(net, route, mine),
      Talk.emails(net, route, mine, process.argv[3]),
    ];
  });
})));
"""
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")


@pytest.fixture(scope="module")
def sample():
    vault = load_vault(SAMPLE)
    contacts = vault.contacts
    odds = learned_odds(load_log(SAMPLE))
    accounts = assess(contacts, TODAY, odds=odds)
    data = payload(contacts, accounts, odds, today=TODAY, profiles=vault.profiles)
    return vault, odds, data


def in_node(script, data, *args):
    command = ["node", "-e", script, *map(str, args)]
    result = subprocess.run(
        command, input=json.dumps(data), capture_output=True, encoding="utf-8", check=True
    )
    return json.loads(result.stdout)


@needs_node
def test_the_browser_finds_the_same_routes_as_python(sample):
    vault, odds, data = sample
    contacts = vault.contacts
    by_member, from_first = in_node(COMPARE, data, PAGE / "routes.js")
    names = [person["name"] for person in data["people"]]

    for member, answers in zip(data["team"], by_member, strict=True):
        graph = build_graph(contacts, member, odds)
        routes = routes_to_all(graph)
        for name, (score, steps) in zip(names, answers, strict=True):
            expected = routes[name].score if name in routes else None
            assert score == pytest.approx(expected), f"{member} to {name}"
            chain = fewest_steps(graph, member, name)
            assert steps == (len(chain) - 1 if chain else None), f"{member} to {name}"

    # Measured between two contacts, with nobody from the team in the way.
    graph = build_graph(contacts, odds=odds)
    graph.remove_node("You")
    for name, steps in zip(names, from_first, strict=True):
        chain = fewest_steps(graph, names[0], name)
        assert steps == (len(chain) - 1 if chain else None), f"{names[0]} to {name}"


@needs_node
@pytest.mark.parametrize("about", [ABOUT, ""])
def test_the_browser_writes_the_same_topics_and_emails_as_python(sample, about):
    vault, odds, data = sample
    answers = in_node(WORDS, data, PAGE / "routes.js", PAGE / "talk.js", about)
    compared = 0
    for member, row in zip(data["team"], answers, strict=True):
        graph = build_graph(vault.contacts, member, odds)
        routes = routes_to_all(graph)
        for person, answer in zip(data["people"], row, strict=True):
            route = routes.get(person["name"])
            if route is None or answer is None or list(route.people[1:]) != answer[0]:
                continue  # two routes can tie, and either one is right
            known = (vault.contacts, vault.profiles, graph, route, TODAY)
            talks = [
                {"person": talk.person, "asking": talk.asking, "points": list(talk.points)}
                for talk in talking_points(*known)
            ]
            assert answer[1] == talks, f"{member} to {person['name']}"
            assert answer[2] == [vars(email) for email in draft_emails(*known, about)]
            compared += 1
    assert compared > 1000


def test_a_name_cannot_break_out_of_the_page(people):
    nasty = "</script><script>alert(1)</script>"
    contacts = people(Ana=(3, {}, {"company": nasty}))
    page = render(contacts, assess(contacts, TODAY), learned_odds([]))
    assert nasty not in page
    assert page.count("</script>") == 4
