"""Verbindung zum TS-Server über die Web Query, mit Abstand zwischen den Befehlen gegen den Flood-Schutz."""

import concurrent.futures
import contextlib
import hashlib
import hmac
import http.client
import json
import socket
import ssl
import threading
import time
import urllib.parse

from .grundlagen import log
from .sprache import tr_bot


class QueryError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{message} (Fehler {code})")
        self.code = code


class FalscherFingerabdruck(ssl.SSLError):
    """Der TS-Server zeigt ein anderes Zertifikat als das angepinnte. Der API-Key wurde nicht geschickt."""

    def __init__(self, gesehen):
        super().__init__(tr_bot("Fingerabdruck stimmt nicht, der Server zeigt {gesehen}", gesehen=gesehen))
        self.gesehen = gesehen


def fingerabdruck_normal(text):
    """„ab:cd…“, „ABCD…“ oder mit Leerzeichen → „AB:CD:…“ (64 Hex-Zeichen), sonst ""."""
    hexa = "".join(z for z in str(text or "") if not z.isspace() and z != ":").upper()
    if len(hexa) != 64 or any(z not in "0123456789ABCDEF" for z in hexa):
        return ""
    return ":".join(hexa[i:i + 2] for i in range(0, 64, 2))


def _tls_kontext():
    # Das Zertifikat des TS-Servers ist selbst ausgestellt, keine Stelle kann es beglaubigen. Statt die Prüfung
    # abzuschalten, vergleicht der Bot nach dem Handshake den Fingerabdruck mit dem gemerkten (Anpinnen).
    kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    kontext.check_hostname = False
    kontext.verify_mode = ssl.CERT_NONE
    kontext.minimum_version = ssl.TLSVersion.TLSv1_2
    return kontext


class _AngepinnteVerbindung(http.client.HTTPSConnection):
    """https-Verbindung, die vor der ersten Anfrage den Fingerabdruck des Zertifikats prüft."""

    def __init__(self, host, port, fingerabdruck, timeout):
        super().__init__(host, port, timeout=timeout, context=_tls_kontext())
        self.fingerabdruck = fingerabdruck

    def connect(self):
        super().connect()
        gesehen = fingerabdruck_normal(hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest())
        if not hmac.compare_digest(gesehen, self.fingerabdruck):
            self.close()
            raise FalscherFingerabdruck(gesehen)


def server_fingerabdruck(host, port, timeout=10):
    """Fingerabdruck (SHA-256) des Zertifikats, das der TS-Server zeigt. Schickt nichts außer dem TLS-Handshake."""
    with socket.create_connection((host, int(port)), timeout=timeout) as roh:
        with _tls_kontext().wrap_socket(roh) as s:
            return fingerabdruck_normal(hashlib.sha256(s.getpeercert(binary_form=True)).hexdigest())


class Query:
    """Schickt Befehle an die Web Query des TS-Servers, z. B. GET /1/clientlist?-times."""

    # Der TS-Server sperrt Adressen, die zu viele Befehle kurz hintereinander schicken (Flood-Schutz).
    # Deshalb liegt zwischen zwei Befehlen immer mindestens dieser Abstand, auch wenn Bot und Webseite
    # gleichzeitig etwas wollen.
    ABSTAND = 0.5
    ABSTAND_HOECHSTENS = 2.0  # meldet der TS-Server trotzdem zu viele Anfragen, verdoppelt sich ABSTAND bis hierhin
    _takt = threading.Lock()
    _letzter = 0.0
    # Vorrang: Solange ein Thread in Query.vorrang() ist (die Falle), warten die anderen (Gruppen holen, Spieleserver,
    # Twitch, Webseite) mit neuen Befehlen. Der Abstand gegen den Flood-Schutz bleibt, nur die Reihenfolge ändert sich.
    _vorrang = threading.Condition()
    _eilig = None   # Thread, der gerade Vorrang hat

    @classmethod
    @contextlib.contextmanager
    def vorrang(cls):
        with cls._vorrang:
            cls._eilig = threading.get_ident()
        try:
            yield
        finally:
            with cls._vorrang:
                cls._eilig = None
                cls._vorrang.notify_all()

    def __init__(self, host, port, api_key, server_id, https=True, fingerabdruck=""):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.server_id = server_id
        self.https = https
        self.fingerabdruck = fingerabdruck_normal(fingerabdruck)

    def __str__(self):
        return f"{self.host}:{self.port}"

    def _verbindung(self):
        if not self.https:
            return http.client.HTTPConnection(self.host, self.port, timeout=10)
        if not self.fingerabdruck:
            # Ohne gemerkten Fingerabdruck wäre nicht sicher, dass am anderen Ende der eigene TS-Server sitzt.
            # Dann geht der API-Key gar nicht erst raus.
            raise FalscherFingerabdruck("")
        return _AngepinnteVerbindung(self.host, self.port, self.fingerabdruck, timeout=10)

    def cmd(self, command, params=None, flags=(), server=True):
        with Query._vorrang:
            ich = threading.get_ident()
            Query._vorrang.wait_for(lambda: Query._eilig in (None, ich), timeout=15)
        with Query._takt:
            warten = Query._letzter + self.ABSTAND - time.monotonic()
            if warten > 0:
                time.sleep(warten)
            Query._letzter = time.monotonic()
        path = f"/{self.server_id}/{command}" if server else f"/{command}"
        parts = []
        if params:
            parts.append(urllib.parse.urlencode(params, safe="", quote_via=urllib.parse.quote))
        parts += flags
        if parts:
            path += "?" + "&".join(parts)
        verbindung = self._verbindung()
        try:
            verbindung.request("GET", path, headers={"x-api-key": self.api_key, "User-Agent": "ts6-manage-bot"})
            resp = verbindung.getresponse()
            try:
                data = json.load(resp)
            except ValueError:
                if resp.status >= 400:
                    raise QueryError(resp.status, resp.reason) from None
                raise
        finally:
            verbindung.close()
        status = data.get("status") or {}
        code = int(status.get("code") or 0)
        if code == 1281:  # "database empty result set": leere Liste, kein echter Fehler
            return []
        if code == 524 and Query.ABSTAND < self.ABSTAND_HOECHSTENS:
            # „client is flooding“: Dieser TS-Server ist strenger. Ab jetzt für alle Befehle mehr Abstand.
            Query.ABSTAND = min(self.ABSTAND_HOECHSTENS, Query.ABSTAND * 2)
            log(tr_bot("Der TS-Server meldet zu viele Anfragen. Der Bot schickt Befehle ab jetzt höchstens alle "
                       "{abstand} Sekunden.", abstand=format(Query.ABSTAND, 'g')))
        if code:
            raise QueryError(code, status.get("message") or "unbekannt")
        body = data.get("body")
        if isinstance(body, list):
            return body
        return [body] if body else []

    def check(self):
        """Gibt None zurück, wenn der TS-Server antwortet und den Key annimmt, sonst den Grund als Text."""
        try:
            self.cmd("serverlist", server=False)
            return None
        except QueryError as e:
            return tr_bot("Der TS-Server antwortet, lehnt aber ab: {e}. Stimmt der API-Key?", e=e)
        except FalscherFingerabdruck as e:
            if not self.fingerabdruck:
                return tr_bot("Fingerabdruck des Zertifikats fehlt (Verwaltung → Verbindung).")
            return (tr_bot("Das Zertifikat des TS-Servers hat einen anderen Fingerabdruck ({gesehen}) als den "
                           "gemerkten. Der API-Key wurde nicht geschickt. Hat der TS-Server ein neues Zertifikat "
                           "bekommen, den neuen Fingerabdruck aus seiner Konsole unter Verwaltung → Verbindung "
                           "eintragen.", gesehen=e.gesehen))
        except (OSError, ValueError, http.client.HTTPException) as e:
            if isinstance(e, ssl.SSLError) and "WRONG_VERSION_NUMBER" in str(e).upper():
                return tr_bot("Der TS-Server spricht auf diesem Port kein https. Beim TS-Server die Web Query mit https "
                              "einschalten (TSSERVER_QUERY_HTTPS_ENABLED, mit Zertifikat) und ihn neu starten.")
            if isinstance(e, (http.client.BadStatusLine, ConnectionResetError)) and not self.https:
                return (tr_bot("Verbindung sofort getrennt. Läuft die Web Query dort schon mit https? Dann unter Verwaltung → "
                        "Verbindung „verschlüsselt“ wählen. Sonst sperrt der TS-Server den Bot vermutlich wegen zu vieler "
                        "Anfragen, ein Neustart des TS-Servers hebt die Sperre auf."))
            if isinstance(e, TimeoutError):
                return tr_bot("keine Antwort (Zeitüberschreitung). Eine Firewall blockt oder die Adresse ist falsch.")
            if isinstance(e, ConnectionRefusedError):
                return (tr_bot("Verbindung abgelehnt. Unter dieser Adresse läuft nichts auf dem Port: Ist die Web Query "
                        "an (TS-Konsole: \"Web Query an auf Port ...\") und stimmt die Adresse?"))
            if isinstance(e, ConnectionResetError):
                return (tr_bot("Verbindung sofort getrennt. Der TS-Server sperrt den Bot vermutlich noch wegen zu vieler "
                        "Anfragen. Den TS-Server neu starten hebt die Sperre auf."))
            return f"Fehler: {e}"


def absender_ip(host, port):
    """
    Mit welcher eigenen Adresse der Bot beim TS-Server ankommt (für query_ip_allowlist.txt des TS-Servers). Ein
    UDP-Socket „verbindet“ sich nur zum Schein, es geht kein Paket raus. None, wenn es nicht geht.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((str(host), int(port)))
            return s.getsockname()[0]
    except (OSError, ValueError):
        return None


def own_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 53))  # UDP: schickt nichts, wählt nur die ausgehende Schnittstelle
            return s.getsockname()[0]
    except OSError:
        return None


def port_open(ip, port):
    try:
        with socket.create_connection((ip, port), timeout=0.5):
            return True
    except OSError:
        return False


def internal_net():
    """Die anderen Adressen im eigenen internen Netz (172.18.0.1 bis .254 ohne die eigene)."""
    ip = own_ip()
    if not ip:
        return []
    net = ip.rsplit(".", 1)[0]
    return [f"{net}.{i}" for i in range(1, 255) if f"{net}.{i}" != ip]


def scan_tcp(port):
    """Adressen im internen Netz, auf denen dieser TCP-Port offen ist."""
    candidates = internal_net()
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        return [c for c, ok in zip(candidates, pool.map(lambda c: port_open(c, port), candidates)) if ok]


def find_server(settings):
    """
    Verbindet sich mit dem TS-Server unter ts_adresse. Gibt (Query, None) zurück oder (None, Grund als Text).

    Die Container auf derselben Kinetic-Maschine erreichen sich nur über das interne Docker-Netz
    (172.18.0.x). Diese Adresse kann sich nach einem Neustart des TS-Servers ändern. Gesucht wird absichtlich
    nicht: Der API-Key geht nur an die eingetragene Adresse, nie an fremde Server im internen Netz, die
    ihn sonst mitlesen könnten. Ändert sich die Adresse, zeigt das Dashboard nach einer Minute einen Hinweis,
    und der Admin trägt die neue unter Verwaltung → Verbindung ein.
    """
    port = int(settings["webquery_port"])
    key = str(settings["api_key"]).strip()
    sid = int(settings["server_id"])
    host = str(settings["ts_adresse"]).strip()
    if not host or not key:
        # Noch nicht eingerichtet: Das sagt schon der Start, nicht jede Minute neu in die Konsole schreiben.
        fehlt = tr_bot("Adresse und API-Key") if not host and not key else ("Adresse" if not host else "API-Key")
        return None, tr_bot("Noch nicht eingerichtet: {fehlt} fehlt (Dashboard: Verwaltung → Verbindung).", fehlt=fehlt)
    https = settings.get("webquery_https") is not False
    query = Query(host, port, key, sid, https, settings.get("webquery_fingerabdruck") or "")
    grund = query.check()
    if grund is None:
        return query, None
    log(tr_bot("TS-Server unter {host}:{port} nicht erreichbar: {grund}", host=host, port=port, grund=grund))
    return None, grund


def geduldig(q, befehl, werte=None, flags=()):
    """
    Für lange Reihen von Befehlen (Rechte laden): vor jedem Befehl eine Sekunde Pause. Meldet der TS-Server trotzdem zu
    viele Anfragen (Fehler 524), wartet es eine Weile und versucht es noch einmal, höchstens dreimal.
    """
    for versuch in range(4):
        time.sleep(1 if versuch == 0 else 20)
        try:
            return q.cmd(befehl, werte, flags=flags)
        except QueryError as err:
            if err.code != 524 or versuch == 3:
                raise
            log(tr_bot("Der TS-Server meldet zu viele Anfragen, {befehl} wird in 20 Sekunden wiederholt.", befehl=befehl))


def neue_gruppen_id(q, art, antwort, name):
    """
    ID einer eben angelegten oder kopierten Gruppe (art "server" oder "channel"). TS6 schickt sie bei *groupadd und
    *groupcopy nicht immer mit, angelegt ist die Gruppe trotzdem: dann über ihren Namen in der Gruppenliste suchen.
    Gibt "" zurück, wenn sie auch dort nicht steht.
    """
    feld = "sgid" if art == "server" else "cgid"
    gid = str((antwort or [{}])[0].get(feld) or "")
    if gid.isdigit():
        return gid
    time.sleep(1)
    # Nur normale Gruppen (type 1), Vorlagen und Query-Gruppen können gleich heißen
    return next((str(g[feld]) for g in q.cmd(f"{art}grouplist")
                 if g.get("name") == name and str(g.get("type", "1")) == "1"), "")
