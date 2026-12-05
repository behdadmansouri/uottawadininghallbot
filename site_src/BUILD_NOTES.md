# Static site: build notes

## Files
| File | Purpose |
|---|---|
| `site_build.py` | Generator: `site/data/*.json` -> `_site/` (index, day pages, archive, search, sitemap, robots, llms.txt, JSON-LD) |
| `site_src/style.css`, `site_src/search.js` | Copied verbatim into `_site/` (no build tools, no CDNs) |
| `backfill.py` | `--start/--end [--out] [--force]`: fetches `?menu-date=`, 1 req/s, timeout 20, skips empty days, atomic writes |
| `tests/test_site.py` | 10 tests on two small fixtures in `tmp_path` |
| `site/data/2026-08-19.json` ... `2026-12-22.json` | 126 backfilled days (1.4 MB) |

## Source data range (checked 2026-12-04)
- `?menu-date=` serves every day of the fall term, weekends included: **2026-08-19 through 2026-12-22**. Aug 6-18 return an empty menu, and so do Dec 23 onward and January 2026 (the page does not keep the previous term).
- So the archive grows only from what the bot saves each day. The page drops a term once it ends.

## Build
```
python site_build.py --data site/data --out _site [--today YYYY-MM-DD]
```
`--today` defaults to today's date in America/Toronto. With 126 days, `_site` is 4.2 MB: index.html 156 KB (10 KB gzipped), a day page about 32 KB, search.json 220 KB (552 dishes).

## Wiring for the main thread
1. bot.py writes `site/data/<date>.json` each day. The daily workflow also commits `site/data/` along with `history.json`.
2. To keep "Coming up" fresh, add a daily step `python backfill.py --start <today> --end <today+21> --force` (about 22 requests at 1/s). Upcoming menus can change, so this step uses `--force`. Without it, upcoming days appear only once they are already in data.
3. Pages deploy after the bot step: `python site_build.py`, then `actions/upload-pages-artifact@v3` with `path: _site`, then `actions/deploy-pages@v4`. The deploy job needs `permissions: pages: write, id-token: write` and `environment: github-pages`.
4. In repo settings, set Pages to Source: GitHub Actions. This is a one-time click.
5. Add `_site/` to `.gitignore`.
6. Fill `TELEGRAM_CHANNELS` in `site_build.py`. Its keys are labels and its values are `https://t.me/...` URLs. The "Follow on Telegram" section renders only the links that are set.

## Open questions
- Meta descriptions pick a main dish for each station: the first meat dish that is not banlisted, otherwise the first item. Fall sides missing from the banlist can still show up for vegetarian-only stations, the same leak the bot has.
- Not verified in a real browser. Headless Chromium on this laptop fails because a library is missing (`libsimdutf.so.37`). The HTML was checked by tests and by reading the output. Nobody has seen the CSS layout or tried search.js live.
- The data JSON uses `indent=1`. If bot.py writes a different format, only the git diffs change; the builder does not care.
