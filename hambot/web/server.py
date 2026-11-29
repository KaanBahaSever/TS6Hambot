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

from ..grundlagen import DATEN_ORDNER, ereignis, log, save_settings
from ..query import QueryError
from ..hilfen import find_channel, ist_spacer
from ..icons import ICONS
from ..zertifikat import fingerabdruck_aus_datei, schreiben, zertifikat_erzeugen
from .konten import (
    AKTION_RECHT, BLIND_HASH, einmal_code_einloesen, einmal_code_offen, FEHLVERSUCHE, passwort_hash, passwort_pruefen,
    sieht_wie_code, SITZUNG_STUNDEN, SITZUNGEN, SPERRE
)
from .aussehen import (
    e, GRUPPEN_ICONS, icon, icon_fuer, im_menue, li, MENUE, menue_gruppe, MONATE, punkte_leiste, SCHRIFT_DATEIEN, seite, SEITEN,
    SEITEN_PFADE, SKRIPT, stil_datei, SVG_ICONS, ts_icon, uhrzeit,
    WOCHENTAGE
)
from .uebersicht import UebersichtSeiten
from .channels import ChannelSeiten
from .spieleserver import SpieleSeiten
from .gruppen import GruppenSeiten
from .einstellungen import EinstellungenSeiten
from .raenge import RaengeSeiten
from .gruppen_assistent import GruppenAssistent
from .farben import FarbSeiten, logo
from .sicherheit import SicherheitSeiten
from .bausteine import BausteineSeiten
from .funktionen import FunktionenSeiten
from .twitch_seite import TwitchSeiten
from .verwaltung import VerwaltungSeiten
from .ts_verknuepfung import TsVerknuepfung
from .einrichtung import EinrichtungSeiten
from .. import sprache
from ..sprache import tr, tr_bot
from .spiele_leiste import SpieleLeiste

# Netze von Cloudflare (https://www.cloudflare.com/ips/). Läuft die Domain über Cloudflare (orangene Wolke), kommen alle
# Anfragen von dort, und die echte Adresse des Besuchers steht im Kopf CF-Connecting-IP. Nur von diesen Netzen zählt der
# Kopf, sonst könnte ihn jeder selbst mitschicken und so die Sperre nach Fehlversuchen umgehen.
CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18",
    "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22", "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32",
    "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32")]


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
                sprache.setzen(konto.get("sprache", ""))   # eigene Sprache des Kontos, sonst die des Bots
                return token, daten
            SITZUNGEN.pop(token, None)
        return None, None

    def passwort_bestaetigen(self, passwort):
        """
        Das eigene Passwort für heikle Änderungen (Passwort, TS-Server, Panels, Ränge zurücksetzen). Fehlversuche zählen
        wie bei der Anmeldung pro Konto: Nach 10 in 15 Minuten geht 15 Minuten nichts, auch nicht mit dem richtigen.
        """
        from .konten import passwort_pruefen
        schluessel = "konto:" + str(self.konto.get("name", "")).lower()
        jetzt = time.time()
        with SPERRE:
            versuche = [t for t in FEHLVERSUCHE.get(schluessel, []) if jetzt - t < 900]
            FEHLVERSUCHE[schluessel] = versuche
        if len(versuche) < 10 and passwort_pruefen(passwort, self.konto.get("hash")):
            return True
        with SPERRE:
            FEHLVERSUCHE.setdefault(schluessel, []).append(jetzt)
        log(tr_bot("Webseite: {name} hat beim Bestätigen ein falsches Passwort eingegeben.", name=self.konto.get("name")))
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
        # Skripte und Styles nur als eigene Dateien (/skript.js, /stil.css), nichts im HTML selbst: Schmuggelt jemand doch Code in die Seite,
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
        ansicht = (werte.get("ansicht") or [""])[0]
        if ansicht in ("rechte", "alle", "rangfolge", "einzeln"):
            behalten["ansicht"] = ansicht
        mehr = (werte.get("mehr") or [""])[0]
        if teile.path == "/gruppen" and mehr.isdigit():
            return f"/gruppen?mehr={mehr}#mehr"
        plus = (werte.get("plus") or [""])[0]
        if teile.path == "/gruppen" and plus.isdigit():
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
        return sprache.beginnt_wie(text, ("Nicht ", "Noch nicht", "Bitte", "Dein Passwort", "Der API-Key", "Der Port",
                                           "Der Fingerabdruck", "Die Adresse", "Unbekannt", "Diese ", "Eine echte",
                                           "Bei „", "Der Name", "Kein", "Dieses", "Einen", "Im Schlüssel",
                                           "Die Channels", "TS-Server nicht", "Zum Anlegen", "Ohne Panel", "Dein Passwort"))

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
            log(tr_bot("Webseite: Fehler bei {pfad}, Einzelheiten:", pfad=self.path.split("?")[0][:80]))
            log(traceback.format_exc().rstrip())
            if not self.gesendet:
                self.antwort(500, seite(tr("Fehler"), "<p>" + tr("Da ist etwas schiefgegangen. Was genau, steht in der "
                                                                  "Konsole des Bots.") + "</p>"))

    def anfrage_get(self):
        sprache.setzen("")
        pfad = self.path.split("?")[0]
        if pfad.startswith("/icon/") and pfad.endswith(".png") and pfad[6:-4] in ICONS:
            return self.antwort(200, ICONS[pfad[6:-4]], [("Cache-Control", "max-age=86400")],
                                typ="image/png")
        if pfad.startswith("/icon/") and pfad.endswith(".svg") and pfad[6:-4] in SVG_ICONS:
            return self.antwort(200, SVG_ICONS[pfad[6:-4]], [("Cache-Control", "max-age=86400")], typ="image/svg+xml")
        if pfad == "/stil.css":
            return self.antwort(200, stil_datei()[0], [("Cache-Control", "max-age=86400")], typ="text/css; charset=utf-8")
        if pfad.startswith("/schrift/") and pfad[9:] in SCHRIFT_DATEIEN:
            return self.antwort(200, SCHRIFT_DATEIEN[pfad[9:]], [("Cache-Control", "max-age=31536000")], typ="font/woff2")
        if pfad == "/skript.js":
            return self.antwort(200, SKRIPT, [("Cache-Control", "max-age=86400")], typ="text/javascript; charset=utf-8")
        if pfad not in SEITEN_PFADE:
            return self.antwort(404, seite(tr("Nicht gefunden"), f"<p>{tr('Nicht gefunden')}.</p>"))
        token, daten = self.sitzung()
        if not token:
            vergessen = "vergessen" in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
            return self.antwort(200, self.login_seite(modus="vergessen" if vergessen else "login"))
        if (pfad == "/einstellungen" or SEITEN[pfad][2]) and not self.ist_admin():
            return self.weiter()
        if pfad == "/einstellungen":
            # Alte Adressen (Lesezeichen, Links im Log) auf die neuen Seiten umleiten
            teil = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("teil") or [""])[0]
            return self.weiter(ziel=self.einstellungen_ziel(teil))
        meldung, daten["meldung"] = daten.get("meldung"), ""
        self.antwort(200, self.dashboard(pfad, meldung, daten))

    def anfrage_post(self):
        sprache.setzen("")
        if not self.gleiche_herkunft():
            return self.antwort(403, tr("Nicht erlaubt."), typ="text/plain; charset=utf-8")
        if self.path == "/icons":
            return self.icons_hochladen()  # Dateien, größer als die anderen Formulare
        # Nur Zahlen von 0 bis 20000 annehmen: Bei -1 würde read() sonst bis zum Ende der Verbindung lesen.
        laenge = self.headers.get("Content-Length") or "0"
        laenge = min(int(laenge), 20000) if laenge.isdigit() else 0
        roh = urllib.parse.parse_qs(self.rfile.read(laenge).decode("utf-8", "replace"), keep_blank_values=True)
        form = {k: v[0] for k, v in roh.items()}
        if self.path == "/login":
            return self.login(form)
        if self.path == "/vergessen":
            return self.vergessen(form)
        token, daten = self.sitzung()
        if not token:
            return self.weiter()
        if self.path == "/logout":
            with SPERRE:
                SITZUNGEN.pop(token, None)
            sicher = "; Secure" if self.https else ""
            return self.weiter([("Set-Cookie", f"sitzung=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/{sicher}")])
        if self.konto.get("neues_passwort") and self.path not in ("/konto", "/einrichtung"):
            return self.weiter()  # mit dem Start-Passwort geht erst mal nur: eigenes Passwort festlegen
        if self.path == "/einrichtung" and self.ist_admin():
            daten["meldung"] = self.einrichtung_aendern(form, roh, daten)
            return self.weiter(ziel="/")
        if self.path == "/aktion":
            daten["meldung"] = self.aktion(form)
        elif self.path == "/einstellungen" and self.ist_admin():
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
        elif self.path == "/konten" and self.ist_admin():
            daten["meldung"] = self.konten_aendern(roh, daten)
        elif self.path == "/gruppen" and self.ist_admin():
            daten["meldung"], ziel = self.gruppen_aendern(roh)
            return self.weiter(ziel=ziel)
        elif self.path == "/channels" and self.ist_admin():
            daten["meldung"], ziel = self.kanal_aendern(roh)
            return self.weiter(ziel=ziel)
        elif self.path == "/spieleserver" and self.ist_admin():
            daten["meldung"] = self.spieleserver_aendern(roh)
            leiste = (roh.get("leiste") or [""])[0]
            if re.fullmatch(r"sl-[a-z0-9]{2,20}", leiste) and self.fehlgeschlagen(daten["meldung"]):
                ziel = self.zurueck()
                return self.weiter(ziel=ziel + ("&" if "?" in ziel else "?") + "offen=" + leiste)
        elif self.path == "/spieleserver/abfrage":
            # Fragen des Assistenten (Serverliste, Adresse prüfen …): Antwort als JSON statt einer neuen Seite.
            if not self.ist_admin():
                return self.antwort(403, json.dumps({"ok": False, "text": tr("Nur für den Admin.")}), typ="application/json")
            return self.antwort(200, json.dumps(self.spiele_abfrage(roh), ensure_ascii=False),
                                typ="application/json; charset=utf-8")
        elif self.path == "/konto":
            daten["meldung"] = self.passwort_aendern(form, daten)
        elif self.path == "/farbe":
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
            return self.antwort(429, self.login_seite(tr("Zu viele Fehlversuche. Bitte in 15 Minuten nochmal."), name))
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
            log(tr_bot("Webseite: Anmeldung als „{name}“ von {ip} fehlgeschlagen.", name=sauber, ip=ip))
            if ip_zu or konto_zu:
                # Auch unter Aktivität, die sehen alle Konten. Die Adresse deshalb nur in der Konsole.
                wer = f"Adresse {ip}" if ip_zu else f"Konto „{sauber}“"
                log(tr_bot("Webseite: {wer} für 15 Minuten gesperrt.", wer=wer))
                ereignis(tr_bot("Webseite: Zu viele falsche Passwörter bei der Anmeldung als „{sauber}“, für 15 "
                                "Minuten gesperrt.", sauber=sauber), konsole=False)
            time.sleep(1)
            return self.antwort(401, self.login_seite(tr("Name oder Passwort falsch."), name))
        token = secrets.token_urlsafe(32)
        with SPERRE:
            for alt in [t for t, d in SITZUNGEN.items() if d["bis"] < now]:
                del SITZUNGEN[alt]
            SITZUNGEN[token] = {"bis": now + SITZUNG_STUNDEN * 3600, "meldung": "", "name": konto["name"],
                                "stand": konto.get("stand", 0)}
        log(tr_bot("Webseite: {name} hat sich angemeldet.", name=konto["name"]))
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
                    ereignis(tr_bot("Webseite: Erste Anmeldung mit dem Einmal-Code.") if erststart else
                             tr_bot("Webseite: „{name}“ hat sich mit einem Einmal-Code angemeldet, alle anderen "
                                    "Geräte sind abgemeldet.", name=konto['name']))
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
            log(tr_bot("Admin-Passwort übernommen. Es steht jetzt nur noch verschlüsselt in manage.json."))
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
            return tr("Unbekannte Aktion.")
        if not self.darf(recht):
            return tr("Das darfst du nicht.")
        wer = self.konto["name"]
        befehle = {"server_start": "start", "server_neustart": "restart", "server_stopp": "stop"}
        if was in befehle:
            srv = next((s for s in self.bot.s["spieleserver"] if s.get("name") == form.get("server")), None)
            if srv is None:
                return tr("Diesen Spieleserver kenne ich nicht.")
            return self.bot.server_befehl(srv, befehle[was], von=wer)

        q = self.bot.q
        if q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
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
                    return tr("Der Musikbot ist gerade nicht auf dem Server.")
                if heimat is None:
                    return tr("Den Heimat-Channel „{heimat_channel}“ finde ich nicht.", heimat_channel=m.get('heimat_channel'))
                q.cmd("clientmove", {"clid": musikbot["clid"], "cid": heimat})
                musikbot["cid"] = heimat
                text = tr("Musikbot zurück nach {heimat_channel} geholt.", heimat_channel=m.get('heimat_channel'))
            elif was in ("gruppe_geben", "gruppe_nehmen") and self.gruppe_gesperrt(ids["sgid"]):
                # Auch hier prüfen, nicht nur im Menü: Ein Formular lässt sich von Hand nachbauen.
                return self.gruppe_gesperrt(ids["sgid"])
            elif was == "gruppe_geben" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupaddclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} ist jetzt in der Gruppe {gruppe}.", name=name, gruppe=gruppe)
                self.bot.gruppen_zeit = 0
                # Gleich richtig anzeigen (z. B. „schon drin“ in der Liste zum „+“), nicht erst nach der nächsten Runde.
                liste = (self.bot.gruppen_stand or {}).get("mitglieder", {}).setdefault(ids["sgid"], [])
                if not any(str(m.get("cldbid")) == ids["cldbid"] for m in liste):
                    liste.append({"cldbid": ids["cldbid"], "client_nickname": name})
            elif was == "gruppe_nehmen" and ids["sgid"].isdigit() and ids["cldbid"].isdigit():
                q.cmd("servergroupdelclient", {"sgid": ids["sgid"], "cldbid": ids["cldbid"]})
                text = tr("{name} ist nicht mehr in der Gruppe {gruppe}.", name=name, gruppe=gruppe)
                self.bot.gruppen_zeit = 0
                liste = (self.bot.gruppen_stand or {}).get("mitglieder", {}).get(ids["sgid"])
                if liste is not None:
                    liste[:] = [m for m in liste if str(m.get("cldbid")) != ids["cldbid"]]
            elif was in ("anstupsen", "anschreiben") and not nachricht:
                return tr("Bitte erst eine Nachricht eintippen.")
            elif was == "anstupsen" and ids["clid"].isdigit():
                q.cmd("clientpoke", {"clid": ids["clid"], "msg": nachricht[:100]})  # TeamSpeak erlaubt hier nur 100 Zeichen
                text = f"{name} angestupst."
            elif was == "anschreiben" and ids["clid"].isdigit():
                q.cmd("sendtextmessage", {"targetmode": 1, "target": ids["clid"], "msg": nachricht[:1000]})
                text = tr("Nachricht an {name} geschickt.", name=name)
            elif was in ("kick_channel", "kick_server") and ids["clid"].isdigit():
                # reasonid 4: aus dem Channel (landet im Standard-Channel), 5: vom Server
                q.cmd("clientkick", {"clid": ids["clid"], "reasonid": 4 if was == "kick_channel" else 5})
                text = tr("{name} aus dem Channel geworfen.", name=name) if was == "kick_channel" else tr("{name} vom Server geworfen.", name=name)
            else:
                return tr("Unbekannte Aktion.")
        except QueryError as err:
            return tr("Hat nicht geklappt: {err}", err=err)
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=wer, inhalt=text))
        return text

    # --- Seiten ---

    def login_seite(self, fehler="", name="", modus="login"):
        """Anmelden, „Passwort vergessen“ (Code per TS-Nachricht oder Konsole) und „Code geschickt“."""
        hinweis = f"<p class=err>{e(fehler)}</p>" if fehler else ""
        kopf = f"{icon(logo(self.standard_farbe()))}"
        ts_an = self.bot.s["sicherheit"].get("ts_reset", True)
        konsole = "<p class=hint>" + tr("<code>reset-password</code> in der Bot-Konsole eingeben, der Code steht darunter.") + "</p>"
        if modus == "vergessen":
            ts = (f"<form method=post action=/vergessen class=lg-weg><b>{tr('Per Nachricht im TeamSpeak')}</b>"
                  f"<small class=muted>{tr('Konto ist verknüpft und du bist im TeamSpeak online.')}</small>"
                  f"<input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' aria-label='{tr('Name')}' "
                  f"autocomplete=username required autofocus><button class='btn primary wide'>{tr('Code schicken')}</button>"
                  f"</form>" if ts_an else "")
            inhalt = (f"<h1>{tr('Passwort vergessen')}</h1><p class=muted>{tr('Der Code gilt 15 Minuten und nur einmal.')}</p>{ts}"
                      f"<div class=lg-weg><b>{tr('Aus der Konsole des Bots')}</b>{konsole}</div>"
                      f"<a class='btn leise wide' href=/>{tr('Zurück zur Anmeldung')}</a>")
        else:
            gesendet = modus == "gesendet"
            titel = tr("Code eingeben") if gesendet else tr("TS Verwaltung")
            unter = (tr("Ist das Konto verknüpft und du online, hast du jetzt eine Nachricht.") if gesendet else
                     tr("Melde dich mit deinem Konto an."))
            feld = tr("Code aus der Nachricht") if gesendet else tr("Passwort")
            unten = (f"<a class='linkknopf' href=/?vergessen>{tr('Keine Nachricht? Anderer Weg')}</a>" if gesendet else
                     f"<a class='linkknopf' href=/?vergessen>{tr('Passwort vergessen?')}</a>")
            inhalt = (f"<h1>{titel}</h1><p class=muted>{unter}</p>"
                      f"<form method=post action=/login><input type=text name=name value='{e(name)}' placeholder='{tr('Name')}' "
                      f"aria-label='{tr('Name')}' autocomplete=username required{'' if name else ' autofocus'}>"
                      f"<input type={'text' if gesendet else 'password'} name=passwort placeholder='{feld}' aria-label='{feld}' "
                      f"autocomplete={'one-time-code' if gesendet else 'current-password'} required{' autofocus' if name else ''}>"
                      f"<button class=\"btn primary wide\">{tr('Anmelden')}</button></form>{hinweis}<p class=lg-fuss>{unten}</p>")
        return seite(tr("TS Verwaltung"), f"<div class=login><div class='panel hl'>{kopf}{inhalt}</div></div>",
                     farbe=self.standard_farbe())

    @staticmethod
    def einstellungen_ziel(teil):
        """Wo ein Bereich der früheren Seite Einstellungen jetzt steht."""
        if teil == "musikbot":
            return "/musikbot#f-musikbot"
        if teil in ("afk", "begruessung", "raeume", "neue_channels"):
            return f"/funktionen?teil={teil}#f-{teil}"
        return {"raenge": "/raenge", "twitch": "/twitch", "koeder": "/sicherheit", "ts_server": "/verbindung",
                "bot_name": "/verbindung"}.get(teil, "/funktionen")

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
            status = "<span class='dot good'></span>" + tr("verbunden · {n} online", n=menschen)
            servername = daten["servername"]
        else:
            status, servername = "<span class='dot bad'></span>" + tr("nicht verbunden"), "TS-Server"
        buchstabe = next((ch for ch in servername if ch.isalnum()), "T").upper()
        name = self.konto["name"]
        ich = next((ch for ch in name if ch.isalnum()), "?").upper()
        return (f"<aside class=side id=seitenleiste><a class=brand href=/>{icon(logo(self.farbe()))}<b>{tr('TS Verwaltung')}</b></a>"
                f"<div class=srv><span class=sq>{e(buchstabe)}</span><div><b>{e(servername)}</b><small>{status}</small></div></div>"
                f"<nav aria-label='{tr('Menü')}'>{''.join(gruppen)}</nav>"
                f"<div class=side-ende>"
                f"<div class='me{' on' if pfad == '/konto' else ''}'><a href=/konto><span class='av weiss'>{e(ich)}</span>"
                f"<span><b>{e(name)}</b><small>{tr('Mein Konto')} · {'Admin' if admin else tr('Freund')}</small></span></a>"
                f"<form method=post action=/logout><button class=ibtn title='{tr('Abmelden')}' aria-label='{tr('Abmelden')}'>{li('raus')}"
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
            titel, gruppe = tr("Eigenes Passwort"), tr("Mein Konto")
        else:
            titel = tr(SEITEN[pfad][0])
            gruppe = tr(menue_gruppe(pfad, self.ist_admin()))
            teile = {"/": self.uebersicht, "/statistik": self.statistik_seite, "/aktivitaet": self.aktivitaet_seite,
                     "/channels": self.channels_seite, "/gruppen": self.gruppen_seite, "/spieleserver": self.spiele_seite,
                     "/musikbot": self.musikbot_seite, "/funktionen": self.funktionen_seite,
                     "/raenge": self.raenge_seite, "/twitch": self.twitch_seite, "/sicherheit": self.sicherheit_seite,
                     "/verbindung": self.verbindung_seite, "/bausteine": self.bausteine_seite}
            if pfad == "/konten":
                inhalt = self.konten_seite(sitzung)
            elif pfad == "/konto":
                inhalt = self.konto_seite()
            else:
                inhalt = teile[pfad](daten)
        jetzt = time.localtime()
        datum = tr("{tag}., {datum}. {monat}", tag=tr(WOCHENTAGE[jetzt.tm_wday])[:2], datum=jetzt.tm_mday,
                   monat=tr(MONATE[jetzt.tm_mon - 1]))
        live = (f"<span class=live><span class='dot good'></span>{tr('verbunden')}</span>" if daten else
                f"<span class='live bad'><span class='dot bad'></span>{tr('nicht verbunden')}</span>")
        kopf = (f"<header class=kopf><label for=menue class='ibtn mobil' aria-label='{tr('Menü öffnen')}'>{li('menue')}</label>"
                f"<div class=titel><span class=crumb>{e(gruppe)}</span><h1>{e(titel)}</h1></div>"
                f"<div class=meta><span>{datum}</span>{live}</div></header>")
        toast = f"<div class=toast role=status>{e(meldung)}</div>" if meldung else ""
        # Das Kästchen „menue“ klappt auf dem Handy die Seitenleiste auf, ganz ohne Skript.
        return seite(f"{titel} · {tr('TS Verwaltung')}",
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
            weiter = tr("Hat sich die interne Adresse geändert? <a href='/verbindung'>Unter Verwaltung → Verbindung "
                        "die neue eintragen</a>.")
        else:
            weiter = tr("Sag dem Admin Bescheid, vielleicht hat sich die Adresse des TS-Servers geändert.")
        return (f"<div class=warnband>{tr('Keine Verbindung zum TS-Server seit {zeit} Uhr: {grund}', zeit=uhrzeit(v['seit']), grund=e(v['grund']))} "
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
            hinweis = tr("Verbindung steht, die ersten Daten kommen gleich. Die Seite lädt sich von selbst neu.")
        else:
            hinweis = tr("Der Bot versucht es alle 60 Sekunden weiter. Was genau los ist, steht in der Konsole.")
            if self.ist_admin():
                hinweis += " " + tr("Die Adresse des TS-Servers kannst du unter Verwaltung → Verbindung ändern.")
        return (f"<section class=panel><div class=ph><h2>{tr('TS-Server nicht erreichbar')}</h2></div>"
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
    zert = os.path.join(DATEN_ORDNER, "webseite_zertifikat.pem")
    schluessel = os.path.join(DATEN_ORDNER, "webseite_schluessel.pem")
    try:
        if not (os.path.exists(zert) and os.path.exists(schluessel)):
            text_zert, text_schluessel, _ = zertifikat_erzeugen()
            schreiben(schluessel, text_schluessel, geheim=True)
            schreiben(zert, text_zert)
            log(tr_bot("Zertifikat für https erzeugt (webseite_zertifikat.pem und webseite_schluessel.pem)."))
        kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        kontext.minimum_version = ssl.TLSVersion.TLSv1_2
        kontext.load_cert_chain(zert, schluessel)
        return kontext, fingerabdruck_aus_datei(zert)
    except (OSError, ValueError, IndexError, ssl.SSLError) as err:
        log(tr_bot("Zertifikat für https geht nicht ({fehler}).", fehler=err))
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
                    "fehler": tr("Kein Zertifikat für https. webseite_zertifikat.pem und webseite_schluessel.pem löschen "
                              "und den Bot neu starten, dann erzeugt er neue.")}
        try:
            server = WebServer((os.environ.get("HAMBOT_BIND") or "0.0.0.0", port), Webseite)
        except OSError as err:
            return {"port": port, "https": True, "fingerabdruck": fingerabdruck,
                    "fehler": tr("Port {port} ist belegt oder nicht erlaubt ({strerror}). Anderen Port mit "
                                 "HAMBOT_PORT wählen.", port=port, strerror=err.strerror or err)}
        # Der Handshake läuft erst im Thread der Anfrage, damit ein langsamer Besucher nicht alle aufhält.
        server.socket = kontext.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        Webseite.https = True
    else:
        # "https": false ist nur zum Testen auf dem eigenen Rechner: dann nur von diesem Rechner aus erreichbar.
        server = WebServer(("127.0.0.1", port), Webseite)
        fingerabdruck = ""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return {"port": port, "https": bool(settings["webseite"].get("https")), "fingerabdruck": fingerabdruck, "fehler": ""}
