"""
Daily run: fetch the dining hall menu, post it to both channels.
Mondays also get the next two weeks first (each day an expandable,
collapsed quote).

Manual test: python bot.py --dry-run [--date 2026-12-07]
"""
import argparse
import datetime
import json
import os
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import fetch
from backfill import mark_stale
from outbox import Outbox, Refused
from parser import parse_menu_from_html
from formatter import format_station_menu, is_blacklisted, STATION_EMOJI, TAG_EMOJI, _station_key
from history import load_history, save_history, find_special_items
from site_build import load_days

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL") or "https://www.uottawa.ca/campus-life/eat-campus/dining-hall/menu"
HISTORY_FILE = os.getenv("HISTORY_FILE", "history.json")
STATUS_FILE = Path("status.json")  # read by the owner's daily watcher
SITE_DATA = Path("site/data")
OUTBOX_FILE = Path("posted.json")  # what went out today, so a rerun continues

TELEGRAM_MAX_LEN = 4096
SECOND_LOOK_S = 60
OTTAWA = ZoneInfo("America/Toronto")

FULL = dict()
PRO = dict(
    remove_blacklisted=True,
    remove_vegetarian=True,
    meat_only=True,
    meals_to_include="lunch,dinner",
    compact=True,
    pro_marks=True,
)


def menu_date(now: datetime.datetime | None = None) -> datetime.date:
    """The day the run is for. Cron fires around midnight Ottawa time
    (23:17 EST / 00:17 EDT); +3h lands on the upcoming day either way, and
    a run GitHub delays by hours still picks the same day."""
    now = now or datetime.datetime.now(OTTAWA)
    return (now.astimezone(OTTAWA) + datetime.timedelta(hours=3)).date()


def fetch_menu(session: requests.Session, day: datetime.date):
    text = fetch.menu_page(session, TARGET_URL, day)
    menu = parse_menu_from_html(text)
    check_page(text, menu, day)
    return menu


def meals_of(menu: dict) -> set:
    return {meal for meals in menu.values() for meal, items in meals.items() if items}


def saved_menu(day: datetime.date) -> dict:
    path = SITE_DATA / f"{day.isoformat()}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fetch_today(session: requests.Session, day: datetime.date) -> dict:
    """A meal that was on the page on an earlier night and is gone now may be
    a glitch: look twice, then believe the page and tell the owner."""
    menu = fetch_menu(session, day)
    gone = meals_of(saved_menu(day)) - meals_of(menu)
    if gone:
        print(f"{day}: no {', '.join(sorted(gone))} on the page any more, looking again in {SECOND_LOOK_S}s")
        time.sleep(SECOND_LOOK_S)
        menu = fetch_menu(session, day)
        gone = meals_of(saved_menu(day)) - meals_of(menu)
        if gone:
            WARNINGS.append(f"{day}: {', '.join(sorted(gone))} disappeared from the menu page"
                            + ("" if menu else ", so nothing was posted for that day"))
    return menu


def fetch_coming_day(session: requests.Session, day: datetime.date) -> dict:
    """For the overview: a page that won't load falls back to the copy saved
    on an earlier night, rather than cancelling today's post."""
    try:
        return fetch_menu(session, day)
    except requests.RequestException as e:
        saved = saved_menu(day)
        print(f"overview: {day} would not load ({e}), "
              + ("used the copy saved earlier" if saved else "left out"))
        return saved


class PageChanged(RuntimeError):
    """uOttawa changed the page so the scraper no longer understands it."""


WARNINGS: list[str] = []


def check_page(html_text: str, menu: dict, day: datetime.date) -> None:
    """A closed day (holiday, break) still has the date picker and parses
    to nothing; a redesign loses the picker, or keeps item markup the
    parser no longer reads. Renamed stations and new tag wording don't
    break anything, they just lose their emoji, so they only warn."""
    if 'name="menu-date"' not in html_text:
        raise PageChanged(f"{day}: the menu page has no date picker any more")
    if not menu and "product-name" in html_text:
        raise PageChanged(f"{day}: page lists items but the parser found none")
    known_stations = set(STATION_EMOJI) | {"pure"}
    for station, meals in menu.items():
        if _station_key(station) not in known_stations:
            WARNINGS.append(f"new station name {station!r} ({day})")
        for items in meals.values():
            for it in items:
                for tag in it["tags"]:
                    if tag not in TAG_EMOJI:
                        WARNINGS.append(f"new diet tag {tag!r} ({day})")


def write_status(day: datetime.date) -> None:
    """Warnings for the watcher; a failed or missing run it sees on its own."""
    STATUS_FILE.write_text(json.dumps({
        "menu_date": day.isoformat(),
        "warnings": sorted(set(WARNINGS)),
    }, indent=1) + "\n", encoding="utf-8")


def overview_days(day: datetime.date) -> list[datetime.date]:
    """Mondays: the next two weeks (uOttawa publishes ~2.5 weeks ahead)."""
    if day.weekday() == 0:
        return [day + datetime.timedelta(days=i) for i in range(14)]
    return []


def by_week(days: list[datetime.date]) -> list[list[datetime.date]]:
    """Group days by their Monday, so each week gets its own message."""
    weeks: dict[datetime.date, list[datetime.date]] = {}
    for d in days:
        weeks.setdefault(d - datetime.timedelta(days=d.weekday()), []).append(d)
    return list(weeks.values())


def tg_len(text: str) -> int:
    """Telegram measures length in UTF-16 units: most emoji count 2.
    Markup tags are counted too, which errs on the safe side."""
    return len(text.encode("utf-16-le")) // 2


def pack(blocks: list[str], sep: str = "\n", limit: int = TELEGRAM_MAX_LEN) -> list[str]:
    """Greedily join blocks (each balanced HTML) into as few messages as fit
    Telegram's length limit. A single block over the limit loses its last
    lines, never a closing tag."""
    out: list[str] = []
    cur = ""
    for block in blocks:
        if tg_len(block) > limit:
            block = _cut_lines(block, limit)
        joined = f"{cur}{sep}{block}" if cur else block
        if tg_len(joined) <= limit:
            cur = joined
        else:
            out.append(cur)
            cur = block
    if cur:
        out.append(cur)
    return out


def _cut_lines(text: str, limit: int) -> str:
    marker = "\n…(truncated)"
    closing = "</blockquote>" if text.endswith("</blockquote>") else ""
    lines = text.splitlines()
    while lines and tg_len("\n".join(lines) + marker + closing) > limit:
        lines.pop()
    return "\n".join(lines) + marker + closing


def overview_blocks(menus: list[tuple[datetime.date, dict]], opts: dict, new_by_day: dict) -> list[str]:
    blocks = []
    for day, menu in menus:
        # Breakfast barely changes day to day; leaving it out keeps the
        # main channel's week at ~4 messages instead of 7.
        body = format_station_menu(menu, **{
            **opts, "compact": True, "meals_to_include": "lunch,dinner",
            "bar_titles_only": opts is FULL,
            "new_items": new_by_day.get(day, ()),
        })
        if not body:
            continue
        head = f"<b>{day.strftime('%a %b')} {day.day}</b>"
        blocks.append(f"<blockquote expandable>{head}\n{body}</blockquote>")
    return blocks


def _api(method: str, payload: dict) -> dict:
    resp = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}", json=payload, timeout=20)
    if not resp.ok:  # fail the job loudly instead of a green run with no post
        try:
            retry_after = resp.json().get("parameters", {}).get("retry_after", 0)
        except ValueError:
            retry_after = 0
        raise Refused(method, resp.status_code, resp.text, retry_after)
    return resp.json()["result"]


def send(chat_id: str, text: str) -> int:
    result = _api("sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    })
    return result["message_id"]


def delete(chat_id: str, message_id: int) -> None:
    _api("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


def save_site_data(menus: list[tuple[datetime.date, dict]]) -> None:
    """One JSON file per day for the GitHub Pages site and its archive."""
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    for day, menu in menus:
        if menu:
            (SITE_DATA / f"{day.isoformat()}.json").write_text(
                json.dumps(menu, ensure_ascii=False, indent=1), encoding="utf-8")


def main(dry_run: bool, day: datetime.date, delete_after: int = 0, force_overview: bool = False,
         prepare: bool = False) -> None:
    """prepare: only write today's messages to posted.json, so the workflow can
    save them to GitHub before anything is sent; the next call sends them.
    delete_after > 0 is a test post: sent for real, deleted after that
    many seconds, and history.json / site data left untouched."""
    test = dry_run or delete_after > 0
    outbox = Outbox(OUTBOX_FILE, _api, {"main": CHANNEL_ID_1, "pro": CHANNEL_ID_2})
    # Forcing the overview on a finished day is a deliberate second post.
    if not test and outbox.has_plan(day) and not (force_overview and outbox.finished()):
        if prepare:
            print(f"{day} is already planned")
            return
        print(f"continuing {day}: {outbox.flush()} message(s) were left")
        WARNINGS.extend(outbox.state["warnings"])
        write_status(day)
        return

    session = requests.Session()
    menu = fetch_today(session, day)

    # Anomaly alert: flag items not seen in a while so the channel isn't
    # spammed daily with the same rotating menu. Cold start (no history
    # file yet) just seeds the file and alerts nothing.
    history = load_history(HISTORY_FILE)
    open_days = set(load_days(SITE_DATA))
    special_items = find_special_items(menu, history, day, is_banned=is_blacklisted, open_days=open_days)

    days = overview_days(day)
    if force_overview and not days:
        days = [d for d in overview_days(day - datetime.timedelta(days=day.weekday())) if d >= day]
    week = [(d, menu if d == day else fetch_coming_day(session, d)) for d in days]

    # ✨ in the overview too: replay the coming days against a copy of the
    # history, so a dish counts as new only on its first day back.
    open_days |= {d for d, m in week if m}
    future = dict(history)
    new_by_day = {day: special_items}
    for d, m in week:
        if d > day:
            new_by_day[d] = find_special_items(m, future, d, is_banned=is_blacklisted, open_days=open_days)

    planned: dict[str, list[str]] = {}
    for name, opts in (("main", FULL), ("pro", PRO)):
        messages = []
        menus = dict(week)
        for days_of_week in by_week([d for d, _ in week]):
            quotes = overview_blocks([(d, menus[d]) for d in days_of_week], opts, new_by_day)
            if quotes:
                monday = days_of_week[0] - datetime.timedelta(days=days_of_week[0].weekday())
                head = f"🗓️ <b>Week of {monday.strftime('%b')} {monday.day}</b>"
                messages += pack([head] + quotes)

        text = format_station_menu(menu, **opts, new_items=special_items if opts is PRO else ())
        if special_items and opts is FULL:
            text += "\n\n✨ New/rare today: " + ", ".join(special_items)
        if text:
            messages += pack(text.split("\n\n"), sep="\n\n")

        planned[name] = messages

    sent: list[tuple[str, int]] = []
    if dry_run:
        for name, messages in planned.items():
            for msg in messages:
                print(f"----- to {name} ({tg_len(msg)} units)\n{msg}")
    elif test:
        for name, messages in planned.items():
            for msg in messages:
                sent.append((outbox.chat_ids[name], send(outbox.chat_ids[name], msg)))
    else:
        outbox.plan(day, planned, sorted(set(WARNINGS)))
        save_history(HISTORY_FILE, history)
        save_site_data([(day, menu)])
        mark_stale(SITE_DATA, fresh=[day])
        if not prepare:
            outbox.flush()

    if WARNINGS:
        print("WARNING: page changed, posts still went out:\n" + "\n".join(sorted(set(WARNINGS))))
    if not test:
        write_status(day)

    if delete_after and sent:
        print(f"sent {len(sent)} test messages; deleting in {delete_after}s")
        time.sleep(delete_after)
        for chat_id, message_id in sent:
            delete(chat_id, message_id)
    print("success")


def check_access() -> None:
    """Token valid and both channels reachable as admin, without posting."""
    me = _api("getMe", {})
    for chat_id in (CHANNEL_ID_1, CHANNEL_ID_2):
        chat = _api("getChat", {"chat_id": chat_id})
        member = _api("getChatMember", {"chat_id": chat_id, "user_id": me["id"]})
        print(f"@{me['username']} in {chat.get('title')}: {member['status']}")
        if member["status"] != "administrator" or not member.get("can_post_messages", True):
            raise RuntimeError(f"bot can't post in {chat.get('title')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print instead of sending; history.json untouched")
    ap.add_argument("--date", type=datetime.date.fromisoformat, help="menu day (default: upcoming day in Ottawa)")
    ap.add_argument("--delete-after", type=int, default=0, help="test post: send for real, delete after N seconds")
    ap.add_argument("--force-overview", action="store_true", help="include the two-week overview on any day")
    ap.add_argument("--check", action="store_true", help="verify token and channel access, post nothing")
    ap.add_argument("--prepare", action="store_true", help="write today's messages to posted.json, send nothing")
    args = ap.parse_args()
    if args.check:
        check_access()
        raise SystemExit(0)
    main(args.dry_run, args.date or menu_date(), args.delete_after, args.force_overview, args.prepare)
