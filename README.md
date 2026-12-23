# uOttawa Dining Hall menu bot

Posts the uOttawa Dining Hall menu to Telegram every night, and keeps a searchable archive on the web.

- **Full menu:** [t.me/uottawaDiningHall](https://t.me/uottawaDiningHall): every station, vegan / vegetarian / halal / spicy marked.
- **Pro:** [t.me/uottawaDiningHallPro](https://t.me/uottawaDiningHallPro): only the meat and fish dishes, lunch and dinner. Halal is underlined, spicy is in italics, and ✨ marks a dish that hasn't been on the menu for three weeks.
- **Website:** [behdadmansouri.github.io/uottawadininghallbot](https://behdadmansouri.github.io/uottawadininghallbot/): today, the coming week, every past day, and search ("when is butter chicken next?").

On Mondays both channels also get the next two weeks, one collapsed quote per day.

Unofficial: not affiliated with the University of Ottawa or its food service. The data comes from the [official menu page](https://www.uottawa.ca/campus-life/eat-campus/dining-hall/menu); check there for allergens and last-minute changes.

## How it works

A GitHub Actions cron (`.github/workflows/bot.yml`, 04:17 UTC) fetches the page with `?menu-date=`, parses it (`parser.py`), formats both channels (`formatter.py`) and posts through the Telegram Bot API (`bot.py`). It also saves each day as `site/data/<date>.json`, refreshes the next three weeks (`backfill.py`), and rebuilds the site (`site_build.py`, deployed by `site.yml`). A page that won't load is retried, then the site keeps its last copy and says so. `posted.json` lists the day's messages and how many are out, so a rerun continues instead of posting twice (`outbox.py`); it is saved to GitHub before the first message goes out and again right after, and only one run works at a time. A page that is cut off or answers for another day is never posted. If uOttawa changes the page in a way the parser can't read, the run fails; renamed stations or tags are written to `status.json`.

## Run it locally

```bash
pip install -r requirements.txt pytest
python bot.py --dry-run --date 2026-12-07   # print both channels' posts, send nothing
python site_build.py --out _site            # build the website
python story_image.py --date 2026-12-07     # the day as a 1080x1920 picture (story.jpg); --kind pro for the short one
pytest tests/
```
