"""
Twitch live announcements: asks the Twitch Helix API which of the entered streamers are live, and announces the change
from offline to live in TeamSpeak (see Bot.twitch in bot.py).

Only the Python standard library. Client ID and client secret are in manage.json (never in the repo, readable only by
the own user). The app token Twitch hands out for that stays in memory only.
"""

import calendar
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .i18n import tr_bot

ANSWER_MAX = 2 * 2**20   # Twitch answers are a few KB; nothing bigger is read

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX_URL = "https://api.twitch.tv/helix"

# Twitch login names: 4 to 25 characters, lowercase letters, digits and underscore. Twitch itself also accepts shorter
# old names, but they practically don't exist anymore.
LOGIN = re.compile(r"[a-z0-9_]{4,25}")
STREAMER_MAX = 100        # this many fit into a single request to /helix/streams
INTERVAL_MIN, INTERVAL_MAX = 60, 900
NEW_LIVE_SECONDS = 600          # if a stream is gone and back this quickly (dropout), there is no second announcement


class TwitchError(Exception):
    pass


def login_clean(text):
    """Turns an input like “Name”, “@name” or “https://twitch.tv/name” into the login name, or None."""
    text = str(text or "").strip()
    text = re.sub(r"^(https?://)?(www\.|m\.)?twitch\.tv/", "", text, flags=re.I).strip("/@ ").lower()
    return text if LOGIN.fullmatch(text) else None


def without_bbcode(text, length=200):
    """
    Text from Twitch (title, game, display name) for the TeamSpeak chat: no control characters, no line breaks and no
    square brackets, so a title like “[url=…]” or “[img]” does not work as BBCode in the chat.
    """
    text = re.sub(r"[\x00-\x1f\x7f-\x9f  ]+", " ", str(text or ""))
    text = text.replace("[", "［").replace("]", "］")   # ［ ］ look almost the same
    text = re.sub(r" {2,}", " ", text).strip()
    return text if len(text) <= length else text[:length - 1].rstrip() + "…"


class Twitch:
    """App access to the Helix API (client credentials). Fetches the token itself and renews it before it expires."""

    def __init__(self):
        self._lock = threading.Lock()
        self._access = None          # (client_id, client_secret) the token is valid for
        self._token = None
        self._until = 0.0

    def _request(self, url, data=None, head=None):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "ts6-manage-bot", **(head or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                answer = json.loads(resp.read(ANSWER_MAX))
        except urllib.error.HTTPError as err:
            try:
                text = str(json.loads(err.read(10000)).get("message") or err.reason)
            except (ValueError, AttributeError, OSError):
                text = str(err.reason)
            raise TwitchError(f"{err.code}: {text}") from None
        if not isinstance(answer, dict):   # Twitch always answers with an object
            raise ValueError(tr_bot("unknown answer from Twitch"))
        return answer

    def _fetch_token(self, client_id, secret):
        data = urllib.parse.urlencode({"client_id": client_id, "client_secret": secret,
                                        "grant_type": "client_credentials"}).encode()
        try:
            answer = self._request(TOKEN_URL, data, {"Content-Type": "application/x-www-form-urlencoded"})
        except TwitchError as err:
            raise TwitchError(tr_bot("Twitch does not accept the client ID or client secret ({error}).", error=err)) from None
        token = str(answer.get("access_token") or "")
        if not token:
            raise TwitchError(tr_bot("Twitch did not send a token."))
        self._token = token
        # Fetch a new one a few minutes before it expires.
        self._until = time.time() + max(60, int(answer.get("expires_in") or 3600) - 300)

    def live(self, client_id, secret, logins):
        """
        Returns {login: stream} for everyone who is live right now. Stream is Twitch's object with id, user_name, title,
        game_name, started_at, ... Raises TwitchError or OSError/ValueError (network).
        """
        if not client_id or not secret:
            raise TwitchError(tr_bot("Client ID or client secret is missing."))
        logins = [l for l in logins if LOGIN.fullmatch(l)][:STREAMER_MAX]
        if not logins:
            return {}
        url = f"{HELIX_URL}/streams?" + urllib.parse.urlencode(
            [("user_login", l) for l in logins] + [("first", STREAMER_MAX)])
        with self._lock:
            if self._access != (client_id, secret):
                self._access, self._token = (client_id, secret), None
            for attempt in range(2):
                if not self._token or time.time() >= self._until:
                    self._fetch_token(client_id, secret)
                try:
                    answer = self._request(url, head={"Client-Id": client_id,
                                                       "Authorization": f"Bearer {self._token}"})
                    break
                except TwitchError as err:
                    # 401: token expired or withdrawn by Twitch. Fetch a new one once.
                    if str(err).startswith("401") and attempt == 0:
                        self._token = None
                        continue
                    raise
        streams = {}
        for st in answer.get("data") or []:
            login = str(st.get("user_login") or "").lower()
            if login in logins and st.get("type", "live") == "live":
                streams[login] = st
        return streams


def start_time(text):
    """started_at from Twitch (“2026-11-15T18:04:05Z”, UTC) as a point in time, or None."""
    try:
        return calendar.timegm(time.strptime(str(text or ""), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def notice(template, login, stream):
    """The text for the TeamSpeak chat from the template. Placeholders: {name}, {title}, {game}, {link}."""
    name = without_bbcode(stream.get("user_name") or login, 40) or login
    title = without_bbcode(stream.get("title"), 200) or tr_bot("no title")
    game = without_bbcode(stream.get("game_name"), 60) or tr_bot("no category")
    # {titel} and {spiel}: placeholders from before 1.0.1, still in saved texts
    text = (str(template or "").replace("{name}", name).replace("{title}", title).replace("{game}", game)
            .replace("{titel}", title).replace("{spiel}", game).replace("{link}", f"https://twitch.tv/{login}"))
    return text[:1000]   # TeamSpeak takes at most 1024 characters per message
