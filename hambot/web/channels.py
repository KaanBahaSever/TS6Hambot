"""Seite Channels: Channel-Baum und Rechte der Channels."""

import collections
import json
import re
import threading
import time
import urllib.parse

from ..common import ereignis
from ..permissions import (CHANNEL_LEITERN, IMMER, KANAL_VORLAGEN, leiter_rechnen, recht_wert, SPACER_RECHTE, STUMM,
                      Unpassend)
from ..query import geduldig, QueryError
from ..helpers import channel_ref, ist_spacer, num
from .accounts import SPERRE
from .widgets import seitenreiter
from .layout import avatar, CHANNEL_ICONS, dauer, e, lade_karte, icon, icon_fuer, li, pill, ts_icon, uhrzeit, versteckt
from ..i18n import merken, tr, tr_bot


class ChannelSeiten:
    """Seite Channels: Channel-Baum und Rechte der Channels. Teil der Klasse Webseite (web/server.py)."""

    def channels_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        # Keine Karte „Nachricht an alle“: Sie schrieb in den Server-Chat, und den zeigt der TS6-Client nicht an.
        ansicht = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("view") or [""])[0]
        if not self.ist_admin() or ansicht not in ("permissions", "all"):
            ansicht = ""
        reiter = seitenreiter("/channels", ansicht, [("", "Live"), ("permissions", tr("Permissions")), ("all", tr("All at a glance"))]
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
                status.append(f"<span class='tag warn'>{tr('away')}</span>")
            elif c.get("client_output_muted") == "1":
                status.append(f"<span class='tag warn'>{tr('Sound off')}</span>")
            inaktiv = dauer(num(c, "client_idle_time"))
            unter = tr("idle for {idle}", idle=inaktiv) if inaktiv else tr("active")
            entfernen = "".join(
                f"<span class=chip>{icon(self.gruppen_icon(s, gruppen_namen[s]))}{e(gruppen_namen[s])}"
                f"<form method=post action=/action>{versteckt(was='gruppe_nehmen', sgid=s, cldbid=cldbid, name=name)}"
                f"<button class=x title='{tr('Remove from the group')}' aria-label='{tr('Remove from {name}', name=e(gruppen_namen[s]))}'>×</button></form></span>"
                for s in meine if s in regulaer)
            # Im Menü steht nur, was das angemeldete Konto darf.
            teile = []
            if self.darf("leute"):
                # Bei „Nachricht“ entscheidet der gedrückte Knopf, ob angestupst oder geschrieben wird.
                teile.append(f"""<form method=post action=/action>{versteckt(was='verschieben', clid=c['clid'], name=name)}<label>{tr('Move to')}</label>
<div class=row><select name=cid>{channel_optionen}</select><button class="btn primary">{tr('Move')}</button></div></form>
<form method=post action=/action>{versteckt(clid=c['clid'], name=name)}<label>{tr('Message')}</label>
<input type=text name=text maxlength=1000 placeholder='Text' aria-label='{tr('Message to {name}', name=e(name))}' class='u-w-voll'>
<div class=knoepfe><button class=btn name=was value=anstupsen title='{tr('Shows up as a pop-up, at most 100 characters')}'>{tr('Poke')}</button>
<button class=btn name=was value=anschreiben title='{tr('Private message in the chat')}'>{tr('Write')}</button></div></form>""")
            if self.darf("verwalten"):
                in_gruppen = (f"<div><span class=lbl2>{tr('In these groups')}</span><div class=chips>{entfernen}</div></div>"
                              if entfernen else "")
                teile.append(f"""<form method=post action=/action>{versteckt(was='gruppe_geben', cldbid=cldbid, name=name)}<label>{tr('Give group')}</label>
<div class=row><select name=sgid>{gruppen_optionen}</select><button class="btn primary">{tr('Give')}</button></div></form>
{in_gruppen}
<form method=post action=/action>{versteckt(clid=c['clid'], name=name)}<span class=lbl2>{tr('Kick')}</span>
<div class=knoepfe><button class='btn gefahr' name=was value=kick_channel>{tr('From the channel')}</button>
<button class='btn gefahr' name=was value=kick_server data-frage="{tr('Really kick from the server?')}">{tr('From the server')}</button></div></form>""")
            menue = ""
            if teile:
                menue = (f"<details class=menu><summary title='{tr('Actions')}' aria-label='{tr('Actions for {name}', name=e(name))}'>⋮</summary>"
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
            hinweis = "<p class=hint>" + tr("The ⋮ next to a name shows what you can do with that person.") + "</p>"
        return (f"<div class=ph><h2>Channels</h2><span class=count>{tr('{n} online', n=len(clients))}</span></div>"
                f"{hinweis}<div class=tree>{zweig('0', 0)}</div>")

    # --- Channel-Rechte: wer in welchen Channel darf und wo hochgeladen werden darf ---

    def kanal_rechte_lesen(self):
        """
        Startet das Lesen der Rechte aller Gruppen und aller Channels im Hintergrund. Das sind viele Befehle, deshalb
        einer pro Sekunde (Flood-Schutz), bei 30 Channels also etwa eine Minute. Ändert nichts.
        """
        if self.bot.q is None:
            return tr("Not connected to the TS server.")
        with SPERRE:
            if self.bot.lese_job or self.bot.rechte_job:
                return tr("The bot is already busy with permissions. Please wait until it is done.")
            self.bot.lese_job = {"stand": tr_bot("Groups")}
        threading.Thread(target=self.kanal_rechte_holen, daemon=True).start()
        return (tr("The bot is now reading the permissions of all groups and channels, one request per second. This "
                   "takes about a minute, the page reloads by itself."))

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
            return tr("Not connected to the TS server.")
        kanaele, spacer = [], []
        try:
            liste_alle = geduldig(q, "channellist", flags=("-flags", "-limits"))
            for i, c in enumerate(liste_alle):
                self.bot.lese_job = {"stand": tr_bot("Channel {n} of {max}", n=i + 1, max=len(liste_alle))}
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
            return tr("Could not read the channel permissions: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        self.bot.kanal_rechte = {"zeit": time.time(), "kanaele": kanaele, "spacer": spacer}
        return (tr("Loaded permissions of {count} groups, {count2} channels and {count3} spacers.", count=len(self.bot.rechte['gruppen']), count2=len(kanaele), count3=len(spacer)))

    def steuer_hinweis(self, kanal):
        """
        Bei Start-, Neustart- und Stopp-Channels eines Spieleservers: Wer starten darf, prüft der Bot (Seite
        Spieleserver), nicht TeamSpeak. Reinklicken muss jeder können, sonst bekommt der Bot es gar nicht mit.
        """
        channels = (self.bot.stand or {}).get("channels") or []
        for srv in self.bot.s["spieleserver"]:
            for key, satz in (("start_channel_id", merken("Whoever clicks in here starts “{name}”.")),
                              ("neustart_channel_id", merken("Whoever clicks in here restarts “{name}”.")),
                              ("stopp_channel_id", merken("Whoever clicks in here stops “{name}”."))):
                if channel_ref(channels, srv.get(key)) == kanal["id"]:
                    gruppen = ", ".join(srv.get("erlaubte_gruppen") or [])
                    if srv.get("start_alle", not gruppen):
                        wer = tr("Everyone may do that right now")
                    else:
                        wer = tr("Only these may: {groups}", groups=e(gruppen)) if gruppen else tr("Nobody may do that via TeamSpeak right "
                                                                                                     "now")
                    return (f"<p class=hint>{tr(satz, name=e(srv.get('name') or 'Server'))} {wer}, "
                            f"{tr('change it under Game servers.')}</p>")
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
                raise ValueError(tr("“{a}” may {only_a}, “{b}” may not. But “{b}” may {only_b}, “{a}” may not. "
                                    "TeamSpeak can't do that: it works with levels, of two groups one has to be "
                                    "allowed everywhere the other one is.", a=a, only_a=nur_a, b=b, only_b=nur_b)) from None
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
        zurueck = f"/channels?view=permissions&k={urllib.parse.quote(key)}" if key else "/channels?view=permissions"
        if was == "lesen":
            return self.kanal_rechte_lesen(), zurueck
        if was not in ("speichern", "spacer_sperren", "spacer_entsperren"):
            return tr("Unknown action."), zurueck
        if self.bot.q is None:
            return tr("Not connected to the TS server."), zurueck
        if not self.bot.rechte or not self.bot.kanal_rechte:
            return tr("Please load the permissions first."), zurueck
        if self.bot.lese_job:
            return tr("The bot is still reading the permissions. Please wait until it is done."), zurueck
        if was in ("spacer_sperren", "spacer_entsperren"):
            return self.spacer_aendern(was == "spacer_sperren", key), "/channels?view=permissions#spacer"
        kanal = next((k for k in self.bot.kanal_rechte["kanaele"] if k["key"] == key), None)
        if kanal is None:
            return tr("I don't know this channel. Please reload the permissions."), "/channels?view=permissions"
        try:
            aenderungen = self.kanal_plan(kanal, roh)
        except ValueError as err:
            return tr("Not saved: {error}", error=err), zurueck
        # Beim Wechsel auf einen anderen Channel speichert die Seite selbst und geht danach dorthin.
        weiter = (roh.get("weiter") or [""])[0].strip()[:20]
        if weiter[1:].isdigit() and weiter[0] == "k":
            zurueck = f"/channels?view=permissions&k={weiter}"
        if not aenderungen:
            return ("" if weiter else tr("Nothing changed.")), zurueck
        self.bot.rechte_vormerken(aenderungen, kanal["name"])
        n = len(aenderungen)
        text = (tr("Channel “{name}” saved (1 change). The bot transfers it to the TS server in the background, you "
                   "can keep going.", name=kanal["name"]) if n == 1 else
                tr("Channel “{name}” saved ({n} changes). The bot transfers them to the TS server in the background, "
                   "you can keep going.", name=kanal["name"], n=n))
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text, zurueck

    @staticmethod
    def spacer_titel(sp):
        """„[cspacer]Public“ wird zu „Public“, ein Spacer nur aus Strichen bleibt Striche."""
        rest = re.sub(r"^\[[^\]]*spacer[^\]]*\]", "", sp["name"], flags=re.I).strip()
        return rest or tr("Empty spacer /{id}", id=sp['id'])

    @staticmethod
    def spacer_offen(sp):
        """Was an einem Spacer noch geht (Texte aus SPACER_RECHTE). Leer heißt: ganz gesperrt."""
        return [text for perm, text, wert in SPACER_RECHTE if recht_wert(sp, perm) < wert]

    def spacer_aendern(self, sperren, key):
        """Vorlage „Gesperrt“ auf einen Spacer (key) oder alle („alle“) anwenden bzw. wieder herausnehmen."""
        alle = self.bot.kanal_rechte.get("spacer") or []
        ziele = alle if key == "alle" else [sp for sp in alle if sp["key"] == key]
        if not ziele:
            return tr("I don't know this spacer. Please reload the permissions.")
        aenderungen = []
        for sp in ziele:
            for perm, _, wert in SPACER_RECHTE:
                if sperren and recht_wert(sp, perm) != wert:
                    aenderungen.append((sp, perm, wert))
                elif not sperren and perm in sp["rechte"]:
                    aenderungen.append((sp, perm, None))
        wen = tr("all spacers") if key == "alle" else tr("Spacer “{name}”", name=self.spacer_titel(ziele[0]))
        if not aenderungen:
            return tr("{whom}: nothing to change.", whom=wen[0].upper() + wen[1:])
        self.bot.rechte_vormerken(aenderungen, wen)
        text = (tr("Locked: {whom} ({count} changes). The bot transfers them to the TS server in the background.",
                   whom=wen, count=len(aenderungen)) if sperren else
                tr("Unlocked: {whom} ({count} changes). The bot transfers them to the TS server in the background.",
                   whom=wen, count=len(aenderungen)))
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text

    def spacer_karte(self, spacer):
        """Übersicht der Spacer mit Vorlage „Gesperrt“: niemand kommt rein, schiebt hinein, bearbeitet oder löscht."""
        if not spacer:
            return ("<section class=panel id=spacer><div class=ph><h2>Spacer</h2></div><p class='muted u-m0'>"
                    + tr("No spacers found.") + "</p></section>")

        def knopf(was, key, text, art="btn klein"):
            return (f"<form method=post action=/channels>{versteckt(was=was, k=key)}"
                    f"<button class='{art}'>{text}</button></form>")

        zeilen = ""
        for sp in spacer:
            offen = self.spacer_offen(sp)
            if not offen:
                status, aktion = pill(tr("locked"), "ok"), knopf("spacer_entsperren", sp["key"], tr("Unlock"))
            else:
                status = f"<span class=muted>{tr('open: {what}', what=e(', '.join(tr(x) for x in offen)))}</span>"
                aktion = knopf("spacer_sperren", sp["key"], tr("Lock"))
            zeilen += f"<tr><td>{e(self.spacer_titel(sp))}</td><td>{status}</td><td>{aktion}</td></tr>"
        alle_zu = all(not self.spacer_offen(sp) for sp in spacer)
        oben = "" if alle_zu else knopf("spacer_sperren", "alle", tr("Lock all"), "btn primary klein")
        return (f"<section class=panel id=spacer><div class=ph><h2>Spacer</h2><span class=count>{len(spacer)}</span>{oben}</div>"
                f"<p class=hint>{tr('Locked means: nobody gets in, nobody can delete them. To delete, unlock first.')}</p>"
                f"<div class=breit-scroll><table class='tabelle matrix'><thead><tr><th>Spacer</th><th>{tr('State')}</th><th></th>"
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
            namen = " · ".join(g["name"] for g in stufe) + (tr(" + ranks") if any(g["standard"] for g in stufe) else "")
            schluessel = " ".join(g["key"] for g in stufe)
            titel = tr("Always allowed") if wert >= IMMER else (tr("Everyone gets into the default channel") if fest else "")
            chips.append(f"<label class='lchip{' fest' if fest else ''}'{f' title={chr(39)}{titel}{chr(39)}' if titel else ''}>"
                         f"<input type=checkbox name={key} value='{e(schluessel)}' data-name='{e(namen)}'"
                         f"{' checked' if an else ''}{' disabled' if fest else ''}>{li('schloss') if fest else ''}"
                         f"{e(namen)}</label>")
        return f"<div class=lchips data-leiter=hoch data-feld={key}>{''.join(chips)}</div>"

    def kanal_satz(self, kanal, server):
        """Was gerade gilt, in einem Satz (das Skript schreibt ihn beim Ändern neu)."""
        def gruppen(power, needed):
            n = [g["name"] + (tr(" (with ranks)") if g["standard"] else "") for g in server if self.darf_in(g, kanal, power, needed)]
            return n, len(n) == len(server)

        rein, alle = gruppen("i_channel_join_power", "i_channel_needed_join_power")
        hoch, hoch_alle = gruppen("i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        und = lambda n: (", ".join(n[:-1]) + " und " + n[-1]) if len(n) > 1 else (n[0] if n else "niemand")
        teile = [tr("Everyone may join") if alle or kanal["standard"] else tr("Only <b>{join}</b> may join", join=e(und(rein)))]
        extra = [x for x in (tr("with password") if kanal["passwort"] else "",
                             tr("at most {slots} people", slots=kanal['plaetze']) if kanal["plaetze"] is not None else "") if x]
        if extra:
            teile[0] += f" ({', '.join(extra)})"
        reden = tr("nobody may talk") if recht_wert(kanal, "i_client_needed_talk_power") >= STUMM else tr("everyone may talk")
        hoch_text = tr("Everyone may upload files") if hoch_alle else tr("Uploading files: {upload}", upload=e(und(hoch)))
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
                teile.append(f"<a class='kz{an} t-{min(tiefe, 30)}' href='/channels?view=permissions&k={k['key']}' "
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
            return (lade_karte(tr("Reading permissions from the TS server"), lese.get("stand", ""),
                               tr("One request per second so the TS server doesn't slow down. You can leave the page."),
                               zeilen=0)
                    + self.kanal_skelett())
        fehler = (f"<p class=warn-box>{tr('Loading failed: {error}', error=e(self.bot.lese_fehler))}</p>"
                  if self.bot.lese_fehler else "")
        if not stand or not self.bot.rechte:
            return (f"{fehler}<section class='panel leer-karte' id=kanalrechte><span class=leer-sym>{li('schild')}</span>"
                    f"<div><h2>{tr('Permissions not loaded yet')}</h2>"
                    f"<p>{tr('The bot reads all permissions from the TS server once. They apply to channels and groups until you reload.')}</p></div>"
                    f"<div class=knoepfe><form method=post action=/channels>{versteckt(was='lesen')}"
                    f"<button class='btn primary'>{tr('Load permissions')}</button></form></div>"
                    f"<p class='hint u-m0'>{tr('Takes about a minute, you can close the page.')}</p></section>")
        _, server, guest, _ = self.rechte_teile()
        kanaele = stand["kanaele"]
        abfrage = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        wahl = (abfrage.get("k") or [""])[0]
        alle_ansicht = (abfrage.get("view") or [""])[0] == "all"
        k_param = ""
        kanal = next((k for k in kanaele if k["key"] == wahl), kanaele[0] if kanaele else None)
        jetzt = {c["cid"] for c in d["channels"] if not ist_spacer(c.get("channel_name", ""))}
        anders = len(jetzt ^ {k["id"] for k in kanaele})
        neu = (f"<p class=warn-box>{tr('{n} channels were added or removed since loading. Please reload.', n=anders)}</p>"
               if anders else "")
        k_param = f"k={kanal['key']}&" if kanal else ""
        tabs = (f"<div class=kopfzeile><span></span><form method=post action=/channels class=neu-laden>{versteckt(was='lesen')}"
                f"<span class=dim>{tr('Permissions loaded at {time}', time=uhrzeit(stand['zeit']))} · </span>"
                f"<button class=linkknopf>{tr('reload')}</button>"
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
                f"<div class=satz>{sk('100%', 12)}</div></div><div class=reihen>{reihe(tr('Who may join'), chips)}"
                f"{reihe(tr('Password'), sk('96px', 36, 'u-rund8'))}{reihe(tr('Max. people'), sk('104px', 36, 'u-rund8'))}"
                f"{reihe(tr('Talk'), sk('38px', 22, 'u-rund11'))}{reihe(tr('Upload files'), chips)}</div></section></div>")

    def kanal_form(self, kanal, server, kanaele):
        """Die Einstellungen eines Channels: Satz, Schnellwahl, Reihen. Speichern über die Leiste unten."""
        def reihe(titel, hilfe, ctrl, klasse=""):
            return (f"<div class='reihe{klasse}'><div class=txt><b>{titel}</b><small>{hilfe}</small></div>"
                    f"<div class=ctrl>{ctrl}</div></div>")

        schnell = "".join(f"<button type=button data-schnell='{e(json.dumps(v))}'>{e(t)}</button>"
                          for t, v in [(tr(t), v) for t, v in KANAL_VORLAGEN] + [(tr("Custom"), {})])
        rein = self.leiter_chips(kanal, server, "rein", "i_channel_join_power", "i_channel_needed_join_power")
        hoch = self.leiter_chips(kanal, server, "hochladen", "i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        hinweis_rein = (tr("Default channel: everyone who comes to the server lands here.") if kanal["standard"] else
                        tr("Whoever ranks higher may join too. You set the order under Groups → Hierarchy."))
        zeilen = [reihe(tr("Who may join"), hinweis_rein, rein)]
        if not kanal["standard"]:
            if kanal["passwort"]:
                pw = ("<input type=password name=passwort maxlength=100 autocomplete=new-password class=pw-feld "
                      "placeholder='neues Passwort' aria-label='Neues Passwort'>"
                      "<label class='lchip entfernen'><input type=checkbox name=passwort_weg>Entfernen</label>")
                pw_hilfe = tr("Is set. Whoever knows it gets in even without a tick. Leave empty to keep it.")
            else:
                pw = ("<input type=password name=passwort maxlength=100 autocomplete=new-password class=pw-feld "
                      "placeholder='kein Passwort' aria-label='Passwort festlegen'>")
                pw_hilfe = tr("No password. Typing one sets it.")
            plaetze = "" if kanal["plaetze"] is None else str(kanal["plaetze"])
            zeilen.append(reihe(tr("Password"), pw_hilfe, pw))
            zeilen.append(reihe(tr("Max. people"), tr("This many fit in at the same time. ∞ means no limit."),
                                f"<span class=stepper><button type=button data-schritt=-1 aria-label=Weniger>−</button>"
                                f"<input type=text inputmode=numeric name=plaetze value='{plaetze}' placeholder=∞ "
                                f"aria-label=Höchstzahl><button type=button data-schritt=1 aria-label=Mehr>+</button></span>"
                                + versteckt(plaetze_vorher=plaetze)))
        reden = recht_wert(kanal, "i_client_needed_talk_power")
        zeilen.append(reihe(tr("Talk"), tr("Everyone in the channel may talk. Off means: nobody, e.g. in the AFK "
                                            "channel. Everyone can always see who is inside."),
                            f"<label class=schalter><input type=checkbox name=reden{' checked' if reden < STUMM else ''} "
                            f"aria-label='Alle dürfen reden'><span class=spur></span></label>{versteckt(reden_feld='1')}"))
        zeilen.append(reihe(tr("Upload files"), tr("Higher ones may join too. Anyone inside can browse."),
                            hoch))
        hinweise = []
        if recht_wert(kanal, "i_client_talk_power") > 0:
            hinweise.append(tr("The channel itself gives everyone inside talk power {channel_power} "
                               "(i_client_talk_power on the channel). So everyone can talk here despite the limit. "
                               "Saving removes it.", channel_power=recht_wert(kanal, 'i_client_talk_power')))
        if 0 < reden < STUMM:
            hinweise.append(tr("Right now only some may talk here (needed talk power {talk_power}). Saving sets it "
                               "to everyone or nobody.", talk_power=reden))
        if reden >= STUMM:
            laut = [f"{g['name']} ({recht_wert(g, 'i_client_talk_power')})"
                    for g in self.bot.rechte["gruppen"] if recht_wert(g, "i_client_talk_power") >= reden]
            if laut:
                hinweise.append(tr("Some may still talk here because their talk power is high enough (needed "
                                   "{talk_power}): {loud}. The group's talk power (i_client_talk_power) has to be "
                                   "lower than {talk_power}.", talk_power=reden, loud=', '.join(laut)))
        if recht_wert(kanal, "i_channel_needed_subscribe_power") > 0:
            hinweise.append(tr("Right now some can't see who is inside. Saving sets it to everyone."))
        reihenfolge = [g["key"] for s in self.stufen_von(server, "i_channel_join_power") for g in s]
        if reihenfolge != [g["key"] for s in self.stufen_von(server, "i_ft_file_upload_power") for g in s]:
            hinweise.append(tr("For uploading, the groups are in a different order than for joining. You can align "
                               "this under Groups → Hierarchy."))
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
            f"<tr><td><a href='/channels?view=permissions&k={k['key']}'>{e(k['name'])}</a></td>"
            + "".join(f"<td>{e(wer(k, power, needed))}</td>" for _, _, power, needed, _ in CHANNEL_LEITERN)
            + f"<td>{tr('nobody') if recht_wert(k, 'i_client_needed_talk_power') >= STUMM else tr('everyone')}</td>"
            f"<td>{li('schloss') if k['passwort'] else '<span class=dim>–</span>'}</td>"
            f"<td class=zahl>{k['plaetze'] if k['plaetze'] is not None else '∞'}</td></tr>"
            for k in kanaele)
        kopf = "".join(f"<th>{tr(t)}</th>" for t in ["Channel", merken("Join"), merken("Upload"), merken("Talk"), merken("Password"), merken("Slots")])
        return (f"<section class='panel flach'><div class=ph><h2>{tr('All channels')}</h2><span class=count>"
                f"{tr('Click a name to edit')}</span></div><div class=breit-scroll><table class='tabelle matrix'><thead><tr>{kopf}</tr>"
                f"</thead><tbody>{zeilen}</tbody></table></div></section>")
