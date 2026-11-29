"""
Seite Gruppen: Assistent, der alle Servergruppen einmal durchgeht. Pro Gruppe: die Rechte von Guest ergänzen, die ihr
fehlen (TeamSpeak nimmt Guest weg, sobald jemand eine andere Servergruppe hat), und freiwillig ein Icon. Danach baut
jede Gruppe auf Guest auf. Ränge, Trenner und Guest selbst lässt er aus.
"""

from ..rechte import guest_fehlt
from ..hilfen import icon_wert
from ..ts_icons import icons_speichern
from .aussehen import e, icon, ts_icon, versteckt
from ..sprache import tr


class GruppenAssistent:
    """Gruppen-Assistent. Teil der Klasse Webseite (web/server.py). Zustand in bot.gruppen_assistent (nur im Speicher)."""

    def assistent_gruppen(self):
        """Die Gruppen, die der Assistent durchgeht: Servergruppen ohne Guest, Ränge und Trenner, in TS-Reihenfolge."""
        return [g for g in self.bot.rechte["gruppen"]
                if g["art"] == "Server" and not g["geschuetzt"] and not g["standard"]]

    def gruppen_assistent_aendern(self, roh):
        """Knöpfe des Assistenten. Gibt die Meldung zurück."""
        def feld(name):
            return (roh.get(name) or [""])[0].strip()

        was = feld("was")
        zustand = self.bot.gruppen_assistent
        if was == "assistent_start":
            if self.bot.lese_job:
                return tr("The bot is already reading the permissions. Please wait a moment.")
            # Immer frisch laden, damit der Assistent sieht, was im TeamSpeak wirklich eingestellt ist.
            text = self.gruppen_rechte_lesen()
            if self.bot.lese_job:
                self.bot.gruppen_assistent = {"liste": None, "i": 0, "ergebnis": {}}
            return text
        if zustand is None:
            return tr("The wizard is already finished.")
        if was == "assistent_abbrechen" or was == "assistent_fertig":
            self.bot.gruppen_assistent = None
            return "" if was == "assistent_fertig" else tr("Wizard closed. What was already applied stays.")
        if zustand["liste"] is None or not self.bot.rechte:
            return tr("Please wait until the permissions are loaded.")
        alle = {g["key"]: g for g in self.bot.rechte["gruppen"]}
        _, _, guest, _ = self.rechte_teile()
        if was == "assistent_zurueck":
            zustand["i"] = max(0, zustand["i"] - 1)
            return ""
        if zustand["i"] >= len(zustand["liste"]):
            return ""
        g = alle.get(zustand["liste"][zustand["i"]])
        ergebnis = zustand["ergebnis"].setdefault(zustand["liste"][zustand["i"]], {})
        text = ""
        if g is not None and was == "assistent_weiter" and guest is not None and "guest" in roh:
            fehlt = guest_fehlt(guest, g)
            if fehlt:
                self.bot.rechte_vormerken([(g, p, int(guest["rechte"][p].get("permvalue") or 0)) for p in fehlt],
                                          g["name"])
                ergebnis["guest"] = len(fehlt)
                text = tr("“{name}”: {count} permissions of Guest added, the bot transfers them in the background.", name=g['name'], count=len(fehlt))
        elif was == "assistent_weiter" or was == "assistent_ueberspringen":
            ergebnis.setdefault("guest", 0 if g is None or guest is None or not guest_fehlt(guest, g) else None)
        zustand["i"] += 1
        return text

    def gruppen_icon_hochladen(self, key, dateien):
        """
        Icon für eine Gruppe aus dem Assistenten (Formular an /icons). Ist es das Icon, das die Gruppe im TeamSpeak schon
        hat, zeigt das Dashboard es ab jetzt. Sonst bekommt die Gruppe es auch im TeamSpeak (i_icon_id).
        """
        if not self.bot.rechte or self.bot.gruppen_assistent is None:
            return tr("The wizard is no longer open.")
        g = next((x for x in self.bot.rechte["gruppen"] if x["key"] == key and x["art"] == "Server"), None)
        if g is None or g["geschuetzt"]:
            return tr("I don't know this group.")
        neu, kaputt = icons_speichern(dateien[:1])
        if not neu:
            return tr("Not an image or too large: {broken}.", broken=', '.join(kaputt)) if kaputt else tr("No file selected.")
        _, icon_id = neu[0]
        ergebnis = self.bot.gruppen_assistent["ergebnis"].setdefault(key, {})
        jetzt = str(g.get("iconid") or "0")
        if jetzt.lstrip("-").isdigit() and int(jetzt) & 0xFFFFFFFF == icon_id:
            ergebnis["icon"] = "erkannt"
            return tr("Fits: this is the icon of “{name}” in TeamSpeak. The dashboard shows it from now on.", name=g['name'])
        wert = icon_wert(icon_id)
        self.bot.rechte_vormerken([(g, "i_icon_id", wert)], g["name"])
        g["iconid"] = str(wert)
        for eintrag in (self.bot.gruppen_stand or {}).get("liste") or []:
            if eintrag.get("sgid") == g["id"]:
                eintrag["iconid"] = str(wert)   # gleich anzeigen, nicht erst nach der nächsten Runde
        ergebnis["icon"] = "neu"
        return (tr("“{name}” gets this icon, also in TeamSpeak. It only shows there if exactly this file is also "
                   "uploaded in the TS program.", name=g['name']))

    def gruppen_assistent_seite(self, meldungen):
        zustand = self.bot.gruppen_assistent
        if zustand["liste"] is None and self.bot.rechte and not self.bot.lese_job:
            zustand["liste"] = [g["key"] for g in self.assistent_gruppen()]
        kopf = f"<div class=ph><h2>{tr('Set up groups')}</h2></div>"
        abbrechen = (f"<form method=post action=/gruppen>{versteckt(was='assistent_abbrechen')}"
                     f"<button class='btn klein'>{tr('Cancel')}</button></form>")
        if zustand["liste"] is None:
            return (f"<section class='panel einst assistent' id=rechte>{kopf}{meldungen}<p class=hint>"
                    f"{tr('The bot first reads the permissions of all groups from the TS server, one request per second. Then it starts with the first group.')}"
                    f"</p><div class=fuss>{abbrechen}</div></section>")
        liste = zustand["liste"]
        alle = {g["key"]: g for g in self.bot.rechte["gruppen"]}
        _, _, guest, _ = self.rechte_teile()
        if zustand["i"] >= len(liste):
            return f"<section class='panel einst assistent' id=rechte>{kopf}{meldungen}{self.assistent_zusammenfassung(alle)}</section>"
        g = alle.get(liste[zustand["i"]])
        if g is None:   # inzwischen gelöscht
            zustand["i"] += 1
            return self.gruppen_assistent_seite(meldungen)
        punkte = "".join(f"<li{' class=on aria-current=step' if n == zustand['i'] else ''}><span>{n + 1}</span>"
                         f"{e(alle[k]['name']) if k in alle else ''}</li>" for n, k in enumerate(liste))

        # Rechte von Guest
        fehlt = guest_fehlt(guest, g) if guest else []
        if fehlt:
            n = len(fehlt)
            schalter = (tr("Add the missing permission of {name}", name=e(guest['name'])) if n == 1 else
                        tr("Add the {n} missing permissions of {name}", n=n, name=e(guest['name'])))
            satz = (tr("“{name}” lacks 1 permission that {guest} has.", name=e(g["name"]), guest=e(guest["name"])) if n == 1 else
                    tr("“{name}” lacks {n} permissions that {guest} has.", name=e(g["name"]), n=n, guest=e(guest["name"])))
            rechte = (f"<p>{satz} " + tr("Whoever joins this group loses {guest} (TeamSpeak does that) and with it "
                                         "these permissions, e.g. seeing others or entering channels.", guest=e(guest["name"]))
                      + f"</p><label class=schalter><input type=checkbox name=guest form=assistent checked>"
                      f"<span class=spur></span><span>{schalter}</span></label><details><summary>{tr('Which ones?')}</summary>"
                      f"<div class=chips>"
                      + "".join(f"<span class='chip plain'>{e(p)}</span>" for p in fehlt) + "</div></details>")
        else:
            rechte = f"<p><span class='tag good'>✓</span> {tr('Has all permissions of {name}.', name=e(guest['name'] if guest else 'Guest'))}</p>"

        # Icon, freiwillig
        jetzt = str(g.get("iconid") or "0")
        bekannt = ts_icon(jetzt)
        if bekannt:
            stand = f"<p>{icon(bekannt)} {tr('The dashboard already shows the icon from TeamSpeak.')}</p>"
        elif jetzt.lstrip("-").isdigit() and int(jetzt):
            stand = f"<p>{tr('It has an icon in TeamSpeak. Upload the same file here and the page shows it too.')}</p>"
        else:
            stand = f"<p>{tr('No icon yet. Upload it in the TS program first, then the same file here.')}</p>"
        hochladen = (f"<form method=post action=/icons enctype=multipart/form-data class=row>"
                     f"<input type=hidden name=ziel value='{g['key']}'>"
                     f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' required "
                     f"aria-label='{tr('Icon file for {name}', name=e(g['name']))}'><button class='btn klein'>{tr('Upload')}</button></form>")

        zurueck = ("" if zustand["i"] == 0 else
                   f"<button class=btn form=assistent name=was value=assistent_zurueck formnovalidate>{tr('Back')}</button>")
        return (f"<section class='panel einst assistent' id=rechte>{kopf}{meldungen}{self.uebertragen_band()}"
                f"<ol class=schritte>{punkte}</ol>"
                f"<div class=rolle-kopf>{icon(self.gruppe_icon(g))}<div><h3>{e(g['name'])}</h3><small class=muted>"
                f"{tr('Group {n} of {max}', n=zustand['i'] + 1, max=len(liste))}</small></div></div>"
                # Die Knöpfe gehören über form=assistent zum Formular oben, das Icon hat sein eigenes zum Hochladen.
                f"<form method=post action=/gruppen id=assistent><button class=standard name=was value=assistent_weiter "
                f"tabindex=-1 aria-hidden=true></button></form>"
                f"<fieldset class=bereich><legend>{tr('Permissions of Guest')}</legend>{rechte}</fieldset>"
                f"<fieldset class=bereich><legend>{tr('Icon (optional)')}</legend>{stand}{hochladen}</fieldset>"
                f"<div class=fuss><button class='btn klein' form=assistent name=was value=assistent_abbrechen "
                f"formnovalidate>{tr('Cancel')}</button>{zurueck}<button class=btn form=assistent name=was "
                f"value=assistent_ueberspringen>{tr('Skip')}</button><button class='btn primary' form=assistent "
                f"name=was value=assistent_weiter>{tr('Next')}</button></div></section>")

    def assistent_zusammenfassung(self, alle):
        zeilen = []
        for key in self.bot.gruppen_assistent["liste"]:
            g = alle.get(key)
            if g is None:
                continue
            r = self.bot.gruppen_assistent["ergebnis"].get(key, {})
            guest = ((tr("1 permission of Guest added") if r["guest"] == 1 else tr("{n} permissions of Guest added", n=r["guest"])) if r.get("guest") else
                     tr("already had all permissions of Guest") if r.get("guest") == 0 else tr("skipped"))
            bild = {"erkannt": tr("Icon recognized"), "neu": tr("new icon")}.get(r.get("icon"), "")
            zeilen.append(f"<tr><td class=abz>{icon(self.gruppe_icon(g))}</td><td><b>{e(g['name'])}</b></td>"
                          f"<td>{guest}</td><td>{bild}</td></tr>")
        return (f"<p class=hint>{tr('Done. This is how it looks now. What the bot is still transferring is shown in the yellow bar at the top, the result afterwards under Activity.')}</p>"
                f"{self.uebertragen_band()}"
                f"<table class='tabelle raenge'><tbody>{''.join(zeilen)}</tbody></table>"
                f"<form method=post action=/gruppen>{versteckt(was='assistent_fertig')}<div class=fuss>"
                f"<button class='btn primary'>{tr('Done')}</button></div></form>")
