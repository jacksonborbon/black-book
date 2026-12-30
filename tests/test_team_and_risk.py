from datetime import date

from blackbook.notes import ME
from blackbook.risk import assess
from blackbook.team import coverage, members, who_should_ask

TODAY = date(2026, 12, 1)
RECENT = date(2026, 11, 1)


def test_members_lists_you_first(people):
    contacts = people(Ana=(1, {}, {"team": {"Theo": 2, "Brenda": 3}}), Ben=(0, {}))
    assert members(contacts) == [ME, "Brenda", "Theo"]


def test_who_should_ask_ranks_by_score_and_keeps_people_with_no_route(people):
    contacts = people(
        Ana=(2, {"Cy": 5}, {"team": {"Brenda": 5}}), Ben=(0, {}, {"team": {"Theo": 5}}), Cy=(0, {})
    )
    ranked = who_should_ask(contacts, "Cy")
    assert [name for name, _ in ranked] == ["Brenda", ME, "Theo"]
    assert ranked[0][1].people == ("Brenda", "Ana", "Cy")
    assert ranked[2][1] is None


def test_coverage_counts_what_only_one_person_brings(people):
    contacts = people(
        Ana=(4, {}, {"team": {"Brenda": 4}, "industry": "Music"}),
        Ben=(0, {}, {"team": {"Brenda": 3}, "industry": "Games"}),
        Cy=(0, {}, {"team": {"Brenda": 1}, "industry": "Games"}),
    )
    you, brenda = coverage(contacts)
    assert (you.member, you.knows, you.only_link, you.strongest) == (ME, 1, 0, "Music")
    assert (brenda.member, brenda.knows, brenda.only_link, brenda.strongest) == (
        "Brenda",
        3,
        2,
        "Games",
    )


def rate(contacts, **options):
    return {account.company: account for account in assess(contacts, TODAY, **options)}


def works_at(company, last_contact=RECENT, **team):
    return {"company": company, "last_contact": last_contact, "team": team}


def test_an_account_with_shared_recent_contacts_is_low_risk(people):
    contacts = people(Ana=(4, {}, works_at("Acme")), Ben=(0, {}, works_at("Acme", Brenda=3)))
    account = rate(contacts)["Acme"]
    assert (account.level, account.reasons) == ("Low", ())
    assert account.holders == ("Brenda", ME)


def test_each_weakness_raises_the_risk(people):
    contacts = people(
        One=(4, {}, works_at("Only one teammate")),
        Two=(4, {}, works_at("Only one teammate")),
        Three=(4, {}, works_at("Only one contact")),
        Four=(0, {}, works_at("Only one contact")),
        Five=(2, {}, works_at("Barely known")),
        Six=(4, {}, works_at("Shared but quiet", date(2026, 1, 1), Brenda=4)),
        Seven=(4, {}, works_at("Shared but quiet", date(2026, 2, 1))),
    )
    accounts = rate(contacts)
    assert accounts["Only one teammate"].reasons == ("all through you",)
    assert accounts["Only one teammate"].level == "Medium"
    assert accounts["Only one contact"].reasons == ("only Three", "all through you")
    assert accounts["Only one contact"].level == "High"
    assert accounts["Barely known"].reasons == ("no good contact",)
    assert accounts["Barely known"].level == "High"
    assert accounts["Shared but quiet"].reasons == ("quiet for 303 days",)
    assert rate(contacts, quiet_after=400)["Shared but quiet"].reasons == ()


def test_companies_nobody_has_reached_are_not_accounts(people):
    assert rate(people(Ana=(0, {}, {"company": "Acme"}), Ben=(3, {}))) == {}


def test_the_backup_contact_is_the_best_new_relationship_from_anyone(people):
    contacts = people(
        Ana=(4, {"Ben": 2, "Cy": 5, "Dee": 5}, works_at("Acme", Brenda=5)),
        Ben=(0, {}, {"company": "Acme"}),
        Cy=(0, {}, {"company": "Acme"}),
        Dee=(0, {}, {"company": "Acme", "do_not_ask": True}),
    )
    assert rate(contacts)["Acme"].backup.people == ("Brenda", "Ana", "Cy")


def test_riskiest_accounts_come_first(people):
    contacts = people(
        Ana=(4, {}, works_at("Safe", Brenda=4)),
        Ben=(4, {}, works_at("Safe")),
        Cy=(1, {}, works_at("Shaky")),
    )
    assert [account.company for account in assess(contacts, TODAY)] == ["Shaky", "Safe"]
