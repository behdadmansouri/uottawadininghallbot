"""
Posts the day's messages so that a dropped connection neither loses one nor
posts it twice, within a run or across a rerun.

The day's messages are written to posted.json before the first send, and every
confirmed send is ticked off there. A rerun for the same day carries on from
that list and posts nothing if it is finished.

The hard case is a connection that dies after Telegram got the message but
before its answer came back. Telegram has no "was this delivered?" call, but
message ids in a channel only go up, so the lost one can only sit just after
the last id we know. Editing that message into the text it already has changes
nothing and says whether it exists: "message is not modified" means delivered.

posted.json is public: channels are "main" and "pro", never their ids.
"""
import json
import time
from pathlib import Path

import requests

PROBE_IDS = 30    # other admins may have posted since our last message
SETTLE_S = 5      # let Telegram finish what it was doing before asking
RETRIES = 4


class Unsure(RuntimeError):
    """A message may or may not be up and there is no way to find out."""


class Refused(RuntimeError):
    """Telegram answered no: the message is certainly not posted."""

    def __init__(self, method: str, status: int, body: str, retry_after: int = 0):
        super().__init__(f"Telegram {method} {status}: {body}")
        self.status = status
        self.retry_after = retry_after


class Outbox:
    """`api(method, payload)` returns Telegram's result, raises Refused when
    Telegram says no, and lets requests' exceptions through."""

    def __init__(self, path, api, chat_ids: dict, sleep=time.sleep):
        self.path = Path(path)
        self.api = api
        self.chat_ids = chat_ids
        self.sleep = sleep
        self.state = {"date": "", "warnings": [], "chats": {}}
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    # -- the day's list -----------------------------------------------------
    def has_plan(self, day) -> bool:
        return self.state["date"] == day.isoformat()

    def finished(self) -> bool:
        return all(c["sent"] == len(c["messages"]) for c in self.state["chats"].values())

    def plan(self, day, messages: dict, warnings: list) -> None:
        """Replace the list. An older day's leftovers are dropped (that menu is
        over), but first settle whether its last message went out: the ids
        after it are only safe to probe if none of them is ours."""
        old = self.state["chats"]
        for name, chat in old.items():
            if chat.get("pending"):
                try:
                    self._settle(name, chat)
                except Unsure as e:
                    print(f"WARNING: {e}")
        self.state = {"date": day.isoformat(), "warnings": warnings, "chats": {
            name: {"last_id": old.get(name, {}).get("last_id"), "sent": 0, "pending": False,
                   "messages": texts}
            for name, texts in messages.items()
        }}
        self._save()

    # -- sending ------------------------------------------------------------
    def flush(self) -> int:
        """Post whatever is left; returns how many went out now."""
        count = 0
        for name, chat in self.state["chats"].items():
            while chat["sent"] < len(chat["messages"]):
                if not (chat["pending"] and self._settle(name, chat)):
                    self._send(name, chat)
                count += 1
        return count

    def _done(self, chat: dict, message_id: int) -> None:
        chat.update(last_id=message_id, sent=chat["sent"] + 1, pending=False)
        self._save()

    def _send(self, name: str, chat: dict) -> None:
        payload = {
            "chat_id": self.chat_ids[name],
            "text": chat["messages"][chat["sent"]],
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        for attempt in range(RETRIES):
            chat["pending"] = True  # on disk first: a killed run must leave a trace
            self._save()
            try:
                self._done(chat, self.api("sendMessage", payload)["message_id"])
                return
            except Refused as e:
                if e.status < 500:
                    chat["pending"] = False
                    self._save()
                    if e.status != 429 or attempt == RETRIES - 1:
                        raise
                    self.sleep(e.retry_after or 5)
                    continue
                error = e
            except requests.RequestException as e:
                error = e
            # The exception text holds the URL, and that holds the bot token.
            print(f"no answer from Telegram ({type(error).__name__}), checking if it arrived")
            self.sleep(SETTLE_S * (attempt + 1))
            if self._settle(name, chat):
                return
        raise RuntimeError(f"Telegram unreachable: {name} message {chat['sent'] + 1} not posted")

    def _settle(self, name: str, chat: dict) -> bool:
        """Did the unconfirmed message arrive? Clears `pending` either way."""
        if chat["last_id"] is None:
            raise Unsure(f"{name} message {chat['sent'] + 1} may already be posted; check the channel")
        for message_id in range(chat["last_id"] + 1, chat["last_id"] + 1 + PROBE_IDS):
            if self._is_ours(name, message_id, chat["messages"][chat["sent"]]):
                self._done(chat, message_id)
                return True
        chat["pending"] = False
        self._save()
        return False

    def _is_ours(self, name: str, message_id: int, text: str) -> bool:
        payload = {
            "chat_id": self.chat_ids[name],
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        for attempt in range(RETRIES):  # safe to repeat, unlike a send
            try:
                self.api("editMessageText", payload)
                return True
            except Refused as e:
                if "not modified" in str(e):
                    return True
                if e.status != 429 and e.status < 500:
                    return False  # no such message, or somebody else's
                self.sleep(e.retry_after or SETTLE_S)
            except requests.RequestException:
                self.sleep(SETTLE_S * (attempt + 1))
        raise RuntimeError("Telegram unreachable while checking a message; a rerun picks it up")
