import requests
from bs4 import BeautifulSoup
from telegram import Bot
from formatter import construct_message
import os

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL")

def main():
    bot = Bot(token=BOT_TOKEN)
    content = construct_message(TARGET_URL)
    bot.send_message(chat_id=CHANNEL_ID_1, text=content)

if __name__ == "__main__":
    main()
