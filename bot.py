import requests
from bs4 import BeautifulSoup
from telegram import Bot
from formatter import cleaner
import asyncio
import os

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL")

def fetch_content(TARGET_URL):
    response = requests.get(TARGET_URL)
    if response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')
        elements = soup.find_all(class_=CLASS_NAMES)
        return elements
    else:
        print("couldn't fetch content")

async def main():
    bot = Bot(token=BOT_TOKEN)
    elements = fetch_content(TARGET_URL)
    content1 = cleaner(elements, pro=False)
    content2 = cleaner(elements, pro=True)
    print(content1)
    await bot.send_message(chat_id=CHANNEL_ID_1, text=content1)
    await bot.send_message(chat_id=CHANNEL_ID_2, text=content2)
    print("success")
    

if __name__ == "__main__":
    asyncio.run(main())

