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

ORDNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "languages")
STANDARD = "en"
_texte = {}
_namen = {"en": "English"}
_lokal = threading.local()
_global = {"code": STANDARD}
_koepfe = {}


class _Rest(dict):
    """Lässt {platzhalter} stehen, für die kein Wert kommt (z. B. „{name} wird zum Namen“ im Hilfetext)."""

    def __missing__(self, schluessel):
        return "{" + schluessel + "}"


def laden():
    """Liest alle Sprachdateien. Kaputte Dateien überspringt der Bot und sagt es in der Konsole."""
    _texte.clear()
    _koepfe.clear()
    if not os.path.isdir(ORDNER):
        return
    for datei in sorted(os.listdir(ORDNER)):
        code = datei[:-5].lower()
        if not datei.endswith(".json") or not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", code) or code == "en":
            continue
        try:
            with open(os.path.join(ORDNER, datei), encoding="utf-8") as f:
                daten = json.load(f)
        except (OSError, ValueError) as err:
            print(f"Sprachdatei {datei} übersprungen: {err}", flush=True)
            continue
        if isinstance(daten, dict):
            _texte[code] = {str(k): str(v) for k, v in daten.items() if isinstance(v, str) and v}
            _namen[code] = _texte[code].get("_name") or code


def sprachen():
    """{Code: Name} aller Sprachen, die es gibt (Englisch immer)."""
    return dict(_namen)


def gueltig(code):
    return code if code in _namen else ""


def global_setzen(code):
    """Sprache des Bots (Konsole, Nachrichten im TeamSpeak, Anmeldeseite)."""
    _global["code"] = gueltig(code) or STANDARD


def setzen(code):
    """Sprache für diese Anfrage (diesen Thread), z. B. die des angemeldeten Kontos. Leer = die des Bots."""
    _lokal.code = gueltig(code)


def aktuell():
    return getattr(_lokal, "code", "") or _global["code"]


def _uebersetzen(code, text, werte):
    if code != "en":
        text = _texte.get(code, {}).get(text) or text
    return text.format_map(_Rest(werte)) if werte else text


def tr(text, **werte):
    """Text in der aktuellen Sprache. Werte werden danach eingesetzt: tr("Hallo {name}", name=e(name))."""
    return _uebersetzen(aktuell(), text, werte)


def tr_in(code, text, **werte):
    """Text in einer bestimmten Sprache."""
    return _uebersetzen(gueltig(code) or STANDARD, text, werte)


def alle_fassungen(text):
    """Der deutsche Text und alle seine Übersetzungen (um zu erkennen, ob ein Standardtext noch unverändert ist)."""
    return {text} | {t[text] for t in _texte.values() if t.get(text)}


def tr_bot(text, **werte):
    """Text in der Sprache des Bots, egal wer gerade die Seite benutzt: Konsole, Aktivität, Nachrichten im TeamSpeak."""
    return _uebersetzen(_global["code"], text, werte)


def beginnt_wie(text, anfaenge):
    """
    Ob text mit einem der deutschen anfaenge beginnt, auch übersetzt: Dafür zählen die Übersetzungen aller Texte, deren
    deutscher Schlüssel so anfängt, bis zum ersten {platzhalter}. Für Prüfungen wie „klingt das nach einem Fehler?“.
    """
    text = str(text or "")
    if text.startswith(tuple(anfaenge)):
        return True
    code = aktuell()
    if code == "en":
        return False
    schluessel = (code, tuple(anfaenge))
    if schluessel not in _koepfe:
        koepfe = set()
        for de, uebersetzt in _texte.get(code, {}).items():
            if de.startswith(tuple(anfaenge)):
                kopf = uebersetzt.split("{", 1)[0]
                if len(kopf) >= 4:
                    koepfe.add(kopf)
        _koepfe[schluessel] = tuple(koepfe)
    return text.startswith(_koepfe[schluessel]) if _koepfe[schluessel] else False


def auswahl(schluessel):
    """{deutsch: übersetzt} für diese Schlüssel in der aktuellen Sprache (für skript.js). Leer auf Deutsch."""
    texte = _texte.get(aktuell(), {})
    return {k: texte[k] for k in schluessel if k in texte}


def merken(text):
    """Markiert einen festen Text (z. B. Menüpunkte), der erst beim Anzeigen mit tr(text) übersetzt wird."""
    return text


laden()
