import datetime

from history import load_history, save_history, find_special_items


def _menu(*names):
    return {"Grill": {"lunch": [{"name": n, "tags": []} for n in names]}}


def test_cold_start_flags_nothing():
    history = {}
    special = find_special_items(_menu("Burger", "Fries"), history, datetime.date(2026, 1, 1))
    assert special == []
    # but it should have seeded history for next time
    assert "burger" in history
    assert history["burger"] == "2026-01-01"


def test_recently_seen_item_is_not_flagged():
    history = {"burger": "2026-01-05"}
    special = find_special_items(_menu("Burger"), history, datetime.date(2026, 1, 10))
    assert special == []


def test_stale_item_is_flagged():
    history = {"burger": "2026-01-01"}
    special = find_special_items(
        _menu("Burger"), history, datetime.date(2026, 2, 1), days_threshold=21
    )
    assert special == ["Burger"]


def test_never_seen_item_is_flagged_when_history_is_not_empty():
    history = {"fries": "2026-01-10"}
    special = find_special_items(_menu("Fries", "Mystery Dish"), history, datetime.date(2026, 1, 10))
    assert special == ["Mystery Dish"]


def test_banned_item_is_never_flagged_even_when_never_seen():
    history = {"fries": "2026-01-10"}
    special = find_special_items(
        _menu("Fries", "Coleslaw", "Mystery Roast"),
        history,
        datetime.date(2026, 1, 10),
        is_banned=lambda name, meal: name.lower() == "coleslaw",
    )
    # Coleslaw is new but banlisted -> skipped; Mystery Roast still flagged.
    assert special == ["Mystery Roast"]
    # Banned items are still recorded as seen.
    assert history["coleslaw"] == "2026-01-10"


def test_meal_scoped_ban_only_suppresses_that_meal():
    history = {"fries": "2026-01-10"}
    menu = {
        "Grill": {
            "breakfast": [{"name": "Bacon", "tags": []}],
            "lunch": [{"name": "Bacon", "tags": []}],
        }
    }
    is_banned = lambda name, meal: name.lower() == "bacon" and meal == "breakfast"
    special = find_special_items(menu, history, datetime.date(2026, 1, 10), is_banned=is_banned)
    # Bacon survives via the lunch slot, where it isn't banned.
    assert special == ["Bacon"]


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "history.json"
    history = {"burger": "2026-01-01"}
    save_history(str(path), history)
    loaded = load_history(str(path))
    assert loaded == history


def test_load_missing_file_returns_empty_dict(tmp_path):
    path = tmp_path / "does_not_exist.json"
    assert load_history(str(path)) == {}
