import datetime as dt
import json

import pytest
import requests

import backfill
import bot
import fetch
import site_build
from outbox import Outbox, Refused, Unsure

DAY = dt.date(2026, 12, 8)
NO_SLEEP = {"sleep": lambda s: None}


class FakeTelegram:
    """Channels that really hold messages. `script` says how each send goes:
    "ok", "lost" (dies before arriving), "unheard" (arrives, answer dies),
    or an exception."""

    def __init__(self, script=(), start=100):
        self.script = list(script)
        self.posts = {"A": {}, "B": {}}
        self.next_id = {"A": start, "B": start}

    def put(self, chat, text):
        self.posts[chat][self.next_id[chat]] = text
        self.next_id[chat] += 1
        return self.next_id[chat] - 1

    def __call__(self, method, payload):
        chat = payload["chat_id"]
        if method == "editMessageText":
            old = self.posts[chat].get(payload["message_id"])
            if old is None:
                raise Refused(method, 400, "message to edit not found")
            if old.startswith("human"):
                raise Refused(method, 400, "message can't be edited")
            assert old == payload["text"], "the probe overwrote one of our own posts"
            raise Refused(method, 400, "message is not modified")
        how = self.script.pop(0) if self.script else "ok"
        if isinstance(how, BaseException):
            raise how
        if how == "lost":
            raise requests.ConnectionError("reset")
        message_id = self.put(chat, payload["text"])
        if how == "unheard":
            raise requests.ReadTimeout("no answer")
        return {"message_id": message_id}

    def texts(self, chat):
        return list(self.posts[chat].values())


def box(tmp_path, tg):
    return Outbox(tmp_path / "posted.json", tg, {"main": "A", "pro": "B"}, **NO_SLEEP)


PLAN = {"main": ["m1", "m2", "m3"], "pro": ["p1", "p2"]}


@pytest.mark.parametrize("drop", ["lost", "unheard"])
@pytest.mark.parametrize("at", [1, 2, 4])
def test_a_drop_neither_doubles_nor_skips(tmp_path, drop, at):
    tg = FakeTelegram(["ok"] * at + [drop])
    out = box(tmp_path, tg)
    out.plan(DAY, PLAN, [])
    out.flush()
    assert tg.texts("A") == PLAN["main"]
    assert tg.texts("B") == PLAN["pro"]


def test_a_rerun_continues_a_killed_run_and_then_has_nothing_to_do(tmp_path):
    tg = FakeTelegram(["ok", "ok", KeyboardInterrupt()])
    first = box(tmp_path, tg)
    first.plan(DAY, PLAN, [])
    with pytest.raises(KeyboardInterrupt):
        first.flush()
    assert box(tmp_path, tg).flush() == 3
    assert (tg.texts("A"), tg.texts("B")) == (PLAN["main"], PLAN["pro"])
    assert box(tmp_path, tg).flush() == 0


def test_someone_elses_post_in_between_does_not_hide_ours(tmp_path):
    tg = FakeTelegram()
    out = box(tmp_path, tg)
    out.plan(DAY, {"main": ["m1"], "pro": []}, [])
    out.flush()
    tg.put("A", "human says hi")
    tg.script = ["unheard"]
    out.plan(DAY + dt.timedelta(days=1), {"main": ["n1"], "pro": []}, [])
    out.flush()
    assert tg.texts("A") == ["m1", "human says hi", "n1"]


def test_yesterdays_unconfirmed_post_is_settled_before_todays(tmp_path):
    tg = FakeTelegram(["ok"])
    out = box(tmp_path, tg)
    out.plan(DAY, {"main": ["m1", "m2"], "pro": []}, [])
    out.flush()
    out.state["chats"]["main"].update(sent=1, last_id=100, pending=True)  # as if m2's answer was lost
    tg.script = ["unheard"]
    out.plan(DAY + dt.timedelta(days=1), {"main": ["n1"], "pro": []}, [])
    out.flush()  # FakeTelegram asserts that no probe touches m2 with n1's text
    assert tg.texts("A") == ["m1", "m2", "n1"]


def test_without_a_known_id_it_stops_instead_of_guessing(tmp_path):
    tg = FakeTelegram(["unheard"])
    out = box(tmp_path, tg)
    out.plan(DAY, PLAN, [])
    with pytest.raises(Unsure):
        out.flush()
    assert tg.texts("A") == ["m1"]


def test_flood_wait_is_honoured_and_a_bad_request_is_not_repeated(tmp_path):
    slept = []
    tg = FakeTelegram([Refused("sendMessage", 429, "slow down", 7)])
    out = Outbox(tmp_path / "posted.json", tg, {"main": "A"}, sleep=slept.append)
    out.plan(DAY, {"main": ["m1"]}, [])
    out.flush()
    assert (slept, tg.texts("A")) == ([7], ["m1"])
    tg.script = [Refused("sendMessage", 400, "can't parse entities")]
    out.plan(DAY, {"main": ["bad"]}, [])
    with pytest.raises(Refused):
        out.flush()
    assert out.state["chats"]["main"]["pending"] is False


def test_the_public_file_holds_no_channel_id(tmp_path):
    out = Outbox(tmp_path / "posted.json", FakeTelegram(), {"main": "-100777", "pro": "-100888"})
    out.plan(DAY, PLAN, [])
    assert "-100" not in (tmp_path / "posted.json").read_text(encoding="utf-8")


# -- the whole bot ----------------------------------------------------------
MENU = {"The Grill": {"lunch": [{"name": "Beef stew", "tags": []}]}}


@pytest.fixture
def bot_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot, "CHANNEL_ID_1", "A")
    monkeypatch.setattr(bot, "CHANNEL_ID_2", "B")
    monkeypatch.setattr(bot, "WARNINGS", [])
    monkeypatch.setattr("outbox.time.sleep", lambda s: None)
    monkeypatch.setattr(bot, "fetch_menu", lambda session, day: MENU)
    return tmp_path


def test_running_the_bot_twice_posts_once(bot_dir, monkeypatch):
    tg = FakeTelegram()
    monkeypatch.setattr(bot, "_api", tg)
    bot.main(False, DAY)
    before = (tg.texts("A"), tg.texts("B"))
    assert all(before)
    bot.main(False, DAY)
    assert (tg.texts("A"), tg.texts("B")) == before
    assert json.loads((bot_dir / "status.json").read_text())["menu_date"] == DAY.isoformat()


def test_one_dead_page_does_not_cancel_mondays_overview(bot_dir, monkeypatch):
    monday, dead, unsaved = (dt.date(2026, 12, d) for d in (7, 9, 10))
    bot.save_site_data([(dead, {"The Grill": {"lunch": [{"name": "Saved chicken", "tags": []}]}})])

    def fetch_menu(session, day):
        if day in (dead, unsaved):
            raise requests.ReadTimeout("slow")
        return MENU

    monkeypatch.setattr(bot, "fetch_menu", fetch_menu)
    tg = FakeTelegram()
    monkeypatch.setattr(bot, "_api", tg)
    bot.main(False, monday)
    assert "Saved chicken" in "".join(tg.texts("A"))
    # status.json warnings reach the owner as "uOttawa renamed something"; this is not that
    assert json.loads((bot_dir / "status.json").read_text())["warnings"] == []


# -- fetching ---------------------------------------------------------------
class Page:
    def __init__(self, status=200):
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class Session:
    def __init__(self, *answers):
        self.answers = list(answers)

    def get(self, *a, **kw):
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_get_retries_timeouts_and_server_errors_with_growing_waits(monkeypatch):
    slept = []
    monkeypatch.setattr(fetch.time, "sleep", slept.append)
    page = Page()
    assert fetch.get(Session(requests.ReadTimeout("slow"), Page(503), page), "u", {}) is page
    assert slept == list(fetch.BACKOFF_S)
    with pytest.raises(requests.ReadTimeout):
        fetch.get(Session(*[requests.ReadTimeout("slow")] * 3), "u", {})


def test_get_does_not_repeat_a_404(monkeypatch):
    monkeypatch.setattr(fetch.time, "sleep", lambda s: pytest.fail("slept"))
    with pytest.raises(requests.HTTPError):
        fetch.get(Session(Page(404)), "u", {})


def run_backfill(monkeypatch, out, dead, days=5):
    asked = []

    def fetch_menu(day, session):
        asked.append(day)
        if day in dead:
            raise requests.ReadTimeout("slow")
        return MENU

    monkeypatch.setattr(backfill, "fetch_menu", fetch_menu)
    monkeypatch.setattr(backfill.time, "sleep", lambda s: None)
    end = DAY + dt.timedelta(days=days - 1)
    code = backfill.main(["--start", str(DAY), "--end", str(end), "--out", str(out), "--force"])
    return code, asked


def test_a_failed_page_keeps_its_last_copy_and_says_so_until_it_loads(tmp_path, monkeypatch):
    data, dead = tmp_path / "data", DAY + dt.timedelta(days=1)
    assert run_backfill(monkeypatch, data, set())[0] == 0
    assert run_backfill(monkeypatch, data, {dead})[0] == 0  # the night goes on

    site_build.build(data, tmp_path / "site", DAY)
    page = (tmp_path / "site" / "day" / str(dead) / "index.html").read_text(encoding="utf-8")
    assert 'class="stale"' in page and "Beef stew" in page
    today = (tmp_path / "site" / "day" / str(DAY) / "index.html").read_text(encoding="utf-8")
    assert 'class="stale"' not in today
    assert 'class="stale"' in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")

    run_backfill(monkeypatch, data, set())
    assert json.loads((data / "stale.json").read_text()) == {}


def test_a_dead_site_is_given_up_on_and_fails_the_step(tmp_path, monkeypatch):
    everything = {DAY + dt.timedelta(days=i) for i in range(10)}
    code, asked = run_backfill(monkeypatch, tmp_path, everything, days=10)
    assert code == 1
    assert len(asked) == backfill.GIVE_UP_AFTER
