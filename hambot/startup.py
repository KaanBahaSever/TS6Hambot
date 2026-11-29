"""
Startet den Bot und die Webseite (wird von start.py aufgerufen) und kennt ein paar Befehle für die Konsole:
reset-password (Einmal-Code, wenn jemand sein Passwort vergessen hat) und ts-cert (Zertifikat für die Web Query
des TS-Servers). Beide gehen als Startbefehl (python start.py reset-password admin) und, während der Bot läuft, als
Eingabe in seiner Konsole (Panel) oder mit docker compose exec.
"""

import os
import platform
import signal
import sys
import threading

from .common import DATA_FOLDER, VERSION, console, load_settings, log, set_timezone
from .query import fingerprint_normal, own_ip
from .certificate import fingerprint_from_file, write, generate_cert
from . import update
from .i18n import tr_bot

DASH = "─" * 66
FIRST_START_MINUTES = 24 * 60
RESET_MINUTES = 15
HELP = """Befehle:
  python start.py                          Bot starten
  python start.py reset-password [Name]    Einmal-Code, um ein Passwort neu zu setzen (ohne Name: admin)
  python start.py ts-cert [Ordner]   Zertifikat für die Web Query des TS-Servers erzeugen
Läuft der Bot schon, gehen reset-password und ts-cert auch als Eingabe in seiner Konsole."""


def short(fingerprint):
    """Erste und letzte zwei Paare, zum schnellen Vergleichen: „5E:0B:…:C4:71“."""
    parts = str(fingerprint or "").split(":")
    return f"{':'.join(parts[:2])}:…:{':'.join(parts[-2:])}" if len(parts) > 4 else str(fingerprint or "")


# ---------------------------------------------------------------------------------------------
# Befehle
# ---------------------------------------------------------------------------------------------

def reset_password(name=""):
    """Schreibt einen Einmal-Code für das Konto in one_time_code.json (nur als Hash) und zeigt ihn an."""
    from .web.accounts import generate_one_time_code
    settings = load_settings()
    w = settings["website"]
    accounts = w.get("accounts") or []
    if not any(k.get("admin") for k in accounts):
        console(tr_bot("There is no account yet. Start the bot: the one-time code for the first sign-in is shown at "
                       "the top of the console."))
        return 1
    name = str(name or w.get("admin_name") or "admin").strip()
    account = next((k for k in accounts if str(k.get("name", "")).lower() == name.lower()), None)
    if account is None:
        console(tr_bot("No account “{name}”. Existing accounts: {accounts}", name=name, accounts=', '.join(str(k.get('name')) for k in accounts)))
        return 1
    code = generate_one_time_code(account["name"], "reset", RESET_MINUTES, groups=2)
    address = dashboard_address(settings, None)
    console(DASH)
    console(tr_bot("  One-time code for “{name}”:  {code}", name=account['name'], code=code))
    console(tr_bot("  Valid for {reset_minutes} minutes and only once. In the dashboard ({address}) with name "
                   "“{name}”", reset_minutes=RESET_MINUTES, address=address, name=account['name']))
    console(tr_bot("  sign in and type the code into the password field. Then you set a new password,"))
    console(tr_bot("  all other devices are signed out. After 5 wrong tries the code stops working."))
    console(DASH)
    return 0


def ts_cert(folder="", new=False):
    """
    Zertifikat und Schlüssel für die Web Query des TS-Servers (https). Der Bot legt beide in einen Ordner, von dort
    bekommt sie der TS-Server: in Docker über einen geteilten Ordner, im Panel per Dateimanager, sonst per Pfad.
    Vorhandene Dateien bleiben, außer mit neu=True (sonst müsste man den Fingerabdruck neu bestätigen).
    """
    folder = os.path.abspath(folder or os.path.join(DATA_FOLDER, "ts-cert"))
    cert, keyname = os.path.join(folder, "query.pem"), os.path.join(folder, "query-key.pem")
    os.makedirs(folder, exist_ok=True)
    if new or not (os.path.exists(cert) and os.path.exists(keyname)):
        text_cert, text_key, _ = generate_cert(name=tr_bot("TeamSpeak Web Query"))
        write(keyname, text_key, secret=True)
        write(cert, text_cert)
        # Der TS-Server läuft in Docker unter einem anderen Benutzer und muss den Schlüssel lesen können. Den Ordner
        # sehen nur Bot und TS-Server (docker-compose.yml), deshalb dort lesbar, sonst bleibt es bei nur für mich.
        if os.environ.get("HAMBOT_DOCKER"):
            os.chmod(keyname, 0o644)
        console(tr_bot("Certificate for the TS server's Web Query created."))
    else:
        console(tr_bot("The certificate for the Web Query already exists (create a new one: ts-cert --new)."))
    # Docker: Der Bot hat im internen Netz eine feste Adresse (docker-compose.yml). Die kommt auf die Allowlist des
    # TS-Servers, damit er ihn nicht für Spam hält. 127.0.0.1 und ::1 stehen dort normalerweise schon.
    allowed = str(os.environ.get("HAMBOT_ALLOWLIST") or "").split()
    items = os.path.join(folder, "query_ip_allowlist.txt")
    if allowed and not os.path.exists(items):
        write(items, "".join(f"{ip}\n" for ip in ["127.0.0.1", "::1"] + allowed))
        console(f"  Allowlist:    {items} ({', '.join(allowed)})")
    console(f"  Zertifikat:   {cert}")
    console(tr_bot("  Key:          {key}", key=keyname))
    console(f"  Fingerabdruck (SHA-256): {fingerprint_from_file(cert)}")
    console(tr_bot("  Add to the TS server (start command or environment):"))
    console(f"    --query-https-enable --query-https-certificate {cert} --query-https-private-key {keyname}")
    console("    oder TSSERVER_QUERY_HTTPS_ENABLED=1, TSSERVER_QUERY_HTTPS_CERT und TSSERVER_QUERY_HTTPS_PRIVATE_KEY")
    return 0


def command(arguments):
    """Führt einen Befehl aus (aus der Kommandozeile oder der Konsole). None, wenn es keiner ist."""
    if not arguments:
        return None
    op, rest = arguments[0].lower(), arguments[1:]
    if op in ("reset-password", "password-reset"):
        return reset_password(rest[0] if rest else "")
    if was in ("ts-cert", "ts-certificate", "ts-zertifikat"):
        new = "--neu" in rest or "--new" in rest
        folder = next((r for r in rest if not r.startswith("--")), "")
        return ts_cert(folder, new)
    if op in ("note", "help", "-h", "--help"):
        console(HELP)
        return 0
    console(tr_bot("Unknown command “{what}”.", what=op))
    console(HELP)
    return 2


def read_console():
    """Eingaben in der Konsole, während der Bot läuft (Pterodactyl schickt sie über stdin)."""
    try:
        for line in sys.stdin:
            parts = line.split()
            if parts:
                command(parts)
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------------------------

def dashboard_address(settings, web):
    """Wo das Dashboard erreichbar ist: eingetragene Domain, sonst die Adresse dieses Servers mit Port."""
    domain = str(settings["website"].get("address") or os.environ.get("HAMBOT_ADDRESS") or "").strip().rstrip("/")
    if domain:
        return domain if domain.startswith("https://") else "https://" + domain
    from .web.server import web_port
    port = web["port"] if web else web_port(settings)
    ip = os.environ.get("SERVER_IP") or ""
    if not ip or ip == "0.0.0.0":
        # In Docker kennt der Bot nur seine Adresse im internen Netz, nicht die des Servers.
        ip = "IP-deines-Servers" if os.path.exists("/.dockerenv") or os.environ.get("HAMBOT_DOCKER") else own_ip()
    return f"https://{ip or 'IP-deines-Servers'}:{port}"


def apply_environment(settings):
    """
    Docker: Adresse, Port und API-Key des TS-Servers können aus der Umgebung kommen (docker-compose.yml). Den
    Fingerabdruck liest der Bot dann direkt aus dem geteilten Zertifikat, so muss niemand etwas abtippen.
    """
    changed = False
    for environment, keyname, kind in (("HAMBOT_TS_ADDRESS", "ts_address", str), ("HAMBOT_TS_PORT", "webquery_port", int),
                                      ("HAMBOT_TS_API_KEY", "api_key", str)):
        value = str(os.environ.get(environment) or "").strip()
        if not value:
            continue
        try:
            new = kind(value)
        except ValueError:
            log(tr_bot("{env} is not a valid value and will not be used.", env=environment))
            continue
        if settings.get(keyname) != new:
            settings[keyname] = new
            changed = True
    cert = str(os.environ.get("HAMBOT_TS_CERT") or "").strip()
    if cert and os.path.exists(cert):
        try:
            fp = fingerprint_normal(fingerprint_from_file(cert))
            if fp and fp != fingerprint_normal(settings.get("webquery_fingerprint")):
                settings.update(webquery_fingerprint=fp, webquery_https=True)
                changed = True
        except (OSError, ValueError, IndexError):
            log(tr_bot("The TS server certificate ({cert}) can't be read.", cert=cert))
    if changed:
        from .common import save_settings
        save_settings(settings)


def start_block(settings, web, code):
    """Das Wichtigste auf einen Blick, oben in der Konsole."""
    w = settings["website"]
    address = dashboard_address(settings, web)
    console()
    console(f"TS6Hambot {VERSION}   Python {platform.python_version()} · Daten: {DATA_FOLDER}")
    console(DASH)
    if web and web["error"]:
        console(tr_bot("  Problem: The website does not start. {error}", error=web['error']))
    elif code:
        console(tr_bot("  First start: 3 steps to a ready bot"))
        console()
        console(tr_bot("  1. Open in the browser    {address}", address=address))
        console(tr_bot("     The browser warns once because the bot signs its own certificate."))
        if web and web["fingerprint"]:
            console(tr_bot("     Fingerprint to compare:  {fingerprint}", fingerprint=short(web['fingerprint'])))
        console()
        console(f"  2. Anmelden             Name {w.get('admin_name') or 'admin'}   Einmal-Code {code}")
        console(tr_bot("     The code is valid for 24 hours and only once. After that you set a password."))
        console()
        console(tr_bot("  3. The setup in the browser guides you through the rest."))
    else:
        console(f"  Dashboard     {address}")
        if web and web["fingerprint"]:
            console(f"  Fingerabdruck {web['fingerprint']}")
        if str(settings.get("ts_address") or "").strip():
            console(f"  TS-Server     {settings['ts_address']}:{settings.get('webquery_port')} "
                    f"({'verschlüsselt' if settings.get('webquery_https') is not False else 'unverschlüsselt'})")
        else:
            console(tr_bot("  TS server     not set up yet, sign in to the dashboard"))
        on = [t for k, t in (("afk", "AFK-Mover"), ("welcome", tr_bot("Welcome message")), ("ranks", tr_bot("Ranks")),
                             ("rooms", tr_bot("Own rooms")), ("twitch", "Twitch")) if settings[k].get("active")]
        console(f"  Funktionen    {', '.join(on) if on else 'noch keine an'}")
        accounts = w.get("accounts") or []
        admins = sum(1 for k in accounts if k.get("admin"))
        console(f"  Konten        {admins} Admin{'s' if admins != 1 else ''}, {len(accounts) - admins} weitere")
        console(tr_bot("  Forgot your password? In this console: reset-password admin"))
    console(DASH)


def main():
    # Namen mit Emojis sollen die Konsole nicht zum Absturz bringen.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    result = command(sys.argv[1:])
    if result is not None:
        sys.exit(result)

    from .bot import Bot
    from .web.accounts import generate_one_time_code
    from .web.server import start_website

    settings = load_settings()
    apply_environment(settings)
    set_timezone(settings.get("timezone"))
    w = settings["website"]
    set_up = str(settings.get("api_key") or "").strip() and str(settings.get("ts_address") or "").strip()
    if not set_up and not w.get("active"):
        # Ohne Webseite gibt es keine Einrichtung, dann nur von Hand in manage.json.
        log(tr_bot("manage.json still lacks ts_address and api_key for the TS server's Web Query. Add them or turn "
                   "on the website (website → active), then the setup in the browser guides you."))
        sys.exit(1)

    # Stopp aus dem Panel oder von Docker (SIGTERM) sauber beenden.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    bot = Bot(settings)
    web, code = None, ""
    if w.get("active"):
        web = start_website(bot, settings)
        if not any(k.get("admin") for k in w.get("accounts") or []):
            # Bei jedem Start ohne Admin ein neuer Code, der alte gilt dann nicht mehr.
            code = generate_one_time_code(w.get("admin_name") or "admin", "first_start", FIRST_START_MINUTES)
    start_block(settings, web, code)
    threading.Thread(target=read_console, daemon=True).start()
    if web and not web["error"]:
        log(tr_bot("Website is running (https, port {port}).", port=web['port']) if web["https"] else
            tr_bot("Website is running without https, only on this computer: http://127.0.0.1:{port}", port=web['port']))
    if not set_up:
        log(tr_bot("Waiting for the setup in the browser …"))
    # Das allgemeine Python-Egg von Pterodactyl zeigt den Server erst als „Running“, wenn dieser Text erscheint.
    # Unser eigenes Egg (HAMBOT_EGG) wartet auf „Bot läuft“.
    if os.environ.get("P_SERVER_UUID") and not os.environ.get("HAMBOT_EGG"):
        log("Bot läuft. (Hinweis fürs Python-Egg: change this text 1)")   # fester Text, das Egg wartet darauf
    else:
        log("Bot läuft.")   # fester Text, das Egg wartet darauf
    update.start(settings)   # einmal am Tag nach neuen Versionen sehen (nur ein Hinweis, lädt nichts)
    try:
        bot.run()
    except KeyboardInterrupt:
        pass
    finally:
        bot.backup_data()  # Online-Zeiten seit dem letzten Sichern nicht verlieren
    log(tr_bot("Bot stopped."))
