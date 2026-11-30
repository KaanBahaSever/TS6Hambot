"""Small helpers for channels, clients and ranks that bot and website both need."""

import re

from .common import minutes


def afk_channel(channels, configured):
    """
    The AFK channel for ranks, overview and Twitch: the one set in the AFK mover. If none is chosen there or it is not
    found, a channel named “AFK” counts, otherwise the one with “AFK” in its name, but only if there is exactly one.
    Returns the channel ID or None.
    """
    cid = find_channel(channels, configured) or find_channel(channels, "AFK")
    if cid:
        return cid
    hits = [c["cid"] for c in channels if re.search(r"(?<![a-z0-9])afk(?![a-z0-9])", c.get("channel_name", ""), re.I)]
    return hits[0] if len(hits) == 1 else None


def find_channel(channels, path):
    """
    Finds a channel by its path ("Bots/Music"), its name ("AFK") or its ID ("/7"). Returns the channel ID as text or
    None.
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
    # Not found by path: any channel with the last name.
    return next((c["cid"] for c in channels if c.get("channel_name", "").strip().lower() == parts[-1]), None)


def channel_path(channels, cid):
    """Path of a channel like “Community/Streams”, the way manage.json understands it."""
    after_id = {c.get("cid"): c for c in channels}
    parts, c = [], after_id.get(str(cid))
    while c is not None and len(parts) < 20:
        parts.append(c.get("channel_name", ""))
        c = after_id.get(c.get("pid"))
    return "/".join(reversed(parts)) or str(cid)


def channel_ref(channels, value):
    """Channel by its ID (number) or like find_channel by path or name."""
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
    """TeamSpeak knows an uploaded icon by the CRC32 checksum of the file. The permission i_icon_id holds it signed."""
    return crc - 2 ** 32 if crc >= 2 ** 31 else crc


def rank_group_name(level):
    """The name of the server group in TeamSpeak, e.g. “Legend · 1000 h” (TeamSpeak allows at most 30 characters)."""
    return f"{level.get('name', '')} · {minutes(level.get('hours')):g} h"[:30]


# Per game server a status channel, below it the control channels (settings in manage.json, in this order). If there is
# a spacer with this name (e.g. “[cspacer]Gameserver”), new status channels go on the top level right below it. Older
# setups have a parent channel with this name instead.
PARENT_CHANNEL = "Gameserver"
GAME_CHANNELS = ("status_channel_id", "start_channel_id", "restart_channel_id", "stop_channel_id")


# TeamSpeak knows an uploaded icon by the CRC32 checksum of the file, here the one of icons/64/16-gameserver.png. The
# TS6 Web Query does not allow listing which icons are on the TS server (error 5120).
GAMESERVER_ICON = 1961329454
# A new channel gets these permissions from its creator; they lock it for everyone with less power than the bot.
BLOCK_CHANNEL = ("i_channel_needed_modify_power", "i_channel_needed_delete_power",
                   "i_channel_needed_permission_modify_power")


def is_spacer(name):
    return "spacer" in name.lower() and name.startswith("[")


def games_spacer(channels):
    """The spacer for the game servers: on the top level, with “Gameserver” in its name. Returns its ID or None."""
    return next((c["cid"] for c in channels if c.get("pid", "0") == "0" and is_spacer(c.get("channel_name", ""))
                 and PARENT_CHANNEL.lower() in c["channel_name"].lower()), None)
