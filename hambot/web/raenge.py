"""
Bot → Ränge: Übersicht der Ränge und der Assistent, der sie einrichtet (Ränge festlegen, Icons hochladen und
prüfen, Icons zuordnen, erstellen). Der Bot kann über die Web Query keine Dateien vom TS-Server holen oder dorthin
laden. Deshalb lädt man die Abzeichen zweimal hoch: im TS-Programm und hier. Der Bot vergleicht die Prüfsummen.
"""

import re
import threading

from ..grundlagen import DEFAULT_SETTINGS, ereignis, minuten, save_settings
from ..icons import ICONS
from ..query import QueryError
from ..ts_icons import aufraeumen, icon_ids
from .aussehen import lade_karte, e, icon, li, versteckt
from ..sprache import merken, tr, tr_bot

HOECHSTENS = 12   # Ränge insgesamt
# Schritte des Assistenten je Art: alles neu einrichten, einen Rang dazu, das Icon eines Rangs ändern
SCHRITTE = {
    "alle": [("raenge", merken("Ränge")), ("icons", "Icons"), ("zuordnen", merken("Zuordnen")), ("erstellen", merken("Erstellen"))],
    "neu": [("raenge", merken("Rang")), ("icons", "Icon"), ("erstellen", merken("Erstellen"))],
    "icon": [("icons", "Icon"), ("erstellen", merken("Übernehmen"))],
}


class RaengeSeiten:
    """Ränge: Übersicht und Assistent. Teil der Klasse Webseite (web/server.py)."""

    # --- Hilfen ---

    def rang_gruppen_im_ts(self):
        """sgid -> Anzahl Mitglieder, für alle Servergruppen, die es im TeamSpeak gerade gibt."""
        stand = self.bot.gruppen_stand or {}
        return {g.get("sgid"): len([m for m in stand.get("mitglieder", {}).get(g.get("sgid"), []) if m.get("cldbid")])
                for g in stand.get("liste") or []}

    def icons_pruefen(self):
        """Liest neu, welche Icons es im TeamSpeak gibt (bot.ts_icon_ids). Gibt None oder den Fehler als Text zurück."""
        q = self.bot.q
        if q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        try:
            ids, self.bot.ts_icons_alle = icon_ids(q)
            self.bot.ts_icon_ids = set(ids)
        except QueryError as err:
            return tr("Konnte die Icons im TeamSpeak nicht lesen: {err}", err=err)
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        return None

    def im_ts(self, icon_id):
        return self.bot.ts_icon_ids is not None and int(icon_id) in self.bot.ts_icon_ids

    def pruefbar(self):
        """Ob der Bot sicher sagen kann, dass ein Icon fehlt (nur mit der Dateiliste, siehe ts_icons.icon_ids)."""
        return self.bot.ts_icons_alle

    def entwurf_aufraeumen(self):
        """Hochgeladene Icons, die weder im TeamSpeak liegen noch ein Rang benutzt, wieder wegräumen."""
        if self.bot.ts_icon_ids is None:
            return
        benutzt = {int(st["icon_id"]) for st in self.bot.s["raenge"].get("stufen") or [] if st.get("icon_id")}
        aufraeumen(self.bot.ts_icon_ids | benutzt)

    # --- Seite ---

    def raenge_bereich(self, d, teile):
        """
        Bot → Ränge: links die Leiter (kleine Karten, Klick öffnet rechts die Seitenleiste), rechts die Optionen. Alles in
        einem Formular mit Speichern-Leiste (teil=raenge, wie bisher). Neue Ränge und Abzeichen gehen weiter über den
        Assistenten, der die Gruppen im TeamSpeak anlegt.
        """
        rg = self.bot.s["raenge"]
        if rg.get("entwurf"):
            return self.rang_assistent_seite(rg["entwurf"])
        band = ""
        if self.bot.rang_job:
            band = lade_karte(tr("Der Bot richtet die Rang-Gruppen ein"), self.bot.rang_job.get("stand", ""),
                              tr("Eine Abfrage pro Sekunde, damit der TS-Server nicht bremst. Du kannst die Seite verlassen."),
                              zeilen=3)
        stufen = rg.get("stufen") or []
        if not any(st.get("sgid") for st in stufen):
            return (f"{band}<section class='panel leer-karte'><span class=leer-sym>{li('rang')}</span><div><h2>"
                    f"{tr('Noch keine Ränge')}</h2><p>"
                    f"{tr('Ränge nach Online-Zeit, mit Abzeichen. Der Assistent geht alles mit dir durch, am einfachsten mit dem Vorschlag (9 Stufen).')}"
                    f"</p></div><div class=knoepfe><form method=post action=/einstellungen>{versteckt(teil='rang_start', modus='alle')}"
                    f"<button class='btn primary'>{tr('Ränge einrichten')}</button></form></div></section>")
        return band + self.rang_seite(stufen, teile)

    def rang_seite(self, stufen, teile):
        rg = self.bot.s["raenge"]
        im_ts = self.rang_gruppen_im_ts()
        leute = [im_ts.get(str(st.get("sgid") or ""), 0) for st in stufen]
        meiste = max(leute + [1])
        fehlen = [st for st in stufen if str(st.get("sgid") or "") not in im_ts]
        zeilen = []
        for i, st in enumerate(stufen):
            sgid = str(st.get("sgid") or "")
            da = sgid in im_ts
            stunden = minuten(st.get("stunden"))
            n = leute[i]
            wer = tr("1 Person") if n == 1 else tr("{n} Leute", n=n)
            bild = icon(self.bot.rang_bild(i)) or f"<span class=abz-leer title='{tr('Noch kein Abzeichen')}'>{li('rang')}</span>"
            zustand = (f"<span class='dot good'></span>{tr('im TeamSpeak')}" if da else
                       f"<span class='dot warn'></span>{tr('fehlt im TeamSpeak')}")
            ab = f"{stunden:,.0f}".replace(",", ".") if stunden.is_integer() else f"{stunden:g}".replace(".", ",")
            zeilen.append(
                f"<li class=luecke><button type=submit form=rang-neu class=zone aria-label='{tr('Neuen Rang einfügen')}'>"
                f"<span class=linie></span><span class=plus>{li('plus')}</span></button></li>"
                f"<li class='kkarte klickbar rang' data-rang={i} data-leute='{e(wer)}' tabindex=0 role=button "
                f"aria-label='{tr('{name} bearbeiten', name=e(st.get('name', '')))}'><span class=abz>{bild}</span>"
                f"<div class=nm><b data-zeigt=stufe_name>{e(st.get('name', ''))}</b><small>{zustand}</small></div>"
                f"<span class=h>{tr('ab {n} h', n='<span data-zeigt=stufe_stunden>' + ab + '</span>')}</span>"
                f"<span class=rleute><span class=lbar><i class=bw-{round(n * 100 / meiste)}></i></span><span>{wer}</span></span>"
                f"<span class='ibtn ohne' aria-hidden=true>{li('punkte')}</span>"
                f"<input class=still type=text name=stufe_name value='{e(st.get('name', ''))}' tabindex=-1 aria-hidden=true>"
                f"<input class=still type=text name=stufe_stunden value='{stunden:g}' tabindex=-1 aria-hidden=true>"
                f"<input type=hidden name=stufe_sgid value='{e(sgid)}'><input type=hidden name=stufe_nr value={i}></li>")
        summe = sum(leute)
        voll = len(stufen) >= HOECHSTENS
        leiter = (f"<section class='panel flach'><div class=ph><h2>{tr('Leiter')}</h2><span class=count>"
                  f"{tr('{n} Ränge · {leute} Leute mit Rang', n=len(stufen), leute=summe)}</span>"
                  f"<button type=submit form=rang-neu class=btn{' disabled' if voll else ''}>"
                  f"{li('plus')}{tr('Rang')}</button></div><ol class='kliste raenge-leiter'>{''.join(zeilen)}</ol>"
                  f"<p class='hint fussnote'>{tr('Klick auf einen Rang zum Bearbeiten, das + zwischen zwei Rängen fügt einen ein. Ränge haben die Rechte von Guest.')}"
                  f"</p></section>")
        warn = ""
        if fehlen:
            namen = ", ".join(f"„{e(st.get('name', ''))}“" for st in fehlen)
            kurz = (tr("{namen} fehlt im TeamSpeak.", namen=namen) if len(fehlen) == 1 else
                    tr("{namen} fehlen im TeamSpeak.", namen=namen))
            warn = (f"<div class=warn-box><p><b>{kurz}</b> "
                    f"{tr('Jemand hat die Gruppe dort gelöscht, oder sie ist noch nicht angelegt.')}</p>"
                    f"<div class=knoepfe><button class=btn>{tr('Wieder anlegen')}</button></div></div>")

        def schalter(name, an, titel, hilfe, unter=""):
            return (f"<div class='reihe{' mehr' if unter else ''}'><div class=txt><b>{titel}</b><small>{hilfe}</small></div>"
                    f"<div class=ctrl><label class=schalter><input type=checkbox name={name}{' checked' if an else ''} "
                    f"aria-label='{e(titel)}'><span class=spur></span></label></div>{unter}</div>")

        einfuegen = "".join(f"<button type=button class=einfueg data-einfuegen='{{{k}}}' data-ziel=rang-text>{{{k}}}</button>"
                            for k in ("name", "rang", "stunden"))
        beispiel = {"name": "Lea", "rang": stufen[min(1, len(stufen) - 1)].get("name", "") if stufen else "", "stunden": "20"}
        vorschau = re.sub(r"\{(name|rang|stunden)\}", lambda m: beispiel[m.group(1)], rg.get("text") or "")
        afk = teile["afk_hinweis"]
        afk_text = re.sub(r"<[^>]+>", "", afk) if "<small" in afk else tr("Sonst zählt nur Zeit außerhalb des AFK-Channels.")
        feiern = (f"<div class=unter><textarea id=rang-text name=text maxlength=500 data-vorschau=rang-vorschau "
                  f"aria-label='{tr('Text für den Aufstieg')}'>{e(rg.get('text') or '')}</textarea>"
                  f"<div class=einfueg-reihe><span class=dim>{tr('Einfügen:')}</span>{einfuegen}</div>"
                  f"<div class=chat><span class=dim>{tr('So sieht es im Chat aus')}</span><div class=z><span class=t>20:14</span>"
                  f"<b>{e(self.bot.s.get('bot_name') or 'Hambot')}:</b> <span id=rang-vorschau data-name='{e(beispiel['name'])}' "
                  f"data-rang='{e(beispiel['rang'])}' data-stunden=20>{e(vorschau)}</span></div></div>"
                  f"<div class=test-reihe><select class=dd name=cid form=testnachricht aria-label='{tr('Channel für die Testnachricht')}'>"
                  f"{teile['channel_optionen']}</select><button type=submit class=btn form=testnachricht>"
                  f"{li('nachricht')}{tr('Testnachricht schicken')}</button></div></div>")
        optionen = (f"<section class='panel flach'><div class=ph><h2>{tr('Optionen')}</h2></div><div class=reihen>"
                    + schalter("aktiv", rg.get("aktiv"), tr("Ränge vergeben"), tr("Aus heißt: Niemand steigt auf, die Gruppen bleiben."))
                    + schalter("afk_zaehlt", rg.get("afk_zaehlt"), tr("Zeit im AFK-Channel zählt mit"), afk_text)
                    + (f"<div class=reihe>{afk}</div>" if "warn-box" in afk else "")
                    + schalter("ankuendigen", rg.get("ankuendigen"), tr("Aufstieg im Chat feiern"),
                               tr("Geht in den Chat des Channels, in dem die Person gerade ist."), feiern)
                    + "</div></section>")
        schublade = (f"<aside class=schublade id=rang-schublade hidden aria-label='{tr('Rang bearbeiten')}'>"
                     f"<div class=sk-kopf><span class=abz-gross></span><h2>{tr('Rang')}</h2><button type=button class='ibtn ohne' "
                     f"data-schublade=zu aria-label='{tr('Schließen')}'>{li('x')}</button></div><div class=sk-inhalt>"
                     f"<div class='felder u-grid-110'>"
                     f"<label class=feld><span>{tr('Name')}</span><input type=text data-spiegel=stufe_name maxlength=20></label>"
                     f"<label class=feld><span>{tr('Ab Stunden')}</span><input type=number data-spiegel=stufe_stunden min=0 step=any>"
                     f"</label></div>"
                     f"<div class=feld><span>{tr('Abzeichen')}</span><div class=abzeichen-reihe><span class=abz-gross></span>"
                     f"<button type=submit form=rang-icon class=btn>{li('bild')}{tr('Abzeichen ändern')}</button></div>"
                     f"<small class=muted>{tr('Ein Abzeichen lädst du im TS-Programm und hier hoch, der Assistent führt dich.')}</small></div>"
                     f"<p class='hint leute-info'></p>"
                     f"<button type=submit form=rang-weg class='btn leise gefahr u-as-start'>"
                     f"{li('x')}{tr('Löschen, auch im TeamSpeak')}</button></div>"
                     f"<div class=sk-fuss><button type=button class='btn leise' data-schublade=zu>{tr('Abbrechen')}</button>"
                     f"<button type=button class='btn primary' data-schublade=ok>{tr('Übernehmen')}</button></div></aside>")
        formulare = (f"<form id=rang-neu method=post action=/einstellungen>{versteckt(teil='rang_start', modus='neu')}</form>"
                     f"<form id=rang-icon method=post action=/einstellungen data-rang-index>"
                     f"{versteckt(teil='rang_start', modus='icon')}<input type=hidden name=index value=0></form>"
                     f"<form id=rang-weg method=post action=/einstellungen data-rang-index data-frage='{tr('Diesen Rang löschen, auch die Gruppe im TeamSpeak?')}'>"
                     f"{versteckt(teil='rang_loeschen')}<input type=hidden name=index value=0></form>"
                     f"<form id=testnachricht method=post action=/einstellungen>{versteckt(teil='test_nachricht')}</form>")
        return (f"<form method=post action=/einstellungen data-entwurf class=gleich data-flip>{versteckt(teil='raenge')}{leiter}"
                f"<div class=spalte>{warn}{optionen}</div></form>"
                f"<div class='u-mt16'>{teile['zuruecksetzen']}</div>{formulare}{schublade}")

    def rang_assistent_seite(self, ent):
        schritte = SCHRITTE[ent["modus"]]
        jetzt = ent["schritt"]
        kopf = "".join(f"<li{' class=on aria-current=step' if k == jetzt else ''}><span>{n}</span>{tr(t)}</li>"
                       for n, (k, t) in enumerate(schritte, 1))
        titel = {"alle": tr("Ränge einrichten"), "neu": tr("Neuer Rang"), "icon": tr("Icon ändern")}[ent["modus"]]
        inhalt = {"raenge": self.schritt_raenge, "icons": self.schritt_icons, "zuordnen": self.schritt_zuordnen,
                  "erstellen": self.schritt_erstellen}[jetzt](ent)
        erster = jetzt == schritte[0][0]
        zurueck = "" if erster else f"<button class=btn name=knopf value=zurueck formnovalidate>{tr('Zurück')}</button>"
        return (f"<section class='panel einst assistent'><div class=ph><h2>{titel}</h2></div>"
                f"<ol class=schritte>{kopf}</ol>{inhalt['oben'] if 'oben' in inhalt else ''}"
                f"<form method=post action=/einstellungen>{versteckt(teil='rang_assistent')}"
                f"<button class=standard name=knopf value=weiter tabindex=-1 aria-hidden=true></button>{inhalt['form']}"
                f"<div class=fuss><button class='btn klein' name=knopf value=abbrechen formnovalidate>{tr('Abbrechen')}"
                f"</button>{zurueck}{inhalt['knoepfe']}</div></form></section>")

    def schritt_raenge(self, ent):
        zeilen = []
        for i, st in enumerate(ent["stufen"]):
            stunden = f"{minuten(st.get('stunden')):g}" if st.get("stunden") else ""
            zeilen.append(f"<div class=stufe><span class=nr>{i + 1}</span>"
                          f"<input type=text name=stufe_name maxlength=20 value='{e(st.get('name', ''))}' "
                          f"placeholder='{tr('Name, z. B. Stammgast')}' aria-label='{tr('Name von Rang {n}', n=i + 1)}'>"
                          f"<label class=stunden><input type=number name=stufe_stunden min=0 step=any value='{stunden}' "
                          f"aria-label='{tr('Stunden für Rang {n}', n=i + 1)}'><span>h</span></label>"
                          + (f"<button class=x name=entfernen value={i} title='{tr('Diesen Rang rausnehmen')}' "
                             f"aria-label='{tr('Rang {n} rausnehmen', n=i + 1)}' formnovalidate>×</button>"
                             if ent["modus"] == "alle" and len(ent["stufen"]) > 1 else "")
                          + "</div>")
        mehr = (f"<div class=mehr><button class='btn klein' name=knopf value=mehr>+ {tr('Weiterer Rang')}</button></div>"
                if ent["modus"] == "alle" and len(ent["stufen"]) < HOECHSTENS else "")
        hinweis = (tr("Pro Rang ein Name und ab wie vielen Stunden online man ihn bekommt. Die Reihenfolge sortiert der Bot "
                   "selbst nach den Stunden. Eine Zeile leer lassen heißt: diesen Rang gibt es nicht."))
        if ent["modus"] == "neu":
            hinweis = tr("Name des neuen Rangs und ab wie vielen Stunden online man ihn bekommt.")
        return {"form": f"<p class=hint>{hinweis}</p><div class='stufen eine-spalte'>{''.join(zeilen)}</div>{mehr}",
                "knoepfe": f"<button class='btn primary' name=knopf value=weiter>{tr('Weiter')}</button>"}

    def schritt_icons(self, ent):
        n = len(ent["stufen"])
        icons = ent.get("icons") or []
        kacheln = []
        for icon_id in icons:
            name = (ent.get("namen") or {}).get(str(icon_id)) or f"Icon {icon_id}"
            if self.im_ts(icon_id):
                zustand = f"<span class='tag good'>✓ {tr('liegt im TeamSpeak')}</span>"
            elif self.pruefbar():
                zustand = f"<span class='tag warn'>✗ {tr('fehlt im TeamSpeak noch')}</span>"
            else:
                zustand = f"<span class=tag>{tr('hochgeladen')}</span>"
            kacheln.append(f"<div class=icon-kachel>{icon(f'ts_{icon_id}')}<span>{e(name)}</span>{zustand}"
                           f"<button class=x name=weg value={icon_id} title='{tr('Wieder entfernen')}' "
                           f"aria-label='{tr('{name} entfernen', name=e(name))}' formnovalidate>×</button></div>")
        fehlen = [i for i in icons if not self.im_ts(i)]
        wort = tr("das Abzeichen") if n == 1 else tr("die {n} Abzeichen", n=n)
        vorlagen = "".join(f"<a href='/icon/rang{k}.png' download='rang-{k}.png' title='{tr('Vorlage {n} herunterladen', n=k)}'>"
                           f"{icon(f'rang{k}')}</a>" for k in range(1, 10) if f"rang{k}" in ICONS)
        oben = ("<ol class=anleitung><li>"
                + tr("<b>Im TS-Programm hochladen:</b> {was} als Icons auf den TS-Server laden, z. B. beim Bearbeiten eines "
                     "Channels unter Icon → Hochladen (den Channel danach wieder auf sein altes Icon stellen). TeamSpeak nimmt "
                     "Icons bis 8 KB.", was=wort)
                + "</li><li>"
                + tr("<b>Hier genau dieselben Dateien hochladen.</b> Der Bot kann sie nicht selbst vom TS-Server holen. "
                     "TeamSpeak erkennt ein Icon an der Datei, deshalb muss es dieselbe sein, nicht neu gespeichert oder "
                     "verkleinert.")
                + "</li></ol>"
                + (f"<p class=hint>{tr('Vorlagen aus hambot/icons:')} <span class=abzeichen>{vorlagen}</span></p>" if vorlagen else "")
                + f"<form method=post action=/icons enctype=multipart/form-data class=row>"
                f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' multiple required "
                f"aria-label='{tr('Icon-Dateien')}'><button class='btn primary klein'>{tr('Hochladen')}</button></form>")
        if not icons:
            liste = f"<p class=muted>{tr('Noch keine Datei hochgeladen.')}</p>"
        else:
            liste = f"<div class=icon-liste>{''.join(kacheln)}</div>"
            if fehlen and self.pruefbar():
                liste += ("<p class=warn-box>" + tr("{n} davon liegen noch nicht im TeamSpeak. Erst im TS-Programm hochladen, "
                                                     "dann „Nochmal prüfen“. Oder mit × wieder entfernen.", n=len(fehlen)) + "</p>")
            elif fehlen:
                # TS6: Unbenutzte Icons sieht der Bot nicht, das muss der Mensch bestätigen.
                liste += (f"<div class=warn-box><p>{tr('Ob die Abzeichen im TeamSpeak liegen, kann der Bot nicht prüfen. Nach dem Erstellen siehst du sie dort neben den Rängen.')}"
                          f"</p><label class=schalter><input type=checkbox name=bestaetigt><span class=spur></span>"
                          f"<span>{tr('Ich habe genau diese Dateien im TS-Programm hochgeladen')}</span></label></div>")
        bereit = icons and (not fehlen or not self.pruefbar())
        knoepfe = (f"<button class=btn name=knopf value=pruefen formnovalidate>{tr('Nochmal prüfen')}</button>"
                   + (f"<button class=btn name=knopf value=ohne formnovalidate>{tr('Ohne Icons weiter')}</button>"
                      if ent["modus"] != "icon" else "")
                   + f"<button class='btn primary' name=knopf value=weiter{'' if bereit else ' disabled'}>{tr('Weiter')}</button>")
        return {"oben": oben, "form": liste, "knoepfe": knoepfe}

    def schritt_zuordnen(self, ent):
        icons = ent.get("icons") or []
        namen = ent.get("namen") or {}
        # Pro Rang ein Ausklappfeld mit allen Icons und ihren Dateinamen (Radio-Knöpfe, geht auch ohne Skript)
        optionen = [("", tr("kein Abzeichen"), "<span class=leer>–</span>")]
        optionen += [(str(k), namen.get(str(k)) or f"Icon {k}", icon(f"ts_{k}")) for k in icons]
        zeilen = []
        for i, st in enumerate(ent["stufen"]):
            gewaehlt = str(st.get("icon_id") or "")
            _, text, bild = next((o for o in optionen if o[0] == gewaehlt), optionen[0])
            liste = "".join(f"<label><input type=radio name=zuordnung_{i} value='{wert}'"
                            f"{' checked' if wert == gewaehlt else ''}>{b}<span>{e(t)}</span></label>"
                            for wert, t, b in optionen)
            zeilen.append(f"<div class=reihe><b>{e(st['name'])}</b><small class=muted>{minuten(st['stunden']):g} h</small>"
                          f"<details class=dropdown><summary aria-label='{tr('Abzeichen für {name}', name=e(st['name']))}'>{bild}"
                          f"<span>{e(text)}</span></summary><div class=liste>{liste}</div></details></div>")
        return {"form": f"<p class=hint>{tr('Vorgeschlagen in der Reihenfolge des Hochladens. Ändere nur, was nicht passt.')}</p>"
                        f"<div class=abzeichen-wahl>{''.join(zeilen)}</div>",
                "knoepfe": f"<button class='btn primary' name=knopf value=weiter>{tr('Weiter')}</button>"}

    def schritt_erstellen(self, ent):
        rg = self.bot.s["raenge"]
        zeilen = ""
        for st in ent["stufen"]:
            bild = icon(f"ts_{st['icon_id']}") if st.get("icon_id") else f"<span class=muted>{tr('kein Abzeichen')}</span>"
            zeilen += (f"<tr><td class=abz>{bild}</td><td><b>{e(st['name'])}</b></td>"
                       f"<td class=zahl>{minuten(st['stunden']):g} h</td></tr>")
        hinweis = {"alle": tr("Der Bot legt diese Ränge im TeamSpeak an, als Kopien von Guest mit dem Abzeichen. Das dauert "
                           "etwa eine halbe Minute pro Rang (Flood-Schutz)."),
                   "neu": tr("Der Bot legt den Rang im TeamSpeak an, als Kopie von Guest mit dem Abzeichen."),
                   "icon": tr("Der Bot setzt das neue Abzeichen bei der Rang-Gruppe im TeamSpeak.")}[ent["modus"]]
        if ent["modus"] == "alle":
            neue = {st["name"] for st in ent["stufen"]}
            weg = [st["name"] for st in rg.get("stufen") or [] if st.get("sgid") and st["name"] not in neue]
            if weg:
                hinweis += tr(" Diese bisherigen Ränge löscht er, auch im TeamSpeak: {weg}.", weg=', '.join(weg))
        knopf = {"alle": tr("Ränge erstellen"), "neu": tr("Rang erstellen"), "icon": tr("Übernehmen")}[ent["modus"]]
        return {"form": f"<p class=hint>{e(hinweis)}</p><table class='tabelle raenge'><tbody>{zeilen}</tbody></table>",
                "knoepfe": f"<button class='btn primary' name=knopf value=erstellen>{knopf}</button>"}

    # --- Formulare ---

    def rang_starten(self, roh):
        """Startet den Assistenten: alles neu (modus alle), einen neuen Rang oder ein neues Icon für einen Rang."""
        rg = self.bot.s["raenge"]
        stufen = rg.get("stufen") or []
        modus = (roh.get("modus") or [""])[0]
        if modus == "alle":
            vorschlag = [st for st in stufen if st.get("sgid")] or DEFAULT_SETTINGS["raenge"]["stufen"]
            ent = {"modus": "alle", "schritt": "raenge",
                   "stufen": [{"name": st["name"], "stunden": st["stunden"]} for st in vorschlag]}
        elif modus == "neu":
            if len(stufen) >= HOECHSTENS:
                return tr("Höchstens {hoechstens} Ränge.", hoechstens=HOECHSTENS)
            ent = {"modus": "neu", "schritt": "raenge", "stufen": [{"name": "", "stunden": ""}]}
        elif modus == "icon":
            i = (roh.get("index") or [""])[0]
            if not i.isdigit() or int(i) >= len(stufen):
                return tr("Diesen Rang gibt es nicht mehr.")
            st = stufen[int(i)]
            ent = {"modus": "icon", "schritt": "icons", "index": int(i),
                   "stufen": [{"name": st["name"], "stunden": st["stunden"]}]}
        else:
            return tr("Unbekannte Aktion.")
        ent.update(icons=[], namen={})
        rg["entwurf"] = ent
        self.icons_pruefen()   # damit hochgeladene Icons gleich richtig als „liegt im TS“ erscheinen
        save_settings(self.bot.s)
        return ""

    def rang_assistent(self, roh):
        """Ein Knopf im Assistenten: weiter, zurück, abbrechen, Zeile dazu, prüfen, ohne Icons, Icon entfernen."""
        def feld(name):
            return (roh.get(name) or [""])[0].strip()

        s = self.bot.s
        rg = s["raenge"]
        ent = rg.get("entwurf")
        if not ent:
            return tr("Der Assistent ist schon beendet.")
        schritte = [k for k, _ in SCHRITTE[ent["modus"]]]
        knopf = feld("knopf")
        if feld("weg"):
            weg = feld("weg")
            ent["icons"] = [i for i in ent["icons"] if str(i) != weg]
            save_settings(s)
            return ""
        if knopf == "abbrechen":
            rg.pop("entwurf", None)
            self.entwurf_aufraeumen()
            save_settings(s)
            return tr("Abgebrochen, nichts geändert.")
        if knopf == "zurueck":
            ent["schritt"] = schritte[max(0, schritte.index(ent["schritt"]) - 1)]
            save_settings(s)
            return ""

        meldung = ""
        if ent["schritt"] == "raenge":
            zeilen = list(zip(roh.get("stufe_name", []), roh.get("stufe_stunden", [])))
            if feld("entfernen").isdigit() and int(feld("entfernen")) < len(zeilen):
                zeilen.pop(int(feld("entfernen")))   # × neben einer Zeile
            stufen = []
            for name, stunden in zeilen:
                name = re.sub(r"[\x00-\x1f]", "", name).strip()[:20]
                wert = minuten(stunden.replace(",", "."))
                if not name and not stunden.strip():
                    continue
                stufen.append({"name": name, "stunden": int(wert) if wert.is_integer() else wert})
            ent["stufen"] = stufen or [{"name": "", "stunden": ""}]
            if feld("entfernen"):
                save_settings(s)
                return ""
            if knopf == "mehr":
                ent["stufen"].append({"name": "", "stunden": ""})
                save_settings(s)
                return ""
            andere = [st for st in rg.get("stufen") or [] if st.get("sgid")] if ent["modus"] == "neu" else []
            fehler = next((tr("Bei „{name}“ fehlen die Stunden.", name=st['name']) if st["name"] else tr("Ein Rang hat keinen Namen.")
                           for st in stufen if not st["name"] or not st["stunden"]), None)
            if not stufen:
                fehler = tr("Bitte mindestens einen Rang eintragen.")
            elif len({st["stunden"] for st in stufen + andere}) < len(stufen + andere):
                fehler = tr("Zwei Ränge haben dieselben Stunden.")
            elif len({st["name"].lower() for st in stufen + andere}) < len(stufen + andere):
                fehler = tr("Zwei Ränge heißen gleich.")
            elif len(stufen + andere) > HOECHSTENS:
                fehler = tr("Höchstens {hoechstens} Ränge.", hoechstens=HOECHSTENS)
            if fehler:
                save_settings(s)
                return fehler
            ent["stufen"].sort(key=lambda st: st["stunden"])
            ent["schritt"] = "icons"
        elif ent["schritt"] == "icons":
            if knopf == "pruefen":
                fehler = self.icons_pruefen()
                save_settings(s)
                return fehler or tr("Neu geprüft.")
            if knopf == "ohne":
                ent["icons"] = []
            elif not ent["icons"]:
                return tr("Bitte erst die Icons hochladen (oder „Ohne Icons weiter“).")
            elif any(not self.im_ts(i) for i in ent["icons"]) and self.pruefbar():
                return tr("Noch nicht alle Icons liegen im TeamSpeak.")
            elif any(not self.im_ts(i) for i in ent["icons"]) and "bestaetigt" not in roh:
                return tr("Bitte bestätigen, dass du genau diese Dateien im TS-Programm hochgeladen hast.")
            # Vorschlag: in der Reihenfolge, in der sie hochgeladen wurden
            for st, icon_id in zip(ent["stufen"], ent["icons"] + [None] * len(ent["stufen"])):
                if icon_id:
                    st["icon_id"] = icon_id
                else:
                    st.pop("icon_id", None)
            ent["schritt"] = "zuordnen" if ent["modus"] == "alle" and ent["icons"] else "erstellen"
        elif ent["schritt"] == "zuordnen":
            for i, st in enumerate(ent["stufen"]):
                wert = feld(f"zuordnung_{i}")
                if wert.isdigit() and int(wert) in ent["icons"]:
                    st["icon_id"] = int(wert)
                else:
                    st.pop("icon_id", None)
            ent["schritt"] = "erstellen"
        elif ent["schritt"] == "erstellen" and knopf == "erstellen":
            meldung = self.rang_erstellen(ent)
        save_settings(s)
        return meldung

    def rang_erstellen(self, ent):
        """Übernimmt den Entwurf in die Ränge und lässt den Bot die Gruppen im TeamSpeak einrichten."""
        rg = self.bot.s["raenge"]
        alt = list(rg.get("stufen") or [])
        if self.bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden. Bitte später nochmal auf „Erstellen“ drücken.")
        weg = []
        if ent["modus"] == "alle":
            # Gleichnamige Ränge behalten ihre Gruppe im TeamSpeak, die anderen werden gelöscht.
            alte = {st["name"]: st for st in alt if st.get("sgid")}
            stufen = []
            for st in ent["stufen"]:
                neu = {k: v for k, v in st.items() if k in ("name", "stunden", "icon_id")}
                if st["name"] in alte:
                    neu["sgid"] = alte.pop(st["name"])["sgid"]
                stufen.append(neu)
            weg = [str(st["sgid"]) for st in alte.values()]
            text = tr("{anzahl} Ränge gespeichert.", anzahl=len(stufen))
        elif ent["modus"] == "neu":
            stufen = alt + [{k: v for k, v in ent["stufen"][0].items() if k in ("name", "stunden", "icon_id")}]
            text = tr("Rang „{name}“ gespeichert.", name=ent["stufen"][0]["name"])
        else:
            i = ent["index"]
            if i >= len(alt) or alt[i]["name"] != ent["stufen"][0]["name"]:
                rg.pop("entwurf", None)
                return tr("Der Rang hat sich inzwischen geändert. Bitte nochmal „Icon ändern“.")
            stufen = alt
            if ent["stufen"][0].get("icon_id"):
                stufen[i]["icon_id"] = ent["stufen"][0]["icon_id"]
            text = tr("Neues Abzeichen für „{name}“ gespeichert.", name=alt[i]['name'])
        stufen.sort(key=lambda st: minuten(st.get("stunden")))
        rg.update(stufen=stufen, aktiv=True)
        rg.pop("entwurf", None)
        self.entwurf_aufraeumen()
        threading.Thread(target=self.bot.rang_gruppen_einrichten, args=(weg, True), daemon=True).start()
        text += tr(" Der Bot richtet die Gruppen jetzt im TeamSpeak ein.")
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text

    def rang_loeschen(self, roh):
        rg = self.bot.s["raenge"]
        stufen = list(rg.get("stufen") or [])
        i = (roh.get("index") or [""])[0]
        if not i.isdigit() or int(i) >= len(stufen):
            return tr("Diesen Rang gibt es nicht mehr.")
        st = stufen.pop(int(i))
        rg["stufen"] = stufen
        save_settings(self.bot.s)
        text = tr("Rang „{name}“ gelöscht.", name=st['name'])
        if st.get("sgid") and self.bot.q is not None:
            threading.Thread(target=self.bot.rang_gruppen_einrichten, args=([str(st["sgid"])], False), daemon=True).start()
            text += tr(" Die Gruppe im TeamSpeak löscht der Bot gleich.")
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text
