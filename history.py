"""
Tracks which menu items have been seen recently so we can flag ones that
haven't shown up in a while as "special" (anomaly alert), instead of
re-announcing the same rotating items every day.

Persistence: a small JSON file (item name -> last-seen ISO date) that the
GitHub Actions workflow commits back to the repo after each run.
"""
import json
import datetime
from pathlib import Path
from typing import Callable, Dict, List, Any, Optional

DEFAULT_DAYS_THRESHOLD = 21


def load_history(path: str) -> Dict[str, str]:
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_history(path: str, history: Dict[str, str]) -> None:
    Path(path).write_text(
        json.dumps(history, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )


def find_special_items(
    menu: Dict[str, Dict[str, List[Dict[str, Any]]]],
    history: Dict[str, str],
    today: datetime.date,
    days_threshold: int = DEFAULT_DAYS_THRESHOLD,
    is_banned: Optional[Callable[[str, str], bool]] = None,
) -> List[str]:
    """
    Return the sorted list of distinct item names in `menu` that haven't
    been seen in the last `days_threshold` days (or ever). Mutates
    `history` in place, marking every item seen today as seen -- call
    save_history() after this to persist it.

    On a cold start (empty history), nothing is flagged as special --
    there's nothing to compare against yet, so this just seeds the file.

    `is_banned(name, meal)`: optional predicate (the formatter's blacklist
    check). Banned items are still recorded as seen, but never flagged as
    special -- they're sides, and the whole point of the note is mains.
    """
    is_cold_start = not history
    special = set()
    seen_today = set()

    for meals in menu.values():
        for meal, items in meals.items():
            for it in items:
                name = it["name"]
                key = name.strip().lower()
                seen_today.add(key)
                if is_cold_start:
                    continue
                if is_banned is not None and is_banned(name, meal):
                    continue
                last_seen = history.get(key)
                if last_seen is None:
                    special.add(name)
                    continue
                try:
                    last_date = datetime.date.fromisoformat(last_seen)
                except ValueError:
                    special.add(name)
                    continue
                if (today - last_date).days > days_threshold:
                    special.add(name)

    for key in seen_today:
        history[key] = today.isoformat()

    return sorted(special)
