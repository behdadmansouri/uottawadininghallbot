"""
The day's menu as a 1080x1920 JPEG for an Instagram Story.

    python story_image.py --date YYYY-MM-DD [--data site/data] [--out story.jpg]

site_build.py also writes today's to _site/story/YYYY-MM-DD.jpg, since the
Graph API fetches the picture from a public URL. Nothing here posts anything.

A full day is 60+ dishes, so this shows a few per station (minus the
formatter's banlist, meat and fish first) and points to the site.
"""
import argparse
import datetime as dt
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from formatter import is_blacklisted, is_meat
from site_build import (
    SITE_NAME,
    SRC_DIR,
    display_name,
    group_entries,
    item_tags,
    load_days,
    ordered_stations,
)

SIZE = W, H = 1080, 1920
# Instagram draws its own controls over the top and bottom of a story.
TOP, BOTTOM = 250, H - 340
MARGIN, GUTTER = 60, 48
FOOTER_H = 130

BG, FG, MUTED, ACCENT, LINE = "#fafaf7", "#1d1d1f", "#666666", "#8f001a", "#e4e2dc"
# tag -> (letter in the badge, colour); drawn in this order, explained in the legend
BADGES = {
    "halal": ("H", "#00695c"),
    "vegan": ("V", "#2e7d32"),
    "vegetarian": ("Vg", "#827717"),
    "spicy": ("S", "#c62828"),
}
MAIN_MEALS = ["lunch", "dinner"]


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "OpenSans-Bold.ttf" if bold else "OpenSans-Regular.ttf"
    return ImageFont.truetype(str(SRC_DIR / "fonts" / name), size)


def pick_dishes(items: list, meal: str, limit: int) -> list:
    """[(name, [badge tags])], meat and fish first, sides dropped."""
    dishes = []
    for entry in group_entries(items):
        if entry[0] == "byo":
            dishes.append((entry[1], []))
        elif not is_blacklisted(entry[1]["name"], meal):
            tags = item_tags(entry[1])
            # vegan already says vegetarian
            shown = [t for t in BADGES if t in tags and not (t == "vegetarian" and "vegan" in tags)]
            dishes.append((display_name(entry[1]), shown))
    dishes.sort(key=lambda d: not is_meat(d[0]))  # stable: page order otherwise
    return dishes[:limit]


def story_meals(menu: dict) -> list:
    """Lunch and dinner; whatever else is served when neither is."""
    present = [m for m in MAIN_MEALS if any(menu[s].get(m) for s in menu)]
    return present or sorted({m for s in menu for m in menu[s] if menu[s][m]})[:2]


def wrap(text: str, fnt, width: float, max_lines: int = 2) -> list:
    """Greedy wrap; what doesn't fit in max_lines ends in an ellipsis."""
    lines, words = [], text.split()
    while words and len(lines) < max_lines:
        n = 1
        while n < len(words) and fnt.getlength(" ".join(words[:n + 1])) <= width:
            n += 1
        lines.append(" ".join(words[:n]))
        words = words[n:]
    if words:
        lines[-1] += "…"
    for i, line in enumerate(lines):
        if fnt.getlength(line) > width:
            line = line.rstrip("…")
            while line and fnt.getlength(line + "…") > width:
                line = line[:-1]
            lines[i] = line.rstrip(" ,") + "…"
    return lines


def draw_badge(draw, x: float, cy: float, tag: str, d: int) -> None:
    letter, colour = BADGES[tag]
    draw.ellipse((x, cy - d / 2, x + d, cy + d / 2), fill=colour)
    draw.text((x + d / 2, cy), letter, font=font(int(d * .55), True), fill="white", anchor="mm")


def draw_column(draw, menu: dict, meal: str, x: int, y: int, width: int,
                size: int, limit: int) -> int:
    """Draw one meal and return the y it ends at. The same code measures (on a
    throwaway canvas) and draws, so the two can't disagree."""
    body, line_h, badge = font(size), int(size * 1.28), int(size * .95)
    draw.text((x, y), meal.capitalize(), font=font(46, True), fill=ACCENT)
    y += 66
    draw.line((x, y, x + width, y), fill=ACCENT, width=4)
    y += 14
    for station in ordered_stations(menu):
        dishes = pick_dishes(menu[station].get(meal, []), meal, limit)
        if not dishes:
            continue
        label = wrap(station.upper(), font(size - 6, True), width, 1)[0]
        draw.text((x, y), label, font=font(size - 6, True), fill=MUTED)
        y += int(size * 1.2)
        for name, tags in dishes:
            lines = wrap(name, body, width - len(tags) * (badge + 6) - (8 if tags else 0))
            for line in lines:
                draw.text((x, y), line, font=body, fill=FG)
                y += line_h
            bx = x + body.getlength(lines[-1]) + 10
            for tag in tags:
                draw_badge(draw, bx, y - line_h + size * .72, tag, badge)
                bx += badge + 6
        y += int(size * .6)
    return y


def render_story(day: dt.date, menu: dict) -> Image.Image:
    img = Image.new("RGB", SIZE, BG)
    draw = ImageDraw.Draw(img)
    draw.text((MARGIN, TOP), "uOttawa Dining Hall", font=font(40), fill=MUTED)
    draw.text((MARGIN, TOP + 48), f"{day:%A, %B} {day.day}", font=font(68, True), fill=FG)
    top = TOP + 170

    meals = story_meals(menu)
    if meals:
        width = (W - 2 * MARGIN - GUTTER * (len(meals) - 1)) // len(meals)
        columns = [(m, MARGIN + i * (width + GUTTER)) for i, m in enumerate(meals)]
        scratch = ImageDraw.Draw(Image.new("RGB", (W, 6000)))
        # More dishes beats bigger type, down to the smallest size still read on a phone.
        options = [(n, s) for n in (4, 3, 2, 1) for s in (36, 34, 32, 30, 28)]
        for limit, size in options:
            ends = [draw_column(scratch, menu, m, x, top, width, size, limit) for m, x in columns]
            if max(ends) <= BOTTOM - FOOTER_H:
                break
        else:
            raise ValueError(f"{day}: the menu does not fit a story even at one dish per station")
        for m, x in columns:
            draw_column(draw, menu, m, x, top, width, size, limit)

    y = BOTTOM - FOOTER_H + 16
    draw.line((MARGIN, y, W - MARGIN, y), fill=LINE, width=3)
    x, y = MARGIN, y + 34
    for tag in BADGES:
        draw_badge(draw, x, y, tag, 32)
        draw.text((x + 42, y), tag, font=font(28), fill=MUTED, anchor="lm")
        x += 42 + font(28).getlength(tag) + 36
    draw.text((MARGIN, y + 48), f"A few dishes per station. All of it: search “{SITE_NAME}”",
              font=font(28), fill=MUTED, anchor="lm")
    return img


def save_story(day: dt.date, menu: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    render_story(day, menu).save(path, "JPEG", quality=90)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render one day's menu as a story image.")
    ap.add_argument("--date", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--data", default="site/data", type=Path)
    ap.add_argument("--out", default="story.jpg", type=Path)
    args = ap.parse_args(argv)
    menu = load_days(args.data).get(args.date)
    if not menu:
        print(f"no menu for {args.date}")
        return 1
    print(save_story(args.date, menu, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
