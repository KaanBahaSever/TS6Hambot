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

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDNER = os.path.join(WURZEL, "sprachen")


def texte_python():
    gefunden = {}
    for datei in sorted(glob.glob(os.path.join(WURZEL, "hambot", "**", "*.py"), recursive=True)):
        baum = ast.parse(open(datei, encoding="utf-8").read())
        for k in ast.walk(baum):
            if (isinstance(k, ast.Call) and getattr(k.func, "id", "") in ("tr", "tr_bot", "merken") and k.args
                    and isinstance(k.args[0], ast.Constant) and isinstance(k.args[0].value, str)):
                gefunden.setdefault(k.args[0].value, os.path.relpath(datei, WURZEL))
    return gefunden


def texte_js():
    gefunden = {}
    pfad = os.path.join(WURZEL, "hambot", "web", "statisch", "skript.js")
    for m in re.finditer(r"\bTR\('((?:[^'\\]|\\.)*)'", open(pfad, encoding="utf-8").read()):
        gefunden.setdefault(m.group(1).replace("\\'", "'"), "skript.js")
    return gefunden


def abgleichen(code):
    pfad = os.path.join(ORDNER, f"{code}.json")
    alt = {}
    if os.path.exists(pfad):
        with open(pfad, encoding="utf-8") as f:
            alt = json.load(f)
    texte = {**texte_python(), **texte_js()}
    neu = {"_name": alt.get("_name", code)}
    for text in sorted(texte, key=lambda t: (texte[t], t.lower())):
        neu[text] = alt.get(text, "")
    os.makedirs(ORDNER, exist_ok=True)
    with open(pfad, "w", encoding="utf-8", newline="\n") as f:
        json.dump(neu, f, ensure_ascii=False, indent=1)
        f.write("\n")
    fehlen = [t for t in texte if not neu[t]]
    weg = [t for t in alt if t not in neu]
    print(f"{code}.json: {len(texte)} Texte, {len(fehlen)} ohne Übersetzung, {len(weg)} nicht mehr benutzt (entfernt).")
    return fehlen


if __name__ == "__main__":
    if len(sys.argv) > 1:
        abgleichen(sys.argv[1].lower())
    else:
        for datei in sorted(glob.glob(os.path.join(ORDNER, "*.json"))):
            abgleichen(os.path.basename(datei)[:-5])
