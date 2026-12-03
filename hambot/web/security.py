"""Security: protected groups (assigned only via the website) and the trap with the bait group."""

import re
import threading
import time

from ..common import event, save_settings
from ..permissions import permission_value, PROTECTION_ONLY_BOT
from .layout import e, li, pill, time_of_day
from .accounts import FAILED_ATTEMPTS, LOCK
from ..i18n import tr, tr_bot

GROUPS_NAME = re.compile(r"[^\x00-\x1f]{1,30}")


class SecurityPages:
    """Part of Website (web/server.py)."""

    def group_locked(self, sgid):
        """
        Why the signed-in account may not give or take this server group on the website, otherwise "". Ranks and the
        bait are assigned only by the bot, protected groups (“Only via this website”) only by the admin account.
        """
        sgid = str(sgid)
        if sgid in self.rank_icons():
            return tr("Only the bot assigns ranks.")
        if sgid == self.bot.bait_sgid():
            return tr("Nobody assigns the bait group here, it is the trap.")
        if self.is_admin():
            return ""
        if sgid in map(str, self.bot.s["security"].get("only_website") or []):
            return tr("Only the admin account may assign this group.")
        if not self.bot.may_assign(sgid):
            return tr("Only the admin account may assign this group: it can change the server.")
        return ""

    def remember_only_website(self, group, value):
        """After saving a group: if it is set to “Only via this website”, it goes into the list."""
        if group["kind"] != "Server" or not value.isdigit():
            return
        items = [str(s) for s in self.bot.s["security"].get("only_website") or [] if str(s) != group["id"]]
        if int(value) >= PROTECTION_ONLY_BOT:
            items.append(group["id"])
        self.bot.s["security"]["only_website"] = sorted(items)
        try:
            save_settings(self.bot.s)
        except OSError:
            pass   # the bot restores the list the next time it loads permissions

    # --- Admin → Security ---

    def failed_attempts(self):
        """[("address" or "account", who, failed attempts, locked until or 0)] of the last 15 minutes, newest first."""
        now = time.time()
        with LOCK:
            snapshot = {k: [t for t in v if now - t < 900] for k, v in FAILED_ATTEMPTS.items()}
        items = []
        for key, times in snapshot.items():
            if not times:
                continue
            is_account = key.startswith(("account:", "confirm:"))
            limit = 10 if is_account else 5
            until = times[-1] + 900 if len(times) >= limit else 0
            items.append(("account" if is_account else "address", key.split(":", 1)[1] if is_account else key,
                          len(times), until, times[-1]))
        items.sort(key=lambda x: -x[4])
        return [x[:4] for x in items]

    def failed_attempts_card(self, fail):
        """Info card on the right: who mistyped in the last 15 minutes, as a short list."""
        lines = "".join(
            f"<div class=line><span class=fico>{li('identity' if kind == 'account' else 'funk')}</span><div><b>{e(who or tr('(empty)'))}</b>"
            f"<small>{tr('Account') if kind == 'account' else tr('Address')} · {tr('1 failed attempt') if n == 1 else tr('{n} failed attempts', n=n)}</small></div><div class=right>"
            f"{pill(tr('locked until {time}', time=time_of_day(until)), 'bad') if until else pill(tr('not locked'), 'warn')}</div></div>"
            for kind, who, n, until in fail[:12])
        content = lines or f"<p class=muted>{tr('Nobody mistyped in the last 15 minutes.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Failed sign-ins')}</h2></div>"
                f"<p class=hint>{tr('5 per address or 10 per account, then a 15 minute pause. Since the last start.')}</p>{content}</section>")

    def protected_card(self, protected, d):
        members = (d or {}).get("members") or {}
        lines = "".join(
            f"<div class=line><span class=fico>{li('plate')}</span><div><b>{e(self.bot.groups.get(s, s))}</b>"
            f"<small>{tr('{n} people', n=len([m for m in members.get(s, []) if m.get('cldbid')]))}</small></div></div>"
            for s in protected)
        blank = f"<p class=muted>{tr('None yet. Worth it for admin groups.')}</p>"
        return (f"<section class=panel><div class=ph><h2>{tr('Protected groups')}</h2></div>"
                f"<p class=hint>{tr('Only the admin account assigns these here on the website, nobody in TeamSpeak.')}</p>"
                f"{lines or blank}<a class=more href='/groups?view=permissions'>{tr('To the permissions')}</a></section>")

    def ip_card(self):
        snapshot = self.bot.permissions
        if not snapshot:
            content = (f"<p class=muted>{tr('The bot only knows after reading the permissions.')}</p>"
                      f"<a class=more href='/groups?view=permissions'>{tr('Load permissions')}</a>")
        else:
            see = [g["name"] for g in snapshot["groups"] if g["kind"] == "Server" and permission_value(g, "b_client_remoteaddress_view")]
            content = (f"<div class=chips>{''.join(f'<span class=chip>{e(n)}</span>' for n in see)}</div>" if see
                      else f"<p class=muted>{tr('Nobody.')}</p>")
            content += f"<p class=hint>{tr('As of {time}. Change under Groups → Permissions.', time=time_of_day(snapshot['time']))}</p>"
        return f"<section class=panel><div class=ph><h2>{tr('Who sees IP addresses')}</h2></div>{content}</section>"

    def bait_before_options(self):
        bot = self.bot
        before = bot.bait_before()
        gone = set(self.rank_icons()) | {bot.bait_sgid(), str(bot.s["security"]["bait"].get("sgid") or "")}
        items = [g for g in (bot.groups_state or {}).get("items") or [] if g.get("type") == "1" and g["sgid"] not in gone]
        return (f"<option value=''{' selected' if not before else ''}>{tr('Leave at the bottom')}</option>"
                + "".join(f"<option value={e(g['sgid'])}{' selected' if g['sgid'] == before else ''}>{e(g.get('name', ''))}</option>"
                          for g in items))

    def save_bait(self, raw):
        def field(name, length):
            return (raw.get(name) or [""])[0].strip()[:length]

        bot = self.bot
        k = bot.s["security"]["bait"]
        if bot.bait_job:
            return tr("The bot is still setting up the trap. Please wait until it is done.")
        active = "active" in raw
        name = field("name", 30)
        if not GROUPS_NAME.fullmatch(name):
            return tr("Please enter a name for the group (at most 30 characters). Nothing changed.")
        others = {sgid: n for sgid, n in bot.groups.items() if sgid != str(k.get("sgid") or "")}
        if any(n.strip().lower() == name.lower() for n in others.values()):
            return tr("A real group is already called “{name}”. Please pick another name. Nothing changed.", name=name)
        if active and bot.q is None:
            return tr("Not connected to the TS server. Nothing changed.")
        war_active, alter_name, old_sgid = k.get("active"), k.get("name"), str(k.get("sgid") or "")
        before = field("before", 10)
        if before and before not in bot.groups:
            return tr("I don't know this group. Nothing changed.")
        k.update(active=active, name=name, reason=field("reason", 40), message=field("message", 200), before=before)
        for old in ("text", "text_assigner", "kick_assigner"):   # from the first version of the trap
            k.pop(old, None)
        if active and (not war_active or name != alter_name or not old_sgid):
            threading.Thread(target=bot.set_up_bait, daemon=True).start()
            text = tr("Arming the trap: group “{name}”. The bot sets it up in the background.", name=name)
        elif not active and war_active and old_sgid:
            k["sgid"] = 0
            threading.Thread(target=bot.remove_bait, args=(old_sgid,), daemon=True).start()
            text = tr("Trap turned off. The bot deletes the bait group.")
        elif active and old_sgid and before:
            threading.Thread(target=bot.sort_bait_new, daemon=True).start()
            text = tr("Trap saved. The bot places the bait group before “{before}”.", before=bot.groups.get(before, before))
        else:
            text = tr("Trap saved.")
        try:
            save_settings(bot.s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text
