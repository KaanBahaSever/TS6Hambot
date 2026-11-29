"""
Bausteine als HTML-Helfer: Reihen (Text links, Bedienung rechts), Felder unter ihrer Beschriftung, Schalter, Stepper,
Dropdown, Chips und die Seitenleiste rechts. Aussehen in statisch/stil.css, Verhalten in statisch/skript.js.
Regeln: Schalter, Stepper und Dropdowns stehen rechts neben dem Text, Textfelder unter ihrer Beschriftung.
Seitenleiste = Bestehendes bearbeiten, Dialog in der Mitte = Anlegen oder Bestätigen mit 1 bis 3 Feldern.
"""

import urllib.parse

from .layout import e, li, hidden
from ..i18n import tr


def entry(title, note="", ctrl=""):
    """Text links, Bedienung rechts. Passt die Bedienung nicht daneben, rutscht sie darunter."""
    small = f"<small>{note}</small>" if note else ""
    return f"<div class=entry><div class=txt><b>{title}</b>{small}</div><div class=ctrl>{ctrl}</div></div>"


def nested(title, note, content):
    """Beschriftung oben, darunter in voller Breite (Textfelder, Chips, Listen)."""
    small = f"<small>{note}</small>" if note else ""
    return f"<div class='entry more'><div class=txt><b>{title}</b>{small}</div><div class=nested>{content}</div></div>"


def toggle_switch(name, on, label, value=""):
    w = f" value='{e(value)}'" if value else ""
    return (f"<label class=toggle_switch><input type=checkbox name={name}{w}{' checked' if on else ''} "
            f"aria-label='{e(label)}'><span class=track></span></label>")


def stepper(name, value, label, blank="0"):
    """Kleine Zahl mit − und +. leer: was ein leeres Feld bedeutet (Platzhalter)."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return (f"<span class=stepper><button type=button data-step=-1 aria-label='{tr('Less')}'>−</button>"
            f"<input type=text inputmode=decimal name={name} value='{e(value)}' placeholder='{e(blank)}' "
            f"aria-label='{e(label)}'><button type=button data-step=1 aria-label='{tr('More')}'>+</button></span>")


def dd(name, options, current, label, css_class=""):
    """Dropdown (das Skript baut den eigenen Knopf). optionen: [(Wert, Text)]."""
    parts = "".join(f"<option value='{e(w)}'{' selected' if str(w) == str(current) else ''}>{e(t)}</option>"
                    for w, t in options)
    return f"<select class='dd {css_class}' name={name} aria-label='{e(label)}'>{parts}</select>"


def chips(name, options, chosen):
    """Mehrfachwahl als Chips (Kästchen bleibt fürs Formular). optionen: [(Wert, Text)]."""
    chosen = {str(g).strip().lower() for g in chosen or []}
    return "<div class=lchips>" + "".join(
        f"<label class=lchip><input type=checkbox name={name} value='{e(w)}'"
        f"{' checked' if str(w).strip().lower() in chosen else ''}>{e(t)}</label>" for w, t in options) + "</div>"


def open_param(path):
    """Welche Seitenleiste offen sein soll (?open=…), für den Aufruf ohne Skript."""
    return (urllib.parse.parse_qs(urllib.parse.urlsplit(path).query).get("open") or [""])[0]


def drawer_link(path, target, text, css_class="btn"):
    """Link, der die Seitenleiste ziel öffnet. Ohne Skript lädt er die Seite mit offener Leiste."""
    separator = "&" if "?" in path else "?"
    return f"<a class='{css_class}' href='{e(path)}{separator}open={e(target)}' data-drawer='{e(target)}'>{text}</a>"


def tray(sid, ic, title, content, opened=False, action="/settings", fields=None, button=None, footer=None,
              flat=True, close_link=""):
    """
    Seitenleiste rechts. Mit aktion steht der Inhalt in einem Formular, Speichern schickt es ab.
    fuss: eigene Knöpfe statt Abbrechen und Speichern. zu_link: wohin Schließen ohne Skript führt.
    """
    close_text = tr("Close")
    closing = (f"<a class='ibtn without' href='{e(close_link)}' data-drawer-close aria-label='{close_text}'>{li('x')}</a>" if close_link else
          f"<button type=button class='ibtn without' data-drawer-close aria-label='{close_text}'>{li('x')}</button>")
    if footer is None:
        footer = (f"<button type=button class='btn quiet' data-drawer-close>{tr('Cancel')}</button>"
                f"<button class='btn primary'>{button or tr('Save')}</button>")
    body = (f"<div class='sk-content{' flach' if flat else ''}'>{content}</div>"
             + (f"<div class=sk-footer>{footer}</div>" if footer else ""))
    if action:
        body = f"<form method=post action='{e(action)}' class=sk-form>{hidden(**(fields or {}))}{body}</form>"
    return (f"<aside class=tray id='{e(sid)}'{'' if opened else ' hidden'} aria-label='{e(title)}'>"
            f"<div class=sk-head><span class=fico>{ic}</span><h2>{e(title)}</h2>{closing}</div>{body}</aside>")


def page_tabs(path, active, items):
    """Reiter oben unter dem Titel, jeder mit eigener Adresse (?view=…), ohne Sprungmarke. liste: [(Wert, Text)]."""
    if not items:
        return ""
    left = "".join(f"<a href='{path}{'?view=' + w if w else ''}'{' aria-current=page' if w == active else ''}>{e(t)}</a>"
                    for w, t in items)
    return f"<nav class='seg page_tabs' aria-label='{tr('View')}'>{left}</nav>"
