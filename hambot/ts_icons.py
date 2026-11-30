"""
Icons from TeamSpeak. The bot can't download them: the Web Query of TS6 has no file transfer (error 5120 “out of
scope”). But it can list which ones exist. The ID of an icon is the CRC32 checksum of the file, exactly what is in the
permission i_icon_id. If you upload the same file in the dashboard, it is stored next to it as hambot/icons/ts_<ID>.png,
and the bot knows it is in TeamSpeak.
"""

import os
import zlib

from .common import log
from .i18n import tr_bot
from .icons import ICONS, FOLDER
from .query import patient, QueryError

IMAGES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")   # PNG, JPEG, GIF: what TeamSpeak takes as an icon
LARGEST = 100 * 1024   # TeamSpeak takes icons only up to 8 KB, anything bigger here is surely something else


def icon_ids(q):
    """
    The IDs of the icons on the TS server: (IDs, whether these are all). All of them are only in the file list. TS6 does
    not give that out via the Web Query (error 5120), then only the icons that server groups, channel groups and
    channels use right now. The bot does not see a freshly uploaded, still unused icon then. IDs below 1000 are built
    in.
    """
    ids = set()
    all_items = True
    try:
        for file in patient(q, "ftgetfilelist", {"cid": 0, "cpw": "", "path": "/icons/"}):
            name = str(file.get("name") or "")
            if name.startswith("icon_") and name[5:].isdigit():
                ids.add(int(name[5:]))
    except QueryError as e:
        all_items = False
        log(tr_bot("Icons: the TS server does not give out the file list ({error}), taking the icons of groups and channels.", error=e))
    for command, field, flags in (("servergrouplist", "iconid", ()), ("channelgrouplist", "iconid", ()),
                                ("channellist", "channel_icon_id", ("-icon",))):
        for record in patient(q, command, flags=flags):
            value = str(record.get(field) or "0")
            if value.lstrip("-").isdigit() and int(value):
                ids.add(int(value) & 0xFFFFFFFF)   # signed in the permission, unsigned as a file
    return sorted(i for i in ids if i >= 1000), all_items


def clean_up(ids):
    """Removes ts_<ID>.png whose icon does not exist in TeamSpeak. Returns how many."""
    gone = 0
    files = [d[:-4] for d in os.listdir(FOLDER) if d.endswith(".png")] if os.path.isdir(FOLDER) else []
    for name in sorted(set(ICONS) | set(files)):
        if not name.startswith("ts_") or not name[3:].isdigit() or int(name[3:]) in ids:
            continue
        try:
            os.remove(os.path.join(FOLDER, name + ".png"))
        except OSError:
            pass
        ICONS.pop(name, None)
        gone += 1
    return gone


def save_icons(files):
    """
    Icons someone uploads in the rank wizard: list of (file name, bytes). TeamSpeak knows an icon by the CRC32 checksum
    of the file, so the same file as in the TS program ends up as ts_<ID>.png. Returns (list of (file name, ID), list of
    file names that were no image or too big).
    """
    os.makedirs(FOLDER, exist_ok=True)
    new, broken = [], []
    for name, data in files:
        if not data.startswith(IMAGES) or len(data) > LARGEST:
            broken.append(name)
            continue
        icon_id = zlib.crc32(data)
        if f"ts_{icon_id}" not in ICONS:
            with open(os.path.join(FOLDER, f"ts_{icon_id}.png"), "wb") as f:
                f.write(data)
            ICONS[f"ts_{icon_id}"] = data
        new.append((name, icon_id))
    return new, broken
