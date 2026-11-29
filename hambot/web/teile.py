"""
Bausteine als HTML-Helfer: Reihen (Text links, Bedienung rechts), Felder unter ihrer Beschriftung, Schalter, Stepper,
Dropdown, Chips und die Seitenleiste rechts. Aussehen in statisch/stil.css, Verhalten in statisch/skript.js.
Regeln: Schalter, Stepper und Dropdowns stehen rechts neben dem Text, Textfelder unter ihrer Beschriftung.
Seitenleiste = Bestehendes bearbeiten, Dialog in der Mitte = Anlegen oder Bestätigen mit 1 bis 3 Feldern.
"""

import urllib.parse

from .aussehen import e, li, versteckt
from ..sprache import tr


def reihe(titel, hilfe="", ctrl=""):
    """Text links, Bedienung rechts. Passt die Bedienung nicht daneben, rutscht sie darunter."""
    klein = f"<small>{hilfe}</small>" if hilfe else ""
    return f"<div class=reihe><div class=txt><b>{titel}</b>{klein}</div><div class=ctrl>{ctrl}</div></div>"


def unter(titel, hilfe, inhalt):
    """Beschriftung oben, darunter in voller Breite (Textfelder, Chips, Listen)."""
    klein = f"<small>{hilfe}</small>" if hilfe else ""
    return f"<div class='reihe mehr'><div class=txt><b>{titel}</b>{klein}</div><div class=unter>{inhalt}</div></div>"


def schalter(name, an, beschriftung, wert=""):
    w = f" value='{e(wert)}'" if wert else ""
    return (f"<label class=schalter><input type=checkbox name={name}{w}{' checked' if an else ''} "
            f"aria-label='{e(beschriftung)}'><span class=spur></span></label>")


def stepper(name, wert, beschriftung, leer="0"):
    """Kleine Zahl mit − und +. leer: was ein leeres Feld bedeutet (Platzhalter)."""
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)
    return (f"<span class=stepper><button type=button data-schritt=-1 aria-label='{tr('Weniger')}'>−</button>"
            f"<input type=text inputmode=decimal name={name} value='{e(wert)}' placeholder='{e(leer)}' "
            f"aria-label='{e(beschriftung)}'><button type=button data-schritt=1 aria-label='{tr('Mehr')}'>+</button></span>")


def dd(name, optionen, aktuell, beschriftung, klasse=""):
    """Dropdown (das Skript baut den eigenen Knopf). optionen: [(Wert, Text)]."""
    teile = "".join(f"<option value='{e(w)}'{' selected' if str(w) == str(aktuell) else ''}>{e(t)}</option>"
                    for w, t in optionen)
    return f"<select class='dd {klasse}' name={name} aria-label='{e(beschriftung)}'>{teile}</select>"


def chips(name, optionen, gewaehlt):
    """Mehrfachwahl als Chips (Kästchen bleibt fürs Formular). optionen: [(Wert, Text)]."""
    gewaehlt = {str(g).strip().lower() for g in gewaehlt or []}
    return "<div class=lchips>" + "".join(
        f"<label class=lchip><input type=checkbox name={name} value='{e(w)}'"
        f"{' checked' if str(w).strip().lower() in gewaehlt else ''}>{e(t)}</label>" for w, t in optionen) + "</div>"


def offen_param(pfad):
    """Welche Seitenleiste offen sein soll (?offen=…), für den Aufruf ohne Skript."""
    return (urllib.parse.parse_qs(urllib.parse.urlsplit(pfad).query).get("offen") or [""])[0]


def leiste_link(pfad, ziel, text, klasse="btn"):
    """Link, der die Seitenleiste ziel öffnet. Ohne Skript lädt er die Seite mit offener Leiste."""
    trenner = "&" if "?" in pfad else "?"
    return f"<a class='{klasse}' href='{e(pfad)}{trenner}offen={e(ziel)}' data-leiste='{e(ziel)}'>{text}</a>"


def schublade(sid, ic, titel, inhalt, offen=False, aktion="/einstellungen", felder=None, knopf=None, fuss=None,
              flach=True, zu_link=""):
    """
    Seitenleiste rechts. Mit aktion steht der Inhalt in einem Formular, Speichern schickt es ab.
    fuss: eigene Knöpfe statt Abbrechen und Speichern. zu_link: wohin Schließen ohne Skript führt.
    """
    zu_text = tr("Schließen")
    zu = (f"<a class='ibtn ohne' href='{e(zu_link)}' data-leiste-zu aria-label='{zu_text}'>{li('x')}</a>" if zu_link else
          f"<button type=button class='ibtn ohne' data-leiste-zu aria-label='{zu_text}'>{li('x')}</button>")
    if fuss is None:
        fuss = (f"<button type=button class='btn leise' data-leiste-zu>{tr('Abbrechen')}</button>"
                f"<button class='btn primary'>{knopf or tr('Speichern')}</button>")
    rumpf = (f"<div class='sk-inhalt{' flach' if flach else ''}'>{inhalt}</div>"
             + (f"<div class=sk-fuss>{fuss}</div>" if fuss else ""))
    if aktion:
        rumpf = f"<form method=post action='{e(aktion)}' class=sk-form>{versteckt(**(felder or {}))}{rumpf}</form>"
    return (f"<aside class=schublade id='{e(sid)}'{'' if offen else ' hidden'} aria-label='{e(titel)}'>"
            f"<div class=sk-kopf><span class=fico>{ic}</span><h2>{e(titel)}</h2>{zu}</div>{rumpf}</aside>")


def seitenreiter(pfad, aktiv, liste):
    """Reiter oben unter dem Titel, jeder mit eigener Adresse (?ansicht=…), ohne Sprungmarke. liste: [(Wert, Text)]."""
    if not liste:
        return ""
    links = "".join(f"<a href='{pfad}{'?ansicht=' + w if w else ''}'{' aria-current=page' if w == aktiv else ''}>{e(t)}</a>"
                    for w, t in liste)
    return f"<nav class='seg seitenreiter' aria-label='{tr('Ansicht')}'>{links}</nav>"
