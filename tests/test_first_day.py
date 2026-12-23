"""The first menu after the winter break, end to end: saved pages in, a fake
Telegram out, and everything that can go wrong that night. People must get
the menu once: not zero times, not twice, and not another day's."""
import datetime as dt
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import requests

import backfill
import bot
import fetch
import site_build
import story_image
from outbox import Outbox, Refused
from test_reliability import FakeTelegram, PLAN

ROOT = Path(__file__).resolve().parent.parent
REOPENS = dt.date(2027, 1, 12)  # a Tuesday, three weeks after the last menu
MAIN, PRO = 473, 410  # last posts before the break, as in the committed posted.json


def html_for(day, menu):
    """A page as uOttawa's Drupal writes it."""
    body = ""
    for station, meals in menu.items():
        body += f'<div><h4 class="headline headline--4">{station}</h4>'
        for meal, items in meals.items():
            lis = "".join(f'<li class="product-name">{i["name"]}</li>' for i in items)
            body += f'<h5 class="meal-title">{meal.capitalize()}</h5><ul>{lis}</ul>'
        body += "</div>"
    return (f'<html><script>{{"path":{{"currentQuery":{{"menu-date":"{day}"}}}}}}</script>'
            f'<input name="menu-date" value="">{body}</body>\n</html>\n')


class Site:
    """uottawa.ca: `pages` maps a day to a menu, or to a list of raw answers
    given one after another (the last one stays)."""

    def __init__(self):
        self.pages = {}

    def get(self, url, params, timeout):
        day = dt.date.fromisoformat(params["menu-date"])
        page = self.pages.get(day, {})
        if isinstance(page, list):
            page = page.pop(0) if len(page) > 1 else page[0]
        if isinstance(page, Exception):
            raise page
        resp = requests.Response()
        resp.status_code = 200
        resp.encoding = "utf-8"
        resp._content = (page if isinstance(page, str) else html_for(day, page)).encode()
        return resp


@pytest.fixture
def night(tmp_path, monkeypatch):
    """The repo as it stands on the night the hall reopens."""
    shutil.copytree(ROOT / "site" / "data", tmp_path / "site" / "data")
    for p in (tmp_path / "site" / "data").glob("20*.json"):
        if p.stem > "2026-12-22":  # keeps this test true once January's files exist
            p.unlink()
    history = {}
    for day, menu in site_build.load_days(tmp_path / "site" / "data").items():
        bot.find_special_items(menu, history, day)
    (tmp_path / "history.json").write_text(json.dumps(history))
    (tmp_path / "posted.json").write_text(json.dumps({"date": "2027-01-11", "run": "old", "warnings": [], "chats": {
        "main": {"last_id": MAIN, "sent": 0, "pending": False, "run": "old", "messages": []},
        "pro": {"last_id": PRO, "sent": 0, "pending": False, "run": "old", "messages": []}}}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot, "CHANNEL_ID_1", "A")
    monkeypatch.setattr(bot, "CHANNEL_ID_2", "B")
    monkeypatch.setattr(bot, "WARNINGS", [])
    monkeypatch.setattr("time.sleep", lambda s: None)
    site, tg = Site(), FakeTelegram()
    tg.next_id = {"A": MAIN + 1, "B": PRO + 1}
    menus = site_build.load_days(tmp_path / "site" / "data")
    site.pages[REOPENS] = menus[dt.date(2026, 12, 8)]
    site.pages[REOPENS + dt.timedelta(days=1)] = menus[dt.date(2026, 12, 9)]
    monkeypatch.setattr(bot.requests, "Session", lambda: site)
    monkeypatch.setattr(bot, "_api", tg)
    site.tg, site.dir = tg, tmp_path
    return site


def run(monkeypatch, run_id="1", day=REOPENS, **kw):
    """What one workflow run does, minus saving to GitHub."""
    monkeypatch.setenv("GITHUB_RUN_ID", run_id)
    bot.WARNINGS.clear()
    bot.main(False, day, prepare=True, **kw)
    bot.main(False, day, **kw)


def assert_posted_once(tg):
    a, b = tg.texts("A"), tg.texts("B")
    assert a and b
    assert len(set(a)) == len(a) and len(set(b)) == len(b)
    assert sum("Lunch 🌞" in t for t in a) == 1
    assert sum(t.count("🌞") for t in b) == 1


def test_a_normal_first_day_posts_once_and_does_not_call_everything_new(night, monkeypatch):
    run(monkeypatch)
    assert_posted_once(night.tg)
    # The dishes were away because the hall was closed, not because they are rare.
    note = [t for t in night.tg.texts("A") if "New/rare" in t]
    assert not note or note[0].split("New/rare today:")[1].count(",") < 5
    assert night.tg.texts("B")[0].count("✨") < 5


def test_the_second_day_does_not_call_everything_new_either(night, monkeypatch):
    run(monkeypatch)
    run(monkeypatch, "2", REOPENS + dt.timedelta(days=1))
    assert night.tg.texts("B")[-1].count("✨") < 5


def test_closed_nights_post_nothing_and_a_rerun_after_the_menu_appears_does(night, monkeypatch):
    menu, night.pages[REOPENS] = night.pages[REOPENS], {}
    run(monkeypatch)
    assert not night.tg.texts("A") and not night.tg.texts("B")
    night.pages[REOPENS] = menu
    run(monkeypatch, "2")
    assert_posted_once(night.tg)


@pytest.mark.parametrize("cut", [0.3, 0.6, 0.95])
def test_half_a_page_is_fetched_again_not_posted(night, monkeypatch, cut):
    whole = html_for(REOPENS, night.pages[REOPENS])
    night.pages[REOPENS] = [whole[:int(len(whole) * cut)], whole]
    run(monkeypatch)
    assert_posted_once(night.tg)
    # Compare whole menus: half a page still has a lunch and a dinner in it.
    menu = bot.parse_menu_from_html(whole)
    assert json.loads(Path(f"site/data/{REOPENS}.json").read_text()) == menu
    assert bot.format_station_menu(menu) in "\n\n".join(night.tg.texts("A"))


def test_a_connection_cut_mid_page_is_retried(night, monkeypatch):
    whole = html_for(REOPENS, night.pages[REOPENS])
    night.pages[REOPENS] = [requests.exceptions.ChunkedEncodingError("cut"), whole]
    run(monkeypatch)
    assert_posted_once(night.tg)


def test_a_page_for_another_day_is_never_posted(night, monkeypatch):
    old = html_for(REOPENS - dt.timedelta(days=1), night.pages[REOPENS])
    night.pages[REOPENS] = [old]
    with pytest.raises(fetch.BadPage):
        run(monkeypatch)
    assert not night.tg.texts("A")


def without(menu, meal):
    return {s: {m: i for m, i in meals.items() if m != meal} for s, meals in menu.items()}


def test_a_missing_meal_is_looked_up_twice_then_posted_without_it(night, monkeypatch):
    full = night.pages[REOPENS]
    bot.save_site_data([(REOPENS, full)])  # published and saved on an earlier night
    night.pages[REOPENS] = [html_for(REOPENS, without(full, "dinner")), html_for(REOPENS, full)]
    run(monkeypatch)
    assert "Dinner" in "".join(night.tg.texts("A"))


def test_a_meal_that_stays_missing_reaches_the_owner(night, monkeypatch):
    full = night.pages[REOPENS]
    bot.save_site_data([(REOPENS, full)])
    night.pages[REOPENS] = without(full, "dinner")
    run(monkeypatch)
    assert_posted_once(night.tg)
    assert "dinner disappeared" in json.loads(Path("status.json").read_text())["warnings"][0]


@pytest.mark.parametrize("sent", range(4))
def test_a_runner_that_dies_while_posting_neither_doubles_nor_skips(night, monkeypatch, sent):
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    bot.main(False, REOPENS, prepare=True)
    saved_on_github = Path("posted.json").read_text()
    night.tg.script = ["ok"] * sent + [KeyboardInterrupt()]
    try:
        bot.main(False, REOPENS)
    except KeyboardInterrupt:
        pass
    night.tg.script = []
    Path("posted.json").write_text(saved_on_github)  # the runner's own copy is gone
    run(monkeypatch, "2")
    assert_posted_once(night.tg)


def test_the_next_day_never_overwrites_posts_a_dead_runner_did_not_record(night, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ID", "1")
    bot.main(False, REOPENS, prepare=True)
    saved_on_github = Path("posted.json").read_text()
    bot.main(False, REOPENS)
    before = night.tg.texts("A")
    Path("posted.json").write_text(saved_on_github)
    night.tg.script = ["unheard"]
    run(monkeypatch, "2", REOPENS + dt.timedelta(days=1))
    after = night.tg.texts("A")
    assert after[:len(before)] == before and len(after) > len(before)


@pytest.mark.parametrize("drop", ["lost", "unheard"])
def test_the_very_first_message_can_be_dropped(night, monkeypatch, drop):
    night.tg.script = [drop]
    run(monkeypatch)
    assert_posted_once(night.tg)


def test_a_long_rate_limit_only_delays(night, monkeypatch):
    slept = []
    monkeypatch.setattr("outbox.time.sleep", slept.append)
    night.tg.script = [Refused("sendMessage", 429, "Too Many Requests", 45)] * 2
    box = Outbox("posted.json", night.tg, {"main": "A", "pro": "B"}, sleep=slept.append)
    box.plan(REOPENS, PLAN, [])
    box.flush()
    assert night.tg.texts("A") == PLAN["main"] and slept == [45, 45]


def test_one_blocked_channel_does_not_silence_the_other(night, monkeypatch):
    night.tg.script = [Refused("sendMessage", 403, "bot was kicked")]
    with pytest.raises(Refused):
        run(monkeypatch)
    assert night.tg.texts("B") and not night.tg.texts("A")


def test_a_forced_overview_goes_out_once(night, monkeypatch):
    run(monkeypatch)
    n = len(night.tg.texts("A"))
    run(monkeypatch, "2", force_overview=True)
    assert len(night.tg.texts("A")) > n


@pytest.mark.parametrize("utc, day", [
    ("2027-01-12T04:17", "2027-01-12"),
    ("2027-01-12T13:40", "2027-01-12"),  # GitHub nine hours late
    ("2027-03-14T04:17", "2027-03-14"),  # clocks go forward that night
    ("2027-03-15T04:17", "2027-03-15"),
    ("2026-11-01T04:17", "2026-11-01"),  # and back
    ("2026-11-02T04:17", "2026-11-02"),
])
def test_the_clock_change_does_not_shift_the_day(utc, day):
    now = dt.datetime.fromisoformat(utc).replace(tzinfo=dt.timezone.utc)
    assert bot.menu_date(now).isoformat() == day


def test_the_website_survives_a_picture_that_does_not_fit(night, monkeypatch, capsys):
    monkeypatch.setattr(story_image, "render_story", lambda *a: 1 / 0)
    site_build.build(Path("site/data"), Path("_site"), dt.date(2026, 12, 22))
    assert (Path("_site") / "index.html").exists()
    assert "::warning::" in capsys.readouterr().out


def test_a_menu_that_vanishes_keeps_its_page_with_a_note(night):
    data = Path("site/data")
    bot.save_site_data([(REOPENS, night.pages[REOPENS])])
    night.pages[REOPENS] = {}
    night.headers = {}
    backfill.main(["--start", str(REOPENS), "--end", str(REOPENS), "--out", str(data), "--force"])
    assert str(REOPENS) in json.loads((data / "stale.json").read_text())


# -- saving to GitHub -------------------------------------------------------
def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def test_saving_works_when_someone_pushed_during_the_run(tmp_path):
    hub, person, runner = tmp_path / "hub", tmp_path / "person", tmp_path / "runner"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", "hub")
    git(tmp_path, "clone", "-q", "hub", "person")
    git(person, "checkout", "-q", "-B", "main")

    def push(text):
        (person / "posted.json").write_text(text)
        (person / "README.md").write_text(text)
        git(person, "add", ".")
        git(person, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", text)
        git(person, "push", "-q", "origin", "main")

    push("one\n")
    push("two\n")
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{hub}", "runner")  # as actions/checkout does
    push("three\n")
    (runner / "posted.json").write_text("this run\n")
    subprocess.run([str(ROOT / ".github" / "save.sh")], cwd=runner, check=True, timeout=60)
    assert git(hub, "show", "main:posted.json") == "this run\n"
    assert git(hub, "show", "main:README.md") == "three\n"
