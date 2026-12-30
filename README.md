# Black Book

[![tests](https://github.com/jacksonborbon/black-book/actions/workflows/tests.yml/badge.svg)](https://github.com/jacksonborbon/black-book/actions/workflows/tests.yml)

Your team knows more people than any one of you does. Black Book puts everyone's contacts in one place, and when you need to reach somebody new, it finds who on the team should ask and who can introduce them.

Contacts are plain text files on your own computer. There's no account, and it works offline.

![The map finding an introduction, sorting a list of leads, searching by skill, and flagging companies the team could lose touch with](docs/demo.gif)

**[Try the map in your browser](https://jacksonborbon.com/demo/black-book/)**

## When you'd use it

- **Meeting a new client.** Nobody on the team has met them, but someone knows a person who has. It says who should ask, what to bring up, and drafts the messages.
- **Working through a list of leads.** Give it a spreadsheet. The ones you can get introduced to go on top.
- **Finding a vendor.** It looks for one that somebody you know can vouch for.
- **Hiring, or putting a crew together.** Search by skill, including what people do outside of work.
- **Keeping a client.** It lists the companies where you'd be starting over if one person left, and who to meet next.
- **Growing into a new city or industry.** It shows where the team barely knows anyone, and who could get you started.

## Why I built it

I ran an independent record label for five years. Our contacts started out in a spreadsheet, which could tell me who someone was but not how to get to them. I moved to one note per person, including who they knew, shared the notes with my team, and used Python scripts to search the connections. That private version holds more than 1,200 contacts.

This repo is a new version, rebuilt from scratch. All 300 people in `sample_vault` are fictional.

## Quick start

Needs Python 3.10 or newer.

```bash
git clone https://github.com/jacksonborbon/black-book.git
cd black-book
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

blackbook path "David Ward"     # find a route
blackbook web network.html       # save the map above, then open it in your browser
```

## What it can answer

### Who can introduce me to this person?

```console
$ blackbook path "Holly Hayes"
Holly Hayes: Strategist, Oddfellow and Wren

1. You > Carlos Roberts > Holly Hayes
   ★★★★☆ good chance (54%)
   You and Carlos Roberts: close (met at Winter Arts Benefit, last contact 2025-06-10)
   Carlos Roberts and Holly Hayes: very close (both: Marketer)

You have met Holly Hayes, but an introduction gives you a better chance than asking directly.
```

Each line shows how close two people are and something to mention when asking. Add `--top 3` for more routes, or `--avoid "Carlos Roberts"` to go around someone. If you have asked the same person for help three times in 90 days, it says so.

### Who on the team should ask?

```console
$ blackbook team "David Ward"
David Ward: Audio Director, Moth Engine

Who asks  Chance  Through
--------  ------  ----------------------------------------------------
Brenda    ★★★★☆   Isaac Gray
Theo      ★★★☆☆   Nathan Morgan
Marcus    ★★☆☆☆   Chloe Anderson > Henry Rogers > Isaac Gray
You       ★★☆☆☆   Miles Hunter > Ben Hunter > Anna Scott > Abby Foster
```

I would need four introductions. Brenda needs one. Run `blackbook team` without a name to compare what each person brings.

### Which leads can we get introduced to?

```console
$ blackbook leads sample_vault/leads.csv
Chance  Lead                              Who asks  Route
------  --------------------------------  --------  ----------------------------------------------------
★★★★★   Halfmoon Casting                  You       Nina Green (at Halfmoon Casting)
★★★★★   Derek Shah, Ferryline Software    Marcus    Aaron Foster (at Ferryline Software)
★★★★★   Joan Castle, Stacklight Systems   You       Rachel Hughes (at Stacklight Systems)
★★★★★   Peter Stone, Larkspur College     Theo      Molly Shaw (at Larkspur College)
★★★★★   Tall Mortar Builders              Theo      Kevin Hayes (at Tall Mortar Builders)
★★★★☆   Beth Lane, Pocket Glacier Games   Brenda    Brian Diaz (at Pocket Glacier Games)
★★★★☆   Carl Whitman, Harbor Kettle Labs  Marcus    Steve Gomez (at Harbor Kettle Labs)
★★★★☆   Holly Hayes, Oddfellow and Wren   Brenda    Holly Hayes
★★★★☆   David Ward, Moth Engine           Brenda    Isaac Gray > David Ward
★★★☆☆   Nell Page, Bright Ladder Agency   Marcus    Caleb Taylor > David Green (at Bright Ladder Agency)
-       Harry Pike, Bluebird Freight      -         nobody there yet
-       Redwood and Rye                   -         nobody there yet

10 of 12 leads have a way in.
```

The list is a CSV with a name column, a company column, or both, which is what most CRMs export. A lead doesn't need a note. If the team can reach somebody else at the company, it starts there.

### What do I say?

```console
$ blackbook talk "David Ward" --asked-by Brenda --as-of 2026-12-01
Brenda > Isaac Gray > David Ward

Asking Isaac Gray
  - Last talked in May 2026, so catch up first.
  - Brenda and Isaac are both in Seattle.
  - Isaac and David are both vocalists.

Meeting David Ward
  - Brenda and David are both video editors.
  - Brenda and David both know Sam Shaw.
  - On the side, David is a vocalist.
```

The suggestions come from the notes: what two people have in common, who they both know, what someone likes to talk about, and how long it's been.

```console
$ blackbook email "David Ward" --asked-by Brenda --about "music for a new game" --as-of 2026-12-01
Brenda > Isaac Gray > David Ward

--- Email 1 of 2 ---
To: Isaac Gray <isaac.gray@example.com>
Subject: Introduction to David Ward?

Hi Isaac,

It's been a while, and I hope you've been doing well.

I'm hoping to talk with David Ward (Audio Director at Moth Engine) about music for a new game. I think you two know each other. Would you be open to introducing us?

No pressure if it's not a good time. If it is, feel free to forward this along.

Thanks,
Brenda

--- Email 2 of 2 ---
To: David Ward
(Once Isaac introduces you, reply to that message. You won't need David's email.)
Subject: Isaac's introduction

Hi David,

Thanks for letting Isaac introduce us. I hear you're a video editor too.

I'd like to talk with you about music for a new game. Do you have 20 minutes for a call in the next week or two?

Thanks,
Brenda
```

There's one message per person on the way, so a longer route gets more of them. They're drafts, and nothing gets sent.

You won't always have somebody's email. If the first person doesn't have one in their note, you get something short to text them instead. Everyone after that is a reply to an introduction, so you don't need theirs. Add `--text` to write all of them that way.

### Which company relationships are fragile?

```console
$ blackbook risk --as-of 2026-12-01 --top 8
Risk    Company              Good contacts  Why                                    Who to meet next
------  -------------------  -------------  -------------------------------------  ---------------------------------------------------------
High    Halfmoon Casting                 1  only Nina Green; all through you       Brenda > Rachel Flores > Will Gray ★★★★☆
High    Harbor Kettle Labs               1  only Steve Gomez; all through Marcus   Marcus > Ella Peterson ★★★☆☆
High    Northlight Staging               1  only Caleb Stewart; all through Theo   Theo > Tom Collins > Oscar Russell ★★★★☆
High    Open Door Arts                   1  only Abby White; all through Marcus    Marcus > Abby White > Lucas Wood ★★★☆☆
High    Quietloop                        1  only Mark Hayes; all through Marcus    You > Diana Price > Nora Anderson ★★★★☆
High    Second Fret Guitars              1  only Megan Parker; all through Marcus  Marcus > Olivia Lewis > David Jenkins > Jack Morris ★★☆☆☆
High    The Velvet Antler                1  only Rosa Foster; all through Theo     You > Leo Russell > Emily Martin ★★★★☆
Medium  Fieldnote Media                  3  quiet for 383 days                     You > Emma Diaz > Carlos Graham ★★★★☆

7 high, 9 medium, 22 low
```

A company is riskier when the team has only one good contact there, when one teammate holds every relationship, or when nobody has been in touch for six months. The last column is who to meet next, and who could introduce you.

### Who does this, even if it isn't their job?

People are more than their job title. An audio engineer who plays guitar has something in common with every guitarist, so each contact has a profession and a list of other things they do.

```console
$ blackbook find --does guitarist --city Seattle
Name            Profession       Also                     Job                                       City     Steps away
--------------  ---------------  -----------------------  ----------------------------------------  -------  ----------
Adam Russell    Guitarist        Writer                   Session Guitarist, Slow Lantern Studios   Seattle           1
Emily Williams  Guitarist        Video Editor, Vocalist   Touring Guitarist, The Velvet Antler      Seattle           2
Greg Hunter     Guitarist        Drummer                  Touring Guitarist, Gravel Road Presents   Seattle           3
Laura Morris    Guitarist        Audio Engineer           Touring Guitarist, Bramble Hall           Seattle           1
Oscar Price     Guitarist        Pianist                  Session Guitarist, Copperfinch Records    Seattle           1
Ryan Gomez      Guitarist                                 Session Guitarist, Juniper Static         Seattle           1
Ella Clark      Vocalist         Photographer, Guitarist  Session Vocalist, Low Orchard Publishing  Seattle           2
Ella Hill       Drummer          Guitarist                Session Drummer, Slow Lantern Studios     Seattle           1
Sofia Hamilton  Project Manager  Guitarist                Line Producer, Longwick Post              Seattle           2

9 contacts, 6 for a living
```

People who do it for a living come first. `blackbook common "Grace Parker" "Ben Hunter"` shows what two people share.

### How are two people connected?

```console
$ blackbook degrees "Grace Parker" "David Ward"
Grace Parker and David Ward are 4 steps apart.
  Grace Parker > Caleb Patel > Caleb Ward > Abby Foster > David Ward
```

### Everything else

| Command | What it does |
| --- | --- |
| `blackbook reach --company "Moth Engine"` | The easiest people to reach at a company, in a field, or in a city |
| `blackbook connectors` | The people who link everyone else |
| `blackbook stale` | Good relationships that have gone quiet |
| `blackbook categories` | How many people do each thing, for a living or otherwise |
| `blackbook stats --by city` | Where the network is strong and where it's thin, by city, industry, or profession |
| `blackbook show "Ella Clark"` | One contact and everyone they know |
| `blackbook add "New Person" --profession Drummer --knows "Sofia Garcia=3"` | Create a note |
| `blackbook log "Carlos Roberts" "Holly Hayes"` | Record how an introduction went |
| `blackbook odds` | Compare the first guesses with logged results |
| `blackbook check` | Report broken notes, dead links, and ratings that disagree |
| `blackbook web network.html --leads leads.csv` | Save the interactive map as one file that works offline |

## What the stars mean

You rate each relationship from 1 to 5. The closer two people are, the better the chance that one will help the other:

| Rating | Meaning | Chance of a yes |
| --- | --- | --- |
| 5 | Very close | 90% |
| 4 | Close | 75% |
| 3 | Friendly | 55% |
| 2 | Acquaintances | 35% |
| 1 | Barely know each other | 15% |

Every link in a chain has to work, so the chances are multiplied. Each introduction also takes 20% off, because every favor you ask for is one you can't ask for again next week. The result becomes stars:

| Stars | Meaning | Chance |
| --- | --- | --- |
| ★★★★★ | Very likely | 65% or more |
| ★★★★☆ | Good chance | 45% to 64% |
| ★★★☆☆ | Worth a try | 25% to 44% |
| ★★☆☆☆ | Long shot | 10% to 24% |
| ★☆☆☆☆ | Unlikely | Under 10% |

### Learning from real introductions

Those percentages are my first guesses. `blackbook log` records how an introduction went, and the chances move toward the results:

```console
$ blackbook odds
Relationship              First guess  Asked  Said yes  Used now
------------------------  -----------  -----  --------  --------
5 very close              90%             16        14  88%
4 close                   75%             42        32  76%
3 friendly                55%             34        19  56%
2 acquaintances           35%             11         4  36%
1 barely know each other  15%              2         0  12%
```

Each guess counts as much as ten real tries. One lucky introduction barely changes anything, and after a few dozen the results matter more than the guess. The log in `sample_vault` is made up, like everyone in it. If someone says no, the people after them are left out, because nobody found out whether they would have helped.

### Finding the best route

The best route comes from Dijkstra's algorithm, which finds the smallest *sum*. These chances need the largest *product*. Taking the negative logarithm of each chance turns one into the other, so a standard shortest-path search gives the right answer. The tests confirm it by checking every possible route in 40 small random networks.

## Note format

The file name is the person's name. Every field is optional.

```markdown
---
company: Moth Engine
role: Audio Director
profession: Audio Engineer
also: [Guitarist, Teacher]
industry: Games
city: Seattle
email: someone@example.com
skills: [sound design, testing]
topics: [synthesizers]
projects: [Copper Season]
met_on: 2025-03-08
met_at: Cedar Street Mixer
closeness: 3
last_contact: 2026-09-14
---

## Connections

- [[Rosa Morris]] (4)
- [[Anna Scott]] (5)

## Team

- Brenda (4)

## Notes

Anything here is for you. Black Book ignores it.
```

- `closeness` is how well you know them, from 1 to 5. 0 means you have not met.
- **Connections** are people they know, and how well. Writing it in one of the two notes is enough.
- **Team** lists teammates who know them. `last_contact` is the last time anyone on the team spoke with them.
- `do_not_ask: true` keeps routes from going through someone. You can still look for a route to them.
- For two people with the same name, add something to tell them apart: `Chris Lee (Everett).md`.

To get suggestions about what you have in common with someone, add a `team.yaml` file to the vault with a few details about you and your teammates:

```yaml
You:
  profession: Audio Engineer
  also: [Guitarist]
  city: Everett
  topics: [vinyl, board games]
Brenda:
  city: Seattle
  topics: [chess]
```

The links are standard `[[wiki links]]`, so the folder also opens as an [Obsidian](https://obsidian.md) vault.

## Using your own contacts

```bash
mkdir vault
export BLACKBOOK_VAULT=vault
blackbook add "First Person" --industry Music --closeness 4
```

Nothing leaves your computer. `vault/` and `private/` are in `.gitignore`, so real contacts stay out of the repo. A page saved with `blackbook web` contains everyone in the vault, so think before sharing one.

## Design decisions

- **Plain files instead of a database.** Notes can be edited anywhere and synced with any tool. A few hundred contacts load in well under a second.
- **Broken notes are skipped and reported.** A typo in one file should not stop everything, and a guess could send me to the wrong person.
- **The lower rating wins.** If two notes disagree about a relationship, assuming it is weaker is the safer mistake.
- **You are left out of the connector ranking.** Otherwise it only shows the people you already know best.
- **The map finds its own routes.** A visitor can pick any two people, which is too many pairs to work out ahead of time. The search, the suggestions, and the emails are each written once in Python and once in JavaScript. Tests check that both agree on every person for every member of the team, down to the wording.

## Limits

- A relationship has one rating, but people do not always see each other the same way.
- It can only suggest topics that somebody wrote down, and the emails come from a template. Read them over before sending.
- Friendships do not fade. `stale` shows who has gone quiet, but a quiet contact still counts as much as before.
- The log learns one chance per rating for the whole team. With more data, I would check whether some people are better at asking than others.

## Development

```bash
pytest                # the browser test also needs Node.js, and is skipped without it
ruff check .
python scripts/make_sample_vault.py /tmp/vault   # recreate the fictional contacts

# Rebuild the online map after changing the page or the sample contacts
blackbook web docs/index.html --as-of 2026-12-01 --leads sample_vault/leads.csv \
  --note "300 fictional people" --back-to https://jacksonborbon.com/
```

| File | Job |
| --- | --- |
| `src/blackbook/notes.py` | Read and validate notes |
| `src/blackbook/graph.py` | Build the network, find routes, and turn chances into stars |
| `src/blackbook/team.py` | Compare routes from everyone on the team |
| `src/blackbook/leads.py` | Read a list of leads and find the best way in to each one |
| `src/blackbook/talk.py` | Suggest what to bring up |
| `src/blackbook/emails.py` | Draft the emails and texts a route needs |
| `src/blackbook/risk.py` | Rate company relationships and suggest who to meet next |
| `src/blackbook/intros.py` | Keep the introduction log and learn from it |
| `src/blackbook/queries.py` | Name lookup, filters, categories, stale contacts |
| `src/blackbook/cli.py` | Commands and output |
| `src/blackbook/web.py` and `page/` | The interactive map |

## License

[MIT](LICENSE)
