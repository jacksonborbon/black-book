"""The blackbook command."""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import networkx as nx

from blackbook import __version__, web
from blackbook.emails import draft_emails
from blackbook.graph import (
    INTRO_ODDS,
    WORTH_ASKING,
    Route,
    best_routes,
    build_graph,
    chance,
    connector_scores,
    fewest_steps,
    routes_to_all,
    steps_from,
    without,
)
from blackbook.intros import (
    LogError,
    append_log,
    learned_odds,
    load_log,
    recent_asks,
    results,
    steps_of,
)
from blackbook.leads import LeadError, load_leads, rank_leads
from blackbook.notes import (
    CLOSENESS,
    ME,
    Contact,
    NoteError,
    Vault,
    clean_name,
    load_vault,
    parse_note,
    render_note,
)
from blackbook.queries import (
    FILTERS,
    LookupFailed,
    count_categories,
    find_name,
    for_a_living,
    going_stale,
    in_common,
    search,
    shared_categories,
)
from blackbook.risk import LEVELS, assess
from blackbook.talk import talking_points
from blackbook.team import coverage, members, who_should_ask

DEFAULT_VAULT = "sample_vault"
# Asking the same person this many times in 90 days is worth a second thought.
OFTEN = 3
SORTS = ("name", "profession", "company", "industry", "city", "closeness", "steps")


class CommandError(Exception):
    """A command that was asked to do something it cannot."""


# Output helpers


def table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """Line up columns. Numbers go to the right, everything else to the left."""
    text = [[str(cell) for cell in row] for row in rows]
    widths = [max(len(row[i]) for row in [list(headers), *text]) for i in range(len(headers))]
    numeric = [
        all(isinstance(row[i], int) or row[i] == "-" for row in rows) for i in range(len(widths))
    ]

    def line(cells: Sequence[str]) -> str:
        padded = [
            cell.rjust(width) if right else cell.ljust(width)
            for cell, width, right in zip(cells, widths, numeric, strict=True)
        ]
        return "  ".join(padded).rstrip()

    return "\n".join([line(headers), line(["-" * width for width in widths]), *map(line, text)])


def count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def job(contact: Contact) -> str:
    return ", ".join(part for part in (contact.role, contact.company) if part)


def chain(people: Sequence[str]) -> str:
    return " > ".join(people)


def via(route: Route) -> str:
    return chain(route.people[1:-1]) or "(already met)"


def know(name: str) -> str:
    return "know" if name == ME else "knows"


def stars(score: float) -> str:
    filled, _ = chance(score)
    return "★" * filled + "☆" * (5 - filled)


def print_route(route: Route, contacts: dict[str, Contact], number: int) -> None:
    _, words = chance(route.score)
    print(f"{number}. {chain(route.people)}")
    print(f"   {stars(route.score)} {words} ({route.score:.0%})")
    steps = zip(route.people, route.people[1:], route.strengths, strict=False)
    for first, second, strength in steps:
        note = _context(first, second, contacts)
        print(f"   {first} and {second}: {CLOSENESS[strength]}{note}")


def _context(first: str, second: str, contacts: dict[str, Contact]) -> str:
    """Something to mention when asking for the introduction."""
    contact = contacts[second]
    if first not in contacts:  # you or a teammate
        details = []
        if first == ME and contact.met_at:
            details.append(f"met at {contact.met_at}")
        if contact.last_contact:
            details.append(f"last contact {contact.last_contact}")
        return f" ({', '.join(details)})" if details else ""
    projects = in_common(contacts[first], contact).get("projects")
    if projects:
        return f" (worked on {', '.join(projects)})"
    shared = [item.category for item in shared_categories(contacts[first], contact)]
    return f" (both: {', '.join(shared)})" if shared else ""


# Commands. Each one gets the vault, the arguments, and the current odds.


def _network(vault: Vault, args: argparse.Namespace, member: str = ME) -> nx.Graph:
    return build_graph(vault.contacts, member, args.odds)


def cmd_path(vault: Vault, args: argparse.Namespace) -> int:
    contacts = vault.contacts
    target = find_name(contacts, args.name)
    avoid = [find_name(contacts, name) for name in args.avoid]
    if target in avoid:
        raise CommandError(f"cannot avoid {target} and reach them too")

    print(f"{target}: {job(contacts[target])}\n")
    routes = best_routes(without(_network(vault, args), avoid), target, args.top)
    if not routes:
        print("No route found. Nobody you know leads to them yet.")
        return 0
    for number, route in enumerate(routes, start=1):
        if number > 1:
            print()
        print_route(route, contacts, number)

    asked = recent_asks(load_log(args.vault), ME, args.as_of)
    for name in dict.fromkeys(route.people[1] for route in routes if route.introductions):
        if asked.get(name, 0) >= OFTEN:
            print(f"\nYou have asked {name} for help {asked[name]} times in the past 90 days.")
    if contacts[target].closeness and routes[0].introductions:
        print(
            f"\nYou have met {target}, but an introduction gives you a better chance "
            "than asking directly."
        )
    return 0


def cmd_degrees(vault: Vault, args: argparse.Namespace) -> int:
    graph = _network(vault, args)
    first = find_name(vault.contacts, args.first)
    if args.second is None:
        steps = steps_from(graph, ME)
        if first not in steps:
            print(f"Nothing connects you to {first} yet.")
            return 0
        print(f"{first} is {count(steps[first], 'step')} from you.")
        print(f"  {chain(fewest_steps(graph, ME, first))}")
        return 0

    second = find_name(vault.contacts, args.second)
    if first == second:
        raise CommandError("those are the same person")
    apart = fewest_steps(without(graph, [ME]), first, second)
    if apart:
        print(f"{first} and {second} are {count(len(apart) - 1, 'step')} apart.")
        print(f"  {chain(apart)}")
    else:
        print(f"Nothing connects {first} and {second} without you.")
    through_me = fewest_steps(graph, first, second)
    if ME in through_me:
        print(f"Through you, it is {count(len(through_me) - 1, 'step')}.")
        print(f"  {chain(through_me)}")
    return 0


def cmd_reach(vault: Vault, args: argparse.Namespace) -> int:
    filters = _filters(args)
    if not filters:
        raise CommandError("say who you want, for example: blackbook reach --industry Games")
    group = search(vault.contacts, filters)
    if not group:
        print("No contacts match.")
        return 0

    routes = routes_to_all(_network(vault, args))
    found = [routes[c.name] for c in group if c.name in routes]
    found = [route for route in found if route.score * 100 >= args.min_chance]
    found.sort(key=lambda route: (-route.score, route.introductions, route.target))
    rows = [
        (stars(route.score), route.target, job(vault.contacts[route.target]), via(route))
        for route in found[: args.top]
    ]
    if rows:
        print(table(("Chance", "Name", "Job", "Through"), rows))
        print()
    print(
        f"{len(found)} of {len(group)} matches have a route with a chance of "
        f"{args.min_chance}% or better."
    )
    return 0


def cmd_team(vault: Vault, args: argparse.Namespace) -> int:
    if len(members(vault.contacts)) == 1:
        print('No teammates yet. Add a "## Team" section to a note, with lines like: - Brenda (4)')
        return 0
    if args.name is None:
        rows = [
            (row.member, row.knows, row.reaches, row.only_link, row.strongest or "-")
            for row in coverage(vault.contacts, args.odds)
        ]
        print(table(("Member", "Knows", "Can reach", "Only link to", "Strongest in"), rows))
        print('\n"Only link to" counts people nobody else on the team has met.')
        return 0

    target = find_name(vault.contacts, args.name)
    print(f"{target}: {job(vault.contacts[target])}\n")
    rows = [
        (member, stars(route.score) if route else "-", via(route) if route else "no route")
        for member, route in who_should_ask(vault.contacts, target, args.odds)
    ]
    print(table(("Who asks", "Chance", "Through"), rows))
    return 0


def _member(vault: Vault, text: str) -> str:
    team = members(vault.contacts)
    member = next((name for name in team if name.casefold() == text.casefold()), None)
    if member is None:
        raise CommandError(f"{text} is not on the team: {', '.join(team)}")
    return member


def cmd_leads(vault: Vault, args: argparse.Namespace) -> int:
    matches = rank_leads(vault.contacts, load_leads(args.file), args.odds)
    if not matches:
        print("No leads in that file.")
        return 0
    rows = []
    for match in matches[: args.top]:
        route = match.route
        if route is None:
            rows.append(("-", match.lead.label, "-", "nobody there yet"))
            continue
        where = "" if match.found else f" (at {match.lead.company})"
        rows.append(
            (stars(route.score), match.lead.label, route.people[0], chain(route.people[1:]) + where)
        )
    print(table(("Chance", "Lead", "Who asks", "Route"), rows))
    ready = sum(1 for match in matches if match.route)
    print(f"\n{ready} of {count(len(matches), 'lead')} have a way in.")
    return 0


def _best_route(vault: Vault, args: argparse.Namespace) -> tuple[nx.Graph, Route | None]:
    target = find_name(vault.contacts, args.name)
    graph = _network(vault, args, _member(vault, args.asked_by))
    routes = best_routes(graph, target)
    print(chain(routes[0].people) if routes else f"No route to {target} yet.")
    return graph, routes[0] if routes else None


def cmd_talk(vault: Vault, args: argparse.Namespace) -> int:
    graph, route = _best_route(vault, args)
    if route is None:
        return 0
    for talk in talking_points(vault.contacts, vault.profiles, graph, route, args.as_of):
        print(f"\n{'Asking' if talk.asking else 'Meeting'} {talk.person}")
        for point in talk.points or ("Nothing in the notes yet. Topics and projects help most.",):
            print(f"  - {point}")
    return 0


def cmd_email(vault: Vault, args: argparse.Namespace) -> int:
    graph, route = _best_route(vault, args)
    if route is None:
        return 0
    drafts = draft_emails(vault.contacts, vault.profiles, graph, route, args.as_of, args.about)
    for number, draft in enumerate(drafts, start=1):
        as_text = args.text or (number == 1 and not draft.address)
        print(f"\n--- {'Text' if as_text else 'Email'} {number} of {len(drafts)} ---")
        address = "" if as_text or not draft.address else f" <{draft.address}>"
        print(f"To: {draft.to}{address}")
        if draft.note:
            print(f"({draft.note})")
        print(f"\n{draft.text}" if as_text else f"Subject: {draft.subject}\n\n{draft.body}")
    return 0


def cmd_risk(vault: Vault, args: argparse.Namespace) -> int:
    accounts = assess(vault.contacts, args.as_of, args.days, args.odds)
    if args.company:
        accounts = [a for a in accounts if args.company.casefold() in a.company.casefold()]
    if not accounts:
        print("No companies to rate.")
        return 0
    rows = [
        (
            account.level,
            account.company,
            len(account.good_contacts),
            "; ".join(account.reasons) or "-",
            f"{chain(account.backup.people)} {stars(account.backup.score)}"
            if account.backup
            else "-",
        )
        for account in accounts[: args.top]
    ]
    headers = ("Risk", "Company", "Good contacts", "Why", "Who to meet next")
    print(table(headers, rows))
    totals = Counter(account.level for account in accounts)
    print("\n" + ", ".join(f"{totals[level]} {level.lower()}" for level in reversed(LEVELS)))
    return 0


def cmd_categories(vault: Vault, args: argparse.Namespace) -> int:
    routes = routes_to_all(_network(vault, args))
    rows = []
    for name, work, also in count_categories(vault.contacts)[: args.top]:
        people = [c for c in vault.contacts.values() if name in c.categories and c.name in routes]
        best = max((routes[c.name] for c in people), key=lambda r: r.score, default=None)
        closest = f"{stars(best.score)} {best.target}" if best else "-"
        rows.append((name, work, also, work + also, closest))
    if not rows:
        print("No professions or side pursuits noted yet.")
        return 0
    print(table(("Category", "For a living", "Also do it", "Total", "Easiest to reach"), rows))
    return 0


def cmd_connectors(vault: Vault, args: argparse.Namespace) -> int:
    graph = _network(vault, args)
    ranked = sorted(connector_scores(graph).items(), key=lambda pair: (-pair[1], pair[0]))
    rows = []
    for name, score in ranked[: args.top]:
        contact = vault.contacts[name]
        neighbors = [other for other in graph[name] if other != ME]
        fields = {vault.contacts[other].industry for other in neighbors} | {contact.industry}
        rows.append(
            (
                name,
                job(contact),
                f"{score:.0%}",
                len(neighbors),
                len(fields),
                contact.closeness or "-",
            )
        )
    headers = ("Name", "Job", "On best routes", "Knows", "Industries", "Closeness")
    print(table(headers, rows))
    return 0


def cmd_stale(vault: Vault, args: argparse.Namespace) -> int:
    quiet = going_stale(vault.contacts, args.as_of, args.days, args.min_closeness)
    if not quiet:
        print("Nobody has gone quiet.")
        return 0
    rows = [
        (
            contact.name,
            job(contact),
            contact.closeness,
            contact.last_contact or "never logged",
            "-" if days is None else days,
        )
        for contact, days in quiet[: args.top]
    ]
    print(table(("Name", "Job", "Closeness", "Last contact", "Days"), rows))
    print(f"\n{len(quiet)} rated {args.min_closeness}/5 or higher and quiet over {args.days} days.")
    return 0


def cmd_common(vault: Vault, args: argparse.Namespace) -> int:
    first, second = (find_name(vault.contacts, name) for name in (args.first, args.second))
    if first == second:
        raise CommandError("those are the same person")
    one, two = vault.contacts[first], vault.contacts[second]
    graph = _network(vault, args)
    print(f"{first} and {second}\n")
    if graph.has_edge(first, second):
        print(f"  Know each other  {CLOSENESS[graph.edges[first, second]['strength']]}")
    else:
        print("  Know each other  not that you have noted")
    mutual = sorted((set(graph[first]) & set(graph[second])) - {ME})
    print(f"  Both know        {', '.join(mutual) or 'nobody'}")
    for shared in shared_categories(one, two):
        if shared.first_for_a_living and shared.second_for_a_living:
            how = "both for a living"
        elif shared.first_for_a_living or shared.second_for_a_living:
            professional = first if shared.first_for_a_living else second
            how = f"{professional} for a living"
        else:
            how = "neither for a living"
        print(f"  Both do          {shared.category} ({how})")
    for key, values in in_common(one, two).items():
        print(f"  Same {key:<11} {', '.join(values)}")
    return 0


def cmd_find(vault: Vault, args: argparse.Namespace) -> int:
    found = search(vault.contacts, _filters(args))
    if not found:
        print("No contacts match.")
        return 0
    steps = steps_from(_network(vault, args), ME)
    far = len(vault.contacts) + 1  # sorts people you cannot reach last

    def order(contact: Contact) -> tuple:
        if args.sort == "closeness":
            return (-contact.closeness, contact.name)
        if args.sort == "steps":
            return (steps.get(contact.name, far), contact.name)
        return (getattr(contact, args.sort).casefold(), contact.name)

    found.sort(key=order)
    if args.does:
        # Professionals first. The sort above still holds inside each group.
        found.sort(key=lambda contact: not for_a_living(contact, args.does))
    rows = [
        (
            contact.name,
            contact.profession or "-",
            ", ".join(contact.also),
            job(contact),
            contact.city,
            steps.get(contact.name, "-"),
        )
        for contact in found
    ]
    print(table(("Name", "Profession", "Also", "Job", "City", "Steps away"), rows))
    summary = count(len(found), "contact")
    if args.does:
        professionals = sum(for_a_living(contact, args.does) for contact in found)
        summary += f", {professionals} for a living"
    print(f"\n{summary}")
    return 0


def cmd_show(vault: Vault, args: argparse.Namespace) -> int:
    name = find_name(vault.contacts, args.name)
    contact = vault.contacts[name]
    graph = _network(vault, args)
    steps = steps_from(graph, ME).get(name)
    print(name)
    fields = [
        ("Job", job(contact)),
        ("Profession", contact.profession),
        ("Also", ", ".join(contact.also)),
        ("Industry", contact.industry),
        ("City", contact.city),
        ("Email", contact.email),
        ("Skills", ", ".join(contact.skills)),
        ("Topics", ", ".join(contact.topics)),
        ("Projects", ", ".join(contact.projects)),
        ("Closeness", f"{contact.closeness}/5" if contact.closeness else "not met yet"),
        ("Steps away", steps if steps is not None else "not connected to you yet"),
        ("Team", ", ".join(f"{mate} {rating}/5" for mate, rating in contact.team.items())),
        ("Met", " at ".join(str(v) for v in (contact.met_on, contact.met_at) if v)),
        ("Last contact", contact.last_contact),
        ("Do not ask", "routes will not go through them" if contact.do_not_ask else ""),
    ]
    for label, value in fields:
        if value:
            print(f"  {label:<13} {value}")

    knows = [(graph.edges[name, other]["strength"], other) for other in graph[name] if other != ME]
    if knows:
        print("\nKnows")
        for strength, other in sorted(knows, key=lambda pair: (-pair[0], pair[1])):
            print(f"  {strength}/5  {other}, {job(vault.contacts[other])}")
    return 0


def cmd_stats(vault: Vault, args: argparse.Namespace) -> int:
    contacts = vault.contacts
    graph = _network(vault, args)
    routes = routes_to_all(graph)
    known = sum(1 for contact in contacts.values() if contact.closeness)
    relationships = graph.number_of_edges() - graph.degree(ME)
    print(f"{count(len(contacts), 'contact')}, {known} known directly")
    print(f"{count(relationships, 'relationship')} between them")

    distances = Counter(steps_from(graph, ME).values())
    away = [f"{distances[n]} at {count(n, 'step')}" for n in sorted(distances) if n]
    unreachable = len(contacts) + 1 - sum(distances.values())
    if unreachable:
        away.append(f"{unreachable} with no route")
    print(f"How far away: {', '.join(away) or 'nobody yet'}\n")

    rows = []
    for value in {getattr(contact, args.by) for contact in contacts.values()}:
        group = [contact for contact in contacts.values() if getattr(contact, args.by) == value]
        scores = [routes[contact.name].score for contact in group if contact.name in routes]
        rows.append(
            (
                value or "(none)",
                len(group),
                sum(1 for contact in group if contact.closeness),
                sum(1 for score in scores if score >= WORTH_ASKING),
                stars(max(scores)) if scores else "-",
            )
        )
    rows.sort(key=lambda row: (-row[1], row[0]))
    print(
        table((args.by.capitalize(), "Contacts", "Know directly", "Can reach", "Best way in"), rows)
    )
    print(f'\n"Can reach" counts people you have a {WORTH_ASKING:.0%} chance or better of meeting.')
    return 0


def cmd_log(vault: Vault, args: argparse.Namespace) -> int:
    contacts = vault.contacts
    asker = _member(vault, args.asked_by)
    people = [asker, *(find_name(contacts, name) for name in args.people)]
    stopped = find_name(contacts, args.stopped_at) if args.stopped_at else None
    steps = steps_of(_network(vault, args, asker), people, args.date, stopped)
    append_log(args.vault, steps)

    after = learned_odds(load_log(args.vault))
    print(f"Logged {count(len(steps), 'step')}. The chance of a yes, by relationship:")
    for rating in sorted({step.rating for step in steps}):
        print(f"  {CLOSENESS[rating]}: {after[rating]:.0%} (was {args.odds[rating]:.0%})")
    return 0


def cmd_odds(vault: Vault, args: argparse.Namespace) -> int:
    tried = results(load_log(args.vault))
    rows = [
        (
            f"{rating} {CLOSENESS[rating]}",
            f"{INTRO_ODDS[rating]:.0%}",
            tried[rating][0],
            tried[rating][1],
            f"{args.odds[rating]:.0%}",
        )
        for rating in sorted(INTRO_ODDS, reverse=True)
    ]
    print(table(("Relationship", "First guess", "Asked", "Said yes", "Used now"), rows))
    return 0


def cmd_add(vault: Vault, args: argparse.Namespace) -> int:
    name = clean_name(args.name)
    if not name or name.startswith(".") or set(name) & set('/\\:*?"<>|#^[]'):
        raise CommandError(f"{args.name!r} cannot be used as a file name")
    if name.casefold() in {other.casefold() for other in vault.contacts}:
        raise CommandError(f"{name} already has a note")

    connections = {}
    for entry in args.knows:
        other, _, strength = entry.rpartition("=")
        if not other or strength not in {"1", "2", "3", "4", "5"}:
            raise CommandError(f'--knows should look like "Brenda Ruiz=4", found {entry!r}')
        connections[find_name(vault.contacts, other)] = int(strength)

    contact = Contact(
        name=name,
        company=args.company,
        role=args.role,
        profession=args.profession,
        also=tuple(args.also),
        industry=args.industry,
        city=args.city,
        email=args.email,
        met_at=args.met_at,
        met_on=args.met_on or (date.today() if args.closeness else None),
        last_contact=date.today() if args.closeness else None,
        closeness=args.closeness,
        do_not_ask=args.do_not_ask,
        skills=tuple(args.skill),
        connections=connections,
    )
    text = render_note(contact)
    parse_note(name, text)  # never write a note the loader would reject
    path = Path(args.vault) / f"{name}.md"
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)
    print(f"Created {path}")
    return 0


def cmd_check(vault: Vault, args: argparse.Namespace) -> int:
    for problem in sorted(vault.problems, key=lambda p: (p.level, p.note)):
        print(f"{problem.level:<8} {problem.note}: {problem.message}")
    if vault.problems:
        print()
    print(
        f"{count(len(vault.contacts), 'contact')} loaded, "
        f"{count(len(vault.errors), 'error')}, {count(len(vault.warnings), 'warning')}"
    )
    return 1 if vault.errors else 0


def cmd_web(vault: Vault, args: argparse.Namespace) -> int:
    accounts = assess(vault.contacts, args.as_of, odds=args.odds)
    leads = rank_leads(vault.contacts, load_leads(args.leads), args.odds) if args.leads else ()
    if args.back_to and not args.back_to.startswith(("https://", "http://")):
        raise CommandError("--back-to should be a web address starting with https://")
    page = web.render(
        vault.contacts,
        accounts,
        args.odds,
        note=args.note,
        back_to=args.back_to,
        today=args.as_of,
        profiles=vault.profiles,
        leads=leads,
    )
    Path(args.output).write_text(page, encoding="utf-8", newline="\n")
    print(f"Saved {args.output}. Open it in any browser.")
    print("Everyone in this vault is inside that file, so only share it if that is all right.")
    return 0


# Argument parsing


def _filters(args: argparse.Namespace) -> dict[str, str]:
    return {key: getattr(args, key) for key in FILTERS if getattr(args, key)}


def _add_filters(parser: argparse.ArgumentParser) -> None:
    for key in FILTERS:
        help_text = f"match part of a {key}"
        if key == "does":
            help_text = "match what they do, for a living or on the side"
        parser.add_argument(f"--{key}", metavar="TEXT", help=help_text)


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date like 2026-03-14") from error


def _positive(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number above zero")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blackbook",
        description="Search your contacts and find the best route to an introduction.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--vault",
        default=os.environ.get("BLACKBOOK_VAULT", DEFAULT_VAULT),
        help="folder of contact notes (default: $BLACKBOOK_VAULT, then sample_vault)",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name: str, function, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(function=function)
        return sub

    def top(sub: argparse.ArgumentParser, default: int = 10) -> None:
        sub.add_argument("--top", type=_positive, default=default, help="how many to show")

    def as_of(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--as-of",
            type=_date,
            default=date.today(),
            metavar="DATE",
            help="count from this date instead of today",
        )

    def quiet_days(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--days", type=_positive, default=180, help="days that count as quiet (default: 180)"
        )

    sub = command("path", cmd_path, "Find the best way to be introduced to someone.")
    sub.add_argument("name")
    top(sub, default=1)
    sub.add_argument(
        "--avoid",
        action="append",
        default=[],
        metavar="NAME",
        help="leave someone out of the route (repeatable)",
    )
    as_of(sub)

    sub = command("team", cmd_team, "See who on the team should ask, or compare everyone's reach.")
    sub.add_argument("name", nargs="?")

    sub = command("leads", cmd_leads, "Sort a list of leads by how easily the team can reach them.")
    sub.add_argument("file", metavar="CSV", help="a CSV with a name or company column")
    top(sub, default=50)

    sub = command("talk", cmd_talk, "Suggest what to bring up when asking and when you meet.")
    sub.add_argument("name")
    sub.add_argument("--asked-by", default=ME, metavar="MEMBER", help="a teammate, if not you")
    as_of(sub)

    sub = command("email", cmd_email, "Draft the emails an introduction needs. Nothing is sent.")
    sub.add_argument("name")
    sub.add_argument("--about", default="", metavar="TEXT", help="what you want to talk about")
    sub.add_argument("--text", action="store_true", help="write something short enough to text")
    sub.add_argument("--asked-by", default=ME, metavar="MEMBER", help="a teammate, if not you")
    as_of(sub)

    sub = command("risk", cmd_risk, "Find companies where you depend on too few people.")
    sub.add_argument("--company", metavar="TEXT", help="match part of a company name")
    quiet_days(sub)
    as_of(sub)
    top(sub)

    sub = command("degrees", cmd_degrees, "Count the steps between two people.")
    sub.add_argument("first")
    sub.add_argument("second", nargs="?", help="leave this out to measure from you")

    sub = command("categories", cmd_categories, "Count who does what, for a living or otherwise.")
    top(sub)

    sub = command("find", cmd_find, "Search contacts by any mix of details.")
    _add_filters(sub)
    sub.add_argument("--sort", choices=SORTS, default="name")

    sub = command("reach", cmd_reach, "Find the easiest people to reach in a field or company.")
    _add_filters(sub)
    top(sub)
    sub.add_argument(
        "--min-chance",
        type=int,
        default=round(WORTH_ASKING * 100),
        metavar="PERCENT",
        help=f"hide weaker routes (default: {WORTH_ASKING * 100:.0f})",
    )

    sub = command("common", cmd_common, "Show what two people share.")
    sub.add_argument("first")
    sub.add_argument("second")

    sub = command("connectors", cmd_connectors, "Rank the people who link everyone else.")
    top(sub)

    sub = command("stale", cmd_stale, "List good relationships that have gone quiet.")
    quiet_days(sub)
    sub.add_argument("--min-closeness", type=int, default=3, choices=range(1, 6))
    as_of(sub)
    top(sub)

    sub = command("show", cmd_show, "Show one contact and everyone they know.")
    sub.add_argument("name")

    sub = command("stats", cmd_stats, "Show where the network is strong and where it is thin.")
    sub.add_argument("--by", choices=("industry", "city", "profession"), default="industry")

    sub = command("log", cmd_log, "Record how an introduction went.")
    sub.add_argument(
        "people", nargs="+", metavar="NAME", help="everyone on the route, in order, after you"
    )
    sub.add_argument("--stopped-at", metavar="NAME", help="who said no or never answered")
    sub.add_argument("--asked-by", default=ME, metavar="MEMBER", help="a teammate, if not you")
    sub.add_argument("--date", type=_date, default=date.today(), metavar="DATE")

    command("odds", cmd_odds, "Compare the estimated odds with logged results.")

    sub = command("add", cmd_add, "Create a note for a new contact.")
    sub.add_argument("name")
    for key in ("company", "role", "profession", "industry", "city", "email", "met-at"):
        sub.add_argument(f"--{key}", default="", metavar="TEXT")
    sub.add_argument("--also", action="append", default=[], metavar="TEXT")
    sub.add_argument("--skill", action="append", default=[], metavar="TEXT")
    sub.add_argument("--closeness", type=int, default=0, choices=range(0, 6))
    sub.add_argument(
        "--do-not-ask", action="store_true", help="never route an introduction through them"
    )
    sub.add_argument("--met-on", type=_date, metavar="DATE")
    sub.add_argument(
        "--knows",
        action="append",
        default=[],
        metavar="NAME=1-5",
        help='someone they know, for example "Brenda Ruiz=4" (repeatable)',
    )

    command("check", cmd_check, "Look for broken notes and links.")

    sub = command("web", cmd_web, "Save an interactive picture of the network as one web page.")
    sub.add_argument("output", help="file to write, for example network.html")
    sub.add_argument("--note", default="", help="a line to show at the top of the page")
    sub.add_argument("--leads", metavar="CSV", help="a list of leads to include")
    sub.add_argument(
        "--back-to", default="", metavar="URL", help="show a button back to the site linking here"
    )
    as_of(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if (sys.stdout.encoding or "").lower() not in ("utf-8", "utf8"):
        sys.stdout.reconfigure(encoding="utf-8")  # older Windows terminals cannot print stars
    try:
        vault = load_vault(args.vault)
        args.odds = learned_odds(load_log(args.vault))
        if vault.errors and args.command != "check":
            skipped = count(len(vault.errors), "note")
            print(f"Skipped {skipped} with errors. Run: blackbook check\n", file=sys.stderr)
        return args.function(vault, args)
    except BrokenPipeError:
        # The output was piped to something like head, which stopped reading early.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (CommandError, LeadError, LogError, LookupFailed, NoteError, OSError) as error:
        print(f"blackbook: {error}", file=sys.stderr)
        return 2
