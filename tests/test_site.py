import json
import re
import datetime as dt

import pytest

import site_build

DAY1 = {
    "World Flavours": {
        "lunch": [
            {"name": "Butter chicken", "tags": ["halal", "spicy"]},
            {"name": "Mac & cheese", "tags": ["vegetarian"]},
        ],
        "dinner": [{"name": "Butter chicken", "tags": ["halal"]}],
    },
    "The Grill": {
        "lunch": [
            {"name": "*Build your own burger", "tags": []},
            {"name": "Beef patty", "tags": []},
            {"name": "Veggie patty", "tags": ["vegan"]},
        ],
    },
    "Pure": {"breakfast": [{"name": "Oatmeal", "tags": ["vegan", "gluten-free"]}]},
}
DAY2 = {
    "Trattoria": {"lunch": [{"name": "Pasta <alfredo>", "tags": ["vegetarian"]}]},
    "World Flavours": {"lunch": [{"name": "butter chicken", "tags": []}]},
}
D1, D2 = "2026-12-03", "2026-12-04"


@pytest.fixture
def built(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / f"{D1}.json").write_text(json.dumps(DAY1), encoding="utf-8")
    (data / f"{D2}.json").write_text(json.dumps(DAY2), encoding="utf-8")
    (data / "2026-12-05.json").write_text("{}", encoding="utf-8")  # empty day: ignored
    out = tmp_path / "_site"
    site_build.build(data, out, dt.date.fromisoformat(D1))
    return out


def read(p):
    return p.read_text(encoding="utf-8")


def test_pages_exist(built):
    for rel in ["index.html", f"day/{D1}/index.html", f"day/{D2}/index.html",
                "archive/index.html", "search/index.html", "search.json",
                "sitemap.xml", "robots.txt", "llms.txt", "style.css", "search.js"]:
        assert (built / rel).is_file(), rel
    assert not (built / "day" / "2026-12-05").exists()


def test_day_page_title_meta_canonical_nav(built):
    h = read(built / "day" / D1 / "index.html")
    assert "<title>uOttawa Dining Hall menu, Thursday, December 3, 2026</title>" in h
    m = re.search(r'<meta name="description" content="([^"]+)"', h)
    assert m and m.group(1).startswith("uOttawa Dining Hall menu for Thursday, December 3, 2026: ")
    assert "Build your own burger" in m.group(1)
    assert f'<link rel="canonical" href="{site_build.BASE_URL}day/{D1}/">' in h
    assert f'href="../{D2}/"' in h and 'rel="prev"' not in h
    ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S).group(1)
    data = json.loads(ld)
    assert data["@type"] == "Menu"
    names = [s["name"] for s in data["hasMenuSection"]]
    assert names == ["Breakfast", "Lunch"] or names == ["Breakfast", "Lunch", "Dinner"]


def test_station_order_byo_and_badges(built):
    h = read(built / "day" / D1 / "index.html")
    lunch = h[h.index('id="lunch"'):h.index('id="dinner"')]
    assert lunch.index("The Grill") < lunch.index("World Flavours")
    assert "<strong>Build your own burger</strong>: " in lunch
    assert "Veggie patty" in lunch and "Vegan</span>" in lunch
    assert '<span class="halal">Butter chicken</span>' in lunch
    assert "Halal</span>" in lunch and "Spicy</span>" in lunch


def test_html_escaping(built):
    h = read(built / "day" / D1 / "index.html")
    assert "Mac &amp; cheese" in h and "Mac & cheese" not in h.split("application/ld+json")[0]
    h2 = read(built / "day" / D2 / "index.html")
    assert "Pasta &lt;alfredo&gt;" in h2 and "Pasta <alfredo>" not in h2.replace("ld+json", "").split("<script")[0]


def test_links_relative(built):
    for p in built.rglob("*.html"):
        for href in re.findall(r'(?:href|src)="([^"]+)"', read(p)):
            if href.startswith(("http://", "https://", "#")):
                continue
            assert not href.startswith("/"), (p, href)


def test_index_today_and_upcoming(built):
    h = read(built / "index.html")
    assert "Today: Thursday, December 3, 2026" in h
    assert "Coming up" in h and f'href="day/{D2}/"' in h
    assert "Follow on Telegram" in h and "t.me/uottawaDiningHallPro" in h


def test_telegram_section_when_set(tmp_path, monkeypatch):
    monkeypatch.setitem(site_build.TELEGRAM_CHANNELS, "Full daily menu", "https://t.me/example")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / f"{D1}.json").write_text(json.dumps(DAY1))
    site_build.build(tmp_path / "d", tmp_path / "o", dt.date.fromisoformat(D1))
    h = read(tmp_path / "o" / "index.html")
    assert "Follow on Telegram" in h and "https://t.me/example" in h


def test_search_json(built):
    s = json.loads(read(built / "search.json"))
    rows = s["items"]["Butter chicken"]
    st = s["stations"]
    got = sorted((d, st[i], m) for d, i, m in rows)
    assert got == [(D1, "World Flavours", "dinner"), (D1, "World Flavours", "lunch"),
                   (D2, "World Flavours", "lunch")]
    assert "butter chicken" not in s["items"]  # merged case-insensitively
    assert "Build your own burger" in s["items"] and "Mac & cheese" in s["items"]


def test_sitemap_robots_llms(built):
    sm = read(built / "sitemap.xml")
    for d in (D1, D2):
        assert f"<loc>{site_build.BASE_URL}day/{d}/</loc>" in sm
    assert "Allow: /" in read(built / "robots.txt")
    assert read(built / "llms.txt").startswith("# ")


def test_archive_groups_by_month(built):
    h = read(built / "archive" / "index.html")
    assert "<h2>December 2026</h2>" in h and f'href="../day/{D1}/"' in h
