"""Einstellungen (manage.json), gespeicherte Daten (daten.json), Zeiten und die Konsolen-Ausgabe."""

import collections
import copy
import json
import os
import re
import shutil
import time

from . import sprache
from .sprache import merken, tr_bot


VERSION = "1.0.0 (Beta)"

# Der Ordner mit start.py. Einstellungen, Daten und Zertifikate liegen im Datenordner: normalerweise derselbe, in Docker
# ein eigener Ordner (HAMBOT_DATEN), damit beim Aktualisieren des Bots nichts verloren geht.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATEN_ORDNER = os.path.abspath(os.environ.get("HAMBOT_DATEN") or BASE)
SETTINGS_FILE = os.path.join(DATEN_ORDNER, "manage.json")
DATEN_FILE = os.path.join(DATEN_ORDNER, "daten.json")

RUNDE_SEKUNDEN = 5         # so oft macht der Bot seine ganze Runde (AFK, Ränge, Statistik, ...)
KURZ_SEKUNDEN = 1          # so oft schaut er nach, ob jemand im Knopf-Channel oder einem Steuer-Channel ist
STATUS_SEKUNDEN = 60       # so oft werden die Spieleserver abgefragt
STATUS_SEKUNDEN_WARTEN = 15  # ... und so oft, solange jemand auf einen Start wartet
SUCHEN_SEKUNDEN = 600      # frühestens nach so langer Zeit einen Spieleserver erneut im internen Netz suchen
GRUPPEN_SEKUNDEN = 300     # so oft wird die Liste der Servergruppen neu geholt
WARTEN_OHNE_SERVER = 60    # Pause, wenn der TS-Server nicht erreichbar ist
SPEICHERN_SEKUNDEN = 60    # so oft werden die Online-Zeiten in daten.json gesichert


# Ein frischer Start ist leer: keine Adressen, Namen oder Channels von irgendeinem Server, und alles, was erst
# eingerichtet werden muss, ist aus. Eingestellt wird im Dashboard unter Bot und Verwaltung.
DEFAULT_SETTINGS = {
    "_hinweis": "Anleitung: README.md. Minuten auf 0 = diese Regel ist aus.",
    "ts_adresse": "",
    "webquery_port": 10080,
    "webquery_https": True,          # Web Query verschlüsselt; der TS-Server braucht dafür "webquery_https": true
    "webquery_fingerabdruck": "",    # SHA-256 des Zertifikats der Web Query, steht in der Konsole des TS-Servers
    "api_key": "",
    "server_id": 1,
    "bot_gruppe": "Bot",
    "bot_name": "",           # Anzeigename der Web Query im Chat statt „serveradmin“, leer = so lassen
    "zeitzone": "Europe/Berlin",
    "afk": {
        "aktiv": False,
        "channel": "",
        "minuten": 30,
        "abwesend_minuten": 5,
        "zurueckholen": True,
        "nachricht": merken("Du warst eine Weile inaktiv und bist jetzt im AFK-Channel. "
                            "Sobald du wieder sprichst oder schreibst, holt dich der Bot zurück."),
        "ausnahme_gruppen": [],
        "ausnahme_channels": [],
        "musikbot_ausnehmen": True,
    },
    "musikbot": {
        "aktiv": False,
        "name": "",
        "heimat_channel": "",
        "allein_minuten": 2,
        "song_channel_id": 0,
        "ohne_musik_minuten": 5,
        "laeuft_zeichen": "🎵",
        "oberflaeche": "",
    },
    "begruessung": {
        "aktiv": False,
        "text": merken("Hallo {name}, willkommen auf unserem TeamSpeak! 👋"),
    },
    # Panels, über die der Bot Spieleserver startet und stoppt: Kinetic und eigene mit Pterodactyl oder Pelican
    # (dieselbe Schnittstelle). Je {"id", "name", "api_url", "api_key"}. Der Schlüssel fängt mit ptlc_ an.
    "panels": [],
    # Je Spieleserver: name, spiel (steam, minecraft, anderes), adresse (IP:Query-Port), steuerung (panel, skript,
    # status), bei panel: panel (ID aus panels) und panel_server_id, bei skript: skript_url und skript_key.
    # start_alle: jeder darf per TeamSpeak starten, sonst nur erlaubte_gruppen (leer = niemand).
    "spieleserver": [],
    "raenge": {
        "aktiv": False,
        "afk_zaehlt": False,
        "ankuendigen": True,
        "text": merken("🎉 {name} ist jetzt {rang}! Schon {stunden} Stunden auf unserem TeamSpeak."),
        # sgid trägt der Bot ein, sobald er die Gruppe im TeamSpeak angelegt hat.
        "stufen": [{"name": name, "stunden": stunden} for name, stunden in (
            (merken("Neuling"), 5), (merken("Stammgast"), 20), ("Veteran", 50), ("Elite", 100), (merken("Meister"), 250),
            (merken("Großmeister"), 500), (merken("Legende"), 1000), (merken("Mythos"), 2500), (merken("Ewig"), 5000))],
    },
    "raeume": {
        "aktiv": False,
        "eltern": "",
        "knopf": merken("➕ Eigener Channel"),
        "name": merken("{name}s Raum"),
        "leer_minuten": 5,
        "erlaubte_gruppen": [],
        # Name einer Rang-Stufe: Wer sie (oder eine höhere) hat, darf sich auch ohne angehakte Gruppe einen Raum machen.
        "ab_rang": "",
        "besitzer_darf": ["umbenennen", "passwort", "rauswerfen"],
    },
    # Was der Bot neuen Channels (auch eigenen Räumen) einmal einstellt: "alle" oder "admins" (nur wer immer darf).
    "neue_channels": {
        "aktiv": False,
        "rein": "alle",
        "hochladen": "admins",
    },
    # Twitch-Live-Meldungen. Client-ID und Secret kommen von https://dev.twitch.tv/console (Anwendung anlegen, beide Werte hier eintragen).
    "twitch": {
        "aktiv": False,
        "client_id": "",
        "client_secret": "",
        "streamer": [],
        # "channel": in den Chat von "channel", "meiste": wo die meisten Leute sind. Server-Chat gibt es nicht mehr:
        # Den zeigt der TeamSpeak-6-Client nicht an.
        "ziel": "channel",
        "channel": "",
        "meiste_ohne_afk": True,   # bei "meiste": den AFK-Channel nicht mitzählen
        "meiste_ausnahmen": [],    # bei "meiste": diese Channels auch nicht
        "ersatz": "channel",       # bei "meiste", wenn niemand da ist: "channel" (wenn eingetragen) oder "nichts"
        "name": "",            # eigener Absendername nur für Twitch-Meldungen, leer = bot_name
        "intervall": 90,
        "text": merken("🔴 {name} ist jetzt live auf Twitch: {titel} ({spiel}) – {link}"),
    },
    # Hinweis auf neue Versionen (hambot/update.py): einmal am Tag bei GitHub nachsehen. spaeter: diese Version nicht
    # mehr oben im Dashboard zeigen (der Admin hat „Später“ gedrückt), bei der nächsten kommt der Hinweis wieder.
    "update": {
        "pruefen": True,
        "spaeter": "",
    },
    "sicherheit": {
        # Servergruppen (IDs), die im TS-Programm niemand vergeben kann, nur das Admin-Konto auf der Webseite
        # (Gruppen → Wer darf diese Gruppe vergeben → „Nur über diese Webseite“). Der Bot hält die Liste beim
        # Rechte-Laden aktuell.
        "nur_webseite": [],
        # „Passwort vergessen“ darf einen Code per TS-Nachricht an die verknüpfte Identität schicken.
        "ts_reset": True,
        # Die Falle: Gruppe ohne Rechte, die jeder vergeben kann. Wer sie vergibt, fliegt, wer sie bekommt, verliert
        # sie nur wieder (koeder.py).
        "koeder": {
            "aktiv": False,
            "name": "Admin",
            "grund": "Admin verteilen? Netter Versuch 😄",   # Kick-Grund für den Vergeber (höchstens 40 Zeichen)
            "nachricht": "Jemand wollte dich zum Admin machen 😄",  # privat an den, der sie bekam; leer = keine
            "sgid": 0,
        },
    },
    "webseite": {
        "aktiv": True,
        "https": True,
        "port": 8443,        # HAMBOT_PORT oder SERVER_PORT (Pterodactyl) gehen vor
        "adresse": "",       # Domain des Dashboards, z. B. bot.example.org (nur für die Anzeige in der Konsole)
        "admin_name": "admin",
        "passwort": "",
        "konten": [],
    },
}

# Die letzten Aktionen des Bots und wer kam und ging, für die Webseite.
EREIGNISSE = collections.deque(maxlen=200)


def log(msg):
    print(f"{time.strftime('%H:%M:%S')}  {msg}", flush=True)


def konsole(text=""):
    """Zeilen ohne Uhrzeit, für den Block beim Start."""
    print(text, flush=True)


def ereignis(msg, konsole=True):
    if konsole:
        log(msg)
    EREIGNISSE.appendleft((time.strftime("%d.%m. %H:%M"), msg))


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


def nur_fuer_mich(pfad, modus="w"):
    """Öffnet eine Datei zum Schreiben, die nur der eigene Benutzer lesen darf (0600): API-Keys, Konten, Zeiten."""
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(pfad, 0o600)   # auch bei einer schon vorhandenen Datei
    except OSError:
        pass
    return os.fdopen(fd, modus) if "b" in modus else os.fdopen(fd, modus, encoding="utf-8")


def save_settings(settings):
    with nur_fuer_mich(SETTINGS_FILE) as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)


SICHERUNGEN = os.path.join(DATEN_ORDNER, "sicherungen")
SICHERUNGEN_HOECHSTENS = 5


def sichern_bei_neuer_version(werte):
    """
    Läuft zum ersten Mal eine andere Version als beim letzten Start, legt der Bot vorher eine Kopie von manage.json
    und daten.json (Online-Zeiten, Ränge) in den Ordner sicherungen. Die 5 neuesten bleiben. So lässt sich nach einem
    Update alles zurückholen, falls etwas nicht passt. Die Kopien sind nur für den eigenen Benutzer lesbar.
    """
    vorher = str(werte.get("version_zuletzt") or "")
    if vorher == VERSION or not os.path.exists(SETTINGS_FILE):
        return
    ziel = os.path.join(SICHERUNGEN, time.strftime("%Y-%m-%d_%H%M%S") + "_vor_" + re.sub(r"[^\w.-]+", "-", VERSION).strip("-"))
    try:
        os.makedirs(ziel, mode=0o700, exist_ok=True)
        for quelle in (SETTINGS_FILE, DATEN_FILE):
            if os.path.exists(quelle):
                with open(quelle, "rb") as f:
                    inhalt = f.read()
                with nur_fuer_mich(os.path.join(ziel, os.path.basename(quelle)), "wb") as f:
                    f.write(inhalt)
        alte = sorted(d for d in os.listdir(SICHERUNGEN) if os.path.isdir(os.path.join(SICHERUNGEN, d)))
        for d in alte[:-SICHERUNGEN_HOECHSTENS]:
            shutil.rmtree(os.path.join(SICHERUNGEN, d), ignore_errors=True)
        log(tr_bot("Neue Version {version}: Einstellungen und Online-Zeiten vorher gesichert (Ordner sicherungen).",
                   version=VERSION))
    except OSError as err:
        log(tr_bot("Sicherung vor dem Update ging nicht: {fehler}", fehler=err))


def load_settings():
    values = {}
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            values = json.load(f)
    sichern_bei_neuer_version(values)
    settings = merge(DEFAULT_SETTINGS, values)
    settings["version_zuletzt"] = VERSION
    if values and values.get("version_zuletzt") != VERSION:
        save_settings(settings)   # sonst sichert der Bot bei jedem Start erneut
    # Für die erste Anmeldung gibt es einen Einmal-Code in der Konsole (starten.py), kein Passwort in manage.json.
    # Ein altes Start-Passwort aus früheren Versionen gilt weiter, bis sich jemand damit anmeldet.
    neu = not os.path.exists(SETTINGS_FILE)
    if neu:
        os.makedirs(DATEN_ORDNER, exist_ok=True)
        save_settings(settings)
    # Sprache des Bots (Konsole, TeamSpeak, Anmeldeseite). Alte Installationen (schon mit Konto) bleiben auf Deutsch,
    # neue starten auf Englisch.
    if not sprache.gueltig(settings.get("sprache") or ""):
        settings["sprache"] = "de" if settings["webseite"].get("konten") else sprache.STANDARD
    sprache.global_setzen(settings["sprache"])
    if neu:
        standardtexte_uebersetzen(settings, settings["sprache"])
        save_settings(settings)
    twitch_umstellen(settings)
    spiele_umstellen(settings)
    # Die Ränge zählen von unten nach oben, das Icon richtet sich nach der Position.
    settings["raenge"]["stufen"].sort(key=lambda st: minuten(st.get("stunden")))
    return settings


def standardtexte_uebersetzen(settings, code):
    """
    Setzt die mitgelieferten Texte (AFK-Nachricht, Begrüßung, Ränge, Räume, Twitch) in die Sprache code, solange sie
    noch unverändert sind. Für eine neue Installation und für die Wahl der Sprache in der Einrichtung.
    """
    def tauschen(teil, schluessel, standard):
        jetzt = str(teil.get(schluessel) or "")
        if jetzt in sprache.alle_fassungen(standard):
            teil[schluessel] = sprache.tr_in(code, standard)

    d = DEFAULT_SETTINGS
    tauschen(settings["afk"], "nachricht", d["afk"]["nachricht"])
    tauschen(settings["begruessung"], "text", d["begruessung"]["text"])
    tauschen(settings["raenge"], "text", d["raenge"]["text"])
    tauschen(settings["raeume"], "knopf", d["raeume"]["knopf"])
    tauschen(settings["raeume"], "name", d["raeume"]["name"])
    tauschen(settings["twitch"], "text", d["twitch"]["text"])
    # Rangnamen nur, solange es die Gruppen im TeamSpeak noch nicht gibt
    stufen = settings["raenge"].get("stufen") or []
    if not any(st.get("sgid") for st in stufen):
        for st, std in zip(stufen, d["raenge"]["stufen"]):
            tauschen(st, "name", std["name"])


def twitch_umstellen(settings):
    """
    Ältere Einstellungen mit Server-Chat (ziel bzw. ersatz "server") auf Channels umstellen: Den Server-Chat zeigt der
    TeamSpeak-6-Client nicht an. Mit festem Channel bleibt es bei dem, sonst „meiste Leute“.
    """
    t = settings["twitch"]
    geaendert = False
    if t.get("ziel") not in ("channel", "meiste"):
        t["ziel"] = "channel" if str(t.get("channel") or "").strip() else "meiste"
        geaendert = True
    if t.get("ersatz") not in ("channel", "nichts"):
        t["ersatz"] = "channel"
        geaendert = True
    if geaendert:
        save_settings(settings)
        log(tr_bot("Twitch: Den Server-Chat zeigt TeamSpeak 6 nicht an, Meldungen gehen jetzt in den festen Channel.")
            if t["ziel"] == "channel" else
            tr_bot("Twitch: Den Server-Chat zeigt TeamSpeak 6 nicht an, Meldungen gehen jetzt in den Channel mit den meisten Leuten."))


def spiele_umstellen(settings):
    """
    Ältere Einstellungen umstellen: Der eine Kinetic-Zugang ("kinetic") wird das Panel "kinetic", Spieleserver mit
    kinetic_server_id werden über dieses Panel gesteuert, die ohne zeigen nur den Status. Früher hieß „keine Gruppe
    angehakt“, dass jeder starten darf. Das steht jetzt ausdrücklich in start_alle, damit niemand ausgesperrt wird.
    """
    geaendert = False
    k = settings.pop("kinetic", None)
    if k is not None:
        geaendert = True
        if isinstance(k, dict) and str(k.get("api_key") or "").strip() \
                and not any(p.get("id") == "kinetic" for p in settings["panels"]):
            settings["panels"].insert(0, {"id": "kinetic", "name": "Kinetic",
                                          "api_url": str(k.get("api_url") or "https://kineticpanel.net").rstrip("/"),
                                          "api_key": str(k["api_key"]).strip()})
    for srv in settings["spieleserver"]:
        if "steuerung" not in srv:
            sid = str(srv.pop("kinetic_server_id", "") or "").strip()
            if sid:
                srv.update(steuerung="panel", panel="kinetic", panel_server_id=sid)
            else:
                srv["steuerung"] = "status"
            geaendert = True
        if "start_alle" not in srv:
            srv["start_alle"] = not srv.get("erlaubte_gruppen")
            geaendert = True
    if geaendert:
        save_settings(settings)
        log(tr_bot("Spieleserver: Einstellungen auf mehrere Panels umgestellt (manage.json → panels)."))


def daten_laden():
    """Was sich der Bot über Neustarts hinweg merkt: Online-Zeit pro Person und die offenen eigenen Räume."""
    daten = {}
    try:
        with open(DATEN_FILE, encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        log(tr_bot("daten.json lässt sich nicht lesen ({e}). Der Bot fängt mit leeren Online-Zeiten an, die alte "
                   "Datei liegt als daten.json.kaputt daneben.", e=e))
        try:
            os.replace(DATEN_FILE, DATEN_FILE + ".kaputt")
        except OSError:
            pass
    daten.setdefault("seit", time.time())
    daten.setdefault("zeiten", {})   # cldbid -> {"name", "sekunden", "zuletzt", "rang"}
    daten.setdefault("raeume", {})   # Channel-ID -> {"besitzer" (cldbid), "name", "titel", "seit"}
    daten.setdefault("twitch", {})   # Twitch-Login -> {"gemeldet" (Stream-ID), "offline_seit", "name", "titel", ...}
    return daten


def daten_speichern(daten):
    # Erst in eine neue Datei, dann umbenennen: Bricht der Bot mittendrin ab, bleibt die alte heil.
    neu = DATEN_FILE + ".neu"
    with nur_fuer_mich(neu) as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(neu, DATEN_FILE)


def zeitzone_setzen(name):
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
    log(tr_bot("Zeitzone {name}, es ist jetzt {zeit} Uhr.", name=name, zeit=time.strftime('%H:%M')))


def minuten(value):
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0
