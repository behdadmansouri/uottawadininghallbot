"""
Turns a parsed menu dict ({station: {meal: [{name, tags}, ...]}}) into the
Telegram text actually sent (HTML parse mode): blacklist/vegetarian/meat
filtering, station ordering, diet-tag emoji, and layout (full vs. compact).
"""
import html
import re
import unicodedata
from typing import Dict, List, Any, Iterable
from config import BLACKLIST

# -----------------------------
# Blacklist: (name, meal) pairs, meal=None means "every meal"
# -----------------------------
BLACKLIST_ALL_MEALS = {name.strip().lower() for name, meal in BLACKLIST if meal is None}
BLACKLIST_BY_MEAL: Dict[str, set] = {}
for _name, _meal in BLACKLIST:
    if _meal:
        BLACKLIST_BY_MEAL.setdefault(_meal.strip().lower(), set()).add(_name.strip().lower())


def is_blacklisted(name: str, meal: str) -> bool:
    """Public: also used by bot.py to keep banlisted items out of the
    'New/rare today' anomaly note (they're sides; novelty is for mains)."""
    key = _strip_header_mark(name).strip().lower()
    if key in BLACKLIST_ALL_MEALS:
        return True
    return key in BLACKLIST_BY_MEAL.get(meal.strip().lower(), set())


# -----------------------------
# Meat detection (pro channel keeps only these)
# -----------------------------
# Whitelist by keyword instead of hand-banning every side: the menu grows
# every term, the list of meats doesn't. Checked against 839 historical
# item names (2026-12): misses and false hits fixed by the two lists below.
_MEAT_RE = re.compile(
    r"beef|chicken|pork|lamb|turkey|bacon|sausage|\bham\b|brisket|salmon|fish"
    r"|shrimp|lobster|mussel|\bcod\b|basa|tuna|meatball|cheesesteak|pepperoni"
    r"|duck|veal|goat|burger|wings?\b|steak|shawarma|prosciutto|chorizo"
    r"|pulled|\bribs?\b|haddock|tilapia|trout|crab|seafood|kebab|souvlaki"
    r"|pastrami|salami|pollock|hake|calamari|scallops?\b|prawn|\bdeli\b"
    r"|carnitas|barbacoa|meatloaf|halibut|clam|bison|venison|hot dog|oxtail"
    r"|bolognese|donair|carne asada|smoked meat|meat lover|corn dog|pogo"
    r"|muffaletta|moussaka|eggs benedict|western omelette|merguez|kofta",
    re.IGNORECASE,
)
_NOT_MEAT_RE = re.compile(
    r"beefless|meatless|vegan|veggie|plant.based|vegetarian|tofu|simulated"
    r"|falafel|\bbuns?\b|gravy|garlic sauce|shawarma rice",
    re.IGNORECASE,
)


def is_meat(name: str) -> bool:
    return bool(_MEAT_RE.search(name)) and not _NOT_MEAT_RE.search(name)


# -----------------------------
# Emoji maps
# -----------------------------
MEAL_EMOJI = {
    "breakfast": "☀️",
    "lunch":     "🌞",
    "dinner":    "🌚",
}
STATION_EMOJI = {
    # canonical names (see _station_key for how page names map here)
    "grill": "🍖🍗🍔",
    "rooted": "🥔🍠🥕",
    "pure": "🥗🥦🥬",
    "a la minute": "🕔🕐🕧",
    "trattoria": "🍝🍕🍅",
    "world flavours": "🌍🌎🌍",
}

# Fixed print order (requested: Grill, Rooted, World, Trattoria, a la minute).
# Anything not listed here (e.g. Pure) falls back to alphabetical, after
# the explicitly ordered stations.
STATION_ORDER = ["grill", "rooted", "world flavours", "trattoria", "a la minute"]

# Diet tags shown as emoji instead of text. Keys are the parser's
# normalized tag names.
TAG_EMOJI = {
    "vegan": "🌱",
    "vegetarian": "🥕",
    "halal": "☪️",
    "spicy": "🌶️",
    "sustainable": "🐟",
    "gluten-free": "🌾🚫",
    "dairy-free": "🥛🚫",
    "nut-free": "🥜🚫",
    "contains-nuts": "🥜⚠️",
}
# Compact lines are already long; allergen tags only make the full layout.
COMPACT_TAGS = {"vegan", "vegetarian", "halal", "spicy", "sustainable"}

NEW_MARK = "✨"


def _station_key(name: str) -> str:
    """'The Grill' -> 'grill', 'À la minute' -> 'a la minute'. uOttawa
    renamed both in fall 2026, which silently dropped their emoji."""
    key = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    key = " ".join(key.lower().split())
    if key.startswith("the "):
        key = key[4:]
    return key


def _station_emoji(name: str) -> str:
    key = _station_key(name)
    if key in STATION_EMOJI:
        return STATION_EMOJI[key]
    if "pure" in key or "plant" in key:
        return STATION_EMOJI["pure"]
    return ""


def _station_sort_key(name: str):
    key = _station_key(name)
    if key in STATION_ORDER:
        return (0, STATION_ORDER.index(key))
    return (1, key)


def _strip_header_mark(name: str) -> str:
    return name.lstrip("*").strip()


def _is_header(item: Dict[str, Any]) -> bool:
    """uOttawa prefixes a build-your-own station's title with '*'
    ('*Build your own nachos'); every other item in that station/meal is
    one of its components."""
    return item["name"].startswith("*")


def _is_halal(item: Dict[str, Any]) -> bool:
    tags = {t.lower() for t in item.get("tags", [])}
    return "halal" in tags or "halal" in item["name"].lower()


def _clean_halal_name(name: str) -> str:
    name = re.sub(r"\s*\(halal\)", "", name, flags=re.IGNORECASE)
    name = re.sub(r"^halal\s+", "", name, flags=re.IGNORECASE)
    return name.strip()


def _render_item(
    item: Dict[str, Any],
    compact: bool,
    pro_marks: bool,
    new_items: set,
) -> str:
    tags = [t.lower() for t in item.get("tags", [])]
    name = item["name"]
    halal = _is_halal(item)
    is_new = name.strip().lower() in new_items

    spicy = "spicy" in tags
    if pro_marks:
        if halal:
            name = _clean_halal_name(name)
        tags = [t for t in tags if t not in ("halal", "spicy")]
    if compact:
        tags = [t for t in tags if t in COMPACT_TAGS]

    text = html.escape(name, quote=False)
    if pro_marks and halal:
        text = f"<u>{text}</u>"
    if pro_marks and spicy:
        text = f"<i>{text}</i>"
    if is_new:
        text = f"<b>{text}</b>"
    if is_new:
        text = f"{NEW_MARK}{text}"
    tag_str = "".join(TAG_EMOJI.get(t, "") for t in tags)
    return f"{text} {tag_str}".rstrip()


def format_station_menu(
    station_data: Dict[str, Dict[str, List[Dict[str, Any]]]],
    remove_blacklisted: bool = False,
    remove_vegetarian: bool = False,
    meals_to_include: str = "breakfast,lunch,dinner",
    compact: bool = False,
    meat_only: bool = False,
    pro_marks: bool = False,
    new_items: Iterable[str] = (),
    bar_titles_only: bool = False,
) -> str:
    """
    Returns Telegram-HTML text. Options:
      - remove_blacklisted: drop config.BLACKLIST items
      - remove_vegetarian: drop vegetarian/vegan-tagged items
      - meat_only: keep only items whose name names a meat or fish
      - meals_to_include: comma-separated subset of breakfast/lunch/dinner
      - compact: one line per station (emoji + comma-joined items), no
        station names or meal words. The "pro" channel layout.
      - pro_marks: halal underlined instead of ☪️, spicy in italics instead
        of 🌶️, "Build your own" dropped from bar titles
      - new_items: lowercase names to mark ✨ and bold inline
      - bar_titles_only: a build-your-own bar shows its title, not its
        toppings (keeps the main channel's two-week overview short)
    Stations with nothing left after filtering are skipped. A '*' build-
    your-own title becomes a 'Title: a, b, c' group, dropped if all its
    components were filtered out.
    """
    new_set = {n.strip().lower() for n in new_items}
    wanted = {m.strip().lower() for m in meals_to_include.split(",") if m.strip()}
    meals_iter = [m for m in ("breakfast", "lunch", "dinner") if m in wanted]

    def keep(it, meal):
        name = it["name"]
        if remove_blacklisted and is_blacklisted(name, meal):
            return False
        if remove_vegetarian:
            tags = {t.lower() for t in it.get("tags", [])}
            if "vegetarian" in tags or "vegan" in tags:
                return False
        if meat_only and not is_meat(name):
            return False
        return True

    def render(it):
        return _render_item(it, compact, pro_marks, new_set)

    lines: List[str] = []
    for meal in meals_iter:
        meal_lines: List[str] = []
        stations = sorted(
            (s for s, meals in station_data.items() if meal in meals),
            key=_station_sort_key,
        )
        for station in stations:
            items = station_data[station][meal]
            headers = [it for it in items if _is_header(it)]
            header = headers[0] if headers else None
            rest = [it for it in items if not _is_header(it)]
            rest = [it for it in rest if keep(it, meal)]
            if header and remove_blacklisted and is_blacklisted(header["name"], meal):
                header = None
            if not rest:   # skip empty stations (a header alone says nothing)
                continue
            # '*Braised lamb bowl' whose only component is 'Braised Lamb Bowl'
            if header and any(
                it["name"].strip().lower() == _strip_header_mark(header["name"]).lower() for it in rest
            ):
                header = None

            st_emoji = _station_emoji(station)
            rendered = [render(it) for it in rest]
            if header and bar_titles_only:
                rendered = []
            title = _strip_header_mark(header["name"]) if header else ""
            if title and pro_marks:  # "Build your own nachos" -> "Nachos"
                title = re.sub(r"^build your own\s+", "", title, flags=re.IGNORECASE)
                title = title[:1].upper() + title[1:]
            title = html.escape(title, quote=False)

            if compact:
                body = ", ".join(rendered)
                if title:
                    body = f"{title}: {body}" if body else title
                meal_lines.append(f"{st_emoji} {body}".strip())
            else:
                meal_lines.append(f"{html.escape(station, quote=False)} {st_emoji}".rstrip())
                if title:
                    meal_lines.append(f"{title}:")
                    meal_lines.extend(f"  {r}" for r in rendered)
                else:
                    meal_lines.extend(rendered)
                meal_lines.append("")

        if meal_lines:  # only print meal if it has stations with items
            if compact:
                lines.append(MEAL_EMOJI.get(meal, ""))
            else:
                lines.append(f"{meal.capitalize()} {MEAL_EMOJI.get(meal, '')}".rstrip())
            lines.extend(meal_lines)
            lines.append("")  # gap between meals

    return "\n".join(lines).strip()
