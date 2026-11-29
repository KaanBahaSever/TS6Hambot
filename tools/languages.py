"""
Sammelt alle übersetzbaren Texte aus dem Code (tr("…") in Python, TR("…") in skript.js) und gleicht die Sprachdateien
in sprachen/ ab: neue Texte kommen leer dazu, nicht mehr benutzte fliegen raus, Übersetzungen bleiben.

    python werkzeuge/sprachen.py          alle Sprachdateien abgleichen, fehlende Übersetzungen zählen
    python werkzeuge/sprachen.py fr       neue Sprachdatei sprachen/fr.json anlegen (Vorlage zum Übersetzen)
"""

import ast
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "languages")


def texts_python():
    found = {}
    for file in sorted(glob.glob(os.path.join(ROOT, "hambot", "**", "*.py"), recursive=True)):
        tree = ast.parse(open(file, encoding="utf-8").read())
        for k in ast.walk(tree):
            if (isinstance(k, ast.Call) and getattr(k.func, "id", "") in ("tr", "tr_bot", "mark") and k.args
                    and isinstance(k.args[0], ast.Constant) and isinstance(k.args[0].value, str)):
                found.setdefault(k.args[0].value, os.path.relpath(file, ROOT))
    return found


def texts_js():
    found = {}
    path = os.path.join(ROOT, "hambot", "web", "static", "script.js")
    for m in re.finditer(r"\bTR\('((?:[^'\\]|\\.)*)'", open(path, encoding="utf-8").read()):
        found.setdefault(m.group(1).replace("\\'", "'"), "script.js")
    return found


def sync(code):
    path = os.path.join(FOLDER, f"{code}.json")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    text_map = {**texts_python(), **texts_js()}
    new = {"_name": old.get("_name", code)}
    for text in sorted(text_map, key=lambda t: (text_map[t], t.lower())):
        new[text] = old.get(text, "")
    os.makedirs(FOLDER, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
        f.write("\n")
    lacking = [t for t in text_map if not new[t]]
    gone = [t for t in old if t not in new]
    print(f"{code}.json: {len(text_map)} Texte, {len(lacking)} ohne Übersetzung, {len(gone)} nicht mehr benutzt (entfernt).")
    return lacking


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sync(sys.argv[1].lower())
    else:
        for file in sorted(glob.glob(os.path.join(FOLDER, "*.json"))):
            sync(os.path.basename(file)[:-5])
