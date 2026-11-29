"""Status der Spieleserver (Steam/A2S und Minecraft) und Starten über ein Panel oder ein eigenes Skript."""

import json
import re
import socket
import time
import urllib.request

from .query import internal_net, scan_tcp
from .i18n import tr_bot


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


def minecraft_status(address):
    """Gibt (online, max) zurück, oder wirft OSError/ValueError, wenn der Server nicht antwortet."""
    host, _, port = address.strip().rpartition(":")
    if not host:
        host, port = port, "25565"
    port = int(port)
    name = host.encode()
    data = varint(0) + varint(-1) + varint(len(name)) + name + port.to_bytes(2, "big") + varint(1)
    with socket.create_connection((host, port), timeout=5) as s:
        s.settimeout(5)
        s.sendall(varint(len(data)) + data + b"\x01\x00")
        f = s.makefile("rb")
        read_varint(f)  # Länge des Pakets
        read_varint(f)  # Paket-ID
        text = f.read(read_varint(f))
    players = json.loads(text.decode("utf-8")).get("players") or {}
    return int(players.get("online", 0)), int(players.get("max", 0))


# ---------------------------------------------------------------------------------------------
# Steam-Status (A2S_INFO, z. B. Enshrouded, Valheim, Palworld)
# ---------------------------------------------------------------------------------------------

A2S_INFO = b"\xFF\xFF\xFF\xFFTSource Engine Query\x00"


def steam_status(address):
    """Gibt (online, max) zurück, oder wirft OSError/ValueError, wenn der Server nicht antwortet."""
    host, _, port = address.strip().rpartition(":")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(A2S_INFO, (host, int(port)))
        data = s.recv(4096)
        if data[4:5] == b"A":  # Der Server will die Anfrage noch einmal mit seinem Challenge-Wert
            s.sendto(A2S_INFO + data[5:9], (host, int(port)))
            data = s.recv(4096)
    if data[4:5] != b"I":
        raise ValueError("keine A2S-Antwort")
    pos = 6  # 4 Byte Kopf, "I", Protokollversion
    for _ in range(4):  # Name, Karte, Ordner, Spiel
        pos = data.index(b"\x00", pos) + 1
    pos += 2  # Steam-App-ID
    return data[pos], data[pos + 1]


def scan_steam(port):
    """Schickt eine A2S-Anfrage an alle Adressen im internen Netz und gibt die erste antwortende zurück."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.3)
        for candidate in internal_net():
            try:
                s.sendto(A2S_INFO, (candidate, port))
            except OSError:
                pass
        end = time.time() + 2
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except OSError:  # Zeitüberschreitung oder "nicht erreichbar" von einer anderen Adresse
                continue
            if data[4:5] in (b"I", b"A"):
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


# Spiel -> (Abfrage, Suche im internen Netz). "anderes": keine Spielerzahl, ob er läuft, sagt Panel oder Skript.
GAMES = {
    "minecraft": (minecraft_status, scan_minecraft),
    "steam": (steam_status, scan_steam),
}
GAME_KINDS = ("steam", "minecraft", "other")
CONDITIONS = ("running", "starting", "stopping", "offline")


# ---------------------------------------------------------------------------------------------
# Steuerung: Panel (Kinetic, Pterodactyl, Pelican) oder eigenes Skript
# ---------------------------------------------------------------------------------------------

class _WithoutRedirect(urllib.request.HTTPRedirectHandler):
    """
    Keiner Umleitung folgen: Sonst ginge der Schlüssel im Kopf Authorization mit an die neue Adresse, und die könnte
    eine ganz andere sein. Eine Umleitung endet so als Fehler (HTTPError 30x).
    """
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(_WithoutRedirect)


def send_request(url, key, method="GET", data=None, size=1_000_000):
    """JSON an eine https-Adresse schicken (Schlüssel als Bearer-Token) und die Antwort als JSON zurückgeben."""
    if not str(url).lower().startswith("https://"):
        raise ValueError(tr_bot("https addresses only"))
    req = urllib.request.Request(
        url, method=method, data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                 "Content-Type": "application/json", "User-Agent": "ts6-manage-bot"})
    with OPENER.open(req, timeout=15) as resp:
        body = resp.read(size)
    return json.loads(body) if body.strip() else {}


def address_ok(text):
    return bool(re.fullmatch(r"[A-Za-z0-9.:-]{1,100}", text or ""))


class Panel:
    """
    Spricht mit der Client-API eines Panels: Kinetic (https://kineticpanel.net/documentation), Pterodactyl oder
    Pelican. Schlüssel mit "ptlc_" als Bearer-Token, Server-ID als 8-stellige Kurzkennung (bei Kinetic auch "serv_...").
    """

    def __init__(self, api_url, api_key):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    def request(self, method, path, data=None):
        return send_request(self.api_url + path, self.api_key, method, data)

    def condition(self, server_id):
        """running, starting, stopping oder offline"""
        data = self.request("GET", f"/api/client/servers/{server_id}/resources")
        # Normal steckt der Zustand in {"attributes": {"current_state": ...}}; zur Sicherheit auch flach.
        for part in (data.get("attributes") or {}, data.get("data") or {}, data):
            if isinstance(part, dict):
                condition = part.get("current_state") or part.get("state")
                if condition:
                    return str(condition).lower()
        raise ValueError(tr_bot("unknown answer from the panel: {data}", data=str(data)[:200]))

    def power(self, server_id, signal_name):
        self.request("POST", f"/api/client/servers/{server_id}/power", {"signal": signal_name})

    def server_list(self):
        """
        Alle Server im Konto: [{"id", "name", "ip", "port"}] mit der Haupt-Adresse (Spiel-Port). Wie bei Pterodactyl:
        GET /api/client, seitenweise, die Adressen unter relationships.allocations. Fremde Werte nur geprüft übernehmen,
        sie landen auf der Webseite.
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
            pages = ((data.get("meta") or {}).get("pagination") or {}).get("total_pages") or 1
            if not isinstance(pages, int) or page >= pages:
                break
            page += 1
        return items


class Script:
    """
    Eigenes Skript für Server ohne Panel (Docker, AMP, Home Assistant …): Der Bot schickt POST an eine https-Adresse,
    {"action": "start" | "restart" | "stop" | "status", "server": Name}, mit dem Schlüssel als Bearer-Token.
    Auf "status" antwortet das Skript {"running": true/false} oder {"state": "running" | "starting" | ...}.
    Ältere Skripte mit "aktion", "laeuft" und "zustand" gehen weiter.
    """

    def __init__(self, url, key):
        self.url = url
        self.key = key

    def send(self, action, name):
        # "aktion" zusätzlich, damit Skripte aus der Zeit vor 1.0.1 weiter laufen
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
