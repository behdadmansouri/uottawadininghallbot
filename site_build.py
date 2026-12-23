"""
Static site generator for the uOttawa dining hall menu (GitHub Pages).

    python site_build.py [--data site/data] [--out _site] [--today YYYY-MM-DD]

Input: site/data/YYYY-MM-DD.json, each {station: {meal: [{"name", "tags"}]}}
as produced by parser.parse_menu_from_html. Output: a self-contained folder of
plain HTML/CSS/JS with relative links, so it works under the Pages subpath.
"""
import argparse
import datetime as dt
import html
import json
import shutil
from pathlib import Path
from zoneinfo import ZoneInfo

from formatter import (
    MEAL_EMOJI,
    TAG_EMOJI,
    _clean_halal_name,
    _is_halal,
    is_blacklisted,
    is_meat,
    _station_emoji,
    _station_sort_key,
)

# -----------------------------
# Site settings
# -----------------------------
BASE_URL = "https://behdadmansouri.github.io/uottawadininghallbot/"
SITE_NAME = "uOttawa Dining Hall Menu"
SOURCE_URL = "https://www.uottawa.ca/campus-life/eat-campus/dining-hall/menu"
REPO_URL = "https://github.com/behdadmansouri/uottawadininghallbot"
TIMEZONE = ZoneInfo("America/Toronto")

# Telegram channel links: label -> https://t.me/... URL. The "Follow on
# Telegram" section renders only the entries that are set (all None = hidden).
TELEGRAM_CHANNELS = {
    "Full daily menu": "https://t.me/uottawaDiningHall",
    "Pro: meat and fish only": "https://t.me/uottawaDiningHallPro",
}

MEALS = ["breakfast", "lunch", "dinner"]
# Upcoming days rendered in full on the home page; later ones are just links
# (keeps index.html small once the menu is published weeks ahead).
UPCOMING_FULL = 7
TAG_LABEL = {
    "vegan": "Vegan",
    "vegetarian": "Vegetarian",
    "halal": "Halal",
    "spicy": "Spicy",
    "sustainable": "Sustainable",
    "gluten-free": "Gluten-free",
    "dairy-free": "Dairy-free",
    "nut-free": "Nut-free",
    "contains-nuts": "Contains nuts",
}
SCHEMA_DIET = {
    "vegan": "https://schema.org/VeganDiet",
    "vegetarian": "https://schema.org/VegetarianDiet",
    "halal": "https://schema.org/HalalDiet",
    "gluten-free": "https://schema.org/GlutenFreeDiet",
}
SRC_DIR = Path(__file__).resolve().parent / "site_src"
ASSETS = ["style.css", "search.js"]

esc = html.escape


# -----------------------------
# Data
# -----------------------------
def load_days(data_dir: Path) -> dict:
    """{date: menu} for every non-empty YYYY-MM-DD.json, sorted by date."""
    days = {}
    for p in sorted(Path(data_dir).glob("*.json")):
        try:
            day = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        menu = json.loads(p.read_text(encoding="utf-8"))
        if any(items for meals in menu.values() for items in meals.values()):
            days[day] = menu
    return dict(sorted(days.items()))


def load_stale(data_dir: Path) -> dict:
    """{date: date since when it could not be refreshed}, kept by backfill.py."""
    path = Path(data_dir) / "stale.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {dt.date.fromisoformat(d): dt.date.fromisoformat(since) for d, since in raw.items()}


def stale_note(day: dt.date, stale: dict) -> str:
    if day not in stale:
        return ""
    return (f'<p class="stale">The official page for this day has not loaded since '
            f'{esc(long_date(stale[day]))}. This is the last copy we got; '
            f'<a href="{SOURCE_URL}?menu-date={day.isoformat()}">check the official menu</a>.</p>')


def ordered_stations(menu: dict) -> list:
    return sorted(menu, key=_station_sort_key)


def group_entries(items: list) -> list:
    """Collapse a station/meal's items into display entries:
    ("item", item) or ("byo", title, [components]). Every non-header item
    after a '*' header belongs to it; items before the first header go to
    the first one."""
    if not any(it["name"].startswith("*") for it in items):
        return [("item", it) for it in items]
    groups, lead = [], []
    for it in items:
        if it["name"].startswith("*"):
            groups.append([it["name"].lstrip("*").strip(), []])
        elif groups:
            groups[-1][1].append(it)
        else:
            lead.append(it)
    groups[0][1][:0] = lead
    return [("byo", title, comps) for title, comps in groups]


def display_name(item: dict) -> str:
    name = item["name"].lstrip("*").strip()
    return _clean_halal_name(name) if _is_halal(item) else name


def item_tags(item: dict) -> list:
    tags = {t.lower() for t in item.get("tags", [])}
    if _is_halal(item):
        tags.add("halal")
    order = list(TAG_LABEL)
    return sorted(tags, key=lambda t: (order.index(t) if t in order else len(order), t))


def headline_mains(menu: dict, limit: int = 4) -> list:
    """A few representative dishes for titles/descriptions: the first entry
    non-side entry of each station at lunch (else dinner, else
    breakfast); sides are the formatter's banlist."""
    out = []
    for meal in ["lunch", "dinner", "breakfast"]:
        for st in ordered_stations(menu):
            names = [e[1] if e[0] == "byo" else display_name(e[1])
                     for e in group_entries(menu[st].get(meal, []))
                     if e[0] == "byo" or not is_blacklisted(e[1]["name"], meal)]
            if not names:
                continue
            # items arrive alphabetical; a meat dish is the likelier main
            name = next((n for n in names if is_meat(n)), names[0])
            if name.lower() not in {n.lower() for n in out}:
                out.append(name)
            if len(out) >= limit:
                return out
        if out:
            break
    return out


def long_date(day: dt.date) -> str:
    return f"{day:%A}, {day:%B} {day.day}, {day.year}"


# -----------------------------
# HTML pieces
# -----------------------------
def render_badges(tags: list) -> str:
    parts = []
    for t in tags:
        label = TAG_LABEL.get(t, t.replace("-", " ").capitalize())
        emoji = TAG_EMOJI.get(t, "")
        parts.append(
            f'<span class="tag tag-{esc(t)}"><span aria-hidden="true">{emoji}</span>{esc(label)}</span>'
        )
    return "".join(parts)


def render_item(item: dict) -> str:
    cls = ' class="halal"' if _is_halal(item) else ""
    return f'<span{cls}>{esc(display_name(item))}</span> {render_badges(item_tags(item))}'.rstrip()


def render_entries(items: list) -> str:
    lis = []
    for e in group_entries(items):
        if e[0] == "item":
            lis.append(f"<li>{render_item(e[1])}</li>")
        else:
            comps = ", ".join(render_item(c) for c in e[2])
            sep = ": " if comps else ""
            lis.append(f'<li class="byo"><strong>{esc(e[1])}</strong>{sep}{comps}</li>')
    return "\n".join(lis)


def render_menu(menu: dict, id_prefix: str = "") -> str:
    out = []
    present = [m for m in MEALS if any(menu[s].get(m) for s in menu)]
    present += sorted({m for s in menu for m in menu[s] if m not in MEALS and menu[s][m]})
    if len(present) > 1:
        links = " ".join(
            f'<a href="#{id_prefix}{m}">{MEAL_EMOJI.get(m, "")} {esc(m.capitalize())}</a>' for m in present
        )
        out.append(f'<nav class="meals" aria-label="Meals">{links}</nav>')
    for meal in present:
        out.append(f'<section class="meal" id="{id_prefix}{meal}">')
        out.append(f'<h3><span aria-hidden="true">{MEAL_EMOJI.get(meal, "")}</span> {esc(meal.capitalize())}</h3>')
        for st in ordered_stations(menu):
            items = menu[st].get(meal, [])
            if not items:
                continue
            emoji = _station_emoji(st)
            emoji_html = f'<span aria-hidden="true">{emoji}</span> ' if emoji else ""
            out.append(f'<div class="station"><h4>{emoji_html}{esc(st)}</h4><ul>\n{render_entries(items)}\n</ul></div>')
        out.append("</section>")
    return "\n".join(out)


def telegram_section() -> str:
    links = [(label, url) for label, url in TELEGRAM_CHANNELS.items() if url]
    if not links:
        return ""
    items = "".join(f'<li><a href="{esc(url)}" rel="noopener">{esc(label)}</a></li>' for label, url in links)
    return f'<section class="telegram"><h2>Follow on Telegram</h2><ul>{items}</ul></section>'


def page(*, root: str, title: str, description: str, path: str, body: str,
         jsonld: dict = None, scripts: str = "") -> str:
    """root: relative prefix to the site root ('' or '../../'). path: the
    page's path under BASE_URL, for the canonical link."""
    ld = ""
    if jsonld:
        data = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        ld = f'<script type="application/ld+json">{data}</script>\n'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(BASE_URL + path)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(BASE_URL + path)}">
<meta property="og:type" content="website">
<link rel="stylesheet" href="{root}style.css">
{ld}</head>
<body>
<header class="site"><a class="brand" href="{root}">🍽️ {esc(SITE_NAME)}</a>
<nav><a href="{root}">Today</a><a href="{root}archive/">Archive</a><a href="{root}search/">Search</a></nav></header>
<main>
{body}
</main>
<footer>
<p>Unofficial. Not affiliated with the University of Ottawa. Menu data from the
<a href="{SOURCE_URL}" rel="noopener">uOttawa dining hall menu page</a>; check there for allergens and changes.
<a href="{REPO_URL}" rel="noopener">Source code</a>.</p>
</footer>
{scripts}</body>
</html>
"""


def menu_jsonld(day: dt.date, menu: dict) -> dict:
    sections = []
    for meal in MEALS:
        subs = []
        for st in ordered_stations(menu):
            items = menu[st].get(meal, [])
            if not items:
                continue
            mi = []
            for e in group_entries(items):
                if e[0] == "item":
                    it = {"@type": "MenuItem", "name": display_name(e[1])}
                    diets = [SCHEMA_DIET[t] for t in item_tags(e[1]) if t in SCHEMA_DIET]
                    if diets:
                        it["suitableForDiet"] = diets
                else:
                    it = {"@type": "MenuItem", "name": e[1],
                          "description": ", ".join(display_name(c) for c in e[2])}
                mi.append(it)
            subs.append({"@type": "MenuSection", "name": st, "hasMenuItem": mi})
        if subs:
            sections.append({"@type": "MenuSection", "name": meal.capitalize(), "hasMenuSection": subs})
    return {
        "@context": "https://schema.org",
        "@type": "Menu",
        "name": f"uOttawa Dining Hall menu, {long_date(day)}",
        "url": BASE_URL + f"day/{day.isoformat()}/",
        "inLanguage": "en",
        "temporalCoverage": day.isoformat(),
        "hasMenuSection": sections,
    }


# -----------------------------
# Pages
# -----------------------------
def day_description(day: dt.date, menu: dict) -> str:
    mains = headline_mains(menu)
    tail = f": {', '.join(mains)} and more." if mains else "."
    return f"uOttawa Dining Hall menu for {long_date(day)}{tail}"


def build_day_page(day: dt.date, menu: dict, prev_day, next_day, stale: dict = {}) -> str:
    root = "../../"
    nav = ['<nav class="daynav">']
    nav.append(f'<a rel="prev" href="../{prev_day.isoformat()}/">← {prev_day:%a %b} {prev_day.day}</a>' if prev_day else "<span></span>")
    nav.append(f'<a rel="next" href="../{next_day.isoformat()}/">{next_day:%a %b} {next_day.day} →</a>' if next_day else "<span></span>")
    nav.append("</nav>")
    nav = "".join(nav)
    body = f"<h1>{esc(long_date(day))}</h1>\n{stale_note(day, stale)}{nav}\n{render_menu(menu)}\n{nav}"
    return page(root=root, title=f"uOttawa Dining Hall menu, {long_date(day)}",
                description=day_description(day, menu), path=f"day/{day.isoformat()}/",
                body=body, jsonld=menu_jsonld(day, menu))


def build_index(days: dict, today: dt.date, stale: dict = {}) -> str:
    parts = []
    if today in days:
        parts.append(f'<section class="today"><h1>Today: {esc(long_date(today))}</h1>'
                     f'<p class="permalink"><a href="day/{today.isoformat()}/">Permalink</a></p>'
                     f"{stale_note(today, stale)}{render_menu(days[today], 'today-')}</section>")
    else:
        parts.append(f'<section class="today"><h1>{esc(long_date(today))}</h1>'
                     "<p>No menu published for today (closed, holiday, or not posted yet).</p></section>")
    upcoming = [d for d in days if d > today]
    if upcoming:
        parts.append("<h2>Coming up</h2>")
        for d in upcoming[:UPCOMING_FULL]:
            mains = headline_mains(days[d], 3)
            summary = esc(", ".join(mains))
            parts.append(f'<details class="upcoming"><summary><strong>{esc(long_date(d))}</strong>'
                         f' <span class="muted">{summary}</span></summary>'
                         f'<p class="permalink"><a href="day/{d.isoformat()}/">Permalink</a></p>'
                         f"{stale_note(d, stale)}{render_menu(days[d], d.isoformat() + '-')}</details>")
    later = upcoming[UPCOMING_FULL:]
    if later:
        lis = "".join(f'<li><a href="day/{d.isoformat()}/">{d:%a %b} {d.day}</a></li>' for d in later)
        parts.append(f'<h3>Later</h3><ul class="days">{lis}</ul>')
    past = [d for d in days if d < today]
    if past:
        parts.append(f'<p><a href="archive/">Browse the archive</a> ({len(past)} past days)'
                     ' or <a href="search/">search for a dish</a>.</p>')
    parts.append(telegram_section())
    desc = (day_description(today, days[today]) if today in days
            else "Daily menu of the uOttawa dining hall: today, upcoming days, archive and dish search.")
    jsonld = {
        "@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": BASE_URL,
        "potentialAction": {"@type": "SearchAction",
                            "target": BASE_URL + "search/?q={search_term_string}",
                            "query-input": "required name=search_term_string"},
    }
    return page(root="", title=f"{SITE_NAME}: today's menu", description=desc, path="",
                body="\n".join(p for p in parts if p), jsonld=jsonld)


def build_archive(days: dict) -> str:
    parts = ["<h1>Archive</h1>"]
    months = {}
    for d in sorted(days, reverse=True):
        months.setdefault((d.year, d.month), []).append(d)
    for (y, m), ds in months.items():
        label = dt.date(y, m, 1).strftime("%B %Y")
        lis = "".join(f'<li><a href="../day/{d.isoformat()}/">{d:%a %b} {d.day}</a></li>' for d in ds)
        parts.append(f'<section><h2>{esc(label)}</h2><ul class="days">{lis}</ul></section>')
    return page(root="../", title=f"Archive: {SITE_NAME}",
                description=f"Every published uOttawa Dining Hall menu, {len(days)} days, by month.",
                path="archive/", body="\n".join(parts))


def build_search_index(days: dict) -> dict:
    """{"stations": [...], "items": {name: [[date, station_idx, meal], ...]}}
    Names are grouped case-insensitively; the first spelling seen wins."""
    stations, st_idx, items, canon = [], {}, {}, {}
    for d, menu in days.items():
        for st in ordered_stations(menu):
            if st not in st_idx:
                st_idx[st] = len(stations)
                stations.append(st)
            for meal, its in menu[st].items():
                for e in group_entries(its):
                    name = e[1] if e[0] == "byo" else display_name(e[1])
                    key = name.lower()
                    name = canon.setdefault(key, name)
                    row = [d.isoformat(), st_idx[st], meal]
                    lst = items.setdefault(name, [])
                    if row not in lst:
                        lst.append(row)
    return {"stations": stations, "items": dict(sorted(items.items(), key=lambda kv: kv[0].lower()))}


def build_search_page() -> str:
    body = """<h1>Search dishes</h1>
<form role="search" onsubmit="return false"><label for="q">When was it served, when is it next?</label>
<input id="q" name="q" type="search" placeholder="e.g. butter chicken" autocomplete="off" autofocus></form>
<p id="status" class="muted" aria-live="polite">Loading index…</p>
<ul id="results" class="results"></ul>
<noscript><p>Search needs JavaScript. The <a href="../archive/">archive</a> lists every day.</p></noscript>"""
    return page(root="../", title=f"Search dishes: {SITE_NAME}",
                description="Find when a dish was last served at the uOttawa dining hall and when it is next on the menu.",
                path="search/", body=body, scripts='<script src="../search.js" defer></script>\n')


def build_sitemap(days: dict) -> str:
    urls = [(BASE_URL, None), (BASE_URL + "archive/", None), (BASE_URL + "search/", None)]
    urls += [(BASE_URL + f"day/{d.isoformat()}/", d.isoformat()) for d in days]
    rows = []
    for loc, lastmod in urls:
        lm = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
        rows.append(f"<url><loc>{esc(loc)}</loc>{lm}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n")


def build_llms_txt(days: dict, today: dt.date) -> str:
    first = min(days).isoformat() if days else "n/a"
    last = max(days).isoformat() if days else "n/a"
    return f"""# {SITE_NAME}

> Unofficial daily menu of the University of Ottawa dining hall (Ottawa, Canada), scraped once a day from {SOURCE_URL} and published as static pages. Covers {len(days)} days from {first} to {last}.

Each day lists breakfast, lunch and dinner by station (The Grill, Rooted, World Flavours, Trattoria, À la minute, Pure and others), with diet tags (vegan, vegetarian, halal, spicy, gluten-free, dairy-free). Build-your-own stations are shown as "Title: components". Day pages carry schema.org Menu JSON-LD. Allergen information here is not authoritative; check the official page.

## Pages
- [Today's menu]({BASE_URL}): today plus upcoming published days
- [Archive]({BASE_URL}archive/): every day, grouped by month
- [Day pages]({BASE_URL}day/{last}/): one page per date at day/YYYY-MM-DD/
- [Search]({BASE_URL}search/): when a dish was served and when it is next

## Data
- [search.json]({BASE_URL}search.json): {{"stations": [...], "items": {{dish: [[date, station_index, meal], ...]}}}}
- [Sitemap]({BASE_URL}sitemap.xml)
- [Source code]({REPO_URL})
"""


# -----------------------------
# Build
# -----------------------------
def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(data_dir: Path, out: Path, today: dt.date) -> dict:
    days = load_days(data_dir)
    stale = load_stale(data_dir)
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in ASSETS:
        shutil.copy2(SRC_DIR / name, out / name)
    write(out / ".nojekyll", "")
    write(out / "index.html", build_index(days, today, stale))
    dates = list(days)
    for i, d in enumerate(dates):
        prev_day = dates[i - 1] if i > 0 else None
        next_day = dates[i + 1] if i + 1 < len(dates) else None
        write(out / "day" / d.isoformat() / "index.html", build_day_page(d, days[d], prev_day, next_day, stale))
    write(out / "archive" / "index.html", build_archive(days))
    write(out / "search" / "index.html", build_search_page())
    write(out / "search.json", json.dumps(build_search_index(days), ensure_ascii=False, separators=(",", ":")))
    write(out / "sitemap.xml", build_sitemap(days))
    write(out / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}sitemap.xml\n")
    write(out / "llms.txt", build_llms_txt(days, today))
    if today in days:
        from story_image import KINDS, save_story  # imports this module, so not at the top

        for kind in KINDS:
            try:
                save_story(days, today, kind, out / "story" / f"{today.isoformat()}-{kind}.jpg")
            except Exception as e:  # a picture is not worth today's website
                print(f"::warning::no {kind} story picture for {today}: {e!r}")
    return {"days": len(days), "out": str(out)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the static menu site.")
    ap.add_argument("--data", default="site/data", type=Path)
    ap.add_argument("--out", default="_site", type=Path)
    ap.add_argument("--today", type=dt.date.fromisoformat,
                    # built around midnight Ottawa by the nightly run, so +3h
                    # lands on the day the page is for (same rule as bot.menu_date)
                    default=(dt.datetime.now(TIMEZONE) + dt.timedelta(hours=3)).date())
    args = ap.parse_args(argv)
    info = build(args.data, args.out, args.today)
    print(f"built {info['days']} days into {info['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
