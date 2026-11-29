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

from .common import log
from .i18n import tr_bot


class QueryError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{message} (Fehler {code})")
        self.code = code


class WrongFingerprint(ssl.SSLError):
    """Der TS-Server zeigt ein anderes Zertifikat als das angepinnte. Der API-Key wurde nicht geschickt."""

    def __init__(self, seen):
        super().__init__(tr_bot("Fingerprint does not match, the server shows {seen}", seen=seen))
        self.seen = seen


def fingerprint_normal(text):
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


class _PinnedConnection(http.client.HTTPSConnection):
    """https-Verbindung, die vor der ersten Anfrage den Fingerabdruck des Zertifikats prüft."""

    def __init__(self, host, port, fingerprint, timeout):
        super().__init__(host, port, timeout=timeout, context=_tls_kontext())
        self.fingerprint = fingerprint

    def connect(self):
        super().connect()
        seen = fingerprint_normal(hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest())
        if not hmac.compare_digest(seen, self.fingerprint):
            self.close()
            raise WrongFingerprint(seen)


def server_fingerprint(host, port, timeout=10):
    """Fingerabdruck (SHA-256) des Zertifikats, das der TS-Server zeigt. Schickt nichts außer dem TLS-Handshake."""
    with socket.create_connection((host, int(port)), timeout=timeout) as raw:
        with _tls_kontext().wrap_socket(raw) as s:
            return fingerprint_normal(hashlib.sha256(s.getpeercert(binary_form=True)).hexdigest())


class Query:
    """Schickt Befehle an die Web Query des TS-Servers, z. B. GET /1/clientlist?-times."""

    # Der TS-Server sperrt Adressen, die zu viele Befehle kurz hintereinander schicken (Flood-Schutz).
    # Deshalb liegt zwischen zwei Befehlen immer mindestens dieser Abstand, auch wenn Bot und Webseite
    # gleichzeitig etwas wollen.
    GAP = 0.5
    GAP_MAX = 2.0  # meldet der TS-Server trotzdem zu viele Anfragen, verdoppelt sich ABSTAND bis hierhin
    _tick = threading.Lock()
    _last = 0.0
    # Vorrang: Solange ein Thread in Query.vorrang() ist (die Falle), warten die anderen (Gruppen holen, Spieleserver,
    # Twitch, Webseite) mit neuen Befehlen. Der Abstand gegen den Flood-Schutz bleibt, nur die Reihenfolge ändert sich.
    _priority = threading.Condition()
    _urgent = None   # Thread, der gerade Vorrang hat

    @classmethod
    @contextlib.contextmanager
    def priority(cls):
        with cls._priority:
            cls._urgent = threading.get_ident()
        try:
            yield
        finally:
            with cls._priority:
                cls._urgent = None
                cls._priority.notify_all()

    def __init__(self, host, port, api_key, server_id, https=True, fingerprint=""):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.server_id = server_id
        self.https = https
        self.fingerprint = fingerprint_normal(fingerprint)

    def __str__(self):
        return f"{self.host}:{self.port}"

    def _connection(self):
        if not self.https:
            return http.client.HTTPConnection(self.host, self.port, timeout=10)
        if not self.fingerprint:
            # Ohne gemerkten Fingerabdruck wäre nicht sicher, dass am anderen Ende der eigene TS-Server sitzt.
            # Dann geht der API-Key gar nicht erst raus.
            raise WrongFingerprint("")
        return _PinnedConnection(self.host, self.port, self.fingerprint, timeout=10)

    def cmd(self, command, params=None, flags=(), server=True):
        with Query._priority:
            me = threading.get_ident()
            Query._priority.wait_for(lambda: Query._urgent in (None, me), timeout=15)
        with Query._tick:
            wait = Query._last + self.GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            Query._last = time.monotonic()
        path = f"/{self.server_id}/{command}" if server else f"/{command}"
        parts = []
        if params:
            parts.append(urllib.parse.urlencode(params, safe="", quote_via=urllib.parse.quote))
        parts += flags
        if parts:
            path += "?" + "&".join(parts)
        conn = self._connection()
        try:
            conn.request("GET", path, headers={"x-api-key": self.api_key, "User-Agent": "ts6-manage-bot"})
            resp = conn.getresponse()
            try:
                data = json.load(resp)
            except ValueError:
                if resp.status >= 400:
                    raise QueryError(resp.status, resp.reason) from None
                raise
        finally:
            conn.close()
        status = data.get("status") or {}
        code = int(status.get("code") or 0)
        if code == 1281:  # "database empty result set": leere Liste, kein echter Fehler
            return []
        if code == 524 and Query.GAP < self.GAP_MAX:
            # „client is flooding“: Dieser TS-Server ist strenger. Ab jetzt für alle Befehle mehr Abstand.
            Query.GAP = min(self.GAP_MAX, Query.GAP * 2)
            log(tr_bot("The TS server reports too many requests. From now on the bot sends commands at most every "
                       "{gap} seconds.", gap=format(Query.GAP, 'g')))
        if code:
            raise QueryError(code, status.get("message") or "unknown")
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
            return tr_bot("The TS server answers but refuses: {error}. Is the API key right?", error=e)
        except WrongFingerprint as e:
            if not self.fingerprint:
                return tr_bot("The certificate fingerprint is missing (Admin → Connection).")
            return (tr_bot("The TS server's certificate has a different fingerprint ({seen}) than the saved one. The "
                           "API key was not sent. If the TS server got a new certificate, enter the new fingerprint "
                           "from its console under Admin → Connection.", seen=e.seen))
        except (OSError, ValueError, http.client.HTTPException) as e:
            if isinstance(e, ssl.SSLError) and "WRONG_VERSION_NUMBER" in str(e).upper():
                return tr_bot("The TS server does not speak https on this port. Turn on the Web Query with https on "
                              "the TS server (TSSERVER_QUERY_HTTPS_ENABLED, with a certificate) and restart it.")
            if isinstance(e, (http.client.BadStatusLine, ConnectionResetError)) and not self.https:
                return (tr_bot("Connection closed right away. Does the Web Query there already run with https? Then "
                               "choose “encrypted” under Admin → Connection. Otherwise the TS server is probably "
                               "blocking the bot for too many requests, restarting the TS server lifts the block."))
            if isinstance(e, TimeoutError):
                return tr_bot("no answer (timeout). A firewall is blocking or the address is wrong.")
            if isinstance(e, ConnectionRefusedError):
                return (tr_bot("Connection refused. Nothing runs on this port at that address: Is the Web Query on "
                               "(TS console: \"Web Query an auf Port ...\") and is the address right?"))
            if isinstance(e, ConnectionResetError):
                return (tr_bot("Connection closed right away. The TS server is probably still blocking the bot for "
                               "too many requests. Restarting the TS server lifts the block."))
            return f"Fehler: {e}"


def sender_ip(host, port):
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
    host = str(settings["ts_address"]).strip()
    if not host or not key:
        # Noch nicht eingerichtet: Das sagt schon der Start, nicht jede Minute neu in die Konsole schreiben.
        missing = tr_bot("Address and API key") if not host and not key else ("Adresse" if not host else "API-Key")
        return None, tr_bot("Not set up yet: {missing} is missing (dashboard: Admin → Connection).", missing=missing)
    https = settings.get("webquery_https") is not False
    query = Query(host, port, key, sid, https, settings.get("webquery_fingerprint") or "")
    reason = query.check()
    if reason is None:
        return query, None
    log(tr_bot("TS server at {host}:{port} not reachable: {reason}", host=host, port=port, reason=reason))
    return None, reason


def patient(q, command, values=None, flags=()):
    """
    Für lange Reihen von Befehlen (Rechte laden): vor jedem Befehl eine Sekunde Pause. Meldet der TS-Server trotzdem zu
    viele Anfragen (Fehler 524), wartet es eine Weile und versucht es noch einmal, höchstens dreimal.
    """
    for attempt in range(4):
        time.sleep(1 if attempt == 0 else 20)
        try:
            return q.cmd(command, values, flags=flags)
        except QueryError as err:
            if err.code != 524 or attempt == 3:
                raise
            log(tr_bot("The TS server reports too many requests, {command} will be repeated in 20 seconds.", command=command))


def new_groups_id(q, kind, answer, name):
    """
    ID einer eben angelegten oder kopierten Gruppe (art "server" oder "channel"). TS6 schickt sie bei *groupadd und
    *groupcopy nicht immer mit, angelegt ist die Gruppe trotzdem: dann über ihren Namen in der Gruppenliste suchen.
    Gibt "" zurück, wenn sie auch dort nicht steht.
    """
    field = "sgid" if kind == "server" else "cgid"
    gid = str((answer or [{}])[0].get(field) or "")
    if gid.isdigit():
        return gid
    time.sleep(1)
    # Nur normale Gruppen (type 1), Vorlagen und Query-Gruppen können gleich heißen
    return next((str(g[field]) for g in q.cmd(f"{kind}grouplist")
                 if g.get("name") == name and str(g.get("type", "1")) == "1"), "")
