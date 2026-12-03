"""
Collects all translatable texts from the code (tr("…") in Python, TR("…") in script.js) and syncs the language files in
languages/: new texts are added empty, unused ones are removed, translations stay. A language file is plain text: a short
guide in // comments, then the texts grouped by page (menu order) and in the order of the code, English on the left,
the translation in quotes on the right, all = in one column. Old .json files are converted to .txt.

    python tools/languages.py          sync all language files, count missing translations, list broken ones
    python tools/languages.py fr       create or sync languages/fr.txt (template to translate)
"""

import ast
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "languages")
sys.path.insert(0, ROOT)

from hambot.i18n import CODE, LANGUAGE_NAME, escape, fits, read_file  # noqa: E402

COLUMN = 50  # the = of every line stands here; longer English texts get a line of their own
RULE = "// " + "=" * 76
HOW_TO = """// TS6Hambot language file
//
// How to translate:
//   Write your translation between the quotes on the right. The English on the left stays as it is.
//   Keep {{placeholders}} like {{name}} and HTML like <b>…</b>. They may move within the sentence.
//   Empty quotes "" show the English text, so you can translate bit by bit.
//   Long texts stand alone on a line, their translation follows on the next line.
//
// Check:   python tools/languages.py {code}    (counts what is missing, finds broken lines)
// Use:     restart the bot, then pick the language under My account.
"""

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


def _left(text):
    """The English text as the left side: in quotes when it would be misread otherwise (spaces at the ends, …)."""
    left = escape(text)
    if left != left.strip() or left.startswith(('"', "//", "=")) or re.search(r"\s=\s", left):
        left = f'"{left}"'
    return left


def line(text, translation):
    left, right = _left(text), f'= "{escape(translation)}"'
    if len(left) < COLUMN - 1:
        return left.ljust(COLUMN) + right
    return left + "\n" + " " * COLUMN + right


def write(path, code, name, groups, old):
    lines = [HOW_TO.format(code=code), line(LANGUAGE_NAME, name)]
    for group, about, texts in groups:
        while lines[-1] == "":
            lines.pop()
        lines += ["", "", RULE, f"// {group}", f"// {about}", RULE, ""]
        for text in texts:
            entry = line(text, old.get(text, ""))
            if "\n" in entry:  # a long text with its own line: an empty line before and after it
                lines += [""] * (lines[-1] != "") + [entry, ""]
            else:
                lines.append(entry)
    while lines[-1] == "":
        lines.pop()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def sync(code, folder=FOLDER, quiet=False):
    """
    Writes languages/<code>.txt and returns (missing, broken) as lists of English texts. A file with lines that can't
    be read stays as it is (so no translation gets lost): then the problems are listed and returned as broken.
    """
    path = os.path.join(folder, f"{code}.txt")
    legacy = os.path.join(folder, f"{code}.json")
    source = path if os.path.exists(path) else legacy if os.path.exists(legacy) else None
    old, problems = read_file(source) if source else ({}, [])
    if problems:
        print(f"{os.path.basename(source)}: not saved, first fix these lines:")
        for number, problem in problems:
            print(f"  line {number}: {problem}")
        return [], [f"line {number}" for number, _p in problems]
    groups = grouped()
    missing, broken, used = [], [], set()
    for name, _about, texts in groups:
        for text in texts:
            used.add(text)
            if not old.get(text):
                missing.append((name, text))
            elif not fits(text, old[text]):
                broken.append((name, text))
    os.makedirs(folder, exist_ok=True)
    write(path, code, old.get("_name", code), groups, old)
    if source == legacy:
        os.remove(legacy)
    if not quiet:
        gone = [t for t in old if t != "_name" and t not in used]
        converted = f" (converted from {code}.json)" if source == legacy else ""
        print(f"{code}.txt{converted}: {len(used)} texts, {len(missing)} without translation, "
              f"{len(gone)} no longer used (removed).")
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
        if not CODE.fullmatch(code) or code == "en":
            sys.exit("Give a language code like fr or pt-br (English is built into the code).")
        sync(code)
    else:
        codes = {os.path.splitext(os.path.basename(f))[0].lower()
                 for f in glob.glob(os.path.join(FOLDER, "*.txt")) + glob.glob(os.path.join(FOLDER, "*.json"))}
        for code in sorted(c for c in codes if CODE.fullmatch(c) and c != "en"):
            sync(code)
