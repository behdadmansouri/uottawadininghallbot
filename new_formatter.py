from bs4 import BeautifulSoup
from typing import Dict, List, Any, Optional

# --- helpers ---------------------------------------------------------------

def _extract_dish_name(li) -> str:
    """
    Get the dish's visible text and strip the leading material icon text
    (e.g., 'keyboard_arrow_right') if present.
    """
    text = li.get_text(" ", strip=True)
    if text.lower().startswith("keyboard_arrow_right "):
        text = text[len("keyboard_arrow_right "):]
    return text

def _extract_tags(li) -> List[str]:
    """
    Gather diet/attribute tags from <span class="diet-icon"><img alt="..."></span>.
    Normalize a few common variants (gluten-free, dairy-free, etc.).
    """
    norm = {
        "vegetarian": "vegetarian",
        "vegan": "vegan",
        "halal": "halal",
        "seafood": "seafood",
        "gluten free": "gluten-free",
        "gluten-free": "gluten-free",
        "dairy free": "dairy-free",
        "dairy-free": "dairy-free",
        "contains nuts": "contains-nuts",
        "nut free": "nut-free",
    }
    tags = []
    for img in li.select("span.diet-icon img"):
        alt = (img.get("alt") or "").strip().lower()
        if alt:
            tags.append(norm.get(alt, alt))
    return sorted(set(tags))

def parse_menu_from_html(html: str) -> Dict[str, List[Dict[str, Any]]]:
    """
    Returns:
      {
        "breakfast": [{"name": "...","tags":[...]}],
        "lunch":     [{"name": "...","tags":[...]}],
        "dinner":    [{"name": "...","tags":[...]}],
      }
    """
    soup = BeautifulSoup(html, "html.parser")
    menu: Dict[str, List[Dict[str, Any]]] = {"breakfast": [], "lunch": [], "dinner": []}

    # Each meal section is an <h5 class="meal-title"> followed by a <ul> of dishes.
    for meal_header in soup.select("h5.meal-title"):
        meal = meal_header.get_text(strip=True).lower()
        if meal not in menu:
            continue

        ul = meal_header.find_next_sibling("ul")
        if not ul:
            continue

        for li in ul.select("li.product-name"):
            name = _extract_dish_name(li)
            if not name:
                continue
            tags = _extract_tags(li)
            menu[meal].append({"name": name, "tags": tags})

    return menu