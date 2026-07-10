from bs4 import BeautifulSoup

from parser import parse_menu_from_html, _li_name, _li_tags
from conftest import FIXTURE_HTML


def test_parses_fixture_into_expected_stations():
    html = FIXTURE_HTML.read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    assert menu, "expected at least one station to be parsed"
    for station, meals in menu.items():
        assert meals, f"station {station!r} has no meals"
        for meal, items in meals.items():
            assert meal in {"breakfast", "lunch", "dinner"}
            assert items, f"{station}/{meal} parsed with zero items"


def test_no_duplicate_items_within_a_station_meal():
    html = FIXTURE_HTML.read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    for station, meals in menu.items():
        for meal, items in meals.items():
            names = [it["name"].strip().lower() for it in items]
            assert len(names) == len(set(names)), (
                f"duplicate item(s) in {station}/{meal}: "
                f"{[n for n in names if names.count(n) > 1]}"
            )


def test_li_name_ignores_icon_child_text():
    # Regression test: the arrow icon inside <li> used to leak
    # "keyboard_arrow_right" into the item name.
    html = """
    <li class="product-name">
        <span class="material-icons">keyboard_arrow_right</span>
        Grilled Chicken
    </li>
    """
    li = BeautifulSoup(html, "html.parser").find("li")
    assert _li_name(li) == "Grilled Chicken"


def test_li_tags_reads_diet_icon_alt_text():
    html = """
    <li class="product-name">
        Tofu Stir Fry
        <span class="diet-icon"><img alt="Vegan"></span>
        <span class="diet-icon"><img alt="Gluten Free"></span>
    </li>
    """
    li = BeautifulSoup(html, "html.parser").find("li")
    assert _li_tags(li) == ["gluten-free", "vegan"]
