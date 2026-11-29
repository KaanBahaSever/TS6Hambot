"""Seite Gruppen: Mitglieder und Rechte der Servergruppen."""

import collections
import json
import re
import threading
import time
import urllib.parse

from ..grundlagen import ereignis, log, save_settings
from ..rechte import (
    an_wert, BESITZER_GRUPPE, CHANNEL_SCHALTER, DATEI_GRENZEN, guest_fehlt, ist_trenner, recht_wert, schalter_an, SCHUTZ_NUR_BOT,
    SERVER_SCHALTER, stufen_rechnen, Unpassend, VERGEBEN_RECHTE, ZIEL_RECHTE, OBEN_FEST, rangfolge_pruefen,
    rangfolge_rechnen
)
from ..hilfen import icon_wert
from ..query import geduldig, neue_gruppen_id, QueryError
from ..ts_icons import icons_speichern
from .konten import SPERRE
from .teile import leiste_link, offen_param, schublade, seitenreiter
from .aussehen import avatar, e, GRUPPEN_ICONS, icon, icon_fuer, lade_karte, li, pill, ts_icon, uhrzeit, versteckt
from ..sprache import tr, tr_bot


ONLINE_TEXT = "<span class='dot good'></span>online"

class GruppenSeiten:
    """Seite Gruppen: Mitglieder und Rechte der Servergruppen. Teil der Klasse Webseite (web/server.py)."""

    def gruppen_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        ansicht = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("ansicht") or [""])[0]
        if not self.ist_admin() or ansicht not in ("rechte", "rangfolge"):
            ansicht = ""
        reiter = seitenreiter("/gruppen", ansicht, [("", "Mitglieder"), ("rechte", "Rechte"), ("rangfolge", "Rangfolge")]
                              if self.ist_admin() else [])
        if ansicht:
            return reiter + self.rechte_seite()
        return reiter + self.mitglieder_seite(d)

    def mitglieder_seite(self, d):
        raenge = self.rang_icons()
        standard = str((self.bot.gruppen_stand or {}).get("standard") or "")
        darf = self.darf("verwalten")
        normal, rang_karten, leisten = [], [], []
        online = {c.get("client_database_id") for c in d["clients"]}
        offen = offen_param(self.path)
        for g in d["gruppen"]:
            sgid = g["sgid"]
            liste = [m for m in d["mitglieder"].get(sgid, []) if m.get("cldbid")]
            if ist_trenner(g.get("name", "")) and not liste:
                continue  # Trenner aus dem TS-Programm, z. B. „━━━━━“
            gesperrt = self.gruppe_gesperrt(sgid)
            # Ränge und Köder vergibt nur der Bot, geschützte Gruppen nur das Admin-Konto
            verwalten = darf and not gesperrt
            def nehmen(m):
                return (f"<form method=post action=/aktion>{versteckt(was='gruppe_nehmen', sgid=sgid, cldbid=m['cldbid'], name=m.get('client_nickname', ''))}"
                        f"<button class=x title='{tr('Aus der Gruppe nehmen')}' aria-label='{tr('{name} aus der Gruppe nehmen', name=e(m.get('client_nickname', '')))}'>"
                        f"{li('x')}</button></form>" if verwalten else "")
            # Höchstens 5 Leute auf der Karte, sonst 4 und „+ N“. Alle stehen in der Seitenleiste, mit Suche.
            sid = f"sl-g{sgid}"
            zeigen = liste if len(liste) <= 5 else liste[:4]
            chips = "".join(f"<span class=chip>{e(m.get('client_nickname') or m.get('cldbid'))}{nehmen(m)}</span>" for m in zeigen)
            if len(liste) > 5:
                chips += leiste_link("/gruppen", sid, f"+ {len(liste) - 4}", "chip mehr")
            if liste:
                zeilen = "".join(
                    f"<div class=prow data-name='{e(str(m.get('client_nickname') or '').lower())}'>{avatar(m.get('client_nickname') or '?')}"
                    f"<div class=lp-nm><b>{e(m.get('client_nickname') or m.get('cldbid'))}</b><small>"
                    f"{ONLINE_TEXT if m.get('cldbid') in online else 'offline'}</small></div>{nehmen(m)}</div>"
                    for m in sorted(liste, key=lambda m: str(m.get('client_nickname') or '').lower()))
                plus_knopf = (f"<a class='btn u-mr-auto' href='/gruppen?plus={sgid}#plus'>{li('plus')}{tr('Person')}</a>"
                              if verwalten and sgid not in raenge else
                              f"<span class='dim u-mr-auto u-as-center u-fs-klein'>{tr('Vergibt nur der Bot')}</span>"
                              if sgid in raenge else "")
                leisten.append(schublade(
                    sid, icon(self.gruppen_icon(sgid, g.get("name", ""))), g.get("name", ""),
                    f"<div class=mg-suche><input type=text data-suche=gl-{sgid} placeholder='{tr('Name suchen')}' aria-label='{tr('Name suchen')}' "
                    f"autocomplete=off></div><div class=mg-liste id=gl-{sgid}>{zeilen}</div>", offen == sid, aktion=None,
                    fuss=f"{plus_knopf}<button type=button class='btn leise' data-leiste-zu>{tr('Schließen')}</button>", zu_link="/gruppen"))
            koeder = sgid == self.bot.koeder_sgid()
            if sgid in raenge:
                aktion = f"<span class=pill title='{e(gesperrt)}'>{li('schloss')}{tr('Rang')}</span>"
            elif koeder:
                aktion = f"<span class='pill bad' title='{e(gesperrt)}'>{li('ziel')}{tr('Falle')}</span>"
            elif sgid == standard:
                aktion = f"<span class=pill title='{tr('Bekommt jeder, der keine andere Servergruppe hat')}'>{tr('Standard')}</span>"
            elif gesperrt:
                aktion = f"<span class=pill title='{e(gesperrt)}'>{li('schloss')}{tr('nur Admin')}</span>" if darf else ""
            elif verwalten:
                schild = (f"<span class=dim title='{tr('Geschützt: nur über diese Webseite')}'>{li('schild')}</span>"
                          if sgid in map(str, self.bot.s["sicherheit"].get("nur_webseite") or []) else "")
                aktion = (f"{schild}<a class='ibtn weiss' href='/gruppen?plus={sgid}#plus' title='{tr('Jemandem die Gruppe geben')}' "
                          f"aria-label='{tr('Jemandem „{name}“ geben', name=e(g.get('name', '')))}'>{li('plus')}</a>")
            else:
                aktion = ""
            if self.ist_admin() and sgid not in raenge:
                aktion += (f"<a class=ibtn href='/gruppen?mehr={sgid}#mehr' title='{tr('Einstellungen der Gruppe')}' "
                           f"aria-label='{tr('Einstellungen von „{name}“', name=e(g.get('name', '')))}'>{li('punkte')}</a>")
            if koeder:
                inhalt = f"<p class=leer>{tr('Hat niemand. Wer sie im TS-Programm vergibt, fliegt vom Server.')}</p>"
            elif sgid == standard and not liste:
                inhalt = f"<p class=leer>{tr('Hat jeder, der keine andere Servergruppe hat.')}</p>"
            else:
                inhalt = f"<div class=chips>{chips}</div>" if chips else f"<p class=leer>{tr('Noch niemand')}</p>"
            zahl = (leiste_link("/gruppen", sid, str(len(liste)), "cnt klick") if liste else "<span class=cnt>0</span>")
            karte = (f"<article class='panel gcard{' koeder' if koeder else ''}' data-leiste-karte={sid}><div class=gkopf>"
                     f"{icon(self.gruppen_icon(sgid, g.get('name', '')))}<b>{e(g.get('name', ''))}</b>"
                     f"{'' if koeder else zahl}<div class=rechts>{aktion}</div></div>{inhalt}</article>")
            (rang_karten if sgid in raenge else normal).append(karte)
        legende = ""
        if darf:
            legende = (f"<div class=legende><span><span class='ibtn weiss mini'>{li('plus')}</span>"
                       f"{tr('jemandem die Gruppe geben, auch wenn er offline ist')}</span>"
                       f"<span>{li('schild')}{tr('geschützt: nur das Admin-Konto')}</span>"
                       f"<span>{li('schloss')}{tr('vergibt nur der Bot')}</span></div>")
        rang_teil = (f"<section class=abschnitt><div class=ph><h2>{tr('Ränge')}</h2><span class=count>{li('schloss')}"
                     f"{tr('vergibt der Bot nach Stunden')}</span></div><div class=groups data-flip>{''.join(rang_karten)}</div></section>"
                     if rang_karten else "")
        rechte = ""
        plus = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("plus") or [""])[0]
        panel = self.plus_panel(d, plus) if plus.isdigit() else ""
        mehr = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("mehr") or [""])[0]
        if mehr.isdigit() and not panel:
            panel = self.mehr_panel(d, mehr)
        return f"{legende}<div class=groups data-flip>{''.join(normal)}</div>{rang_teil}{rechte}{panel}{''.join(leisten)}"

    # --- „⋮“: Einstellungen einer einzelnen Gruppe (nur Admin) ---

    def mehr_panel(self, d, sgid):
        """Seitenpanel zum ⋮ einer Gruppe: Icon ändern oder entfernen, Sprung zu ihren Rechten."""
        g = next((g for g in d["gruppen"] if g["sgid"] == sgid), None)
        if g is None or not self.ist_admin() or sgid in self.rang_icons():
            return ""
        name = g.get("name", "")
        koeder = sgid == self.bot.koeder_sgid()
        jetzt = str(g.get("iconid") or "0")
        hat_icon = jetzt not in ("", "0")
        bekannt = ts_icon(jetzt)
        if bekannt:
            stand = tr("Das Icon aus dem TeamSpeak zeigt das Dashboard schon.")
        elif hat_icon:
            stand = (tr("Die Gruppe hat im TeamSpeak ein Icon, das Dashboard kennt die Datei aber noch nicht. Lädst du "
                     "dieselbe Datei hier hoch, zeigt es sie."))
        else:
            stand = tr("Die Gruppe hat noch kein Icon.")
        weg = (f"<form method=post action=/gruppen>{versteckt(was='icon_weg', sgid=sgid)}"
               f"<button class='btn klein gefahr' data-frage='{tr('Icon von „{name}“ entfernen?', name=e(name))}'>{tr('Icon entfernen')}</button></form>"
               if hat_icon else "")
        icon_teil = (f"<section class=mehr-teil><h3>{li('bild')}Icon</h3>"
                     f"<div class=icon-jetzt>{icon(self.gruppen_icon(sgid, name))}<p>{stand}</p></div>"
                     f"<form method=post action=/icons enctype=multipart/form-data class=hochladen>"
                     f"<input type=hidden name=gruppe value={sgid}>"
                     f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' required aria-label='{tr('Icon-Datei')}'>"
                     f"<button class='btn primary klein'>{tr('Hochladen')}</button></form>"
                     f"<p class=hint>{tr('PNG, JPG oder GIF, höchstens 8 KB. Dieselbe Datei auch im TS-Programm hochladen, sonst fehlt sie dort.')}</p>"
                     f"{weg}</section>")
        stand_r = self.bot.rechte
        if koeder:
            rechte = f"<p class=hint>{tr('Die Rechte der Köder-Gruppe stellt der Bot selbst ein (Verwaltung → Sicherheit).')}</p>"
        elif self.bot.lese_job:
            rechte = f"<p class=hint>{tr('Die Rechte werden gerade geladen, gleich kannst du sie hier öffnen.')}</p>"
        elif stand_r:
            rechte = (f"<a class='btn klein' href='/gruppen?ansicht=rechte&g=s{sgid}'>{tr('Rechte von „{name}“ öffnen', name=e(name))}"
                      f"{li('rechts')}</a>")
        else:
            rechte = (f"<p class=hint>{tr('Dafür liest der Bot erst die Rechte aller Gruppen (etwa eine halbe Minute).')}</p>"
                      f"<form method=post action=/gruppen>{versteckt(was='rechte_lesen')}"
                      f"<button class='btn klein'>{tr('Rechte laden')}</button></form>")
        rechte_teil = f"<section class=mehr-teil><h3>{li('schild')}{tr('Rechte')}</h3>{rechte}</section>"
        art = pill(tr("Köder"), "bad") if koeder else pill(tr("Standard")) if sgid == str(
            (self.bot.gruppen_stand or {}).get("standard") or "") else ""
        return (f"<a class='scrim offen' href=/gruppen aria-label='{tr('Schließen')}'></a>"
                f"<aside class='seitenpanel offen' id=mehr aria-labelledby=mehr-titel>"
                f"<div class=panel-kopf><div class=oben>{pill(e(name), 'akzent')}{art}"
                f"<a class=ibtn href=/gruppen aria-label='{tr('Schließen')}'>{li('x')}</a></div>"
                f"<h2 id=mehr-titel>{tr('Gruppe „{name}“', name=e(name))}</h2><p>{tr('Einstellungen nur für diese eine Gruppe.')}</p></div>"
                f"<div class='panel-liste mehr-liste'>{icon_teil}{rechte_teil}</div></aside>")

    def gruppe_icon_setzen(self, sgid, dateien):
        """Icon für genau eine Servergruppe (⋮ → Icon). Nur für den Admin, Ränge ausgenommen."""
        bot = self.bot
        if sgid not in bot.gruppen or sgid in self.rang_icons():
            return tr("Diese Gruppe kenne ich nicht.")
        if bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        neu, kaputt = icons_speichern(dateien[:1])
        if not neu:
            return tr("Kein Bild oder zu groß (höchstens 8 KB): {kaputt}.", kaputt=', '.join(kaputt)) if kaputt else tr("Keine Datei ausgewählt.")
        _, icon_id = neu[0]
        name = bot.gruppen.get(sgid, sgid)
        liste = (bot.gruppen_stand or {}).get("liste") or []
        jetzt = next((str(x.get("iconid") or "0") for x in liste if x.get("sgid") == sgid), "0")
        if jetzt.lstrip("-").isdigit() and int(jetzt) & 0xFFFFFFFF == icon_id:
            return tr("Passt: Das ist schon das Icon von „{name}“ im TeamSpeak. Das Dashboard zeigt es ab jetzt.", name=name)
        wert = icon_wert(icon_id)
        try:
            bot.q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": "i_icon_id", "permvalue": wert,
                                             "permnegated": 0, "permskip": 0})
        except QueryError as err:
            return tr("Hat nicht geklappt: {err}", err=err)
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        self.icon_merken(sgid, str(wert))
        ereignis(tr_bot("Webseite ({name}): Neues Icon für die Gruppe „{name2}“.", name=self.konto['name'], name2=name))
        return (tr("„{name}“ hat jetzt dieses Icon. Im TS-Programm erscheint es, sobald dieselbe Datei dort auch "
                   "hochgeladen ist.", name=name))

    def icon_entfernen(self, sgid):
        bot = self.bot
        if sgid not in bot.gruppen or sgid in self.rang_icons():
            return tr("Diese Gruppe kenne ich nicht.")
        try:
            bot.q.cmd("servergroupdelperm", {"sgid": sgid, "permsid": "i_icon_id"})
        except QueryError as err:
            return tr("Hat nicht geklappt: {err}", err=err)
        except (OSError, ValueError, AttributeError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        self.icon_merken(sgid, "0")
        ereignis(tr_bot("Webseite ({name}): Icon der Gruppe „{sgid}“ entfernt.", name=self.konto['name'], sgid=bot.gruppen.get(sgid, sgid)))
        return tr("Icon von „{sgid}“ entfernt.", sgid=bot.gruppen.get(sgid, sgid))

    def icon_merken(self, sgid, wert):
        """Gleich richtig anzeigen, nicht erst, wenn der Bot die Gruppen das nächste Mal holt."""
        for x in (self.bot.gruppen_stand or {}).get("liste") or []:
            if x.get("sgid") == sgid:
                x["iconid"] = wert
        for x in (self.bot.rechte or {}).get("gruppen") or []:
            if x["art"] == "Server" and x["id"] == sgid:
                x["iconid"] = wert
                if wert == "0":
                    x["rechte"].pop("i_icon_id", None)
                else:
                    x["rechte"]["i_icon_id"] = {"permsid": "i_icon_id", "permvalue": wert}

    # --- „+“: jemandem eine Gruppe geben, auch offline ---

    def bekannte_aktuell(self):
        """
        Alle, die schon einmal auf dem Server waren (clientdblist). Der Bot holt die Liste nur, wenn jemand das „+“
        öffnet und sie älter als 10 Minuten ist, im Hintergrund und mit Pausen gegen den Flood-Schutz.
        Gibt die Liste zurück oder None, solange sie noch geladen wird.
        """
        bot = self.bot
        stand = bot.bekannte
        frisch = stand and time.time() - stand["zeit"] < 600
        if not frisch and bot.q is not None:
            with SPERRE:
                if not bot.bekannte_job:
                    bot.bekannte_job = True
                    threading.Thread(target=self.bekannte_holen, daemon=True).start()
        return stand["liste"] if stand else None

    def bekannte_holen(self):
        bot = self.bot
        liste = []
        try:
            q = bot.q
            start = 0
            while q is not None and start < 3000:
                try:
                    teil = geduldig(q, "clientdblist", {"start": start, "duration": 200})
                except QueryError as err:
                    if getattr(err, "code", None) == 1281 or "empty" in str(err).lower():
                        break   # keine weiteren Einträge
                    raise
                liste += teil
                if len(teil) < 200:
                    break
                start += 200
            bot.bekannte = {"zeit": time.time(), "fehler": "",
                            "liste": [{"cldbid": str(x.get("cldbid", "")), "name": x.get("client_nickname", ""),
                                       "zuletzt": int(x.get("client_lastconnected") or 0)}
                                      for x in liste if x.get("cldbid") and x.get("client_nickname")]}
        except (QueryError, OSError, ValueError) as err:
            log(tr_bot("Webseite: Liste aller bekannten Leute ging nicht: {fehler}", fehler=err))
            bot.bekannte = {"zeit": time.time(), "fehler": str(err), "liste": (bot.bekannte or {}).get("liste") or []}
        finally:
            bot.bekannte_job = False

    def plus_panel(self, d, sgid):
        """Das Seitenpanel zum „+“ einer Gruppe: alle bekannten Leute, Online oben, dann zuletzt Verbundene."""
        g = next((g for g in d["gruppen"] if g["sgid"] == sgid), None)
        if g is None or not self.darf("verwalten") or self.gruppe_gesperrt(sgid):
            return ""
        werte = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        such = re.sub(r"[\x00-\x1f]", "", (werte.get("q") or [""])[0])[:30].strip()
        filt = (werte.get("f") or [""])[0]
        drin = {str(m.get("cldbid")) for m in d["mitglieder"].get(sgid, []) if m.get("cldbid")}
        name = g.get("name", "")
        pfade = {c["cid"]: c.get("channel_name", "") for c in d["channels"]}
        online = {}
        for c in d["clients"]:
            if c.get("client_database_id"):   # auch Bots, z. B. der Musikbot
                online[str(c["client_database_id"])] = pfade.get(c["cid"], "")
        liste = self.bekannte_aktuell()
        stand = self.bot.bekannte or {}
        if liste is None:
            inhalt = lade_karte(tr("Liste wird geladen"), "", tr("Der Bot holt alle, die schon einmal auf dem Server waren. "
                                "Das dauert ein paar Sekunden."), zeilen=6, sekunden=2)
        else:
            leute = {p["cldbid"]: p for p in liste}
            # Falls clientdblist nicht alles liefert: wen der Bot von den Online-Zeiten kennt, kommt dazu.
            for k, p in (self.bot.daten.get("zeiten") or {}).items():
                if str(k) not in leute and p.get("name"):
                    leute[str(k)] = {"cldbid": str(k), "name": p["name"], "zuletzt": int(p.get("zuletzt") or 0)}
            for c in d["clients"]:   # wer gerade da ist, aber (noch) nicht in der Liste steht
                k = str(c.get("client_database_id") or "")
                if k and k not in leute:
                    leute[k] = {"cldbid": k, "name": c.get("client_nickname", ""), "zuletzt": int(time.time())}
            alle = sorted(leute.values(), key=lambda p: (p["cldbid"] not in online, -p["zuletzt"], p["name"].lower()))
            if such:
                alle = [p for p in alle if such.lower() in p["name"].lower()]
            if filt == "on":
                alle = [p for p in alle if p["cldbid"] in online]
            elif filt == "off":
                alle = [p for p in alle if p["cldbid"] not in online]
            zeilen, abschnitt = [], ""
            for p in alle[:200]:
                da = p["cldbid"] in online
                if ("Online" if da else "Offline") != abschnitt:
                    abschnitt = "Online" if da else "Offline"
                    zeilen.append(f"<div class=trenner>{abschnitt}</div>")
                wo = (f"{ONLINE_TEXT} · {e(online[p['cldbid']])}" if da
                      else tr("zuletzt da: {zuletzt}", zuletzt=e(self.wann(p['zuletzt']))))
                if p["cldbid"] in drin:
                    knopf = f"<span class=pill>{li('haken')}{tr('schon drin')}</span>"
                else:
                    knopf = (f"<form method=post action=/aktion>{versteckt(was='gruppe_geben', sgid=sgid, cldbid=p['cldbid'], name=p['name'])}"
                             f"<button class='btn klein'>{li('plus')}{tr('Geben')}</button></form>")
                zeilen.append(f"<div class='prow{' drin' if p['cldbid'] in drin else ''}' data-name='{e(p['name'].lower())}'>"
                              f"{avatar(p['name'])}<div><b>{e(p['name'])}</b><small>{wo}</small></div><div class=rechts>{knopf}</div></div>")
            if len(alle) > 200:
                zeilen.append(f"<p class=hint>{tr('Noch {n} weitere. Such nach dem Namen, um sie zu finden.', n=len(alle) - 200)}</p>")
            fehler = (f"<p class=warn-box>{tr('Die Liste ist vielleicht nicht vollständig: {fehler}', fehler=e(stand.get('fehler')))}</p>"
                      if stand.get("fehler") else "")
            nichts = tr("Niemand mit „{name}“ gefunden.", name=e(such)) if such else tr("Niemand gefunden.")
            inhalt = fehler + ("".join(zeilen) if zeilen else f"<p class=nichts>{nichts}</p>")

        zeit = tr(" Liste von {zeit} Uhr.", zeit=uhrzeit(stand['zeit'])) if stand.get("zeit") else ""

        def filter_link(wert, text):
            ziel = urllib.parse.urlencode({k: v for k, v in (("plus", sgid), ("q", such), ("f", wert)) if v})
            return f"<a href='/gruppen?{ziel}#plus'{' aria-current=true' if filt == wert else ''}>{text}</a>"
        return (f"<a class='scrim offen' href=/gruppen aria-label='{tr('Liste schließen')}'></a>"
                f"<aside class='seitenpanel offen' id=plus aria-labelledby=plus-titel>"
                f"<div class=panel-kopf><div class=oben>{pill(e(name), 'akzent')}{pill(tr('{n} drin', n=len(drin)))}"
                f"<a class=ibtn href=/gruppen aria-label='{tr('Schließen')}'>{li('x')}</a></div>"
                f"<h2 id=plus-titel>{tr('Wer soll in „{name}“?', name=e(name))}</h2>"
                f"<p>{tr('Alle, die schon einmal auf dem Server waren. Wer gerade da ist, steht oben.')}</p>"
                f"<form method=get action=/gruppen class=suche>{li('suche')}<input type=hidden name=plus value={sgid}>"
                f"<input type=search name=q value='{e(such)}' placeholder='{tr('Name suchen')}' aria-label='{tr('Name suchen')}' "
                f"autocomplete=off data-suche=plus-liste maxlength=30>{versteckt(f=filt) if filt else ''}</form>"
                f"<nav class=seg aria-label=Filter>{filter_link('', tr('Alle'))}{filter_link('on', 'Online')}"
                f"{filter_link('off', 'Offline')}</nav></div>"
                f"<div class=panel-liste id=plus-liste>{inhalt}</div>"
                f"<div class=panel-fuss>{tr('Offline-Leute bekommen die Gruppe sofort und sehen sie beim nächsten Verbinden.')}"
                f"{zeit}</div></aside>")

    @staticmethod
    def wann(zeitpunkt):
        """„heute 14:02“, „gestern 21:47“, sonst das Datum."""
        if not zeitpunkt:
            return tr("unbekannt")
        tag = time.localtime(zeitpunkt)
        heute = time.localtime()
        tage = (time.mktime(heute[:3] + (0, 0, 0, 0, 0, -1)) - time.mktime(tag[:3] + (0, 0, 0, 0, 0, -1))) // 86400
        if tage == 0:
            return tr("heute {zeit}", zeit=uhrzeit(zeitpunkt))
        if tage == 1:
            return tr("gestern {zeit}", zeit=uhrzeit(zeitpunkt))
        return time.strftime(tr("%d.%m.%Y"), tag)

    # --- Rechte wie bei Discord ---

    def rechte_lesen(self, langsam=False):
        """
        Liest die Rechte aller Server- und Channelgruppen aus. Nur auf Knopfdruck, weil das viele Befehle
        hintereinander sind (Flood-Schutz). langsam: eine Sekunde Pause vor jedem Befehl (siehe geduldig). Ändert nichts.
        """
        q = self.bot.q
        if q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        cmd = (lambda befehl, werte=None, flags=(): geduldig(q, befehl, werte, flags)) if langsam else q.cmd
        gruppen = []
        raenge = self.rang_icons()
        besitzer = str(self.bot.s["raeume"].get("besitzer_cgid") or "")
        try:
            info = (cmd("serverinfo") or [{}])[0]
            arten = (("Server", "servergrouplist", "servergrouppermlist", "sgid", "virtualserver_default_server_group"),
                     ("Channel", "channelgrouplist", "channelgrouppermlist", "cgid", "virtualserver_default_channel_group"))
            # Erst beide Listen, dann weiß die Seite, wie viele es sind („3 von 18“). 0 sind Vorlagen, 2 Query-Gruppen.
            alle_gruppen = [(art, rechte_cmd, schluessel, standard, g) for art, liste_cmd, rechte_cmd, schluessel, standard
                            in arten for g in cmd(liste_cmd) if g.get("type") == "1"]
            for i, (art, rechte_cmd, schluessel, standard, g) in enumerate(alle_gruppen):
                gid = g[schluessel]
                if self.bot.lese_job is not None:
                    self.bot.lese_job["stand"] = tr_bot("Gruppe „{name}“, {n} von {max}", name=g.get("name", ""), n=i + 1,
                                                        max=len(alle_gruppen))
                liste = cmd(rechte_cmd, {schluessel: gid}, flags=("-permsid",))
                # Rang-Gruppen und Raum-Besitzer verwaltet der Bot selbst, die sind hier nicht änderbar.
                # Trenner (Name ohne Buchstaben und Ziffern) sind keine echten Gruppen, die bleiben auch so.
                # Raum-Besitzer auch am Namen erkennen, falls die Räume noch nie gespeichert wurden.
                raum = gid == besitzer or not besitzer and g.get("name", "") == BESITZER_GRUPPE
                geschuetzt = ("rang" if art == "Server" and gid in raenge else
                              "koeder" if art == "Server" and gid == self.bot.koeder_sgid() else
                              "raum" if art == "Channel" and raum else
                              "trenner" if ist_trenner(g.get("name", "")) else "")
                gruppen.append({"art": art, "id": gid, "key": art[0].lower() + gid, "name": g.get("name", ""),
                                "standard": gid == str(info.get(standard)), "geschuetzt": geschuetzt,
                                "iconid": g.get("iconid"),
                                "rechte": {p["permsid"]: p for p in liste if p.get("permsid")}})
        except QueryError as err:
            return tr("Konnte die Rechte nicht lesen: {err}", err=err)
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        # Die Channelgruppe, die der Ersteller eines Channels bekommt („Channel Admin“), vergeben nur Admins.
        admin = str(info.get("virtualserver_default_channel_admin_group") or "")
        for g in gruppen:
            g["channel_admin"] = g["art"] == "Channel" and (g["id"] == admin or not admin and g["name"].lower() == "channel admin")
        # Welche Gruppen nur über die Webseite vergeben werden (benötigte Power 100), auch wenn das schon vorher so war.
        sicherheit = self.bot.s["sicherheit"]
        nur = sorted(g["id"] for g in gruppen if g["art"] == "Server" and not g["geschuetzt"]
                     and recht_wert(g, VERGEBEN_RECHTE[0]) >= SCHUTZ_NUR_BOT)
        if nur != sorted(map(str, sicherheit.get("nur_webseite") or [])):
            sicherheit["nur_webseite"] = nur
            try:
                save_settings(self.bot.s)
            except OSError:
                pass   # gilt trotzdem bis zum Neustart, beim nächsten Laden wieder
        self.bot.rechte = {"zeit": time.time(), "gruppen": gruppen}
        self.bot.rechte_fehler = None
        return tr("Rechte von {anzahl} Gruppen geladen.", anzahl=len(gruppen))

    def gruppen_rechte_lesen(self):
        """
        Startet das Lesen der Gruppenrechte im Hintergrund, eine Abfrage pro Sekunde und mit neuem Versuch, wenn der
        TS-Server zu viele Anfragen meldet (Flood-Schutz). Wie auf der Seite Channels. Ändert nichts.
        """
        if self.bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        with SPERRE:
            if self.bot.lese_job or self.bot.rechte_job:
                return tr("Der Bot ist gerade schon mit Rechten beschäftigt. Bitte warten, bis das fertig ist.")
            self.bot.lese_job = {"stand": tr_bot("Gruppen")}
        threading.Thread(target=self.gruppen_rechte_holen, daemon=True).start()
        return (tr("Der Bot liest jetzt die Rechte aller Gruppen, eine Abfrage pro Sekunde. Das dauert etwa eine halbe "
                "Minute, die Seite lädt sich von selbst neu."))

    def gruppen_rechte_holen(self):
        """Liest im Hintergrund (siehe gruppen_rechte_lesen). Das Ergebnis steht danach auch unter Aktivität."""
        vorher = self.bot.rechte
        try:
            text = self.rechte_lesen(langsam=True)
        finally:
            self.bot.lese_job = None
        self.bot.lese_fehler = None if self.bot.rechte and self.bot.rechte is not vorher else text
        ereignis(text)

    def rechte_teile(self):
        """(alle Gruppen nach Schlüssel, änderbare Servergruppen, Guest, Admin-Power) aus den geladenen Rechten."""
        gruppen = self.bot.rechte["gruppen"]
        # Am stärksten geschützte Gruppen (Admins) zuerst, so stehen sie auch bei den Häkchen vorne.
        server = sorted((g for g in gruppen if g["art"] == "Server" and not g["geschuetzt"]),
                        key=lambda g: -sum(recht_wert(g, needed) for _, _, _, _, needed, _ in ZIEL_RECHTE))
        guest = next((g for g in server if g["standard"]), None)
        # „Admin“ ist, wer die meiste Gruppen-Vergabe-Power hat (Server Admin: 75). 100 hat nur die Web Query des Bots.
        admin = max((w for w in (recht_wert(g, "i_group_member_add_power") for g in server) if w < SCHUTZ_NUR_BOT), default=75)
        return {g["key"]: g for g in gruppen}, server, guest, admin

    @staticmethod
    def trifft(gruppe, power, needed, ziele):
        """Die Ziel-Gruppen, die eine Gruppe gerade treffen kann (ihre Power reicht für deren benötigte Power)."""
        p = recht_wert(gruppe, power)
        return {z["key"] for z in ziele if p > 0 and p >= recht_wert(z, needed)}

    def wer_trifft(self, power, needed, server):
        """
        (Gruppe, Menge der Ziele) für alle Gruppen, die gerade jemanden verschieben, rauswerfen oder bannen können:
        Servergruppen und Channelgruppen mit dieser Power, ohne die Ränge. Stärkste zuerst.
        """
        liste = [(g, self.trifft(g, power, needed, server)) for g in self.bot.rechte["gruppen"]
                 if g["geschuetzt"] != "rang" and (g["art"] == "Server" and not g["geschuetzt"] or recht_wert(g, power))]
        return sorted(liste, key=lambda x: -recht_wert(x[0], power))

    def wer_darf_wen(self, server):
        """Übersicht über alle Gruppen: wer wen verschieben, rauswerfen und bannen darf."""
        tabellen = []
        for _, text, _, power, needed, _ in ZIEL_RECHTE:
            zeilen = "".join(
                f"<tr><td>{e(g['name'])}{'' if g['art'] == 'Server' else ' <small>Channel</small>'}</td>"
                + "".join(f"<td class=zahl>{'✓' if z['key'] in m else '<span class=muted>·</span>'}</td>" for z in server)
                + "</tr>" for g, m in self.wer_trifft(power, needed, server) if m)
            kopf = "".join(f"<th>{e(z['name'])}</th>" for z in server)
            leer = f"<tr><td>{tr('niemand')}</td></tr>"
            tabellen.append(f"<h4>{tr(text)}</h4><div class=breit-scroll><table class='tabelle matrix'><thead><tr>"
                            f"<th>{tr('darf …')}</th>{kopf}</tr></thead><tbody>{zeilen or leer}</tbody></table></div>")
        return (f"<details class=uebersicht><summary>{tr('Übersicht: wer darf wen')}</summary><p class=hint>"
                f"{tr('Zeilen: wer etwas darf, Spalten: wen. Ränge zählen wie Guest. Raum-Besitzer steht dabei, wenn er rauswerfen darf.')}</p>"
                f"{''.join(tabellen)}</details>")

    def vergeben_optionen(self, server):
        """Auswahl „wer darf diese Gruppe vergeben“: je Stufe der Gruppen-Vergabe-Power, wer sie hat."""
        stufen = sorted({w for w in (recht_wert(g, "i_group_member_add_power") for g in server) if 0 < w < SCHUTZ_NUR_BOT})
        return [(w, ", ".join(g["name"] for g in server if recht_wert(g, "i_group_member_add_power") >= w)) for w in stufen]

    def rechte_plan(self, gruppe, roh):
        """
        Rechnet aus den Schaltern und Häkchen einer Gruppe aus, welche TS-Rechte sich ändern müssen. Das betrifft auch
        andere Gruppen: Verschieben, Rauswerfen und Bannen hängen an Zahlen, die über alle Gruppen zusammenpassen
        müssen, und die Ränge bekommen immer dieselben Werte wie Guest. Gibt (Liste von (Gruppe, Recht, Wert oder
        None), Rauswerf-Power des Raum-Besitzers oder None) zurück. Passen die Häkchen nicht, kommt ValueError.
        """
        alle, server, guest, admin = self.rechte_teile()
        gruppen = self.bot.rechte["gruppen"]
        soll = collections.defaultdict(dict)   # Gruppen-Schlüssel -> {Recht: Wert oder None}
        ist_server = gruppe["art"] == "Server"

        # Die Schalter der Gruppe. Nur die, die umgelegt wurden, damit unveränderte so bleiben, wie sie sind.
        schalter = SERVER_SCHALTER if ist_server else CHANNEL_SCHALTER
        an = set(roh.get("schalter", []))
        for key, _, _, rechte in schalter:
            if (key in an) == schalter_an(gruppe, rechte):
                continue
            for perm, wert in rechte.items():
                if key in an:
                    soll[gruppe["key"]][perm] = max(an_wert(wert), recht_wert(gruppe, perm))
                elif any(k in an and perm in r for k, _, _, r in schalter):
                    continue
                elif isinstance(wert, tuple) and guest and gruppe is not guest:
                    soll[gruppe["key"]][perm] = recht_wert(guest, perm) or None
                elif isinstance(wert, tuple):  # bei Guest selbst: so wie ein frischer TS-Server (75)
                    soll[gruppe["key"]][perm] = 75
                else:
                    soll[gruppe["key"]][perm] = None

        # Wer die Gruppe vergeben darf. „Channel Admin“ immer nur Admins.
        wert = (roh.get("vergeben") or [""])[0]
        vorher = (roh.get("vergeben_vorher") or [""])[0]
        if wert.isdigit() and wert != vorher and not gruppe.get("channel_admin"):
            for perm in VERGEBEN_RECHTE:
                soll[gruppe["key"]][perm] = min(int(wert), SCHUTZ_NUR_BOT)
            # „Nur über diese Webseite“: Dann darf auch niemand im TS-Programm die Rechte der Gruppe ändern, sonst
            # könnte ein Admin den Schutz dort einfach wieder ausschalten. Zurück: so viel wie die Admins haben.
            if int(wert) >= SCHUTZ_NUR_BOT:
                soll[gruppe["key"]]["i_group_needed_modify_power"] = SCHUTZ_NUR_BOT
            elif vorher.isdigit() and int(vorher) >= SCHUTZ_NUR_BOT:
                soll[gruppe["key"]]["i_group_needed_modify_power"] = admin
        # Wie viel hochladen (nur Servergruppen). Nur geänderte Felder, leer heißt unbegrenzt.
        for perm, _ in DATEI_GRENZEN if ist_server else []:
            neu = (roh.get("grenze_" + perm) or [""])[0].strip()
            if neu != (roh.get("grenze_" + perm + "_vorher") or [""])[0] and (neu.isdigit() or not neu):
                soll[gruppe["key"]][perm] = min(int(neu), 10 ** 6) if neu else -1
        for g in gruppen:
            if g.get("channel_admin"):
                for perm in VERGEBEN_RECHTE:
                    if recht_wert(g, perm) < admin:
                        soll[g["key"]][perm] = admin

        # Verschieben, Rauswerfen, Bannen: aus den Häkchen aller Gruppen neue Zahlen rechnen
        ziele = [z["key"] for z in server]
        raum_power = None
        rm = self.bot.s["raeume"]
        raum = next((g for g in gruppen if g["geschuetzt"] == "raum"), None) if "rauswerfen" in (rm.get("besitzer_darf") or []) else None
        for key, _, verb, power, needed, extra in ZIEL_RECHTE:
            bearbeitet = ist_server or key == "werfen_channel"
            wer = {g["key"]: self.trifft(g, power, needed, server) for g in gruppen
                   if not g["geschuetzt"] and (g["art"] == "Server" or recht_wert(g, power) or g is gruppe and bearbeitet)}
            if bearbeitet:
                wer[gruppe["key"]] = {x for w in roh.get("ziel_" + key, []) for x in w.split()} & set(ziele)
            # Der Raum-Besitzer darf alle aus seinem Raum werfen, die selbst niemanden aus Channels werfen dürfen.
            regel = {z for z in ziele if not wer.get(z)} if key == "werfen_channel" and raum else None
            try:
                try:
                    stufen, noetig = stufen_rechnen(ziele, dict(wer, **{raum["key"]: regel}) if regel else wer)
                except Unpassend:
                    if not regel:
                        raise
                    # Passt nicht zu den anderen: dann nur die, die er sicher treffen darf.
                    stufen, noetig = stufen_rechnen(ziele, wer)
                    stufen[raum["key"]] = max((n for n in [0] + list(noetig.values())
                                               if all(z in regel for z, m in noetig.items() if m <= n)), default=0)
            except Unpassend as err:
                a, b, nur_a, nur_b = (alle[k]["name"] if k else "" for k in err.args)
                raise ValueError(tr("„{a}“ darf {nur_a} {verb}, „{b}“ nicht. Dafür darf „{b}“ {nur_b} {verb}, „{a}“ "
                                    "nicht. Das kann TeamSpeak nicht: Es arbeitet mit Stufen, wer höher steht, darf "
                                    "alles, was die darunter dürfen.", a=a, nur_a=nur_a, verb=tr(verb), b=b, nur_b=nur_b)) from None
            for k, p in stufen.items():
                soll[k][power] = p or None
            for z, n in noetig.items():
                soll[z][needed] = n
            if bearbeitet:
                for perm, w in extra.items():
                    soll[gruppe["key"]][perm] = w if stufen[gruppe["key"]] else None
            if regel is not None:
                raum_power = stufen[raum["key"]]

        # Die Ränge sind Kopien von Guest und müssen es bleiben, sonst verliert ein Gast beim ersten Rang Rechte.
        if guest:
            for r in (g for g in gruppen if g["geschuetzt"] == "rang"):
                for _, _, _, power, needed, _ in ZIEL_RECHTE:
                    for perm in (power, needed):
                        w = soll[guest["key"]].get(perm, recht_wert(guest, perm) or None)
                        soll[r["key"]][perm] = w
                for perm, w in soll[guest["key"]].items():
                    if perm not in VERGEBEN_RECHTE:
                        soll[r["key"]][perm] = w

        aenderungen = []
        for k, rechte in soll.items():
            g = alle[k]
            for perm, w in rechte.items():
                ist = g["rechte"].get(perm)
                if w is None and ist is not None:
                    aenderungen.append((g, perm, None))
                elif w is not None and (ist is None or ist.get("permvalue") != str(w) or ist.get("permnegated") == "1"):
                    aenderungen.append((g, perm, w))
        return aenderungen, raum_power

    def gruppen_aendern(self, roh):
        """Formulare der Seite Gruppen. Nur für den Admin. Gibt (Meldung, Adresse für danach) zurück."""
        def feld(name, laenge=200):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        was, key = feld("was"), feld("g", 20)
        zurueck = f"/gruppen?ansicht=rechte&g={urllib.parse.quote(key)}" if key else "/gruppen?ansicht=rechte"
        if was == "rechte_lesen":
            return self.gruppen_rechte_lesen(), zurueck
        if was.startswith("assistent_"):
            return self.gruppen_assistent_aendern(roh), "/gruppen?ansicht=rechte"
        if was == "icon_weg":
            sgid = feld("sgid", 10)
            return self.icon_entfernen(sgid), f"/gruppen?mehr={sgid}#mehr" if sgid.isdigit() else "/gruppen"
        if self.bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden."), zurueck
        if not self.bot.rechte:
            return tr("Bitte erst die Rechte laden."), zurueck
        if self.bot.lese_job:
            return tr("Der Bot liest gerade noch die Rechte. Bitte warten, bis das fertig ist."), zurueck
        # Speichern geht auch, während der Bot noch überträgt (er arbeitet der Reihe nach). Kopieren und Co. nicht,
        # sonst bekäme eine Kopie nur einen Teil der Änderungen.
        if was == "rangfolge":
            return self.rangfolge_speichern(roh), "/gruppen?ansicht=rangfolge"
        if self.bot.rechte_job and was not in ("speichern", "guest_rechte"):
            return tr("Der Bot überträgt gerade noch Rechte. Bitte warten, bis das fertig ist."), zurueck
        alle, server, guest, admin = self.rechte_teile()
        gruppe = alle.get(feld("quelle", 20) if was == "kopieren" else key)
        if gruppe is None:
            return tr("Diese Gruppe kenne ich nicht. Bitte die Rechte neu laden."), "/gruppen?ansicht=rechte"
        if gruppe["geschuetzt"]:
            return tr("Diese Gruppe verwaltet der Bot selbst, hier lässt sie sich nicht ändern."), zurueck
        art, feldname = ("server", "sgid") if gruppe["art"] == "Server" else ("channel", "cgid")
        name = re.sub(r"[\x00-\x1f]", "", feld("name", 30)).strip()
        if was in ("kopieren", "umbenennen"):
            if not name:
                return tr("Bitte einen Namen eingeben."), zurueck
            if was == "umbenennen" and name == gruppe["name"]:
                return tr("Nichts geändert."), zurueck
            if any(g["art"] == gruppe["art"] and g["name"].lower() == name.lower() for g in alle.values()):
                return (tr("Eine Servergruppe „{name}“ gibt es schon.", name=name) if gruppe["art"] == "Server" else
                        tr("Eine Channelgruppe „{name}“ gibt es schon.", name=name)), zurueck
        try:
            if was == "speichern":
                try:
                    aenderungen, raum_power = self.rechte_plan(gruppe, roh)
                except ValueError as err:
                    return tr("Nicht gespeichert: {err}", err=err), zurueck
                if raum_power is not None:
                    self.bot.s["raeume"]["werfen_power"] = raum_power
                    save_settings(self.bot.s)
                # Beim Wechsel auf eine andere Gruppe speichert die Seite selbst und geht danach dorthin.
                weiter = feld("weiter", 20)
                if weiter in alle:
                    zurueck = f"/gruppen?ansicht=rechte&g={weiter}"
                if not aenderungen:
                    return ("" if weiter else tr("Nichts geändert.")), zurueck
                self.bot.rechte_vormerken(aenderungen, gruppe["name"])
                self.nur_webseite_merken(gruppe, feld("vergeben", 5))
                n = len(aenderungen)
                text = (tr("Rechte von „{name}“ gespeichert (1 Änderung). Der Bot überträgt sie im Hintergrund an den "
                           "TS-Server, du kannst gleich weitermachen.", name=gruppe["name"]) if n == 1 else
                        tr("Rechte von „{name}“ gespeichert ({n} Änderungen). Der Bot überträgt sie im Hintergrund an den "
                           "TS-Server, du kannst gleich weitermachen.", name=gruppe["name"], n=n))
            elif was == "guest_rechte":
                if guest is None:
                    return tr("Ich finde die Gruppe Guest nicht. Bitte die Rechte neu laden."), zurueck
                ziele = [g for g in server if g is not guest] if feld("alle", 1) == "1" else [gruppe]
                aenderungen = [(g, p, int(guest["rechte"][p].get("permvalue") or 0)) for g in ziele
                               for p in guest_fehlt(guest, g)]
                if not aenderungen:
                    return tr("Es fehlen keine Rechte von Guest."), zurueck
                titel = gruppe["name"] if len(ziele) == 1 else f"{len(ziele)} Gruppen"
                self.bot.rechte_vormerken(aenderungen, titel)
                namen = ", ".join(sorted({g["name"] for g, _, _ in aenderungen}))
                text = (tr("Fehlende Rechte von „{name}“ übernommen: {anzahl} Rechte bei {namen}. Der Bot überträgt "
                           "sie im Hintergrund an den TS-Server.", name=guest['name'], anzahl=len(aenderungen), namen=namen))
            elif was == "kopieren":
                antwort = self.bot.q.cmd(f"{art}groupcopy", {"s" + feldname: gruppe["id"], "t" + feldname: 0,
                                                              "name": name, "type": 1})
                neu = neue_gruppen_id(self.bot.q, art, antwort, name)
                self.bot.gruppen_zeit = 0
                text = tr("„{name}“ kopiert, die neue Gruppe heißt „{name2}“.", name=gruppe['name'], name2=name)
                if not neu:
                    self.bot.rechte = None
                    return text + tr(" Bitte die Rechte neu laden."), "/gruppen?ansicht=rechte"
                # Die Kopie hat genau die Rechte des Originals, deshalb muss nichts neu gelesen werden.
                kopie = dict(gruppe, id=neu, key=gruppe["key"][0] + neu, name=name, standard=False, channel_admin=False,
                             rechte={p: dict(w) for p, w in gruppe["rechte"].items()})
                self.bot.rechte["gruppen"].append(kopie)
                zurueck = f"/gruppen?ansicht=rechte&g={kopie['key']}"
            elif was == "umbenennen":
                self.bot.q.cmd(f"{art}grouprename", {feldname: gruppe["id"], "name": name})
                text = tr("„{name}“ heißt jetzt „{name2}“.", name=gruppe['name'], name2=name)
                gruppe["name"] = name
                self.bot.gruppen_zeit = 0
            elif was == "loeschen":
                if gruppe["standard"] or gruppe.get("channel_admin") or gruppe["name"] == self.bot.s["bot_gruppe"]:
                    return tr("Diese Gruppe braucht der TS-Server oder der Bot, sie kann nicht gelöscht werden."), zurueck
                self.bot.q.cmd(f"{art}groupdel", {feldname: gruppe["id"], "force": 1})
                self.bot.rechte["gruppen"].remove(gruppe)
                self.bot.gruppen_zeit = 0
                text = tr("Gruppe „{name}“ gelöscht.", name=gruppe['name'])
                zurueck = "/gruppen?ansicht=rechte"
            else:
                return tr("Unbekannte Aktion."), zurueck
        except QueryError as err:
            return tr("Hat nicht geklappt: {err}", err=err), zurueck
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err), zurueck
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text, zurueck

    def gruppe_icon(self, g):
        if g["art"] == "Server":
            return self.gruppen_icon(g["id"], g["name"])
        return ts_icon(g.get("iconid")) or icon_fuer(g["name"], GRUPPEN_ICONS, "guest")

    def uebertragen_band(self):
        """Hinweis auf den Seiten Gruppen und Channels, solange der Bot Rechte überträgt oder wenn etwas nicht ankam."""
        job = self.bot.rechte_job
        if job:
            return lade_karte(tr("Rechte von „{titel}“ werden übertragen", titel=e(job['titel'])),
                              tr("noch 1 Änderung") if job["offen"] == 1 else tr("noch {n} Änderungen", n=job["offen"]),
                              tr("Etwa {sekunden} Sekunden. Du kannst trotzdem weiter einstellen und speichern, der Bot "
                                 "arbeitet alles der Reihe nach ab.", sekunden=job["offen"] + 1), zeilen=0, sekunden=4)
        if self.bot.rechte_fehler:
            return (f"<p class=warn-box>{e(self.bot.rechte_fehler)} "
                    f"{tr('Was hier steht, stimmt deshalb vielleicht nicht mehr mit dem TS-Server überein. Bitte die Rechte neu laden.')}</p>")
        return ""

    def rechte_seite(self):
        """Rechte wie bei Discord: links alle Gruppen, rechts die Schalter der gewählten Gruppe."""
        stand = self.bot.rechte
        lese = self.bot.lese_job
        laden = "" if lese else (
            f"<form method=post action=/gruppen>{versteckt(was='rechte_lesen')}"
            f"<button class='btn{' klein' if stand else ' primary'}'>{tr('Neu laden') if stand else tr('Rechte laden')}</button></form>")
        meldungen = ""
        if lese:
            meldungen = lade_karte(tr("Rechte werden geladen"), lese.get("stand", ""),
                                   tr("Eine Abfrage pro Sekunde, damit der TS-Server nicht bremst. Du kannst die Seite verlassen."),
                                   zeilen=5)
        elif self.bot.lese_fehler:
            meldungen = f"<p class=warn-box>{tr('Laden hat nicht geklappt: {fehler}', fehler=e(self.bot.lese_fehler))}</p>"
        if self.bot.gruppen_assistent is not None:
            return self.gruppen_assistent_seite(meldungen)
        assistent = ("" if lese else f"<form method=post action=/gruppen>{versteckt(was='assistent_start')}"
                     f"<button class='btn klein' title='{tr('Geht alle Gruppen einmal durch: Rechte von Guest ergänzen, freiwillig ein Icon')}'>"
                     f"{tr('Gruppen einrichten')}</button></form>")
        if lese:
            return f"<div id=rechte>{meldungen}</div>"
        if not stand:
            return (f"<div id=rechte>{meldungen}<section class='panel leer-karte'><span class=leer-sym>{li('schild')}</span>"
                    f"<div><h2>{tr('Rechte noch nicht geladen')}</h2><p>"
                    f"{tr('Wie bei Discord: pro Gruppe, was sie darf und wen sie verschieben, werfen oder bannen darf. Dafür liest der Bot einmal alle Rechte vom TS-Server.')}"
                    f"</p></div><div class=knoepfe>{laden}</div><p class='hint u-m0'>"
                    f"{tr('Dauert etwa eine halbe Minute, die Seite darf zu.')}</p></section></div>")
        alle, server, guest, admin = self.rechte_teile()
        gruppen = stand["gruppen"]
        wahl = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("g") or [""])[0]
        gruppe = alle.get(wahl) or (server[0] if server else None)

        def eintrag(g):
            if g["geschuetzt"] == "trenner":
                return f"<hr class=trenner title='{tr('Trenner aus dem TS-Programm')}'>"
            ic = icon(self.gruppe_icon(g))
            if g["geschuetzt"]:
                return f"<span class=zu title='{tr('Verwaltet der Bot')}'>{ic}<span>{e(g['name'])}</span><small>Bot</small></span>"
            an = " class=on aria-current=page" if g is gruppe else ""
            return f"<a href='/gruppen?ansicht=rechte&g={g['key']}'{an}>{ic}<span>{e(g['name'])}</span></a>"

        raenge = [g for g in gruppen if g["geschuetzt"] == "rang"]
        rang_zeile = (f"<span class=zu title='{tr('Kopien von Guest, die vergibt nur der Bot')}'>{icon('rang1')}<span>"
                      f"{tr('{n} Ränge', n=len(raenge))}</span><small>{tr('wie Guest')}</small></span>" if raenge else "")
        liste = f"<span class=lbl2>{tr('Servergruppen nach Rangfolge')}</span>"
        for i, st in enumerate(self.stufen_von(server, "i_channel_join_power")):
            liste += (f"<div class=gl-st><span class=gl-n title='{tr('Stufe {n}', n=i + 1)}'>{i + 1}</span><div>"
                      + "".join(eintrag(x) for x in st) + (rang_zeile if any(x["standard"] for x in st) else "") + "</div></div>")
        weitere = [g for g in gruppen if g["art"] == "Server" and g["geschuetzt"] and g["geschuetzt"] != "rang"]
        if weitere:
            liste += f"<span class=lbl2>{tr('Verwaltet der Bot')}</span>" + "".join(eintrag(g) for g in weitere)
        liste += f"<span class=lbl2>{tr('Channelgruppen')}</span>" + "".join(eintrag(g) for g in gruppen if g["art"] == "Channel")
        band = self.uebertragen_band()
        rechts = self.rolle(gruppe, alle, server, guest, admin) if gruppe else f"<p class=muted>{tr('Keine Gruppen gefunden.')}</p>"
        rangfolge = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("ansicht") or [""])[0] == "rangfolge"
        g_param = f"g={gruppe['key']}&" if gruppe else ""
        tabs = ""
        kopf = (f"<div class=kopfzeile><div class=kopf-links>{tabs}{assistent}</div><form method=post action=/gruppen class=neu-laden>"
                f"{versteckt(was='rechte_lesen')}<span class=dim>{tr('Rechte geladen um {zeit}', zeit=uhrzeit(stand['zeit']))} · </span>"
                f"<button class=linkknopf>{tr('neu laden')}</button></form></div>")
        if rangfolge:
            return f"<div id=rechte>{meldungen}{band}{kopf}{self.rangfolge_seite()}</div>"
        return (f"<div id=rechte>{meldungen}{band}{kopf}<div class=raster-kanal><nav class='panel rollen gliste' "
                f"aria-label=Gruppen>{liste}</nav>{rechts}</div>{self.wer_darf_wen(server)}</div>")

    def rolle(self, g, alle, server, guest, admin):
        """
        Eine Gruppe im Aufbau der Channel-Rechte: Satz in Klartext, Schnellwahl, Reihen (Leute, Channels, Dateien,
        Vergeben). Gespeichert wird über die Speichern-Leiste (was=speichern, wie bisher).
        """
        ist_server = g["art"] == "Server"
        mitglieder = len([m for m in ((self.bot.gruppen_stand or {}).get("mitglieder") or {}).get(g["id"], [])
                          if m.get("cldbid")]) if ist_server else None
        art = tr("Servergruppe") if ist_server else tr("Channelgruppe")
        if g["standard"]:
            art += tr(", bekommt jeder Neue") if ist_server else tr(", hat jeder in Channels ohne andere Channelgruppe")
        stufen = self.stufen_von(server, "i_channel_join_power")
        stufe = next((i for i, s in enumerate(stufen) if g in s), None)
        unter = [x for i, s in enumerate(stufen) for x in s if stufe is not None and i > stufe]
        if mitglieder is not None:
            info = art + " · " + (tr("1 Person") if mitglieder == 1 else tr("{n} Leute", n=mitglieder))
        else:
            info = art
        if stufe is not None:
            info += " · " + tr("Stufe {n} von {max}", n=stufe + 1, max=len(stufen))
        loeschbar = not (g["standard"] or g.get("channel_admin") or g["name"] == self.bot.s["bot_gruppe"])
        menue = (f"<details class='menu rolle-menue'><summary class='ibtn ohne' aria-label='{tr('Mehr zu {name}', name=e(g['name']))}'>"
                 f"{li('punkte')}</summary><div class=pop>"
                 f"<div class=row><input type=text name=name form=g-umbenennen maxlength=30 value='{e(g['name'])}' "
                 f"aria-label='{tr('Neuer Name')}' required><button class=btn form=g-umbenennen>{tr('Umbenennen')}</button></div>"
                 f"<div class=row><input type=text name=name form=g-kopieren maxlength=30 placeholder='{tr('Name der Kopie')}' "
                 f"aria-label='{tr('Name der Kopie')}' required><button class=btn form=g-kopieren>{tr('Kopieren')}</button></div>"
                 + (f"<button class='btn leise gefahr' form=g-loeschen>{li('x')}{tr('Löschen, auch im TeamSpeak')}</button>"
                    if loeschbar else "")
                 + "</div></details>")
        aussen = (f"<form id=g-umbenennen method=post action=/gruppen>{versteckt(was='umbenennen', g=g['key'])}</form>"
                  f"<form id=g-kopieren method=post action=/gruppen>{versteckt(was='kopieren', quelle=g['key'])}</form>"
                  f"<form id=g-loeschen method=post action=/gruppen data-frage='{tr('Diese Gruppe wirklich löschen? Alle, die sie haben, verlieren sie.')}'>"
                  f"{versteckt(was='loeschen', g=g['key'])}</form>"
                  f"<form id=g-guest-0 method=post action=/gruppen>{versteckt(was='guest_rechte', g=g['key'], alle='0')}</form>"
                  f"<form id=g-guest-1 method=post action=/gruppen>{versteckt(was='guest_rechte', g=g['key'], alle='1')}</form>")
        kopf = (f"<div class=kanal-titel>{icon(self.gruppe_icon(g))}<div class=rolle-name><h2>{e(g['name'])}</h2>"
                f"<small class=dim>{e(info)}</small></div>{menue}</div>")
        if g["geschuetzt"]:
            return (f"<section class='panel flach'><div class=kanal-kopf>{kopf}<p class='hint u-m0'>"
                    f"{tr('Diese Gruppe richtet der Bot selbst ein (Ränge bzw. eigene Räume). Hier lässt sie sich nicht ändern.')}"
                    f"</p></div></section>{aussen}")

        def reihe(titel, hilfe, ctrl):
            return (f"<div class=reihe><div class=txt><b>{titel}</b>{f'<small>{hilfe}</small>' if hilfe else ''}</div>"
                    f"<div class=ctrl>{ctrl}</div></div>")

        def schalter(key, text, an):
            text = tr(text)
            return reihe(e(text), "", f"<label class=schalter><input type=checkbox name=schalter value={key}"
                                      f"{' checked' if an else ''} aria-label='{e(text)}'><span class=spur></span></label>")

        # Verschieben, Rauswerfen, Bannen: Chips nach der Stufe der Ziele (benötigte Power), wer darunter steht, ist mit drin
        leute, kann = [], []
        for key, text, verb, power, needed, _ in ZIEL_RECHTE:
            if not ist_server and key != "werfen_channel":
                continue
            jetzt = self.trifft(g, power, needed, server)
            ziel_stufen = collections.OrderedDict()
            for z in sorted(server, key=lambda z: -recht_wert(z, needed)):
                ziel_stufen.setdefault(recht_wert(z, needed), []).append(z)
            chips = "".join(
                f"<label class=lchip><input type=checkbox name=ziel_{key} value='{' '.join(z['key'] for z in s)}'"
                f"{' data-unter=1' if all(z in unter for z in s) else ''}{' checked' if s[0]['key'] in jetzt else ''}>"
                f"{e(' · '.join(z['name'] for z in s))}{' + ' + tr('Ränge') if any(z['standard'] for z in s) else ''}</label>"
                for s in ziel_stufen.values())
            leute.append(reihe(tr(text), tr("Wen? Wer darunter steht, ist mit drin.") if key == "verschieben" else "",
                               f"<div class=lchips data-leiter=runter data-ziel={key}>{chips}</div>"))
            if jetzt:
                kann.append((tr(verb), [x["name"] for x in server if x["key"] in jetzt]))
        schalter_liste = SERVER_SCHALTER if ist_server else CHANNEL_SCHALTER
        leute += [schalter(k, t, schalter_an(g, r)) for k, t, b, r in schalter_liste if b == "leute"]
        channels = [schalter(k, t, schalter_an(g, r)) for k, t, b, r in schalter_liste if b in ("channels", "channel")]
        dateien = []
        if ist_server:
            for perm, text in DATEI_GRENZEN:
                p = g["rechte"].get(perm) or {}
                wert = "" if p.get("permvalue", "-1") == "-1" else p.get("permvalue", "")
                dateien.append(reihe(tr(text), tr("Leer heißt ohne Grenze, 0 heißt gar nichts.") if perm == DATEI_GRENZEN[0][0] else "",
                                     f"<span class=mb><input type=text inputmode=numeric class=i-s name=grenze_{perm} "
                                     f"value='{e(wert)}' placeholder=∞ aria-label='{e(tr(text))} (MB)'><span>MB</span></span>"
                                     + versteckt(**{f"grenze_{perm}_vorher": wert})))
        if g.get("channel_admin"):
            vergeben = reihe(tr("Wer darf „{name}“ vergeben", name=e(g['name'])), tr("Fest eingestellt, damit niemand sonst Channel Admin "
                             "verteilt."), f"<span class=pill>{li('schloss')}{tr('nur Admins')}</span>")
        else:
            jetzt = recht_wert(g, VERGEBEN_RECHTE[0])
            optionen = self.vergeben_optionen(server) + [(SCHUTZ_NUR_BOT, tr("Nur hier auf der Webseite"))]
            gewaehlt = next(w for w, _ in optionen if w >= min(jetzt, SCHUTZ_NUR_BOT))
            auswahl = "".join(f"<option value={w}{' selected' if w == gewaehlt else ''}>{e(t)}</option>" for w, t in optionen)
            vergeben = reihe(tr("Wer darf „{name}“ vergeben", name=e(g['name'])), tr("Im TeamSpeak-Programm geben und wegnehmen."),
                             f"<select class='dd l' name=vergeben aria-label='{tr('Wer darf diese Gruppe vergeben')}'>{auswahl}</select>"
                             + versteckt(vergeben_vorher=gewaehlt))

        warnung = ""
        if ist_server and guest:
            fehlt = guest_fehlt(guest, g) if g is not guest else []
            andere = [x for x in server if x is not guest and guest_fehlt(guest, x)]

            def knopf(text, alle_):
                return f"<button class=btn form=g-guest-{alle_}>{text}</button>"

            if fehlt:
                kurz = (tr("{name} fehlt 1 Recht von {guest}.", name=e(g["name"]), guest=e(guest["name"])) if len(fehlt) == 1 else
                        tr("{name} fehlen {n} Rechte von {guest}.", name=e(g["name"]), n=len(fehlt), guest=e(guest["name"])))
                warnung = (f"<div class=warn-box><p><b>{kurz}</b> "
                           f"{tr('Wer sie bekommt, verliert {guest} und sieht sonst z. B. niemanden mehr.', guest=e(guest['name']))}"
                           f"</p><div class=knoepfe>{knopf(tr('Rechte von {guest} übernehmen', guest=e(guest['name'])), '0')}"
                           + (knopf(tr("Bei allen {anzahl} übernehmen", anzahl=len(andere)), "1") if len(andere) > 1 else "")
                           + "</div></div>")

        und = lambda n: (", ".join(n[:-1]) + " " + tr("und") + " " + n[-1]) if len(n) > 1 else (n[0] if n else "")
        satz = f"<b>{e(g['name'])}</b>"
        satz += tr(" steht auf Stufe {stufe} von {anzahl}. ", stufe=stufe + 1, anzahl=len(stufen)) if stufe is not None else ". "
        # Gleiche Ziele zusammenfassen: „Darf A und B verschieben und aus dem Channel werfen.“ statt zwei Sätzen.
        gleich = {}
        for verb, n in kann:
            gleich.setdefault(tuple(n), []).append(verb)
        satz += (" ".join(tr("Darf {wen} {was}.", wen=e(und(list(n))), was=und(verben)) for n, verben in gleich.items()) if kann else
                 tr("Darf niemanden verschieben, werfen oder bannen."))
        an = [tr(t) for k, t, b, r in schalter_liste if schalter_an(g, r)]
        if an:
            satz += " " + tr("Dazu: {was}.", was=e(und(an)))
        schnell = {tr("Wie Guest"): {"schalter": [], "ziele": []},
                   tr("Mitglied"): {"schalter": ["anstupsen", "channel_kurz"], "ziele": []},
                   "Moderator": {"schalter": ["anstupsen", "prio", "channel_kurz", "bearbeiten", "alle_sehen"],
                                 "ziele": ["verschieben", "werfen_channel"]},
                   tr("Alles"): {"schalter": [k for k, _, _, _ in SERVER_SCHALTER], "ziele": [k for k, *_ in ZIEL_RECHTE]}}
        schnellwahl = ("" if not ist_server else
                       f"<div class=vorlagen><span class=dim>{tr('Schnellwahl')}</span><div class=seg data-gschnell>"
                       + "".join(f"<button type=button data-gvorlage='{e(json.dumps(v))}'>{t}</button>" for t, v in schnell.items())
                       + f"<button type=button data-gvorlage='{{}}'>{tr('Eigene')}</button></div></div>")
        oben = (f"<div class=kanal-kopf>{kopf}{warnung}<div class=satz>{li('info')}<p>{satz}</p></div>{schnellwahl}</div>")
        teile = [f"<div class=reihen-kopf>{tr('Leute')}</div>{''.join(leute)}" if leute else "",
                 f"<div class=reihen-kopf>{'Channels' if ist_server else tr('Im Channel')}</div>{''.join(channels)}" if channels else "",
                 f"<div class=reihen-kopf>{tr('Dateien')}</div>{''.join(dateien)}" if dateien else "",
                 f"<div class=reihen-kopf>{tr('Vergeben')}</div>{vergeben}"]
        return (f"<form method=post action=/gruppen class='panel flach gruppen-form' data-entwurf>"
                f"{versteckt(was='speichern', g=g['key'])}{oben}<div class=reihen>{''.join(teile)}</div></form>{aussen}")

    # --- Rangfolge: Stufen der Servergruppen, daraus rechnet der Bot alle Zahlen (rechte.rangfolge_rechnen) ---

    def rangfolge_teile(self):
        """(feste Gruppen oben, Stufen darunter als Listen von Gruppen) aus den geladenen Rechten."""
        _, server, guest, _ = self.rechte_teile()
        fest = [g for g in server if recht_wert(g, "i_channel_join_power") >= OBEN_FEST and g is not guest]
        rest = [g for g in server if g not in fest]
        stufen = self.stufen_von(rest, "i_channel_join_power")
        # Guest steht immer ganz unten, auch wenn die Zahlen gerade etwas anderes sagen
        if guest is not None:
            stufen = [st for st in ([g for g in st if g is not guest] for st in stufen) if st]
            if stufen and recht_wert(stufen[-1][0], "i_channel_join_power") == recht_wert(guest, "i_channel_join_power"):
                stufen[-1].append(guest)
            else:
                stufen.append([guest])
        return fest, stufen

    def rangfolge_seite(self):
        fest, stufen = self.rangfolge_teile()
        if not self.bot.kanal_rechte:
            return (f"<section class='panel leer-karte'><span class=leer-sym>{li('schild')}</span><div><h2>"
                    f"{tr('Erst die Rechte der Channels laden')}</h2><p>"
                    f"{tr('Die Rangfolge stellt auch die Channels passend ein. Dafür braucht der Bot ihre Rechte.')}</p></div>"
                    f"<div class=knoepfe><form method=post action=/channels>{versteckt(was='lesen')}"
                    f"<button class='btn primary'>{tr('Rechte laden')}</button></form></div></section>")

        def chip(g, gesperrt=False):
            name = e(g["name"])
            if gesperrt:
                wo = tr("Steht immer ganz unten") if g["standard"] else tr("Steht immer ganz oben")
                return f"<span class='rchip fest' data-key={g['key']} title='{wo}'>{li('schloss')}{icon(self.gruppe_icon(g))}{name}</span>"
            return (f"<span class=rchip draggable=true data-key={g['key']} tabindex=0>{li('griff')}{icon(self.gruppe_icon(g))}"
                    f"{name}<button type=button class='ibtn ohne' data-stufenmenue aria-label='{tr('{name} verschieben', name=name)}'>"
                    f"{li('punkte')}</button></span>")

        oben = (f"<li class='kkarte stk fest'><span class=st-n>{li('schloss')}</span><div class=st-chips>"
                + "".join(chip(g, True) for g in fest) + f"</div><span class=st-info>{tr('dürfen immer alles')}</span></li>") if fest else ""
        zeilen = []
        for i, st in enumerate(stufen):
            raenge = any(g["standard"] for g in st)
            zeilen.append(f"<li class='kkarte stk' data-stufe><span class=st-n>{i + 1}</span><div class=st-chips>"
                          + "".join(chip(g, g["standard"]) for g in st)
                          + (f"<span class='rchip zu'>{icon('rang1')}{tr('Ränge')}</span>" if raenge else "")
                          + f"</div><span class=st-info>{tr('Standard für Neue und alle Ränge') if raenge else ''}</span></li>")
        wert = e(json.dumps([[g["key"] for g in st] for st in stufen], separators=(",", ":")))
        erklaer = [(tr("Reinkommen und Hochladen"), tr("Darf eine Stufe in einen Channel, dürfen alle darüber auch.")),
                   (tr("Verschieben, Werfen, Bannen"), tr("Geht nur bei Leuten auf tieferen Stufen. Wer gleich hoch steht, kann "
                    "sich nicht gegenseitig rauswerfen.")),
                   (tr("Gleiche Stufe"), tr("Dürfen bei Channels dasselbe, sonst bleiben sie verschieden.")),
                   (tr("Beim Speichern"), tr("Der Bot rechnet alle Zahlen neu. Channels gelten ab derselben Stufe wie vorher.")),
                   (tr("Fest oben und unten"), tr("Wer überall hindarf, steht oben. Guest und die Ränge stehen unten."))]
        rechts = (f"<section class='panel flach'><div class=ph><h2>{tr('So wirkt die Rangfolge')}</h2></div><div class=reihen>"
                  + "".join(f"<div class=reihe><div class=txt><b>{b}</b><small>{t}</small></div></div>" for b, t in erklaer)
                  + "</div></section>")
        return (f"<div class=gleich><form method=post action=/gruppen class='panel flach rangfolge' data-entwurf>"
                f"{versteckt(was='rangfolge')}<input class=still type=text name=stufen value='{wert}' tabindex=-1 aria-hidden=true>"
                f"<div class=ph><h2>{tr('Rangfolge')}</h2><span class=count>{tr('{n} Stufen · ziehen oder ⋮ zum Verschieben', n=len(stufen))}"
                f"</span></div><ol class='kliste stufen-liste'>{oben}{''.join(zeilen)}</ol></form>"
                f"<div class=spalte>{rechts}</div></div>")

    def rangfolge_speichern(self, roh):
        """Neue Rangfolge: prüfen, alle Zahlen rechnen (rechte.rangfolge_rechnen) und im Hintergrund übertragen."""
        if not self.bot.kanal_rechte:
            return tr("Bitte erst die Rechte der Channels laden.")
        alle, server, guest, _ = self.rechte_teile()
        fest, jetzt = self.rangfolge_teile()
        erwartet = {g["key"] for st in jetzt for g in st}
        try:
            stufen = [[str(k) for k in st] for st in json.loads((roh.get("stufen") or ["[]"])[0]) if st]
        except (ValueError, TypeError):
            return tr("Die Rangfolge kam nicht richtig an. Bitte die Seite neu laden.")
        flach = [k for st in stufen for k in st]
        if sorted(flach) != sorted(erwartet) or len(flach) != len(set(flach)):
            return tr("Die Gruppen haben sich inzwischen geändert. Bitte die Rechte neu laden.")
        if guest is not None and guest["key"] not in stufen[-1]:
            return tr("„{name}“ muss ganz unten stehen.", name=guest['name'])
        kanaele = self.bot.kanal_rechte["kanaele"]
        raum = next((g["key"] for g in self.bot.rechte["gruppen"] if g["geschuetzt"] == "raum"), None)
        soll = rangfolge_rechnen(stufen, alle, kanaele, [g["key"] for g in fest], raum=raum)
        fehler = rangfolge_pruefen(stufen, soll, alle, kanaele, [g["key"] for g in fest])
        if fehler:
            log(tr_bot("Rangfolge nicht gespeichert: {fehler}", fehler="; ".join(fehler[:5])))
            return tr("Nicht gespeichert: Die Rechnung passt nicht (Details in der Konsole). Bitte melde das.")
        # Die Ränge sind Kopien von Guest und bekommen dieselben Werte
        if guest is not None:
            for r in (g for g in self.bot.rechte["gruppen"] if g["geschuetzt"] == "rang"):
                soll[r["key"]] = dict(soll.get(guest["key"], {}))
        objekte = dict(alle, **{k["key"]: k for k in kanaele})
        aenderungen = []
        for k, rechte in soll.items():
            ziel = objekte[k]
            for perm, w in rechte.items():
                ist = ziel["rechte"].get(perm)
                if w is None and ist is not None:
                    aenderungen.append((ziel, perm, None))
                elif w is not None and (ist is None or ist.get("permvalue") != str(w) or ist.get("permnegated") == "1"):
                    aenderungen.append((ziel, perm, w))
        if not aenderungen:
            return tr("Nichts geändert.")
        self.bot.rechte_vormerken(aenderungen, "Rangfolge")
        n = len(aenderungen)
        return (tr("Rangfolge gespeichert (1 Änderung an Gruppen und Channels). Der Bot überträgt sie im Hintergrund.")
                if n == 1 else tr("Rangfolge gespeichert ({n} Änderungen an Gruppen und Channels). Der Bot überträgt sie im "
                                  "Hintergrund, eine pro Sekunde.", n=n))
