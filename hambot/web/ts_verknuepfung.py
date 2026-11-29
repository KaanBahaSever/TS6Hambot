"""
Konto mit der TeamSpeak-Identität verknüpfen und „Passwort vergessen“ per TS-Nachricht.

Verknüpft wird über die eindeutige ID der TS-Identität (client_unique_identifier), nie über den Nicknamen: den kann
jeder ändern. Wer verknüpft, wählt sich unter den Leuten online, bekommt dort einen Code und tippt ihn auf der Seite
ein. Damit ist bewiesen, dass ihm die Identität gehört.

„Passwort vergessen“ schickt einen Einmal-Code (wie reset-password in der Konsole, 15 Minuten, einmal) nur an diese ID
und nur, wenn der Admin es unter Sicherheit erlaubt. Die Seite antwortet immer gleich und gleich schnell, so verrät
sie nicht, welche Konten es gibt oder welche verknüpft sind.
"""

import hashlib
import hmac
import secrets
import threading
import time

from ..grundlagen import ereignis, log, save_settings
from ..query import QueryError
from .aussehen import e
from .konten import einmal_code_erzeugen, SPERRE
from ..sprache import tr, tr_bot

CODE_MINUTEN = 10          # Code zum Verknüpfen
CODE_VERSUCHE = 5
SCHICKEN_HOECHSTENS = 3    # Codes pro 15 Minuten, je Sitzung beim Verknüpfen und je Adresse/Konto beim Vergessen
VERGESSEN = {}             # Adresse oder "konto:name" -> [Zeitpunkte]


def _hash(code):
    return hashlib.sha256(("hambot-ts:" + str(code).strip()).encode()).hexdigest()


class TsVerknuepfung:
    """Teil der Klasse Webseite (web/server.py)."""

    def ts_leute_online(self):
        """[(clid, Nickname, Channel)] der Menschen auf dem Server, für die Auswahl „Das bin ich“."""
        stand = self.bot.stand or {}
        namen = {c["cid"]: c.get("channel_name", "") for c in stand.get("channels") or []}
        return sorted(((c["clid"], c.get("client_nickname", ""), namen.get(c["cid"], ""))
                       for c in stand.get("clients") or [] if self.bot.ist_mensch(c)), key=lambda x: x[1].lower())

    def ts_konto(self, form, daten):
        """Mein Konto: Code schicken, Code prüfen, Verknüpfung trennen. daten ist die Sitzung."""
        was = form.get("was")
        k = self.konto
        if was == "ts_trennen":
            with SPERRE:
                k.pop("ts_uid", None)
                k.pop("ts_name", None)
                save_settings(self.bot.s)
            ereignis(tr_bot("Webseite ({name}): Verknüpfung mit TeamSpeak getrennt.", name=k["name"]))
            return tr("Verknüpfung mit TeamSpeak getrennt.")
        if was == "ts_code":
            jetzt = time.time()
            gesendet = [t for t in daten.get("ts_gesendet", []) if jetzt - t < 900]
            if len(gesendet) >= SCHICKEN_HOECHSTENS:
                return tr("Bitte warte ein paar Minuten, bevor du den nächsten Code anforderst.")
            clid = str(form.get("clid", ""))
            person = next((p for p in self.ts_leute_online() if p[0] == clid), None)
            if person is None or self.bot.q is None:
                return tr("Diese Person ist gerade nicht online. Bitte nochmal wählen.")
            try:
                info = (self.bot.q.cmd("clientinfo", {"clid": clid}) or [{}])[0]
                uid = str(info.get("client_unique_identifier") or "")
                if not uid:
                    return tr("Der TS-Server hat die Identität nicht verraten. Bitte nochmal versuchen.")
                code = f"{secrets.randbelow(10 ** 6):06d}"
                self.bot.q.cmd("sendtextmessage", {"targetmode": 1, "target": clid,
                                                   "msg": tr_bot("Code zum Verknüpfen mit „{name}“: {code}. Warst du das "
                                                                 "nicht? Einfach ignorieren.", name=k["name"], code=code)})
            except (QueryError, OSError, ValueError) as err:
                return tr("Konnte die Nachricht nicht schicken: {fehler}", fehler=err)
            daten["ts_gesendet"] = gesendet + [jetzt]
            daten["ts_link"] = {"uid": uid, "name": person[1], "hash": _hash(code), "bis": jetzt + CODE_MINUTEN * 60,
                                "fehler": 0}
            return tr("Code an „{name}“ geschickt.", name=person[1])
        if was == "ts_verknuepfen":
            link = daten.get("ts_link")
            if not link or link["bis"] < time.time() or link["fehler"] >= CODE_VERSUCHE:
                daten.pop("ts_link", None)
                return tr("Der Code ist abgelaufen. Bitte einen neuen anfordern.")
            if not hmac.compare_digest(link["hash"], _hash(form.get("code", ""))):
                link["fehler"] += 1
                time.sleep(1)
                return tr("Der Code stimmt nicht.")
            daten.pop("ts_link", None)
            with SPERRE:
                k.update(ts_uid=link["uid"], ts_name=link["name"])
                save_settings(self.bot.s)
            ereignis(tr_bot("Webseite ({name}): mit der TeamSpeak-Identität „{ts}“ verknüpft.", name=k["name"], ts=link["name"]))
            return tr("Mit „{name}“ verknüpft.", name=link["name"])
        if was == "ts_abbrechen":
            daten.pop("ts_link", None)
            return ""
        return tr("Unbekannte Aktion.")

    # --- Passwort vergessen (ohne Anmeldung) ---

    def vergessen(self, form):
        """Code per TS-Nachricht anfordern. Antwortet immer gleich, die eigentliche Arbeit läuft im Hintergrund."""
        name = str(form.get("name", "")).strip()[:32]
        ip = self.besucher_ip()
        jetzt = time.time()
        schluessel = (ip, "konto:" + name.lower())
        with SPERRE:
            if len(VERGESSEN) > 2000:
                VERGESSEN.clear()
            zu_oft = False
            for s in schluessel:
                liste = [t for t in VERGESSEN.get(s, []) if jetzt - t < 900]
                zu_oft = zu_oft or len(liste) >= SCHICKEN_HOECHSTENS
                VERGESSEN[s] = liste + [jetzt]
        if name and not zu_oft and self.bot.s["sicherheit"].get("ts_reset", True):
            threading.Thread(target=self.vergessen_schicken, args=(name,), daemon=True).start()
        elif zu_oft:
            log(tr_bot("Webseite: Zu viele Anfragen „Passwort vergessen“ (Adresse {ip}, Konto „{name}“).", ip=ip, name=name))
        return self.antwort(200, self.login_seite(name=name, modus="gesendet"))

    def vergessen_schicken(self, name):
        with SPERRE:
            konto = self.finde_konto(name)
            uid = str((konto or {}).get("ts_uid") or "")
        q = self.bot.q
        if not uid or q is None:
            return
        try:
            clids = [str(x.get("clid")) for x in q.cmd("clientgetids", {"cluid": uid}) or [] if x.get("clid")]
        except (QueryError, OSError, ValueError):
            clids = []   # nicht online
        if not clids:
            return
        code = einmal_code_erzeugen(konto["name"], "vergessen", 15)
        try:
            for clid in clids:
                q.cmd("sendtextmessage", {"targetmode": 1, "target": clid,
                                          "msg": tr_bot("Dein Code für die Webseite: {code}. Gilt 15 Minuten. Warst du "
                                                        "das nicht? Einfach ignorieren.", code=code)})
        except (QueryError, OSError, ValueError) as err:
            log(tr_bot("Webseite: Code für „{name}“ ließ sich nicht schicken: {fehler}", name=konto["name"], fehler=err))
            return
        ereignis(tr_bot("Webseite: Code zum Zurücksetzen per TeamSpeak an „{name}“ geschickt.", name=konto["name"]))


def ts_zeile(konto):
    """Kurzer Text, ob ein Konto verknüpft ist (für Karten)."""
    return " · " + tr("mit TS verknüpft") if konto.get("ts_uid") else ""


def ts_name(konto):
    return e(konto.get("ts_name") or "?")
