import requests
from bs4 import BeautifulSoup
from telegram import Bot
import os

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL")

def fetch_content():
    url = TARGET_URL  # Change to your website
    r = requests.get(url)
    soup = BeautifulSoup(r.text, "html.parser")

    # Example: first headline
    return soup.find("h1").text.strip()

def main():
    bot = Bot(token=BOT_TOKEN)
    content = fetch_content()
    bot.send_message(chat_id=CHANNEL_ID_1, text=content)

if __name__ == "__main__":
    main()
