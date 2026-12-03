"""The dashboard's web server: sign-in, actions and the frame of the pages."""

import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import traceback
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..common import DATA_FOLDER, event, log, save_settings, VERSION
from ..query import QueryError
from ..helpers import find_channel, is_spacer
from ..icons import ICONS, image_type
from ..certificate import fingerprint_from_file, write, generate_cert
from .accounts import (
    ACTION_PERMISSION, BLIND_HASH, redeem_one_time_code, one_time_code_open, FAILED_ATTEMPTS, password_hash, check_password,
    address_key, reserve_attempt, attempt_succeeded, needs_new_hash, printable,
    looks_like_code, SESSION_HOURS, SESSIONS, LOCK
)
from .layout import (
    e, GROUPS_ICONS, icon, icon_for, in_menu, li, MENU, menu_group, MONTHS, dots_drawer, FONT_FILES, page, PAGES,
    PAGES_PATHS, SCRIPT, style_file, SVG_ICONS, ts_icon, time_of_day,
    WEEKDAYS, WEEKDAYS_SHORT
)
from .overview import OverviewPages
from .channels import ChannelPages
from .game_servers import GamesPages
from .groups import GroupsPages
from .settings import SettingsPages
from .ranks import RanksPages
from .group_wizard import GroupsWizard
from .colors import ColorPages, logo
from .changelog_page import ChangelogPages
from .security import SecurityPages
from .components import ComponentsPages
from .features import FeaturesPages
from .twitch_page import TwitchPages
from .admin import AdminPages
from .ts_link import TsLink
from .setup import SetupPages
from .. import i18n
from ..i18n import tr, tr_bot
from .game_drawer import GamesDrawer

# Networks of Cloudflare (https://www.cloudflare.com/ips/). If the domain runs through Cloudflare (orange cloud), all
# requests come from there, and the visitor's real address is in the header CF-Connecting-IP. The header only counts
# from these networks, otherwise anyone could send it along and so get around the lock after failed attempts.
CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22", "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32",
    "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32")]


# earlier German addresses of the pages -> new ones (redirect for old bookmarks)
OLD_ADDRESSES = {"/statistik": "/statistics", "/aktivitaet": "/activity", "/gruppen": "/groups", "/spieleserver": "/game-servers",
                 "/funktionen": "/features", "/musikbot": "/music-bot", "/raenge": "/ranks", "/sicherheit": "/security",
                 "/konten": "/accounts", "/verbindung": "/connection", "/konto": "/account", "/bausteine": "/components",
                 "/einstellungen": "/settings"}


DEADLINE = 120   # seconds for one whole request, icon uploads included


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    # At most this many requests at once, each its own thread. More connections are closed right away, so many slow
    # or hanging connections can't use up memory and threads of the container.
    slots = threading.BoundedSemaphore(64)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()
    # On Windows SO_REUSEADDR would silently let a second bot onto the same port, then the wrong one answers.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, client_address):
        pass  # don't write aborted connections or http on the https port to the console


class Website(FeaturesPages, TwitchPages, AdminPages, TsLink, SetupPages, GamesDrawer, OverviewPages, ChannelPages, GamesPages, GroupsPages, GroupsWizard, SettingsPages,
               RanksPages, ColorPages, ChangelogPages, SecurityPages, ComponentsPages, BaseHTTPRequestHandler):
    bot = None
    https = False
    timeout = 30    # close slow or hanging connections after 30 seconds
    account = None    # who is signed in right now (per request)

    def log_message(self, *args):
        pass  # don't write requests to the console

    def send_response(self, code, message=None):
        """
        Like the standard, but without the “Server” header: it would name the software (“BaseHTTP/0.6 Python/3.x”).
        Nothing on the page or in the headers says which bot runs here.
        """
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())

    def visitors_ip(self):
        """Address of the visitor. Via Cloudflare the real one, not Cloudflare's (many share those)."""
        ip = self.client_address[0]
        real = (self.headers.get("CF-Connecting-IP") or "").strip()
        try:
            if real and any(ipaddress.ip_address(ip) in network for network in CLOUDFLARE):
                return str(ipaddress.ip_address(real))
        except ValueError:
            pass
        return ip

    # --- Accounts and session ---

    def accounts(self):
        return self.bot.s["website"].setdefault("accounts", [])

    def find_account(self, name):
        name = str(name).strip().lower()
        return next((k for k in self.accounts() if str(k.get("name", "")).lower() == name), None)

    def may(self, permission):
        k = self.account
        return bool(k) and (bool(k.get("admin")) or permission in (k.get("permissions") or []))

    def is_admin(self):
        return bool(self.account and self.account.get("admin"))

    def session(self):
        """
        Returns (token, session data) and sets self.account. If the account was deleted or its password changed, the
        session is no longer valid.
        """
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie["session"].value if "session" in cookie else ""
        with LOCK:
            data = SESSIONS.get(token)
            account = self.find_account(data["name"]) if data else None
            if data and data["until"] > time.time() and account and account.get("snapshot", 0) == data["snapshot"]:
                self.account = account
                i18n.put(account.get("language", ""))   # own language of the account, otherwise the bot's
                return token, data
            SESSIONS.pop(token, None)
        return None, None

    def confirm_password(self, password):
        """
        The own password for sensitive changes (password, TS server, panels, resetting ranks). Failed attempts count per
        account as with signing in: after 10 within 15 minutes nothing works for 15 minutes, not even the right one.
        """
        # An own counter, not the one of the sign-in: otherwise anyone on the internet could lock out an admin who is
        # signed in already, just by guessing wrong passwords for that name on the sign-in page.
        keyname = "confirm:" + str(self.account.get("name", "")).lower()
        now = time.time()
        if reserve_attempt(FAILED_ATTEMPTS, {keyname: 10}, now) is None:
            if check_password(password, self.account.get("hash")):
                attempt_succeeded(FAILED_ATTEMPTS, [keyname], now, forget=[keyname])
                return True
        log(tr_bot("Website: {name} entered a wrong password when confirming.", name=self.account.get("name")))
        time.sleep(1)
        return False

    def answer(self, code, body="", headers=(), typ="text/html; charset=utf-8"):
        self.sent = True
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if self.https and self.bot is not None and self.bot.s["website"].get("hsts"):
            # For a year the browser remembers: open this page only with https, never unencrypted again. Only when
            # switched on: with the bot's own certificate the browser would then refuse “continue anyway”.
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        # Scripts and styles only as own files (/script.js, /style.css), nothing in the HTML itself: if someone does
        # smuggle code into the page, the browser does not run it.
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
                         "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in headers:
            self.send_header(key, value)
        if not any(key == "Cache-Control" for key, _ in headers):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, headers=(), target="/"):
        self.answer(303, "", [("Location", target)] + list(headers))

    def back(self):
        """After an action back to the page it came from."""
        parts = urllib.parse.urlsplit(self.headers.get("Referer", ""))
        if parts.path not in PAGES_PATHS:
            return "/"
        # Take over only a few checked parts of the address: the open area (?part=…) and on the Groups page the open
        # list for adding (?plus=group, search, filter), so the next one can be added right away.
        values = urllib.parse.parse_qs(parts.query)
        part = (values.get("part") or [""])[0]
        keep = {"part": part} if part.replace("_", "").isalpha() else {}
        view = (values.get("view") or [""])[0]
        if view in ("permissions", "all", "hierarchy"):
            keep["view"] = view
        more = (values.get("more") or [""])[0]
        if parts.path == "/groups" and more.isdigit():
            return f"/groups?more={more}#more"
        plus = (values.get("plus") or [""])[0]
        if parts.path == "/groups" and plus.isdigit():
            keep["plus"] = plus
            such = re.sub(r"[\x00-\x1f]", "", (values.get("q") or [""])[0])[:30]
            if such:
                keep["q"] = such
            if (values.get("f") or [""])[0] in ("on", "off"):
                keep["f"] = values["f"][0]
        target = parts.path + ("?" + urllib.parse.urlencode(keep) if keep else "")
        return target + ("#plus" if "plus" in keep else "")

    @staticmethod
    def failed(text):
        """Whether a reply sounds like an error (then the side drawer stays open)."""
        return i18n.starts_like(text, ("Not ", "Please", "Your password", "The API key", "The port", "The fingerprint",
                                           "The address", "The name", "The key", "The script", "The hours", "The channels",
                                           "Unknown", "This ", "A real", "A game", "A panel", "With “", "Without a", "No ",
                                           "I don't", "I don’t", "TS server not", "To create", "Two "))

    def same_origin(self):
        """
        Forms may only come from this page itself. Protects against a foreign website secretly pressing buttons in the
        browser of someone signed in.
        """
        # Browsers say themselves where a request comes from: anything but the same origin is out (also another
        # subdomain or another port of the same host).
        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if fetch_site and fetch_site != "same-origin":
            return False
        origin = self.headers.get("Origin") or self.headers.get("Referer") or ""
        host = (self.headers.get("Host") or "").strip()
        if not origin or not host:
            return False
        try:
            o = urllib.parse.urlsplit(origin)
            h = urllib.parse.urlsplit("//" + host)
            origin_port, host_port = o.port, h.port
        except ValueError:
            return False
        if o.scheme not in ("http", "https") or (self.https and o.scheme != "https"):
            return False
        default = 443 if o.scheme == "https" else 80
        return ((o.hostname or "") == (h.hostname or "") and o.hostname is not None
                and (origin_port or default) == (host_port or default))

    # --- Requests ---

    def handle(self):
        """
        If an unencrypted request comes in on the https port, the page redirects to https. A whole request may take at
        most DEADLINE seconds: the timeout alone only counts the pause between two pieces, so someone sending one byte
        every 29 seconds could otherwise keep a connection forever.
        """
        timer = threading.Timer(DEADLINE, self.cut_off)
        timer.daemon = True
        timer.start()
        try:
            self.handle_in_time()
        finally:
            timer.cancel()

    def cut_off(self):
        try:
            socket.socket.shutdown(self.request, socket.SHUT_RDWR)
        except OSError:
            pass

    def handle_in_time(self):
        if self.https and isinstance(self.request, ssl.SSLSocket):
            try:
                first = socket.socket.recv(self.request, 1, socket.MSG_PEEK)   # peek without TLS
            except OSError:
                return
            if not first:
                return
            if first[0] != 0x16:   # 0x16 = start of a TLS handshake
                return self.after_https()
        super().handle()

    def after_https(self):
        try:
            head = socket.socket.recv(self.request, 8192).decode("latin-1", "replace")
        except OSError:
            return
        parts = head.split("\r\n")
        path = (parts[0].split(" ") + ["", ""])[1]
        host = next((z.split(":", 1)[1].strip() for z in parts[1:] if z.lower().startswith("host:")), "")
        if not re.fullmatch(r"/[\w./?=&%-]{0,200}", path):
            path = "/"
        if not re.fullmatch(r"[\w.-]{1,253}(:\d{1,5})?|\[[0-9a-fA-F:]{2,45}\](:\d{1,5})?", host):
            answer = b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        else:
            answer = (f"HTTP/1.1 301 Moved Permanently\r\nLocation: https://{host}{path}\r\nContent-Length: 0\r\n"
                       f"Server: {self.version_string()}\r\nConnection: close\r\n\r\n").encode("latin-1")
        try:
            socket.socket.sendall(self.request, answer)
        except OSError:
            pass
        self.close_connection = True

    def do_GET(self):
        self.safe(self.request_get)

    def do_POST(self):
        self.safe(self.request_post)

    def safe(self, send_request):
        """An error in the bot shows the visitor only a short message, the details are in the console."""
        self.sent = False
        try:
            send_request()
        except (ConnectionError, TimeoutError, ssl.SSLError):
            pass
        except Exception:
            log(tr_bot("Website: Error at {path}, details:", path=self.path.split("?")[0][:80]))
            log(traceback.format_exc().rstrip())
            if not self.sent:
                self.answer(500, page(tr("Error"), "<p>" + tr("Something went wrong. The bot's console says what "
                                                                 "exactly.") + "</p>"))

    def request_get(self):
        i18n.put("")
        path = self.path.split("?")[0]
        if path in OLD_ADDRESSES:   # bookmarks with earlier German addresses
            rest = self.path[len(path):]
            return self.redirect(target=OLD_ADDRESSES[path] + (rest if re.fullmatch(r"\?[\w=&%.-]{0,200}", rest) else ""))
        if path.startswith("/icon/") and path.endswith(".png") and path[6:-4] in ICONS:
            return self.answer(200, ICONS[path[6:-4]], [("Cache-Control", "max-age=86400")],
                                typ=image_type(ICONS[path[6:-4]]))
        if path.startswith("/icon/") and path.endswith(".svg") and path[6:-4] in SVG_ICONS:
            return self.answer(200, SVG_ICONS[path[6:-4]], [("Cache-Control", "max-age=86400")], typ="image/svg+xml")
        if path == "/style.css":
            return self.answer(200, style_file()[0], [("Cache-Control", "max-age=86400")], typ="text/css; charset=utf-8")
        if path.startswith("/fonts/") and path[7:] in FONT_FILES:
            return self.answer(200, FONT_FILES[path[7:]], [("Cache-Control", "max-age=31536000")], typ="font/woff2")
        if path == "/script.js":
            return self.answer(200, SCRIPT, [("Cache-Control", "max-age=86400")], typ="text/javascript; charset=utf-8")
        if path not in PAGES_PATHS:
            return self.answer(404, page(tr("Not found"), f"<p>{tr('Not found')}.</p>"))
        token, data = self.session()
        if not token:
            forgot = "forgot" in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
            return self.answer(200, self.login_page(mode="forgot" if forgot else "login"))
        if (path == "/settings" or PAGES[path][2]) and not self.is_admin():
            return self.redirect()
        if path == "/settings":
            # Redirect old addresses (bookmarks, links in the log) to the new pages
            part = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("part") or [""])[0]
            return self.redirect(target=self.settings_target(part))
        notice, data["notice"] = data.get("notice"), ""
        self.answer(200, self.dashboard(path, notice, data))

    def request_post(self):
        i18n.put("")
        if not self.same_origin():
            return self.answer(403, tr("Not allowed."), typ="text/plain; charset=utf-8")
        if self.path == "/icons":
            return self.icons_upload()  # files, bigger than the other forms
        # Only plain digits (“²” would pass isdigit) and at most 20000: a bigger form is refused, not cut off and saved
        # by halves.
        length_val = (self.headers.get("Content-Length") or "0").strip()
        if not (length_val.isascii() and length_val.isdigit()):
            return self.answer(400, tr("Not allowed."), typ="text/plain; charset=utf-8")
        length_val = int(length_val)
        if length_val > 20000:
            return self.answer(413, tr("Too much data."), typ="text/plain; charset=utf-8")
        raw = urllib.parse.parse_qs(self.rfile.read(length_val).decode("utf-8", "replace"), keep_blank_values=True)
        form = {k: v[0] for k, v in raw.items()}
        if self.path == "/login":
            return self.login(form)
        if self.path == "/forgot":
            return self.forgot(form)
        token, data = self.session()
        # The light/dark switch in the head saves in the background (bg=1, script.js): it gets a short JSON answer
        # instead of a page, so the page can tell when it was not saved (signed out, own password first).
        # The same for the changelog: opening it marks it as read in the background.
        background = form.get("bg") == "1" and (self.path == "/changelog" or (self.path == "/color" and form.get("op") == "theme"))
        if not token:
            if background:
                return self.answer(401, json.dumps({"ok": False, "text": tr("Not saved: you are signed out. Please sign in again.")}),
                                   typ="application/json; charset=utf-8")
            return self.redirect()
        if self.path == "/logout":
            with LOCK:
                SESSIONS.pop(token, None)
            safe = "; Secure" if self.https else ""
            return self.redirect([("Set-Cookie", f"session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/{safe}")])
        if self.account.get("new_password") and self.path not in ("/account", "/setup"):
            if background:
                return self.answer(403, json.dumps({"ok": False, "text": tr("Set your own password first.")}),
                                   typ="application/json; charset=utf-8")
            return self.redirect()  # with the start password the only thing possible at first: set an own password
        if self.path == "/setup" and self.is_admin():
            data["notice"] = self.change_setup(form, raw, data)
            return self.redirect(target="/")
        if self.path == "/action":
            data["notice"] = self.action(form)
        elif self.path == "/settings" and self.is_admin():
            data["notice"] = self.store_settings(raw)
            # On the Features pages the tile that was just saved stays open. The switch alone does not expand anything,
            # it only jumps to the tile.
            part = (raw.get("part") or [""])[0]
            toggle_switch = part == "toggle"
            if toggle_switch:
                part = (raw.get("op") or [""])[0]
            target = self.back()
            # If it didn't work, the side drawer opens again so the input is not lost.
            drawer = (raw.get("drawer") or [""])[0]
            if re.fullmatch(r"sl-[a-z]{2,20}", drawer) and self.failed(data["notice"]):
                target += ("&" if "?" in target else "?") + "open=" + drawer
            return self.redirect(target=target)
        elif self.path == "/accounts" and self.is_admin():
            data["notice"] = self.change_accounts(raw, data)
        elif self.path == "/groups" and self.is_admin():
            data["notice"], target = self.change_groups(raw)
            return self.redirect(target=target)
        elif self.path == "/channels" and self.is_admin():
            data["notice"], target = self.change_channel(raw)
            return self.redirect(target=target)
        elif self.path == "/game-servers" and self.is_admin():
            data["notice"] = self.change_game_servers(raw)
            drawer = (raw.get("drawer") or [""])[0]
            if re.fullmatch(r"sl-[a-z0-9]{2,20}", drawer) and self.failed(data["notice"]):
                target = self.back()
                return self.redirect(target=target + ("&" if "?" in target else "?") + "open=" + drawer)
        elif self.path == "/game-servers/query":
            # Questions of the wizard (server list, check address …): answer as JSON instead of a new page.
            if not self.is_admin():
                return self.answer(403, json.dumps({"ok": False, "text": tr("Admin only.")}), typ="application/json")
            return self.answer(200, json.dumps(self.games_query(raw), ensure_ascii=False),
                                typ="application/json; charset=utf-8")
        elif self.path == "/account":
            data["notice"] = self.change_password(form, data)
        elif self.path == "/color":
            notice = self.change_color(form)
            if background:
                return self.answer(200, json.dumps({"ok": not notice, "text": notice}, ensure_ascii=False),
                                   typ="application/json; charset=utf-8")
            data["notice"] = notice
        elif self.path == "/changelog":
            self.changelog_seen()
            if background:
                return self.answer(200, json.dumps({"ok": True}), typ="application/json; charset=utf-8")
        self.redirect(target=self.back())

    def login(self, form):
        ip = self.visitors_ip()
        name = form.get("name", "").strip()[:32]
        # Failed attempts count per address and per account name, so distributed guessing is slowed down too. Counted
        # before the password check, in one step: parallel requests can't all see “0 attempts”.
        address, account_key = address_key(ip), "account:" + name.lower()
        now = time.time()
        if reserve_attempt(FAILED_ATTEMPTS, {address: 5, account_key: 10}, now) is not None:
            return self.answer(429, self.login_page(tr("Too many failed attempts. Please try again in 15 minutes."), name))
        account = self.check_login(name, form.get("password", ""))
        if account is not None:
            attempt_succeeded(FAILED_ATTEMPTS, [address, account_key], now, forget=[account_key])
        else:
            with LOCK:
                ip_close = len(FAILED_ATTEMPTS.get(address, [])) == 5
                account_close = len(FAILED_ATTEMPTS.get(account_key, [])) == 10
            # Failed attempts go to the console, so you notice when someone guesses passwords. The name comes from the
            # visitor: no control characters, otherwise they could fake lines in the console. After the lock nothing
            # more is added, so the console stays readable even with many attempts.
            clean = printable(name, tr_bot("(empty)"))
            log(tr_bot("Website: Sign-in as “{name}” from {ip} failed.", name=clean, ip=ip))
            if ip_close or account_close:
                # Also under Activity, which all accounts see. So the address only in the console.
                log(tr_bot("Website: address {ip} locked for 15 minutes.", ip=address) if ip_close else
                    tr_bot("Website: account “{name}” locked for 15 minutes.", name=clean))
                event(tr_bot("Website: Too many wrong passwords when signing in as “{account}”, locked for 15 "
                                "minutes.", account=clean), console=False)
            time.sleep(1)
            return self.answer(401, self.login_page(tr("Wrong name or password."), name))
        token = secrets.token_urlsafe(32)
        with LOCK:
            for old in [t for t, d in SESSIONS.items() if d["until"] < now]:
                del SESSIONS[old]
            SESSIONS[token] = {"until": now + SESSION_HOURS * 3600, "notice": "", "name": account["name"],
                                "snapshot": account.get("snapshot", 0)}
        log(tr_bot("Website: {name} signed in.", name=account["name"]))
        safe = "; Secure" if self.https else ""
        self.redirect([("Set-Cookie", f"session={token}; HttpOnly; SameSite=Strict; Path=/; "
                                    f"Max-Age={SESSION_HOURS * 3600}{safe}")])

    def check_login(self, name, password):
        """Returns the account if name and password (or a one-time code from the console) are right, otherwise None."""
        w = self.bot.s["website"]
        # One-time code from the console: first sign-in or forgotten password. Only input that looks like a code counts
        # as an attempt, otherwise a mistyped password would use up the code.
        if looks_like_code(password) and one_time_code_open(name):
            ok, record = redeem_one_time_code(name, password)
            if ok:
                first_start = record.get("purpose") == "first_start"
                with LOCK:
                    account = self.find_account(record["name"])
                    if account is None and first_start:
                        account = {"name": record["name"], "permissions": [], "snapshot": 0, "admin": True, "seen_version": VERSION}
                        self.accounts().append(account)
                    if account is not None:
                        # A new snapshot signs out all other devices. A random hash until the own password is set.
                        account.update(hash=password_hash(secrets.token_urlsafe(24)), snapshot=account.get("snapshot", 0) + 1,
                                     new_password=True)
                        save_settings(self.bot.s)
                if account is not None:
                    event(tr_bot("Website: First sign-in with the one-time code.") if first_start else
                             tr_bot("Website: “{name}” signed in with a one-time code, all other devices are signed "
                                    "out.", name=account['name']))
                    return account
        admin_name = str(w.get("admin_name") or "admin")
        plain_text = str(w.get("password") or "")
        # A password in manage.json sets the admin's password (first sign-in or forgotten password). After the first
        # sign-in with it, it is only stored as a hash.
        if plain_text and name.lower() == admin_name.lower() and hmac.compare_digest(password.encode(), plain_text.encode()):
            with LOCK:
                account = self.find_account(admin_name)
                if account is None:
                    account = {"name": admin_name, "permissions": [], "snapshot": 0, "seen_version": VERSION}
                    self.accounts().append(account)
                # The start password was in the console: set an own one right after signing in (setup).
                account.update(admin=True, hash=password_hash(password), snapshot=account.get("snapshot", 0) + 1,
                             new_password=True)
                w["password"] = ""
                save_settings(self.bot.s)
            log(tr_bot("Admin password applied. It is now only stored encrypted in manage.json."))
            return account
        with LOCK:
            account = self.find_account(name)
        if account and check_password(password, account.get("hash")):
            if needs_new_hash(account.get("hash")):
                # Made by an older version with fewer rounds: now that the password is known, store it the new way.
                with LOCK:
                    account["hash"] = password_hash(password)
                    try:
                        save_settings(self.bot.s)
                    except OSError:
                        pass   # stays the old way until the next sign-in
            return account
        if not account:
            check_password(password, BLIND_HASH)
        return None

    def action(self, form):
        op = form.get("op")
        permission = ACTION_PERMISSION.get(op)
        if permission is None:
            return tr("Unknown action.")
        if not self.may(permission):
            return tr("You're not allowed to do that.")
        who = self.account["name"]
        commands = {"server_start": "start", "server_restart": "restart", "server_stop": "stop"}
        if op in commands:
            srv = next((s for s in self.bot.s["game_servers"] if s.get("name") == form.get("server")), None)
            if srv is None:
                return tr("I don't know this game server.")
            return self.bot.server_command(srv, commands[op], source=who)

        q = self.bot.q
        if q is None:
            return tr("Not connected to the TS server.")
        message = form.get("text", "").strip()
        ids = {k: form.get(k, "") for k in ("clid", "cid", "sgid", "cldbid")}
        # The nickname as the TS server knows it, not the one from the form: that one could be anything and would end
        # up in Activity and in the member list.
        name = self.real_name(ids)
        group = self.bot.groups.get(ids["sgid"], ids["sgid"])
        snapshot = self.bot.snapshot or {}
        try:
            if op == "move" and ids["clid"].isdigit() and ids["cid"].isdigit():
                q.cmd("clientmove", {"clid": ids["clid"], "cid": ids["cid"]})
                text = tr("{name} moved.", name=name)
                # Show correctly right away, not only after the bot's next cycle.
                for c in snapshot.get("clients", []):
                    if c["clid"] == ids["clid"]:
                        c["cid"] = ids["cid"]
            elif op == "fetch_music_bot":
                m = self.bot.s["music_bot"]
                music_bot = next((c for c in snapshot.get("clients", []) if self.bot.is_music_bot(c)), None)
                home = find_channel(snapshot.get("channels", []), m.get("home_channel"))
                if music_bot is None:
                    return tr("The music bot is not on the server right now.")
                if home is None:
                    return tr("I can't find the home channel “{home_channel}”.", home_channel=m.get('home_channel'))
                q.cmd("clientmove", {"clid": music_bot["clid"], "cid": home})
                music_bot["cid"] = home
                text = tr("Music bot brought back to {home_channel}.", home_channel=m.get('home_channel'))
            elif op in ("give_group", "take_group") and self.group_locked(ids["sgid"]):
                # Check here as well, not only in the menu: a form can be rebuilt by hand.
                return self.group_locked(ids["sgid"])
            elif op == "give_group" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupaddclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} is now in the group {group}.", name=name, group=group)
                self.bot.groups_time = 0
                # Show correctly right away (e.g. “already in” in the list for the “+”), not only after the next cycle.
                items = (self.bot.groups_state or {}).get("members", {}).setdefault(ids["sgid"], [])
                if not any(str(m.get("cldbid")) == ids["cldbid"] for m in items):
                    items.append({"cldbid": ids["cldbid"], "client_nickname": name})
            elif op == "take_group" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupdelclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} is no longer in the group {group}.", name=name, group=group)
                self.bot.groups_time = 0
                items = (self.bot.groups_state or {}).get("members", {}).get(ids["sgid"])
                if items is not None:
                    items[:] = [m for m in items if str(m.get("cldbid")) != ids["cldbid"]]
            elif op in ("poke", "message") and not message:
                return tr("Please type a message first.")
            elif op == "poke" and ids["clid"].isdigit():
                q.cmd("clientpoke", {"clid": ids["clid"], "msg": message[:100]})  # TeamSpeak only allows 100 characters here
                text = tr("{name} poked.", name=name)
            elif op == "message" and ids["clid"].isdigit():
                q.cmd("sendtextmessage", {"targetmode": 1, "target": ids["clid"], "msg": message[:1000]})
                text = tr("Message sent to {name}.", name=name)
            elif op in ("kick_channel", "kick_server") and ids["clid"].isdigit():
                # reasonid 4: from the channel (lands in the default channel), 5: from the server
                q.cmd("clientkick", {"clid": ids["clid"], "reasonid": 4 if op == "kick_channel" else 5})
                text = tr("{name} kicked from the channel.", name=name) if op == "kick_channel" else tr("{name} kicked from the server.", name=name)
            else:
                return tr("Unknown action.")
        except QueryError as err:
            return tr("That didn't work: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=who, content=text))
        return text

    def real_name(self, ids):
        """Nickname for clid or cldbid from the last list of the TS server, otherwise “#ID”."""
        clients = (self.bot.snapshot or {}).get("clients", [])
        for c in clients:
            if (ids.get("clid") and str(c.get("clid")) == ids["clid"]) or \
                    (ids.get("cldbid") and str(c.get("client_database_id")) == ids["cldbid"]):
                return str(c.get("client_nickname") or "")
        if ids.get("cldbid"):
            for items in ((self.bot.groups_state or {}).get("members") or {}).values():
                for m in items:
                    if str(m.get("cldbid")) == ids["cldbid"] and m.get("client_nickname"):
                        return str(m["client_nickname"])
        return "#" + str(ids.get("cldbid") or ids.get("clid") or "?")[:12]

    # --- Pages ---

    def login_page(self, error="", name="", mode="login"):
        """Sign in, “Forgot password” (code via TS message or console) and “Code sent”."""
        hint = f"<p class=err>{e(error)}</p>" if error else ""
        head = f"{icon(logo(self.default_color()))}"
        ts_on = self.bot.s["security"].get("ts_reset", True)
        console = "<p class=hint>" + tr("Type <code>reset-password</code> into the bot's console, the code shows up "
                                        "below.") + "</p>"
        if mode == "forgot":
            ts = (f"<form method=post action=/forgot class=lg-gone><b>{tr('By TeamSpeak message')}</b>"
                  f"<small class=muted>{tr('Account is linked and you are online in TeamSpeak.')}</small>"
                  f"<input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' aria-label='{tr('Name')}' "
                  f"autocomplete=username required autofocus><button class='btn primary wide'>{tr('Send code')}</button>"
                  f"</form>" if ts_on else "")
            content = (f"<h1>{tr('Forgot password')}</h1><p class=muted>{tr('The code works once, for 15 minutes.')}</p>{ts}"
                      f"<div class=lg-gone><b>{tr('From the bot’s console')}</b>{console}</div>"
                      f"<a class='btn quiet wide' href=/>{tr('Back to sign in')}</a>")
        else:
            sent = mode == "sent"
            title = tr("Enter code") if sent else tr("TS Admin")
            nested = (tr("If the account is linked and you are online, you now have a message.") if sent else
                     tr("Sign in with your account."))
            field = tr("Code from the message") if sent else tr("Password")
            bottom = (f"<a class='linkknopf' href=/?forgot>{tr('No message? Other way')}</a>" if sent else
                     f"<a class='linkknopf' href=/?forgot>{tr('Forgot password?')}</a>")
            content = (f"<h1>{title}</h1><p class=muted>{nested}</p>"
                      f"<form method=post action=/login><input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' "
                      f"aria-label='{tr('Name')}' autocomplete=username required{'' if name else ' autofocus'}>"
                      f"<input type={'text' if sent else 'password'} name=password placeholder='{field}' aria-label='{field}' "
                      f"autocomplete={'one-time-code' if sent else 'current-password'} required{' autofocus' if name else ''}>"
                      f"<button class=\"btn primary wide\">{tr('Sign in')}</button></form>{hint}<p class=lg-footer>{bottom}</p>")
        return page(tr("TS Admin"), f"<div class=login><div class='panel hl'>{head}{content}</div></div>",
                     color=self.default_color())

    @staticmethod
    def settings_target(part):
        """Where an area of the former settings page is now."""
        if part == "music_bot":
            return "/music-bot#f-musikbot"
        if part in ("afk", "welcome", "rooms", "new_channels"):
            return f"/features?part={part}#f-{part}"
        return {"ranks": "/ranks", "twitch": "/twitch", "bait": "/security", "ts_server": "/connection",
                "bot_name": "/connection"}.get(part, "/features")

    def side_drawer(self, path, data):
        """Left: logo, the TS server, the menu in groups (collapsible), at the bottom My account and Sign out."""
        admin = self.is_admin()
        groups = []
        for group, ic, admin_only, items in MENU:
            if admin_only and not admin:
                continue
            items = [x for x in items if in_menu(x, admin)]
            active = any(x[0] == path for x in items)
            left = "".join(f"<a class='nav{' on' if p == path else ''}' href='{p}'{' aria-current=page' if p == path else ''}>"
                            f"{li(i)}<span>{tr(text)}</span></a>" for p, i, text, *_ in items)
            marke = "<span class=badge>Admin</span>" if admin_only else ""
            groups.append(f"<details class='grp{' has-active' if active else ''}' data-grp='{e(group)}' open>"
                           f"<summary>{li(ic)}<span>{tr(group)}</span>{marke}{li('right', 'chev')}</summary>"
                           f"<div class=kids>{left}</div></details>")
        if data:
            humans = sum(1 for c in data["clients"] if self.bot.is_human(c))
            status = "<span class='dot good'></span>" + tr("connected · {n} online", n=humans)
            servername = data["servername"]
        else:
            status, servername = "<span class='dot bad'></span>" + tr("not connected"), "TS-Server"
        letter = next((ch for ch in servername if ch.isalnum()), "T").upper()
        name = self.account["name"]
        me = next((ch for ch in name if ch.isalnum()), "?").upper()
        return (f"<aside class=side id=side_drawer><a class=brand href=/>{icon(logo(self.color()))}<b>{tr('TS Admin')}</b></a>"
                f"<div class=srv><span class=sq>{e(letter)}</span><div><b>{e(servername)}</b><small>{status}</small></div></div>"
                f"<nav aria-label='{tr('Menu')}'>{''.join(groups)}</nav>"
                f"<div class=side-end>{self.version_line()}"
                f"<div class='me{' on' if path == '/account' else ''}'><a href=/account><span class='av white'>{e(me)}</span>"
                f"<span><b>{e(name)}</b><small>{tr('My account')} · {'Admin' if admin else tr('Friend')}</small></span></a>"
                f"<form method=post action=/logout><button class=ibtn title='{tr('Sign out')}' aria-label='{tr('Sign out')}'>{li('out')}"
                f"</button></form></div></div></aside>")

    def dashboard(self, path, notice, session):
        data = self.server_data()
        if self.is_admin():
            step = self.setup_step()
            if step:
                return self.setup_page(step, notice, session)   # setup in 5 steps, own page
        # After a one-time code (friends too) set an own password first.
        setup = (1, self.first_password_form()) if self.account.get("new_password") else None
        if setup:
            step, content = setup
            title, group = tr("Own password"), tr("My account")
        else:
            title = tr(PAGES[path][0])
            group = tr(menu_group(path, self.is_admin()))
            parts = {"/": self.overview, "/statistics": self.statistics_page, "/activity": self.activity_page,
                     "/channels": self.channels_page, "/groups": self.groups_page, "/game-servers": self.games_page,
                     "/music-bot": self.music_bot_page, "/features": self.features_page,
                     "/ranks": self.ranks_page, "/twitch": self.twitch_page, "/security": self.security_page,
                     "/connection": self.connection_page, "/components": self.components_page}
            if path == "/accounts":
                content = self.accounts_page(session)
            elif path == "/account":
                content = self.account_page()
            else:
                content = parts[path](data)
        now = time.localtime()
        date = tr("{day}, {month} {date}", day=tr(WEEKDAYS_SHORT[now.tm_wday]), date=now.tm_mday,
                   month=tr(MONTHS[now.tm_mon - 1]))
        live = (f"<span class=live><span class='dot good'></span>{tr('connected')}</span>" if data else
                f"<span class='live bad'><span class='dot bad'></span>{tr('not connected')}</span>")
        # Phone menu: the button works with script.js; without script (@media (scripting:none)) the link opens the
        # side panel through #side_drawer (:target) instead.
        head = (f"<header class=head><button type=button class='ibtn mobile' data-menu aria-controls=side_drawer aria-expanded=false "
                f"aria-label='{tr('Open menu')}'>{li('menu')}</button>"
                f"<a class='ibtn mobile menu-link' href=#side_drawer aria-label='{tr('Open menu')}'>{li('menu')}</a>"
                f"<div class=title><span class=crumb>{e(group)}</span><h1>{e(title)}</h1></div>"
                f"<div class=meta><span>{date}</span>{live}{'' if setup else self.theme_switch()}</div></header>")
        toast = f"<div class=toast role=status>{e(notice)}</div>" if notice else ""
        # On the phone the menu button opens the side panel (script.js), the dark layer behind it closes it again
        # (without script as a link that leaves #side_drawer).
        return page(f"{title} · {tr('TS Admin')}",
                     f"<div class=app>{self.side_drawer(path, data)}<a class=menu-close href=# data-menu-close aria-hidden=true "
                     f"tabindex=-1></a>"
                     f"<main>{self.connection_hint()}{self.update_band()}{head}{content}</main></div>{toast}{self.changelog_dialog()}",
                     SCRIPT,
                     color=self.color(), theme=self.theme())

    def connection_hint(self):
        """After one minute without TS server a band at the top: maybe the internal address changed."""
        v = self.bot.connection
        if v["connected"] or time.time() - v["since"] < 60 or (self.is_admin() and self.setup_step()):
            return ""
        if self.is_admin():
            proceed = tr("Did the internal address change? <a href='/connection'>Enter the new one under Admin → "
                        "Connection</a>.")
        else:
            proceed = tr("Tell the admin, maybe the TS server's address changed.")
        return (f"<div class=warning_band>{tr('No connection to the TS server since {time}: {reason}', time=time_of_day(v['since']), reason=e(v['reason']))} "
                f"{proceed}</div>")

    def server_data(self):
        """
        The page does not ask the TS server itself, it shows what the bot fetched last (at most a few seconds old).
        Otherwise many page views would trigger the TS server's flood protection.
        """
        snapshot, groups = self.bot.snapshot, self.bot.groups_state
        if not snapshot or not groups:
            return None
        items = groups["items"]
        return {"clients": snapshot["clients"], "channels": snapshot["channels"],
                "groups": [g for g in items if g.get("type") == "1"],  # 0 are templates, 2 query groups
                "members": groups["members"],
                "groups_names": {g["sgid"]: g.get("name", "") for g in items},
                "servername": groups["servername"], "slots": groups["slots"]}

    def not_connected(self):
        if self.bot.q is not None:
            hint = tr("Connected, the first data is on its way. The page reloads by itself.")
        else:
            hint = tr("The bot keeps trying every 60 seconds. The console says what exactly is wrong.")
            if self.is_admin():
                hint += " " + tr("You can change the TS server's address under Admin → Connection.")
        return (f"<section class=panel><div class=ph><h2>{tr('TS server not reachable')}</h2></div>"
                f"<p class=muted>{hint}</p></section>")

    @staticmethod
    def bar(share):
        """Dotted bar for shares (e.g. the way to the next rank)."""
        return dots_drawer(share)

    @staticmethod
    def paths(channels):
        """Channel ID -> path like “Bots/Music”, the way manage.json understands it."""
        after_id = {c["cid"]: c for c in channels}

        def path(c, depth=0):
            parent = after_id.get(c.get("pid"))
            name = c.get("channel_name", "")
            return f"{path(parent, depth + 1)}/{name}" if parent and depth < 20 else name
        return {c["cid"]: path(c) for c in channels if not is_spacer(c.get("channel_name", ""))}

    def peak(self):
        return max(self.bot.history, key=lambda p: p[1], default=None)

    def rank_icons(self):
        """server group ID of every rank group -> its badge."""
        return {str(st["sgid"]): self.bot.rank_image(i) for i, st in enumerate(self.bot.s["ranks"].get("levels") or [])
                if st.get("sgid")}

    def groups_icon(self, sgid, name):
        """
        Ranks have their own badge. All other groups their icon from TeamSpeak if the bot has it (Bot → Ranks),
        otherwise one matching the name.
        """
        items = (self.bot.groups_state or {}).get("items") or []
        icon_id = next((g.get("iconid") for g in items if g.get("sgid") == sgid), None)
        return self.rank_icons().get(sgid) or ts_icon(icon_id) or icon_for(name, GROUPS_ICONS, "guest")


# Names of the website certificate up to 1.0.1. Newer ones carry the address of the website instead of a name, so
# nothing in the browser shows which software runs here.
OLD_CERT_NAMES = ("TS Verwaltung", "TS6Hambot")


def own_cert_file(path):
    """File with the fingerprint of the certificate the bot made itself (next to web_cert.pem)."""
    return os.path.splitext(path)[0] + ".own"


def cert_is_own(path, info):
    """Made by the bot: fingerprint remembered when creating it, or self-signed with a name of older versions."""
    try:
        with open(own_cert_file(path), encoding="ascii") as f:
            if f.read().strip() == fingerprint_from_file(path):
                return True
    except (OSError, ValueError, IndexError):
        pass
    subject = dict(x[0] for x in info.get("subject", ()))
    return info.get("subject") == info.get("issuer") and subject.get("commonName") in OLD_CERT_NAMES


def cert_needs_renewal(path):
    """
    True for the bot's own website certificate if it runs out within 30 days or has no subjectAltName (made by versions
    before 1.0.2, 10 years without SAN). A certificate the admin put there is never touched.
    """
    try:
        info = ssl._ssl._test_decode_cert(path)
    except (AttributeError, OSError, ValueError, ssl.SSLError):
        return False
    if not cert_is_own(path, info):
        return False
    try:
        left = ssl.cert_time_to_seconds(info["notAfter"]) - time.time()
    except (KeyError, ValueError):
        return True
    return left < 30 * 86400 or not info.get("subjectAltName")


def cert_names(settings):
    """
    Names and addresses for the website certificate: the entered address first (it also becomes the certificate's
    name), then localhost and this computer's IP.
    """
    from ..query import own_ip
    address = str((settings or {}).get("website", {}).get("address") or os.environ.get("HAMBOT_ADDRESS") or "").strip()
    host = urllib.parse.urlsplit(address if "//" in address else "//" + address).hostname if address else ""
    names = [host or "", "localhost", "127.0.0.1", "::1", own_ip() or ""]
    return [n for n in dict.fromkeys(names) if n]


def https_kontext(settings=None):
    """
    Own certificate for https. At the first start the bot creates it itself (hambot/certificate.py, without openssl) and
    puts it in the data folder. It is self-signed: the browser warns once at the first visit, it is encrypted anyway.
    Compare the fingerprint in the console with the one in the browser, then it is surely your own.
    """
    cert = os.path.join(DATA_FOLDER, "web_cert.pem")
    keyname = os.path.join(DATA_FOLDER, "web_key.pem")
    try:
        renew = os.path.exists(cert) and cert_needs_renewal(cert)
        if renew or not (os.path.exists(cert) and os.path.exists(keyname)):
            names = cert_names(settings)
            # Named after the address of the website (otherwise localhost), not after the bot.
            text_cert, text_key, own = generate_cert(name=names[0], alt_names=names)
            write(keyname, text_key, secret=True)
            write(cert, text_cert)
            write(own_cert_file(cert), own + "\n")
            log(tr_bot("Certificate for https renewed: the browser asks once more, compare the new fingerprint.")
                if renew else tr_bot("Certificate for https created (web_cert.pem and web_key.pem)."))
        kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        kontext.minimum_version = ssl.TLSVersion.TLSv1_2
        kontext.load_cert_chain(cert, keyname)
        return kontext, fingerprint_from_file(cert)
    except (OSError, ValueError, IndexError, ssl.SSLError) as err:
        log(tr_bot("Certificate for https does not work ({error}).", error=err))
        return None, ""


def web_port(settings):
    """
    Port of the website: HAMBOT_PORT, otherwise SERVER_PORT (Pterodactyl), otherwise website → port, otherwise 8443.
    """
    for source in (os.environ.get("HAMBOT_PORT"), os.environ.get("SERVER_PORT"), settings["website"].get("port"), 8443):
        if str(source or "").strip().isdigit() and 0 < int(source) < 65536:
            return int(source)
    return 8443


def start_website(bot, settings):
    """Starts the website. Returns a dict for the block in the console: port, https, fingerprint, error."""
    port = web_port(settings)
    Website.bot = bot
    if settings["website"].get("https"):
        kontext, fingerprint = https_kontext(settings)
        if kontext is None:
            # No website without https: passwords and the API key must never travel unencrypted through the network.
            return {"port": port, "https": True, "fingerprint": "",
                    "error": tr("No certificate for https. Delete web_cert.pem and "
                                 "web_key.pem and restart the bot, then it creates new ones.")}
        try:
            server = WebServer((os.environ.get("HAMBOT_BIND") or "0.0.0.0", port), Website)
        except OSError as err:
            return {"port": port, "https": True, "fingerprint": fingerprint,
                    "error": tr("Port {port} is in use or not allowed ({strerror}). Choose another port with "
                                 "HAMBOT_PORT.", port=port, strerror=err.strerror or err)}
        # The handshake only runs in the thread of the request, so a slow visitor does not hold up everyone.
        server.socket = kontext.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        Website.https = True
    else:
        # "https": false is only for testing on the own computer: then reachable only from this computer.
        server = WebServer(("127.0.0.1", port), Website)
        fingerprint = ""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return {"port": port, "https": bool(settings["website"].get("https")), "fingerprint": fingerprint, "error": ""}
