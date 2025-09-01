import pytest
import json
from new_formatter import parse_menu_from_html, format_station_menu
from pathlib import Path
import requests
import os

TARGET_URL = os.getenv("TARGET_URL")
URL_EXAMPLE_ON_FILE = os.getenv("URL_EXAMPLE_ON_FILE")
URL_ON_FILE = os.getenv("URL_ON_FILE")

def test_parse_menu_from_url():
    resp = requests.get(TARGET_URL, timeout=20)
    resp.raise_for_status()
    menu = parse_menu_from_html(resp.text)
    resulting_json = json.dumps(menu, indent=2, ensure_ascii=False)

    print(resulting_json)
    assert isinstance(resulting_json, str)


def test_parse_menu_from_example_html():
    html = Path(URL_EXAMPLE_ON_FILE).read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    resulting_json = json.dumps(menu, indent=2, ensure_ascii=False)

    print(resulting_json)
    assert isinstance(resulting_json, str)

def test_parse_menu_from_full_html():
    html = Path(URL_ON_FILE).read_text(encoding="utf-8", errors="ignore")
    menu = parse_menu_from_html(html)
    resulting_json = json.dumps(menu, indent=2, ensure_ascii=False)

    print(resulting_json)
    assert isinstance(resulting_json, str)
    

    text = format_station_menu(
        menu,
        remove_blacklisted=True,
        remove_vegetarian=True,
        meals_to_include="lunch,dinner",
    )

    print(text)