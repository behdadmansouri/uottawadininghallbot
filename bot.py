import requests
from bs4 import BeautifulSoup
from telegram import Bot
from parser import parse_menu_from_html
from formatter import format_station_menu
from history import load_history, save_history, find_special_items
import argparse
import asyncio
import datetime
import os

# Load from GitHub Secrets (more secure than hardcoding)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID_1 = os.getenv("CHANNEL_ID_1")
CHANNEL_ID_2 = os.getenv("CHANNEL_ID_2")
TARGET_URL = os.getenv("TARGET_URL")
HISTORY_FILE = os.getenv("HISTORY_FILE", "history.json")

async def main():
    bot = Bot(token=BOT_TOKEN)

    resp = requests.get(TARGET_URL, timeout=20)
    resp.raise_for_status()
    menu = parse_menu_from_html(resp.text)

    text = format_station_menu(menu)

    text_pro = format_station_menu(
        menu,
        remove_blacklisted=True,
        remove_vegetarian=True,
        meals_to_include="lunch,dinner",
        compact=True,
    )

    # Anomaly alert: flag items not seen in a while so the channel isn't
    # spammed daily with the same rotating menu. Cold start (no history
    # file yet) just seeds the file and alerts nothing.
    history = load_history(HISTORY_FILE)
    special_items = find_special_items(menu, history, datetime.date.today())
    save_history(HISTORY_FILE, history)

    if special_items:
        special_note = "\n\n✨ New/rare today: " + ", ".join(special_items)
        text += special_note
        text_pro += special_note

    text = _clip_to_telegram_limit(text)
    text_pro = _clip_to_telegram_limit(text_pro)

    await bot.send_message(chat_id=CHANNEL_ID_1, text=text)
    await bot.send_message(chat_id=CHANNEL_ID_2, text=text_pro)
    print("success")


TELEGRAM_MAX_LEN = 4096


def _clip_to_telegram_limit(text: str, limit: int = TELEGRAM_MAX_LEN) -> str:
    """Telegram rejects messages over 4096 chars outright. Trim with a
    visible marker rather than let send_message() fail silently in a cron job."""
    if len(text) <= limit:
        return text
    marker = "\n…(truncated)"
    return text[: limit - len(marker)] + marker
    

if __name__ == "__main__":
    asyncio.run(main())

