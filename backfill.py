"""
Fetch past (or future, already published) dining hall menus into
site/data/YYYY-MM-DD.json, one polite request per second.

    python backfill.py --start 2026-08-06 --end 2026-12-23 [--out site/data] [--force]

Days whose page has no menu (holidays, outside the term, not yet
published) are skipped, not written. Existing files are kept unless
--force is given.
"""
import argparse
import datetime as dt
import json
import time
from pathlib import Path

import requests

import fetch
from parser import parse_menu_from_html

MENU_URL = "https://www.uottawa.ca/campus-life/eat-campus/dining-hall/menu"
USER_AGENT = "uottawa-dining-menu-archive (+https://github.com/behdadmansouri/uottawadininghallbot)"
DELAY_S = 1.0
GIVE_UP_AFTER = 3  # days failing in a row: the whole site is down, stop asking
STALE_FILE = "stale.json"


def fetch_menu(day: dt.date, session: requests.Session) -> dict:
    return parse_menu_from_html(fetch.menu_page(session, MENU_URL, day))


def write_day(menu: dict, day: dt.date, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{day.isoformat()}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(menu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def mark_stale(out: Path, stale=(), fresh=(), on: dt.date | None = None) -> None:
    """Keep out/stale.json: {day: date of the first refresh that failed}. The
    site shows a note on those days until a refresh works again."""
    path = out / STALE_FILE
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    new = {d: since for d, since in old.items() if d not in {f.isoformat() for f in fresh}}
    for day in stale:
        if (out / f"{day.isoformat()}.json").exists():  # nothing saved, nothing to mark
            new.setdefault(day.isoformat(), (on or dt.date.today()).isoformat())
    if new != old:
        path.write_text(json.dumps(new, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--start", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--end", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--out", default="site/data", type=Path)
    ap.add_argument("--force", action="store_true", help="refetch days already on disk")
    args = ap.parse_args(argv)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    written = skipped = 0
    fresh, failed, gone, in_a_row, loaded = [], [], [], 0, 0
    day = args.start
    first = True
    while day <= args.end:
        path = args.out / f"{day.isoformat()}.json"
        if path.exists() and not args.force:
            day += dt.timedelta(days=1)
            continue
        if not first:
            time.sleep(DELAY_S)
        first = False
        try:
            menu = fetch_menu(day, session)
        except requests.RequestException as e:
            print(f"{day} FAILED {e}")
            failed.append(day)
            in_a_row += 1
            if in_a_row == GIVE_UP_AFTER:
                rest = [day + dt.timedelta(days=i) for i in range(1, (args.end - day).days + 1)]
                failed += rest
                print(f"{in_a_row} days in a row failed, leaving the other {len(rest)} as they are")
                break
        else:
            in_a_row = 0
            loaded += 1
            if any(items for meals in menu.values() for items in meals.values()):
                write_day(menu, day, args.out)
                fresh.append(day)
                written += 1
                print(f"{day} ok ({len(menu)} stations)")
            else:
                # A menu published earlier and now gone: keep it, with the note
                # that sends people to the official page.
                (gone if path.exists() else fresh).append(day)
                skipped += 1
                print(f"{day} empty, skipped")
        day += dt.timedelta(days=1)
    print(f"written={written} empty={skipped} failed={len(failed)}")
    mark_stale(args.out, stale=failed + gone, fresh=fresh)
    # A page or two missing is normal weather; nothing at all is worth a red run.
    return 1 if failed and not loaded else 0


if __name__ == "__main__":
    raise SystemExit(main())
