"""
Hinweis auf neue Versionen. Der Bot fragt einmal am Tag bei GitHub nach dem neuesten Release (nur lesen, ohne
Anmeldung). Gibt es eine neuere Version, steht das in der Konsole und für den Admin oben im Dashboard. Aktualisieren
macht der Betreiber selbst (Docker, Pterodactyl, Python): Der Bot lädt nie selbst Code herunter und führt ihn aus.

Ausschalten: Dashboard → Verwaltung → Verbindung → „Nach neuen Versionen sehen“ (manage.json: update → pruefen).
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from .grundlagen import log, VERSION
from .sprache import tr_bot

# Das öffentliche Repo („Besitzer/Name“). Leer: Der Bot sieht nicht nach.
REPO = "NennMichSchinken/TS6Hambot"
ABSTAND = 24 * 3600        # einmal am Tag
ERSTER_BLICK = 60          # eine Minute nach dem Start
STAND = {"zeit": 0, "neu": "", "url": "", "punkte": [], "fehler": ""}
_gemeldet = set()


def version_zahlen(text):
    """„v1.4.0“ oder „1.0.0 (Beta)“ -> (1, 4, 0). Ohne Zahlen: ()."""
    m = re.search(r"(\d+(?:\.\d+)*)", str(text or ""))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def ist_neuer(neu, alt=VERSION):
    a, b = version_zahlen(neu), version_zahlen(alt)
    laenge = max(len(a), len(b))
    return bool(a) and a + (0,) * (laenge - len(a)) > b + (0,) * (laenge - len(b))


def installiert_mit():
    """docker, egg oder python. Der Bot erkennt das an den Umgebungsvariablen von Docker und Pterodactyl."""
    if os.environ.get("HAMBOT_DOCKER"):
        return "docker"
    if os.environ.get("HAMBOT_EGG") or os.environ.get("P_SERVER_UUID"):
        return "egg"
    return "python"


def punkte_aus(text, hoechstens=4):
    """Die ersten Aufzählungspunkte aus den Release-Notizen, ohne Markdown, je höchstens 140 Zeichen."""
    punkte = []
    for zeile in str(text or "").splitlines():
        m = re.match(r"\s*[-*•]\s+(.+)", zeile)
        if m:
            sauber = re.sub(r"[*_`#>\[\]]|\(https?://[^)]*\)", "", m.group(1)).strip()
            if sauber:
                punkte.append(sauber[:140])
        if len(punkte) >= hoechstens:
            break
    return punkte


def nachsehen(repo=None):
    """Fragt GitHub nach dem neuesten Release und füllt STAND. Gibt STAND zurück."""
    repo = repo if repo is not None else REPO
    if not re.fullmatch(r"[\w.-]{1,39}/[\w.-]{1,100}", repo or ""):
        return STAND
    anfrage = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": "TS6Hambot", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=10) as antwort:
            daten = json.loads(antwort.read(200000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as err:
        if err.code == 404:   # Repo ohne veröffentlichte Version: nichts Neues, kein Fehler
            STAND.update(zeit=time.time(), neu="", url="", punkte=[], fehler="")
        else:
            STAND.update(zeit=time.time(), fehler=f"HTTP {err.code}")
        return STAND
    except (urllib.error.URLError, OSError, ValueError) as err:
        STAND.update(zeit=time.time(), fehler=str(getattr(err, "reason", err))[:200])
        return STAND
    tag = str(daten.get("tag_name") or "")[:30]
    url = str(daten.get("html_url") or "")
    if not url.startswith(f"https://github.com/{repo}/"):
        url = f"https://github.com/{repo}/releases"
    neu = ".".join(map(str, version_zahlen(tag))) if ist_neuer(tag) else ""
    STAND.update(zeit=time.time(), neu=neu, url=url, punkte=punkte_aus(daten.get("body")) if neu else [], fehler="")
    if neu and neu not in _gemeldet:
        _gemeldet.add(neu)
        log(tr_bot("Update: version {new} is available (you have {current}). How to: dashboard → Admin → Connection.",
                   new=neu, current=VERSION))
    return STAND


def schleife(settings):
    """Läuft im Hintergrund: kurz nach dem Start, dann einmal am Tag. Ist die Prüfung aus, wartet sie nur."""
    time.sleep(ERSTER_BLICK)
    while True:
        if settings.get("update", {}).get("pruefen", True) and REPO:
            nachsehen()
        time.sleep(3600)
        while time.time() - STAND["zeit"] < ABSTAND and STAND["zeit"]:
            time.sleep(3600)


def starten(settings):
    threading.Thread(target=schleife, args=(settings,), daemon=True).start()
