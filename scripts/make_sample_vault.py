"""Create the fictional contacts in sample_vault/.

Everyone here is made up. Names are random pairings from two lists, companies and events
are invented, and the seed is fixed so the script always writes the same 300 notes.

    python scripts/make_sample_vault.py sample_vault
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

from blackbook.graph import best_routes, build_graph
from blackbook.intros import Step, append_log
from blackbook.notes import TEAM_FILE, Contact, load_vault, render_note
from blackbook.team import members

SEED = 20
NEWEST = date(2026, 12, 1)  # nothing in the sample is dated later than this


@dataclass(frozen=True)
class Industry:
    size: int  # how many contacts work in it
    met: float  # share of them you have met yourself
    teammate: str  # who on the team works this industry
    companies: tuple[str, ...]
    roles: dict[str, str]  # job title to profession
    skills: tuple[str, ...]


# Coverage is uneven on purpose. A real network is deep in one or two fields and thin
# in the rest, and the thin ones are where finding a route is useful.
INDUSTRIES = {
    "Music": Industry(
        52,
        0.50,
        "",
        (
            "Copperfinch Records",
            "Slow Lantern Studios",
            "Ninefold Mastering",
            "Paper Tide Music",
            "Juniper Static",
            "Low Orchard Publishing",
        ),
        {
            "Producer": "Producer",
            "Mixing Engineer": "Audio Engineer",
            "Mastering Engineer": "Audio Engineer",
            "Label Manager": "Label Manager",
            "Session Guitarist": "Guitarist",
            "Session Drummer": "Drummer",
            "Session Vocalist": "Vocalist",
            "Staff Songwriter": "Songwriter",
        },
        ("mixing", "mastering", "arranging", "licensing", "artist management", "songwriting"),
    ),
    "Live Events": Industry(
        36,
        0.35,
        "Theo",
        (
            "Gravel Road Presents",
            "The Velvet Antler",
            "Northlight Staging",
            "Bramble Hall",
            "Second Encore Productions",
        ),
        {
            "Talent Buyer": "Booking Agent",
            "Production Manager": "Project Manager",
            "Venue Manager": "Venue Manager",
            "Front of House Engineer": "Audio Engineer",
            "Touring Guitarist": "Guitarist",
        },
        ("booking", "live sound", "lighting", "logistics", "budgeting", "ticketing"),
    ),
    "Film and TV": Industry(
        30,
        0.15,
        "Brenda",
        ("Tin Heron Pictures", "Longwick Post", "Halfmoon Casting", "Saltbox Films"),
        {
            "Music Supervisor": "Music Supervisor",
            "Editor": "Video Editor",
            "Line Producer": "Project Manager",
            "Post Sound Mixer": "Audio Engineer",
            "Director": "Director",
        },
        ("editing", "sound design", "licensing", "scheduling", "color grading", "budgeting"),
    ),
    "Games": Industry(
        26,
        0.04,
        "Brenda",
        ("Moth Engine", "Pocket Glacier Games", "Umbrella Pine Interactive"),
        {
            "Audio Director": "Audio Engineer",
            "Producer": "Project Manager",
            "Community Manager": "Marketer",
            "Narrative Designer": "Writer",
            "Staff Composer": "Songwriter",
        },
        ("sound design", "project management", "scripting", "community", "testing"),
    ),
    "Advertising": Industry(
        28,
        0.20,
        "Brenda",
        ("Bright Ladder Agency", "Oddfellow and Wren", "Tangerine Desk", "Fieldnote Media"),
        {
            "Account Director": "Account Manager",
            "Copywriter": "Writer",
            "Media Buyer": "Marketer",
            "Creative Director": "Designer",
            "Strategist": "Marketer",
        },
        ("paid social", "copywriting", "branding", "analytics", "client relations"),
    ),
    "Software": Industry(
        34,
        0.12,
        "Marcus",
        (
            "Quietloop",
            "Harbor Kettle Labs",
            "Stacklight Systems",
            "Plainsong Data",
            "Ferryline Software",
        ),
        {
            "Revenue Operations Manager": "Operations Manager",
            "Product Manager": "Project Manager",
            "Software Engineer": "Software Engineer",
            "Customer Success Manager": "Account Manager",
            "Data Analyst": "Analyst",
        },
        ("analytics", "automation", "CRM", "Python", "onboarding", "project management"),
    ),
    "Construction": Industry(
        24,
        0.25,
        "Theo",
        ("Cedar and Plumb", "Tall Mortar Builders", "Ironwren Electric"),
        {
            "General Contractor": "Contractor",
            "Estimator": "Estimator",
            "Project Manager": "Project Manager",
            "Electrician": "Electrician",
        },
        ("estimating", "scheduling", "electrical", "acoustic treatment", "permitting"),
    ),
    "Hospitality": Industry(
        22,
        0.20,
        "Theo",
        ("Marrow and Pine", "The Crooked Spoon", "Foxglove Cider House"),
        {
            "General Manager": "Operations Manager",
            "Events Coordinator": "Event Planner",
            "Owner": "Business Owner",
            "Beverage Director": "Buyer",
        },
        ("catering", "event planning", "vendor relations", "booking"),
    ),
    "Education": Industry(
        24,
        0.15,
        "Marcus",
        ("Willow Bend School District", "Larkspur College", "Open Door Arts"),
        {
            "Music Teacher": "Teacher",
            "Program Director": "Operations Manager",
            "Professor": "Teacher",
            "Grants Coordinator": "Writer",
        },
        ("teaching", "grant writing", "curriculum", "arranging", "fundraising"),
    ),
    "Retail": Industry(
        24,
        0.20,
        "Marcus",
        ("Moonjar Goods", "Second Fret Guitars", "Pine Street Vinyl"),
        {
            "Buyer": "Buyer",
            "Store Manager": "Operations Manager",
            "Merchandiser": "Marketer",
            "Owner": "Business Owner",
        },
        ("merchandising", "inventory", "vendor relations", "paid social"),
    ),
}

# What people do outside their job, and how common each one is.
SIDE_PURSUITS = {
    "Guitarist": 9,
    "Vocalist": 6,
    "Songwriter": 6,
    "Drummer": 5,
    "Producer": 5,
    "Audio Engineer": 5,
    "Pianist": 5,
    "Photographer": 5,
    "Writer": 4,
    "Designer": 3,
    "Teacher": 3,
    "Video Editor": 3,
}
CREATIVE = ("Music", "Live Events", "Film and TV", "Games")

FIRST_NAMES = """
Aaron Abby Adam Alex Alice Amy Andrew Angela Anna Ashley Ben Brian Caleb Carla Carlos Chloe Chris
Claire Daniel David Diana Ella Emily Emma Eric Ethan Grace Greg Hannah Henry Holly Ian Isaac Jack
Jacob Jane Jenna Julia Karen Kate Kevin Laura Leah Leo Lily Lucas Maria Mark Matt Megan Miles
Molly Nathan Nick Nina Noah Nora Olivia Oscar Owen Paul Priya Rachel Rosa Ryan Sam Sean Simon
Sofia Steve Tina Tom Tyler Victor Will Zoe
""".split()

LAST_NAMES = """
Adams Anderson Baker Barnes Bell Bennett Brooks Butler Campbell Carter Clark Collins Cooper Davis
Diaz Edwards Evans Fisher Flores Foster Garcia Gomez Graham Gray Green Hall Hamilton Harris Hayes
Hill Hughes Hunter Jenkins Johnson Jones Kim King Lewis Lopez Martin Miller Mitchell Moore Morgan
Morris Murphy Nelson Nguyen Parker Patel Perez Peterson Porter Price Ramirez Reed Reyes Rivera
Roberts Robinson Rogers Russell Sanders Scott Shaw Stewart Sullivan Taylor Thompson Torres Turner
Walker Ward Watson White Williams Wilson Wood Wright York
""".split()

CITIES = (
    "Seattle",
    "Everett",
    "Tacoma",
    "Portland",
    "Bellingham",
    "Spokane",
    "Vancouver",
    "Boise",
    "Los Angeles",
    "Austin",
)
CITY_WEIGHTS = (24, 14, 8, 22, 6, 4, 6, 4, 8, 4)
TOPICS = (
    "vinyl",
    "synthesizers",
    "climbing",
    "ceramics",
    "chess",
    "gardening",
    "cycling",
    "photography",
    "cooking",
    "film scores",
    "poetry",
    "board games",
    "woodworking",
    "hiking",
    "typography",
)
EVENTS = (
    "Cedar Street Mixer",
    "Low Tide Music Conference",
    "Backline Social",
    "Rainshadow Film Night",
    "Small Shop Summit",
    "Loading Dock Meetup",
    "Winter Arts Benefit",
    "Open Session at Slow Lantern",
)
PROJECTS = (
    "Night Market Sessions",
    "Ferry Tapes",
    "Halfway House Tour",
    "Glass Orchard",
    "The Long Weekend",
    "Signal Fires",
    "Harbor Lights Festival",
    "Kitchen Table Podcast",
    "Midnight Greenhouse",
    "Lowercase Letters",
    "Paper Boats",
    "Fifty Small Rooms",
    "Northbound",
    "Salt and Static",
    "The Quiet Car",
    "Copper Season",
    "Borrowed Tools",
    "First Snow Benefit",
    "Radio Meadow",
    "Unfinished Basement",
)
REMARKS = (
    "Prefers a text over email.",
    "Quick to reply before noon.",
    "Asked to be kept in the loop on new projects.",
    "Happy to make introductions.",
    "Busy season is spring, so reach out in the fall.",
    "Offered to share a rate sheet.",
    "Looking for reliable subcontractors.",
    "Would rather meet over coffee than on a call.",
    "Remembers names and expects the same.",
    "Wants to hear the finished version.",
)

# What you and the team do and like, for spotting things in common.
TEAM = """\
You:
  profession: Audio Engineer
  also: [Guitarist]
  city: Everett
  topics: [vinyl, synthesizers, board games]
Brenda:
  profession: Music Supervisor
  also: [Video Editor]
  city: Seattle
  topics: [film scores, chess, photography]
Marcus:
  profession: Operations Manager
  also: [Teacher]
  city: Portland
  topics: [cycling, cooking, board games]
Theo:
  profession: Event Planner
  also: [Drummer]
  city: Seattle
  topics: [vinyl, woodworking, hiking]
"""

# A made-up list from a trade show. Some people have notes, some only work somewhere the
# team knows, and some are out of reach.
LEADS = """\
Name,Company
David Ward,Moth Engine
Harry Pike,Bluebird Freight
Joan Castle,Stacklight Systems
,Tall Mortar Builders
Peter Stone,Larkspur College
Holly Hayes,Oddfellow and Wren
Beth Lane,Pocket Glacier Games
,Halfmoon Casting
Derek Shah,Ferryline Software
,Redwood and Rye
Nell Page,Bright Ladder Agency
Carl Whitman,Harbor Kettle Labs
"""

NO_ROUTE = 4  # people worth meeting whom nobody in the vault knows yet
OFF_LIMITS = 3  # people who should not be asked for introductions
EMAIL_SAVED = 0.7  # how many of the people the team has met have an email in their note

# How often asking really works in this made-up world. The estimates in graph.py start
# out a little wrong on purpose, so the log has something to teach.
TRUE_ODDS = {1: 0.05, 2: 0.25, 3: 0.50, 4: 0.68, 5: 0.93}


def build_contacts(rng: random.Random) -> list[tuple[Contact, str]]:
    total = sum(industry.size for industry in INDUSTRIES.values())
    pairs = [(first, last) for first in FIRST_NAMES for last in LAST_NAMES]
    names = [f"{first} {last}" for first, last in rng.sample(pairs, total)]

    people: dict[str, dict] = {}
    groups: dict[str, list[str]] = {}
    remaining = iter(names)
    for label, industry in INDUSTRIES.items():
        groups[label] = [next(remaining) for _ in range(industry.size)]
        met = set(rng.sample(groups[label], round(industry.size * industry.met)))
        for name in groups[label]:
            people[name] = _details(rng, label, industry, name in met)

    unmet = [name for name in names if not people[name]["closeness"] and not people[name]["team"]]
    strangers = set(rng.sample(unmet, NO_ROUTE))
    links = _build_links(rng, people, groups, strangers)
    known = [name for name in names if people[name]["closeness"]]
    for name in rng.sample(known, OFF_LIMITS):
        people[name]["do_not_ask"] = True

    # You rarely have an address for everyone, so some of the people the team has met go
    # without. A separate generator keeps the rest of the vault the same.
    has_email = random.Random(SEED + 1)
    contacts = []
    for name in sorted(people):
        details = people[name]
        if (details["closeness"] or details["team"]) and has_email.random() < EMAIL_SAVED:
            details["email"] = f"{name.lower().replace(' ', '.')}@example.com"
        details["projects"] = tuple(sorted(details["projects"]))
        remark = rng.choice(REMARKS) if details["closeness"] else ""
        contacts.append((Contact(name=name, connections=links[name], **details), remark))
    return contacts


def _details(rng: random.Random, label: str, industry: Industry, met: bool) -> dict:
    role = rng.choice(sorted(industry.roles))
    profession = industry.roles[role]
    details = {
        "company": rng.choice(industry.companies),
        "role": role,
        "profession": profession,
        "also": _side_pursuits(rng, label, profession),
        "industry": label,
        "city": rng.choices(CITIES, CITY_WEIGHTS)[0],
        "skills": tuple(sorted(rng.sample(industry.skills, rng.randint(1, 3)))),
        "topics": tuple(sorted(rng.sample(TOPICS, rng.randint(0, 2)))),
        "projects": set(),
        "closeness": 0,
        "team": _teammates(rng, industry),
    }
    met_on = NEWEST - timedelta(days=rng.randint(60, 1900))
    if met:
        details["met_on"] = met_on
        details["met_at"] = rng.choice(EVENTS)
        details["closeness"] = rng.choices((1, 2, 3, 4, 5), (20, 28, 26, 17, 9))[0]
    if met or details["team"]:
        # Keep the shorter of two random gaps, so silence is common but not the rule.
        since = rng.randint(0, (NEWEST - met_on).days)
        details["last_contact"] = NEWEST - timedelta(days=min(since, rng.randint(0, 700)))
    return details


def _side_pursuits(rng: random.Random, label: str, profession: str) -> tuple[str, ...]:
    if rng.random() > (0.70 if label in CREATIVE else 0.35):
        return ()
    options = {name: weight for name, weight in SIDE_PURSUITS.items() if name != profession}
    picks = rng.choices(list(options), list(options.values()), k=rng.choice((1, 1, 2)))
    return tuple(dict.fromkeys(picks))


def _teammates(rng: random.Random, industry: Industry) -> dict[str, int]:
    team = {}
    for name in ("Brenda", "Marcus", "Theo"):
        if rng.random() < (0.32 if name == industry.teammate else 0.03):
            team[name] = rng.choices((1, 2, 3, 4, 5), (12, 24, 30, 22, 12))[0]
    return team


def _build_links(rng, people, groups, strangers) -> dict[str, dict[str, int]]:
    strengths: dict[tuple[str, str], int] = {}

    def link(a: str, b: str, strength: int) -> None:
        pair = (a, b) if a < b else (b, a)
        if a != b:
            strengths[pair] = max(strength, strengths.get(pair, 0))

    everyone = [name for name in people if name not in strangers]

    # Colleagues in the same field.
    for members_of in groups.values():
        group = [name for name in members_of if name not in strangers]
        for name in group:
            for other in rng.sample(group, rng.randint(1, 2)):
                link(name, other, rng.choices((1, 2, 3, 4, 5), (15, 30, 30, 18, 7))[0])

    # People who worked on something together know each other well.
    for project in PROJECTS:
        home = rng.choice(list(groups))
        crew = {name for name in rng.sample(groups[home], 2) if name not in strangers}
        crew |= set(rng.sample(everyone, rng.randint(1, 2)))
        for name in crew:
            people[name]["projects"].add(project)
        for a, b in combinations(sorted(crew), 2):
            link(a, b, rng.choices((3, 4, 5), (45, 40, 15))[0])

    # A shared pursuit brings people together even when their jobs have nothing in common.
    for pursuit in SIDE_PURSUITS:
        circle = [n for n in everyone if pursuit in (people[n]["profession"], *people[n]["also"])]
        for _ in range(len(circle) // 4):
            a, b = rng.sample(circle, 2)
            link(a, b, rng.randint(2, 4))

    # A few friendships for no particular reason.
    for name in everyone:
        if rng.random() < 0.06:
            link(name, rng.choice(everyone), rng.randint(1, 4))

    # A link in either note is enough, so most are written down only once.
    notes: dict[str, dict[str, int]] = {name: {} for name in people}
    for (a, b), strength in sorted(strengths.items()):
        if rng.random() < 0.5:
            a, b = b, a
        notes[a][b] = strength
        if rng.random() < 0.15:
            notes[b][a] = strength
    return notes


def build_log(rng: random.Random, contacts: dict[str, Contact], asks: int) -> list[Step]:
    """Pretend the team asked for introductions over two years and wrote down the results."""
    team = members(contacts)
    graphs = {member: build_graph(contacts, member) for member in team}
    days = sorted(rng.randint(5, 730) for _ in range(asks))
    steps = []
    for days_ago in reversed(days):
        member = rng.choice(team)
        routes = best_routes(graphs[member], rng.choice(sorted(contacts)))
        if not routes or not 1 <= routes[0].introductions <= 2:
            continue
        people = routes[0].people
        for first, second, rating in zip(people, people[1:], routes[0].strengths, strict=False):
            worked = rng.random() < TRUE_ODDS[rating]
            steps.append(Step(NEWEST - timedelta(days=days_ago), first, second, rating, worked))
            if not worked:
                break
    return steps


def write_vault(folder: Path) -> int:
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty. Delete it first, or choose another folder.")
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    contacts = build_contacts(rng)
    for contact, remark in contacts:
        text = render_note(contact, remark)
        (folder / f"{contact.name}.md").write_text(text, encoding="utf-8", newline="\n")
    (folder / TEAM_FILE).write_text(TEAM, encoding="utf-8", newline="\n")
    (folder / "leads.csv").write_text(LEADS, encoding="utf-8", newline="\n")
    append_log(folder, build_log(rng, load_vault(folder).contacts, asks=110))
    return len(contacts)


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "sample_vault")
    print(f"Wrote {write_vault(target)} notes to {target}")
