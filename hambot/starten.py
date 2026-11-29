"""
Startet den Bot und die Webseite (wird von start.py aufgerufen) und kennt ein paar Befehle für die Konsole:
reset-password (Einmal-Code, wenn jemand sein Passwort vergessen hat) und ts-zertifikat (Zertifikat für die Web Query
des TS-Servers). Beide gehen als Startbefehl (python start.py reset-password admin) und, während der Bot läuft, als
Eingabe in seiner Konsole (Panel) oder mit docker compose exec.
"""

import os
import platform
import signal
import sys
import threading

from .grundlagen import DATEN_ORDNER, VERSION, konsole, load_settings, log, zeitzone_setzen
from .query import fingerabdruck_normal, own_ip
from .zertifikat import fingerabdruck_aus_datei, schreiben, zertifikat_erzeugen
from . import update
from .sprache import tr_bot

STRICH = "─" * 66
ERSTER_START_MINUTEN = 24 * 60
RESET_MINUTEN = 15
HILFE = """Befehle:
  python start.py                          Bot starten
  python start.py reset-password [Name]    Einmal-Code, um ein Passwort neu zu setzen (ohne Name: admin)
  python start.py ts-zertifikat [Ordner]   Zertifikat für die Web Query des TS-Servers erzeugen
Läuft der Bot schon, gehen reset-password und ts-zertifikat auch als Eingabe in seiner Konsole."""


def kurz(fingerabdruck):
    """Erste und letzte zwei Paare, zum schnellen Vergleichen: „5E:0B:…:C4:71“."""
    teile = str(fingerabdruck or "").split(":")
    return f"{':'.join(teile[:2])}:…:{':'.join(teile[-2:])}" if len(teile) > 4 else str(fingerabdruck or "")


# ---------------------------------------------------------------------------------------------
# Befehle
# ---------------------------------------------------------------------------------------------

def passwort_zuruecksetzen(name=""):
    """Schreibt einen Einmal-Code für das Konto in einmal_code.json (nur als Hash) und zeigt ihn an."""
    from .web.konten import einmal_code_erzeugen
    settings = load_settings()
    w = settings["webseite"]
    konten = w.get("konten") or []
    if not any(k.get("admin") for k in konten):
        konsole(tr_bot("Es gibt noch kein Konto. Starte den Bot: Der Einmal-Code für die erste Anmeldung steht dann oben in "
                "der Konsole."))
        return 1
    name = str(name or w.get("admin_name") or "admin").strip()
    konto = next((k for k in konten if str(k.get("name", "")).lower() == name.lower()), None)
    if konto is None:
        konsole(tr_bot("Kein Konto „{name}“. Vorhandene Konten: {konten}", name=name, konten=', '.join(str(k.get('name')) for k in konten)))
        return 1
    code = einmal_code_erzeugen(konto["name"], "reset", RESET_MINUTEN, gruppen=2)
    adresse = dashboard_adresse(settings, None)
    konsole(STRICH)
    konsole(tr_bot("  Einmal-Code für „{name}“:  {code}", name=konto['name'], code=code))
    konsole(tr_bot("  Gilt {reset_minuten} Minuten und nur einmal. Im Dashboard ({adresse}) bei Name „{name}“", reset_minuten=RESET_MINUTEN, adresse=adresse, name=konto['name']))
    konsole(tr_bot("  anmelden und den Code ins Passwort-Feld eintippen. Danach legst du ein neues Passwort fest,"))
    konsole(tr_bot("  alle anderen Geräte werden abgemeldet. Nach 5 falschen Versuchen gilt der Code nicht mehr."))
    konsole(STRICH)
    return 0


def ts_zertifikat(ordner="", neu=False):
    """
    Zertifikat und Schlüssel für die Web Query des TS-Servers (https). Der Bot legt beide in einen Ordner, von dort
    bekommt sie der TS-Server: in Docker über einen geteilten Ordner, im Panel per Dateimanager, sonst per Pfad.
    Vorhandene Dateien bleiben, außer mit neu=True (sonst müsste man den Fingerabdruck neu bestätigen).
    """
    ordner = os.path.abspath(ordner or os.path.join(DATEN_ORDNER, "ts-zertifikat"))
    zert, schluessel = os.path.join(ordner, "query.pem"), os.path.join(ordner, "query-key.pem")
    os.makedirs(ordner, exist_ok=True)
    if neu or not (os.path.exists(zert) and os.path.exists(schluessel)):
        text_zert, text_schluessel, _ = zertifikat_erzeugen(name=tr_bot("TeamSpeak Web Query"))
        schreiben(schluessel, text_schluessel, geheim=True)
        schreiben(zert, text_zert)
        # Der TS-Server läuft in Docker unter einem anderen Benutzer und muss den Schlüssel lesen können. Den Ordner
        # sehen nur Bot und TS-Server (docker-compose.yml), deshalb dort lesbar, sonst bleibt es bei nur für mich.
        if os.environ.get("HAMBOT_DOCKER"):
            os.chmod(schluessel, 0o644)
        konsole(tr_bot("Zertifikat für die Web Query des TS-Servers erzeugt."))
    else:
        konsole(tr_bot("Zertifikat für die Web Query ist schon da (neu erzeugen: ts-zertifikat --neu)."))
    # Docker: Der Bot hat im internen Netz eine feste Adresse (docker-compose.yml). Die kommt auf die Allowlist des
    # TS-Servers, damit er ihn nicht für Spam hält. 127.0.0.1 und ::1 stehen dort normalerweise schon.
    erlaubt = str(os.environ.get("HAMBOT_ALLOWLIST") or "").split()
    liste = os.path.join(ordner, "query_ip_allowlist.txt")
    if erlaubt and not os.path.exists(liste):
        schreiben(liste, "".join(f"{ip}\n" for ip in ["127.0.0.1", "::1"] + erlaubt))
        konsole(f"  Allowlist:    {liste} ({', '.join(erlaubt)})")
    konsole(f"  Zertifikat:   {zert}")
    konsole(tr_bot("  Schlüssel:    {schluessel}", schluessel=schluessel))
    konsole(f"  Fingerabdruck (SHA-256): {fingerabdruck_aus_datei(zert)}")
    konsole(tr_bot("  Beim TS-Server eintragen (Startbefehl oder Umgebung):"))
    konsole(f"    --query-https-enable --query-https-certificate {zert} --query-https-private-key {schluessel}")
    konsole("    oder TSSERVER_QUERY_HTTPS_ENABLED=1, TSSERVER_QUERY_HTTPS_CERT und TSSERVER_QUERY_HTTPS_PRIVATE_KEY")
    return 0


def befehl(argumente):
    """Führt einen Befehl aus (aus der Kommandozeile oder der Konsole). None, wenn es keiner ist."""
    if not argumente:
        return None
    was, rest = argumente[0].lower(), argumente[1:]
    if was in ("reset-password", "passwort-reset"):
        return passwort_zuruecksetzen(rest[0] if rest else "")
    if was in ("ts-zertifikat", "ts-certificate"):
        neu = "--neu" in rest or "--new" in rest
        ordner = next((r for r in rest if not r.startswith("--")), "")
        return ts_zertifikat(ordner, neu)
    if was in ("hilfe", "help", "-h", "--help"):
        konsole(HILFE)
        return 0
    konsole(tr_bot("Unbekannter Befehl „{was}“.", was=was))
    konsole(HILFE)
    return 2


def konsole_lesen():
    """Eingaben in der Konsole, während der Bot läuft (Pterodactyl schickt sie über stdin)."""
    try:
        for zeile in sys.stdin:
            teile = zeile.split()
            if teile:
                befehl(teile)
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------------------------

def dashboard_adresse(settings, web):
    """Wo das Dashboard erreichbar ist: eingetragene Domain, sonst die Adresse dieses Servers mit Port."""
    domain = str(settings["webseite"].get("adresse") or os.environ.get("HAMBOT_ADRESSE") or "").strip().rstrip("/")
    if domain:
        return domain if domain.startswith("https://") else "https://" + domain
    from .web.server import web_port
    port = web["port"] if web else web_port(settings)
    ip = os.environ.get("SERVER_IP") or ""
    if not ip or ip == "0.0.0.0":
        # In Docker kennt der Bot nur seine Adresse im internen Netz, nicht die des Servers.
        ip = "IP-deines-Servers" if os.path.exists("/.dockerenv") or os.environ.get("HAMBOT_DOCKER") else own_ip()
    return f"https://{ip or 'IP-deines-Servers'}:{port}"


def umgebung_uebernehmen(settings):
    """
    Docker: Adresse, Port und API-Key des TS-Servers können aus der Umgebung kommen (docker-compose.yml). Den
    Fingerabdruck liest der Bot dann direkt aus dem geteilten Zertifikat, so muss niemand etwas abtippen.
    """
    geaendert = False
    for umgebung, schluessel, art in (("HAMBOT_TS_ADRESSE", "ts_adresse", str), ("HAMBOT_TS_PORT", "webquery_port", int),
                                      ("HAMBOT_TS_API_KEY", "api_key", str)):
        wert = str(os.environ.get(umgebung) or "").strip()
        if not wert:
            continue
        try:
            neu = art(wert)
        except ValueError:
            log(tr_bot("{umgebung} ist keine gültige Angabe, wird nicht benutzt.", umgebung=umgebung))
            continue
        if settings.get(schluessel) != neu:
            settings[schluessel] = neu
            geaendert = True
    zert = str(os.environ.get("HAMBOT_TS_ZERTIFIKAT") or "").strip()
    if zert and os.path.exists(zert):
        try:
            fp = fingerabdruck_normal(fingerabdruck_aus_datei(zert))
            if fp and fp != fingerabdruck_normal(settings.get("webquery_fingerabdruck")):
                settings.update(webquery_fingerabdruck=fp, webquery_https=True)
                geaendert = True
        except (OSError, ValueError, IndexError):
            log(tr_bot("Zertifikat des TS-Servers ({zert}) lässt sich nicht lesen.", zert=zert))
    if geaendert:
        from .grundlagen import save_settings
        save_settings(settings)


def startblock(settings, web, code):
    """Das Wichtigste auf einen Blick, oben in der Konsole."""
    w = settings["webseite"]
    adresse = dashboard_adresse(settings, web)
    konsole()
    konsole(f"TS6Hambot {VERSION}   Python {platform.python_version()} · Daten: {DATEN_ORDNER}")
    konsole(STRICH)
    if web and web["fehler"]:
        konsole(tr_bot("  Problem: Die Webseite startet nicht. {fehler}", fehler=web['fehler']))
    elif code:
        konsole(tr_bot("  Erster Start: Noch 3 Schritte bis zum fertigen Bot"))
        konsole()
        konsole(tr_bot("  1. Im Browser öffnen    {adresse}", adresse=adresse))
        konsole(tr_bot("     Der Browser warnt einmal, weil der Bot sein Zertifikat selbst ausstellt."))
        if web and web["fingerabdruck"]:
            konsole(tr_bot("     Fingerabdruck zum Vergleichen:  {fingerabdruck}", fingerabdruck=kurz(web['fingerabdruck'])))
        konsole()
        konsole(f"  2. Anmelden             Name {w.get('admin_name') or 'admin'}   Einmal-Code {code}")
        konsole(tr_bot("     Der Code gilt 24 Stunden und nur einmal. Danach legst du ein Passwort fest."))
        konsole()
        konsole(tr_bot("  3. Die Einrichtung im Browser führt dich durch den Rest."))
    else:
        konsole(f"  Dashboard     {adresse}")
        if web and web["fingerabdruck"]:
            konsole(f"  Fingerabdruck {web['fingerabdruck']}")
        if str(settings.get("ts_adresse") or "").strip():
            konsole(f"  TS-Server     {settings['ts_adresse']}:{settings.get('webquery_port')} "
                    f"({'verschlüsselt' if settings.get('webquery_https') is not False else 'unverschlüsselt'})")
        else:
            konsole(tr_bot("  TS-Server     noch nicht eingerichtet, im Dashboard anmelden"))
        an = [t for k, t in (("afk", "AFK-Mover"), ("begruessung", tr_bot("Begrüßung")), ("raenge", tr_bot("Ränge")),
                             ("raeume", tr_bot("Eigene Räume")), ("twitch", "Twitch")) if settings[k].get("aktiv")]
        konsole(f"  Funktionen    {', '.join(an) if an else 'noch keine an'}")
        konten = w.get("konten") or []
        admins = sum(1 for k in konten if k.get("admin"))
        konsole(f"  Konten        {admins} Admin{'s' if admins != 1 else ''}, {len(konten) - admins} weitere")
        konsole(tr_bot("  Passwort vergessen? In dieser Konsole: reset-password admin"))
    konsole(STRICH)


def main():
    # Namen mit Emojis sollen die Konsole nicht zum Absturz bringen.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ergebnis = befehl(sys.argv[1:])
    if ergebnis is not None:
        sys.exit(ergebnis)

    from .bot import Bot
    from .web.konten import einmal_code_erzeugen
    from .web.server import start_webseite

    settings = load_settings()
    umgebung_uebernehmen(settings)
    zeitzone_setzen(settings.get("zeitzone"))
    w = settings["webseite"]
    eingerichtet = str(settings.get("api_key") or "").strip() and str(settings.get("ts_adresse") or "").strip()
    if not eingerichtet and not w.get("aktiv"):
        # Ohne Webseite gibt es keine Einrichtung, dann nur von Hand in manage.json.
        log(tr_bot("In manage.json fehlen noch ts_adresse und api_key für die Web Query des TS-Servers. Trag sie ein oder "
            "schalte die Webseite an (webseite → aktiv), dann führt dich die Einrichtung im Browser durch."))
        sys.exit(1)

    # Stopp aus dem Panel oder von Docker (SIGTERM) sauber beenden.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    bot = Bot(settings)
    web, code = None, ""
    if w.get("aktiv"):
        web = start_webseite(bot, settings)
        if not any(k.get("admin") for k in w.get("konten") or []):
            # Bei jedem Start ohne Admin ein neuer Code, der alte gilt dann nicht mehr.
            code = einmal_code_erzeugen(w.get("admin_name") or "admin", "erststart", ERSTER_START_MINUTEN)
    startblock(settings, web, code)
    threading.Thread(target=konsole_lesen, daemon=True).start()
    if web and not web["fehler"]:
        log(tr_bot("Webseite läuft (https, Port {port}).", port=web['port']) if web["https"] else
            tr_bot("Webseite läuft ohne https, nur auf diesem Rechner: http://127.0.0.1:{port}", port=web['port']))
    if not eingerichtet:
        log(tr_bot("Warte auf die Einrichtung im Browser …"))
    # Das allgemeine Python-Egg von Pterodactyl zeigt den Server erst als „Running“, wenn dieser Text erscheint.
    # Unser eigenes Egg (HAMBOT_EGG) wartet auf „Bot läuft“.
    if os.environ.get("P_SERVER_UUID") and not os.environ.get("HAMBOT_EGG"):
        log("Bot läuft. (Hinweis fürs Python-Egg: change this text 1)")   # fester Text, das Egg wartet darauf
    else:
        log("Bot läuft.")   # fester Text, das Egg wartet darauf
    update.starten(settings)   # einmal am Tag nach neuen Versionen sehen (nur ein Hinweis, lädt nichts)
    try:
        bot.laufen()
    except KeyboardInterrupt:
        pass
    finally:
        bot.daten_sichern()  # Online-Zeiten seit dem letzten Sichern nicht verlieren
    log(tr_bot("Bot beendet."))
