"""
Collects all translatable texts from the code (tr("…") in Python, TR("…") in script.js) and syncs the language files in
languages/: new texts are added empty, unused ones are removed, translations stay. The texts are grouped by where they
appear in the dashboard (menu order), in each group in the order of the code, and every file starts with a short guide.

    python tools/languages.py          sync all language files, count missing translations, list broken ones
    python tools/languages.py fr       create or sync languages/fr.json (template to translate)
"""

import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "languages")
sys.path.insert(0, ROOT)

from hambot.i18n import fits, flatten  # noqa: E402

HOW_TO = [
    "How to translate: leave the left side (English) as it is and write your translation on the right, between the "
    "quotes.",
    "An empty right side shows the English text, so you can translate bit by bit.",
    "Keep everything in {curly braces} exactly as it is, e.g. {name} or {count}: the bot puts names and numbers there. "
    "You may move it to another place in the sentence.",
    "Keep HTML like <b>…</b> or <a href='…'>…</a> as well and translate only the words between the tags.",
    "Don't type a plain quotation mark inside a text, use typographic quotes like “ ” or „ “ instead.",
    "Fill in _name with the name of your language, written in your language (e.g. Français). It shows in the "
    "language menu.",
    "The texts are grouped by where they appear, _about says where. Keys starting with _ are notes: don't translate "
    "them (except _name).",
    "Check your file with: python tools/languages.py. It counts what is missing and lists texts whose {placeholders} "
    "or tags differ from the English. The bot shows those in English until they are fixed.",
    "Restart the bot. Everyone picks their language under My account (bottom left), admins set the bot's language "
    "for the console and TeamSpeak there too.",
]

# Groups in the order of the dashboard menu: (name, where the texts appear, files). Files missing here go to "Other".
GROUPS = [
    ("Menu, page frame and sign-in",
     "Side menu, page titles, buttons used on many pages, the sign-in page and the changelog.",
     ["hambot/web/layout.py", "hambot/web/widgets.py", "hambot/web/colors.py", "hambot/web/server.py",
      "hambot/web/changelog_page.py"]),
    ("First start and setup",
     "Console messages when the bot starts and the setup in the browser.",
     ["hambot/startup.py", "hambot/certificate.py", "hambot/web/setup.py"]),
    ("Overview and statistics",
     "Insights → Overview, Statistics and Activity.",
     ["hambot/web/overview.py"]),
    ("Channels",
     "Server → Channels: live view, permissions in plain words, all at a glance.",
     ["hambot/web/channels.py"]),
    ("Groups and permissions",
     "Server → Groups, the group wizard and the names of the permission switches.",
     ["hambot/web/groups.py", "hambot/web/group_wizard.py", "hambot/permissions.py", "hambot/ts_icons.py"]),
    ("Game servers",
     "Server → Game servers: cards, the settings drawer and the answers of the panels.",
     ["hambot/web/game_servers.py", "hambot/web/game_drawer.py", "hambot/games.py"]),
    ("Features and music bot",
     "Bot → Features (AFK mover, welcome, own rooms, channel template) and Bot → Music bot.",
     ["hambot/web/features.py"]),
    ("Ranks",
     "Bot → Ranks: the ladder, the rank drawer and promotion messages.",
     ["hambot/web/ranks.py"]),
    ("Twitch",
     "Bot → Twitch: streamers and live announcements.",
     ["hambot/web/twitch_page.py", "hambot/twitch.py"]),
    ("Saving settings",
     "Messages after Save on the settings drawers, e.g. “Language saved.” or why a value was not accepted.",
     ["hambot/web/settings.py"]),
    ("Admin: security, accounts, connection",
     "Admin → Security, Accounts, Connection and My account, the TeamSpeak link and the update notice.",
     ["hambot/web/admin.py", "hambot/web/accounts.py", "hambot/web/security.py", "hambot/web/ts_link.py",
      "hambot/update.py"]),
    ("Messages in TeamSpeak and the console",
     "What the bot writes in TeamSpeak (chat, pokes, channel names), in the activity log and in its console.",
     ["hambot/bot.py", "hambot/query.py", "hambot/trap.py", "hambot/common.py"]),
    ("Browser messages",
     "Texts the page shows without reloading (from script.js): confirmations, errors, short hints.",
     ["hambot/web/static/script.js"]),
]
OTHER = "Other"


def _relative(path):
    return os.path.relpath(path, ROOT).replace("\\", "/")


def texts_python():
    """{text: [(file, line), …]}: every place of tr/tr_bot/mark("…") in the bot."""
    found = {}
    for file in sorted(glob.glob(os.path.join(ROOT, "hambot", "**", "*.py"), recursive=True)):
        with open(file, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for k in ast.walk(tree):
            if (isinstance(k, ast.Call) and getattr(k.func, "id", "") in ("tr", "tr_bot", "mark") and k.args
                    and isinstance(k.args[0], ast.Constant) and isinstance(k.args[0].value, str)):
                found.setdefault(k.args[0].value, []).append((_relative(file), k.lineno))
    return found


def texts_js():
    found = {}
    path = os.path.join(ROOT, "hambot", "web", "static", "script.js")
    with open(path, encoding="utf-8") as f:
        source = f.read()
    for m in re.finditer(r"\bTR\('((?:[^'\\]|\\.)*)'", source):
        found.setdefault(m.group(1).replace("\\'", "'"), []).append(
            (_relative(path), source.count("\n", 0, m.start()) + 1))
    return found


def _group_of(file):
    for number, (name, _about, files) in enumerate(GROUPS):
        if file in files:
            return number, files.index(file), name
    return len(GROUPS), 0, OTHER


def grouped():
    """[(group name, about, [texts in code order])] in menu order. A text used in several places goes to the first."""
    places = texts_js()
    for text, found in texts_python().items():
        places.setdefault(text, []).extend(found)
    order = {}
    for text, found in places.items():
        spots = []
        for file, line in found:
            number, index, name = _group_of(file)
            spots.append((number, index, line, name))
        order[text] = min(spots)
    groups = []
    for name, about, _files in GROUPS + [(OTHER, "Texts from other parts of the bot.", [])]:
        texts = sorted((t for t in order if order[t][3] == name), key=lambda t: (order[t][:3], t))
        if texts:
            groups.append((name, about, texts))
    return groups


def sync(code, folder=FOLDER, quiet=False):
    """Writes languages/<code>.json in the grouped layout and returns (missing, broken) as lists of English texts."""
    path = os.path.join(folder, f"{code}.json")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = flatten(json.load(f))
    new = {"_name": old.get("_name", code), "_how_to": HOW_TO}
    missing, broken, used = [], [], set()
    for name, about, texts in grouped():
        group = {"_about": about}
        for text in texts:
            group[text] = old.get(text, "")
            used.add(text)
            if not group[text]:
                missing.append((name, text))
            elif not fits(text, group[text]):
                broken.append((name, text))
        new[name] = group
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
        f.write("\n")
    if not quiet:
        gone = [t for t in old if t != "_name" and t not in used]
        print(f"{code}.json: {len(used)} texts, {len(missing)} without translation, "
              f"{len(gone)} no longer used (removed).")
        if missing:
            counts = {}
            for name, _text in missing:
                counts[name] = counts.get(name, 0) + 1
            for name, count in counts.items():
                print(f"  {count:5} missing in “{name}”")
        for name, text in broken:
            print(f"  Shown in English, {{placeholders}} or tags differ (“{name}”): {text}")
    return [t for _n, t in missing], [t for _n, t in broken]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        code = sys.argv[1].lower()
        if not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", code) or code == "en":
            sys.exit("Give a language code like fr or pt-br (English is built into the code).")
        sync(code)
    else:
        for file in sorted(glob.glob(os.path.join(FOLDER, "*.json"))):
            sync(os.path.basename(file)[:-5])
