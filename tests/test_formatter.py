import pytest
from bs4 import BeautifulSoup
from formatter import cleaner
from config import CLASS_NAMES
import os

INPUT_FILE = os.getenv("URL_ON_FILE")

def test_cleaner():
    try: #BORE
        with open(INPUT_FILE, "r", encoding="utf-8") as f: #BORE
            html_content = f.read()
        soup = BeautifulSoup(html_content, 'html.parser')
        elements = soup.find_all(class_=CLASS_NAMES)
        message = cleaner(elements)
        assert isinstance(message, str)
        print(message)
    except IOError as e: #BORE
        pytest.fail(f"Error reading from {INPUT_FILE}: {e}") #BORE