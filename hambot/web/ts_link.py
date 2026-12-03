"""
Link an account with the TeamSpeak identity and “Forgot password” via TS message.

Linking uses the unique ID of the TS identity (client_unique_identifier), never the nickname: anyone can change that.
Whoever links picks themselves among the people online, gets a code there and types it in on the page. That proves the
identity belongs to them.

“Forgot password” sends a one-time code (like reset-password in the console, 15 minutes, once) only to this ID and only
if the admin allows it under Security. The page always answers the same way and equally fast, so it does not reveal
which accounts exist or which are linked.
"""

import hashlib
import hmac
import secrets
import threading
import time

from ..common import event, log, save_settings
from ..query import QueryError
from .layout import e
from .accounts import address_key, generate_one_time_code, LOCK, printable, reserve_attempt
from ..i18n import tr, tr_bot

CODE_MINUTES = 10          # code for linking
CODE_ATTEMPTS = 5
SEND_MAX = 3    # codes per 15 minutes, per session when linking and per address/account when forgotten
FORGOT = {}             # address or "account:name" -> [points in time]


def _hash(code):
    return hashlib.sha256(("hambot-ts:" + str(code).strip()).encode()).hexdigest()


class TsLink:
    """Part of the Website class (web/server.py)."""

    def ts_people_online(self):
        """[(clid, nickname, channel)] of the humans on the server, for the choice “That's me”."""
        snapshot = self.bot.snapshot or {}
        names = {c["cid"]: c.get("channel_name", "") for c in snapshot.get("channels") or []}
        return sorted(((c["clid"], c.get("client_nickname", ""), names.get(c["cid"], ""))
                       for c in snapshot.get("clients") or [] if self.bot.is_human(c)), key=lambda x: x[1].lower())

    def ts_account(self, form, data):
        """My account: send code, check code, unlink. data is the session."""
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
            # Check and count in one step: parallel guesses can't get past the 5 attempts.
            with LOCK:
                link = data.get("ts_link")
                if not link or link["until"] < time.time() or link["error"] >= CODE_ATTEMPTS:
                    data.pop("ts_link", None)
                    link = None
                elif hmac.compare_digest(link["hash"], _hash(form.get("code", ""))):
                    data.pop("ts_link", None)
                else:
                    link["error"] += 1
                    link = False
            if link is None:
                return tr("The code has expired. Please request a new one.")
            if link is False:
                time.sleep(1)
                return tr("The code is wrong.")
            with LOCK:
                k.update(ts_uid=link["uid"], ts_name=link["name"])
                save_settings(self.bot.s)
            event(tr_bot("Website ({name}): linked with the TeamSpeak identity “{ts}”.", name=k["name"], ts=link["name"]))
            return tr("Linked with “{name}”.", name=link["name"])
        if op == "ts_cancel":
            data.pop("ts_link", None)
            return ""
        return tr("Unknown action.")

    # --- Forgot password (without signing in) ---

    def forgot(self, form):
        """Request a code via TS message. Always answers the same way, the actual work runs in the background."""
        name = str(form.get("name", "")).strip()[:32]
        ip = self.visitors_ip()
        now = time.time()
        # Counted per address and per name. Never emptied all at once (that would lift every lock): reserve_attempt
        # only removes old entries or the ones with the fewest requests.
        too_often = reserve_attempt(FORGOT, {address_key(ip): SEND_MAX, "account:" + name.lower(): SEND_MAX}, now) is not None
        if name and not too_often and self.bot.s["security"].get("ts_reset", True):
            threading.Thread(target=self.send_forgot, args=(name,), daemon=True).start()
        elif too_often:
            # The name comes from the visitor: without control characters, otherwise it could fake lines in the console.
            log(tr_bot("Website: Too many “forgot password” requests (address {ip}, account “{name}”).", ip=ip,
                       name=printable(name, tr_bot("(empty)"))))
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
            clids = []   # not online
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
    """Short text whether an account is linked (for cards)."""
    return " · " + tr("linked with TS") if account.get("ts_uid") else ""


def ts_name(account):
    return e(account.get("ts_name") or "?")
