"""
Collects all translatable texts from the code (tr("…") in Python, TR("…") in script.js) and syncs the language files in
languages/: new texts are added empty, unused ones are removed, translations stay. The texts are grouped by page (menu
order), in each group in the order of the code, and the translations stand in one column so they are easy to find.

    python tools/languages.py          sync all language files, count missing translations, list broken ones
    python tools/languages.py fr       create or sync languages/fr.json (template to translate)

Both also write languages/template.json: all texts with empty quotes, for people who translate without Python.
"""

import ast
import glob
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "languages")
sys.path.insert(0, ROOT)

from hambot.i18n import CODE, fits, read_file, tidy  # noqa: E402

COLUMN = 56  # every translation starts here; a longer English text gets a line of its own


TEMPLATE = "template"  # languages/template.json: all texts empty, to download from GitHub without Python


def how_to(code):
    if code == TEMPLATE:
        return [
            "Rename this file to the code of your language, e.g. fr.json for French or pt-br.json for Portuguese "
            "(Brazil).",
            "Write the name of your language in _name, e.g. Français.",
            "Write your translation between the empty quotes on the right, the English on the left stays as it is.",
            "Keep {placeholders} like {name} and HTML like <b>…</b>, they may move within the sentence.",
            "In the text use typographic quotes like ’ “ ” « », straight ' and \" only where the English has them.",
            "Empty quotes show the English text, so you can translate bit by bit.",
            "Use a plain text editor (Notepad, Notepad++, VS Code), not Word. Send the file as a GitHub issue or pull "
            "request.",
        ]
    return [
        "Write your translation on the right, the English on the left stays as it is.",
        "Keep {placeholders} like {name} and HTML like <b>…</b>, they may move within the sentence.",
        "In the text use typographic quotes like ’ “ ” « », straight ' and \" only where the English has them.",
        "Empty quotes show the English text, so you can translate bit by bit.",
        f"Check the file: python tools/languages.py {code}, then restart the bot and pick the language under "
        f"My account.",
    ]


# Groups in the order of the dashboard menu: (heading, files). Files missing here go to "Other".
GROUPS = [
    ("Menu, page frame and sign-in", ["hambot/web/layout.py", "hambot/web/widgets.py", "hambot/web/colors.py",
                                      "hambot/web/server.py", "hambot/web/changelog_page.py"]),
    ("First start and setup", ["hambot/startup.py", "hambot/certificate.py", "hambot/web/setup.py"]),
    ("Overview and statistics", ["hambot/web/overview.py"]),
    ("Channels", ["hambot/web/channels.py"]),
    ("Groups and permissions", ["hambot/web/groups.py", "hambot/web/group_wizard.py", "hambot/permissions.py",
                                "hambot/ts_icons.py"]),
    ("Game servers", ["hambot/web/game_servers.py", "hambot/web/game_drawer.py", "hambot/games.py"]),
    ("Features and music bot", ["hambot/web/features.py"]),
    ("Ranks", ["hambot/web/ranks.py"]),
    ("Twitch", ["hambot/web/twitch_page.py", "hambot/twitch.py"]),
    ("Saving settings", ["hambot/web/settings.py"]),
    ("Admin: security, accounts, connection", ["hambot/web/admin.py", "hambot/web/accounts.py",
                                               "hambot/web/security.py", "hambot/web/ts_link.py",
                                               "hambot/update.py"]),
    ("Messages in TeamSpeak and the console", ["hambot/bot.py", "hambot/query.py", "hambot/trap.py",
                                               "hambot/common.py"]),
    ("Browser messages", ["hambot/web/static/script.js"]),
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
    for number, (name, files) in enumerate(GROUPS):
        if file in files:
            return number, files.index(file), name
    return len(GROUPS), 0, OTHER


def grouped():
    """[(heading, [texts in code order])] in menu order. A text used in several places goes to the first."""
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
    for name in [name for name, _files in GROUPS] + [OTHER]:
        texts = sorted((t for t in order if order[t][3] == name), key=lambda t: (order[t][:3], t))
        if texts:
            groups.append((name, texts))
    return groups


def _json(text):
    return json.dumps(text, ensure_ascii=False)


def entry(text, translation, last=False):
    """One text: the translation in the column, or on the next line when the English is too long for it."""
    left, right = f"    {_json(text)}:", _json(translation) + ("" if last else ",")
    if len(left) < COLUMN - 1:
        return left.ljust(COLUMN) + right
    return left + "\n" + " " * COLUMN + right


def write(path, code, name, groups, old):
    guide = how_to(code)
    lines = ["{", f'  "_name": {_json(name)},', '  "_how_to": [']
    lines += [f"    {_json(line)}" + ("," if i < len(guide) - 1 else "") for i, line in enumerate(guide)]
    lines.append("  ],")
    for number, (group, texts) in enumerate(groups):
        lines += ["", f"  {_json(group)}: {{"]
        for i, text in enumerate(texts):
            line = entry(text, old.get(text, ""), last=i == len(texts) - 1)
            if "\n" in line:  # a long text with its own line: an empty line before and after it
                lines += [""] * (lines[-1] != "" and not lines[-1].endswith("{")) + [line, ""]
            else:
                lines.append(line)
        while lines[-1] == "":
            lines.pop()
        lines.append("  }" + ("," if number < len(groups) - 1 else ""))
    lines.append("}")
    # Into a new file next to it first, then swap: a stop halfway never leaves a cut-off file
    folder, name = os.path.split(path)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=folder, prefix=f".{name}.",
                                     suffix=".new", delete=False) as f:
        try:
            f.write("\n".join(lines) + "\n")
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            os.remove(f.name)
            raise
    os.replace(f.name, path)


def sync(code, folder=FOLDER, quiet=False):
    """
    Writes languages/<code>.json and returns (missing, broken) as lists of English texts. A file that is no valid JSON
    stays as it is (so no translation gets lost): then the problem is shown and returned as broken.
    """
    path = os.path.join(folder, f"{code}.json")
    old = {}
    if os.path.exists(path):
        try:
            old = read_file(path)
        except ValueError as err:
            print(f"{code}.json: not saved, first fix this: {err}")
            print("  Often a missing comma or quote at the end of the line before.")
            return [], [str(err)]
    groups = grouped()
    missing, broken, used = [], [], set()
    for name, texts in groups:
        for text in texts:
            used.add(text)
            if not old.get(text):
                missing.append((name, text))
            elif not fits(text, tidy(text, old[text])):
                broken.append((name, text))
    os.makedirs(folder, exist_ok=True)
    write(path, code, old.get("_name", code), groups, old)
    if not quiet:
        gone = [t for t in old if t != "_name" and t not in used]
        print(f"{code}.json: {len(used)} texts, {len(missing)} without translation, "
              f"{len(gone)} no longer used (removed).")
        for text in gone:  # so a translation whose English side was changed by mistake isn't lost
            print(f"  Removed, the code no longer has this English text: {_json(text)}: {_json(old[text])}")
        counts = {}
        for name, _text in missing:
            counts[name] = counts.get(name, 0) + 1
        for name, count in counts.items():
            print(f"  {count:5} missing in “{name}”")
        for name, text in broken:
            print(f"  Shown in English, {{placeholders}}, tags or quotes differ (“{name}”): {text}")
    return [t for _n, t in missing], [t for _n, t in broken]


def template(folder=FOLDER):
    """Writes languages/template.json: every text with empty quotes (the bot doesn't load it, it has no language code)."""
    os.makedirs(folder, exist_ok=True)
    write(os.path.join(folder, f"{TEMPLATE}.json"), TEMPLATE, "", grouped(), {})


if __name__ == "__main__":
    if len(sys.argv) > 1:
        code = sys.argv[1].lower()
        if not CODE.fullmatch(code) or code == "en":
            sys.exit("Give a language code like fr or pt-br (English is built into the code).")
        sync(code)
    else:
        for file in sorted(glob.glob(os.path.join(FOLDER, "*.json"))):
            code = os.path.basename(file)[:-5].lower()
            if CODE.fullmatch(code) and code != "en":
                sync(code)
    template()
