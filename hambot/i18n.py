"""
Übersetzungen. Der Code enthält die englischen Texte, sie sind zugleich der Schlüssel. Für jede andere Sprache liegt
eine Datei im Ordner sprachen/ neben start.py, z. B. sprachen/de.json:

    {"_name": "Deutsch", "Sign in": "Anmelden", "Connected to {address}": "Verbunden mit {address}"}

Eine neue Sprache: de.json kopieren (z. B. zu fr.json), "_name" und die rechte Seite übersetzen, Bot neu starten.
Fehlt ein Text, steht er auf Englisch da. Werte in {geschweiften Klammern} bleiben, wie sie sind.

Sprachdateien gelten wie Code: Sie dürfen HTML wie <b> enthalten und kommen nur vom Repo oder vom Admin des Servers.
"""

import json
import os
import re
import threading

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "languages")
DEFAULT = "en"
_texts = {}
_names = {"en": "English"}
_local = threading.local()
_global = {"code": DEFAULT}
_heads = {}


class _Rest(dict):
    """Lässt {platzhalter} stehen, für die kein Wert kommt (z. B. „{name} wird zum Namen“ im Hilfetext)."""

    def __missing__(self, key):
        return "{" + key + "}"


def load():
    """Liest alle Sprachdateien. Kaputte Dateien überspringt der Bot und sagt es in der Konsole."""
    _texts.clear()
    _heads.clear()
    if not os.path.isdir(FOLDER):
        return
    for file in sorted(os.listdir(FOLDER)):
        code = file[:-5].lower()
        if not file.endswith(".json") or not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", code) or code == "en":
            continue
        try:
            with open(os.path.join(FOLDER, file), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as err:
            print(f"Sprachdatei {file} übersprungen: {err}", flush=True)
            continue
        if isinstance(data, dict):
            _texts[code] = {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v}
            _names[code] = _texts[code].get("_name") or code


def languages():
    """{Code: Name} aller Sprachen, die es gibt (Englisch immer)."""
    return dict(_names)


def is_valid(code):
    return code if code in _names else ""


def set_global(code):
    """Sprache des Bots (Konsole, Nachrichten im TeamSpeak, Anmeldeseite)."""
    _global["code"] = is_valid(code) or DEFAULT


def put(code):
    """Sprache für diese Anfrage (diesen Thread), z. B. die des angemeldeten Kontos. Leer = die des Bots."""
    _local.code = is_valid(code)


def current():
    return getattr(_local, "code", "") or _global["code"]


def _translate(code, text, values):
    if code != "en":
        text = _texts.get(code, {}).get(text) or text
    return text.format_map(_Rest(values)) if values else text


def tr(text, **values):
    """Text in der aktuellen Sprache. Werte werden danach eingesetzt: tr("Hallo {name}", name=e(name))."""
    return _translate(current(), text, values)


def tr_in(code, text, **values):
    """Text in einer bestimmten Sprache."""
    return _translate(is_valid(code) or DEFAULT, text, values)


def all_translations(text):
    """Der deutsche Text und alle seine Übersetzungen (um zu erkennen, ob ein Standardtext noch unverändert ist)."""
    return {text} | {t[text] for t in _texts.values() if t.get(text)}


def tr_bot(text, **values):
    """Text in der Sprache des Bots, egal wer gerade die Seite benutzt: Konsole, Aktivität, Nachrichten im TeamSpeak."""
    return _translate(_global["code"], text, values)


def starts_like(text, starts):
    """
    Ob text mit einem der deutschen anfaenge beginnt, auch übersetzt: Dafür zählen die Übersetzungen aller Texte, deren
    deutscher Schlüssel so anfängt, bis zum ersten {platzhalter}. Für Prüfungen wie „klingt das nach einem Fehler?“.
    """
    text = str(text or "")
    if text.startswith(tuple(starts)):
        return True
    code = current()
    if code == "en":
        return False
    keyname = (code, tuple(starts))
    if keyname not in _heads:
        header_list = set()
        for de, translated in _texts.get(code, {}).items():
            if de.startswith(tuple(starts)):
                head = translated.split("{", 1)[0]
                if len(head) >= 4:
                    header_list.add(head)
        _heads[keyname] = tuple(header_list)
    return text.startswith(_heads[keyname]) if _heads[keyname] else False


def selection(key):
    """{deutsch: übersetzt} für diese Schlüssel in der aktuellen Sprache (für skript.js). Leer auf Deutsch."""
    text_map = _texts.get(current(), {})
    return {k: text_map[k] for k in key if k in text_map}


def mark(text):
    """Markiert einen festen Text (z. B. Menüpunkte), der erst beim Anzeigen mit tr(text) übersetzt wird."""
    return text


load()
