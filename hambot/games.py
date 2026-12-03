"""Status of the game servers (Steam/A2S and Minecraft) and starting via a panel or an own script."""

import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse

from .query import internal_net, scan_tcp
from .i18n import mark, tr_bot


def varint(n):
    n &= 0xFFFFFFFF
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def read_varint(f):
    n = 0
    for i in range(5):
        b = f.read(1)
        if not b:
            raise OSError(tr_bot("Connection closed"))
        n |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            return n
    raise ValueError(tr_bot("invalid answer"))


# The status answer of a Minecraft server is a few KB (player list, icon). More is broken or meant to hurt: a server
# could announce 2 GB and the bot would try to keep them in memory.
MINECRAFT_MAX = 256 * 1024


def split_address(address, default_port=None):
    """“host:port” → (host, port). Raises ValueError for a missing host or a port outside 1–65535."""
    address = str(address or "").strip()
    host, _, port = address.rpartition(":")
    if ":" not in address:
        host, port = address, default_port
    host = host.strip("[]")
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError(tr_bot("invalid address")) from None
    if not host or not 1 <= port <= 65535:
        raise ValueError(tr_bot("invalid address"))
    return host, port


def minecraft_status(address):
    """Returns (online, max), or raises OSError/ValueError if the server does not answer properly."""
    host, port = split_address(address, 25565)
    name = host.encode()
    data = varint(0) + varint(-1) + varint(len(name)) + name + port.to_bytes(2, "big") + varint(1)
    with socket.create_connection((host, port), timeout=5) as s:
        s.settimeout(5)
        s.sendall(varint(len(data)) + data + b"\x01\x00")
        f = s.makefile("rb")
        read_varint(f)  # length of the packet
        read_varint(f)  # packet ID
        length = read_varint(f)
        if not 0 < length <= MINECRAFT_MAX:
            raise ValueError(tr_bot("invalid answer"))
        text = f.read(length)
        if len(text) != length:
            raise OSError(tr_bot("Connection closed"))
    try:
        answer = json.loads(text.decode("utf-8"))
        players = answer.get("players") or {}
        return int(players.get("online", 0)), int(players.get("max", 0))
    except (AttributeError, TypeError, OverflowError, UnicodeDecodeError) as err:
        raise ValueError(tr_bot("invalid answer")) from err


# ---------------------------------------------------------------------------------------------
# Steam status (A2S_INFO, e.g. Enshrouded, Valheim, Palworld)
# ---------------------------------------------------------------------------------------------

A2S_INFO = b"\xFF\xFF\xFF\xFFTSource Engine Query\x00"


def steam_status(address):
    """Returns (online, max), or raises OSError/ValueError if the server does not answer properly."""
    host, port = split_address(address)
    target = (socket.gethostbyname(host), port)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(A2S_INFO, target)
        data = _answer_from(s, target)
        if data[4:5] == b"A" and len(data) >= 9:  # The server wants the request once more with its challenge value
            s.sendto(A2S_INFO + data[5:9], target)
            data = _answer_from(s, target)
    if data[4:5] != b"I":
        raise ValueError(tr_bot("no A2S answer"))
    try:
        pos = 6  # 4 byte header, "I", protocol version
        for _ in range(4):  # name, map, folder, game
            pos = data.index(b"\x00", pos) + 1
        pos += 2  # Steam app ID
        if pos + 2 > len(data):
            raise ValueError(tr_bot("invalid answer"))
        return data[pos], data[pos + 1]
    except IndexError as err:
        raise ValueError(tr_bot("invalid answer")) from err


def _answer_from(s, target):
    """Next UDP answer from exactly this server. Packets from other addresses are ignored (could be forged)."""
    end = time.time() + 3
    while time.time() < end:
        data, sender = s.recvfrom(4096)
        if sender[:2] == target:
            return data
    raise socket.timeout(tr_bot("no A2S answer"))


def scan_steam(port):
    """Sends an A2S request to all addresses in the internal network and returns the first one that answers."""
    candidates = list(internal_net())
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.3)
        for candidate in candidates:
            try:
                s.sendto(A2S_INFO, (candidate, port))
            except OSError:
                pass
        end = time.time() + 2
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except OSError:  # timeout or "unreachable" from another address
                continue
            if data[4:5] in (b"I", b"A") and addr[0] in candidates:   # only answers from the asked addresses
                return addr[0]
    return None


def scan_minecraft(port):
    for candidate in scan_tcp(port):
        try:
            minecraft_status(f"{candidate}:{port}")
            return candidate
        except (OSError, ValueError):
            pass
    return None


# game -> (query, search in the internal network). "other": no player count, whether it runs is told by panel or script.
GAMES = {
    "minecraft": (minecraft_status, scan_minecraft),
    "steam": (steam_status, scan_steam),
}
GAME_KINDS = ("steam", "minecraft", "other")
CONDITIONS = ("running", "starting", "stopping", "offline")


# ---------------------------------------------------------------------------------------------
# Control: panel (Kinetic, Pterodactyl, Pelican) or own script
# ---------------------------------------------------------------------------------------------

class SetupError(ValueError):
    """The address or server ID in the settings can't be used: a mistake in the setup, not a network problem."""


# Cloud metadata outside 169.254.x (that one is link-local anyway): Alibaba, Azure, AWS over IPv6.
_METADATA = {ipaddress.ip_address(x) for x in ("100.100.100.200", "168.63.129.16", "fd00:ec2::254")}
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_COMPATIBLE = ipaddress.ip_network("::/96")


def _protected(text):
    """
    True for an address a key must never go to: link-local / cloud metadata, 0.x, multicast. This machine (127.x, ::1)
    is allowed on purpose: panels often run on the same machine, and there the certificate check already protects.
    """
    try:
        ip = ipaddress.ip_address(str(text).split("%")[0])
    except ValueError:
        return True
    inner = [ip]
    if ip.version == 6:   # IPv4 hidden in IPv6 (::ffff:a.b.c.d, 6to4, Teredo, NAT64, ::a.b.c.d) counts like the IPv4 address
        inner += [x for x in (ip.ipv4_mapped, ip.sixtofour, *(ip.teredo or ())) if x is not None]
        if ip in _NAT64 or (ip in _COMPATIBLE and int(ip) > 1):
            inner.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return any(x in _METADATA or x.is_link_local or x.is_unspecified or x.is_multicast
               or (x.version == 4 and x.packed[0] == 0) for x in inner)


def _resolve(url):
    """
    (parts, ips, "") with the checked IPs the connection has to use, or (None, None, problem) (review S9, SSRF).
    Only https with a host name, no user:password@, and no link-local / cloud metadata, 0.x or multicast address among
    the answers of the name. LAN and this machine stay allowed. The problem text is only marked: tr() or tr_bot().
    """
    try:
        parts = urllib.parse.urlsplit(str(url or "").strip())
        port = parts.port
    except ValueError:
        return None, None, mark("The address is not valid.")
    if parts.scheme.lower() != "https":
        return None, None, mark("https addresses only")
    if "@" in parts.netloc:
        return None, None, mark("The address must not contain a user name or password (user:password@).")
    if not parts.hostname:
        return None, None, mark("The address is not valid.")
    try:
        found = socket.getaddrinfo(parts.hostname, port or 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None, None, mark("The address can't be found (no answer from DNS).")
    ips = [sockaddr[0] for *_, sockaddr in found]
    if not ips:
        return None, None, mark("The address can't be found (no answer from DNS).")
    if any(_protected(ip) for ip in ips):
        return None, None, mark("The address leads to a protected network (e.g. 169.254.x.x or cloud metadata). "
                                "Please use the normal address of the panel or script.")
    return parts, list(dict.fromkeys(ips)), ""


def url_problem(url):
    """Why the bot must not send a key to this address, or "" if it may. See _resolve()."""
    return _resolve(url)[2]


def _tls():
    """Certificate and host name are checked (tests swap this for a context that trusts their own certificate)."""
    return ssl.create_default_context()


class _CheckedIP(http.client.HTTPSConnection):
    """
    Connects only to the IPs that _resolve() checked, one after the other like a normal connection (e.g. ::1, then
    127.0.0.1), but without a second DNS lookup that could answer differently (DNS rebinding). TLS (SNI, certificate)
    and the Host header stay with the name.
    """
    def __init__(self, host, ips, port, timeout):
        super().__init__(host, port, timeout=timeout, context=_tls())
        self.checked_ips = ips

    def connect(self):
        error = OSError("no address")
        for ip in self.checked_ips:
            try:
                sock = socket.create_connection((ip, self.port), self.timeout)
                break
            except OSError as err:
                error = err
        else:
            raise error
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def send_request(url, key, method="GET", data=None, size=1_000_000):
    """
    Send JSON to an https address (key as bearer token) and return the answer as JSON. Redirects are not followed:
    otherwise the key would go along to the new address. They end as an error (HTTPError 30x), like every answer from
    300 on.
    """
    # Checked here, not only in the form: a hand-edited manage.json must not get around it.
    parts, ips, problem = _resolve(url)
    if problem:
        raise SetupError(tr_bot(problem))
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    conn = _CheckedIP(parts.hostname, ips, parts.port or 443, 15)
    try:
        conn.request(method, path, body=json.dumps(data).encode() if data is not None else None,
                     headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                              "Content-Type": "application/json", "User-Agent": "ts6-manage-bot"})
        resp = conn.getresponse()
        if resp.status >= 300:
            raise urllib.error.HTTPError(url, resp.status, resp.reason, resp.headers, None)
        body = resp.read(size)
    except http.client.HTTPException as err:   # broken answer (e.g. no HTTP at all): same as any other bad answer
        raise ValueError(tr_bot("unknown answer from the panel: {data}", data=type(err).__name__)) from None
    finally:
        conn.close()
    answer = json.loads(body) if body.strip() else {}
    if not isinstance(answer, dict):   # all panel and script answers are JSON objects; anything else is broken
        raise ValueError(tr_bot("unknown answer from the panel: {data}", data=str(answer)[:200]))
    return answer


def address_ok(text):
    return bool(re.fullmatch(r"[A-Za-z0-9.:-]{1,100}", text or ""))


class Panel:
    """
    Talks to the client API of a panel: Kinetic (https://kineticpanel.net/documentation), Pterodactyl or Pelican. Key
    with "ptlc_" as bearer token, server ID as 8-character short ID (with Kinetic also "serv_...").
    """

    def __init__(self, api_url, api_key):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    def request(self, method, path, data=None):
        return send_request(self.api_url + path, self.api_key, method, data)

    @staticmethod
    def server_part(server_id):
        """The server ID goes into the path: letters, digits, _ and - only (also against hand-edited manage.json)."""
        sid = str(server_id or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid):
            raise SetupError(tr_bot("invalid server ID"))
        return sid

    def condition(self, server_id):
        """running, starting, stopping or offline"""
        data = self.request("GET", f"/api/client/servers/{self.server_part(server_id)}/resources")
        # Normally the state is in {"attributes": {"current_state": ...}}; to be safe also flat.
        for part in (data.get("attributes") or {}, data.get("data") or {}, data):
            if isinstance(part, dict):
                condition = part.get("current_state") or part.get("state")
                if condition:
                    return str(condition).lower()
        raise ValueError(tr_bot("unknown answer from the panel: {data}", data=str(data)[:200]))

    def power(self, server_id, signal_name):
        self.request("POST", f"/api/client/servers/{self.server_part(server_id)}/power", {"signal": signal_name})

    def server_list(self):
        """
        All servers of the account: [{"id", "name", "ip", "port"}] with the main address (game port). As with
        Pterodactyl: GET /api/client, page by page, the addresses under relationships.allocations. Take over foreign
        values only after checking, they end up on the website.
        """
        items, page = [], 1
        while page <= 10 and len(items) < 200:
            data = self.request("GET", f"/api/client?page={page}")
            for record in data.get("data") or []:
                a = (record.get("attributes") if isinstance(record, dict) else None) or record
                if not isinstance(a, dict):
                    continue
                sid = str(a.get("identifier") or a.get("id") or a.get("uuid") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid):
                    continue
                taken = (((a.get("relationships") or {}).get("allocations") or {}).get("data")) or []
                taken = [(x.get("attributes") or x) for x in taken if isinstance(x, dict)]
                main = next((x for x in taken if x.get("is_default")), taken[0] if taken else {})
                ip = str(main.get("ip_alias") or main.get("ip") or "")
                port = main.get("port")
                items.append({"id": sid, "name": re.sub(r"[\x00-\x1f]", "", str(a.get("name") or sid))[:60],
                              "ip": ip if address_ok(ip) else "",
                              "port": port if isinstance(port, int) and 0 < port < 65536 else 0})
            meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
            pagination = meta.get("pagination") if isinstance(meta.get("pagination"), dict) else {}
            pages = pagination.get("total_pages") or 1
            if not isinstance(pages, int) or page >= pages:
                break
            page += 1
        return items


class Script:
    """
    Own script for servers without a panel (Docker, AMP, Home Assistant …): the bot sends a POST to an https address,
    {"action": "start" | "restart" | "stop" | "status", "server": name}, with the key as bearer token. On "status" the
    script answers {"running": true/false} or {"state": "running" | "starting" | ...}. Older scripts with "aktion",
    "laeuft" and "zustand" still work.
    """

    def __init__(self, url, key):
        self.url = url
        self.key = key

    def send(self, action, name):
        # "aktion" as well, so scripts from before 1.0.1 keep working
        answer = send_request(self.url, self.key, "POST", {"action": action, "aktion": action, "server": name}, size=10000)
        return answer if isinstance(answer, dict) else {}

    def condition(self, name):
        d = self.send("status", name)
        condition = str(d.get("state") or d.get("zustand") or "").lower()
        if condition in CONDITIONS:
            return condition
        running = d.get("running", d.get("laeuft"))
        if isinstance(running, bool):
            return "running" if running else "offline"
        raise ValueError(tr_bot("the script does not say whether the server is running ({\"running\": true} is missing)"))
