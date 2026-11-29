"""Farbe der Webseite: jedes Konto wählt seine eigene, der Admin legt fest, was ohne eigene Wahl gilt."""

from ..grundlagen import log, save_settings
from ..icons import ICONS
from .aussehen import _svg, e, LOGO_ZEICHEN, SVG_ICONS
from .konten import SPERRE
from ..sprache import merken, tr, tr_bot


# Name -> (Anzeige, Hauptfarbe, Logo oben, Logo unten). Die übrigen Töne jeder Farbe stehen in stil.css unter
# :root.f-<name>. Rot und Gelb fehlen absichtlich: Die Seite zeigt Fehler rot und Warnungen gelb.
FARBEN = {"mint": ("Mint", "#6ff0c3", "#6fe0d0", "#1f8f9a"), "rosa": (merken("Rosa"), "#ff8fcf", "#ffa3d6", "#c8467f"),
          "lila": (merken("Lila"), "#b58cff", "#c9a8ff", "#6e45c8"), "blau": (merken("Blau"), "#6fb6ff", "#8fc4ff", "#2f6fd0"),
          "orange": ("Orange", "#ffaa5c", "#ffc27f", "#d0702f"), "gruen": (merken("Grün"), "#8fe36f", "#a8ef8f", "#3f9a2f")}
STANDARD = "mint"
# Punkt in der Farbwahl (statt style="--farbe:…", das die Content-Security-Policy nicht erlaubt)
FARB_CSS = "".join(f".fp-{name}{{--farbe:{hex_}!important}}" for name, (_, hex_, _, _) in FARBEN.items())

# Das eingebaute Logo in jeder Farbe (/icon/logo_rosa.svg usw.)
for _name, (_, _, _oben, _unten) in FARBEN.items():
    SVG_ICONS[f"logo_{_name}"] = _svg(_oben, _unten, LOGO_ZEICHEN)


def farbe_gueltig(name):
    return name if name in FARBEN else ""


def logo(farbe):
    """Ein eigenes logo.png in hambot/icons hat Vorrang, sonst das eingebaute Logo in der Farbe der Seite."""
    return "logo" if "logo" in ICONS else f"logo_{farbe_gueltig(farbe) or STANDARD}"


class FarbSeiten:
    """Teil von Webseite: Farbwahl unter „Mein Konto“."""

    def standard_farbe(self):
        return farbe_gueltig(self.bot.s["webseite"].get("farbe")) or STANDARD

    def farbe(self):
        """Die Farbe für diese Anfrage: die eigene des Kontos, sonst der Standard (auch auf der Anmeldeseite)."""
        eigene = farbe_gueltig((self.konto or {}).get("farbe"))
        return eigene or self.standard_farbe()

    def farbe_formular(self):
        eigene = farbe_gueltig(self.konto.get("farbe"))
        standard = self.standard_farbe()

        def wahl(feld, aktuell, mit_standard):
            punkte = [("", tr("Wie für alle ({farbe})", farbe=tr(FARBEN[standard][0])), standard)] if mit_standard else []
            punkte += [(name, tr(text), name) for name, (text, _, _, _) in FARBEN.items()]
            return "".join(f"<label class=wahl><input type=radio name={feld} value='{e(name)}'"
                           f"{' checked' if name == aktuell else ''}><span class=fp-{farbe}>{e(text)}</span></label>"
                           for name, text, farbe in punkte)

        # div statt label außen herum: Jede Farbe ist schon ein eigenes label, und labels lassen sich nicht schachteln.
        teile = (f"<div class='feld breit'><span>{tr('Meine Farbe')}</span><div class='chips farbwahl'>{wahl('farbe', eigene, True)}</div>"
                 f"<small>{tr('Gilt nur für dich, auf jedem Gerät, mit dem du dich anmeldest.')}</small></div>")
        if self.ist_admin():
            teile += (f"<div class='feld breit'><span>{tr('Farbe für alle')}</span><div class='chips farbwahl'>"
                      f"{wahl('standard', standard, False)}</div>"
                      f"<small>{tr('Gilt für alle, die keine eigene gewählt haben, und für die Anmeldeseite.')}</small></div>")
        return (f"<form method=post action=/farbe class='panel einst'><div class=ph><h2>{tr('Farbe der Seite')}</h2></div>"
                f"<div class=formular>{teile}</div><div class=fuss><button class='btn primary'>{tr('Farbe speichern')}</button></div></form>")

    def farbe_aendern(self, form):
        eigene = str(form.get("farbe", ""))
        if eigene and eigene not in FARBEN:
            return tr("Diese Farbe gibt es nicht.")
        standard = str(form.get("standard", "")) if self.ist_admin() else ""
        if standard and standard not in FARBEN:
            return tr("Diese Farbe gibt es nicht.")
        with SPERRE:
            if eigene:
                self.konto["farbe"] = eigene
            else:
                self.konto.pop("farbe", None)
            alt = self.standard_farbe()
            if standard:
                self.bot.s["webseite"]["farbe"] = standard
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Gilt jetzt, konnte aber nicht in manage.json gespeichert werden: {err}", err=err)
        if standard and standard != alt:
            log(tr_bot("Webseite: {name} hat die Farbe für alle auf {farbe} gestellt.", name=self.konto["name"], farbe=tr_bot(FARBEN[standard][0])))
        return tr("Farbe gespeichert.")
