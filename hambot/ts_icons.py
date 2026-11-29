"""
Icons aus dem TeamSpeak. Herunterladen kann der Bot sie nicht: Die Web Query von TS6 kennt keine Dateiübertragung
(Fehler 5120 „out of scope“). Er kann aber auflisten, welche es gibt. Die ID eines Icons ist die CRC32-Prüfsumme der
Datei, genau die steht im Recht i_icon_id. Lädt man dieselbe Datei im Dashboard hoch, liegt sie als
hambot/icons/ts_<ID>.png daneben, und der Bot weiß, dass sie im TeamSpeak liegt.
"""

import os
import zlib

from .common import log
from .icons import ICONS, FOLDER
from .query import patient, QueryError

IMAGES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")   # PNG, JPEG, GIF: was TeamSpeak als Icon nimmt
LARGEST = 100 * 1024   # TeamSpeak nimmt Icons nur bis 8 KB, größer ist hier sicher etwas anderes


def icon_ids(q):
    """
    Die IDs der Icons auf dem TS-Server: (IDs, ob es alle sind). Alle gibt es nur über die Dateiliste. Die gibt TS6 über
    die Web Query nicht her (Fehler 5120), dann nur die Icons, die Servergruppen, Channelgruppen und Channels gerade
    benutzen. Ein frisch hochgeladenes, noch unbenutztes Icon sieht der Bot dann nicht. IDs unter 1000 sind eingebaut.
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
        log(f"Icons: Die Dateiliste gibt der TS-Server nicht her ({e}), nehme die Icons von Gruppen und Channels.")
    for command, field, flags in (("servergrouplist", "iconid", ()), ("channelgrouplist", "iconid", ()),
                                ("channellist", "channel_icon_id", ("-icon",))):
        for record in patient(q, command, flags=flags):
            value = str(record.get(field) or "0")
            if value.lstrip("-").isdigit() and int(value):
                ids.add(int(value) & 0xFFFFFFFF)   # im Recht mit Vorzeichen, als Datei ohne
    return sorted(i for i in ids if i >= 1000), all_items


def clean_up(ids):
    """Entfernt ts_<ID>.png, deren Icon es im TeamSpeak nicht gibt. Gibt zurück, wie viele."""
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
    Icons, die jemand im Assistenten der Ränge hochlädt: Liste von (Dateiname, Bytes). TeamSpeak kennt ein Icon an der
    CRC32-Prüfsumme der Datei, dieselbe Datei wie im TS-Programm landet deshalb als ts_<ID>.png. Gibt (Liste von
    (Dateiname, ID), Liste der Dateinamen, die kein Bild oder zu groß waren) zurück.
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
