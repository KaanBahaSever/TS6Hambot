"""Kleine Helfer für Channels, Clients und Ränge, die Bot und Webseite beide brauchen."""

import re

from .common import minutes


def afk_channel(channels, configured):
    """
    Der AFK-Channel für Ränge, Übersicht und Twitch: der beim AFK-Mover eingestellte. Ist dort keiner gewählt oder
    wird er nicht gefunden, gilt ein Channel namens „AFK“, sonst der mit „AFK“ im Namen, aber nur, wenn es genau
    einen gibt. Gibt die Channel-ID zurück oder None.
    """
    cid = find_channel(channels, configured) or find_channel(channels, "AFK")
    if cid:
        return cid
    hits = [c["cid"] for c in channels if re.search(r"(?<![a-z0-9])afk(?![a-z0-9])", c.get("channel_name", ""), re.I)]
    return hits[0] if len(hits) == 1 else None


def find_channel(channels, path):
    """
    Findet einen Channel über seinen Pfad ("Bots/Musik"), seinen Namen ("AFK") oder seine ID ("/7").
    Gibt die Channel-ID als Text zurück oder None.
    """
    path = str(path or "").strip()
    if path.startswith("/") and path[1:].isdigit():
        cid = path[1:]
        return cid if any(c.get("cid") == cid for c in channels) else None
    parts = [p.strip().lower() for p in path.split("/") if p.strip()]
    if not parts:
        return None
    pid, cid = "0", None
    for part in parts:
        cid = next((c["cid"] for c in channels
                    if c.get("pid") == pid and c.get("channel_name", "").strip().lower() == part), None)
        if cid is None:
            break
        pid = cid
    if cid:
        return cid
    # Nicht über den Pfad gefunden: irgendein Channel mit dem letzten Namen.
    return next((c["cid"] for c in channels if c.get("channel_name", "").strip().lower() == parts[-1]), None)


def channel_path(channels, cid):
    """Pfad eines Channels wie „Community/Streams“, so wie ihn manage.json versteht."""
    after_id = {c.get("cid"): c for c in channels}
    parts, c = [], after_id.get(str(cid))
    while c is not None and len(parts) < 20:
        parts.append(c.get("channel_name", ""))
        c = after_id.get(c.get("pid"))
    return "/".join(reversed(parts)) or str(cid)


def channel_ref(channels, value):
    """Channel über seine ID (Zahl) oder wie bei find_channel über Pfad oder Namen."""
    if isinstance(value, int) or str(value or "").strip().isdigit():
        cid = str(value).strip()
        return cid if cid != "0" and any(c.get("cid") == cid for c in channels) else None
    return find_channel(channels, value)


def num(client, key):
    try:
        return int(client.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def icon_value(crc):
    """TeamSpeak kennt ein hochgeladenes Icon an der CRC32-Prüfsumme der Datei. Im Recht i_icon_id steht sie mit Vorzeichen."""
    return crc - 2 ** 32 if crc >= 2 ** 31 else crc


def rank_group_name(level):
    """So heißt die Servergruppe im TeamSpeak, z. B. „Legende · 1000 h“ (TeamSpeak erlaubt höchstens 30 Zeichen)."""
    return f"{level.get('name', '')} · {minutes(level.get('hours')):g} h"[:30]


# Pro Spieleserver ein Status-Channel, darunter die Steuer-Channels (Einstellungen in manage.json, in dieser
# Reihenfolge). Gibt es einen Spacer mit diesem Namen (z. B. „[cspacer]Gameserver“), kommen neue Status-Channels auf
# oberster Ebene direkt darunter. Ältere Einrichtungen haben stattdessen einen Überchannel mit diesem Namen.
PARENT_CHANNEL = "Gameserver"
GAME_CHANNELS = ("status_channel_id", "start_channel_id", "restart_channel_id", "stop_channel_id")


# TeamSpeak kennt ein hochgeladenes Icon an der CRC32-Prüfsumme der Datei, hier die von icons/64/16-gameserver.png.
# Auflisten, welche Icons auf dem TS-Server liegen, lässt die TS6-Web-Query nicht zu (Fehler 5120).
GAMESERVER_ICON = 1961329454
# Diese Rechte bekommt ein neuer Channel vom Ersteller mit; sie sperren ihn für alle mit weniger Power als der Bot.
BLOCK_CHANNEL = ("i_channel_needed_modify_power", "i_channel_needed_delete_power",
                   "i_channel_needed_permission_modify_power")


def is_spacer(name):
    return "spacer" in name.lower() and name.startswith("[")


def games_spacer(channels):
    """Der Spacer für die Spieleserver: auf oberster Ebene, mit „Gameserver“ im Namen. Gibt seine ID zurück oder None."""
    return next((c["cid"] for c in channels if c.get("pid", "0") == "0" and is_spacer(c.get("channel_name", ""))
                 and PARENT_CHANNEL.lower() in c["channel_name"].lower()), None)
