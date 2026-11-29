"""
Twitch-Live-Meldungen: fragt die Twitch Helix API, wer von den eingetragenen Streamern live ist, und meldet den
Wechsel von offline nach live im TeamSpeak (siehe Bot.twitch in bot.py).

Nur Python-Standardbibliothek. Client-ID und Client-Secret stehen in manage.json (nie im Repo, nur für den eigenen
Benutzer lesbar). Der App-Token, den Twitch dafür ausgibt, bleibt nur im Speicher.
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

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX_URL = "https://api.twitch.tv/helix"

# Twitch-Loginnamen: 4 bis 25 Zeichen, Kleinbuchstaben, Ziffern und Unterstrich. Twitch selbst nimmt auch kürzere alte
# Namen an, die gibt es aber praktisch nicht mehr.
LOGIN = re.compile(r"[a-z0-9_]{4,25}")
STREAMER_MAX = 100        # so viele gehen in eine einzige Anfrage an /helix/streams
INTERVAL_MIN, INTERVAL_MAX = 60, 900
NEW_LIVE_SECONDS = 600          # ist ein Stream so kurz weg und wieder da (Abbruch), gibt es keine zweite Meldung


class TwitchError(Exception):
    pass


def login_clean(text):
    """Macht aus einer Eingabe wie „Name“, „@name“ oder „https://twitch.tv/name“ den Loginnamen, oder None."""
    text = str(text or "").strip()
    text = re.sub(r"^(https?://)?(www\.|m\.)?twitch\.tv/", "", text, flags=re.I).strip("/@ ").lower()
    return text if LOGIN.fullmatch(text) else None


def without_bbcode(text, length=200):
    """
    Text von Twitch (Titel, Spiel, Anzeigename) für den TeamSpeak-Chat: keine Steuerzeichen, keine Zeilenumbrüche und
    keine eckigen Klammern, damit ein Titel wie „[url=…]“ oder „[img]“ im Chat nicht als BBCode wirkt.
    """
    text = re.sub(r"[\x00-\x1f\x7f-\x9f  ]+", " ", str(text or ""))
    text = text.replace("[", "［").replace("]", "］")   # ［ ］ sehen fast gleich aus
    text = re.sub(r" {2,}", " ", text).strip()
    return text if len(text) <= length else text[:length - 1].rstrip() + "…"


class Twitch:
    """App-Zugang zur Helix API (Client-Credentials). Holt den Token selbst und erneuert ihn, bevor er abläuft."""

    def __init__(self):
        self._lock = threading.Lock()
        self._access = None          # (client_id, client_secret), für die der Token gilt
        self._token = None
        self._until = 0.0

    def _request(self, url, data=None, head=None):
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "ts6-manage-bot", **(head or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as err:
            try:
                text = str(json.load(err).get("message") or err.reason)
            except (ValueError, AttributeError):
                text = str(err.reason)
            raise TwitchError(f"{err.code}: {text}") from None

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
        # Ein paar Minuten vor dem Ablauf schon einen neuen holen.
        self._until = time.time() + max(60, int(answer.get("expires_in") or 3600) - 300)

    def live(self, client_id, secret, logins):
        """
        Gibt {login: Stream} für alle zurück, die gerade live sind. Stream ist das Objekt von Twitch mit id, user_name,
        title, game_name, started_at, ... Wirft TwitchFehler oder OSError/ValueError (Netz).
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
                    # 401: Token abgelaufen oder von Twitch zurückgezogen. Einmal einen neuen holen.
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
    """started_at von Twitch („2026-11-15T18:04:05Z“, UTC) als Zeitpunkt, oder None."""
    try:
        return calendar.timegm(time.strptime(str(text or ""), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def notice(template, login, stream):
    """Der Text für den TeamSpeak-Chat aus der Vorlage. Platzhalter: {name}, {titel}, {spiel}, {link}."""
    name = without_bbcode(stream.get("user_name") or login, 40) or login
    title = without_bbcode(stream.get("title"), 200) or tr_bot("no title")
    game = without_bbcode(stream.get("game_name"), 60) or tr_bot("no category")
    # {titel} and {spiel}: placeholders from before 1.0.1, still in saved texts
    text = (str(template or "").replace("{name}", name).replace("{title}", title).replace("{game}", game)
            .replace("{titel}", title).replace("{spiel}", game).replace("{link}", f"https://twitch.tv/{login}"))
    return text[:1000]   # TeamSpeak nimmt höchstens 1024 Zeichen pro Nachricht
