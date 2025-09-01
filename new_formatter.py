from bs4 import BeautifulSoup, NavigableString
from typing import Dict, List, Any
from config import blacklist

# -----------------------------
# Blacklist (one item per line)
# -----------------------------
BLACK_SET = {s.strip().lower() for s in blacklist if s.strip()}

# -----------------------------
# Parsing helpers
# -----------------------------

def _li_name(li) -> str:
    """
    Use only the direct text nodes of the <li>, ignoring child tags (like the icon).
    This prevents 'keyboard_arrow_right' and accidental concatenation.
    """
    parts: List[str] = []
    for node in li.contents:
        if isinstance(node, NavigableString):
            s = str(node).strip()
            if s:
                parts.append(s)
    name = " ".join(parts).strip()
    # defensive cleanup if markup is odd
    name = name.replace("keyboard_arrow_right", "")
    return " ".join(name.split()).strip(" \u200b-–—")

def _li_tags(li) -> list[str]:
    """Collect tags only from direct <span class="diet-icon"> children of this <li>."""
    tags = []
    for child in li.children:
        if getattr(child, "name", None) != "span":
            continue
        classes = child.get("class", [])
        if "diet-icon" not in classes:
            continue
        for img in child.find_all("img"):
            alt = (img.get("alt") or "").strip().lower()
            if alt:
                tags.append(alt)

    # normalize a few common variants
    norm = {
        "gluten free": "gluten-free", "gluten-free": "gluten-free",
        "dairy free": "dairy-free",   "dairy-free": "dairy-free",
        "contains nuts": "contains-nuts",
        "nut free": "nut-free",
    }
    tags = [norm.get(t, t) for t in tags]
    return sorted(set(tags))


def _scrape_station_meals(soup: BeautifulSoup) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """
    Build: {station: {meal: [ {name, tags}, ... ] } }
    Page pattern observed:
      <h4 class="headline headline--4">Station</h4>
        <h5 class="headline headline--5 meal-title">Breakfast</h5>
        <ul> <li class="product-name">...</li> ... </ul>
        <h5 class="meal-title">Lunch</h5>
        <ul>...</ul>
      (repeat until next h4.station or end)
    """
    out: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}

    for h4 in soup.select("h4.headline--4"):
        station = h4.get_text(strip=True)
        # Skip generic header if present
        if station.lower() in {"stations"}:
            continue

        node = h4
        while True:
            node = node.find_next_sibling()
            if not node:
                break
            # Next station -> break
            if node.name == "h4" and "headline--4" in (node.get("class") or []):
                break

            if node.name == "h5" and "meal-title" in (node.get("class") or []):
                meal = node.get_text(strip=True).lower()
                ul = node.find_next_sibling("ul")
                if not ul:
                    continue
                items = []
                for li in ul.select("li.product-name"):
                    name = _li_name(li)
                    if not name:
                        continue
                    items.append({"name": name, "tags": _li_tags(li)})

                if items:
                    out.setdefault(station, {}).setdefault(meal, []).extend(items)

    return out

# -----------------------------
# Blacklist filtering & format
# -----------------------------

# --- NEW: emoji maps -------------------------------------------------------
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
def _station_emoji(name: str) -> str:
    key = name.strip().lower()
    # try exact, then some simple synonyms
    if key in STATION_EMOJI:
        return STATION_EMOJI[key]
    # loose matches
    if "pure" in key or "plant" in key:
        return STATION_EMOJI["pure/plant base"]
    return STATION_EMOJI.get(key, "")

# --- UPDATED FORMATTER -----------------------------------------------------


def _apply_blacklist(items: List[Dict[str, Any]], enabled: bool) -> List[Dict[str, Any]]:
    if not enabled:
        return items
    return [it for it in items if it["name"].strip().lower() not in BLACK_SET]


def format_station_menu(
    station_data: Dict[str, Dict[str, List[Dict[str, Any]]]],
    remove_blacklisted: bool = False,
    remove_vegetarian: bool = False,
    meals_to_include: List[str] | None = None,
) -> str:
    """
    Print in the requested layout, with options to:
      - remove blacklisted items (default True)
      - remove vegetarian items (also removes vegan, since vegan ⊂ vegetarian)
      - include only selected meals (breakfast/lunch/dinner)
      - skip stations with no items after filtering
    """
    def apply_blacklist(items):
        return _apply_blacklist(items, enabled=remove_blacklisted)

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
        for station in sorted(s for s, meals in station_data.items() if meal in meals):
            items = station_data[station][meal]
            items = apply_blacklist(items)
            items = apply_vegetarian_filter(items)

            if not items:   # <-- NEW: skip empty stations
                continue

            st_emoji = _station_emoji(station)
            meal_lines.append(f"## {station}: {st_emoji}".rstrip())
            for it in items:
                tag = f" ({', '.join(it['tags'])})" if it.get("tags") else ""
                meal_lines.append(f"{it['name']}{tag}")
            meal_lines.append("")

        if meal_lines:  # <-- NEW: only print meal if it has stations with items
            meal_head = f"# {meal.capitalize()}: {MEAL_EMOJI.get(meal, '')}".rstrip()
            lines.append(meal_head)
            lines.extend(meal_lines)
            lines.append("")  # gap between meals

    return "\n".join(lines).strip()





def parse_menu_from_html(html: str) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    soup = BeautifulSoup(html, "html.parser")
    return _scrape_station_meals(soup)