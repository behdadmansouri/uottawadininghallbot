import requests
from bs4 import BeautifulSoup
import os

OUTPUT_FILE = os.getenv("URL_ON_FILE")
TARGET_URL = os.getenv("TARGET_URL")

def fetch_and_save(TARGET_URL, OUTPUT_FILE):
    try:
        response = requests.get(TARGET_URL)
        response.raise_for_status()  # Raise HTTPError for bad responses (4xx or 5xx)
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            f.write(response.text)
        print(f"Content from {TARGET_URL} saved to {OUTPUT_FILE}")
    except requests.exceptions.RequestException as e:
        print(f"Error fetching content from {TARGET_URL}: {e}")
    except IOError as e:
        print(f"Error writing to {OUTPUT_FILE}: {e}")

if __name__ == "__main__":
    fetch_and_save(TARGET_URL, OUTPUT_FILE)
