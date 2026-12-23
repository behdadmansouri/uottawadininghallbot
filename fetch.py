"""GET with retries, shared by the bot and the site refresh. uOttawa's page
times out now and then for a single day while the rest load fine."""
import datetime as dt
import re
import time

import requests

BACKOFF_S = (5, 20)  # waits between the three attempts
TIMEOUT_S = 20


# Drupal prints the query it answered into the page.
_ANSWERED_FOR = re.compile(r'"currentQuery":\{[^}]*"menu-date":"([\d-]+)"')


class BadPage(requests.RequestException):
    """The page arrived, but cut short or for another day."""


def check_menu_page(text: str, day: dt.date) -> None:
    """Half a page parses into half a menu, or into a closed day, and nobody
    would notice; a cached page for another day would post the wrong menu."""
    if "</html>" not in text[-2000:].lower():
        raise BadPage(f"{day}: the page is cut off")
    answered = _ANSWERED_FOR.search(text)
    if answered and answered[1] != day.isoformat():
        raise BadPage(f"{day}: got the page for {answered[1]}")


def menu_page(session: requests.Session, url: str, day: dt.date) -> str:
    return get(session, url, {"menu-date": day.isoformat()},
               check=lambda resp: check_menu_page(resp.text, day)).text


def get(session: requests.Session, url: str, params: dict, check=lambda resp: None) -> requests.Response:
    for wait in (*BACKOFF_S, None):
        try:
            resp = session.get(url, params=params, timeout=TIMEOUT_S)
            if resp.status_code != 429 and resp.status_code < 500:
                resp.raise_for_status()  # a 404 won't get better by asking again
                check(resp)
                return resp
            error = requests.HTTPError(f"HTTP {resp.status_code} for {params}", response=resp)
        except (requests.ConnectionError, requests.Timeout, BadPage,
                requests.exceptions.ChunkedEncodingError) as e:
            error = e
        if wait is None:
            raise error
        print(f"retrying {params} in {wait}s: {error}")
        time.sleep(wait)
