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

from .sprache import tr_bot

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX_URL = "https://api.twitch.tv/helix"

# Twitch-Loginnamen: 4 bis 25 Zeichen, Kleinbuchstaben, Ziffern und Unterstrich. Twitch selbst nimmt auch kürzere alte
# Namen an, die gibt es aber praktisch nicht mehr.
LOGIN = re.compile(r"[a-z0-9_]{4,25}")
STREAMER_HOECHSTENS = 100        # so viele gehen in eine einzige Anfrage an /helix/streams
INTERVALL_MIN, INTERVALL_MAX = 60, 900
NEU_LIVE_SEKUNDEN = 600          # ist ein Stream so kurz weg und wieder da (Abbruch), gibt es keine zweite Meldung


class TwitchFehler(Exception):
    pass


def login_sauber(text):
    """Macht aus einer Eingabe wie „Name“, „@name“ oder „https://twitch.tv/name“ den Loginnamen, oder None."""
    text = str(text or "").strip()
    text = re.sub(r"^(https?://)?(www\.|m\.)?twitch\.tv/", "", text, flags=re.I).strip("/@ ").lower()
    return text if LOGIN.fullmatch(text) else None


def ohne_bbcode(text, laenge=200):
    """
    Text von Twitch (Titel, Spiel, Anzeigename) für den TeamSpeak-Chat: keine Steuerzeichen, keine Zeilenumbrüche und
    keine eckigen Klammern, damit ein Titel wie „[url=…]“ oder „[img]“ im Chat nicht als BBCode wirkt.
    """
    text = re.sub(r"[\x00-\x1f\x7f-\x9f  ]+", " ", str(text or ""))
    text = text.replace("[", "［").replace("]", "］")   # ［ ］ sehen fast gleich aus
    text = re.sub(r" {2,}", " ", text).strip()
    return text if len(text) <= laenge else text[:laenge - 1].rstrip() + "…"


class Twitch:
    """App-Zugang zur Helix API (Client-Credentials). Holt den Token selbst und erneuert ihn, bevor er abläuft."""

    def __init__(self):
        self._sperre = threading.Lock()
        self._zugang = None          # (client_id, client_secret), für die der Token gilt
        self._token = None
        self._bis = 0.0

    def _anfrage(self, url, daten=None, kopf=None):
        req = urllib.request.Request(url, data=daten, headers={"User-Agent": "ts6-manage-bot", **(kopf or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as err:
            try:
                text = str(json.load(err).get("message") or err.reason)
            except (ValueError, AttributeError):
                text = str(err.reason)
            raise TwitchFehler(f"{err.code}: {text}") from None

    def _token_holen(self, client_id, secret):
        daten = urllib.parse.urlencode({"client_id": client_id, "client_secret": secret,
                                        "grant_type": "client_credentials"}).encode()
        try:
            antwort = self._anfrage(TOKEN_URL, daten, {"Content-Type": "application/x-www-form-urlencoded"})
        except TwitchFehler as err:
            raise TwitchFehler(tr_bot("Twitch nimmt Client-ID oder Client-Secret nicht an ({fehler}).", fehler=err)) from None
        token = str(antwort.get("access_token") or "")
        if not token:
            raise TwitchFehler(tr_bot("Twitch hat keinen Token geschickt."))
        self._token = token
        # Ein paar Minuten vor dem Ablauf schon einen neuen holen.
        self._bis = time.time() + max(60, int(antwort.get("expires_in") or 3600) - 300)

    def live(self, client_id, secret, logins):
        """
        Gibt {login: Stream} für alle zurück, die gerade live sind. Stream ist das Objekt von Twitch mit id, user_name,
        title, game_name, started_at, ... Wirft TwitchFehler oder OSError/ValueError (Netz).
        """
        if not client_id or not secret:
            raise TwitchFehler(tr_bot("Client-ID oder Client-Secret fehlt."))
        logins = [l for l in logins if LOGIN.fullmatch(l)][:STREAMER_HOECHSTENS]
        if not logins:
            return {}
        url = f"{HELIX_URL}/streams?" + urllib.parse.urlencode(
            [("user_login", l) for l in logins] + [("first", STREAMER_HOECHSTENS)])
        with self._sperre:
            if self._zugang != (client_id, secret):
                self._zugang, self._token = (client_id, secret), None
            for versuch in range(2):
                if not self._token or time.time() >= self._bis:
                    self._token_holen(client_id, secret)
                try:
                    antwort = self._anfrage(url, kopf={"Client-Id": client_id,
                                                       "Authorization": f"Bearer {self._token}"})
                    break
                except TwitchFehler as err:
                    # 401: Token abgelaufen oder von Twitch zurückgezogen. Einmal einen neuen holen.
                    if str(err).startswith("401") and versuch == 0:
                        self._token = None
                        continue
                    raise
        streams = {}
        for st in antwort.get("data") or []:
            login = str(st.get("user_login") or "").lower()
            if login in logins and st.get("type", "live") == "live":
                streams[login] = st
        return streams


def startzeit(text):
    """started_at von Twitch („2026-11-15T18:04:05Z“, UTC) als Zeitpunkt, oder None."""
    try:
        return calendar.timegm(time.strptime(str(text or ""), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def meldung(vorlage, login, stream):
    """Der Text für den TeamSpeak-Chat aus der Vorlage. Platzhalter: {name}, {titel}, {spiel}, {link}."""
    name = ohne_bbcode(stream.get("user_name") or login, 40) or login
    titel = ohne_bbcode(stream.get("title"), 200) or tr_bot("ohne Titel")
    spiel = ohne_bbcode(stream.get("game_name"), 60) or tr_bot("ohne Kategorie")
    text = (str(vorlage or "").replace("{name}", name).replace("{titel}", titel).replace("{spiel}", spiel)
            .replace("{link}", f"https://twitch.tv/{login}"))
    return text[:1000]   # TeamSpeak nimmt höchstens 1024 Zeichen pro Nachricht
