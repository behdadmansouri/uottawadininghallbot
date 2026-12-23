"""GET with retries, shared by the bot and the site refresh. uOttawa's page
times out now and then for a single day while the rest load fine."""
import time

import requests

BACKOFF_S = (5, 20)  # waits between the three attempts
TIMEOUT_S = 20


def get(session: requests.Session, url: str, params: dict) -> requests.Response:
    for wait in (*BACKOFF_S, None):
        try:
            resp = session.get(url, params=params, timeout=TIMEOUT_S)
            if resp.status_code != 429 and resp.status_code < 500:
                resp.raise_for_status()  # a 404 won't get better by asking again
                return resp
            error = requests.HTTPError(f"HTTP {resp.status_code} for {params}", response=resp)
        except (requests.ConnectionError, requests.Timeout) as e:
            error = e
        if wait is None:
            raise error
        print(f"retrying {params} in {wait}s: {error}")
        time.sleep(wait)
