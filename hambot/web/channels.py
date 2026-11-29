"""Seite Channels: Channel-Baum und Rechte der Channels."""

import collections
import json
import re
import threading
import time
import urllib.parse

from ..grundlagen import ereignis
from ..rechte import (CHANNEL_LEITERN, IMMER, KANAL_VORLAGEN, leiter_rechnen, recht_wert, SPACER_RECHTE, STUMM,
                      Unpassend)
from ..query import geduldig, QueryError
from ..hilfen import channel_ref, ist_spacer, num
from .konten import SPERRE
from .teile import seitenreiter
from .aussehen import avatar, CHANNEL_ICONS, dauer, e, lade_karte, icon, icon_fuer, li, pill, ts_icon, uhrzeit, versteckt
from ..sprache import merken, tr, tr_bot


class ChannelSeiten:
    """Seite Channels: Channel-Baum und Rechte der Channels. Teil der Klasse Webseite (web/server.py)."""

    def channels_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        # Keine Karte „Nachricht an alle“: Sie schrieb in den Server-Chat, und den zeigt der TS6-Client nicht an.
        ansicht = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("ansicht") or [""])[0]
        if not self.ist_admin() or ansicht not in ("rechte", "alle"):
            ansicht = ""
        reiter = seitenreiter("/channels", ansicht, [("", "Live"), ("rechte", tr("Rechte")), ("alle", tr("Alle auf einen Blick"))]
                              if self.ist_admin() else [])
        if ansicht:
            return reiter + self.kanal_rechte_seite(d)
        return f"{reiter}<section class=panel>{self.baum(d)}</section>"

    def baum(self, d):
        bot = self.bot
        channels, clients = d["channels"], d["clients"]
        gruppen_namen = d["gruppen_namen"]
        # Ränge vergibt nur der Bot, deshalb stehen sie nicht zum Geben und Nehmen im Menü. Dazu der Köder und, für Freundes-Konten, die Gruppen, die nur das Admin-Konto vergibt.
        regulaer = {g["sgid"] for g in d["gruppen"] if not self.gruppe_gesperrt(g["sgid"])}
        channel_optionen = "".join(f"<option value={e(c['cid'])}>{e(c.get('channel_name', ''))}</option>" for c in channels
                                   if not ist_spacer(c.get("channel_name", "")))
        gruppen_optionen = "".join(f"<option value={e(g['sgid'])}>{e(g.get('name', ''))}</option>" for g in d["gruppen"]
                                   if g["sgid"] in regulaer)
        musik_name = str(bot.s["musikbot"].get("name") or "").lower()

        kinder = collections.defaultdict(list)
        for c in channels:
            kinder[c.get("pid", "0")].append(c)
        leute = collections.defaultdict(list)
        for c in sorted(clients, key=lambda c: c.get("client_nickname", "").lower()):
            leute[c["cid"]].append(c)

        def person(c):
            name, cldbid = c.get("client_nickname", ""), c.get("client_database_id", "")
            meine = [s for s in bot.client_gruppen(c) if s in gruppen_namen]
            abzeichen = "".join(icon(self.gruppen_icon(s, gruppen_namen[s]), titel=gruppen_namen[s]) for s in meine)
            if musik_name and musik_name in name.lower():
                bild = f"<div class='av img'>{icon('musikbot')}</div>"
            else:
                bild = avatar(name)
            status = []
            if c.get("client_away") == "1":
                status.append(f"<span class='tag warn'>{tr('abwesend')}</span>")
            elif c.get("client_output_muted") == "1":
                status.append(f"<span class='tag warn'>{tr('Ton aus')}</span>")
            inaktiv = dauer(num(c, "client_idle_time"))
            unter = tr("inaktiv seit {inaktiv}", inaktiv=inaktiv) if inaktiv else tr("aktiv")
            entfernen = "".join(
                f"<span class=chip>{icon(self.gruppen_icon(s, gruppen_namen[s]))}{e(gruppen_namen[s])}"
                f"<form method=post action=/aktion>{versteckt(was='gruppe_nehmen', sgid=s, cldbid=cldbid, name=name)}"
                f"<button class=x title='{tr('Aus der Gruppe nehmen')}' aria-label='{tr('Aus {name} nehmen', name=e(gruppen_namen[s]))}'>×</button></form></span>"
                for s in meine if s in regulaer)
            # Im Menü steht nur, was das angemeldete Konto darf.
            teile = []
            if self.darf("leute"):
                # Bei „Nachricht“ entscheidet der gedrückte Knopf, ob angestupst oder geschrieben wird.
                teile.append(f"""<form method=post action=/aktion>{versteckt(was='verschieben', clid=c['clid'], name=name)}<label>{tr('Verschieben nach')}</label>
<div class=row><select name=cid>{channel_optionen}</select><button class="btn primary">{tr('Verschieben')}</button></div></form>
<form method=post action=/aktion>{versteckt(clid=c['clid'], name=name)}<label>{tr('Nachricht')}</label>
<input type=text name=text maxlength=1000 placeholder='Text' aria-label='{tr('Nachricht an {name}', name=e(name))}' class='u-w-voll'>
<div class=knoepfe><button class=btn name=was value=anstupsen title='{tr('Erscheint als Fenster, höchstens 100 Zeichen')}'>{tr('Anstupsen')}</button>
<button class=btn name=was value=anschreiben title='{tr('Private Nachricht im Chat')}'>{tr('Schreiben')}</button></div></form>""")
            if self.darf("verwalten"):
                in_gruppen = (f"<div><span class=lbl2>{tr('In diesen Gruppen')}</span><div class=chips>{entfernen}</div></div>"
                              if entfernen else "")
                teile.append(f"""<form method=post action=/aktion>{versteckt(was='gruppe_geben', cldbid=cldbid, name=name)}<label>{tr('Gruppe geben')}</label>
<div class=row><select name=sgid>{gruppen_optionen}</select><button class="btn primary">{tr('Geben')}</button></div></form>
{in_gruppen}
<form method=post action=/aktion>{versteckt(clid=c['clid'], name=name)}<span class=lbl2>{tr('Rauswerfen')}</span>
<div class=knoepfe><button class='btn gefahr' name=was value=kick_channel>{tr('Aus dem Channel')}</button>
<button class='btn gefahr' name=was value=kick_server data-frage="{tr('Wirklich vom Server werfen?')}">{tr('Vom Server')}</button></div></form>""")
            menue = ""
            if teile:
                menue = (f"<details class=menu><summary title='{tr('Aktionen')}' aria-label='{tr('Aktionen für {name}', name=e(name))}'>⋮</summary>"
                         f"<div class=pop>{''.join(teile)}</div></details>")
            return (f"<div class=user>{bild}<div class=who><b>{e(name)}</b><small>{unter}</small></div>"
                    f"{''.join(status)}<div class=badges>{abzeichen}</div>{menue}</div>")

        def zweig(pid, tiefe):
            teile = []
            for ch in kinder.get(pid, []):
                name = ch.get("channel_name", "")
                if ist_spacer(name):
                    teile.append("<div class=spacer></div>")
                    continue
                drin = leute.get(ch["cid"], [])
                ic = ts_icon(ch.get("channel_icon_id")) or icon_fuer(name, CHANNEL_ICONS, "channels")
                anzahl = f"<span class=n>{len(drin)}</span>" if drin else ""
                leer = "" if drin or kinder.get(ch["cid"]) else " empty"
                personen = f"<div class=people>{''.join(person(c) for c in drin)}</div>" if drin else ""
                teile.append(f"<div class='zweig t-{min(tiefe, 30)}'><div class='ch{leer}'>{icon(ic)}{e(name)}"
                             f"<span class=id>/{e(ch['cid'])}</span>{anzahl}</div>{personen}</div>")
                teile.append(zweig(ch["cid"], tiefe + 1))
            return "".join(teile)

        hinweis = ""
        if self.darf("leute") or self.darf("verwalten"):
            hinweis = "<p class=hint>" + tr("Über ⋮ neben einem Namen findest du, was du mit der Person machen kannst.") + "</p>"
        return (f"<div class=ph><h2>Channels</h2><span class=count>{tr('{n} online', n=len(clients))}</span></div>"
                f"{hinweis}<div class=tree>{zweig('0', 0)}</div>")

    # --- Channel-Rechte: wer in welchen Channel darf und wo hochgeladen werden darf ---

    def kanal_rechte_lesen(self):
        """
        Startet das Lesen der Rechte aller Gruppen und aller Channels im Hintergrund. Das sind viele Befehle, deshalb
        einer pro Sekunde (Flood-Schutz), bei 30 Channels also etwa eine Minute. Ändert nichts.
        """
        if self.bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        with SPERRE:
            if self.bot.lese_job or self.bot.rechte_job:
                return tr("Der Bot ist gerade schon mit Rechten beschäftigt. Bitte warten, bis das fertig ist.")
            self.bot.lese_job = {"stand": tr_bot("Gruppen")}
        threading.Thread(target=self.kanal_rechte_holen, daemon=True).start()
        return (tr("Der Bot liest jetzt die Rechte aller Gruppen und Channels, eine Abfrage pro Sekunde. Das dauert etwa "
                "eine Minute, die Seite lädt sich von selbst neu."))

    def kanal_rechte_holen(self):
        """Liest im Hintergrund (siehe kanal_rechte_lesen). Das Ergebnis steht danach unter Aktivität."""
        vorher = self.bot.kanal_rechte
        try:
            text = self.kanal_rechte_holen_ohne_job()
        finally:
            self.bot.lese_job = None
        self.bot.lese_fehler = None if self.bot.kanal_rechte and self.bot.kanal_rechte is not vorher else text
        ereignis(text)

    def kanal_rechte_holen_ohne_job(self):
        vorher = self.bot.rechte
        text = self.rechte_lesen(langsam=True)
        if self.bot.rechte is vorher:  # hat nicht geklappt, text sagt warum
            return text
        q = self.bot.q
        if q is None:
            return tr("Nicht mit dem TS-Server verbunden.")
        kanaele, spacer = [], []
        try:
            liste_alle = geduldig(q, "channellist", flags=("-flags", "-limits"))
            for i, c in enumerate(liste_alle):
                self.bot.lese_job = {"stand": tr_bot("Channel {n} von {max}", n=i + 1, max=len(liste_alle))}
                liste = geduldig(q, "channelpermlist", {"cid": c["cid"]}, flags=("-permsid",))
                if ist_spacer(c.get("channel_name", "")):
                    spacer.append({"art": "Kanal", "id": c["cid"], "key": "s" + c["cid"], "name": c.get("channel_name", ""),
                                   "rechte": {p["permsid"]: p for p in liste if p.get("permsid")}})
                    continue
                # channellist schickt channel_flag_maxclients_unlimited meist nicht mit, dann heißt -1 (oder gar keine
                # Angabe) unbegrenzt
                unbegrenzt = (c.get("channel_flag_maxclients_unlimited") == "1" or c.get("channel_maxclients") in (None, "")
                              or num(c, "channel_maxclients") < 0)
                kanaele.append({"art": "Kanal", "id": c["cid"], "key": "k" + c["cid"], "pid": c.get("pid", "0"),
                                "name": c.get("channel_name", ""), "standard": c.get("channel_flag_default") == "1",
                                "passwort": c.get("channel_flag_password") == "1",
                                "plaetze": None if unbegrenzt else num(c, "channel_maxclients"),
                                "rechte": {p["permsid"]: p for p in liste if p.get("permsid")}})
        except QueryError as err:
            return tr("Konnte die Rechte der Channels nicht lesen: {err}", err=err)
        except (OSError, ValueError) as err:
            return tr("TS-Server nicht erreichbar: {err}", err=err)
        self.bot.kanal_rechte = {"zeit": time.time(), "kanaele": kanaele, "spacer": spacer}
        return (tr("Rechte von {anzahl} Gruppen, {anzahl2} Channels und {anzahl3} Spacern geladen.", anzahl=len(self.bot.rechte['gruppen']), anzahl2=len(kanaele), anzahl3=len(spacer)))

    def steuer_hinweis(self, kanal):
        """
        Bei Start-, Neustart- und Stopp-Channels eines Spieleservers: Wer starten darf, prüft der Bot (Seite
        Spieleserver), nicht TeamSpeak. Reinklicken muss jeder können, sonst bekommt der Bot es gar nicht mit.
        """
        channels = (self.bot.stand or {}).get("channels") or []
        for srv in self.bot.s["spieleserver"]:
            for key, satz in (("start_channel_id", merken("Wer hier reinklickt, startet „{name}“.")),
                              ("neustart_channel_id", merken("Wer hier reinklickt, startet „{name}“ neu.")),
                              ("stopp_channel_id", merken("Wer hier reinklickt, stoppt „{name}“."))):
                if channel_ref(channels, srv.get(key)) == kanal["id"]:
                    gruppen = ", ".join(srv.get("erlaubte_gruppen") or [])
                    if srv.get("start_alle", not gruppen):
                        wer = tr("Das darf gerade jeder")
                    else:
                        wer = tr("Das dürfen nur: {gruppen}", gruppen=e(gruppen)) if gruppen else tr("Per TeamSpeak darf das gerade niemand")
                    return (f"<p class=hint>{tr(satz, name=e(srv.get('name') or 'Server'))} {wer}, "
                            f"{tr('ändern unter Spieleserver.')}</p>")
        return ""

    @staticmethod
    def darf_in(g, kanal, power, needed):
        """Ob eine Gruppe in einen Channel darf bzw. dort hochladen: ihre Power reicht für die benötigte des Channels."""
        return recht_wert(g, power) >= recht_wert(kanal, needed)

    def kanal_plan(self, kanal, roh):
        """
        Rechnet aus den Häkchen eines Channels aus, welche Rechte sich ändern müssen: beim Channel selbst, aber auch bei
        den Gruppen und anderen Channels, weil die Stufen über alle Channels zusammenpassen müssen. Die Ränge bekommen
        immer die Werte von Guest. Gibt eine Liste von (Gruppe oder Channel, Recht, Wert oder None) zurück. Passen die
        Häkchen nicht, kommt ValueError.
        """
        def feld(name):
            return (roh.get(name) or [""])[0].strip()

        _, server, guest, _ = self.rechte_teile()
        raenge = [g for g in self.bot.rechte["gruppen"] if g["geschuetzt"] == "rang"]
        kanaele = self.bot.kanal_rechte["kanaele"]
        alle = {x["key"]: x for x in server + raenge + kanaele}
        soll = collections.defaultdict(dict)   # Schlüssel von Gruppe oder Channel -> {Recht: Wert oder None}
        ziele = [k["key"] for k in kanaele]
        for key, text, power, needed, hoechstens in CHANNEL_LEITERN:
            gewaehlt = {x for wert in roh.get(key, []) for x in wert.split()}
            wer = {}
            for g in server:
                wer[g["key"]] = {k["key"] for k in kanaele if k is not kanal and self.darf_in(g, k, power, needed)}
                # Admins dürfen immer, und in den Standard-Channel kommt jeder, der auf den Server kommt.
                if g["key"] in gewaehlt or recht_wert(g, power) >= IMMER or key == "rein" and kanal["standard"]:
                    wer[g["key"]].add(kanal["key"])
            try:
                stufen, noetig = leiter_rechnen(wer, ziele, {g["key"]: recht_wert(g, power) for g in server},
                                                {k["key"]: recht_wert(k, needed) for k in kanaele}, hoechstens)
            except Unpassend as err:
                a, b = (alle[k]["name"] for k in err.args[:2])
                nur_a, nur_b = (f"in „{alle[k]['name']}“" + (" hochladen" if key == "hochladen" else "") if k else ""
                                for k in err.args[2:])
                raise ValueError(tr("„{a}“ darf {nur_a}, „{b}“ nicht. Dafür darf „{b}“ {nur_b}, „{a}“ nicht. Das "
                                    "kann TeamSpeak nicht: Es arbeitet mit Stufen, von zwei Gruppen muss eine "
                                    "überall dürfen, wo die andere darf.", a=a, nur_a=nur_a, b=b, nur_b=nur_b)) from None
            for g in server:
                soll[g["key"]][power] = stufen[g["key"]] or None
            for k in kanaele:
                soll[k["key"]][needed] = noetig[k["key"]] or None
            if guest:
                for r in raenge:
                    soll[r["key"]][power] = stufen[guest["key"]] or None

        # Alle sehen, wer drin ist. Reden dürfen alle, außer der Channel ist stumm (z. B. AFK).
        soll[kanal["key"]]["i_channel_needed_subscribe_power"] = None
        stumm = ("reden" not in roh) if "reden_feld" in roh else ("stumm" in roh)
        soll[kanal["key"]]["i_client_needed_talk_power"] = STUMM if stumm else None
        # Sprech-Power am Channel selbst gilt für jeden darin und hebelt die Grenze aus, deshalb immer weg.
        soll[kanal["key"]]["i_client_talk_power"] = None
        # Passwort und Höchstzahl (der Standard-Channel kann beides nicht haben)
        if not kanal["standard"]:
            passwort = (roh.get("passwort") or [""])[0][:100]
            if "passwort_weg" in roh and kanal["passwort"]:
                soll[kanal["key"]]["passwort"] = {"channel_password": ""}
            elif passwort:
                soll[kanal["key"]]["passwort"] = {"channel_password": passwort}
            plaetze = feld("plaetze")
            if plaetze != feld("plaetze_vorher") and (plaetze.isdigit() and int(plaetze) > 0 or not plaetze):
                soll[kanal["key"]]["plaetze"] = ({"channel_maxclients": min(int(plaetze), 1000),
                                                  "channel_flag_maxclients_unlimited": 0} if plaetze
                                                 else {"channel_flag_maxclients_unlimited": 1})

        aenderungen = []
        for k, rechte in soll.items():
            ziel = alle[k]
            for perm, w in rechte.items():
                ist = ziel["rechte"].get(perm)
                if isinstance(w, dict):
                    aenderungen.append((ziel, perm, w))
                elif w is None and ist is not None:
                    aenderungen.append((ziel, perm, None))
                elif w is not None and (ist is None or ist.get("permvalue") != str(w) or ist.get("permnegated") == "1"):
                    aenderungen.append((ziel, perm, w))
        return aenderungen

    def kanal_aendern(self, roh):
        """Formulare der Channel-Rechte. Nur für den Admin. Gibt (Meldung, Adresse für danach) zurück."""
        was = (roh.get("was") or [""])[0]
        key = (roh.get("k") or [""])[0].strip()[:20]
        zurueck = f"/channels?ansicht=rechte&k={urllib.parse.quote(key)}" if key else "/channels?ansicht=rechte"
        if was == "lesen":
            return self.kanal_rechte_lesen(), zurueck
        if was not in ("speichern", "spacer_sperren", "spacer_entsperren"):
            return tr("Unbekannte Aktion."), zurueck
        if self.bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden."), zurueck
        if not self.bot.rechte or not self.bot.kanal_rechte:
            return tr("Bitte erst die Rechte laden."), zurueck
        if self.bot.lese_job:
            return tr("Der Bot liest gerade noch die Rechte. Bitte warten, bis das fertig ist."), zurueck
        if was in ("spacer_sperren", "spacer_entsperren"):
            return self.spacer_aendern(was == "spacer_sperren", key), "/channels?ansicht=rechte#spacer"
        kanal = next((k for k in self.bot.kanal_rechte["kanaele"] if k["key"] == key), None)
        if kanal is None:
            return tr("Diesen Channel kenne ich nicht. Bitte die Rechte neu laden."), "/channels?ansicht=rechte"
        try:
            aenderungen = self.kanal_plan(kanal, roh)
        except ValueError as err:
            return tr("Nicht gespeichert: {err}", err=err), zurueck
        # Beim Wechsel auf einen anderen Channel speichert die Seite selbst und geht danach dorthin.
        weiter = (roh.get("weiter") or [""])[0].strip()[:20]
        if weiter[1:].isdigit() and weiter[0] == "k":
            zurueck = f"/channels?ansicht=rechte&k={weiter}"
        if not aenderungen:
            return ("" if weiter else tr("Nichts geändert.")), zurueck
        self.bot.rechte_vormerken(aenderungen, kanal["name"])
        n = len(aenderungen)
        text = (tr("Channel „{name}“ gespeichert (1 Änderung). Der Bot überträgt sie im Hintergrund an den TS-Server, "
                   "du kannst gleich weitermachen.", name=kanal["name"]) if n == 1 else
                tr("Channel „{name}“ gespeichert ({n} Änderungen). Der Bot überträgt sie im Hintergrund an den TS-Server, "
                   "du kannst gleich weitermachen.", name=kanal["name"], n=n))
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text, zurueck

    @staticmethod
    def spacer_titel(sp):
        """„[cspacer]Public“ wird zu „Public“, ein Spacer nur aus Strichen bleibt Striche."""
        rest = re.sub(r"^\[[^\]]*spacer[^\]]*\]", "", sp["name"], flags=re.I).strip()
        return rest or tr("Leerer Spacer /{id}", id=sp['id'])

    @staticmethod
    def spacer_offen(sp):
        """Was an einem Spacer noch geht (Texte aus SPACER_RECHTE). Leer heißt: ganz gesperrt."""
        return [text for perm, text, wert in SPACER_RECHTE if recht_wert(sp, perm) < wert]

    def spacer_aendern(self, sperren, key):
        """Vorlage „Gesperrt“ auf einen Spacer (key) oder alle („alle“) anwenden bzw. wieder herausnehmen."""
        alle = self.bot.kanal_rechte.get("spacer") or []
        ziele = alle if key == "alle" else [sp for sp in alle if sp["key"] == key]
        if not ziele:
            return tr("Diesen Spacer kenne ich nicht. Bitte die Rechte neu laden.")
        aenderungen = []
        for sp in ziele:
            for perm, _, wert in SPACER_RECHTE:
                if sperren and recht_wert(sp, perm) != wert:
                    aenderungen.append((sp, perm, wert))
                elif not sperren and perm in sp["rechte"]:
                    aenderungen.append((sp, perm, None))
        wen = tr("alle Spacer") if key == "alle" else tr("Spacer „{name}“", name=self.spacer_titel(ziele[0]))
        if not aenderungen:
            return tr("{wen}: nichts zu ändern.", wen=wen[0].upper() + wen[1:])
        self.bot.rechte_vormerken(aenderungen, wen)
        text = (tr("Gesperrt: {wen} ({anzahl} Änderungen). Der Bot überträgt sie im Hintergrund an den TS-Server.",
                   wen=wen, anzahl=len(aenderungen)) if sperren else
                tr("Entsperrt: {wen} ({anzahl} Änderungen). Der Bot überträgt sie im Hintergrund an den TS-Server.",
                   wen=wen, anzahl=len(aenderungen)))
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text

    def spacer_karte(self, spacer):
        """Übersicht der Spacer mit Vorlage „Gesperrt“: niemand kommt rein, schiebt hinein, bearbeitet oder löscht."""
        if not spacer:
            return ("<section class=panel id=spacer><div class=ph><h2>Spacer</h2></div><p class='muted u-m0'>"
                    + tr("Keine Spacer gefunden.") + "</p></section>")

        def knopf(was, key, text, art="btn klein"):
            return (f"<form method=post action=/channels>{versteckt(was=was, k=key)}"
                    f"<button class='{art}'>{text}</button></form>")

        zeilen = ""
        for sp in spacer:
            offen = self.spacer_offen(sp)
            if not offen:
                status, aktion = pill(tr("gesperrt"), "ok"), knopf("spacer_entsperren", sp["key"], tr("Entsperren"))
            else:
                status = f"<span class=muted>{tr('offen: {was}', was=e(', '.join(tr(x) for x in offen)))}</span>"
                aktion = knopf("spacer_sperren", sp["key"], tr("Sperren"))
            zeilen += f"<tr><td>{e(self.spacer_titel(sp))}</td><td>{status}</td><td>{aktion}</td></tr>"
        alle_zu = all(not self.spacer_offen(sp) for sp in spacer)
        oben = "" if alle_zu else knopf("spacer_sperren", "alle", tr("Alle sperren"), "btn primary klein")
        return (f"<section class=panel id=spacer><div class=ph><h2>Spacer</h2><span class=count>{len(spacer)}</span>{oben}</div>"
                f"<p class=hint>{tr('Gesperrt heißt: Niemand kommt hinein, löschen kann sie niemand. Zum Löschen erst entsperren.')}</p>"
                f"<div class=breit-scroll><table class='tabelle matrix'><thead><tr><th>Spacer</th><th>{tr('Stand')}</th><th></th>"
                f"</tr></thead><tbody>{zeilen}</tbody></table></div></section>")

    # --- Channel-Rechte: Baum wie im TeamSpeak links, rechts ein Satz in Klartext, Schnellwahl und Reihen ---

    @staticmethod
    def stufen_von(server, power):
        """
        Die Gruppen als Leiter für ein Recht (Reinkommen oder Hochladen): nach ihrer Power absteigend, gleiche Power
        heißt gleiche Stufe. Was ein Channel erlaubt, ist immer eine solche Stufe und alles darüber (TeamSpeak vergleicht
        nur Zahlen). Deshalb lassen die Chips nur so etwas zu, und es kann keinen Widerspruch geben.
        """
        stufen = collections.OrderedDict()
        for g in sorted(server, key=lambda g: -recht_wert(g, power)):
            stufen.setdefault(recht_wert(g, power), []).append(g)
        return list(stufen.values())

    def leiter_chips(self, kanal, server, key, power, needed):
        fest_alle = key == "rein" and kanal["standard"]
        chips = []
        for stufe in self.stufen_von(server, power):
            wert = recht_wert(stufe[0], power)
            fest = wert >= IMMER or fest_alle
            an = fest or self.darf_in(stufe[0], kanal, power, needed)
            namen = " · ".join(g["name"] for g in stufe) + (tr(" + Ränge") if any(g["standard"] for g in stufe) else "")
            schluessel = " ".join(g["key"] for g in stufe)
            titel = tr("Dürfen immer") if wert >= IMMER else (tr("In den Standard-Channel kommt jeder") if fest else "")
            chips.append(f"<label class='lchip{' fest' if fest else ''}'{f' title={chr(39)}{titel}{chr(39)}' if titel else ''}>"
                         f"<input type=checkbox name={key} value='{e(schluessel)}' data-name='{e(namen)}'"
                         f"{' checked' if an else ''}{' disabled' if fest else ''}>{li('schloss') if fest else ''}"
                         f"{e(namen)}</label>")
        return f"<div class=lchips data-leiter=hoch data-feld={key}>{''.join(chips)}</div>"

    def kanal_satz(self, kanal, server):
        """Was gerade gilt, in einem Satz (das Skript schreibt ihn beim Ändern neu)."""
        def gruppen(power, needed):
            n = [g["name"] + (tr(" (mit Rängen)") if g["standard"] else "") for g in server if self.darf_in(g, kanal, power, needed)]
            return n, len(n) == len(server)

        rein, alle = gruppen("i_channel_join_power", "i_channel_needed_join_power")
        hoch, hoch_alle = gruppen("i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        und = lambda n: (", ".join(n[:-1]) + " und " + n[-1]) if len(n) > 1 else (n[0] if n else "niemand")
        teile = [tr("Alle dürfen rein") if alle or kanal["standard"] else tr("Nur <b>{rein}</b> dürfen rein", rein=e(und(rein)))]
        extra = [x for x in (tr("mit Passwort") if kanal["passwort"] else "",
                             tr("höchstens {plaetze} Leute", plaetze=kanal['plaetze']) if kanal["plaetze"] is not None else "") if x]
        if extra:
            teile[0] += f" ({', '.join(extra)})"
        reden = tr("niemand darf reden") if recht_wert(kanal, "i_client_needed_talk_power") >= STUMM else tr("alle dürfen reden")
        hoch_text = tr("Dateien hochladen dürfen alle") if hoch_alle else tr("Dateien hochladen dürfen {hoch}", hoch=e(und(hoch)))
        return f"{teile[0]}, {reden}. {hoch_text}."

    def kanal_baum(self, kanaele, kanal, d):
        """Channel-Baum wie im TeamSpeak: Sprechblasen (gelb mit Passwort, rot wenn voll), Leute unter ihrem Channel."""
        kinder = collections.defaultdict(list)
        ids = {k["id"] for k in kanaele}
        for k in kanaele:
            kinder[k["pid"] if k["pid"] in ids else "0"].append(k)
        leute = collections.defaultdict(list)
        for c in d.get("clients") or []:
            if str(c.get("client_type", "0")) == "0":
                leute[str(c.get("cid"))].append(c.get("client_nickname", ""))

        def blase(k):
            voll = k["plaetze"] is not None and len(leute[k["id"]]) >= k["plaetze"]
            art = "b-voll" if voll else ("b-pw" if k["passwort"] else "b-offen")
            return f"<svg class='blase {art}' viewBox='0 0 16 16' aria-hidden=true><use href='#i-blase'/></svg>"

        def zweig(pid, tiefe):
            teile = []
            for k in kinder.get(pid, []):
                stumm = recht_wert(k, "i_client_needed_talk_power") >= STUMM
                zeichen = ((f"<span title=Standard-Channel>{li('home')}</span>" if k["standard"] else "")
                           + (f"<span title=Passwort>{li('schloss')}</span>" if k["passwort"] else "")
                           + (f"<span title='Niemand darf reden'>{li('stumm')}</span>" if stumm else "")
                           + (f"<span class=zahl title=Höchstzahl>{len(leute[k['id']])}/{k['plaetze']}</span>"
                              if k["plaetze"] is not None else ""))
                an = " on" if k is kanal else ""
                teile.append(f"<a class='kz{an} t-{min(tiefe, 30)}' href='/channels?ansicht=rechte&k={k['key']}' "
                             f"data-name='{e(k['name'].lower())}'{' aria-current=page' if an else ''}>{blase(k)}"
                             f"<span class=nm>{e(k['name'])}</span><span class=zeichen>{zeichen}</span></a>")
                teile += [f"<div class='cl{' stumm' if stumm else ''} t-{min(tiefe + 1, 30)}'><span class=ava></span>"
                          f"<span class=nm>{e(n)}</span></div>" for n in leute[k["id"]]]
                teile.append(zweig(k["id"], tiefe + 1))
            return "".join(teile)

        name = (self.bot.gruppen_stand or {}).get("servername") or "TeamSpeak"
        legende = (f"<div class=ts-legende><span><svg class='blase b-offen' viewBox='0 0 16 16'><use href='#i-blase'/></svg>offen</span>"
                   f"<span><svg class='blase b-pw' viewBox='0 0 16 16'><use href='#i-blase'/></svg>Passwort</span>"
                   f"<span><svg class='blase b-voll' viewBox='0 0 16 16'><use href='#i-blase'/></svg>voll</span></div>")
        return (f"<nav class='panel kbaum' aria-label=Channels><input type=search class=baum-suche placeholder='Channel suchen' "
                f"aria-label='Channel suchen'><div class=ts-srv>{li('server')}<span>{e(name)}</span></div>"
                f"<div class=baum-liste>{zweig('0', 0)}</div>{legende}</nav>")

    def kanal_rechte_seite(self, d):
        """Channel-Rechte: links der Baum wie im TeamSpeak, rechts die Einstellungen des gewählten Channels."""
        stand = self.bot.kanal_rechte
        lese = self.bot.lese_job
        if lese:
            return (lade_karte(tr("Rechte werden vom TS-Server gelesen"), lese.get("stand", ""),
                               tr("Eine Abfrage pro Sekunde, damit der TS-Server nicht bremst. Du kannst die Seite verlassen."),
                               zeilen=0)
                    + self.kanal_skelett())
        fehler = (f"<p class=warn-box>{tr('Laden hat nicht geklappt: {fehler}', fehler=e(self.bot.lese_fehler))}</p>"
                  if self.bot.lese_fehler else "")
        if not stand or not self.bot.rechte:
            return (f"{fehler}<section class='panel leer-karte' id=kanalrechte><span class=leer-sym>{li('schild')}</span>"
                    f"<div><h2>{tr('Rechte noch nicht geladen')}</h2>"
                    f"<p>{tr('Der Bot liest einmal alle Rechte vom TS-Server. Sie gelten für Channels und Gruppen, bis du neu lädst.')}</p></div>"
                    f"<div class=knoepfe><form method=post action=/channels>{versteckt(was='lesen')}"
                    f"<button class='btn primary'>{tr('Rechte laden')}</button></form></div>"
                    f"<p class='hint u-m0'>{tr('Dauert etwa eine Minute, die Seite darf zu.')}</p></section>")
        _, server, guest, _ = self.rechte_teile()
        kanaele = stand["kanaele"]
        abfrage = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        wahl = (abfrage.get("k") or [""])[0]
        alle_ansicht = (abfrage.get("ansicht") or [""])[0] == "alle"
        k_param = ""
        kanal = next((k for k in kanaele if k["key"] == wahl), kanaele[0] if kanaele else None)
        jetzt = {c["cid"] for c in d["channels"] if not ist_spacer(c.get("channel_name", ""))}
        anders = len(jetzt ^ {k["id"] for k in kanaele})
        neu = (f"<p class=warn-box>{tr('{n} Channels sind seit dem Laden dazugekommen oder weg. Bitte neu laden.', n=anders)}</p>"
               if anders else "")
        k_param = f"k={kanal['key']}&" if kanal else ""
        tabs = (f"<div class=kopfzeile><span></span><form method=post action=/channels class=neu-laden>{versteckt(was='lesen')}"
                f"<span class=dim>{tr('Rechte geladen um {zeit}', zeit=uhrzeit(stand['zeit']))} · </span>"
                f"<button class=linkknopf>{tr('neu laden')}</button>"
                f"</form></div>")
        if alle_ansicht or not kanal:
            inhalt = self.kanal_uebersicht(server, kanaele)
        else:
            inhalt = f"<div class=raster-kanal>{self.kanal_baum(kanaele, kanal, d)}{self.kanal_form(kanal, server, kanaele)}</div>"
        return (f"<div id=kanalrechte>{fehler}{self.uebertragen_band()}{neu}{tabs}{inhalt}</div>"
                f"{self.spacer_karte(stand.get('spacer') or [])}")

    def kanal_skelett(self):
        """Platzhalter in der Form der Seite, solange die Rechte geladen werden."""
        def sk(w, h, extra=""):
            """w: Breite wie „16px“ oder „42%“, h: Höhe in px, extra: weitere Klassen."""
            breite = f"bw-{w[:-1]}" if w.endswith("%") else f"pw-{w[:-2]}"
            return f"<span class='sk {breite} hpx-{h}{' ' + extra if extra else ''}'></span>"
        baum = "".join(
            (f"<div class='kz t-{t}'>{sk('16px', 13, 'u-rund4 u-flex-none')}{sk(f'{w}%', 10)}</div>" if a == "k"
             else f"<div class='cl t-{t}'>{sk('14px', 14, 'u-rund50 u-flex-none')}{sk(f'{w}%', 9)}</div>")
            for t, a, w in ((0, "k", 42), (0, "k", 55), (1, "c", 38), (1, "k", 50), (2, "c", 30), (0, "k", 36),
                            (1, "c", 32), (0, "k", 64), (1, "c", 28), (0, "k", 40), (0, "k", 56)))
        def reihe(titel, rechts):
            return f"<div class=reihe><div class=txt><b>{titel}</b>{sk('70%', 8, 'u-mt8')}</div>{rechts}</div>"
        chips = "<div class=lchips>" + "".join(sk(f"{w}px", 30, "u-rund8") for w in (74, 82, 70, 110)) + "</div>"
        return (f"<div class=raster-kanal aria-busy=true><nav class='panel kbaum'><div class=ts-srv>{sk('16px', 16)}"
                f"{sk('80px', 11)}</div>{baum}</nav><section class='panel flach'><div class=kanal-kopf>{sk('160px', 18)}"
                f"<div class=satz>{sk('100%', 12)}</div></div><div class=reihen>{reihe(tr('Wer darf rein'), chips)}"
                f"{reihe(tr('Passwort'), sk('96px', 36, 'u-rund8'))}{reihe(tr('Höchstzahl'), sk('104px', 36, 'u-rund8'))}"
                f"{reihe(tr('Reden'), sk('38px', 22, 'u-rund11'))}{reihe(tr('Dateien hochladen'), chips)}</div></section></div>")

    def kanal_form(self, kanal, server, kanaele):
        """Die Einstellungen eines Channels: Satz, Schnellwahl, Reihen. Speichern über die Leiste unten."""
        def reihe(titel, hilfe, ctrl, klasse=""):
            return (f"<div class='reihe{klasse}'><div class=txt><b>{titel}</b><small>{hilfe}</small></div>"
                    f"<div class=ctrl>{ctrl}</div></div>")

        schnell = "".join(f"<button type=button data-schnell='{e(json.dumps(v))}'>{e(t)}</button>"
                          for t, v in [(tr(t), v) for t, v in KANAL_VORLAGEN] + [(tr("Eigene"), {})])
        rein = self.leiter_chips(kanal, server, "rein", "i_channel_join_power", "i_channel_needed_join_power")
        hoch = self.leiter_chips(kanal, server, "hochladen", "i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        hinweis_rein = (tr("Standard-Channel: Hier landet jeder, der auf den Server kommt.") if kanal["standard"] else
                        tr("Wer höher steht, darf mit rein. Die Reihenfolge stellst du unter Gruppen → Rangfolge ein."))
        zeilen = [reihe(tr("Wer darf rein"), hinweis_rein, rein)]
        if not kanal["standard"]:
            if kanal["passwort"]:
                pw = ("<input type=password name=passwort maxlength=100 autocomplete=new-password class=pw-feld "
                      "placeholder='neues Passwort' aria-label='Neues Passwort'>"
                      "<label class='lchip entfernen'><input type=checkbox name=passwort_weg>Entfernen</label>")
                pw_hilfe = tr("Ist gesetzt. Wer es kennt, kommt auch ohne Häkchen rein. Leer lassen, dann bleibt es.")
            else:
                pw = ("<input type=password name=passwort maxlength=100 autocomplete=new-password class=pw-feld "
                      "placeholder='kein Passwort' aria-label='Passwort festlegen'>")
                pw_hilfe = tr("Ohne Passwort. Eintippen legt eins fest.")
            plaetze = "" if kanal["plaetze"] is None else str(kanal["plaetze"])
            zeilen.append(reihe(tr("Passwort"), pw_hilfe, pw))
            zeilen.append(reihe(tr("Höchstzahl"), tr("So viele passen gleichzeitig hinein. ∞ heißt ohne Grenze."),
                                f"<span class=stepper><button type=button data-schritt=-1 aria-label=Weniger>−</button>"
                                f"<input type=text inputmode=numeric name=plaetze value='{plaetze}' placeholder=∞ "
                                f"aria-label=Höchstzahl><button type=button data-schritt=1 aria-label=Mehr>+</button></span>"
                                + versteckt(plaetze_vorher=plaetze)))
        reden = recht_wert(kanal, "i_client_needed_talk_power")
        zeilen.append(reihe(tr("Reden"), tr("Alle im Channel dürfen reden. Aus heißt: niemand, z. B. im AFK-Channel. Wer drin ist, "
                            "sehen immer alle."),
                            f"<label class=schalter><input type=checkbox name=reden{' checked' if reden < STUMM else ''} "
                            f"aria-label='Alle dürfen reden'><span class=spur></span></label>{versteckt(reden_feld='1')}"))
        zeilen.append(reihe(tr("Dateien hochladen"), tr("Höhere dürfen mit. Ansehen darf jeder, der drin ist."),
                            hoch))
        hinweise = []
        if recht_wert(kanal, "i_client_talk_power") > 0:
            hinweise.append(tr("Der Channel selbst gibt allen darin Sprech-Power {kanal} (i_client_talk_power am "
                               "Channel). Damit reden hier alle trotz Grenze. Speichern nimmt das heraus.", kanal=recht_wert(kanal, 'i_client_talk_power')))
        if 0 < reden < STUMM:
            hinweise.append(tr("Gerade dürfen hier nur manche reden (benötigte Sprech-Power {reden}). Speichern "
                               "stellt es auf alle bzw. niemand.", reden=reden))
        if reden >= STUMM:
            laut = [f"{g['name']} ({recht_wert(g, 'i_client_talk_power')})"
                    for g in self.bot.rechte["gruppen"] if recht_wert(g, "i_client_talk_power") >= reden]
            if laut:
                hinweise.append(tr("Trotzdem dürfen hier reden, weil ihre Sprech-Power reicht (benötigt {reden}): "
                                   "{laut}. Die Sprech-Power der Gruppe (i_client_talk_power) muss kleiner als "
                                   "{reden} sein.", reden=reden, laut=', '.join(laut)))
        if recht_wert(kanal, "i_channel_needed_subscribe_power") > 0:
            hinweise.append(tr("Gerade sehen manche nicht, wer hier drin ist. Speichern stellt es auf alle."))
        reihenfolge = [g["key"] for s in self.stufen_von(server, "i_channel_join_power") for g in s]
        if reihenfolge != [g["key"] for s in self.stufen_von(server, "i_ft_file_upload_power") for g in s]:
            hinweise.append(tr("Beim Hochladen stehen die Gruppen in einer anderen Reihenfolge als beim Reinkommen. Unter "
                            "Gruppen → Rangfolge lässt sich das angleichen."))
        warn = "".join(f"<div class=reihe><p class='warn-box u-m0 u-flex1'>{e(h)}</p></div>" for h in hinweise)
        kopf = (f"<div class=kanal-kopf><div class=kanal-titel><h2>{e(kanal['name'])}</h2>"
                f"{'<span class=pill>Standard-Channel</span>' if kanal['standard'] else ''}</div>{self.steuer_hinweis(kanal)}"
                f"<div class=satz>{li('info')}<p data-satz>{self.kanal_satz(kanal, server)}</p></div>"
                f"<div class=vorlagen><span class=dim>Schnellwahl</span><div class=seg data-schnellwahl>{schnell}</div></div></div>")
        return (f"<form method=post action=/channels class='panel flach kanal-form' data-entwurf data-pw={1 if kanal['passwort'] else 0}>"
                f"{versteckt(was='speichern', k=kanal['key'])}{kopf}<div class=reihen>{''.join(zeilen)}{warn}</div></form>")

    def kanal_uebersicht(self, server, kanaele):
        """Alle auf einen Blick: wer darf rein, wer darf hochladen, Reden, Passwort, Höchstzahl. Klick öffnet den Channel."""
        def wer(kanal, power, needed):
            namen = [g["name"] for g in server if self.darf_in(g, kanal, power, needed)]
            return "alle" if len(namen) == len(server) else ", ".join(namen) or "niemand"

        zeilen = "".join(
            f"<tr><td><a href='/channels?ansicht=rechte&k={k['key']}'>{e(k['name'])}</a></td>"
            + "".join(f"<td>{e(wer(k, power, needed))}</td>" for _, _, power, needed, _ in CHANNEL_LEITERN)
            + f"<td>{tr('niemand') if recht_wert(k, 'i_client_needed_talk_power') >= STUMM else tr('alle')}</td>"
            f"<td>{li('schloss') if k['passwort'] else '<span class=dim>–</span>'}</td>"
            f"<td class=zahl>{k['plaetze'] if k['plaetze'] is not None else '∞'}</td></tr>"
            for k in kanaele)
        kopf = "".join(f"<th>{tr(t)}</th>" for t in ["Channel", merken("Rein"), merken("Hochladen"), merken("Reden"), merken("Passwort"), merken("Plätze")])
        return (f"<section class='panel flach'><div class=ph><h2>{tr('Alle Channels')}</h2><span class=count>"
                f"{tr('Klick auf einen Namen zum Bearbeiten')}</span></div><div class=breit-scroll><table class='tabelle matrix'><thead><tr>{kopf}</tr>"
                f"</thead><tbody>{zeilen}</tbody></table></div></section>")
