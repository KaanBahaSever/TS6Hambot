"""Einstellungen (manage.json), gespeicherte Daten (data.json), Zeiten und die Konsolen-Ausgabe."""

import collections
import copy
import json
import os
import re
import shutil
import time

from . import i18n
from .i18n import mark, tr_bot
from .migrate import DATA_USER_KEYED, migrate


VERSION = "1.0.1 (Beta)"

# Frühere deutsche Namen der Umgebungsvariablen gelten weiter.
for _old, _new in (("HAMBOT_DATEN", "HAMBOT_DATA"), ("HAMBOT_TS_ADRESSE", "HAMBOT_TS_ADDRESS"),
                   ("HAMBOT_TS_ZERTIFIKAT", "HAMBOT_TS_CERT"), ("HAMBOT_ADRESSE", "HAMBOT_ADDRESS")):
    if os.environ.get(_old) and not os.environ.get(_new):
        os.environ[_new] = os.environ[_old]

# Der Ordner mit start.py. Einstellungen, Daten und Zertifikate liegen im Datenordner: normalerweise derselbe, in Docker
# ein eigener Ordner (HAMBOT_DATA), damit beim Aktualisieren des Bots nichts verloren geht.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FOLDER = os.path.abspath(os.environ.get("HAMBOT_DATA") or BASE)
SETTINGS_FILE = os.path.join(DATA_FOLDER, "manage.json")
DATA_FILE = os.path.join(DATA_FOLDER, "data.json")

CYCLE_SECONDS = 5         # so oft macht der Bot seine ganze Runde (AFK, Ränge, Statistik, ...)
SHORT_SECONDS = 1          # so oft schaut er nach, ob jemand im Knopf-Channel oder einem Steuer-Channel ist
STATUS_SECONDS = 60       # so oft werden die Spieleserver abgefragt
WAIT_STATUS_SECONDS = 15  # ... und so oft, solange jemand auf einen Start wartet
SEARCH_SECONDS = 600      # frühestens nach so langer Zeit einen Spieleserver erneut im internen Netz suchen
GROUPS_SECONDS = 300     # so oft wird die Liste der Servergruppen neu geholt
WAIT_WITHOUT_SERVER = 60    # Pause, wenn der TS-Server nicht erreichbar ist
SAVE_SECONDS = 60    # so oft werden die Online-Zeiten in data.json gesichert


# Ein frischer Start ist leer: keine Adressen, Namen oder Channels von irgendeinem Server, und alles, was erst
# eingerichtet werden muss, ist aus. Eingestellt wird im Dashboard unter Bot und Verwaltung.
DEFAULT_SETTINGS = {
    "_hint": "Guide: README.md. Minutes set to 0 = this rule is off.",
    "ts_address": "",
    "webquery_port": 10080,
    "webquery_https": True,          # Web Query verschlüsselt; der TS-Server braucht dafür "webquery_https": true
    "webquery_fingerprint": "",    # SHA-256 des Zertifikats der Web Query, steht in der Konsole des TS-Servers
    "api_key": "",
    "server_id": 1,
    "bot_group": "Bot",
    "bot_name": "",           # Anzeigename der Web Query im Chat statt „serveradmin“, leer = so lassen
    "timezone": "Europe/Berlin",
    "afk": {
        "active": False,
        "channel": "",
        "minutes": 30,
        "away_minutes": 5,
        "bring_back": True,
        "message": mark("You were idle for a while and are now in the AFK channel. As soon as you talk or write "
                            "again, the bot brings you back."),
        "exempt_groups": [],
        "exempt_channels": [],
        "music_bot_exempt": True,
    },
    "music_bot": {
        "active": False,
        "name": "",
        "home_channel": "",
        "alone_minutes": 2,
        "song_channel_id": 0,
        "without_music_minutes": 5,
        "playing_symbol": "🎵",
        "interface": "",
    },
    "welcome": {
        "active": False,
        "text": mark("Hi {name}, welcome to our TeamSpeak! 👋"),
    },
    # Panels, über die der Bot Spieleserver startet und stoppt: Kinetic und eigene mit Pterodactyl oder Pelican
    # (dieselbe Schnittstelle). Je {"id", "name", "api_url", "api_key"}. Der Schlüssel fängt mit ptlc_ an.
    "panels": [],
    # Je Spieleserver: name, spiel (steam, minecraft, anderes), adresse (IP:Query-Port), steuerung (panel, skript,
    # status), bei panel: panel (ID aus panels) und panel_server_id, bei skript: skript_url und skript_key.
    # start_alle: jeder darf per TeamSpeak starten, sonst nur erlaubte_gruppen (leer = niemand).
    "game_servers": [],
    "ranks": {
        "active": False,
        "afk_counts": False,
        "announce": True,
        "text": mark("🎉 {name} is now {rank}! Already {hours} hours on our TeamSpeak."),
        # sgid trägt der Bot ein, sobald er die Gruppe im TeamSpeak angelegt hat.
        "levels": [{"name": name, "hours": hours} for name, hours in (
            (mark("Newcomer"), 5), (mark("Regular"), 20), ("Veteran", 50), ("Elite", 100), (mark("Master"), 250),
            (mark("Grandmaster"), 500), (mark("Legend"), 1000), (mark("Myth"), 2500), (mark("Eternal"), 5000))],
    },
    "rooms": {
        "active": False,
        "parent": "",
        "button": mark("➕ Own channel"),
        "name": mark("{name}'s room"),
        "empty_minutes": 5,
        "allowed_groups": [],
        # Name einer Rang-Stufe: Wer sie (oder eine höhere) hat, darf sich auch ohne angehakte Gruppe einen Raum machen.
        "min_rank": "",
        "owner_may": ["rename", "password", "kick"],
    },
    # Was der Bot neuen Channels (auch eigenen Räumen) einmal einstellt: "alle" oder "admins" (nur wer immer darf).
    "new_channels": {
        "active": False,
        "join": "everyone",
        "upload": "admins",
    },
    # Twitch-Live-Meldungen. Client-ID und Secret kommen von https://dev.twitch.tv/console (Anwendung anlegen, beide Werte hier eintragen).
    "twitch": {
        "active": False,
        "client_id": "",
        "client_secret": "",
        "streamer": [],
        # "channel": in den Chat von "channel", "meiste": wo die meisten Leute sind. Server-Chat gibt es nicht mehr:
        # Den zeigt der TeamSpeak-6-Client nicht an.
        "target": "channel",
        "channel": "",
        "most_without_afk": True,   # bei "meiste": den AFK-Channel nicht mitzählen
        "most_exemptions": [],    # bei "meiste": diese Channels auch nicht
        "fallback": "channel",       # bei "meiste", wenn niemand da ist: "channel" (wenn eingetragen) oder "nichts"
        "name": "",            # eigener Absendername nur für Twitch-Meldungen, leer = bot_name
        "interval": 90,
        "text": mark("🔴 {name} is live on Twitch now: {title} ({game}) – {link}"),
    },
    # Hinweis auf neue Versionen (hambot/update.py): einmal am Tag bei GitHub nachsehen. spaeter: diese Version nicht
    # mehr oben im Dashboard zeigen (der Admin hat „Später“ gedrückt), bei der nächsten kommt der Hinweis wieder.
    "update": {
        "check": True,
        "later": "",
    },
    "security": {
        # Servergruppen (IDs), die im TS-Programm niemand vergeben kann, nur das Admin-Konto auf der Webseite
        # (Gruppen → Wer darf diese Gruppe vergeben → „Nur über diese Webseite“). Der Bot hält die Liste beim
        # Rechte-Laden aktuell.
        "only_website": [],
        # „Passwort vergessen“ darf einen Code per TS-Nachricht an die verknüpfte Identität schicken.
        "ts_reset": True,
        # Die Falle: Gruppe ohne Rechte, die jeder vergeben kann. Wer sie vergibt, fliegt, wer sie bekommt, verliert
        # sie nur wieder (koeder.py).
        "bait": {
            "active": False,
            "name": "Admin",
            "reason": mark("Handing out admin? Nice try 😄"),   # Kick-Grund für den Vergeber (höchstens 40 Zeichen)
            "message": mark("Someone tried to make you admin 😄"),  # privat an den, der sie bekam; leer = keine
            "sgid": 0,
        },
    },
    "website": {
        "active": True,
        "https": True,
        "port": 8443,        # HAMBOT_PORT oder SERVER_PORT (Pterodactyl) gehen vor
        "address": "",       # Domain des Dashboards, z. B. bot.example.org (nur für die Anzeige in der Konsole)
        "admin_name": "admin",
        "password": "",
        "accounts": [],
    },
}

# Die letzten Aktionen des Bots und wer kam und ging, für die Webseite.
EVENTS = collections.deque(maxlen=200)


def log(msg):
    print(f"{time.strftime('%H:%M:%S')}  {msg}", flush=True)


def console(text=""):
    """Zeilen ohne Uhrzeit, für den Block beim Start."""
    print(text, flush=True)


def event(msg, console=True):
    if console:
        log(msg)
    EVENTS.appendleft((time.strftime("%d.%m. %H:%M"), msg))


# ---------------------------------------------------------------------------------------------
# Einstellungen
# ---------------------------------------------------------------------------------------------

def merge(defaults, values):
    """Ergänzt fehlende Einträge (auch in Unterabschnitten) aus den Standardwerten."""
    # Kopien, sonst teilen sich Einstellungen und Standardwerte dieselben Listen (z. B. die Rang-Stufen)
    result = {key: merge(value, {}) if isinstance(value, dict) else copy.deepcopy(value) for key, value in defaults.items()}
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            result[key] = merge(defaults[key], value)
        else:
            result[key] = value
    return result


def only_for_me(path, mode="w"):
    """Öffnet eine Datei zum Schreiben, die nur der eigene Benutzer lesen darf (0600): API-Keys, Konten, Zeiten."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(path, 0o600)   # auch bei einer schon vorhandenen Datei
    except OSError:
        pass
    return os.fdopen(fd, mode) if "b" in mode else os.fdopen(fd, mode, encoding="utf-8")


def save_settings(settings):
    with only_for_me(SETTINGS_FILE) as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)


BACKUPS = os.path.join(DATA_FOLDER, "backups")
BACKUPS_MAX = 5


def backup_on_new_version(values):
    """
    Läuft zum ersten Mal eine andere Version als beim letzten Start, legt der Bot vorher eine Kopie von manage.json
    und data.json (Online-Zeiten, Ränge) in den Ordner backups. Die 5 neuesten bleiben. So lässt sich nach einem
    Update alles zurückholen, falls etwas nicht passt. Die Kopien sind nur für den eigenen Benutzer lesbar.
    """
    previous = str(values.get("last_version") or values.get("version_zuletzt") or "")
    if previous == VERSION or not os.path.exists(SETTINGS_FILE):
        return
    target = os.path.join(BACKUPS, time.strftime("%Y-%m-%d_%H%M%S") + "_before_" + re.sub(r"[^\w.-]+", "-", VERSION).strip("-"))
    try:
        os.makedirs(target, mode=0o700, exist_ok=True)
        for source in (SETTINGS_FILE, DATA_FILE):
            if os.path.exists(source):
                with open(source, "rb") as f:
                    content = f.read()
                with only_for_me(os.path.join(target, os.path.basename(source)), "wb") as f:
                    f.write(content)
        old_ones = sorted(d for d in os.listdir(BACKUPS) if os.path.isdir(os.path.join(BACKUPS, d)))
        for d in old_ones[:-BACKUPS_MAX]:
            shutil.rmtree(os.path.join(BACKUPS, d), ignore_errors=True)
        log(tr_bot("New version {version}: settings and online times backed up first (folder backups).",
                   version=VERSION))
    except OSError as err:
        log(tr_bot("Backup before the update failed: {error}", error=err))


# Frühere deutsche Dateinamen im Datenordner -> neue Namen (beim Start einmal umbenannt)
OLD_NAMES = [("daten.json", "data.json"), ("daten.json.kaputt", "data.json.broken"), ("einmal_code.json", "one_time_code.json"),
              ("webseite_zertifikat.pem", "web_cert.pem"), ("webseite_schluessel.pem", "web_key.pem"),
              ("sicherungen", "backups"), ("ts-zertifikat", "ts-cert")]


def migrate_old_names():
    """Benennt Dateien mit früheren deutschen Namen um, solange es die neuen noch nicht gibt. Inhalt bleibt gleich."""
    for old, new in OLD_NAMES:
        a, n = os.path.join(DATA_FOLDER, old), os.path.join(DATA_FOLDER, new)
        if os.path.exists(a) and not os.path.exists(n):
            try:
                os.replace(a, n)
                log(tr_bot("Renamed {old} to {new}.", old=old, new=new))
            except OSError as err:
                log(tr_bot("Could not rename {old} to {new}: {error}", old=old, new=new, error=err))


def load_settings():
    migrate_old_names()
    values = {}
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            values = json.load(f)
    backup_on_new_version(values)
    # Settings from before 1.0.1 have German names: rename them (the backup above has the old file)
    migrated = migrate(values)
    if migrated:
        log(tr_bot("manage.json: switched {n} old names to the new English ones.", n=migrated))
    settings = merge(DEFAULT_SETTINGS, values)
    settings["last_version"] = VERSION
    if values and (values.get("last_version") != VERSION or migrated):
        save_settings(settings)   # sonst sichert der Bot bei jedem Start erneut
    # Für die erste Anmeldung gibt es einen Einmal-Code in der Konsole (starten.py), kein Passwort in manage.json.
    # Ein altes Start-Passwort aus früheren Versionen gilt weiter, bis sich jemand damit anmeldet.
    new = not os.path.exists(SETTINGS_FILE)
    if new:
        os.makedirs(DATA_FOLDER, exist_ok=True)
        save_settings(settings)
    # Sprache des Bots (Konsole, TeamSpeak, Anmeldeseite). Alte Installationen (schon mit Konto) bleiben auf Deutsch,
    # neue starten auf Englisch.
    if not i18n.is_valid(settings.get("language") or ""):
        settings["language"] = "de" if settings["website"].get("accounts") else i18n.DEFAULT
    i18n.set_global(settings["language"])
    if new:
        translate_default_texts(settings, settings["language"])
        save_settings(settings)
    migrate_twitch(settings)
    migrate_games(settings)
    # Die Ränge zählen von unten nach oben, das Icon richtet sich nach der Position.
    settings["ranks"]["levels"].sort(key=lambda st: minutes(st.get("hours")))
    return settings


def translate_default_texts(settings, code):
    """
    Setzt die mitgelieferten Texte (AFK-Nachricht, Begrüßung, Ränge, Räume, Twitch) in die Sprache code, solange sie
    noch unverändert sind. Für eine neue Installation und für die Wahl der Sprache in der Einrichtung.
    """
    def swap(part, key, default):
        now = str(part.get(key) or "")
        if now in i18n.all_translations(default):
            part[key] = i18n.tr_in(code, default)

    d = DEFAULT_SETTINGS
    swap(settings["afk"], "message", d["afk"]["message"])
    swap(settings["welcome"], "text", d["welcome"]["text"])
    swap(settings["ranks"], "text", d["ranks"]["text"])
    swap(settings["rooms"], "button", d["rooms"]["button"])
    swap(settings["rooms"], "name", d["rooms"]["name"])
    swap(settings["twitch"], "text", d["twitch"]["text"])
    bait = settings["security"]["bait"]
    swap(bait, "reason", d["security"]["bait"]["reason"])
    swap(bait, "message", d["security"]["bait"]["message"])
    # Rangnamen nur, solange es die Gruppen im TeamSpeak noch nicht gibt
    levels = settings["ranks"].get("levels") or []
    if not any(st.get("sgid") for st in levels):
        for st, std in zip(levels, d["ranks"]["levels"]):
            swap(st, "name", std["name"])


def migrate_twitch(settings):
    """
    Ältere Einstellungen mit Server-Chat (ziel bzw. ersatz "server") auf Channels umstellen: Den Server-Chat zeigt der
    TeamSpeak-6-Client nicht an. Mit festem Channel bleibt es bei dem, sonst „meiste Leute“.
    """
    t = settings["twitch"]
    changed = False
    if t.get("target") not in ("channel", "most"):
        t["target"] = "channel" if str(t.get("channel") or "").strip() else "most"
        changed = True
    if t.get("fallback") not in ("channel", "nothing"):
        t["fallback"] = "channel"
        changed = True
    if changed:
        save_settings(settings)
        log(tr_bot("Twitch: TeamSpeak 6 does not show the server chat, announcements now go to the fixed channel.")
            if t["target"] == "channel" else
            tr_bot("Twitch: TeamSpeak 6 does not show the server chat, announcements now go to the channel with the "
                   "most people."))


def migrate_games(settings):
    """
    Ältere Einstellungen umstellen: Der eine Kinetic-Zugang ("kinetic") wird das Panel "kinetic", Spieleserver mit
    kinetic_server_id werden über dieses Panel gesteuert, die ohne zeigen nur den Status. Früher hieß „keine Gruppe
    angehakt“, dass jeder starten darf. Das steht jetzt ausdrücklich in start_alle, damit niemand ausgesperrt wird.
    """
    changed = False
    k = settings.pop("kinetic", None)
    if k is not None:
        changed = True
        if isinstance(k, dict) and str(k.get("api_key") or "").strip() \
                and not any(p.get("id") == "kinetic" for p in settings["panels"]):
            settings["panels"].insert(0, {"id": "kinetic", "name": "Kinetic",
                                          "api_url": str(k.get("api_url") or "https://kineticpanel.net").rstrip("/"),
                                          "api_key": str(k["api_key"]).strip()})
    for srv in settings["game_servers"]:
        if "control" not in srv:
            sid = str(srv.pop("kinetic_server_id", "") or "").strip()
            if sid:
                srv.update(control="panel", panel="kinetic", panel_server_id=sid)
            else:
                srv["control"] = "status"
            changed = True
        if "start_all" not in srv:
            srv["start_all"] = not srv.get("allowed_groups")
            changed = True
    if changed:
        save_settings(settings)
        log(tr_bot("Game servers: Settings switched to multiple panels (manage.json → panels)."))


def load_data():
    """Was sich der Bot über Neustarts hinweg merkt: Online-Zeit pro Person und die offenen eigenen Räume."""
    data = {}
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        log(tr_bot("data.json can't be read ({error}). The bot starts with empty online times, the old file is kept "
                   "as data.json.broken.", error=e))
        try:
            os.replace(DATA_FILE, DATA_FILE + ".broken")
        except OSError:
            pass
    # data.json from before 1.0.1 has German names ("zeiten", "sekunden" …): rename them before anything else,
    # otherwise the online times would look empty
    migrated = migrate(data, DATA_USER_KEYED)
    if migrated:
        save_data(data)
        log(tr_bot("data.json: switched {n} old names to the new English ones, online times kept.", n=migrated))
    data.setdefault("since", time.time())
    data.setdefault("times", {})   # cldbid -> {"name", "sekunden", "zuletzt", "rang"}
    data.setdefault("rooms", {})   # Channel-ID -> {"besitzer" (cldbid), "name", "titel", "seit"}
    data.setdefault("twitch", {})   # Twitch-Login -> {"gemeldet" (Stream-ID), "offline_seit", "name", "titel", ...}
    return data


def save_data(data):
    # Erst in eine neue Datei, dann umbenennen: Bricht der Bot mittendrin ab, bleibt die alte heil.
    new = DATA_FILE + ".neu"
    with only_for_me(new) as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(new, DATA_FILE)


def set_timezone(name):
    """
    Kinetic-Container laufen in UTC. Damit die Uhrzeiten im Log und der Tageswechsel der Statistik stimmen,
    setzt der Bot die Zeitzone selbst (geht nur unter Linux, unter Windows bleibt es bei der Zeit des PCs).
    """
    name = str(name or "").strip()
    if not name or not hasattr(time, "tzset"):
        return
    # Fehlen im Container die Zeitzonen-Dateien, geht die Regel für Deutschland (mit Sommerzeit) auch direkt.
    if name == "Europe/Berlin" and not os.path.exists("/usr/share/zoneinfo/Europe/Berlin"):
        name = "CET-1CEST,M3.5.0,M10.5.0/3"
    os.environ["TZ"] = name
    time.tzset()
    log(tr_bot("Time zone {name}, it is {time} now.", name=name, time=time.strftime('%H:%M')))


def minutes(value):
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0
