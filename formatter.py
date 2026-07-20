"""
Turns a parsed menu dict ({station: {meal: [{name, tags}, ...]}}) into the
text actually sent to Telegram: blacklist/vegetarian filtering, station
ordering, diet-tag emoji, and layout (full vs. compact).
"""
from typing import Dict, List, Any
from config import BLACKLIST

# -----------------------------
# Blacklist: (name, meal) pairs, meal=None means "every meal"
# -----------------------------
BLACKLIST_ALL_MEALS = {name.strip().lower() for name, meal in BLACKLIST if meal is None}
BLACKLIST_BY_MEAL: Dict[str, set] = {}
for _name, _meal in BLACKLIST:
    if _meal:
        BLACKLIST_BY_MEAL.setdefault(_meal.strip().lower(), set()).add(_name.strip().lower())


def _is_blacklisted(name: str, meal: str) -> bool:
    key = name.strip().lower()
    if key in BLACKLIST_ALL_MEALS:
        return True
    return key in BLACKLIST_BY_MEAL.get(meal.strip().lower(), set())


def _apply_blacklist(items: List[Dict[str, Any]], meal: str, enabled: bool) -> List[Dict[str, Any]]:
    if not enabled:
        return items
    return [it for it in items if not _is_blacklisted(it["name"], meal)]

# -----------------------------
# Emoji maps
# -----------------------------
MEAL_EMOJI = {
    "breakfast": "☀️",
    "lunch":     "🌞",
    "dinner":    "🌚",
}
STATION_EMOJI = {
    # canonical names
    "grill": "🍗🍖🌭",
    "rooted": "🥔🍠🥕",
    "pure": "🥗🥦🥬",
    "a la minute": "👉🍳🍜",
    "trattoria": "🍝🍕🍅",
    "world flavours": "🌍🌎🌍",
}

# Fixed print order (requested: Grill, Rooted, World, Trattoria, a la minute).
# Anything not listed here (e.g. Pure) falls back to alphabetical, after
# the explicitly ordered stations.
STATION_ORDER = ["grill", "rooted", "world flavours", "trattoria", "a la minute"]

# Diet tags shown as emoji instead of text.
TAG_EMOJI = {
    "vegan": "🌱",
    "vegetarian": "🥕",
    "halal": "☪️",
    "sustainable": "🐟",
    "gluten-free": "🌾🚫",
    "dairy-free": "🥛🚫",
    "nut-free": "🥜🚫",
    "contains-nuts": "🥜⚠️",
}


def _station_emoji(name: str) -> str:
    key = name.strip().lower()
    if key in STATION_EMOJI:
        return STATION_EMOJI[key]
    # loose matches for variant naming
    if "pure" in key or "plant" in key:
        return STATION_EMOJI["pure"]
    return ""


def _station_sort_key(name: str):
    key = name.strip().lower()
    if key in STATION_ORDER:
        return (0, STATION_ORDER.index(key))
    return (1, key)


def _tag_emoji(tags: List[str]) -> str:
    return "".join(TAG_EMOJI.get(t.lower(), "") for t in tags)


def format_station_menu(
    station_data: Dict[str, Dict[str, List[Dict[str, Any]]]],
    remove_blacklisted: bool = False,
    remove_vegetarian: bool = False,
    meals_to_include: List[str] | None = "breakfast,lunch,dinner",
    compact: bool = False,
) -> str:
    """
    Print in the requested layout, with options to:
      - remove blacklisted items (default True)
      - remove vegetarian items (also removes vegan, since vegan ⊂ vegetarian)
      - include only selected meals (breakfast/lunch/dinner)
      - skip stations with no items after filtering
      - compact: one line per station (emoji + comma-joined items), no
        per-item newlines or station-name headers. Meant for the "pro"
        channel where brevity matters more than readability.
    """
    def apply_blacklist(items, meal):
        return _apply_blacklist(items, meal=meal, enabled=remove_blacklisted)

    def apply_vegetarian_filter(items):
        if not remove_vegetarian:
            return items
        def is_veg(it):
            tags = {t.lower() for t in it.get("tags", [])}
            return ("vegetarian" in tags) or ("vegan" in tags)
        return [it for it in items if not is_veg(it)]


    # normalize meals to include
    meals_to_include = [m.strip() for m in meals_to_include.split(",")]
    all_meals = ["breakfast", "lunch", "dinner"]
    if meals_to_include:
        wanted = {m.strip().lower() for m in meals_to_include}
        meals_iter = [m for m in all_meals if m in wanted]
    else:
        meals_iter = all_meals

    lines: List[str] = []
    for meal in meals_iter:
        meal_lines: List[str] = []
        stations = sorted(
            (s for s, meals in station_data.items() if meal in meals),
            key=_station_sort_key,
        )
        for station in stations:
            items = station_data[station][meal]
            items = apply_blacklist(items, meal)
            items = apply_vegetarian_filter(items)

            if not items:   # skip empty stations
                continue

            st_emoji = _station_emoji(station)

            if compact:
                item_strs = []
                for it in items:
                    tags = it.get("tags", [])
                    tag_str = _tag_emoji(tags)
                    
                    name = it["name"]
                    # If the item has a Halal tag (☪️), remove "(Halal)" from the name
                    if "halal" in (t.lower() for t in tags):
                        name = name.replace("(Halal)", "").replace("(halal)", "").strip()
                        
                    item_strs.append(f"{name} {tag_str}".strip())
                
                # Include the station name so users know what the emojis mean
                prefix = f"{st_emoji} {station}:" if st_emoji else f"{station}:"
                meal_lines.append(f"{prefix} {', '.join(item_strs)}".strip())
            else:
                meal_lines.append(f"{station} {st_emoji}".rstrip())
                for it in items:
                    tag_str = _tag_emoji(it.get("tags", []))
                    tag = f" {tag_str}" if tag_str else ""
                    meal_lines.append(f"{it['name']}{tag}")
                meal_lines.append("")

        if meal_lines:  # only print meal if it has stations with items
            if compact:
                meal_head = MEAL_EMOJI.get(meal, "")
            else:
                meal_head = f"{meal.capitalize()} {MEAL_EMOJI.get(meal, '')}".rstrip()
            
            if meal_head:
                lines.append(meal_head)

            lines.extend(meal_lines)
            lines.append("")  # gap between meals

    return "\n".join(lines).strip()
