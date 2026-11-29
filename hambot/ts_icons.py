"""
Icons aus dem TeamSpeak. Herunterladen kann der Bot sie nicht: Die Web Query von TS6 kennt keine Dateiübertragung
(Fehler 5120 „out of scope“). Er kann aber auflisten, welche es gibt. Die ID eines Icons ist die CRC32-Prüfsumme der
Datei, genau die steht im Recht i_icon_id. Lädt man dieselbe Datei im Dashboard hoch, liegt sie als
hambot/icons/ts_<ID>.png daneben, und der Bot weiß, dass sie im TeamSpeak liegt.
"""

import os
import zlib

from .grundlagen import log
from .icons import ICONS, ORDNER
from .query import geduldig, QueryError

BILDER = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")   # PNG, JPEG, GIF: was TeamSpeak als Icon nimmt
GROESSTE = 100 * 1024   # TeamSpeak nimmt Icons nur bis 8 KB, größer ist hier sicher etwas anderes


def icon_ids(q):
    """
    Die IDs der Icons auf dem TS-Server: (IDs, ob es alle sind). Alle gibt es nur über die Dateiliste. Die gibt TS6 über
    die Web Query nicht her (Fehler 5120), dann nur die Icons, die Servergruppen, Channelgruppen und Channels gerade
    benutzen. Ein frisch hochgeladenes, noch unbenutztes Icon sieht der Bot dann nicht. IDs unter 1000 sind eingebaut.
    """
    ids = set()
    alle = True
    try:
        for datei in geduldig(q, "ftgetfilelist", {"cid": 0, "cpw": "", "path": "/icons/"}):
            name = str(datei.get("name") or "")
            if name.startswith("icon_") and name[5:].isdigit():
                ids.add(int(name[5:]))
    except QueryError as e:
        alle = False
        log(f"Icons: Die Dateiliste gibt der TS-Server nicht her ({e}), nehme die Icons von Gruppen und Channels.")
    for befehl, feld, flags in (("servergrouplist", "iconid", ()), ("channelgrouplist", "iconid", ()),
                                ("channellist", "channel_icon_id", ("-icon",))):
        for eintrag in geduldig(q, befehl, flags=flags):
            wert = str(eintrag.get(feld) or "0")
            if wert.lstrip("-").isdigit() and int(wert):
                ids.add(int(wert) & 0xFFFFFFFF)   # im Recht mit Vorzeichen, als Datei ohne
    return sorted(i for i in ids if i >= 1000), alle


def aufraeumen(ids):
    """Entfernt ts_<ID>.png, deren Icon es im TeamSpeak nicht gibt. Gibt zurück, wie viele."""
    weg = 0
    dateien = [d[:-4] for d in os.listdir(ORDNER) if d.endswith(".png")] if os.path.isdir(ORDNER) else []
    for name in sorted(set(ICONS) | set(dateien)):
        if not name.startswith("ts_") or not name[3:].isdigit() or int(name[3:]) in ids:
            continue
        try:
            os.remove(os.path.join(ORDNER, name + ".png"))
        except OSError:
            pass
        ICONS.pop(name, None)
        weg += 1
    return weg


def icons_speichern(dateien):
    """
    Icons, die jemand im Assistenten der Ränge hochlädt: Liste von (Dateiname, Bytes). TeamSpeak kennt ein Icon an der
    CRC32-Prüfsumme der Datei, dieselbe Datei wie im TS-Programm landet deshalb als ts_<ID>.png. Gibt (Liste von
    (Dateiname, ID), Liste der Dateinamen, die kein Bild oder zu groß waren) zurück.
    """
    os.makedirs(ORDNER, exist_ok=True)
    neu, kaputt = [], []
    for name, daten in dateien:
        if not daten.startswith(BILDER) or len(daten) > GROESSTE:
            kaputt.append(name)
            continue
        icon_id = zlib.crc32(daten)
        if f"ts_{icon_id}" not in ICONS:
            with open(os.path.join(ORDNER, f"ts_{icon_id}.png"), "wb") as f:
                f.write(daten)
            ICONS[f"ts_{icon_id}"] = daten
        neu.append((name, icon_id))
    return neu, kaputt
