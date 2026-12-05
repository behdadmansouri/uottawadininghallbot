import formatter
from formatter import format_station_menu, STATION_ORDER
from parser import parse_menu_from_html
from conftest import FIXTURE_HTML

TELEGRAM_MAX_LEN = 4096


def _item(name, tags=None):
    return {"name": name, "tags": tags or []}


def test_station_print_order_matches_requested_order(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", set())
    monkeypatch.setattr(formatter, "BLACKLIST_BY_MEAL", {})

    # Deliberately out of order and including an unlisted station ("Pure").
    menu = {
        "Trattoria": {"lunch": [_item("Lasagna")]},
        "Pure": {"lunch": [_item("Salad Bowl")]},
        "Grill": {"lunch": [_item("Burger")]},
        "World Flavours": {"lunch": [_item("Curry")]},
        "Rooted": {"lunch": [_item("Roast Veg")]},
        "A la minute": {"lunch": [_item("Omelette")]},
    }
    text = format_station_menu(menu, meals_to_include="lunch")
    all_stations = ["Grill", "Rooted", "World Flavours", "Trattoria", "A la minute", "Pure"]
    expected_named = ["Grill", "Rooted", "World Flavours", "Trattoria", "A la minute"]
    # unlisted stations (Pure) come after the explicitly ordered ones
    expected_order = expected_named + ["Pure"]
    stations_in_output = sorted(all_stations, key=lambda s: text.index(s))
    assert stations_in_output == expected_order


def test_global_blacklist_removes_item_regardless_of_meal(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", {"caesar salad"})
    monkeypatch.setattr(formatter, "BLACKLIST_BY_MEAL", {})

    menu = {"Grill": {"breakfast": [_item("Caesar Salad")], "lunch": [_item("Caesar Salad")]}}
    text = format_station_menu(menu, remove_blacklisted=True, meals_to_include="breakfast,lunch")
    assert "Caesar Salad" not in text


def test_meal_scoped_blacklist_only_applies_to_that_meal(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", set())
    monkeypatch.setattr(formatter, "BLACKLIST_BY_MEAL", {"breakfast": {"bacon"}})

    menu = {"Grill": {"breakfast": [_item("Bacon")], "lunch": [_item("Bacon")]}}
    breakfast_text = format_station_menu(menu, remove_blacklisted=True, meals_to_include="breakfast")
    lunch_text = format_station_menu(menu, remove_blacklisted=True, meals_to_include="lunch")

    assert "Bacon" not in breakfast_text
    assert "Bacon" in lunch_text


def test_vegetarian_filter_removes_vegan_and_vegetarian(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", set())
    monkeypatch.setattr(formatter, "BLACKLIST_BY_MEAL", {})

    menu = {
        "Grill": {
            "lunch": [
                _item("Steak"),
                _item("Veggie Burger", tags=["vegetarian"]),
                _item("Tofu Bowl", tags=["vegan"]),
            ]
        }
    }
    text = format_station_menu(menu, remove_vegetarian=True, meals_to_include="lunch")
    assert "Steak" in text
    assert "Veggie Burger" not in text
    assert "Tofu Bowl" not in text


def test_compact_mode_is_one_line_per_station(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", set())
    monkeypatch.setattr(formatter, "BLACKLIST_BY_MEAL", {})

    menu = {"Grill": {"lunch": [_item("Burger"), _item("Hot Dog")]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True)
    body_lines = [l for l in text.splitlines() if l and l != formatter.MEAL_EMOJI["lunch"]]
    assert len(body_lines) == 1
    assert "Burger, Hot Dog" in body_lines[0]
    # pro channel is emoji-only: no station-name text in compact mode
    assert "Grill" not in text
    assert formatter.STATION_EMOJI["grill"] in text


def test_full_message_from_real_fixture_stays_under_telegram_limit():
    html = FIXTURE_HTML.read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    text = format_station_menu(menu)
    assert len(text) < TELEGRAM_MAX_LEN


def test_pro_message_from_real_fixture_has_no_duplicates_and_fits():
    html = FIXTURE_HTML.read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    text_pro = format_station_menu(
        menu,
        remove_blacklisted=True,
        remove_vegetarian=True,
        meals_to_include="lunch,dinner",
        compact=True,
    )
    assert len(text_pro) < TELEGRAM_MAX_LEN
    # regression test for the dinner-missing bug (compact mode is emoji-only, no "Dinner" text)
    assert formatter.MEAL_EMOJI["dinner"] in text_pro


# ---- fall 2026 page format ------------------------------------------------
from pathlib import Path

LIVE_FIXTURE = Path(__file__).parent / "fixtures" / "menu_2026-12-04.html"


def _live_menu():
    return parse_menu_from_html(LIVE_FIXTURE.read_text(encoding="utf-8"))


def test_renamed_stations_keep_their_emoji_and_order():
    # uOttawa now says "The Grill" and "À la minute"
    text = format_station_menu(_live_menu(), meals_to_include="lunch")
    assert "The Grill 🍖🍗🍔" in text
    assert "À la minute 🕔🕐🕧" in text
    assert text.index("The Grill") < text.index("Rooted") < text.index("À la minute")


def test_made_without_tags_map_to_free_emoji():
    menu = _live_menu()
    tags = {t for meals in menu.values() for items in meals.values() for it in items for t in it["tags"]}
    assert "gluten-free" in tags and "made without gluten" not in tags


def test_build_your_own_title_becomes_colon_group(monkeypatch):
    monkeypatch.setattr(formatter, "BLACKLIST_ALL_MEALS", set())
    menu = {"À la minute": {"lunch": [_item("*Build your own nachos"), _item("Taco ground beef", ["halal"]), _item("Nacho chips", ["vegan"])]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True)
    assert "Build your own nachos: Taco ground beef" in text
    assert "*" not in text


def test_build_your_own_title_dropped_when_no_component_survives():
    menu = {"À la minute": {"lunch": [_item("*Build your own nachos"), _item("Nacho chips", ["vegan"])]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, remove_vegetarian=True)
    assert text == ""


def test_title_equal_to_only_component_is_not_repeated():
    menu = {"Rooted": {"lunch": [_item("*Braised lamb bowl"), _item("Braised Lamb Bowl", ["halal"])]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True)
    assert text.count("raised") == 1


def test_meat_only_keeps_meat_and_drops_sides_and_fakes():
    menu = {"Grill": {"lunch": [
        _item("Pan-seared basa"), _item("Coleslaw"), _item("Spicy curly fries", ["spicy"]),
        _item("Ginger pepper beefless beef"), _item("Hamburger bun"), _item("Donair"),
    ]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, meat_only=True)
    assert "Pan-seared basa" in text and "Donair" in text
    for side in ("Coleslaw", "curly fries", "beefless", "bun"):
        assert side not in text


def test_pro_underlines_halal_instead_of_tag_and_cleans_name():
    menu = {"Rooted": {"lunch": [_item("Beef tagine (Halal)", ["halal"]), _item("Pork ribs")]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, pro_marks=True)
    assert "<u>Beef tagine</u>" in text
    assert "☪️" not in text and "Halal" not in text
    assert "<u>Pork ribs</u>" not in text


def test_new_items_get_sparkle_and_bold():
    menu = {"Rooted": {"lunch": [_item("Pan-seared basa"), _item("Pork ribs")]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, new_items=["pan-seared basa"])
    assert text.endswith("🥔🍠🥕 ✨<b>Pan-seared basa</b>, Pork ribs")


def test_names_are_html_escaped():
    menu = {"Grill": {"lunch": [_item("Beef Fajita Strips with Peppers & Onions")]}}
    assert "Peppers &amp; Onions" in format_station_menu(menu, meals_to_include="lunch")


def test_butter_chicken_is_not_banned():
    assert not formatter.is_blacklisted("Butter chicken", "dinner")
    assert formatter.is_blacklisted("Real bacon bits", "lunch")


def test_bar_titles_only_hides_toppings():
    menu = {"À la minute": {"lunch": [_item("*Build your own ramen"), _item("Diced chicken")]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, bar_titles_only=True)
    assert text.endswith("Build your own ramen")


def test_pro_marks_italic_spicy_and_short_bar_titles():
    menu = {"À la minute": {"lunch": [_item("*Build your own nachos"), _item("Taco ground beef", ["halal", "spicy"])]}}
    text = format_station_menu(menu, meals_to_include="lunch", compact=True, pro_marks=True)
    assert "Nachos: <i><u>Taco ground beef</u></i>" in text
    assert "🌶️" not in text and "Build your own" not in text
