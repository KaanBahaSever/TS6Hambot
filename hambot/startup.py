"""
Starts the bot and the website (called from start.py) and knows a few console commands: reset-password (one-time code
when someone forgot their password) and ts-cert (certificate for the Web Query of the TS server). Both work as a start
command (python start.py reset-password admin) and, while the bot runs, as input in its console (panel) or with docker
compose exec.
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
from .i18n import mark, tr_bot

DASH = "─" * 66
FIRST_START_MINUTES = 24 * 60
RESET_MINUTES = 15
HELP = mark("""Commands:
  python start.py                          start the bot
  python start.py reset-password [name]    one-time code to set a new password (without name: admin)
  python start.py ts-cert [folder]         create a certificate for the Web Query of the TS server
While the bot is running, reset-password and ts-cert also work as input in its console.""")


def short(fingerprint):
    """First and last two pairs, for quick comparing: “5E:0B:…:C4:71”."""
    parts = str(fingerprint or "").split(":")
    return f"{':'.join(parts[:2])}:…:{':'.join(parts[-2:])}" if len(parts) > 4 else str(fingerprint or "")


# ---------------------------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------------------------

def reset_password(name="", settings=None):
    """
    Writes a one-time code for the account into one_time_code.json (hash only) and shows it. While the bot runs, it
    uses the settings in memory: loading them a second time from the disk could save an old copy over them.
    """
    from .web.accounts import generate_one_time_code
    if settings is None:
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
    code = generate_one_time_code(account["name"], "reset", RESET_MINUTES)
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
    Certificate and key for the Web Query of the TS server (https). The bot puts both into a folder, from there the TS
    server gets them: in Docker via a shared folder, in the panel via the file manager, otherwise via path. Existing
    files stay, except with new=True (otherwise the fingerprint would have to be confirmed again).
    """
    folder = os.path.abspath(folder or os.path.join(DATA_FOLDER, "ts-cert"))
    cert, keyname = os.path.join(folder, "query.pem"), os.path.join(folder, "query-key.pem")
    os.makedirs(folder, exist_ok=True)
    if new or not (os.path.exists(cert) and os.path.exists(keyname)):
        # Long valid on purpose: the bot pins its fingerprint, a new one would have to be confirmed again.
        text_cert, text_key, _ = generate_cert(name=tr_bot("TeamSpeak Web Query"), days=3650)
        write(keyname, text_key, secret=True)
        write(cert, text_cert)
        # In Docker the TS server runs as another user and must be able to read the key. Only bot and TS server see the
        # folder (docker-compose.yml), so readable there, otherwise it stays readable only for me.
        if os.environ.get("HAMBOT_DOCKER"):
            os.chmod(keyname, 0o644)
        console(tr_bot("Certificate for the TS server's Web Query created."))
    else:
        console(tr_bot("The certificate for the Web Query already exists (create a new one: ts-cert --new)."))
    # Docker: the bot has a fixed address in the internal network (docker-compose.yml). It goes onto the allowlist of
    # the TS server, so the server does not take it for spam. 127.0.0.1 and ::1 are usually already there.
    allowed = str(os.environ.get("HAMBOT_ALLOWLIST") or "").split()
    items = os.path.join(folder, "query_ip_allowlist.txt")
    if allowed and not os.path.exists(items):
        write(items, "".join(f"{ip}\n" for ip in ["127.0.0.1", "::1"] + allowed))
        console(f"  Allowlist:    {items} ({', '.join(allowed)})")
    console("  " + tr_bot("Certificate:  {path}", path=cert))
    console(tr_bot("  Key:          {key}", key=keyname))
    console("  " + tr_bot("Fingerprint (SHA-256): {fp}", fp=fingerprint_from_file(cert)))
    console(tr_bot("  Add to the TS server (start command or environment):"))
    console(f"    --query-https-enable --query-https-certificate {cert} --query-https-private-key {keyname}")
    console("    " + tr_bot("or TSSERVER_QUERY_HTTPS_ENABLED=1, TSSERVER_QUERY_HTTPS_CERT and TSSERVER_QUERY_HTTPS_PRIVATE_KEY"))
    return 0


def command(arguments, settings=None):
    """Runs a command (from the command line or the console). None if it isn't one."""
    if not arguments:
        return None
    op, rest = arguments[0].lower(), arguments[1:]
    if op in ("reset-password", "password-reset"):
        return reset_password(rest[0] if rest else "", settings)
    if op in ("ts-cert", "ts-certificate", "ts-zertifikat"):
        new = "--neu" in rest or "--new" in rest
        folder = next((r for r in rest if not r.startswith("--")), "")
        return ts_cert(folder, new)
    if op in ("help", "hilfe", "-h", "--help"):
        console(tr_bot(HELP))
        return 0
    console(tr_bot("Unknown command “{what}”.", what=op))
    console(HELP)
    return 2


def read_console(settings):
    """Input in the console while the bot runs (Pterodactyl sends it via stdin)."""
    try:
        for line in sys.stdin:
            parts = line.split()
            if not parts:
                continue
            try:
                command(parts, settings)
            except Exception as err:   # one failed command must not end the console for good
                log(tr_bot("Console command failed: {error}", error=err))
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------------------------

def dashboard_address(settings, web):
    """Where the dashboard can be reached: the entered domain, otherwise the address of this server with port."""
    domain = str(settings["website"].get("address") or os.environ.get("HAMBOT_ADDRESS") or "").strip().rstrip("/")
    if domain:
        return domain if domain.startswith("https://") else "https://" + domain
    from .web.server import web_port
    port = web["port"] if web else web_port(settings)
    ip = os.environ.get("SERVER_IP") or ""
    if not ip or ip == "0.0.0.0":
        # In Docker the bot only knows its address in the internal network, not that of the server.
        ip = "IP-deines-Servers" if os.path.exists("/.dockerenv") or os.environ.get("HAMBOT_DOCKER") else own_ip()
    return f"https://{ip or 'IP-deines-Servers'}:{port}"


def apply_environment(settings):
    """
    Docker: address, port and API key of the TS server can come from the environment (docker-compose.yml). The bot then
    reads the fingerprint directly from the shared certificate, so nobody has to type anything.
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
    """The most important things at a glance, at the top of the console."""
    w = settings["website"]
    address = dashboard_address(settings, web)
    console()
    console(f"TS6Hambot {VERSION}   Python {platform.python_version()} · " + tr_bot("Data: {folder}", folder=DATA_FOLDER))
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
        console("  " + tr_bot("2. Sign in                Name {name}   One-time code {code}", name=w.get('admin_name') or 'admin',
                              code=code))
        console(tr_bot("     The code is valid for 24 hours and only once. After that you set a password."))
        console()
        console(tr_bot("  3. The setup in the browser guides you through the rest."))
    else:
        console(f"  Dashboard     {address}")
        if web and web["fingerprint"]:
            console("  " + tr_bot("Fingerprint   {fp}", fp=web['fingerprint']))
        if str(settings.get("ts_address") or "").strip():
            console(f"  TS-Server     {settings['ts_address']}:{settings.get('webquery_port')} "
                    + (tr_bot("(encrypted)") if settings.get('webquery_https') is not False else tr_bot("(unencrypted)")))
        else:
            console(tr_bot("  TS server     not set up yet, sign in to the dashboard"))
        on = [t for k, t in (("afk", tr_bot("AFK mover")), ("welcome", tr_bot("Welcome message")), ("ranks", tr_bot("Ranks")),
                             ("rooms", tr_bot("Own rooms")), ("twitch", "Twitch")) if settings[k].get("active")]
        console("  " + tr_bot("Features      {list}", list=', '.join(on) if on else tr_bot("none on yet")))
        accounts = w.get("accounts") or []
        admins = sum(1 for k in accounts if k.get("admin"))
        console("  " + tr_bot("Accounts      {admins} admin(s), {others} more", admins=admins, others=len(accounts) - admins))
        console(tr_bot("  Forgot your password? In this console: reset-password admin"))
    console(DASH)


def main():
    # Names with emojis must not crash the console.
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
        # Without the website there is no setup, then only by hand in manage.json.
        log(tr_bot("manage.json still lacks ts_address and api_key for the TS server's Web Query. Add them or turn "
                   "on the website (website → active), then the setup in the browser guides you."))
        sys.exit(1)

    # Shut down cleanly on stop from the panel or from Docker (SIGTERM).
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    bot = Bot(settings)
    web, code = None, ""
    if w.get("active"):
        web = start_website(bot, settings)
        if not any(k.get("admin") for k in w.get("accounts") or []):
            # A new code at every start without admin, the old one is no longer valid then.
            code = generate_one_time_code(w.get("admin_name") or "admin", "first_start", FIRST_START_MINUTES)
    start_block(settings, web, code)
    threading.Thread(target=read_console, args=(settings,), daemon=True).start()
    if web and not web["error"]:
        log(tr_bot("Website is running (https, port {port}).", port=web['port']) if web["https"] else
            tr_bot("Website is running without https, only on this computer: http://127.0.0.1:{port}", port=web['port']))
    if not set_up:
        log(tr_bot("Waiting for the setup in the browser …"))
    # Pterodactyl's generic Python egg only shows the server as “Running” when this text appears. Our own egg
    # (HAMBOT_EGG) waits for “Bot läuft”.
    if os.environ.get("P_SERVER_UUID") and not os.environ.get("HAMBOT_EGG"):
        log("Bot läuft. (Hinweis fürs Python-Egg: change this text 1)")   # fixed text, the egg waits for it
    else:
        log("Bot läuft.")   # fixed text, the egg waits for it
    update.start(settings)   # check for new versions once a day (only a notice, downloads nothing)
    try:
        bot.run()
    except KeyboardInterrupt:
        pass
    finally:
        bot.backup_data()  # don't lose online times since the last save
    log(tr_bot("Bot stopped."))
