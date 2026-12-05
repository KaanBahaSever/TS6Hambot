"""Settings (manage.json), stored data (data.json), times and the console output."""

import collections
import copy
import json
import os
import re
import shutil
import tempfile
import threading
import time

from . import i18n
from .i18n import mark, tr_bot
from .migrate import DATA_USER_KEYED, migrate


VERSION = "1.2.0 (Beta)"

# Earlier German names of the environment variables still work.
for _old, _new in (("HAMBOT_DATEN", "HAMBOT_DATA"), ("HAMBOT_TS_ADRESSE", "HAMBOT_TS_ADDRESS"),
                   ("HAMBOT_TS_ZERTIFIKAT", "HAMBOT_TS_CERT"), ("HAMBOT_ADRESSE", "HAMBOT_ADDRESS")):
    if os.environ.get(_old) and not os.environ.get(_new):
        os.environ[_new] = os.environ[_old]

# The folder with start.py. Settings, data and certificates are in the data folder: usually the same one, in Docker an
# own folder (HAMBOT_DATA), so nothing gets lost when updating the bot.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FOLDER = os.path.abspath(os.environ.get("HAMBOT_DATA") or BASE)
SETTINGS_FILE = os.path.join(DATA_FOLDER, "manage.json")
DATA_FILE = os.path.join(DATA_FOLDER, "data.json")

CYCLE_SECONDS = 5         # this often the bot does its whole cycle (AFK, ranks, statistics, ...)
SHORT_SECONDS = 1          # this often it checks whether someone is in the button channel or a control channel
STATUS_SECONDS = 60       # this often the game servers are queried
WAIT_STATUS_SECONDS = 15  # ... and this often while someone waits for a start
SEARCH_SECONDS = 600      # search a game server in the internal network again at the earliest after this long
GROUPS_SECONDS = 300     # this often the list of server groups is fetched again
WAIT_WITHOUT_SERVER = 60    # pause when the TS server can't be reached
SAVE_SECONDS = 60    # this often the online times are saved to data.json


# A fresh start is empty: no addresses, names or channels of any server, and everything that has to be set up first is
# off. Settings are made in the dashboard under Bot and Admin.
DEFAULT_SETTINGS = {
    "_hint": "Guide: README.md. Minutes set to 0 = this rule is off.",
    "ts_address": "",
    "webquery_port": 10080,
    "webquery_https": True,          # Web Query encrypted; the TS server needs "webquery_https": true for that
    "webquery_fingerprint": "",    # SHA-256 of the Web Query certificate, shown in the console of the TS server
    "api_key": "",
    "server_id": 1,
    "bot_group": "Bot",
    "bot_name": "",           # display name of the Web Query in the chat instead of “serveradmin”, empty = leave as is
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
    # Panels the bot starts and stops game servers through: Kinetic and own ones with Pterodactyl or Pelican (same
    # interface). Each {"id", "name", "api_url", "api_key"}. The key starts with ptlc_.
    "panels": [],
    # Per game server: name, game (steam, minecraft, other), address (IP:query port), control (panel, script, status),
    # with panel: panel (ID from panels) and panel_server_id, with script: script_url and script_key. start_all: anyone
    # may start via TeamSpeak, otherwise only allowed_groups (empty = nobody).
    "game_servers": [],
    "ranks": {
        "active": False,
        "afk_counts": False,
        "announce": True,
        "text": mark("🎉 {name} is now {rank}! Already {hours} hours on our TeamSpeak."),
        # the bot enters sgid as soon as it has created the group in TeamSpeak.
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
        # Name of a rank level: whoever has it (or a higher one) may make a room even without a ticked group.
        "min_rank": "",
        "owner_may": ["rename", "password", "kick"],
    },
    # What the bot sets once for new channels (own rooms too): "everyone" or "admins" (only who always may).
    "new_channels": {
        "active": False,
        "join": "everyone",
        "upload": "admins",
    },
    # Twitch live announcements. Client ID and secret come from https://dev.twitch.tv/console (create an application,
    # enter both values here).
    "twitch": {
        "active": False,
        "client_id": "",
        "client_secret": "",
        "streamer": [],
        # "channel": into the chat of "channel", "most": where most people are. There is no server chat anymore: the
        # TeamSpeak 6 client does not show it.
        "target": "channel",
        "channel": "",
        "most_without_afk": True,   # with "most": don't count the AFK channel
        "most_exemptions": [],    # with "most": these channels neither
        "fallback": "channel",       # with "most", when nobody is there: "channel" (if entered) or "nothing"
        "name": "",            # own sender name only for Twitch announcements, empty = bot_name
        "interval": 90,
        "text": mark("🔴 {name} is live on Twitch now: {title} ({game}) – {link}"),
    },
    # Notice about new versions (hambot/update.py): check GitHub once a day. later: don't show this version at the top
    # of the dashboard anymore (the admin pressed “Later”), with the next one the notice comes back.
    "update": {
        "check": True,
        "later": "",
    },
    "security": {
        # Server groups (IDs) that nobody can assign in the TS program, only the admin account on the website (Groups →
        # Who may assign this group → “Only via this website”). The bot keeps the list current when loading permissions.
        "only_website": [],
        # “Forgot password” may send a code via TS message to the linked identity.
        "ts_reset": True,
        # The trap: group without permissions that anyone can assign. Whoever assigns it gets kicked, whoever receives
        # it only loses it again (trap.py).
        "bait": {
            "active": False,
            "name": "Admin",
            "reason": mark("Handing out admin? Nice try 😄"),   # kick reason for the assigner (at most 40 characters)
            "message": mark("Someone tried to make you admin 😄"),  # private to whoever received it; empty = none
            "sgid": 0,
        },
    },
    "website": {
        "active": True,
        "https": True,
        "port": 8443,        # HAMBOT_PORT or SERVER_PORT (Pterodactyl) come first
        "address": "",       # domain of the dashboard, e.g. bot.example.org (console display and certificate)
        "hsts": False,       # only with a real certificate (e.g. Let's Encrypt): with the bot's own one a browser would
                             # lock you out for a year after a certificate change
        "admin_name": "admin",
        "password": "",
        "accounts": [],
    },
}

# The bot's last actions and who came and went, for the website.
EVENTS = collections.deque(maxlen=200)


def log(msg):
    print(f"{time.strftime('%H:%M:%S')}  {msg}", flush=True)


def console(text=""):
    """Lines without time, for the block at the start."""
    print(text, flush=True)


def event(msg, console=True):
    if console:
        log(msg)
    EVENTS.appendleft((time.strftime("%d.%m. %H:%M"), msg))


# ---------------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------------

def merge(defaults, values):
    """Adds missing entries (also in subsections) from the defaults."""
    # copies, otherwise settings and defaults share the same lists (e.g. the rank levels)
    result = {key: merge(value, {}) if isinstance(value, dict) else copy.deepcopy(value) for key, value in defaults.items()}
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            result[key] = merge(defaults[key], value)
        else:
            result[key] = value
    return result


def only_for_me(path, mode="w"):
    """Opens a file for writing that only the own user may read (0600): API keys, accounts, times."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(path, 0o600)   # also for an existing file
    except OSError:
        pass
    return os.fdopen(fd, mode) if "b" in mode else os.fdopen(fd, mode, encoding="utf-8")


# One lock for all saving: web pages, the bot loop and the console save from different threads.
SAVE_LOCK = threading.RLock()


def write_json(path, value, indent=None):
    """
    Saves value as JSON so that the file is either the old or the new one, never half of it: first into a new file
    next to it (0600), onto the disk, then swap it in. If the bot stops halfway (container stop, disk full), the old
    file stays intact.
    """
    with SAVE_LOCK:
        # Turn it into text first: other threads may change the settings meanwhile ("dictionary changed size during
        # iteration"). Then simply try again.
        for attempt in range(5):
            try:
                text = json.dumps(value, indent=indent, ensure_ascii=False)
                break
            except RuntimeError:
                if attempt == 4:
                    raise
                time.sleep(0.02)
        folder = os.path.dirname(path) or "."
        fd, new = tempfile.mkstemp(dir=folder, prefix=os.path.basename(path) + ".", suffix=".new")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            try:
                os.chmod(new, 0o600)
            except OSError:
                pass
            os.replace(new, path)
        except BaseException:
            try:
                os.remove(new)
            except OSError:
                pass
            raise
        if hasattr(os, "O_DIRECTORY"):   # Linux: the swap itself onto the disk as well
            try:
                d = os.open(folder, os.O_DIRECTORY)
                try:
                    os.fsync(d)
                finally:
                    os.close(d)
            except OSError:
                pass


def save_settings(settings):
    write_json(SETTINGS_FILE, settings, indent=2)


BACKUPS = os.path.join(DATA_FOLDER, "backups")
BACKUPS_MAX = 5


def backup_on_new_version(values):
    """
    When a different version runs than at the last start, the bot first puts a copy of manage.json and data.json (online
    times, ranks) into the folder backups. The 5 newest stay. That way everything can be brought back after an update if
    something doesn't fit. The copies are readable only by the own user.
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


# earlier German file names in the data folder -> new names (renamed once at start)
OLD_NAMES = [("daten.json", "data.json"), ("daten.json.kaputt", "data.json.broken"), ("einmal_code.json", "one_time_code.json"),
              ("webseite_zertifikat.pem", "web_cert.pem"), ("webseite_schluessel.pem", "web_key.pem"),
              ("sicherungen", "backups"), ("ts-zertifikat", "ts-cert")]


def migrate_old_names():
    """Renames files with earlier German names, as long as the new ones don't exist yet. The content stays the same."""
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
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                values = json.load(f)
        except (OSError, ValueError) as err:
            settings_broken(err)
        if not isinstance(values, dict):
            settings_broken(ValueError("not a JSON object"))
    backup_on_new_version(values)
    # Settings from before 1.0.1 have German names: rename them (the backup above has the old file)
    migrated = migrate(values)
    if migrated:
        log(tr_bot("manage.json: switched {n} old names to the new English ones.", n=migrated))
    settings = merge(DEFAULT_SETTINGS, values)
    settings["last_version"] = VERSION
    if values and (values.get("last_version") != VERSION or migrated):
        save_settings(settings)   # otherwise the bot backs up again at every start
    # For the first sign-in there is a one-time code in the console (startup.py), no password in manage.json. An old
    # start password from earlier versions still works until someone signs in with it.
    new = not os.path.exists(SETTINGS_FILE)
    if new:
        os.makedirs(DATA_FOLDER, exist_ok=True)
        save_settings(settings)
    # Language of the bot (console, TeamSpeak, sign-in page). Old installations (already with an account) stay in
    # German, new ones start in English.
    if not i18n.is_valid(settings.get("language") or ""):
        settings["language"] = "de" if settings["website"].get("accounts") else i18n.DEFAULT
    i18n.set_global(settings["language"])
    if new:
        translate_default_texts(settings, settings["language"])
        save_settings(settings)
    migrate_twitch(settings)
    migrate_games(settings)
    # The ranks count from bottom to top, the icon follows the position.
    settings["ranks"]["levels"].sort(key=lambda st: minutes(st.get("hours")))
    return settings


def settings_broken(err):
    """
    manage.json can't be read. Never start as a new installation over it (accounts and keys would be gone), and never
    take a backup by itself (an old password would be valid again). Stop and say what to do.
    """
    backups = sorted(d for d in os.listdir(BACKUPS) if os.path.isfile(os.path.join(BACKUPS, d, "manage.json"))) \
        if os.path.isdir(BACKUPS) else []
    log(tr_bot("manage.json can't be read ({error}). The bot does not start, so nothing gets overwritten.", error=err))
    if backups:
        log(tr_bot("Newest backup: {path} — copy it over manage.json if nothing newer is needed, then start again.",
                   path=os.path.join(BACKUPS, backups[-1], "manage.json")))
    else:
        log(tr_bot("Repair manage.json (e.g. in an editor) or delete it to set the bot up again."))
    raise SystemExit(1)


def translate_default_texts(settings, code):
    """
    Sets the shipped texts (AFK message, welcome, ranks, rooms, Twitch, trap) to the language code, as long as they are
    still unchanged. For a new installation and for choosing the language in the setup.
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
    # rank names only as long as the groups don't exist in TeamSpeak yet
    levels = settings["ranks"].get("levels") or []
    if not any(st.get("sgid") for st in levels):
        for st, std in zip(levels, d["ranks"]["levels"]):
            swap(st, "name", std["name"])


def migrate_twitch(settings):
    """
    Migrate older settings with server chat (target or fallback "server") to channels: the TeamSpeak 6 client does not
    show the server chat. With a fixed channel it stays that one, otherwise “most people”.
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
    Migrate older settings: the single Kinetic access ("kinetic") becomes the panel "kinetic", game servers with
    kinetic_server_id are controlled via this panel, those without only show the status. Earlier “no group ticked” meant
    anyone may start. That is now stated explicitly in start_all, so nobody gets locked out.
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
        if "scan_lan" not in srv:
            # Before 1.0.2 the bot always searched the internal network: stays on for existing servers (switch in the
            # drawer). New servers start without it.
            srv["scan_lan"] = True
            changed = True
    if changed:
        save_settings(settings)
        log(tr_bot("Game servers: Settings switched to multiple panels (manage.json → panels)."))


def load_data():
    """What the bot remembers across restarts: online time per person and the open own rooms."""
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
    # data.json from before 1.0.1 has German names ("zeiten", "sekunden" …): rename them before anything else, otherwise
    # the online times would look empty
    migrated = migrate(data, DATA_USER_KEYED)
    if migrated:
        save_data(data)
        log(tr_bot("data.json: switched {n} old names to the new English ones, online times kept.", n=migrated))
    data.setdefault("since", time.time())
    data.setdefault("times", {})   # cldbid -> {"name", "seconds", "last_seen", "rank"}
    data.setdefault("rooms", {})   # channel ID -> {"owner" (cldbid), "name", "title", "since"}
    data.setdefault("twitch", {})   # Twitch login -> {"reported" (stream ID), "offline_since", "name", "title", ...}
    return data


def save_data(data):
    write_json(DATA_FILE, data)


def set_timezone(name):
    """
    Kinetic containers run in UTC. So that times in the log and the day change of the statistics are right, the bot sets
    the time zone itself (only works on Linux, on Windows the PC's time stays).
    """
    name = str(name or "").strip()
    if not name or not hasattr(time, "tzset"):
        return
    # If the container lacks the time zone files, the rule for Germany (with daylight saving time) also works directly.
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
