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

from .common import log, VERSION
from .i18n import tr_bot

# Das öffentliche Repo („Besitzer/Name“). Leer: Der Bot sieht nicht nach.
REPO = "NennMichSchinken/TS6Hambot"
GAP = 24 * 3600        # einmal am Tag
FIRST_GLANCE = 60          # eine Minute nach dem Start
STATE = {"time": 0, "new": "", "url": "", "dots": [], "error": ""}
_reported = set()


def version_numbers(text):
    """„v1.4.0“ oder „1.0.0 (Beta)“ -> (1, 4, 0). Ohne Zahlen: ()."""
    m = re.search(r"(\d+(?:\.\d+)*)", str(text or ""))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_new(new, old=VERSION):
    a, b = version_numbers(new), version_numbers(old)
    length_val = max(len(a), len(b))
    return bool(a) and a + (0,) * (length_val - len(a)) > b + (0,) * (length_val - len(b))


def installed_with():
    """docker, egg oder python. Der Bot erkennt das an den Umgebungsvariablen von Docker und Pterodactyl."""
    if os.environ.get("HAMBOT_DOCKER"):
        return "docker"
    if os.environ.get("HAMBOT_EGG") or os.environ.get("P_SERVER_UUID"):
        return "egg"
    return "python"


def dots_off(text, at_most=4):
    """Die ersten Aufzählungspunkte aus den Release-Notizen, ohne Markdown, je höchstens 140 Zeichen."""
    dots = []
    for line in str(text or "").splitlines():
        m = re.match(r"\s*[-*•]\s+(.+)", line)
        if m:
            clean = re.sub(r"[*_`#>\[\]]|\(https?://[^)]*\)", "", m.group(1)).strip()
            if clean:
                dots.append(clean[:140])
        if len(dots) >= at_most:
            break
    return dots


def look_up(repo=None):
    """Fragt GitHub nach dem neuesten Release und füllt STAND. Gibt STAND zurück."""
    repo = repo if repo is not None else REPO
    if not re.fullmatch(r"[\w.-]{1,39}/[\w.-]{1,100}", repo or ""):
        return STATE
    send_request = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": "TS6Hambot", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(send_request, timeout=10) as answer:
            data = json.loads(answer.read(200000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as err:
        if err.code == 404:   # Repo ohne veröffentlichte Version: nichts Neues, kein Fehler
            STATE.update(time=time.time(), new="", url="", dots=[], error="")
        else:
            STATE.update(time=time.time(), error=f"HTTP {err.code}")
        return STATE
    except (urllib.error.URLError, OSError, ValueError) as err:
        STATE.update(time=time.time(), error=str(getattr(err, "reason", err))[:200])
        return STATE
    tag = str(data.get("tag_name") or "")[:30]
    url = str(data.get("html_url") or "")
    if not url.startswith(f"https://github.com/{repo}/"):
        url = f"https://github.com/{repo}/releases"
    new = ".".join(map(str, version_numbers(tag))) if is_new(tag) else ""
    STATE.update(time=time.time(), new=new, url=url, dots=dots_off(data.get("body")) if new else [], error="")
    if new and new not in _reported:
        _reported.add(new)
        log(tr_bot("Update: version {new} is available (you have {current}). How to: dashboard → Admin → Connection.",
                   new=new, current=VERSION))
    return STATE


def loop(settings):
    """Läuft im Hintergrund: kurz nach dem Start, dann einmal am Tag. Ist die Prüfung aus, wartet sie nur."""
    time.sleep(FIRST_GLANCE)
    while True:
        if settings.get("update", {}).get("check", True) and REPO:
            look_up()
        time.sleep(3600)
        while time.time() - STATE["time"] < GAP and STATE["time"]:
            time.sleep(3600)


def start(settings):
    threading.Thread(target=loop, args=(settings,), daemon=True).start()
