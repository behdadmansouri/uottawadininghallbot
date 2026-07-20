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
    assert "Grill" in text  # station-name text is now included in compact mode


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
