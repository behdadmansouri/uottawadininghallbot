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

from parser import parse_menu_from_html

MENU_URL = "https://www.uottawa.ca/campus-life/eat-campus/dining-hall/menu"
USER_AGENT = "uottawa-dining-menu-archive (+https://github.com/behdadmansouri/uottawadininghallbot)"
DELAY_S = 1.0
TIMEOUT_S = 20


def fetch_menu(day: dt.date, session: requests.Session) -> dict:
    r = session.get(MENU_URL, params={"menu-date": day.isoformat()}, timeout=TIMEOUT_S)
    r.raise_for_status()
    return parse_menu_from_html(r.text)


def write_day(menu: dict, day: dt.date, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{day.isoformat()}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(menu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--start", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--end", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--out", default="site/data", type=Path)
    ap.add_argument("--force", action="store_true", help="refetch days already on disk")
    args = ap.parse_args(argv)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    written = skipped = failed = 0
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
            failed += 1
        else:
            if any(items for meals in menu.values() for items in meals.values()):
                write_day(menu, day, args.out)
                written += 1
                print(f"{day} ok ({len(menu)} stations)")
            else:
                skipped += 1
                print(f"{day} empty, skipped")
        day += dt.timedelta(days=1)
    print(f"written={written} empty={skipped} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
