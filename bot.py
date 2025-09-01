import requests
from bs4 import BeautifulSoup
from telegram import Bot
from new_formatter import parse_menu_from_html, format_station_menu
import argparse
import asyncio
import os

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL")

async def main():
    bot = Bot(token=BOT_TOKEN)

    resp = requests.get(TARGET_URL, timeout=20)
    resp.raise_for_status()
    menu = parse_menu_from_html(resp.text)    
    

    text = format_station_menu(
        menu,
        remove_blacklisted=False,
        remove_vegetarian=False,
        meals_to_include="lunch,dinner",
    )

    text_pro = format_station_menu(
        menu,
        remove_blacklisted=True,
        remove_vegetarian=True,
        meals_to_include="lunch,dinner",
    )

    await bot.send_message(chat_id=CHANNEL_ID_1, text=text)
    await bot.send_message(chat_id=CHANNEL_ID_2, text=text_pro)
    print("success")
    

if __name__ == "__main__":
    asyncio.run(main())

