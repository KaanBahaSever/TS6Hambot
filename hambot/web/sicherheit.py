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
            return tr("Ränge vergibt nur der Bot.")
        if sgid == self.bot.koeder_sgid():
            return tr("Die Köder-Gruppe vergibt hier niemand, das ist die Falle.")
        if sgid in map(str, self.bot.s["sicherheit"].get("nur_webseite") or []) and not self.ist_admin():
            return tr("Diese Gruppe darf nur das Admin-Konto vergeben.")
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
            f"<small>{tr(art) if art == 'Konto' else art} · {tr('1 Fehlversuch') if n == 1 else tr('{n} Fehlversuche', n=n)}</small></div><div class=rechts>"
            f"{pill(tr('gesperrt bis {zeit}', zeit=uhrzeit(bis)), 'bad') if bis else pill(tr('nicht gesperrt'), 'warn')}</div></div>"
            for art, wer, n, bis in fehl[:12])
        inhalt = zeilen or f"<p class=muted>{tr('In den letzten 15 Minuten hat sich niemand vertippt.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Fehlversuche bei der Anmeldung')}</h2></div>"
                f"<p class=hint>{tr('5 pro Adresse oder 10 pro Konto, dann 15 Minuten Pause. Seit dem letzten Start.')}</p>{inhalt}</section>")

    def geschuetzt_karte(self, geschuetzt, d):
        mitglieder = (d or {}).get("mitglieder") or {}
        zeilen = "".join(
            f"<div class=zeile><span class=fico>{li('schild')}</span><div><b>{e(self.bot.gruppen.get(s, s))}</b>"
            f"<small>{tr('{n} Leute', n=len([m for m in mitglieder.get(s, []) if m.get('cldbid')]))}</small></div></div>"
            for s in geschuetzt)
        leer = f"<p class=muted>{tr('Noch keine. Für Admin-Gruppen lohnt es sich.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Geschützte Gruppen')}</h2></div>"
                f"<p class=hint>{tr('Vergibt nur das Admin-Konto hier auf der Seite, im TeamSpeak niemand.')}</p>"
                f"{zeilen or leer}<a class=mehr href='/gruppen?ansicht=rechte'>{tr('Zu den Rechten')}</a></section>")

    def ip_karte(self):
        stand = self.bot.rechte
        if not stand:
            inhalt = (f"<p class=muted>{tr('Weiß der Bot erst, wenn er die Rechte gelesen hat.')}</p>"
                      f"<a class=mehr href='/gruppen?ansicht=rechte'>{tr('Rechte laden')}</a>")
        else:
            sehen = [g["name"] for g in stand["gruppen"] if g["art"] == "Server" and recht_wert(g, "b_client_remoteaddress_view")]
            inhalt = (f"<div class=chips>{''.join(f'<span class=chip>{e(n)}</span>' for n in sehen)}</div>" if sehen
                      else f"<p class=muted>{tr('Niemand.')}</p>")
            inhalt += f"<p class=hint>{tr('Stand {zeit} Uhr. Ändern unter Gruppen → Rechte.', zeit=uhrzeit(stand['zeit']))}</p>"
        return f"<section class=panel><div class=ph><h2>{tr('Wer sieht IP-Adressen')}</h2></div>{inhalt}</section>"

    def koeder_vor_optionen(self):
        bot = self.bot
        vor = bot.koeder_vor()
        weg = set(self.rang_icons()) | {bot.koeder_sgid(), str(bot.s["sicherheit"]["koeder"].get("sgid") or "")}
        liste = [g for g in (bot.gruppen_stand or {}).get("liste") or [] if g.get("type") == "1" and g["sgid"] not in weg]
        return (f"<option value=''{' selected' if not vor else ''}>{tr('Ganz unten lassen')}</option>"
                + "".join(f"<option value={e(g['sgid'])}{' selected' if g['sgid'] == vor else ''}>{e(g.get('name', ''))}</option>"
                          for g in liste))

    def koeder_speichern(self, roh):
        def feld(name, laenge):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        bot = self.bot
        k = bot.s["sicherheit"]["koeder"]
        if bot.koeder_job:
            return tr("Der Bot richtet die Falle gerade noch ein. Bitte warten, bis das fertig ist.")
        aktiv = "aktiv" in roh
        name = feld("name", 30)
        if not GRUPPEN_NAME.fullmatch(name):
            return tr("Bitte einen Namen für die Gruppe eingeben (höchstens 30 Zeichen). Nichts geändert.")
        andere = {sgid: n for sgid, n in bot.gruppen.items() if sgid != str(k.get("sgid") or "")}
        if any(n.strip().lower() == name.lower() for n in andere.values()):
            return tr("Eine echte Gruppe heißt schon „{name}“. Bitte einen anderen Namen nehmen. Nichts geändert.", name=name)
        if aktiv and bot.q is None:
            return tr("Nicht mit dem TS-Server verbunden. Nichts geändert.")
        war_aktiv, alter_name, alte_sgid = k.get("aktiv"), k.get("name"), str(k.get("sgid") or "")
        vor = feld("vor", 10)
        if vor and vor not in bot.gruppen:
            return tr("Diese Gruppe kenne ich nicht. Nichts geändert.")
        k.update(aktiv=aktiv, name=name, grund=feld("grund", 40), nachricht=feld("nachricht", 200), vor=vor)
        for alt in ("text", "text_vergeber", "vergeber_kicken"):   # aus der ersten Version der Falle
            k.pop(alt, None)
        if aktiv and (not war_aktiv or name != alter_name or not alte_sgid):
            threading.Thread(target=bot.koeder_einrichten, daemon=True).start()
            text = tr("Falle wird scharf gemacht: Gruppe „{name}“. Der Bot richtet sie im Hintergrund ein.", name=name)
        elif not aktiv and war_aktiv and alte_sgid:
            k["sgid"] = 0
            threading.Thread(target=bot.koeder_entfernen, args=(alte_sgid,), daemon=True).start()
            text = tr("Falle ausgeschaltet. Der Bot löscht die Köder-Gruppe.")
        elif aktiv and alte_sgid and vor:
            threading.Thread(target=bot.koeder_neu_sortieren, daemon=True).start()
            text = tr("Falle gespeichert. Der Bot stellt die Köder-Gruppe vor „{vor}“.", vor=bot.gruppen.get(vor, vor))
        else:
            text = tr("Falle gespeichert.")
        try:
            save_settings(bot.s)
        except OSError as err:
            return tr("Gilt jetzt, konnte aber nicht in manage.json gespeichert werden: {err}", err=err)
        ereignis(tr_bot("Webseite ({name}): {inhalt}", name=self.konto["name"], inhalt=text))
        return text
