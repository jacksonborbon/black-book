import pytest

from blackbook.cli import main
from blackbook.intros import load_log
from blackbook.notes import load_vault


@pytest.fixture
def vault(write_note):
    write_note(
        "Ana Birch",
        "industry: Music\ncompany: Acme\nprofession: Producer\nalso: [Guitarist]\n"
        "closeness: 5\nlast_contact: 2026-01-01",
        ["[[Ben Gray]] (5)"],
    )
    write_note(
        "Ben Gray",
        "industry: Games\ncompany: Acme\nprofession: Guitarist\ncloseness: 1\n"
        "last_contact: 2026-11-01",
        team=["Brenda (4)"],
    )
    return write_note("Cy Price", "industry: Games")


@pytest.fixture
def run(vault, capsys):
    def call(*args):
        code = main(["--vault", str(vault), *args])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return call


def test_path_prefers_the_introduction(run):
    code, out, _ = run("path", "ben")
    assert code == 0
    assert "1. You > Ana Birch > Ben Gray" in out
    assert "★★★★☆ good chance (65%)" in out
    assert "You and Ana Birch: very close" in out
    assert "(both: Guitarist)" in out
    assert "You have met Ben Gray, but an introduction gives you a better chance" in out


def test_path_can_avoid_someone(run):
    _, out, _ = run("path", "ben", "--avoid", "ana")
    assert "1. You > Ben Gray" in out
    assert "★★☆☆☆ long shot (15%)" in out


def test_path_with_no_route(run):
    code, out, _ = run("path", "Cy Price")
    assert code == 0
    assert "No route found" in out


def test_path_mentions_someone_you_have_asked_a_lot(run):
    for day in ("2026-10-01", "2026-10-15", "2026-11-01"):
        assert run("log", "ana", "ben", "--date", day)[0] == 0
    assert "asked Ana Birch for help 3 times" in run("path", "ben", "--as-of", "2026-11-20")[1]
    assert "for help" not in run("path", "ben", "--as-of", "2027-06-01")[1]


def test_degrees(run):
    assert "Ben Gray is 1 step from you." in run("degrees", "ben")[1]
    assert "Ana Birch and Ben Gray are 1 step apart." in run("degrees", "ana", "ben")[1]
    assert "Nothing connects you to Cy Price yet." in run("degrees", "cy")[1]


def test_degrees_shows_when_you_are_the_only_link(run, write_note):
    write_note("Dee Oakes", "closeness: 3\nlast_contact: 2026-01-01")
    _, out, _ = run("degrees", "ana", "dee")
    assert "Nothing connects Ana Birch and Dee Oakes without you." in out
    assert "Ana Birch > You > Dee Oakes" in out


def test_team(run):
    _, out, _ = run("team", "ben")
    assert out.index("Brenda") < out.index("You")
    assert "★★★★★   (already met)" in out
    assert "Brenda" in run("team")[1]


def test_risk(run):
    _, out, _ = run("risk", "--as-of", "2026-12-01")
    assert "Acme" in out
    assert "0 high, 0 medium, 1 low" in out
    assert "quiet for 212 days" in run("risk", "--as-of", "2027-06-01")[1]


def test_reach_lists_only_people_with_a_route(run):
    _, out, _ = run("reach", "--industry", "games")
    assert "Ben Gray" in out and "Cy Price" not in out
    assert "1 of 2 matches" in out


def test_find_puts_professionals_first_and_shows_steps(run):
    _, out, _ = run("find", "--does", "guitarist")
    assert out.index("Ben Gray") < out.index("Ana Birch")
    assert "2 contacts, 1 for a living" in out


@pytest.mark.parametrize("sort", ["name", "profession", "company", "closeness", "steps"])
def test_every_sort_works(run, sort):
    code, out, _ = run("find", "--sort", sort)
    assert code == 0
    assert "3 contacts" in out


def test_common_says_who_does_it_for_a_living(run):
    assert "Guitarist (Ben Gray for a living)" in run("common", "ana", "ben")[1]


def test_stale(run):
    _, out, _ = run("stale", "--as-of", "2026-12-01")
    assert "Ana Birch" in out and "334" in out and "Ben Gray" not in out


@pytest.mark.parametrize(
    "args",
    [
        ("stats",),
        ("stats", "--by", "city"),
        ("connectors",),
        ("categories",),
        ("odds",),
        ("show", "ana"),
        ("check",),
    ],
)
def test_commands_run_and_print_something(run, args):
    code, out, err = run(*args)
    assert code == 0
    assert out.strip() and not err


@pytest.mark.parametrize(
    "args",
    [
        ("stats",),
        ("team",),
        ("risk",),
        ("connectors",),
        ("categories",),
        ("find",),
        ("stale",),
        ("odds",),
    ],
)
def test_an_empty_vault_is_not_a_crash(tmp_path, capsys, args):
    assert main(["--vault", str(tmp_path), *args]) == 0
    assert capsys.readouterr().out.strip()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("path", "nobody"), "no contact named"),
        (("path", "ben", "--avoid", "ben"), "cannot avoid"),
        (("reach",), "say who you want"),
        (("common", "ana", "ana"), "same person"),
        (("degrees", "ana", "ana"), "same person"),
        (("log", "ana", "cy"), "no note says that Ana Birch knows Cy Price"),
        (("log", "ana", "--asked-by", "Zed"), "not on the team"),
        (("add", "Ana Birch"), "already has a note"),
        (("talk", "ana", "--asked-by", "Zed"), "not on the team"),
        (("leads", "nowhere.csv"), "nowhere.csv"),
        (("web", "page.html", "--back-to", "javascript:alert(1)"), "web address"),
        (("add", "../escape"), "cannot be used as a file name"),
        (("add", "New Person", "--knows", "ana"), "should look like"),
    ],
)
def test_mistakes_get_a_clear_message(run, args, message):
    code, _, err = run(*args)
    assert code == 2
    assert message in err


def test_log_records_a_teammates_ask_and_moves_the_odds(run, vault):
    code, out, _ = run("log", "ben", "--asked-by", "brenda", "--stopped-at", "ben")
    assert code == 0
    assert "close: 68% (was 75%)" in out
    assert [(s.first, s.second, s.worked) for s in load_log(vault)] == [
        ("Brenda", "Ben Gray", False)
    ]
    assert "68%" in run("odds")[1]


def test_add_writes_a_note_that_loads(run, vault):
    code, _, _ = run(
        "add",
        "Dee Oakes",
        "--profession",
        "Drummer",
        "--also",
        "Teacher",
        "--closeness",
        "4",
        "--knows",
        "cy=3",
    )
    assert code == 0
    loaded = load_vault(vault)
    assert not loaded.problems
    assert loaded.contacts["Dee Oakes"].categories == ("Drummer", "Teacher")
    assert "You > Dee Oakes > Cy Price" in run("path", "cy")[1]


def test_check_fails_when_a_note_is_broken(run, write_note):
    write_note("Broken", "closeness: 50")
    code, out, _ = run("check")
    assert code == 1
    assert "Broken.md" in out
    assert "Skipped 1 note" in run("stats")[2]


def test_leads_says_who_asks_and_who_has_no_way_in(run, tmp_path):
    path = tmp_path / "leads.csv"
    path.write_text("Name,Company\nBen Gray,Acme\nNew Person,Acme\n,Elsewhere\n", "utf-8")
    code, out, _ = run("leads", str(path))
    assert code == 0
    assert "2 of 3 leads have a way in." in out
    assert "Ana Birch (at Acme)" in out and "nobody there yet" in out


def test_talk_and_email_follow_the_best_route(run):
    _, out, _ = run("talk", "ben", "--as-of", "2026-12-01")
    assert "Asking Ana Birch" in out and "Ana and Ben are both guitarists." in out
    _, out, _ = run("email", "ben", "--about", "a tour", "--as-of", "2026-12-01")
    assert out.count("To: ") == 2
    assert "putting us back in touch" in out and "about a tour" in out
    assert "No route" in run("email", "cy")[1]


def test_a_saved_address_goes_on_the_email(run, write_note):
    write_note("Dee Oakes", "closeness: 4\nemail: dee@example.com\nlast_contact: 2026-11-01")
    assert "To: Dee Oakes <dee@example.com>" in run("email", "dee")[1]
    assert "--- Email 1 of 1 ---" in run("email", "dee")[1]
    assert "--- Text 1 of 1 ---" in run("email", "dee", "--text")[1]


def test_missing_vault(capsys):
    assert main(["--vault", "nowhere", "stats"]) == 2
    assert "no such folder" in capsys.readouterr().err


def test_web_saves_a_page(run, tmp_path):
    output = tmp_path / "network.html"
    code, out, _ = run("web", str(output), "--note", "Tests & <things>")
    assert code == 0
    assert "only share it if that is all right" in out
    page = output.read_text("utf-8")
    assert '"leads":[]' in page
    assert 'id="back"' not in page
    assert "Ana Birch" in page and "Tests &amp; &lt;things&gt;" in page
    assert "{{" not in page


def test_web_can_link_back_to_a_site(run, tmp_path):
    output = tmp_path / "network.html"
    run("web", str(output), "--back-to", 'https://example.com/?a=1&b="2"')
    page = output.read_text("utf-8")
    assert 'href="https://example.com/?a=1&amp;b=&quot;2&quot;"' in page


def test_nobody_is_left_without_a_way_to_send_it(run, write_note):
    write_note("Dee Oakes", "closeness: 4\nlast_contact: 2026-11-01")
    out = run("email", "dee")[1]
    assert "--- Text 1 of 1 ---" in out
    assert "There's no email saved for Dee" in out
