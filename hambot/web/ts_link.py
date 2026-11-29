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

from ..common import event, log, save_settings
from ..query import QueryError
from .layout import e
from .accounts import generate_one_time_code, LOCK
from ..i18n import tr, tr_bot

CODE_MINUTES = 10          # Code zum Verknüpfen
CODE_ATTEMPTS = 5
SEND_MAX = 3    # Codes pro 15 Minuten, je Sitzung beim Verknüpfen und je Adresse/Konto beim Vergessen
FORGOT = {}             # Adresse oder "konto:name" -> [Zeitpunkte]


def _hash(code):
    return hashlib.sha256(("hambot-ts:" + str(code).strip()).encode()).hexdigest()


class TsLink:
    """Teil der Klasse Webseite (web/server.py)."""

    def ts_people_online(self):
        """[(clid, Nickname, Channel)] der Menschen auf dem Server, für die Auswahl „Das bin ich“."""
        snapshot = self.bot.snapshot or {}
        names = {c["cid"]: c.get("channel_name", "") for c in snapshot.get("channels") or []}
        return sorted(((c["clid"], c.get("client_nickname", ""), names.get(c["cid"], ""))
                       for c in snapshot.get("clients") or [] if self.bot.is_human(c)), key=lambda x: x[1].lower())

    def ts_account(self, form, data):
        """Mein Konto: Code schicken, Code prüfen, Verknüpfung trennen. daten ist die Sitzung."""
        op = form.get("op")
        k = self.account
        if op == "ts_unlink":
            with LOCK:
                k.pop("ts_uid", None)
                k.pop("ts_name", None)
                save_settings(self.bot.s)
            event(tr_bot("Website ({name}): Link with TeamSpeak removed.", name=k["name"]))
            return tr("Link with TeamSpeak removed.")
        if op == "ts_code":
            now = time.time()
            sent = [t for t in data.get("ts_sent", []) if now - t < 900]
            if len(sent) >= SEND_MAX:
                return tr("Please wait a few minutes before you request the next code.")
            clid = str(form.get("clid", ""))
            person = next((p for p in self.ts_people_online() if p[0] == clid), None)
            if person is None or self.bot.q is None:
                return tr("This person is not online right now. Please choose again.")
            try:
                info = (self.bot.q.cmd("clientinfo", {"clid": clid}) or [{}])[0]
                uid = str(info.get("client_unique_identifier") or "")
                if not uid:
                    return tr("The TS server did not reveal the identity. Please try again.")
                code = f"{secrets.randbelow(10 ** 6):06d}"
                self.bot.q.cmd("sendtextmessage", {"targetmode": 1, "target": clid,
                                                   "msg": tr_bot("Code to link with “{name}”: {code}. Wasn't you? "
                                                                 "Just ignore it.", name=k["name"], code=code)})
            except (QueryError, OSError, ValueError) as err:
                return tr("Could not send the message: {error}", error=err)
            data["ts_sent"] = sent + [now]
            data["ts_link"] = {"uid": uid, "name": person[1], "hash": _hash(code), "until": now + CODE_MINUTES * 60,
                                "error": 0}
            return tr("Code sent to “{name}”.", name=person[1])
        if op == "ts_confirm":
            link = data.get("ts_link")
            if not link or link["until"] < time.time() or link["error"] >= CODE_ATTEMPTS:
                data.pop("ts_link", None)
                return tr("The code has expired. Please request a new one.")
            if not hmac.compare_digest(link["hash"], _hash(form.get("code", ""))):
                link["error"] += 1
                time.sleep(1)
                return tr("The code is wrong.")
            data.pop("ts_link", None)
            with LOCK:
                k.update(ts_uid=link["uid"], ts_name=link["name"])
                save_settings(self.bot.s)
            event(tr_bot("Website ({name}): linked with the TeamSpeak identity “{ts}”.", name=k["name"], ts=link["name"]))
            return tr("Linked with “{name}”.", name=link["name"])
        if op == "ts_cancel":
            data.pop("ts_link", None)
            return ""
        return tr("Unknown action.")

    # --- Passwort vergessen (ohne Anmeldung) ---

    def forgot(self, form):
        """Code per TS-Nachricht anfordern. Antwortet immer gleich, die eigentliche Arbeit läuft im Hintergrund."""
        name = str(form.get("name", "")).strip()[:32]
        ip = self.visitors_ip()
        now = time.time()
        keyname = (ip, "konto:" + name.lower())
        with LOCK:
            if len(FORGOT) > 2000:
                FORGOT.clear()
            too_often = False
            for s in keyname:
                items = [t for t in FORGOT.get(s, []) if now - t < 900]
                too_often = too_often or len(items) >= SEND_MAX
                FORGOT[s] = items + [now]
        if name and not too_often and self.bot.s["security"].get("ts_reset", True):
            threading.Thread(target=self.send_forgot, args=(name,), daemon=True).start()
        elif too_often:
            log(tr_bot("Website: Too many “forgot password” requests (address {ip}, account “{name}”).", ip=ip, name=name))
        return self.answer(200, self.login_page(name=name, mode="sent"))

    def send_forgot(self, name):
        with LOCK:
            account = self.find_account(name)
            uid = str((account or {}).get("ts_uid") or "")
        q = self.bot.q
        if not uid or q is None:
            return
        try:
            clids = [str(x.get("clid")) for x in q.cmd("clientgetids", {"cluid": uid}) or [] if x.get("clid")]
        except (QueryError, OSError, ValueError):
            clids = []   # nicht online
        if not clids:
            return
        code = generate_one_time_code(account["name"], "forgot", 15)
        try:
            for clid in clids:
                q.cmd("sendtextmessage", {"targetmode": 1, "target": clid,
                                          "msg": tr_bot("Your code for the website: {code}. Valid for 15 minutes. "
                                                        "Wasn't you? Just ignore it.", code=code)})
        except (QueryError, OSError, ValueError) as err:
            log(tr_bot("Website: The code for “{name}” could not be sent: {error}", name=account["name"], error=err))
            return
        event(tr_bot("Website: Reset code sent via TeamSpeak to “{name}”.", name=account["name"]))


def ts_line(account):
    """Kurzer Text, ob ein Konto verknüpft ist (für Karten)."""
    return " · " + tr("linked with TS") if account.get("ts_uid") else ""


def ts_name(account):
    return e(account.get("ts_name") or "?")
