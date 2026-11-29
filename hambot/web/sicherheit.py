"""Sicherheit: geschützte Gruppen (nur über die Webseite vergeben) und die Falle mit der Köder-Gruppe."""

import re
import threading
import time

from ..grundlagen import ereignis, save_settings
from ..rechte import recht_wert, SCHUTZ_NUR_BOT
from .aussehen import e, li, pill, uhrzeit
from .konten import FEHLVERSUCHE, SPERRE
from ..sprache import tr, tr_bot

GRUPPEN_NAME = re.compile(r"[^\x00-\x1f]{1,30}")


class SicherheitSeiten:
    """Teil von Webseite (web/server.py)."""

    def gruppe_gesperrt(self, sgid):
        """
        Warum das angemeldete Konto diese Servergruppe auf der Webseite nicht geben oder nehmen darf, sonst "".
        Ränge und den Köder vergibt nur der Bot, geschützte Gruppen („Nur über diese Webseite“) nur das Admin-Konto.
        """
        sgid = str(sgid)
        if sgid in self.rang_icons():
            return tr("Only the bot assigns ranks.")
        if sgid == self.bot.koeder_sgid():
            return tr("Nobody assigns the bait group here, it is the trap.")
        if sgid in map(str, self.bot.s["sicherheit"].get("nur_webseite") or []) and not self.ist_admin():
            return tr("Only the admin account may assign this group.")
        return ""

    def nur_webseite_merken(self, gruppe, wert):
        """Nach dem Speichern einer Gruppe: Steht sie auf „Nur über diese Webseite“, kommt sie in die Liste."""
        if gruppe["art"] != "Server" or not wert.isdigit():
            return
        liste = [str(s) for s in self.bot.s["sicherheit"].get("nur_webseite") or [] if str(s) != gruppe["id"]]
        if int(wert) >= SCHUTZ_NUR_BOT:
            liste.append(gruppe["id"])
        self.bot.s["sicherheit"]["nur_webseite"] = sorted(liste)
        try:
            save_settings(self.bot.s)
        except OSError:
            pass   # beim nächsten Rechte-Laden stellt der Bot die Liste wieder her

    # --- Verwaltung → Sicherheit ---

    def fehlversuche(self):
        """[(„Adresse“ oder „Konto“, wer, Fehlversuche, gesperrt bis oder 0)] der letzten 15 Minuten, neueste zuerst."""
        jetzt = time.time()
        with SPERRE:
            stand = {k: [t for t in v if jetzt - t < 900] for k, v in FEHLVERSUCHE.items()}
        liste = []
        for key, zeiten in stand.items():
            if not zeiten:
                continue
            ist_konto = key.startswith("konto:")
            grenze = 10 if ist_konto else 5
            bis = zeiten[-1] + 900 if len(zeiten) >= grenze else 0
            liste.append(("Konto" if ist_konto else "Adresse", key[6:] if ist_konto else key, len(zeiten), bis, zeiten[-1]))
        liste.sort(key=lambda x: -x[4])
        return [x[:4] for x in liste]

    def fehlversuche_karte(self, fehl):
        """Infokarte rechts: wer sich in den letzten 15 Minuten vertippt hat, als kurze Liste."""
        zeilen = "".join(
            f"<div class=zeile><span class=fico>{li('ausweis' if art == 'Konto' else 'funk')}</span><div><b>{e(wer or '(leer)')}</b>"
            f"<small>{tr(art) if art == 'Konto' else art} · {tr('1 failed attempt') if n == 1 else tr('{n} failed attempts', n=n)}</small></div><div class=rechts>"
            f"{pill(tr('locked until {time}', time=uhrzeit(bis)), 'bad') if bis else pill(tr('not locked'), 'warn')}</div></div>"
            for art, wer, n, bis in fehl[:12])
        inhalt = zeilen or f"<p class=muted>{tr('Nobody mistyped in the last 15 minutes.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Failed sign-ins')}</h2></div>"
                f"<p class=hint>{tr('5 per address or 10 per account, then a 15 minute pause. Since the last start.')}</p>{inhalt}</section>")

    def geschuetzt_karte(self, geschuetzt, d):
        mitglieder = (d or {}).get("mitglieder") or {}
        zeilen = "".join(
            f"<div class=zeile><span class=fico>{li('schild')}</span><div><b>{e(self.bot.gruppen.get(s, s))}</b>"
            f"<small>{tr('{n} people', n=len([m for m in mitglieder.get(s, []) if m.get('cldbid')]))}</small></div></div>"
            for s in geschuetzt)
        leer = f"<p class=muted>{tr('None yet. Worth it for admin groups.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Protected groups')}</h2></div>"
                f"<p class=hint>{tr('Only the admin account assigns these here on the website, nobody in TeamSpeak.')}</p>"
                f"{zeilen or leer}<a class=mehr href='/gruppen?ansicht=rechte'>{tr('To the permissions')}</a></section>")

    def ip_karte(self):
        stand = self.bot.rechte
        if not stand:
            inhalt = (f"<p class=muted>{tr('The bot only knows after reading the permissions.')}</p>"
                      f"<a class=mehr href='/gruppen?ansicht=rechte'>{tr('Load permissions')}</a>")
        else:
            sehen = [g["name"] for g in stand["gruppen"] if g["art"] == "Server" and recht_wert(g, "b_client_remoteaddress_view")]
            inhalt = (f"<div class=chips>{''.join(f'<span class=chip>{e(n)}</span>' for n in sehen)}</div>" if sehen
                      else f"<p class=muted>{tr('Nobody.')}</p>")
            inhalt += f"<p class=hint>{tr('As of {time}. Change under Groups → Permissions.', time=uhrzeit(stand['zeit']))}</p>"
        return f"<section class=panel><div class=ph><h2>{tr('Who sees IP addresses')}</h2></div>{inhalt}</section>"

    def koeder_vor_optionen(self):
        bot = self.bot
        vor = bot.koeder_vor()
        weg = set(self.rang_icons()) | {bot.koeder_sgid(), str(bot.s["sicherheit"]["koeder"].get("sgid") or "")}
        liste = [g for g in (bot.gruppen_stand or {}).get("liste") or [] if g.get("type") == "1" and g["sgid"] not in weg]
        return (f"<option value=''{' selected' if not vor else ''}>{tr('Leave at the bottom')}</option>"
                + "".join(f"<option value={e(g['sgid'])}{' selected' if g['sgid'] == vor else ''}>{e(g.get('name', ''))}</option>"
                          for g in liste))

    def koeder_speichern(self, roh):
        def feld(name, laenge):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        bot = self.bot
        k = bot.s["sicherheit"]["koeder"]
        if bot.koeder_job:
            return tr("The bot is still setting up the trap. Please wait until it is done.")
        aktiv = "aktiv" in roh
        name = feld("name", 30)
        if not GRUPPEN_NAME.fullmatch(name):
            return tr("Please enter a name for the group (at most 30 characters). Nothing changed.")
        andere = {sgid: n for sgid, n in bot.gruppen.items() if sgid != str(k.get("sgid") or "")}
        if any(n.strip().lower() == name.lower() for n in andere.values()):
            return tr("A real group is already called “{name}”. Please pick another name. Nothing changed.", name=name)
        if aktiv and bot.q is None:
            return tr("Not connected to the TS server. Nothing changed.")
        war_aktiv, alter_name, alte_sgid = k.get("aktiv"), k.get("name"), str(k.get("sgid") or "")
        vor = feld("vor", 10)
        if vor and vor not in bot.gruppen:
            return tr("I don't know this group. Nothing changed.")
        k.update(aktiv=aktiv, name=name, grund=feld("grund", 40), nachricht=feld("nachricht", 200), vor=vor)
        for alt in ("text", "text_vergeber", "vergeber_kicken"):   # aus der ersten Version der Falle
            k.pop(alt, None)
        if aktiv and (not war_aktiv or name != alter_name or not alte_sgid):
            threading.Thread(target=bot.koeder_einrichten, daemon=True).start()
            text = tr("Arming the trap: group “{name}”. The bot sets it up in the background.", name=name)
        elif not aktiv and war_aktiv and alte_sgid:
            k["sgid"] = 0
            threading.Thread(target=bot.koeder_entfernen, args=(alte_sgid,), daemon=True).start()
            text = tr("Trap turned off. The bot deletes the bait group.")
        elif aktiv and alte_sgid and vor:
            threading.Thread(target=bot.koeder_neu_sortieren, daemon=True).start()
            text = tr("Trap saved. The bot places the bait group before “{before}”.", before=bot.gruppen.get(vor, vor))
        else:
            text = tr("Trap saved.")
        try:
            save_settings(bot.s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text
