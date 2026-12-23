import datetime as dt
import json

import pytest
from PIL import Image

import site_build
import story_image as story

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
    lunch = story.pick_dishes(MENU["The Grill"]["lunch"], "lunch", 4)
    assert lunch == [("Butter chicken", ["halal", "spicy"]), ("Garden soup", ["vegan"])]
    assert story.pick_dishes(MENU["The Grill"]["dinner"], "dinner", 4) == [("Build your own burger", [])]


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
    pictures = list((tmp_path / "_site" / "story").iterdir())
    assert [p.name for p in pictures] == ["2026-12-03.jpg"]
    with Image.open(pictures[0]) as img:
        assert (img.format, img.mode, img.size) == ("JPEG", "RGB", (1080, 1920))
    assert pictures[0].stat().st_size < 8 * 1024 * 1024  # Instagram's limit
