"""
Turns the dining hall page's HTML into a plain data structure:
    {station: {meal: [ {name, tags}, ... ] } }
No formatting or filtering decisions live here -- that's formatter.py.
"""
from bs4 import BeautifulSoup, NavigableString
from typing import Dict, List, Any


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
    return " ".join(name.split()).strip(" ​-–—")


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
        # uOttawa's wording since fall 2026
        "made without gluten": "gluten-free",
        "made without dairy": "dairy-free",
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
                # Dedupe by name (case-insensitive) within this station/meal.
                # The source markup sometimes repeats the same <li> several
                # times; keep the first occurrence's tags.
                seen: Dict[str, Dict[str, Any]] = {}
                for li in ul.select("li.product-name"):
                    name = _li_name(li)
                    if not name:
                        continue
                    key = name.strip().lower()
                    if key in seen:
                        continue
                    seen[key] = {"name": name, "tags": _li_tags(li)}
                items = list(seen.values())

                if items:
                    existing = out.setdefault(station, {}).setdefault(meal, [])
                    existing_keys = {it["name"].strip().lower() for it in existing}
                    for it in items:
                        key = it["name"].strip().lower()
                        if key not in existing_keys:
                            existing.append(it)
                            existing_keys.add(key)

    return out


def parse_menu_from_html(html: str) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    soup = BeautifulSoup(html, "html.parser")
    return _scrape_station_meals(soup)
