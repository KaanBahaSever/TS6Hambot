"""Der Webserver des Dashboards: Anmeldung, Aktionen und das Gerüst der Seiten."""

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

from ..common import DATEN_ORDNER, ereignis, log, save_settings
from ..query import QueryError
from ..helpers import find_channel, ist_spacer
from ..icons import ICONS
from ..certificate import fingerabdruck_aus_datei, schreiben, zertifikat_erzeugen
from .accounts import (
    AKTION_RECHT, BLIND_HASH, einmal_code_einloesen, einmal_code_offen, FEHLVERSUCHE, passwort_hash, passwort_pruefen,
    sieht_wie_code, SITZUNG_STUNDEN, SITZUNGEN, SPERRE
)
from .layout import (
    e, GRUPPEN_ICONS, icon, icon_fuer, im_menue, li, MENUE, menue_gruppe, MONATE, punkte_leiste, SCHRIFT_DATEIEN, seite, SEITEN,
    SEITEN_PFADE, SKRIPT, stil_datei, SVG_ICONS, ts_icon, uhrzeit,
    WOCHENTAGE
)
from .overview import UebersichtSeiten
from .channels import ChannelSeiten
from .game_servers import SpieleSeiten
from .groups import GruppenSeiten
from .settings import EinstellungenSeiten
from .ranks import RaengeSeiten
from .group_wizard import GruppenAssistent
from .colors import FarbSeiten, logo
from .security import SicherheitSeiten
from .components import BausteineSeiten
from .features import FunktionenSeiten
from .twitch_page import TwitchSeiten
from .admin import VerwaltungSeiten
from .ts_link import TsVerknuepfung
from .setup import EinrichtungSeiten
from .. import i18n
from ..i18n import tr, tr_bot
from .game_drawer import SpieleLeiste

# Netze von Cloudflare (https://www.cloudflare.com/ips/). Läuft die Domain über Cloudflare (orangene Wolke), kommen alle
# Anfragen von dort, und die echte Adresse des Besuchers steht im Kopf CF-Connecting-IP. Nur von diesen Netzen zählt der
# Kopf, sonst könnte ihn jeder selbst mitschicken und so die Sperre nach Fehlversuchen umgehen.
CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22", "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32",
    "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32")]


# Frühere deutsche Adressen der Seiten -> neue (Weiterleitung für alte Lesezeichen)
ALTE_ADRESSEN = {"/statistik": "/statistics", "/aktivitaet": "/activity", "/gruppen": "/groups", "/spieleserver": "/game-servers",
                 "/funktionen": "/features", "/musikbot": "/music-bot", "/raenge": "/ranks", "/sicherheit": "/security",
                 "/konten": "/accounts", "/verbindung": "/connection", "/konto": "/account", "/bausteine": "/components",
                 "/einstellungen": "/settings"}


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    # Unter Windows ließe SO_REUSEADDR einen zweiten Bot still auf denselben Port, dann antwortet der falsche.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, client_address):
        pass  # abgebrochene Verbindungen oder http auf dem https-Port nicht in die Konsole schreiben


class Webseite(FunktionenSeiten, TwitchSeiten, VerwaltungSeiten, TsVerknuepfung, EinrichtungSeiten, SpieleLeiste, UebersichtSeiten, ChannelSeiten, SpieleSeiten, GruppenSeiten, GruppenAssistent, EinstellungenSeiten,
               RaengeSeiten, FarbSeiten, SicherheitSeiten, BausteineSeiten, BaseHTTPRequestHandler):
    bot = None
    https = False
    timeout = 30    # langsame oder hängende Verbindungen nach 30 Sekunden schließen
    konto = None    # wer gerade angemeldet ist (pro Anfrage)

    def log_message(self, *args):
        pass  # Zugriffe nicht in die Konsole schreiben

    def version_string(self):
        return "TS-Verwaltung"  # statt „BaseHTTP/0.6 Python/3.x“: keine Versionsnummern für Angreifer

    def besucher_ip(self):
        """Adresse des Besuchers. Über Cloudflare die echte, nicht die von Cloudflare (die teilen sich viele)."""
        ip = self.client_address[0]
        echt = (self.headers.get("CF-Connecting-IP") or "").strip()
        try:
            if echt and any(ipaddress.ip_address(ip) in netz for netz in CLOUDFLARE):
                return str(ipaddress.ip_address(echt))
        except ValueError:
            pass
        return ip

    # --- Konten und Sitzung ---

    def konten(self):
        return self.bot.s["webseite"].setdefault("konten", [])

    def finde_konto(self, name):
        name = str(name).strip().lower()
        return next((k for k in self.konten() if str(k.get("name", "")).lower() == name), None)

    def darf(self, recht):
        k = self.konto
        return bool(k) and (bool(k.get("admin")) or recht in (k.get("rechte") or []))

    def ist_admin(self):
        return bool(self.konto and self.konto.get("admin"))

    def sitzung(self):
        """
        Gibt (Token, Sitzungsdaten) zurück und setzt self.konto. Wurde das Konto gelöscht oder sein
        Passwort geändert, gilt die Sitzung nicht mehr.
        """
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie["sitzung"].value if "sitzung" in cookie else ""
        with SPERRE:
            daten = SITZUNGEN.get(token)
            konto = self.finde_konto(daten["name"]) if daten else None
            if daten and daten["bis"] > time.time() and konto and konto.get("stand", 0) == daten["stand"]:
                self.konto = konto
                i18n.setzen(konto.get("sprache", ""))   # eigene Sprache des Kontos, sonst die des Bots
                return token, daten
            SITZUNGEN.pop(token, None)
        return None, None

    def passwort_bestaetigen(self, passwort):
        """
        Das eigene Passwort für heikle Änderungen (Passwort, TS-Server, Panels, Ränge zurücksetzen). Fehlversuche zählen
        wie bei der Anmeldung pro Konto: Nach 10 in 15 Minuten geht 15 Minuten nichts, auch nicht mit dem richtigen.
        """
        from .accounts import passwort_pruefen
        schluessel = "konto:" + str(self.konto.get("name", "")).lower()
        jetzt = time.time()
        with SPERRE:
            versuche = [t for t in FEHLVERSUCHE.get(schluessel, []) if jetzt - t < 900]
            FEHLVERSUCHE[schluessel] = versuche
        if len(versuche) < 10 and passwort_pruefen(passwort, self.konto.get("hash")):
            return True
        with SPERRE:
            FEHLVERSUCHE.setdefault(schluessel, []).append(jetzt)
        log(tr_bot("Website: {name} entered a wrong password when confirming.", name=self.konto.get("name")))
        time.sleep(1)
        return False

    def antwort(self, code, body="", headers=(), typ="text/html; charset=utf-8"):
        self.gesendet = True
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if self.https:
            # Der Browser merkt sich ein Jahr lang: diese Seite nur mit https öffnen, nie mehr unverschlüsselt.
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        # Skripte und Styles nur als eigene Dateien (/script.js, /style.css), nichts im HTML selbst: Schmuggelt jemand doch Code in die Seite,
        # führt der Browser ihn nicht aus.
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
                         "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in headers:
            self.send_header(key, value)
        if not any(key == "Cache-Control" for key, _ in headers):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def weiter(self, headers=(), ziel="/"):
        self.antwort(303, "", [("Location", ziel)] + list(headers))

    def zurueck(self):
        """Nach einer Aktion zurück auf die Seite, von der sie kam."""
        teile = urllib.parse.urlsplit(self.headers.get("Referer", ""))
        if teile.path not in SEITEN_PFADE:
            return "/"
        # Nur wenige, geprüfte Teile der Adresse übernehmen: den offenen Bereich (?teil=…) und auf der Seite Gruppen
        # die offene Liste zum Hinzufügen (?plus=Gruppe, Suche, Filter), damit man gleich die Nächste aufnehmen kann.
        werte = urllib.parse.parse_qs(teile.query)
        teil = (werte.get("teil") or [""])[0]
        behalten = {"teil": teil} if teil.replace("_", "").isalpha() else {}
        ansicht = (werte.get("view") or [""])[0]
        if ansicht in ("permissions", "all", "hierarchy"):
            behalten["ansicht"] = ansicht
        mehr = (werte.get("more") or [""])[0]
        if teile.path == "/groups" and mehr.isdigit():
            return f"/groups?more={mehr}#mehr"
        plus = (werte.get("plus") or [""])[0]
        if teile.path == "/groups" and plus.isdigit():
            behalten["plus"] = plus
            such = re.sub(r"[\x00-\x1f]", "", (werte.get("q") or [""])[0])[:30]
            if such:
                behalten["q"] = such
            if (werte.get("f") or [""])[0] in ("on", "off"):
                behalten["f"] = werte["f"][0]
        ziel = teile.path + ("?" + urllib.parse.urlencode(behalten) if behalten else "")
        return ziel + ("#plus" if "plus" in behalten else "")

    @staticmethod
    def fehlgeschlagen(text):
        """Ob eine Rückmeldung nach einem Fehler klingt (dann bleibt die Seitenleiste offen)."""
        return i18n.beginnt_wie(text, ("Not ", "Please", "Your password", "The API key", "The port", "The fingerprint",
                                           "The address", "The name", "The key", "The script", "The hours", "The channels",
                                           "Unknown", "This ", "A real", "A game", "A panel", "With “", "Without a", "No ",
                                           "I don't", "I don’t", "TS server not", "To create", "Two "))

    def gleiche_herkunft(self):
        """
        Formulare dürfen nur von dieser Seite selbst kommen. Schützt davor, dass eine fremde Webseite im
        Browser eines Angemeldeten heimlich Knöpfe drückt.
        """
        herkunft = self.headers.get("Origin") or self.headers.get("Referer") or ""
        return bool(herkunft) and urllib.parse.urlsplit(herkunft).netloc == self.headers.get("Host", "")

    # --- Anfragen ---

    def handle(self):
        """Kommt auf dem https-Port eine unverschlüsselte Anfrage, leitet die Seite auf https um."""
        if self.https and isinstance(self.request, ssl.SSLSocket):
            try:
                erstes = socket.socket.recv(self.request, 1, socket.MSG_PEEK)   # ohne TLS hineinschauen
            except OSError:
                return
            if not erstes:
                return
            if erstes[0] != 0x16:   # 0x16 = Beginn eines TLS-Handshakes
                return self.nach_https()
        super().handle()

    def nach_https(self):
        try:
            kopf = socket.socket.recv(self.request, 8192).decode("latin-1", "replace")
        except OSError:
            return
        teile = kopf.split("\r\n")
        pfad = (teile[0].split(" ") + ["", ""])[1]
        host = next((z.split(":", 1)[1].strip() for z in teile[1:] if z.lower().startswith("host:")), "")
        if not re.fullmatch(r"/[\w./?=&%-]{0,200}", pfad):
            pfad = "/"
        if not re.fullmatch(r"[\w.-]{1,253}(:\d{1,5})?|\[[0-9a-fA-F:]{2,45}\](:\d{1,5})?", host):
            antwort = b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        else:
            antwort = (f"HTTP/1.1 301 Moved Permanently\r\nLocation: https://{host}{pfad}\r\nContent-Length: 0\r\n"
                       f"Server: {self.version_string()}\r\nConnection: close\r\n\r\n").encode("latin-1")
        try:
            socket.socket.sendall(self.request, antwort)
        except OSError:
            pass
        self.close_connection = True

    def do_GET(self):
        self.sicher(self.anfrage_get)

    def do_POST(self):
        self.sicher(self.anfrage_post)

    def sicher(self, anfrage):
        """Ein Fehler im Bot zeigt dem Besucher nur eine kurze Meldung, die Einzelheiten stehen in der Konsole."""
        self.gesendet = False
        try:
            anfrage()
        except (ConnectionError, TimeoutError, ssl.SSLError):
            pass
        except Exception:
            log(tr_bot("Website: Error at {path}, details:", path=self.path.split("?")[0][:80]))
            log(traceback.format_exc().rstrip())
            if not self.gesendet:
                self.antwort(500, seite(tr("Error"), "<p>" + tr("Something went wrong. The bot's console says what "
                                                                 "exactly.") + "</p>"))

    def anfrage_get(self):
        i18n.setzen("")
        pfad = self.path.split("?")[0]
        if pfad in ALTE_ADRESSEN:   # Lesezeichen mit früheren deutschen Adressen
            rest = self.path[len(pfad):]
            return self.weiter(ziel=ALTE_ADRESSEN[pfad] + (rest if re.fullmatch(r"\?[\w=&%.-]{0,200}", rest) else ""))
        if pfad.startswith("/icon/") and pfad.endswith(".png") and pfad[6:-4] in ICONS:
            return self.antwort(200, ICONS[pfad[6:-4]], [("Cache-Control", "max-age=86400")],
                                typ="image/png")
        if pfad.startswith("/icon/") and pfad.endswith(".svg") and pfad[6:-4] in SVG_ICONS:
            return self.antwort(200, SVG_ICONS[pfad[6:-4]], [("Cache-Control", "max-age=86400")], typ="image/svg+xml")
        if pfad == "/style.css":
            return self.antwort(200, stil_datei()[0], [("Cache-Control", "max-age=86400")], typ="text/css; charset=utf-8")
        if pfad.startswith("/fonts/") and pfad[9:] in SCHRIFT_DATEIEN:
            return self.antwort(200, SCHRIFT_DATEIEN[pfad[9:]], [("Cache-Control", "max-age=31536000")], typ="font/woff2")
        if pfad == "/script.js":
            return self.antwort(200, SKRIPT, [("Cache-Control", "max-age=86400")], typ="text/javascript; charset=utf-8")
        if pfad not in SEITEN_PFADE:
            return self.antwort(404, seite(tr("Not found"), f"<p>{tr('Not found')}.</p>"))
        token, daten = self.sitzung()
        if not token:
            vergessen = "forgot" in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
            return self.antwort(200, self.login_seite(modus="vergessen" if vergessen else "login"))
        if (pfad == "/settings" or SEITEN[pfad][2]) and not self.ist_admin():
            return self.weiter()
        if pfad == "/settings":
            # Alte Adressen (Lesezeichen, Links im Log) auf die neuen Seiten umleiten
            teil = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("teil") or [""])[0]
            return self.weiter(ziel=self.einstellungen_ziel(teil))
        meldung, daten["meldung"] = daten.get("meldung"), ""
        self.antwort(200, self.dashboard(pfad, meldung, daten))

    def anfrage_post(self):
        i18n.setzen("")
        if not self.gleiche_herkunft():
            return self.antwort(403, tr("Not allowed."), typ="text/plain; charset=utf-8")
        if self.path == "/icons":
            return self.icons_hochladen()  # Dateien, größer als die anderen Formulare
        # Nur Zahlen von 0 bis 20000 annehmen: Bei -1 würde read() sonst bis zum Ende der Verbindung lesen.
        laenge = self.headers.get("Content-Length") or "0"
        laenge = min(int(laenge), 20000) if laenge.isdigit() else 0
        roh = urllib.parse.parse_qs(self.rfile.read(laenge).decode("utf-8", "replace"), keep_blank_values=True)
        form = {k: v[0] for k, v in roh.items()}
        if self.path == "/login":
            return self.login(form)
        if self.path == "/forgot":
            return self.vergessen(form)
        token, daten = self.sitzung()
        if not token:
            return self.weiter()
        if self.path == "/logout":
            with SPERRE:
                SITZUNGEN.pop(token, None)
            sicher = "; Secure" if self.https else ""
            return self.weiter([("Set-Cookie", f"sitzung=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/{sicher}")])
        if self.konto.get("neues_passwort") and self.path not in ("/account", "/setup"):
            return self.weiter()  # mit dem Start-Passwort geht erst mal nur: eigenes Passwort festlegen
        if self.path == "/setup" and self.ist_admin():
            daten["meldung"] = self.einrichtung_aendern(form, roh, daten)
            return self.weiter(ziel="/")
        if self.path == "/action":
            daten["meldung"] = self.aktion(form)
        elif self.path == "/settings" and self.ist_admin():
            daten["meldung"] = self.einstellungen_speichern(roh)
            # Auf den Seiten Funktionen bleibt die Kachel offen, die gerade gespeichert wurde.
            # Der Schalter allein klappt nichts auf, er springt nur zur Kachel.
            teil = (roh.get("teil") or [""])[0]
            schalter = teil == "schalten"
            if schalter:
                teil = (roh.get("was") or [""])[0]
            ziel = self.zurueck()
            # Hat es nicht geklappt, geht die Seitenleiste wieder auf, damit man die Eingaben nicht verliert.
            leiste = (roh.get("leiste") or [""])[0]
            if re.fullmatch(r"sl-[a-z]{2,20}", leiste) and self.fehlgeschlagen(daten["meldung"]):
                ziel += ("&" if "?" in ziel else "?") + "offen=" + leiste
            return self.weiter(ziel=ziel)
        elif self.path == "/accounts" and self.ist_admin():
            daten["meldung"] = self.konten_aendern(roh, daten)
        elif self.path == "/groups" and self.ist_admin():
            daten["meldung"], ziel = self.gruppen_aendern(roh)
            return self.weiter(ziel=ziel)
        elif self.path == "/channels" and self.ist_admin():
            daten["meldung"], ziel = self.kanal_aendern(roh)
            return self.weiter(ziel=ziel)
        elif self.path == "/game-servers" and self.ist_admin():
            daten["meldung"] = self.spieleserver_aendern(roh)
            leiste = (roh.get("leiste") or [""])[0]
            if re.fullmatch(r"sl-[a-z0-9]{2,20}", leiste) and self.fehlgeschlagen(daten["meldung"]):
                ziel = self.zurueck()
                return self.weiter(ziel=ziel + ("&" if "?" in ziel else "?") + "offen=" + leiste)
        elif self.path == "/game-servers/query":
            # Fragen des Assistenten (Serverliste, Adresse prüfen …): Antwort als JSON statt einer neuen Seite.
            if not self.ist_admin():
                return self.antwort(403, json.dumps({"ok": False, "text": tr("Admin only.")}), typ="application/json")
            return self.antwort(200, json.dumps(self.spiele_abfrage(roh), ensure_ascii=False),
                                typ="application/json; charset=utf-8")
        elif self.path == "/account":
            daten["meldung"] = self.passwort_aendern(form, daten)
        elif self.path == "/color":
            daten["meldung"] = self.farbe_aendern(form)
        self.weiter(ziel=self.zurueck())

    def login(self, form):
        ip = self.besucher_ip()
        name = form.get("name", "").strip()[:32]
        # Fehlversuche zählen pro Adresse und pro Kontoname, damit auch verteiltes Raten gebremst wird.
        schluessel = (ip, "konto:" + name.lower())
        now = time.time()
        with SPERRE:
            if len(FEHLVERSUCHE) > 2000:
                for alt in [k for k, v in FEHLVERSUCHE.items() if not v or now - v[-1] > 900]:
                    del FEHLVERSUCHE[alt]
            versuche = {k: [t for t in FEHLVERSUCHE.get(k, []) if now - t < 900] for k in schluessel}
            FEHLVERSUCHE.update(versuche)
        if len(versuche[ip]) >= 5 or len(versuche[schluessel[1]]) >= 10:
            return self.antwort(429, self.login_seite(tr("Too many failed attempts. Please try again in 15 minutes."), name))
        konto = self.anmelden_pruefen(name, form.get("passwort", ""))
        if konto is None:
            with SPERRE:
                for k in schluessel:
                    FEHLVERSUCHE.setdefault(k, []).append(now)
                ip_zu, konto_zu = len(FEHLVERSUCHE[ip]) == 5, len(FEHLVERSUCHE[schluessel[1]]) == 10
            # Fehlversuche in die Konsole, damit man merkt, wenn jemand Passwörter rät. Der Name kommt vom Besucher:
            # keine Steuerzeichen, sonst könnte er Zeilen in der Konsole vortäuschen. Nach der Sperre kommt nichts
            # mehr dazu, so bleibt die Konsole auch bei vielen Versuchen lesbar.
            sauber = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", name) or "(leer)"
            log(tr_bot("Website: Sign-in as “{name}” from {ip} failed.", name=sauber, ip=ip))
            if ip_zu or konto_zu:
                # Auch unter Aktivität, die sehen alle Konten. Die Adresse deshalb nur in der Konsole.
                wer = f"Adresse {ip}" if ip_zu else f"Konto „{sauber}“"
                log(tr_bot("Website: {who} locked for 15 minutes.", who=wer))
                ereignis(tr_bot("Website: Too many wrong passwords when signing in as “{account}”, locked for 15 "
                                "minutes.", account=sauber), konsole=False)
            time.sleep(1)
            return self.antwort(401, self.login_seite(tr("Wrong name or password."), name))
        token = secrets.token_urlsafe(32)
        with SPERRE:
            for alt in [t for t, d in SITZUNGEN.items() if d["bis"] < now]:
                del SITZUNGEN[alt]
            SITZUNGEN[token] = {"bis": now + SITZUNG_STUNDEN * 3600, "meldung": "", "name": konto["name"],
                                "stand": konto.get("stand", 0)}
        log(tr_bot("Website: {name} signed in.", name=konto["name"]))
        sicher = "; Secure" if self.https else ""
        self.weiter([("Set-Cookie", f"sitzung={token}; HttpOnly; SameSite=Strict; Path=/; "
                                    f"Max-Age={SITZUNG_STUNDEN * 3600}{sicher}")])

    def anmelden_pruefen(self, name, passwort):
        """Gibt das Konto zurück, wenn Name und Passwort (oder ein Einmal-Code aus der Konsole) stimmen, sonst None."""
        w = self.bot.s["webseite"]
        # Einmal-Code aus der Konsole: erste Anmeldung oder Passwort vergessen. Nur Eingaben, die wie ein Code aussehen,
        # zählen als Versuch, sonst würde ein vertipptes Passwort den Code aufbrauchen.
        if sieht_wie_code(passwort) and einmal_code_offen():
            ok, eintrag = einmal_code_einloesen(name, passwort)
            if ok:
                erststart = eintrag.get("zweck") == "erststart"
                with SPERRE:
                    konto = self.finde_konto(eintrag["name"])
                    if konto is None and erststart:
                        konto = {"name": eintrag["name"], "rechte": [], "stand": 0, "admin": True}
                        self.konten().append(konto)
                    if konto is not None:
                        # Neuer Stand meldet alle anderen Geräte ab. Ein Zufalls-Hash, bis das eigene Passwort steht.
                        konto.update(hash=passwort_hash(secrets.token_urlsafe(24)), stand=konto.get("stand", 0) + 1,
                                     neues_passwort=True)
                        save_settings(self.bot.s)
                if konto is not None:
                    ereignis(tr_bot("Website: First sign-in with the one-time code.") if erststart else
                             tr_bot("Website: “{name}” signed in with a one-time code, all other devices are signed "
                                    "out.", name=konto['name']))
                    return konto
        admin_name = str(w.get("admin_name") or "admin")
        klartext = str(w.get("passwort") or "")
        # Ein Passwort in manage.json setzt das Passwort des Admins (erste Anmeldung oder Passwort vergessen).
        # Nach der ersten Anmeldung damit steht es nur noch als Hash drin.
        if klartext and name.lower() == admin_name.lower() and hmac.compare_digest(passwort.encode(), klartext.encode()):
            with SPERRE:
                konto = self.finde_konto(admin_name)
                if konto is None:
                    konto = {"name": admin_name, "rechte": [], "stand": 0}
                    self.konten().append(konto)
                # Das Start-Passwort stand in der Konsole: gleich nach der Anmeldung ein eigenes festlegen (Einrichtung).
                konto.update(admin=True, hash=passwort_hash(passwort), stand=konto.get("stand", 0) + 1,
                             neues_passwort=True)
                w["passwort"] = ""
                save_settings(self.bot.s)
            log(tr_bot("Admin password applied. It is now only stored encrypted in manage.json."))
            return konto
        with SPERRE:
            konto = self.finde_konto(name)
        if konto and passwort_pruefen(passwort, konto.get("hash")):
            return konto
        if not konto:
            passwort_pruefen(passwort, BLIND_HASH)
        return None

    def aktion(self, form):
        was = form.get("was")
        recht = AKTION_RECHT.get(was)
        if recht is None:
            return tr("Unknown action.")
        if not self.darf(recht):
            return tr("You're not allowed to do that.")
        wer = self.konto["name"]
        befehle = {"server_start": "start", "server_neustart": "restart", "server_stopp": "stop"}
        if was in befehle:
            srv = next((s for s in self.bot.s["spieleserver"] if s.get("name") == form.get("server")), None)
            if srv is None:
                return tr("I don't know this game server.")
            return self.bot.server_befehl(srv, befehle[was], von=wer)

        q = self.bot.q
        if q is None:
            return tr("Not connected to the TS server.")
        name = form.get("name", "")
        nachricht = form.get("text", "").strip()
        ids = {k: form.get(k, "") for k in ("clid", "cid", "sgid", "cldbid")}
        gruppe = self.bot.gruppen.get(ids["sgid"], ids["sgid"])
        stand = self.bot.stand or {}
        try:
            if was == "verschieben" and ids["clid"].isdigit() and ids["cid"].isdigit():
                q.cmd("clientmove", {"clid": ids["clid"], "cid": ids["cid"]})
                text = f"{name} verschoben."
                # Gleich richtig anzeigen, nicht erst nach der nächsten Runde des Bots.
                for c in stand.get("clients", []):
                    if c["clid"] == ids["clid"]:
                        c["cid"] = ids["cid"]
            elif was == "musikbot_holen":
                m = self.bot.s["musikbot"]
                musikbot = next((c for c in stand.get("clients", []) if self.bot.ist_musikbot(c)), None)
                heimat = find_channel(stand.get("channels", []), m.get("heimat_channel"))
                if musikbot is None:
                    return tr("The music bot is not on the server right now.")
                if heimat is None:
                    return tr("I can't find the home channel “{home_channel}”.", home_channel=m.get('heimat_channel'))
                q.cmd("clientmove", {"clid": musikbot["clid"], "cid": heimat})
                musikbot["cid"] = heimat
                text = tr("Music bot brought back to {home_channel}.", home_channel=m.get('heimat_channel'))
            elif was in ("gruppe_geben", "gruppe_nehmen") and self.gruppe_gesperrt(ids["sgid"]):
                # Auch hier prüfen, nicht nur im Menü: Ein Formular lässt sich von Hand nachbauen.
                return self.gruppe_gesperrt(ids["sgid"])
            elif was == "gruppe_geben" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupaddclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} is now in the group {group}.", name=name, group=gruppe)
                self.bot.gruppen_zeit = 0
                # Gleich richtig anzeigen (z. B. „schon drin“ in der Liste zum „+“), nicht erst nach der nächsten Runde.
                liste = (self.bot.gruppen_stand or {}).get("mitglieder", {}).setdefault(ids["sgid"], [])
                if not any(str(m.get("cldbid")) == ids["cldbid"] for m in liste):
                    liste.append({"cldbid": ids["cldbid"], "client_nickname": name})
            elif was == "gruppe_nehmen" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupdelclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} is no longer in the group {group}.", name=name, group=gruppe)
                self.bot.gruppen_zeit = 0
                liste = (self.bot.gruppen_stand or {}).get("mitglieder", {}).get(ids["sgid"])
                if liste is not None:
                    liste[:] = [m for m in liste if str(m.get("cldbid")) != ids["cldbid"]]
            elif was in ("anstupsen", "anschreiben") and not nachricht:
                return tr("Please type a message first.")
            elif was == "anstupsen" and ids["clid"].isdigit():
                q.cmd("clientpoke", {"clid": ids["clid"], "msg": nachricht[:100]})  # TeamSpeak erlaubt hier nur 100 Zeichen
                text = f"{name} angestupst."
            elif was == "anschreiben" and ids["clid"].isdigit():
                q.cmd("sendtextmessage", {"targetmode": 1, "target": ids["clid"], "msg": nachricht[:1000]})
                text = tr("Message sent to {name}.", name=name)
            elif was in ("kick_channel", "kick_server") and ids["clid"].isdigit():
                # reasonid 4: aus dem Channel (landet im Standard-Channel), 5: vom Server
                q.cmd("clientkick", {"clid": ids["clid"], "reasonid": 4 if was == "kick_channel" else 5})
                text = tr("{name} kicked from the channel.", name=name) if was == "kick_channel" else tr("{name} kicked from the server.", name=name)
            else:
                return tr("Unknown action.")
        except QueryError as err:
            return tr("That didn't work: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=wer, content=text))
        return text

    # --- Seiten ---

    def login_seite(self, fehler="", name="", modus="login"):
        """Anmelden, „Passwort vergessen“ (Code per TS-Nachricht oder Konsole) und „Code geschickt“."""
        hinweis = f"<p class=err>{e(fehler)}</p>" if fehler else ""
        kopf = f"{icon(logo(self.standard_farbe()))}"
        ts_an = self.bot.s["sicherheit"].get("ts_reset", True)
        konsole = "<p class=hint>" + tr("Type <code>reset-password</code> into the bot's console, the code shows up "
                                        "below.") + "</p>"
        if modus == "vergessen":
            ts = (f"<form method=post action=/forgot class=lg-weg><b>{tr('By TeamSpeak message')}</b>"
                  f"<small class=muted>{tr('Account is linked and you are online in TeamSpeak.')}</small>"
                  f"<input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' aria-label='{tr('Name')}' "
                  f"autocomplete=username required autofocus><button class='btn primary wide'>{tr('Send code')}</button>"
                  f"</form>" if ts_an else "")
            inhalt = (f"<h1>{tr('Forgot password')}</h1><p class=muted>{tr('The code works once, for 15 minutes.')}</p>{ts}"
                      f"<div class=lg-weg><b>{tr('From the bot’s console')}</b>{konsole}</div>"
                      f"<a class='btn leise wide' href=/>{tr('Back to sign in')}</a>")
        else:
            gesendet = modus == "gesendet"
            titel = tr("Enter code") if gesendet else tr("TS Admin")
            unter = (tr("If the account is linked and you are online, you now have a message.") if gesendet else
                     tr("Sign in with your account."))
            feld = tr("Code from the message") if gesendet else tr("Password")
            unten = (f"<a class='linkknopf' href=/?forgot>{tr('No message? Other way')}</a>" if gesendet else
                     f"<a class='linkknopf' href=/?forgot>{tr('Forgot password?')}</a>")
            inhalt = (f"<h1>{titel}</h1><p class=muted>{unter}</p>"
                      f"<form method=post action=/login><input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' "
                      f"aria-label='{tr('Name')}' autocomplete=username required{'' if name else ' autofocus'}>"
                      f"<input type={'text' if gesendet else 'password'} name=passwort placeholder='{feld}' aria-label='{feld}' "
                      f"autocomplete={'one-time-code' if gesendet else 'current-password'} required{' autofocus' if name else ''}>"
                      f"<button class=\"btn primary wide\">{tr('Sign in')}</button></form>{hinweis}<p class=lg-fuss>{unten}</p>")
        return seite(tr("TS Admin"), f"<div class=login><div class='panel hl'>{kopf}{inhalt}</div></div>",
                     farbe=self.standard_farbe())

    @staticmethod
    def einstellungen_ziel(teil):
        """Wo ein Bereich der früheren Seite Einstellungen jetzt steht."""
        if teil == "musikbot":
            return "/music-bot#f-musikbot"
        if teil in ("afk", "begruessung", "raeume", "neue_channels"):
            return f"/features?teil={teil}#f-{teil}"
        return {"raenge": "/ranks", "twitch": "/twitch", "koeder": "/security", "ts_server": "/connection",
                "bot_name": "/connection"}.get(teil, "/features")

    def seitenleiste(self, pfad, daten):
        """Links: Logo, der TS-Server, das Menü in Gruppen (aufklappbar), unten Mein Konto und Abmelden."""
        admin = self.ist_admin()
        gruppen = []
        for gruppe, ic, nur_admin, liste in MENUE:
            if nur_admin and not admin:
                continue
            liste = [x for x in liste if im_menue(x, admin)]
            aktiv = any(x[0] == pfad for x in liste)
            links = "".join(f"<a class='nav{' on' if p == pfad else ''}' href='{p}'{' aria-current=page' if p == pfad else ''}>"
                            f"{li(i)}<span>{tr(text)}</span></a>" for p, i, text, *_ in liste)
            marke = "<span class=badge>Admin</span>" if nur_admin else ""
            gruppen.append(f"<details class='grp{' hat-aktiv' if aktiv else ''}' data-grp='{e(gruppe)}' open>"
                           f"<summary>{li(ic)}<span>{tr(gruppe)}</span>{marke}{li('rechts', 'chev')}</summary>"
                           f"<div class=kids>{links}</div></details>")
        if daten:
            menschen = sum(1 for c in daten["clients"] if self.bot.ist_mensch(c))
            status = "<span class='dot good'></span>" + tr("connected · {n} online", n=menschen)
            servername = daten["servername"]
        else:
            status, servername = "<span class='dot bad'></span>" + tr("not connected"), "TS-Server"
        buchstabe = next((ch for ch in servername if ch.isalnum()), "T").upper()
        name = self.konto["name"]
        ich = next((ch for ch in name if ch.isalnum()), "?").upper()
        return (f"<aside class=side id=seitenleiste><a class=brand href=/>{icon(logo(self.farbe()))}<b>{tr('TS Admin')}</b></a>"
                f"<div class=srv><span class=sq>{e(buchstabe)}</span><div><b>{e(servername)}</b><small>{status}</small></div></div>"
                f"<nav aria-label='{tr('Menu')}'>{''.join(gruppen)}</nav>"
                f"<div class=side-ende>"
                f"<div class='me{' on' if pfad == '/account' else ''}'><a href=/account><span class='av weiss'>{e(ich)}</span>"
                f"<span><b>{e(name)}</b><small>{tr('My account')} · {'Admin' if admin else tr('Friend')}</small></span></a>"
                f"<form method=post action=/logout><button class=ibtn title='{tr('Sign out')}' aria-label='{tr('Sign out')}'>{li('raus')}"
                f"</button></form></div></div></aside>")

    def dashboard(self, pfad, meldung, sitzung):
        daten = self.server_daten()
        if self.ist_admin():
            schritt = self.einrichtung_schritt()
            if schritt:
                return self.einrichtung_seite(schritt, meldung, sitzung)   # Einrichtung in 5 Schritten, eigene Seite
        # Nach einem Einmal-Code (auch bei Freunden) zuerst ein eigenes Passwort festlegen.
        einrichtung = (1, self.erstes_passwort_formular()) if self.konto.get("neues_passwort") else None
        if einrichtung:
            schritt, inhalt = einrichtung
            titel, gruppe = tr("Own password"), tr("My account")
        else:
            titel = tr(SEITEN[pfad][0])
            gruppe = tr(menue_gruppe(pfad, self.ist_admin()))
            teile = {"/": self.uebersicht, "/statistics": self.statistik_seite, "/activity": self.aktivitaet_seite,
                     "/channels": self.channels_seite, "/groups": self.gruppen_seite, "/game-servers": self.spiele_seite,
                     "/music-bot": self.musikbot_seite, "/features": self.funktionen_seite,
                     "/ranks": self.raenge_seite, "/twitch": self.twitch_seite, "/security": self.sicherheit_seite,
                     "/connection": self.verbindung_seite, "/components": self.bausteine_seite}
            if pfad == "/accounts":
                inhalt = self.konten_seite(sitzung)
            elif pfad == "/account":
                inhalt = self.konto_seite()
            else:
                inhalt = teile[pfad](daten)
        jetzt = time.localtime()
        datum = tr("{day}, {month} {date}", day=tr(WOCHENTAGE[jetzt.tm_wday])[:2], date=jetzt.tm_mday,
                   month=tr(MONATE[jetzt.tm_mon - 1]))
        live = (f"<span class=live><span class='dot good'></span>{tr('connected')}</span>" if daten else
                f"<span class='live bad'><span class='dot bad'></span>{tr('not connected')}</span>")
        kopf = (f"<header class=kopf><label for=menue class='ibtn mobil' aria-label='{tr('Open menu')}'>{li('menue')}</label>"
                f"<div class=titel><span class=crumb>{e(gruppe)}</span><h1>{e(titel)}</h1></div>"
                f"<div class=meta><span>{datum}</span>{live}</div></header>")
        toast = f"<div class=toast role=status>{e(meldung)}</div>" if meldung else ""
        # Das Kästchen „menue“ klappt auf dem Handy die Seitenleiste auf, ganz ohne Skript.
        return seite(f"{titel} · {tr('TS Admin')}",
                     f"<input type=checkbox id=menue class=menue-an aria-hidden=true tabindex=-1>"
                     f"<div class=app>{self.seitenleiste(pfad, daten)}<label for=menue class=menue-zu aria-hidden=true></label>"
                     f"<main>{self.verbindung_hinweis()}{self.update_band()}{kopf}{inhalt}</main></div>{toast}", SKRIPT,
                     farbe=self.farbe())

    def verbindung_hinweis(self):
        """Nach einer Minute ohne TS-Server ein Band oben: Vielleicht hat sich die interne Adresse geändert."""
        v = self.bot.verbindung
        if v["verbunden"] or time.time() - v["seit"] < 60 or (self.ist_admin() and self.einrichtung_schritt()):
            return ""
        if self.ist_admin():
            weiter = tr("Did the internal address change? <a href='/connection'>Enter the new one under Admin → "
                        "Connection</a>.")
        else:
            weiter = tr("Tell the admin, maybe the TS server's address changed.")
        return (f"<div class=warnband>{tr('No connection to the TS server since {time}: {reason}', time=uhrzeit(v['seit']), reason=e(v['grund']))} "
                f"{weiter}</div>")

    def server_daten(self):
        """
        Die Seite fragt den TS-Server nicht selbst, sondern zeigt, was der Bot zuletzt geholt hat (höchstens
        ein paar Sekunden alt). Sonst würden viele Seitenaufrufe den Flood-Schutz des TS-Servers auslösen.
        """
        stand, gruppen = self.bot.stand, self.bot.gruppen_stand
        if not stand or not gruppen:
            return None
        liste = gruppen["liste"]
        return {"clients": stand["clients"], "channels": stand["channels"],
                "gruppen": [g for g in liste if g.get("type") == "1"],  # 0 sind Vorlagen, 2 Query-Gruppen
                "mitglieder": gruppen["mitglieder"],
                "gruppen_namen": {g["sgid"]: g.get("name", "") for g in liste},
                "servername": gruppen["servername"], "slots": gruppen["slots"]}

    def nicht_verbunden(self):
        if self.bot.q is not None:
            hinweis = tr("Connected, the first data is on its way. The page reloads by itself.")
        else:
            hinweis = tr("The bot keeps trying every 60 seconds. The console says what exactly is wrong.")
            if self.ist_admin():
                hinweis += " " + tr("You can change the TS server's address under Admin → Connection.")
        return (f"<section class=panel><div class=ph><h2>{tr('TS server not reachable')}</h2></div>"
                f"<p class=muted>{hinweis}</p></section>")

    @staticmethod
    def balken(anteil):
        """Gepunktete Leiste für Anteile (z. B. Weg bis zum nächsten Rang)."""
        return punkte_leiste(anteil)

    @staticmethod
    def pfade(channels):
        """Channel-ID -> Pfad wie „Bots/Musik“, so wie ihn manage.json versteht."""
        nach_id = {c["cid"]: c for c in channels}

        def pfad(c, tiefe=0):
            eltern = nach_id.get(c.get("pid"))
            name = c.get("channel_name", "")
            return f"{pfad(eltern, tiefe + 1)}/{name}" if eltern and tiefe < 20 else name
        return {c["cid"]: pfad(c) for c in channels if not ist_spacer(c.get("channel_name", ""))}

    def hoechststand(self):
        return max(self.bot.verlauf, key=lambda p: p[1], default=None)

    def rang_icons(self):
        """Servergruppen-ID jeder Rang-Gruppe -> ihr Abzeichen."""
        return {str(st["sgid"]): self.bot.rang_bild(i) for i, st in enumerate(self.bot.s["raenge"].get("stufen") or [])
                if st.get("sgid")}

    def gruppen_icon(self, sgid, name):
        """
        Ränge haben ihr eigenes Abzeichen. Alle anderen Gruppen ihr Icon aus dem TeamSpeak, wenn der Bot es hat
        (Bot → Ränge), sonst eins passend zum Namen.
        """
        liste = (self.bot.gruppen_stand or {}).get("liste") or []
        icon_id = next((g.get("iconid") for g in liste if g.get("sgid") == sgid), None)
        return self.rang_icons().get(sgid) or ts_icon(icon_id) or icon_fuer(name, GRUPPEN_ICONS, "guest")


def https_kontext():
    """
    Eigenes Zertifikat für https. Beim ersten Start erzeugt der Bot es selbst (hambot/zertifikat.py, ohne openssl)
    und legt es neben start.py. Es ist selbst ausgestellt: Der Browser warnt beim ersten Besuch einmal, verschlüsselt
    ist trotzdem. Den Fingerabdruck in der Konsole mit dem im Browser vergleichen, dann ist es sicher das eigene.
    """
    zert = os.path.join(DATEN_ORDNER, "web_cert.pem")
    schluessel = os.path.join(DATEN_ORDNER, "web_key.pem")
    try:
        if not (os.path.exists(zert) and os.path.exists(schluessel)):
            text_zert, text_schluessel, _ = zertifikat_erzeugen()
            schreiben(schluessel, text_schluessel, geheim=True)
            schreiben(zert, text_zert)
            log(tr_bot("Certificate for https created (web_cert.pem and web_key.pem)."))
        kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        kontext.minimum_version = ssl.TLSVersion.TLSv1_2
        kontext.load_cert_chain(zert, schluessel)
        return kontext, fingerabdruck_aus_datei(zert)
    except (OSError, ValueError, IndexError, ssl.SSLError) as err:
        log(tr_bot("Certificate for https does not work ({error}).", error=err))
        return None, ""


def web_port(settings):
    """Port der Webseite: HAMBOT_PORT, sonst SERVER_PORT (Pterodactyl), sonst webseite → port, sonst 8443."""
    for quelle in (os.environ.get("HAMBOT_PORT"), os.environ.get("SERVER_PORT"), settings["webseite"].get("port"), 8443):
        if str(quelle or "").strip().isdigit() and 0 < int(quelle) < 65536:
            return int(quelle)
    return 8443


def start_webseite(bot, settings):
    """
    Startet die Webseite. Gibt ein Dict für den Block in der Konsole zurück: port, https, fingerabdruck, fehler.
    """
    port = web_port(settings)
    Webseite.bot = bot
    if settings["webseite"].get("https"):
        kontext, fingerabdruck = https_kontext()
        if kontext is None:
            # Ohne https keine Webseite: Passwörter und der API-Key dürfen nie unverschlüsselt durchs Netz.
            return {"port": port, "https": True, "fingerabdruck": "",
                    "fehler": tr("No certificate for https. Delete web_cert.pem and "
                                 "web_key.pem and restart the bot, then it creates new ones.")}
        try:
            server = WebServer((os.environ.get("HAMBOT_BIND") or "0.0.0.0", port), Webseite)
        except OSError as err:
            return {"port": port, "https": True, "fingerabdruck": fingerabdruck,
                    "fehler": tr("Port {port} is in use or not allowed ({strerror}). Choose another port with "
                                 "HAMBOT_PORT.", port=port, strerror=err.strerror or err)}
        # Der Handshake läuft erst im Thread der Anfrage, damit ein langsamer Besucher nicht alle aufhält.
        server.socket = kontext.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        Webseite.https = True
    else:
        # "https": false ist nur zum Testen auf dem eigenen Rechner: dann nur von diesem Rechner aus erreichbar.
        server = WebServer(("127.0.0.1", port), Webseite)
        fingerabdruck = ""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return {"port": port, "https": bool(settings["webseite"].get("https")), "fingerabdruck": fingerabdruck, "fehler": ""}
