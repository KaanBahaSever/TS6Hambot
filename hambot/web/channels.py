"""Channels page: channel tree and channel permissions."""

import collections
import json
import re
import threading
import time
import urllib.parse

from ..common import event
from ..permissions import (CHANNEL_LADDERS, ALWAYS, CHANNEL_TEMPLATES, compute_ladder, permission_value, SPACER_PERMISSIONS, MUTED,
                      Unsuitable)
from ..query import patient, QueryError
from ..helpers import channel_ref, is_spacer, num
from .accounts import LOCK
from .widgets import page_tabs
from .layout import avatar, CHANNEL_ICONS, duration, e, loading_card, icon, icon_for, li, pill, ts_icon, time_of_day, hidden
from ..i18n import mark, tr, tr_bot


class ChannelPages:
    """Channels page: channel tree and channel permissions. Part of the Website class (web/server.py)."""

    def channels_page(self, d):
        if not d:
            return self.not_connected()
        # No card “Message to everyone”: it wrote into the server chat, and the TS6 client does not show that.
        view = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("view") or [""])[0]
        if not self.is_admin() or view not in ("permissions", "all"):
            view = ""
        tab = page_tabs("/channels", view, [("", "Live"), ("permissions", tr("Permissions")), ("all", tr("All at a glance"))]
                              if self.is_admin() else [])
        if view:
            return tab + self.channel_permissions_page(d)
        return f"{tab}<section class=panel>{self.tree(d)}</section>"

    def tree(self, d):
        bot = self.bot
        channels, clients = d["channels"], d["clients"]
        groups_names = d["groups_names"]
        # Only the bot assigns ranks, so they are not in the menu for giving and taking. Also the bait and, for friend
        # accounts, the groups only the admin account assigns.
        regular = {g["sgid"] for g in d["groups"] if not self.group_locked(g["sgid"])}
        channel_options = "".join(f"<option value={e(c['cid'])}>{e(c.get('channel_name', ''))}</option>" for c in channels
                                   if not is_spacer(c.get("channel_name", "")))
        groups_options = "".join(f"<option value={e(g['sgid'])}>{e(g.get('name', ''))}</option>" for g in d["groups"]
                                   if g["sgid"] in regular)
        music_name = str(bot.s["music_bot"].get("name") or "").lower()

        children = collections.defaultdict(list)
        for c in channels:
            children[c.get("pid", "0")].append(c)
        crowd = collections.defaultdict(list)
        for c in sorted(clients, key=lambda c: c.get("client_nickname", "").lower()):
            crowd[c["cid"]].append(c)

        def person(c):
            name, cldbid = c.get("client_nickname", ""), c.get("client_database_id", "")
            my = [s for s in bot.client_groups(c) if s in groups_names]
            emblem = "".join(icon(self.groups_icon(s, groups_names[s]), title=groups_names[s]) for s in my)
            if music_name and music_name in name.lower():
                image = f"<div class='av img'>{icon('music_bot')}</div>"
            else:
                image = avatar(name)
            status = []
            if c.get("client_away") == "1":
                status.append(f"<span class='tag warn'>{tr('away')}</span>")
            elif c.get("client_output_muted") == "1":
                status.append(f"<span class='tag warn'>{tr('Sound off')}</span>")
            inactive = duration(num(c, "client_idle_time"))
            nested = tr("idle for {idle}", idle=inactive) if inactive else tr("active")
            remove = "".join(
                f"<span class=chip>{icon(self.groups_icon(s, groups_names[s]))}{e(groups_names[s])}"
                f"<form method=post action=/action>{hidden(op='take_group', sgid=s, cldbid=cldbid, name=name)}"
                f"<button class=x title='{tr('Remove from the group')}' aria-label='{tr('Remove from {name}', name=e(groups_names[s]))}'>×</button></form></span>"
                for s in my if s in regular)
            # The menu only has what the signed-in account may do.
            parts = []
            if self.may("crowd"):
                # With “Message” the pressed button decides whether to poke or to write.
                parts.append(f"""<form method=post action=/action>{hidden(op='move', clid=c['clid'], name=name)}<label>{tr('Move to')}</label>
<div class=row><select name=cid>{channel_options}</select><button class="btn primary">{tr('Move')}</button></div></form>
<form method=post action=/action>{hidden(clid=c['clid'], name=name)}<label>{tr('Message')}</label>
<input type=text name=text maxlength=1000 placeholder='Text' aria-label='{tr('Message to {name}', name=e(name))}' class='u-w-full'>
<div class=buttons><button class=btn name=op value=poke title='{tr('Shows up as a pop-up, at most 100 characters')}'>{tr('Poke')}</button>
<button class=btn name=op value=message title='{tr('Private message in the chat')}'>{tr('Write')}</button></div></form>""")
            if self.may("manage"):
                in_groups = (f"<div><span class=lbl2>{tr('In these groups')}</span><div class=chips>{remove}</div></div>"
                              if remove else "")
                parts.append(f"""<form method=post action=/action>{hidden(op='give_group', cldbid=cldbid, name=name)}<label>{tr('Give group')}</label>
<div class=row><select name=sgid>{groups_options}</select><button class="btn primary">{tr('Give')}</button></div></form>
{in_groups}
<form method=post action=/action>{hidden(clid=c['clid'], name=name)}<span class=lbl2>{tr('Kick')}</span>
<div class=buttons><button class='btn danger' name=op value=kick_channel>{tr('From the channel')}</button>
<button class='btn danger' name=op value=kick_server data-question="{tr('Really kick from the server?')}">{tr('From the server')}</button></div></form>""")
            menu = ""
            if parts:
                menu = (f"<details class=menu><summary title='{tr('Actions')}' aria-label='{tr('Actions for {name}', name=e(name))}'>⋮</summary>"
                         f"<div class=pop>{''.join(parts)}</div></details>")
            return (f"<div class=user>{image}<div class=who><b>{e(name)}</b><small>{nested}</small></div>"
                    f"{''.join(status)}<div class=badges>{emblem}</div>{menu}</div>")

        def branch(pid, depth):
            parts = []
            for ch in children.get(pid, []):
                name = ch.get("channel_name", "")
                if is_spacer(name):
                    parts.append("<div class=spacer></div>")
                    continue
                inside = crowd.get(ch["cid"], [])
                ic = ts_icon(ch.get("channel_icon_id")) or icon_for(name, CHANNEL_ICONS, "channels")
                count = f"<span class=n>{len(inside)}</span>" if inside else ""
                blank = "" if inside or children.get(ch["cid"]) else " empty"
                persons = f"<div class=people>{''.join(person(c) for c in inside)}</div>" if inside else ""
                parts.append(f"<div class='branch t-{min(depth, 30)}'><div class='ch{blank}'>{icon(ic)}{e(name)}"
                             f"<span class=id>/{e(ch['cid'])}</span>{count}</div>{persons}</div>")
                parts.append(branch(ch["cid"], depth + 1))
            return "".join(parts)

        hint = ""
        if self.may("crowd") or self.may("manage"):
            hint = "<p class=hint>" + tr("The ⋮ next to a name shows what you can do with that person.") + "</p>"
        return (f"<div class=ph><h2>Channels</h2><span class=count>{tr('{n} online', n=len(clients))}</span></div>"
                f"{hint}<div class=tree>{branch('0', 0)}</div>")

    # --- Channel permissions: who may enter which channel and where uploading is allowed ---

    def read_channel_permissions(self):
        """
        Starts reading the permissions of all groups and all channels in the background. These are many commands, so one
        per second (flood protection), with 30 channels about one minute. Changes nothing.
        """
        if self.bot.q is None:
            return tr("Not connected to the TS server.")
        with LOCK:
            if self.bot.read_job or self.bot.permissions_job:
                return tr("The bot is already busy with permissions. Please wait until it is done.")
            self.bot.read_job = {"snapshot": tr_bot("Groups")}
        threading.Thread(target=self.fetch_channel_permissions, daemon=True).start()
        return (tr("The bot is now reading the permissions of all groups and channels, one request per second. This "
                   "takes about a minute, the page reloads by itself."))

    def fetch_channel_permissions(self):
        """Reads in the background (see read_channel_permissions). The result is under Activity afterwards."""
        previous = self.bot.channel_permissions
        try:
            text = self.fetch_channel_permissions_without_job()
        finally:
            self.bot.read_job = None
        self.bot.read_error = None if self.bot.channel_permissions and self.bot.channel_permissions is not previous else text
        event(text)

    def fetch_channel_permissions_without_job(self):
        previous = self.bot.permissions
        text = self.read_permissions(slow=True)
        if self.bot.permissions is previous:  # did not work, text says why
            return text
        q = self.bot.q
        if q is None:
            return tr("Not connected to the TS server.")
        channels, spacer = [], []
        try:
            list_all = patient(q, "channellist", flags=("-flags", "-limits"))
            for i, c in enumerate(list_all):
                self.bot.read_job = {"snapshot": tr_bot("Channel {n} of {max}", n=i + 1, max=len(list_all))}
                items = patient(q, "channelpermlist", {"cid": c["cid"]}, flags=("-permsid",))
                if is_spacer(c.get("channel_name", "")):
                    spacer.append({"kind": "ChannelItself", "id": c["cid"], "key": "s" + c["cid"], "name": c.get("channel_name", ""),
                                   "permissions": {p["permsid"]: p for p in items if p.get("permsid")}})
                    continue
                # channellist mostly does not send channel_flag_maxclients_unlimited, then -1 (or no value at all) means
                # unlimited
                unlimited = (c.get("channel_flag_maxclients_unlimited") == "1" or c.get("channel_maxclients") in (None, "")
                              or num(c, "channel_maxclients") < 0)
                channels.append({"kind": "ChannelItself", "id": c["cid"], "key": "k" + c["cid"], "pid": c.get("pid", "0"),
                                "name": c.get("channel_name", ""), "default": c.get("channel_flag_default") == "1",
                                "password": c.get("channel_flag_password") == "1",
                                "places": None if unlimited else num(c, "channel_maxclients"),
                                "permissions": {p["permsid"]: p for p in items if p.get("permsid")}})
        except QueryError as err:
            return tr("Could not read the channel permissions: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        self.bot.channel_permissions = {"time": time.time(), "channels": channels, "spacer": spacer}
        return (tr("Loaded permissions of {count} groups, {count2} channels and {count3} spacers.", count=len(self.bot.permissions['groups']), count2=len(channels), count3=len(spacer)))

    def control_hint(self, channel):
        """
        For start, restart and stop channels of a game server: who may start is checked by the bot (game servers page),
        not by TeamSpeak. Everyone must be able to click in, otherwise the bot does not even notice.
        """
        channels = (self.bot.snapshot or {}).get("channels") or []
        for srv in self.bot.s["game_servers"]:
            for key, sentence in (("start_channel_id", mark("Whoever clicks in here starts “{name}”.")),
                              ("restart_channel_id", mark("Whoever clicks in here restarts “{name}”.")),
                              ("stop_channel_id", mark("Whoever clicks in here stops “{name}”."))):
                if channel_ref(channels, srv.get(key)) == channel["id"]:
                    groups = ", ".join(srv.get("allowed_groups") or [])
                    if srv.get("start_all", not groups):
                        who = tr("Everyone may do that right now")
                    else:
                        who = tr("Only these may: {groups}", groups=e(groups)) if groups else tr("Nobody may do that via TeamSpeak right "
                                                                                                     "now")
                    return (f"<p class=hint>{tr(sentence, name=e(srv.get('name') or 'Server'))} {who}, "
                            f"{tr('change it under Game servers.')}</p>")
        return ""

    @staticmethod
    def may_in(g, channel, power, needed):
        """Whether a group may enter a channel or upload there: its power is enough for what the channel needs."""
        return permission_value(g, power) >= permission_value(channel, needed)

    def channel_plan(self, channel, raw):
        """
        Works out from the ticks of a channel which permissions have to change: at the channel itself, but also at the
        groups and other channels, because the levels have to fit across all channels. The ranks always get the values
        of Guest. Returns a list of (group or channel, permission, value or None). If the ticks don't fit, ValueError.
        """
        def field(name):
            return (raw.get(name) or [""])[0].strip()

        _, server, guest, _ = self.permissions_parts()
        ranks = [g for g in self.bot.permissions["groups"] if g["protected"] == "rank"]
        channels = self.bot.channel_permissions["channels"]
        all_items = {x["key"]: x for x in server + ranks + channels}
        wanted = collections.defaultdict(dict)   # key of group or channel -> {permission: value or None}
        targets = [k["key"] for k in channels]
        for key, text, power, needed, at_most in CHANNEL_LADDERS:
            chosen = {x for value in raw.get(key, []) for x in value.split()}
            who = {}
            for g in server:
                who[g["key"]] = {k["key"] for k in channels if k is not channel and self.may_in(g, k, power, needed)}
                # Admins may always, and everyone who joins the server gets into the default channel.
                if g["key"] in chosen or permission_value(g, power) >= ALWAYS or key == "join" and channel["default"]:
                    who[g["key"]].add(channel["key"])
            try:
                levels, need = compute_ladder(who, targets, {g["key"]: permission_value(g, power) for g in server},
                                                {k["key"]: permission_value(k, needed) for k in channels}, at_most)
            except Unsuitable as err:
                a, b = (all_items[k]["name"] for k in err.args[:2])
                only_a, only_b = ((tr("upload in “{name}”", name=all_items[k]["name"]) if key == "upload" else
                                   tr("enter “{name}”", name=all_items[k]["name"])) if k else "" for k in err.args[2:])
                raise ValueError(tr("“{a}” may {only_a}, “{b}” may not. But “{b}” may {only_b}, “{a}” may not. "
                                    "TeamSpeak can't do that: it works with levels, of two groups one has to be "
                                    "allowed everywhere the other one is.", a=a, only_a=only_a, b=b, only_b=only_b)) from None
            for g in server:
                wanted[g["key"]][power] = levels[g["key"]] or None
            for k in channels:
                wanted[k["key"]][needed] = need[k["key"]] or None
            if guest:
                for r in ranks:
                    wanted[r["key"]][power] = levels[guest["key"]] or None

        # Everyone sees who is inside. Everyone may talk, unless the channel is muted (e.g. AFK).
        wanted[channel["key"]]["i_channel_needed_subscribe_power"] = None
        silent = ("talk" not in raw) if "talk_field" in raw else ("silent" in raw)
        wanted[channel["key"]]["i_client_needed_talk_power"] = MUTED if silent else None
        # Talk power at the channel itself applies to everyone inside and overrides the limit, so always remove it.
        wanted[channel["key"]]["i_client_talk_power"] = None
        # password and maximum (the default channel can have neither)
        if not channel["default"]:
            password = (raw.get("password") or [""])[0][:100]
            if "password_gone" in raw and channel["password"]:
                wanted[channel["key"]]["password"] = {"channel_password": ""}
            elif password:
                wanted[channel["key"]]["password"] = {"channel_password": password}
            places = field("places")
            if places != field("places_previous") and (places.isdigit() and int(places) > 0 or not places):
                wanted[channel["key"]]["places"] = ({"channel_maxclients": min(int(places), 1000),
                                                  "channel_flag_maxclients_unlimited": 0} if places
                                                 else {"channel_flag_maxclients_unlimited": 1})

        changes = []
        for k, permissions in wanted.items():
            target = all_items[k]
            for perm, w in permissions.items():
                actual = target["permissions"].get(perm)
                if isinstance(w, dict):
                    changes.append((target, perm, w))
                elif w is None and actual is not None:
                    changes.append((target, perm, None))
                elif w is not None and (actual is None or actual.get("permvalue") != str(w) or actual.get("permnegated") == "1"):
                    changes.append((target, perm, w))
        return changes

    def change_channel(self, raw):
        """Forms of the channel permissions. Admin only. Returns (message, address for afterwards)."""
        op = (raw.get("op") or [""])[0]
        key = (raw.get("k") or [""])[0].strip()[:20]
        back = f"/channels?view=permissions&k={urllib.parse.quote(key)}" if key else "/channels?view=permissions"
        if op == "read":
            return self.read_channel_permissions(), back
        if op not in ("save", "block_spacer", "unlock_spacer"):
            return tr("Unknown action."), back
        if self.bot.q is None:
            return tr("Not connected to the TS server."), back
        if not self.bot.permissions or not self.bot.channel_permissions:
            return tr("Please load the permissions first."), back
        if self.bot.read_job:
            return tr("The bot is still reading the permissions. Please wait until it is done."), back
        if op in ("block_spacer", "unlock_spacer"):
            return self.change_spacer(op == "block_spacer", key), "/channels?view=permissions#spacer"
        channel = next((k for k in self.bot.channel_permissions["channels"] if k["key"] == key), None)
        if channel is None:
            return tr("I don't know this channel. Please reload the permissions."), "/channels?view=permissions"
        try:
            changes = self.channel_plan(channel, raw)
        except ValueError as err:
            return tr("Not saved: {error}", error=err), back
        # When switching to another channel the page saves by itself and goes there afterwards.
        proceed = (raw.get("proceed") or [""])[0].strip()[:20]
        if proceed[1:].isdigit() and proceed[0] == "k":
            back = f"/channels?view=permissions&k={proceed}"
        if not changes:
            return ("" if proceed else tr("Nothing changed.")), back
        self.bot.queue_permissions(changes, channel["name"])
        n = len(changes)
        text = (tr("Channel “{name}” saved (1 change). The bot transfers it to the TS server in the background, you "
                   "can keep going.", name=channel["name"]) if n == 1 else
                tr("Channel “{name}” saved ({n} changes). The bot transfers them to the TS server in the background, "
                   "you can keep going.", name=channel["name"], n=n))
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text, back

    @staticmethod
    def spacer_title(sp):
        """“[cspacer]Public” becomes “Public”, a spacer made only of dashes stays dashes."""
        rest = re.sub(r"^\[[^\]]*spacer[^\]]*\]", "", sp["name"], flags=re.I).strip()
        return rest or tr("Empty spacer /{id}", id=sp['id'])

    @staticmethod
    def spacer_open(sp):
        """What still works at a spacer (texts from SPACER_PERMISSIONS). Empty means: fully locked."""
        return [text for perm, text, value in SPACER_PERMISSIONS if permission_value(sp, perm) < value]

    def change_spacer(self, block, key):
        """Apply the template “Locked” to a spacer (key) or all (“all”), or take it off again."""
        all_items = self.bot.channel_permissions.get("spacer") or []
        targets = all_items if key == "everyone" else [sp for sp in all_items if sp["key"] == key]
        if not targets:
            return tr("I don't know this spacer. Please reload the permissions.")
        changes = []
        for sp in targets:
            for perm, _, value in SPACER_PERMISSIONS:
                if block and permission_value(sp, perm) != value:
                    changes.append((sp, perm, value))
                elif not block and perm in sp["permissions"]:
                    changes.append((sp, perm, None))
        whom = tr("all spacers") if key == "everyone" else tr("Spacer “{name}”", name=self.spacer_title(targets[0]))
        if not changes:
            return tr("{whom}: nothing to change.", whom=whom[0].upper() + whom[1:])
        self.bot.queue_permissions(changes, whom)
        text = (tr("Locked: {whom} ({count} changes). The bot transfers them to the TS server in the background.",
                   whom=whom, count=len(changes)) if block else
                tr("Unlocked: {whom} ({count} changes). The bot transfers them to the TS server in the background.",
                   whom=whom, count=len(changes)))
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    def spacer_card(self, spacer):
        """Overview of the spacers with the template “Locked”: nobody gets in, moves in, edits or deletes."""
        if not spacer:
            return ("<section class=panel id=spacer><div class=ph><h2>Spacer</h2></div><p class='muted u-m0'>"
                    + tr("No spacers found.") + "</p></section>")

        def button(op, key, text, kind="btn small"):
            return (f"<form method=post action=/channels>{hidden(op=op, k=key)}"
                    f"<button class='{kind}'>{text}</button></form>")

        lines = ""
        for sp in spacer:
            is_open = self.spacer_open(sp)
            if not is_open:
                status, action = pill(tr("locked"), "ok"), button("unlock_spacer", sp["key"], tr("Unlock"))
            else:
                status = f"<span class=muted>{tr('open: {what}', what=e(', '.join(tr(x) for x in is_open)))}</span>"
                action = button("block_spacer", sp["key"], tr("Lock"))
            lines += f"<tr><td>{e(self.spacer_title(sp))}</td><td>{status}</td><td>{action}</td></tr>"
        close_all = all(not self.spacer_open(sp) for sp in spacer)
        top = "" if close_all else button("block_spacer", "everyone", tr("Lock all"), "btn primary small")
        return (f"<section class=panel id=spacer><div class=ph><h2>Spacer</h2><span class=count>{len(spacer)}</span>{top}</div>"
                f"<p class=hint>{tr('Locked means: nobody gets in, nobody can delete them. To delete, unlock first.')}</p>"
                f"<div class=wide-scroll><table class='table matrix'><thead><tr><th>Spacer</th><th>{tr('State')}</th><th></th>"
                f"</tr></thead><tbody>{lines}</tbody></table></div></section>")

    # --- Channel permissions: tree like in TeamSpeak on the left, on the right a sentence in plain text, quick pick and
    # entries ---

    @staticmethod
    def levels_from(server, power):
        """
        The groups as a ladder for one permission (join or upload): by their power descending, same power means same
        level. What a channel allows is always such a level and everything above (TeamSpeak only compares numbers).
        That's why the chips only allow that, and there can't be a contradiction.
        """
        levels = collections.OrderedDict()
        for g in sorted(server, key=lambda g: -permission_value(g, power)):
            levels.setdefault(permission_value(g, power), []).append(g)
        return list(levels.values())

    def ladder_chips(self, channel, server, key, power, needed):
        fixed_all = key == "join" and channel["default"]
        chips = []
        for level in self.levels_from(server, power):
            value = permission_value(level[0], power)
            fixed = value >= ALWAYS or fixed_all
            on = fixed or self.may_in(level[0], channel, power, needed)
            names = " · ".join(g["name"] for g in level) + (tr(" + ranks") if any(g["default"] for g in level) else "")
            keyname = " ".join(g["key"] for g in level)
            title = tr("Always allowed") if value >= ALWAYS else (tr("Everyone gets into the default channel") if fixed else "")
            chips.append(f"<label class='lchip{' fixed' if fixed else ''}'{f' title={chr(39)}{title}{chr(39)}' if title else ''}>"
                         f"<input type=checkbox name={key} value='{e(keyname)}' data-name='{e(names)}'"
                         f"{' checked' if on else ''}{' disabled' if fixed else ''}>{li('lock') if fixed else ''}"
                         f"{e(names)}</label>")
        return f"<div class=lchips data-ladder=up data-field={key}>{''.join(chips)}</div>"

    def channel_sentence(self, channel, server):
        """What applies right now, in one sentence (the script rewrites it on change)."""
        def groups(power, needed):
            n = [g["name"] + (tr(" (with ranks)") if g["default"] else "") for g in server if self.may_in(g, channel, power, needed)]
            return n, len(n) == len(server)

        join, all_items = groups("i_channel_join_power", "i_channel_needed_join_power")
        up, up_all = groups("i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        and_text = lambda n: (", ".join(n[:-1]) + tr(" and ") + n[-1]) if len(n) > 1 else (n[0] if n else tr("nobody"))
        parts = [tr("Everyone may join") if all_items or channel["default"] else tr("Only <b>{join}</b> may join", join=e(and_text(join)))]
        extra = [x for x in (tr("with password") if channel["password"] else "",
                             tr("at most {slots} people", slots=channel['places']) if channel["places"] is not None else "") if x]
        if extra:
            parts[0] += f" ({', '.join(extra)})"
        talk = tr("nobody may talk") if permission_value(channel, "i_client_needed_talk_power") >= MUTED else tr("everyone may talk")
        up_text = tr("Everyone may upload files") if up_all else tr("Uploading files: {upload}", upload=e(and_text(up)))
        return f"{parts[0]}, {talk}. {up_text}."

    def channel_tree(self, channels, channel, d):
        """
        Channel tree like in TeamSpeak: speech bubbles (yellow with password, red when full), people below their
        channel.
        """
        children = collections.defaultdict(list)
        ids = {k["id"] for k in channels}
        for k in channels:
            children[k["pid"] if k["pid"] in ids else "0"].append(k)
        crowd = collections.defaultdict(list)
        for c in d.get("clients") or []:
            if str(c.get("client_type", "0")) == "0":
                crowd[str(c.get("cid"))].append(c.get("client_nickname", ""))

        def bubble(k):
            full = k["places"] is not None and len(crowd[k["id"]]) >= k["places"]
            kind = "b-full" if full else ("b-pw" if k["password"] else "b-open")
            return f"<svg class='bubble {kind}' viewBox='0 0 16 16' aria-hidden=true><use href='#i-bubble'/></svg>"

        def branch(pid, depth):
            parts = []
            for k in children.get(pid, []):
                silent = permission_value(k, "i_client_needed_talk_power") >= MUTED
                symbol = ((f"<span title='{tr('Default channel')}'>{li('home')}</span>" if k["default"] else "")
                           + (f"<span title='{tr('Password')}'>{li('lock')}</span>" if k["password"] else "")
                           + (f"<span title='{tr('Nobody may talk')}'>{li('silent')}</span>" if silent else "")
                           + (f"<span class=number title='{tr('Max. people')}'>{len(crowd[k['id']])}/{k['places']}</span>"
                              if k["places"] is not None else ""))
                on = " on" if k is channel else ""
                parts.append(f"<a class='kz{on} t-{min(depth, 30)}' href='/channels?view=permissions&k={k['key']}' "
                             f"data-name='{e(k['name'].lower())}'{' aria-current=page' if on else ''}>{bubble(k)}"
                             f"<span class=nm>{e(k['name'])}</span><span class=symbol>{symbol}</span></a>")
                parts += [f"<div class='cl{' silent' if silent else ''} t-{min(depth + 1, 30)}'><span class=ava></span>"
                          f"<span class=nm>{e(n)}</span></div>" for n in crowd[k["id"]]]
                parts.append(branch(k["id"], depth + 1))
            return "".join(parts)

        name = (self.bot.groups_state or {}).get("servername") or "TeamSpeak"
        legend = (f"<div class=ts-legend><span><svg class='bubble b-open' viewBox='0 0 16 16'><use href='#i-bubble'/></svg>{tr('open')}</span>"
                   f"<span><svg class='bubble b-pw' viewBox='0 0 16 16'><use href='#i-bubble'/></svg>{tr('Password')}</span>"
                   f"<span><svg class='bubble b-full' viewBox='0 0 16 16'><use href='#i-bubble'/></svg>{tr('full')}</span></div>")
        return (f"<nav class='panel kbaum' aria-label=Channels><input type=search class=tree-search placeholder='{tr('Search channels')}' "
                f"aria-label='{tr('Search channels')}'><div class=ts-srv>{li('server')}<span>{e(name)}</span></div>"
                f"<div class=tree-list>{branch('0', 0)}</div>{legend}</nav>")

    def channel_permissions_page(self, d):
        """
        Channel permissions: the tree like in TeamSpeak on the left, the settings of the chosen channel on the right.
        """
        snapshot = self.bot.channel_permissions
        read = self.bot.read_job
        if read:
            return (loading_card(tr("Reading permissions from the TS server"), read.get("snapshot", ""),
                               tr("One request per second so the TS server doesn't slow down. You can leave the page."),
                               lines=0)
                    + self.channel_skeleton())
        error = (f"<p class=warn-box>{tr('Loading failed: {error}', error=e(self.bot.read_error))}</p>"
                  if self.bot.read_error else "")
        if not snapshot or not self.bot.permissions:
            return (f"{error}<section class='panel empty-card' id=channelrights><span class=empty-sym>{li('plate')}</span>"
                    f"<div><h2>{tr('Permissions not loaded yet')}</h2>"
                    f"<p>{tr('The bot reads all permissions from the TS server once. They apply to channels and groups until you reload.')}</p></div>"
                    f"<div class=buttons><form method=post action=/channels>{hidden(op='read')}"
                    f"<button class='btn primary'>{tr('Load permissions')}</button></form></div>"
                    f"<p class='hint u-m0'>{tr('Takes about a minute, you can close the page.')}</p></section>")
        _, server, guest, _ = self.permissions_parts()
        channels = snapshot["channels"]
        query_res = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        choice = (query_res.get("k") or [""])[0]
        all_view = (query_res.get("view") or [""])[0] == "all"
        k_param = ""
        channel = next((k for k in channels if k["key"] == choice), channels[0] if channels else None)
        now = {c["cid"] for c in d["channels"] if not is_spacer(c.get("channel_name", ""))}
        different = len(now ^ {k["id"] for k in channels})
        new = (f"<p class=warn-box>{tr('{n} channels were added or removed since loading. Please reload.', n=different)}</p>"
               if different else "")
        k_param = f"k={channel['key']}&" if channel else ""
        tabs = (f"<div class=header><span></span><form method=post action=/channels class=reload>{hidden(op='read')}"
                f"<span class=dim>{tr('Permissions loaded at {time}', time=time_of_day(snapshot['time']))} · </span>"
                f"<button class=linkknopf>{tr('reload')}</button>"
                f"</form></div>")
        if all_view or not channel:
            content = self.channel_overview(server, channels)
        else:
            content = f"<div class=grid-channel>{self.channel_tree(channels, channel, d)}{self.channel_form(channel, server, channels)}</div>"
        return (f"<div id=channelrights>{error}{self.transfer_band()}{new}{tabs}{content}</div>"
                f"{self.spacer_card(snapshot.get('spacer') or [])}")

    def channel_skeleton(self):
        """Placeholder in the shape of the page while the permissions load."""
        def sk(w, h, extra=""):
            """w: width like “16px” or “42%”, h: height in px, extra: more classes."""
            width = f"bw-{w[:-1]}" if w.endswith("%") else f"pw-{w[:-2]}"
            return f"<span class='sk {width} hpx-{h}{' ' + extra if extra else ''}'></span>"
        tree = "".join(
            (f"<div class='kz t-{t}'>{sk('16px', 13, 'u-rounded4 u-flex-none')}{sk(f'{w}%', 10)}</div>" if a == "k"
             else f"<div class='cl t-{t}'>{sk('14px', 14, 'u-rounded50 u-flex-none')}{sk(f'{w}%', 9)}</div>")
            for t, a, w in ((0, "k", 42), (0, "k", 55), (1, "c", 38), (1, "k", 50), (2, "c", 30), (0, "k", 36),
                            (1, "c", 32), (0, "k", 64), (1, "c", 28), (0, "k", 40), (0, "k", 56)))
        def entry(title, right):
            return f"<div class=entry><div class=txt><b>{title}</b>{sk('70%', 8, 'u-mt8')}</div>{right}</div>"
        chips = "<div class=lchips>" + "".join(sk(f"{w}px", 30, "u-rounded8") for w in (74, 82, 70, 110)) + "</div>"
        return (f"<div class=grid-channel aria-busy=true><nav class='panel kbaum'><div class=ts-srv>{sk('16px', 16)}"
                f"{sk('80px', 11)}</div>{tree}</nav><section class='panel flat'><div class=channel-head>{sk('160px', 18)}"
                f"<div class=sentence>{sk('100%', 12)}</div></div><div class=entries>{entry(tr('Who may join'), chips)}"
                f"{entry(tr('Password'), sk('96px', 36, 'u-rounded8'))}{entry(tr('Max. people'), sk('104px', 36, 'u-rounded8'))}"
                f"{entry(tr('Talk'), sk('38px', 22, 'u-rounded11'))}{entry(tr('Upload files'), chips)}</div></section></div>")

    def channel_form(self, channel, server, channels):
        """The settings of a channel: sentence, quick pick, entries. Saved via the bar at the bottom."""
        def entry(title, note, ctrl, css_class=""):
            return (f"<div class='entry{css_class}'><div class=txt><b>{title}</b><small>{note}</small></div>"
                    f"<div class=ctrl>{ctrl}</div></div>")

        fast = "".join(f"<button type=button data-fast='{e(json.dumps(v))}'>{e(t)}</button>"
                          for t, v in [(tr(t), v) for t, v in CHANNEL_TEMPLATES] + [(tr("Custom"), {})])
        join = self.ladder_chips(channel, server, "join", "i_channel_join_power", "i_channel_needed_join_power")
        up = self.ladder_chips(channel, server, "upload", "i_ft_file_upload_power", "i_ft_needed_file_upload_power")
        hint_join = (tr("Default channel: everyone who comes to the server lands here.") if channel["default"] else
                        tr("Whoever ranks higher may join too. You set the order under Groups → Hierarchy."))
        lines = [entry(tr("Who may join"), hint_join, join)]
        if not channel["default"]:
            if channel["password"]:
                pw = ("<input type=password name=password maxlength=100 autocomplete=new-password class=pw-field "
                      f"placeholder='{tr('new password')}' aria-label='{tr('New password')}'>"
                      f"<label class='lchip remove'><input type=checkbox name=password_gone>{tr('Remove')}</label>")
                pw_help = tr("Is set. Whoever knows it gets in even without a tick. Leave empty to keep it.")
            else:
                pw = ("<input type=password name=password maxlength=100 autocomplete=new-password class=pw-field "
                      f"placeholder='{tr('no password')}' aria-label='{tr('Set password')}'>")
                pw_help = tr("No password. Typing one sets it.")
            places = "" if channel["places"] is None else str(channel["places"])
            lines.append(entry(tr("Password"), pw_help, pw))
            lines.append(entry(tr("Max. people"), tr("This many fit in at the same time. ∞ means no limit."),
                                f"<span class=stepper><button type=button data-step=-1 aria-label='{tr('Less')}'>−</button>"
                                f"<input type=text inputmode=numeric name=places value='{places}' placeholder=∞ "
                                f"aria-label='{tr('Max. people')}'><button type=button data-step=1 aria-label='{tr('More')}'>+</button></span>"
                                + hidden(places_previous=places)))
        talk = permission_value(channel, "i_client_needed_talk_power")
        lines.append(entry(tr("Talk"), tr("Everyone in the channel may talk. Off means: nobody, e.g. in the AFK "
                                            "channel. Everyone can always see who is inside."),
                            f"<label class=toggle_switch><input type=checkbox name=talk{' checked' if talk < MUTED else ''} "
                            f"aria-label='{tr('Everyone may talk')}'><span class=track></span></label>{hidden(talk_field='1')}"))
        lines.append(entry(tr("Upload files"), tr("Higher ones may join too. Anyone inside can browse."),
                            up))
        hints = []
        if permission_value(channel, "i_client_talk_power") > 0:
            hints.append(tr("The channel itself gives everyone inside talk power {channel_power} "
                               "(i_client_talk_power on the channel). So everyone can talk here despite the limit. "
                               "Saving removes it.", channel_power=permission_value(channel, 'i_client_talk_power')))
        if 0 < talk < MUTED:
            hints.append(tr("Right now only some may talk here (needed talk power {talk_power}). Saving sets it "
                               "to everyone or nobody.", talk_power=talk))
        if talk >= MUTED:
            loud = [f"{g['name']} ({permission_value(g, 'i_client_talk_power')})"
                    for g in self.bot.permissions["groups"] if permission_value(g, "i_client_talk_power") >= talk]
            if loud:
                hints.append(tr("Some may still talk here because their talk power is high enough (needed "
                                   "{talk_power}): {loud}. The group's talk power (i_client_talk_power) has to be "
                                   "lower than {talk_power}.", talk_power=talk, loud=', '.join(loud)))
        if permission_value(channel, "i_channel_needed_subscribe_power") > 0:
            hints.append(tr("Right now some can't see who is inside. Saving sets it to everyone."))
        order = [g["key"] for s in self.levels_from(server, "i_channel_join_power") for g in s]
        if order != [g["key"] for s in self.levels_from(server, "i_ft_file_upload_power") for g in s]:
            hints.append(tr("For uploading, the groups are in a different order than for joining. You can align "
                               "this under Groups → Hierarchy."))
        warn = "".join(f"<div class=entry><p class='warn-box u-m0 u-flex1'>{e(h)}</p></div>" for h in hints)
        head = (f"<div class=channel-head><div class=channel-title><h2>{e(channel['name'])}</h2>"
                f"{'<span class=pill>' + tr('Default channel') + '</span>' if channel['default'] else ''}</div>{self.control_hint(channel)}"
                f"<div class=sentence>{li('info')}<p data-sentence>{self.channel_sentence(channel, server)}</p></div>"
                f"<div class=templates><span class=dim>{tr('Quick pick')}</span><div class=seg data-quick_pick>{fast}</div></div></div>")
        return (f"<form method=post action=/channels class='panel flat channel-form' data-draft data-pw={1 if channel['password'] else 0}>"
                f"{hidden(op='save', k=channel['key'])}{head}<div class=entries>{''.join(lines)}{warn}</div></form>")

    def channel_overview(self, server, channels):
        """All at a glance: who may enter, who may upload, talk, password, maximum. A click opens the channel."""
        def who(channel, power, needed):
            names = [g["name"] for g in server if self.may_in(g, channel, power, needed)]
            return tr("everyone") if len(names) == len(server) else ", ".join(names) or tr("nobody")

        lines = "".join(
            f"<tr><td><a href='/channels?view=permissions&k={k['key']}'>{e(k['name'])}</a></td>"
            + "".join(f"<td>{e(who(k, power, needed))}</td>" for _, _, power, needed, _ in CHANNEL_LADDERS)
            + f"<td>{tr('nobody') if permission_value(k, 'i_client_needed_talk_power') >= MUTED else tr('everyone')}</td>"
            f"<td>{li('lock') if k['password'] else '<span class=dim>–</span>'}</td>"
            f"<td class=number>{k['places'] if k['places'] is not None else '∞'}</td></tr>"
            for k in channels)
        head = "".join(f"<th>{tr(t)}</th>" for t in ["Channel", mark("Join"), mark("Upload"), mark("Talk"), mark("Password"), mark("Slots")])
        return (f"<section class='panel flat'><div class=ph><h2>{tr('All channels')}</h2><span class=count>"
                f"{tr('Click a name to edit')}</span></div><div class=wide-scroll><table class='table matrix'><thead><tr>{head}</tr>"
                f"</thead><tbody>{lines}</tbody></table></div></section>")
