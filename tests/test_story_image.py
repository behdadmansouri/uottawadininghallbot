import datetime as dt
import html
import json
import re
from pathlib import Path

import pytest
from PIL import Image

import bot
import site_build
import story_image as story
from formatter import MEAL_EMOJI, format_station_menu

DAY = dt.date(2026, 12, 3)
MENU = {
    "The Grill": {
        "lunch": [
            {"name": "Garden soup", "tags": ["vegan", "vegetarian"]},
            {"name": "Butter chicken (halal)", "tags": ["halal", "spicy"]},
        ],
        "dinner": [{"name": "*Build your own burger", "tags": []}, {"name": "Beef patty", "tags": []}],
    },
}


def test_dishes_put_meat_first_and_collapse_build_your_own():
    lunch = story.pick_dishes(MENU["The Grill"]["lunch"], "lunch")
    assert lunch == [("Butter chicken", ["halal", "spicy"]), ("Garden soup", ["vegan"])]
    assert story.pick_dishes(MENU["The Grill"]["dinner"], "dinner") == [("Build your own burger", [])]


def test_wrap_never_exceeds_the_width_and_marks_what_it_cut():
    f = story.font(30)
    text = "Flatbread pizza with pesto, roasted cherry tomatoes, kalamata olives and arugula"
    lines = story.wrap(text, f, 300)
    assert len(lines) == 2
    assert all(f.getlength(line) <= 300 for line in lines)
    assert lines[-1].endswith("…")
    assert f.getlength(story.wrap("x" * 200, f, 300)[0]) <= 300


def test_breakfast_is_shown_only_when_there_is_no_lunch_or_dinner():
    assert story.story_meals({"A": {"breakfast": [1], "lunch": [1]}}) == ["lunch"]
    assert story.story_meals({"A": {"breakfast": [1]}}) == ["breakfast"]


def test_a_crowded_day_still_fits_above_the_footer(monkeypatch):
    items = [{"name": f"Slow roasted chicken with a long description {i}", "tags": ["halal", "spicy"]}
             for i in range(12)]
    menu = {f"Station {i}": {"lunch": items, "dinner": items} for i in range(7)}
    ends = []
    real = story.draw_column
    monkeypatch.setattr(story, "draw_column", lambda *a: ends.append(real(*a)) or ends[-1])
    story.render_story(DAY, menu)
    assert max(ends[-2:]) <= story.BOTTOM - story.FOOTER_H  # the two columns really drawn


def test_a_day_that_cannot_fit_fails_instead_of_overflowing():
    menu = {f"Station {i}": {"lunch": [{"name": "Beef stew", "tags": []}]} for i in range(40)}
    with pytest.raises(ValueError, match="does not fit"):
        story.render_story(DAY, menu)


def test_site_build_writes_todays_story_as_a_9_by_16_jpeg(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    for day in ("2026-12-03", "2026-12-04"):
        (data / f"{day}.json").write_text(json.dumps(MENU), encoding="utf-8")
    site_build.build(data, tmp_path / "_site", DAY)
    pictures = sorted((tmp_path / "_site" / "story").iterdir())
    assert [p.name for p in pictures] == ["2026-12-03-general.jpg", "2026-12-03-pro.jpg"]
    for picture in pictures:
        with Image.open(picture) as img:
            assert (img.format, img.mode, img.size) == ("JPEG", "RGB", (1080, 1920))
        assert picture.stat().st_size < 8 * 1024 * 1024  # Instagram's limit


# -- pro --------------------------------------------------------------------
REAL_COLUMN = story.draw_column
SAVED = site_build.load_days(Path(__file__).resolve().parent.parent / "site" / "data")


def test_pro_shows_exactly_the_dishes_of_the_pro_channels_post():
    """Every saved day, against the text the bot really sends."""
    assert SAVED
    for day, menu in SAVED.items():
        new = story.new_dishes({day: menu}, day)
        shown = []
        for meal in story.story_meals(menu, "pro"):
            for label, dishes in story.sections(menu, meal, "pro", new):
                title = label.partition(": ")[2]
                names = ", ".join(name for name, _ in dishes)
                shown.append(f"{title[:1].upper()}{title[1:]}: {names}" if title else names)
        text = html.unescape(re.sub(r"<[^>]+>", "", format_station_menu(menu, **bot.PRO)))
        posted = [line for line in text.splitlines() if line and line not in MEAL_EMOJI.values()]
        # a line is "<station emoji> dishes"; stations without an emoji start at the dishes
        assert len(shown) == len(posted), day
        for ours, theirs in zip(shown, posted):
            assert re.sub(r"\W", "", theirs) == re.sub(r"\W", "", ours), day


def test_pro_badges_and_bar_title():
    items = [
        {"name": "*Build your own nachos", "tags": []},
        {"name": "Halal pulled beef", "tags": ["halal", "spicy"]},
        {"name": "Salsa", "tags": ["vegan"]},
        {"name": "Chicken strips", "tags": []},
    ]
    title, dishes = story.pick_pro(items, "lunch", {"chicken strips"})
    assert title == "nachos"
    assert dishes == [("pulled beef", ["halal", "spicy"]), ("Chicken strips", ["new"])]


def test_new_means_not_served_for_three_weeks():
    def menu(*names):
        return {"The Grill": {"lunch": [{"name": n, "tags": []} for n in names]}}

    days = {
        DAY - dt.timedelta(days=30): menu("Beef stew", "Old fish"),
        **{DAY - dt.timedelta(days=n): menu("Beef stew") for n in range(1, 30)},
        DAY: menu("Beef stew", "Old fish", "Duck"),
        DAY + dt.timedelta(days=1): menu("Lamb"),
    }
    assert story.new_dishes(days, DAY) == {"old fish", "duck"}


def test_a_day_without_meat_has_a_general_story_and_no_pro_one(tmp_path):
    days = {DAY: {"Pure": {"lunch": [{"name": "Lentil soup", "tags": ["vegan"]}]}}}
    assert story.save_story(days, DAY, "general", tmp_path / "g.jpg")
    assert story.save_story(days, DAY, "pro", tmp_path / "p.jpg") is None
    assert not (tmp_path / "p.jpg").exists()


def test_no_saved_pro_day_cuts_a_station_label_or_drops_a_dish(monkeypatch):
    drawn = []
    monkeypatch.setattr(story, "draw_column", lambda d, m, st, x, y, w, size, limit: (
        drawn.append((st, w, size, limit)), REAL_COLUMN(d, m, st, x, y, w, size, limit))[1])
    busiest = sorted(SAVED, key=lambda d: -sum(
        len(x) for m in story.MAIN_MEALS for _, x in story.sections(SAVED[d], m, "pro", set())))[:5]
    for day in busiest:
        drawn.clear()
        story.render_story(day, SAVED[day], "pro")
        for stations, width, size, limit in drawn[-2:]:
            assert all(len(dishes) <= limit for _, dishes in stations)
            for label, _ in stations:
                assert not story.wrap(label.upper(), story.font(size - 6, True), width)[-1].endswith("…"), day
