"""Aussehen der Webseite: Icons, CSS, Skript, Menü und kleine HTML-Helfer."""

import hashlib
import html
import json
import os
import re
import time

from ..icons import ICONS
from .. import i18n
from ..i18n import mark, tr


STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def read_file(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


WEEKDAYS = [mark("Monday"), mark("Tuesday"), mark("Wednesday"), mark("Thursday"), mark("Friday"),
              mark("Saturday"), mark("Sunday")]
MONTHS = [mark("January"), mark("February"), mark("March"), mark("April"), mark("May"), mark("June"),
          mark("July"), mark("August"), mark("September"), mark("October"), mark("November"),
          mark("December")]


# Welches eurer Icons zu welchem Channel bzw. welcher Gruppe passt (Teil des Namens -> Icon).
CHANNEL_ICONS = [("gameserver", "game_servers"), ("games", "game_servers"), ("game", "game_servers"), ("bot", "bots"),
                 ("🎵", "music_bot"), ("music", "music_bot"), ("music", "music_bot"), ("upload", "upload"), ("afk", "afk")]
GROUPS_ICONS = [("admin", "admin"), ("member", "member"), ("friend", "friends"), ("dj", "dj"), ("guest", "guest"),
                 ("guest", "guest"), ("bot", "bots")]


def icon_for(name, items, default):
    name = str(name).lower()
    return next((icon for key, icon in items if key in name), default)


def ts_icon(icon_id):
    """
    Das Icon aus dem TeamSpeak (hambot/icons/ts_<ID>.png), wenn der Bot es hat, sonst None. Im Recht i_icon_id und in
    den Listen des TS-Servers steht die ID manchmal mit Vorzeichen, als Datei ohne.
    """
    try:
        number = int(str(icon_id)) & 0xFFFFFFFF
    except ValueError:
        return None
    return f"ts_{number}" if number and f"ts_{number}" in ICONS else None


def icon(name, css_class="ic", title=""):
    # Ein eigenes Bild aus hambot/icons hat Vorrang, sonst das eingebaute SVG, sonst gar keins.
    if name not in ICONS and name not in SVG_ICONS:
        return ""
    t = f" title='{e(title)}'" if title else ""
    extension = "png" if name in ICONS else "svg"
    return f"<img class={css_class} src='/icon/{e(name)}.{extension}' alt=''{t}>"


def _svg(top, bottom, content):
    """Eingebautes Icon: abgerundetes Quadrat mit Farbverlauf, darauf ein weißes Zeichen."""
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0' "
            f"x2='0' y2='1'><stop offset='0' stop-color='{top}'/><stop offset='1' stop-color='{bottom}'/></linearGradient>"
            "</defs><rect width='64' height='64' rx='14' fill='url(#g)'/><g fill='#fff' stroke='#fff' stroke-linecap='round' "
            f"stroke-linejoin='round' stroke-width='0'>{content}</g></svg>")


# Kopfhörer im Logo, auch für die farbigen Logos aus farben.py
LOGO_SYMBOL = ("<path d='M15 40v-8a17 17 0 0 1 34 0v8' fill='none' stroke-width='4.5'/><rect x='12' y='36' width='10' "
                "height='15' rx='3'/><rect x='42' y='36' width='10' height='15' rx='3'/>")
_PERSON ="<circle cx='32' cy='24' r='9'/><path d='M15 50a17 15 0 0 1 34 0z'/>"
_NOTE = ("<path d='M26 44V17l20-5v28' fill='none' stroke-width='4'/><circle cx='21' cy='44' r='6'/>"
         "<circle cx='41' cy='40' r='6'/>")
_GAMEPAD = ("<rect x='9' y='22' width='46' height='23' rx='11.5'/><path d='M19 33.5h10M24 28.5v10' stroke='url(#g)' "
            "stroke-width='4'/><circle cx='41' cy='30' r='3' fill='url(#g)'/><circle cx='46' cy='37' r='3' fill='url(#g)'/>")

# Eingebaute Icons im Stil der eigenen. Liegt ein eigenes PNG mit demselben Namen in hambot/icons, gilt das.
SVG_ICONS = {
    "overview": _svg("#6fe0b0", "#1f9a72", "<path d='M13 32L32 15l19 17' fill='none' stroke-width='5'/>"
                                             "<path d='M20 30v19h24V30L32 20z'/><rect x='28' y='37' width='8' height='12' "
                                             "rx='1' fill='url(#g)'/>"),
    "channels": _svg("#7fb6ff", "#3a6fd8", "<rect x='25' y='11' width='14' height='25' rx='7'/><path d='M18 30a14 14 0 0 0 "
                                        "28 0M32 44v8M24 52h16' fill='none' stroke-width='4'/>"),
    "game_servers": _svg("#c49bff", "#7647d6", _GAMEPAD),
    "music_bot": _svg("#ff9fd2", "#d64a98", _NOTE),
    "logo": _svg("#6fe0d0", "#1f8f9a", LOGO_SYMBOL),
    "groups": _svg("#7fd0ff", "#2f8fd0", "<circle cx='41' cy='23' r='7' opacity='.7'/><path d='M29 46a13 12 0 0 1 "
                                          "25 0z' opacity='.7'/><circle cx='24' cy='25' r='8'/><path d='M10 49a14 13 0 0 "
                                          "1 28 0z'/>"),
    "account": _svg("#b7c2cf", "#6b7786", _PERSON),
    "member": _svg("#7fd0ff", "#2f8fd0", _PERSON),
    "guest": _svg("#b7c2cf", "#6b7786", _PERSON),
    "accounts": _svg("#ffd27f", "#e08a2f", "<circle cx='41' cy='23' r='7' opacity='.7'/><path d='M29 46a13 12 0 0 1 25 0z' "
                                          "opacity='.7'/><circle cx='24' cy='25' r='8'/><path d='M10 49a14 13 0 0 1 28 0z'/>"),
    "activity": _svg("#7ff0d8", "#23a99a", "<path d='M9 34h12l5-12 9 23 5-13h15' fill='none' stroke-width='4.5'/>"),
    "admin": _svg("#ff8f8f", "#d63a3a", "<path d='M32 11l17 6v14c0 11-7 18-17 22-10-4-17-11-17-22V17z'/>"),
    "bots": _svg("#9fe7ff", "#3a9fc8", "<path d='M32 22v-8' stroke-width='3'/><circle cx='32' cy='12' r='3.5'/>"
                                       "<rect x='15' y='22' width='34' height='25' rx='7'/><circle cx='25' cy='34' r='3.5' "
                                       "fill='url(#g)'/><circle cx='39' cy='34' r='3.5' fill='url(#g)'/>"),
    "afk": _svg("#9aa7ff", "#4a54c8", "<path d='M39 12a20 20 0 1 0 13 30 16 16 0 1 1-13-30z'/>"),
    "upload": _svg("#8fe08f", "#2f9a4a", "<path d='M32 43V17M21 28l11-11 11 11M18 49h28' fill='none' stroke-width='5'/>"),
    "dj": _svg("#ffb37f", "#e0602f", "<path d='M15 40v-8a17 17 0 0 1 34 0v8' fill='none' stroke-width='4'/>"
                                     "<rect x='12' y='36' width='10' height='15' rx='3'/><rect x='42' y='36' width='10' "
                                     "height='15' rx='3'/>"),

    "statistics": (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0' x2='0' y2='1'>"
        "<stop offset='0' stop-color='#5fb4ff'/><stop offset='1' stop-color='#2f6fe0'/></linearGradient></defs>"
        "<rect width='64' height='64' rx='14' fill='url(#g)'/><g fill='#fff'><rect x='15' y='34' width='8' height='15' rx='2'/>"
        "<rect x='28' y='25' width='8' height='24' rx='2'/><rect x='41' y='15' width='8' height='34' rx='2'/></g></svg>"),
    "settings": (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0' x2='0' y2='1'>"
        "<stop offset='0' stop-color='#9aa7b5'/><stop offset='1' stop-color='#5c6876'/></linearGradient></defs>"
        "<rect width='64' height='64' rx='14' fill='url(#g)'/><g fill='#fff' transform='translate(32 32)'>"
        + "".join(f"<rect x='-4.5' y='-21' width='9' height='10' rx='2' transform='rotate({w})'/>" for w in range(0, 360, 45))
        + "<circle r='14'/></g><circle cx='32' cy='32' r='6' fill='#6d7987'/></svg>"),
}

SVG_ICONS["friends"] = SVG_ICONS["accounts"]   # Gruppe „Friends“

CSS = read_file("style.css")


def style_classes():
    """
    Klassen für Werte, die sich ändern (Balken in Prozent, Tiefe im Channelbaum, Farbe der Avatare). Die
    Content-Security-Policy erlaubt kein style="…" im HTML, deshalb steht jeder mögliche Wert als Klasse in der CSS-Datei.
    """
    parts = []
    for n in range(101):
        parts.append(f".bw-{n}{{width:{n}%!important}}.bh-{n}{{height:{n}%!important}}.bl-{n}{{left:{n}%!important}}"
                     f".bb-{n}{{bottom:calc({n}% + 14px)!important}}"
                     f".dw-{n}{{width:{n}%!important;background-size:{10000 / n if n else 100:.0f}% 100%!important}}")
    parts += [f".t-{n}{{--t:{n}!important}}" for n in range(31)]
    parts += [f".av-h{h}{{background:hsl({h} 38% 38%)!important}}" for h in range(0, 360, 10)]
    parts += [f".hpx-{n}{{height:{n}px!important}}" for n in (8, 9, 10, 11, 12, 13, 14, 16, 18, 22, 30, 36)]
    parts += [f".pw-{n}{{width:{n}px!important}}" for n in (14, 16, 38, 70, 74, 80, 82, 96, 104, 110, 160)]
    return "\n/* Erzeugt in aussehen.py (stil_klassen) */\n" + "".join(parts) + "\n"


# Lädt die Seite alle 30 Sekunden neu (bei Ladekarten schneller), aber nicht, solange ein Menü offen ist, ein Feld den
# Fokus hat oder in einem Formular schon etwas geändert wurde. Dazu Suche in Listen und Knöpfe, die „arbeiten“.
SCRIPT = read_file("script.js")
# Das Skript kommt als eigene Datei (/script.js), nicht im HTML. Die Nummer dahinter ändert sich mit dem Inhalt, so lädt
# der Browser nach einem Update gleich das neue.
SCRIPT_VERSION = hashlib.sha256(SCRIPT.encode()).hexdigest()[:10]
# Texte, die skript.js mit TR('…') übersetzt. Die Seite legt ihre Übersetzung als JSON-Block dazu (kein Skript im HTML).
SCRIPT_TEXTS = {m.group(1).replace("\\'", "'") for m in re.finditer(r"\bTR\('((?:[^'\\]|\\.)*)'", SCRIPT)}

# Schriften Inter und Inter Tight (SIL Open Font License, statisch/schriften) kommen vom Bot selbst, nicht von Google:
# So geht keine Adresse der Besucher an Dritte.
FONT_FILES = {}
for _file in sorted(os.listdir(os.path.join(STATIC, "fonts"))):
    if _file.endswith(".woff2"):
        with open(os.path.join(STATIC, "fonts", _file), "rb") as _f:
            FONT_FILES[_file] = _f.read()
_LATIN = ("U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, "
          "U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD")
_LATIN_EXT = ("U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, "
              "U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF")
FONT_CSS = "".join(
    f"@font-face{{font-family:'{family}';font-style:normal;font-weight:100 900;font-display:swap;"
    f"src:url(/fonts/{file}-{part}.woff2) format('woff2');unicode-range:{area}}}"
    for family, file in (("Inter", "inter"), ("Inter Tight", "intertight"))
    for part, area in (("latin-ext", _LATIN_EXT), ("latin", _LATIN)))

# Die ganze CSS-Datei (/style.css): Schriften, stil.css und die erzeugten Klassen. Die Farbpunkte hängt stil_datei() an.
CSS = FONT_CSS + "\n" + CSS + style_classes()


def style_file():
    """Inhalt von /style.css und ein kurzer Hash für die Adresse (?v=…), damit der Browser nach einem Update neu lädt."""
    from .colors import COLOR_CSS
    content = CSS + "\n" + COLOR_CSS + "\n"
    return content, hashlib.sha256(content.encode()).hexdigest()[:10]

# Das Menü: Gruppen mit Icon, ob nur der Admin sie sieht, und ihre Seiten (Adresse, Icon, Name). Ein Eintrag mit
# „freund“ dahinter steht nur bei Konten ohne Admin: Der Musikbot steht für den Admin unter Bot (dort mit Einstellungen),
# für Freunde unter Server (nur ansehen), so steht er nie doppelt im Menü.
# /account (Passwort und Farbe) steht nicht im Menü, sondern unten in der Seitenleiste.
MENU = [(mark("Insights"), "home", False, [("/", "home", mark("Overview")), ("/statistics", "stat", mark("Statistics")),
                                                ("/activity", "akt", mark("Activity"))]),
         ("Server", "mic", False, [("/channels", "mic", "Channels"), ("/groups", "crowd", mark("Groups")),
                                   ("/game-servers", "pad", mark("Game servers")),
                                   ("/music-bot", "music", "Musikbot", "friend")]),
         ("Bot", "bot", True, [("/features", "bot", mark("Features")), ("/music-bot", "music", "Musikbot"),
                               ("/ranks", "rank", mark("Ranks")), ("/twitch", "funk", "Twitch")]),
         (mark("Admin"), "plate", True, [("/security", "plate", mark("Security")),
                                                 ("/accounts", "identity", mark("Accounts")),
                                                 ("/connection", "plug", mark("Connection"))])]


def in_menu(record, admin):
    """Ob ein Menüeintrag für dieses Konto sichtbar ist (siehe „freund“ in MENUE)."""
    return len(record) < 4 or not admin


def menu_group(path, admin):
    """In welcher Gruppe des Menüs die Seite für dieses Konto steht (für die Zeile über dem Titel)."""
    return next((g for g, _, admin_only, items in MENU if admin or not admin_only
                 for record in items if record[0] == path and in_menu(record, admin)), PAGES[path][1])


# Adresse -> (Name der Seite, Gruppe im Menü, nur für den Admin). Steht eine Seite zweimal im Menü, gilt der erste
# Eintrag (der Musikbot ist unter Server für alle erreichbar).
PAGES = {}
for _group, _, _only_admin, _list in MENU:
    for _path, _, _text, *_ in _list:
        PAGES.setdefault(_path, (_text, _group, _only_admin))
PAGES["/account"] = (mark("My account"), "Mein Konto", False)
PAGES["/components"] = (mark("Components"), "Verwaltung", True)   # Nachschlagewerk der Bausteine, nicht im Menü
PAGES_PATHS = set(PAGES) | {"/settings"}   # /settings leitet auf die neuen Seiten weiter


# Linien-Icons für Menü und Knöpfe (24er Raster, Strich in currentColor). Stehen einmal pro Seite als <symbol>,
# benutzt werden sie mit li("name").
DIVIDERS = {
    "handle": "<path d='M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01' stroke-width='2.6'/>",
    "silent": "<path d='M9 9V6.5a3 3 0 0 1 5.6-1.5M15 11v.5a3 3 0 0 1-4.3 2.7M6 11.5a6 6 0 0 0 9.7 4.7M18 11.5c0 .7-.1 1.4-.3 2M12 17.5V20M4 4l16 16'/>",
    "bubble": "<path d='M3 2.5h10A1.5 1.5 0 0 1 14.5 4v6A1.5 1.5 0 0 1 13 11.5H8l-3.2 2.6v-2.6H3A1.5 1.5 0 0 1 1.5 10V4A1.5 1.5 0 0 1 3 2.5z' fill='currentColor' fill-opacity='.22' transform='scale(1.5)'/>",
    "home": "<path d='M3.5 10.5 12 3.5l8.5 7V20a1 1 0 0 1-1 1H15v-6H9v6H4.5a1 1 0 0 1-1-1z'/>",
    "stat": "<path d='M4 20V11M10 20V5M16 20v-6M21 20H3'/>",
    "akt": "<path d='M3 12h4l3-7 4 14 3-7h4'/>",
    "mic": "<rect x='9' y='3' width='6' height='11' rx='3'/><path d='M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21'/>",
    "crowd": "<circle cx='9' cy='8' r='3.5'/><path d='M2.5 20a6.5 6.5 0 0 1 13 0M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.6a6.5 6.5 0 0 1 3.5 5.4'/>",
    "pad": "<rect x='2.5' y='7' width='19' height='11' rx='5.5'/><path d='M7 12.5h4M9 10.5v4M15.5 11.5h.01M17.8 13.8h.01'/>",
    "music": "<path d='M9 18V5.5l11-2V16'/><circle cx='6' cy='18' r='3'/><circle cx='17' cy='16' r='3'/>",
    "bot": "<rect x='4' y='8' width='16' height='12' rx='3.5'/><path d='M12 8V4.5M9 14h.01M15 14h.01'/><circle cx='12' cy='3.5' r='1'/>",
    "rank": "<circle cx='12' cy='9' r='5.5'/><path d='M8.6 13.4 7 21l5-2.6L17 21l-1.6-7.6'/>",
    "funk": "<circle cx='12' cy='12' r='1.8'/><path d='M15.5 8.5a5 5 0 0 1 0 7M8.5 15.5a5 5 0 0 1 0-7M18.4 5.6a9 9 0 0 1 0 12.8M5.6 18.4a9 9 0 0 1 0-12.8'/>",
    "plate": "<path d='M12 3 19.5 6v5.5c0 4.7-3.2 7.9-7.5 9.5-4.3-1.6-7.5-4.8-7.5-9.5V6z'/>",
    "identity": "<rect x='3' y='5' width='18' height='14' rx='2.5'/><circle cx='9' cy='11' r='2.3'/><path d='M5.6 16.3a3.5 3.5 0 0 1 6.8 0M15 10h3.5M15 13.5h2.5'/>",
    "plug": "<path d='M9 3v5M15 3v5M6.5 8h11v3a5.5 5.5 0 0 1-11 0zM12 16.5V21'/>",
    "person": "<circle cx='12' cy='8' r='4'/><path d='M4.5 21a7.5 7.5 0 0 1 15 0'/>",
    "right": "<path d='m9 6 6 6-6 6'/>",
    "down": "<path d='m6 9 6 6 6-6'/>",
    "plus": "<path d='M12 5v14M5 12h14'/>",
    "x": "<path d='M6 6l12 12M18 6 6 18'/>",
    "lock": "<rect x='5' y='11' width='14' height='10' rx='2.5'/><path d='M8 11V7.5a4 4 0 0 1 8 0V11'/>",
    "search": "<circle cx='11' cy='11' r='6.5'/><path d='m20 20-4-4'/>",
    "clock": "<circle cx='12' cy='12' r='8.5'/><path d='M12 7.5V12l3 2'/>",
    "out": "<path d='M14 4h4.5a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5H14M10 8l-4 4 4 4M6 12h10'/>",
    "tick": "<path d='m5 12.5 4.5 4.5L19 7.5'/>",
    "message": "<path d='M4 5h16v11H9l-5 4z'/>",
    "target": "<circle cx='12' cy='12' r='8.5'/><circle cx='12' cy='12' r='4.5'/><path d='M12 12h.01'/>",
    "moon": "<path d='M19.5 14.5A8 8 0 1 1 9.5 4.5a6.3 6.3 0 0 0 10 10z'/>",
    "door": "<path d='M6 21V4.5A1.5 1.5 0 0 1 7.5 3h9A1.5 1.5 0 0 1 18 4.5V21M3.5 21h17M14.5 12.5v.01'/>",
    "folder": "<path d='M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.2h8.5A1.5 1.5 0 0 1 21 8.7V18a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18z'/><path d='M12 10.5v6M9 13.5h6'/>",
    "menu": "<path d='M4 7h16M4 12h16M4 17h16'/>",
    "up": "<path d='M7 17 17 7M8.5 7H17v8.5'/>",
    "new": "<path d='M20 11.5a8 8 0 1 1-2.4-5.7M20 4v5h-5'/>",
    "eye": "<path d='M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z'/><circle cx='12' cy='12' r='3'/>",
    "info": "<circle cx='12' cy='12' r='8.5'/><path d='M12 11v5M12 8v.01'/>",
    "headphones": "<path d='M4.5 15v-3a7.5 7.5 0 0 1 15 0v3'/><rect x='3.5' y='14' width='4.5' height='6.5' rx='1.5'/>"
                  "<rect x='16' y='14' width='4.5' height='6.5' rx='1.5'/>",
    "dots": "<circle cx='12' cy='5.5' r='1.2' fill='currentColor'/><circle cx='12' cy='12' r='1.2' fill='currentColor'/>"
              "<circle cx='12' cy='18.5' r='1.2' fill='currentColor'/>",
    "image": "<rect x='3.5' y='4.5' width='17' height='15' rx='2.5'/><circle cx='9' cy='10' r='1.8'/><path d='m20.5 16-5-5-9 8.5'/>",
    "send": "<path d='M4 12 20 4l-4 16-4-7z'/><path d='m12 13 8-9'/>",
    "play": "<path d='M8 5.8v12.4a.8.8 0 0 0 1.2.7l9.9-6.2a.8.8 0 0 0 0-1.4L9.2 5.1a.8.8 0 0 0-1.2.7z'/>",
    "stop": "<rect x='6' y='6' width='12' height='12' rx='2'/>",
    "restart": "<path d='M20 12a8 8 0 1 1-2.3-5.7M20 4v4.5h-4.5'/>",
    "cloud": "<path d='M7 18.5h10.5a4 4 0 0 0 .5-7.97A6 6 0 0 0 6.3 9.6 4.5 4.5 0 0 0 7 18.5z'/>",
    "server": "<rect x='4' y='4' width='16' height='7' rx='1.5'/><rect x='4' y='13' width='16' height='7' rx='1.5'/>"
              "<path d='M8 7.5h.01M8 16.5h.01'/>",
    "code": "<path d='m9 7-5 5 5 5M15 7l5 5-5 5'/>",
    "pen": "<path d='M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17z'/>",
}
SPRITE = ("<svg width=0 height=0 class='u-abs' aria-hidden=true><defs>"
          + "".join(f"<symbol id=i-{n} viewBox='0 0 24 24'>{content}</symbol>" for n, content in DIVIDERS.items())
          + "</defs></svg>")


def li(name, css_class=""):
    """Ein Linien-Icon aus LINIEN (siehe SPRITE)."""
    return f"<svg class='i{' ' + css_class if css_class else ''}' aria-hidden=true><use href='#i-{name}'/></svg>"


def pill(text, kind=""):
    """Kleine Status-Pille. art: ok, warn, bad, akzent oder leer (grau)."""
    return f"<span class='pill{' ' + kind if kind else ''}'>{text}</span>"


def loading_card(title, snapshot="", hint="", lines=4, seconds=3):
    """
    Ladezustand für alles, was dauert (Rechte lesen, Falle einrichten, Ränge anlegen …): Kreisel, Fortschrittsbalken und
    graue Platzhalterzeilen. Steht im Stand „3 von 18“, füllt sich der Balken so weit, sonst läuft er unbestimmt.
    Die Seite lädt sich dabei alle paar Sekunden neu (data-reload, siehe skript.js).
    """
    number = re.search(r"(\d+) (?:von|of|/) (\d+)", str(snapshot))
    if number and int(number.group(2)):
        bar = f"<div class=prog><i class=bw-{min(100, int(number.group(1)) * 100 // int(number.group(2)))}></i></div>"
    else:
        bar = "<div class='prog opened'><i></i></div>"
    place = "".join("<div class=sk-line><span class='sk q'></span>"
                    f"<span class='sk bw-{55 + i * 13 % 35}'></span><span class=sk></span><span class=sk></span></div>"
                    for i in range(lines))
    return (f"<div class=loading role=status data-reload={seconds}><div class=loading-head><span class=spin></span>"
            f"<b>{title}</b>{f'<span class=snapshot>{e(snapshot)}</span>' if snapshot else ''}</div>{bar}"
            f"{f'<p class=hint>{hint}</p>' if hint else ''}"
            f"{f'<div class=sk-lines aria-hidden=true>{place}</div>' if lines else ''}</div>")


def tile(title, value, nested="", extra="", link="", light=False):
    """KPI-Kachel oben auf einer Seite: Titel, große Zahl, Zeile darunter. hell: mit Leuchten in der Akzentfarbe."""
    css_class = "panel kpi" + (" hl" if light else "")
    opening, closing = (f"<a class='{css_class} link' href='{link}'>", "</a>") if link else (f"<div class='{css_class}'>", "</div>")
    return (f"{opening}<span class=lbl>{e(title)}</span><b class=val>{value}</b>"
            f"{f'<span class=sub>{nested}</span>' if nested else ''}{extra}{closing}")


def dots_drawer(share, text=""):
    """Gepunktete Leiste (wie eine Füllstandsanzeige), anteil in Prozent."""
    share = max(0.0, min(100.0, share))
    # Am Rand steht das Schild neben dem Punkt statt mittig darüber, sonst ragt es aus der Kachel.
    n = round(share)
    page_ = " left" if share < 20 else " right" if share > 80 else ""
    plate = f"<b class='bl-{n}{page_}'>{e(text)}</b>" if text else ""
    return (f"<div class=dotbar role=img aria-label='{tr('{percent} percent', percent=f'{share:.0f}')}'><i class=dw-{n}></i>"
            f"{plate}</div>")


def page(title, content, script="", color="mint"):
    # farbe: Name aus farben.FARBEN. Die Klasse f-<name> am <html> tauscht in stil.css die Töne der Seite aus.
    # Hinweis, falls https nicht geklappt hat und die Seite unverschlüsselt läuft
    from .server import Website  # erst hier, weil server.py dieses Modul selbst importiert
    if not Website.https:
        content = ("<div class=warning_band>" + tr("This page runs without https. Passwords travel unencrypted. The bot's "
                                              "console says what is wrong.") + "</div>") + content
    js = f"<script src='/script.js?v={SCRIPT_VERSION}'></script>" if script else ""
    text_map = i18n.selection(SCRIPT_TEXTS) if script else {}
    if text_map:
        data = json.dumps(text_map, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        js = f"<script type=application/json id=hb-language>{data}</script>" + js
    logo = "logo" if "logo" in ICONS else f"logo_{color}"
    if logo not in ICONS and logo not in SVG_ICONS:
        logo = "logo"
    favicon = f"<link rel=icon href='/icon/{logo}.{'png' if logo in ICONS else 'svg'}'>"
    from ..i18n import current
    return (f"<!doctype html><html lang={e(current())} class=f-{e(color)}><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'><title>{title}</title>"
            f"{favicon}<link rel=stylesheet href='/style.css?v={style_file()[1]}'></head><body>{SPRITE}"
            # Grund: leises Punktfeld am Rand und ein stiller Schein in der Farbe der Seite (stil.css, „Grund, leise“)
            f"<div class=bg></div><div class=aurora></div>{content}{js}</body></html>")


def e(text):
    return html.escape(str(text), quote=True)


def duration(ms):
    sec = int(ms) // 1000
    if sec < 60:
        return ""
    if sec < 3600:
        return f"{sec // 60} min"
    return f"{sec // 3600} h {sec % 3600 // 60} min"


def avatar(name):
    color = sum(ord(ch) for ch in name) * 47 % 360 // 10 * 10   # 36 Töne, als Klasse av-h… (siehe STIL_KLASSEN)
    letter = next((ch for ch in name if ch.isalnum()), "?").upper()
    # Jede Person behält ihre Farbe (aus dem Namen), aber flach und gedämpft, damit die Liste ruhig bleibt.
    return f"<div class='av av-h{color}'>{e(letter)}</div>"


def hidden(**fields):
    return "".join(f"<input type=hidden name={k} value='{e(v)}'>" for k, v in fields.items())


def time_of_day(moment):
    return time.strftime("%H:%M", time.localtime(moment))
