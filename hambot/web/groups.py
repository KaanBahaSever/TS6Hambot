"""Seite Gruppen: Mitglieder und Rechte der Servergruppen."""

import collections
import json
import re
import threading
import time
import urllib.parse

from ..common import event, log, save_settings
from ..permissions import (
    on_value, OWNER_GROUP, CHANNEL_SWITCH, FILE_LIMITS, guest_missing, is_separator, permission_value, switch_on, PROTECTION_ONLY_BOT,
    SERVER_SWITCH, compute_levels, Unsuitable, ASSIGN_PERMISSIONS, TARGET_PERMISSIONS, TOP_FIXED, check_ranking,
    compute_ranking
)
from ..helpers import icon_value
from ..query import patient, new_groups_id, QueryError
from ..ts_icons import save_icons
from .accounts import LOCK
from .widgets import drawer_link, open_param, tray, page_tabs
from .layout import avatar, e, GROUPS_ICONS, icon, icon_for, loading_card, li, pill, ts_icon, time_of_day, hidden
from ..i18n import tr, tr_bot


ONLINE_TEXT = "<span class='dot good'></span>online"

class GroupsPages:
    """Seite Gruppen: Mitglieder und Rechte der Servergruppen. Teil der Klasse Webseite (web/server.py)."""

    def groups_page(self, d):
        if not d:
            return self.not_connected()
        view = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("view") or [""])[0]
        if not self.is_admin() or view not in ("permissions", "hierarchy"):
            view = ""
        tab = page_tabs("/groups", view, [("", tr("Members")), ("permissions", tr("Permissions")), ("hierarchy", tr("Hierarchy"))]
                              if self.is_admin() else [])
        if view:
            return tab + self.permissions_page()
        return tab + self.members_page(d)

    def members_page(self, d):
        ranks = self.rank_icons()
        default = str((self.bot.groups_state or {}).get("default") or "")
        may = self.may("manage")
        normal, rank_cards, drawers = [], [], []
        online = {c.get("client_database_id") for c in d["clients"]}
        is_open = open_param(self.path)
        for g in d["groups"]:
            sgid = g["sgid"]
            items = [m for m in d["members"].get(sgid, []) if m.get("cldbid")]
            if is_separator(g.get("name", "")) and not items:
                continue  # Trenner aus dem TS-Programm, z. B. „━━━━━“
            locked = self.group_locked(sgid)
            # Ränge und Köder vergibt nur der Bot, geschützte Gruppen nur das Admin-Konto
            manage = may and not locked
            def take(m):
                return (f"<form method=post action=/action>{hidden(op='take_group', sgid=sgid, cldbid=m['cldbid'], name=m.get('client_nickname', ''))}"
                        f"<button class=x title='{tr('Remove from the group')}' aria-label='{tr('Remove {name} from the group', name=e(m.get('client_nickname', '')))}'>"
                        f"{li('x')}</button></form>" if manage else "")
            # Höchstens 5 Leute auf der Karte, sonst 4 und „+ N“. Alle stehen in der Seitenleiste, mit Suche.
            sid = f"sl-g{sgid}"
            show = items if len(items) <= 5 else items[:4]
            chips = "".join(f"<span class=chip>{e(m.get('client_nickname') or m.get('cldbid'))}{take(m)}</span>" for m in show)
            if len(items) > 5:
                chips += drawer_link("/groups", sid, f"+ {len(items) - 4}", "chip more")
            if items:
                lines = "".join(
                    f"<div class=prow data-name='{e(str(m.get('client_nickname') or '').lower())}'>{avatar(m.get('client_nickname') or '?')}"
                    f"<div class=lp-nm><b>{e(m.get('client_nickname') or m.get('cldbid'))}</b><small>"
                    f"{ONLINE_TEXT if m.get('cldbid') in online else 'offline'}</small></div>{take(m)}</div>"
                    for m in sorted(items, key=lambda m: str(m.get('client_nickname') or '').lower()))
                plus_button = (f"<a class='btn u-mr-auto' href='/groups?plus={sgid}#plus'>{li('plus')}{tr('Person')}</a>"
                              if manage and sgid not in ranks else
                              f"<span class='dim u-mr-auto u-as-center u-fs-small'>{tr('Only the bot assigns it')}</span>"
                              if sgid in ranks else "")
                drawers.append(tray(
                    sid, icon(self.groups_icon(sgid, g.get("name", ""))), g.get("name", ""),
                    f"<div class=mg-search><input type=text data-search=gl-{sgid} placeholder='{tr('Search name')}' aria-label='{tr('Search name')}' "
                    f"autocomplete=off></div><div class=mg-list id=gl-{sgid}>{lines}</div>", is_open == sid, action=None,
                    footer=f"{plus_button}<button type=button class='btn quiet' data-drawer-close>{tr('Close')}</button>", close_link="/groups"))
            bait = sgid == self.bot.bait_sgid()
            if sgid in ranks:
                action = f"<span class=pill title='{e(locked)}'>{li('lock')}{tr('Rank')}</span>"
            elif bait:
                action = f"<span class='pill bad' title='{e(locked)}'>{li('target')}{tr('Trap')}</span>"
            elif sgid == default:
                action = f"<span class=pill title='{tr('Everyone without another server group gets it')}'>{tr('Default')}</span>"
            elif locked:
                action = f"<span class=pill title='{e(locked)}'>{li('lock')}{tr('admin only')}</span>" if may else ""
            elif manage:
                plate = (f"<span class=dim title='{tr('Protected: only via this website')}'>{li('plate')}</span>"
                          if sgid in map(str, self.bot.s["security"].get("only_website") or []) else "")
                action = (f"{plate}<a class='ibtn white' href='/groups?plus={sgid}#plus' title='{tr('Give someone the group')}' "
                          f"aria-label='{tr('Give someone “{name}”', name=e(g.get('name', '')))}'>{li('plus')}</a>")
            else:
                action = ""
            if self.is_admin() and sgid not in ranks:
                action += (f"<a class=ibtn href='/groups?more={sgid}#mehr' title='{tr('Group settings')}' "
                           f"aria-label='{tr('Settings of “{name}”', name=e(g.get('name', '')))}'>{li('dots')}</a>")
            if bait:
                content = f"<p class=blank>{tr('Nobody has it. Whoever assigns it in the TS program gets kicked from the server.')}</p>"
            elif sgid == default and not items:
                content = f"<p class=blank>{tr('Everyone without another server group has it.')}</p>"
            else:
                content = f"<div class=chips>{chips}</div>" if chips else f"<p class=blank>{tr('Nobody yet')}</p>"
            number = (drawer_link("/groups", sid, str(len(items)), "cnt klick") if items else "<span class=cnt>0</span>")
            card = (f"<article class='panel gcard{' koeder' if bait else ''}' data-drawer-card={sid}><div class=gkopf>"
                     f"{icon(self.groups_icon(sgid, g.get('name', '')))}<b>{e(g.get('name', ''))}</b>"
                     f"{'' if bait else number}<div class=right>{action}</div></div>{content}</article>")
            (rank_cards if sgid in ranks else normal).append(card)
        legend = ""
        if may:
            legend = (f"<div class=legend><span><span class='ibtn white mini'>{li('plus')}</span>"
                       f"{tr('give someone the group, even when they are offline')}</span>"
                       f"<span>{li('plate')}{tr('protected: admin account only')}</span>"
                       f"<span>{li('lock')}{tr('only the bot assigns it')}</span></div>")
        rank_part = (f"<section class=section><div class=ph><h2>{tr('Ranks')}</h2><span class=count>{li('lock')}"
                     f"{tr('the bot assigns them by hours')}</span></div><div class=groups data-flip>{''.join(rank_cards)}</div></section>"
                     if rank_cards else "")
        permissions = ""
        plus = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("plus") or [""])[0]
        panel = self.plus_panel(d, plus) if plus.isdigit() else ""
        more = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("more") or [""])[0]
        if more.isdigit() and not panel:
            panel = self.more_panel(d, more)
        return f"{legend}<div class=groups data-flip>{''.join(normal)}</div>{rank_part}{permissions}{panel}{''.join(drawers)}"

    # --- „⋮“: Einstellungen einer einzelnen Gruppe (nur Admin) ---

    def more_panel(self, d, sgid):
        """Seitenpanel zum ⋮ einer Gruppe: Icon ändern oder entfernen, Sprung zu ihren Rechten."""
        g = next((g for g in d["groups"] if g["sgid"] == sgid), None)
        if g is None or not self.is_admin() or sgid in self.rank_icons():
            return ""
        name = g.get("name", "")
        bait = sgid == self.bot.bait_sgid()
        now = str(g.get("iconid") or "0")
        has_icon = now not in ("", "0")
        is_known = ts_icon(now)
        if is_known:
            snapshot = tr("The dashboard already shows the icon from TeamSpeak.")
        elif has_icon:
            snapshot = (tr("The group has an icon in TeamSpeak, but the dashboard doesn't know the file yet. Upload the "
                        "same file here and it shows it."))
        else:
            snapshot = tr("The group has no icon yet.")
        gone = (f"<form method=post action=/groups>{hidden(op='icon_gone', sgid=sgid)}"
               f"<button class='btn small danger' data-question='{tr('Remove the icon of “{name}”?', name=e(name))}'>{tr('Remove icon')}</button></form>"
               if has_icon else "")
        icon_part = (f"<section class=more-part><h3>{li('image')}Icon</h3>"
                     f"<div class=icon-now>{icon(self.groups_icon(sgid, name))}<p>{snapshot}</p></div>"
                     f"<form method=post action=/icons enctype=multipart/form-data class=upload>"
                     f"<input type=hidden name=group value={sgid}>"
                     f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' required aria-label='{tr('Icon file')}'>"
                     f"<button class='btn primary small'>{tr('Upload')}</button></form>"
                     f"<p class=hint>{tr('PNG, JPG or GIF, at most 8 KB. Upload the same file in the TS program too, otherwise it is missing there.')}</p>"
                     f"{gone}</section>")
        state_r = self.bot.permissions
        if bait:
            permissions = f"<p class=hint>{tr('The bot sets the bait group’s permissions itself (Admin → Security).')}</p>"
        elif self.bot.read_job:
            permissions = f"<p class=hint>{tr('The permissions are loading, you can open them here in a moment.')}</p>"
        elif state_r:
            permissions = (f"<a class='btn small' href='/groups?view=permissions&g=s{sgid}'>{tr('Open permissions of “{name}”', name=e(name))}"
                      f"{li('right')}</a>")
        else:
            permissions = (f"<p class=hint>{tr('For this the bot first reads the permissions of all groups (about half a minute).')}</p>"
                      f"<form method=post action=/groups>{hidden(op='read_permissions')}"
                      f"<button class='btn small'>{tr('Load permissions')}</button></form>")
        permissions_part = f"<section class=more-part><h3>{li('plate')}{tr('Permissions')}</h3>{permissions}</section>"
        kind = pill(tr("Bait"), "bad") if bait else pill(tr("Default")) if sgid == str(
            (self.bot.groups_state or {}).get("default") or "") else ""
        return (f"<a class='scrim opened' href=/groups aria-label='{tr('Close')}'></a>"
                f"<aside class='side_panel opened' id=more aria-labelledby=more-title>"
                f"<div class=panel-head><div class=top>{pill(e(name), 'accent')}{kind}"
                f"<a class=ibtn href=/groups aria-label='{tr('Close')}'>{li('x')}</a></div>"
                f"<h2 id=more-title>{tr('Group “{name}”', name=e(name))}</h2><p>{tr('Settings for this one group only.')}</p></div>"
                f"<div class='panel-list more-list'>{icon_part}{permissions_part}</div></aside>")

    def set_group_icon(self, sgid, files):
        """Icon für genau eine Servergruppe (⋮ → Icon). Nur für den Admin, Ränge ausgenommen."""
        bot = self.bot
        if sgid not in bot.groups or sgid in self.rank_icons():
            return tr("I don't know this group.")
        if bot.q is None:
            return tr("Not connected to the TS server.")
        new, broken = save_icons(files[:1])
        if not new:
            return tr("Not an image or too large (at most 8 KB): {broken}.", broken=', '.join(broken)) if broken else tr("No file selected.")
        _, icon_id = new[0]
        name = bot.groups.get(sgid, sgid)
        items = (bot.groups_state or {}).get("items") or []
        now = next((str(x.get("iconid") or "0") for x in items if x.get("sgid") == sgid), "0")
        if now.lstrip("-").isdigit() and int(now) & 0xFFFFFFFF == icon_id:
            return tr("Fits: this is already the icon of “{name}” in TeamSpeak. The dashboard shows it from now on.", name=name)
        value = icon_value(icon_id)
        try:
            bot.q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": "i_icon_id", "permvalue": value,
                                             "permnegated": 0, "permskip": 0})
        except QueryError as err:
            return tr("That didn't work: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        self.remember_icon(sgid, str(value))
        event(tr_bot("Website ({name}): New icon for the group “{name2}”.", name=self.account['name'], name2=name))
        return (tr("“{name}” has this icon now. It shows in the TS program as soon as the same file is uploaded "
                   "there too.", name=name))

    def remove_icon(self, sgid):
        bot = self.bot
        if sgid not in bot.groups or sgid in self.rank_icons():
            return tr("I don't know this group.")
        try:
            bot.q.cmd("servergroupdelperm", {"sgid": sgid, "permsid": "i_icon_id"})
        except QueryError as err:
            return tr("That didn't work: {error}", error=err)
        except (OSError, ValueError, AttributeError) as err:
            return tr("TS server not reachable: {error}", error=err)
        self.remember_icon(sgid, "0")
        event(tr_bot("Website ({name}): Icon of the group “{sgid}” removed.", name=self.account['name'], sgid=bot.groups.get(sgid, sgid)))
        return tr("Icon of “{sgid}” removed.", sgid=bot.groups.get(sgid, sgid))

    def remember_icon(self, sgid, value):
        """Gleich richtig anzeigen, nicht erst, wenn der Bot die Gruppen das nächste Mal holt."""
        for x in (self.bot.groups_state or {}).get("items") or []:
            if x.get("sgid") == sgid:
                x["iconid"] = value
        for x in (self.bot.permissions or {}).get("groups") or []:
            if x["kind"] == "Server" and x["id"] == sgid:
                x["iconid"] = value
                if value == "0":
                    x["permissions"].pop("i_icon_id", None)
                else:
                    x["permissions"]["i_icon_id"] = {"permsid": "i_icon_id", "permvalue": value}

    # --- „+“: jemandem eine Gruppe geben, auch offline ---

    def known_current(self):
        """
        Alle, die schon einmal auf dem Server waren (clientdblist). Der Bot holt die Liste nur, wenn jemand das „+“
        öffnet und sie älter als 10 Minuten ist, im Hintergrund und mit Pausen gegen den Flood-Schutz.
        Gibt die Liste zurück oder None, solange sie noch geladen wird.
        """
        bot = self.bot
        snapshot = bot.known
        fresh = snapshot and time.time() - snapshot["time"] < 600
        if not fresh and bot.q is not None:
            with LOCK:
                if not bot.known_job:
                    bot.known_job = True
                    threading.Thread(target=self.fetch_known, daemon=True).start()
        return snapshot["items"] if snapshot else None

    def fetch_known(self):
        bot = self.bot
        items = []
        try:
            q = bot.q
            start = 0
            while q is not None and start < 3000:
                try:
                    part = patient(q, "clientdblist", {"start": start, "duration": 200})
                except QueryError as err:
                    if getattr(err, "code", None) == 1281 or "empty" in str(err).lower():
                        break   # keine weiteren Einträge
                    raise
                items += part
                if len(part) < 200:
                    break
                start += 200
            bot.known = {"time": time.time(), "error": "",
                            "items": [{"cldbid": str(x.get("cldbid", "")), "name": x.get("client_nickname", ""),
                                       "last_seen": int(x.get("client_lastconnected") or 0)}
                                      for x in items if x.get("cldbid") and x.get("client_nickname")]}
        except (QueryError, OSError, ValueError) as err:
            log(tr_bot("Website: Listing all known people failed: {error}", error=err))
            bot.known = {"time": time.time(), "error": str(err), "items": (bot.known or {}).get("items") or []}
        finally:
            bot.known_job = False

    def plus_panel(self, d, sgid):
        """Das Seitenpanel zum „+“ einer Gruppe: alle bekannten Leute, Online oben, dann zuletzt Verbundene."""
        g = next((g for g in d["groups"] if g["sgid"] == sgid), None)
        if g is None or not self.may("manage") or self.group_locked(sgid):
            return ""
        values = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        such = re.sub(r"[\x00-\x1f]", "", (values.get("q") or [""])[0])[:30].strip()
        filt = (values.get("f") or [""])[0]
        inside = {str(m.get("cldbid")) for m in d["members"].get(sgid, []) if m.get("cldbid")}
        name = g.get("name", "")
        paths = {c["cid"]: c.get("channel_name", "") for c in d["channels"]}
        online = {}
        for c in d["clients"]:
            if c.get("client_database_id"):   # auch Bots, z. B. der Musikbot
                online[str(c["client_database_id"])] = paths.get(c["cid"], "")
        items = self.known_current()
        snapshot = self.bot.known or {}
        if items is None:
            content = loading_card(tr("Loading list"), "", tr("The bot fetches everyone who has ever been on the "
                                                                 "server. This takes a few seconds."), lines=6, seconds=2)
        else:
            crowd = {p["cldbid"]: p for p in items}
            # Falls clientdblist nicht alles liefert: wen der Bot von den Online-Zeiten kennt, kommt dazu.
            for k, p in (self.bot.data.get("times") or {}).items():
                if str(k) not in crowd and p.get("name"):
                    crowd[str(k)] = {"cldbid": str(k), "name": p["name"], "last_seen": int(p.get("last_seen") or 0)}
            for c in d["clients"]:   # wer gerade da ist, aber (noch) nicht in der Liste steht
                k = str(c.get("client_database_id") or "")
                if k and k not in crowd:
                    crowd[k] = {"cldbid": k, "name": c.get("client_nickname", ""), "last_seen": int(time.time())}
            all_items = sorted(crowd.values(), key=lambda p: (p["cldbid"] not in online, -p["last_seen"], p["name"].lower()))
            if such:
                all_items = [p for p in all_items if such.lower() in p["name"].lower()]
            if filt == "on":
                all_items = [p for p in all_items if p["cldbid"] in online]
            elif filt == "off":
                all_items = [p for p in all_items if p["cldbid"] not in online]
            lines, section = [], ""
            for p in all_items[:200]:
                present = p["cldbid"] in online
                if ("Online" if present else "Offline") != section:
                    section = "Online" if present else "Offline"
                    lines.append(f"<div class=separator>{section}</div>")
                where = (f"{ONLINE_TEXT} · {e(online[p['cldbid']])}" if present
                      else tr("last seen: {last_seen}", last_seen=e(self.when(p['last_seen']))))
                if p["cldbid"] in inside:
                    button = f"<span class=pill>{li('tick')}{tr('already in')}</span>"
                else:
                    button = (f"<form method=post action=/action>{hidden(op='give_group', sgid=sgid, cldbid=p['cldbid'], name=p['name'])}"
                             f"<button class='btn small'>{li('plus')}{tr('Give')}</button></form>")
                lines.append(f"<div class='prow{' drin' if p['cldbid'] in inside else ''}' data-name='{e(p['name'].lower())}'>"
                              f"{avatar(p['name'])}<div><b>{e(p['name'])}</b><small>{where}</small></div><div class=right>{button}</div></div>")
            if len(all_items) > 200:
                lines.append(f"<p class=hint>{tr('{n} more. Search for the name to find them.', n=len(all_items) - 200)}</p>")
            error = (f"<p class=warn-box>{tr('The list may be incomplete: {error}', error=e(snapshot.get('error')))}</p>"
                      if snapshot.get("error") else "")
            nothing = tr("Nobody found for “{name}”.", name=e(such)) if such else tr("Nobody found.")
            content = error + ("".join(lines) if lines else f"<p class=nothing>{nothing}</p>")

        time_text = tr(" List from {time}.", time=time_of_day(snapshot['time'])) if snapshot.get("time") else ""

        def filter_link(value, text):
            target = urllib.parse.urlencode({k: v for k, v in (("plus", sgid), ("q", such), ("f", value)) if v})
            return f"<a href='/groups?{target}#plus'{' aria-current=true' if filt == value else ''}>{text}</a>"
        return (f"<a class='scrim opened' href=/groups aria-label='{tr('Close list')}'></a>"
                f"<aside class='side_panel opened' id=plus aria-labelledby=plus-title>"
                f"<div class=panel-head><div class=top>{pill(e(name), 'accent')}{pill(tr('{n} inside', n=len(inside)))}"
                f"<a class=ibtn href=/groups aria-label='{tr('Close')}'>{li('x')}</a></div>"
                f"<h2 id=plus-title>{tr('Who should be in “{name}”?', name=e(name))}</h2>"
                f"<p>{tr('Everyone who has ever been on the server. Whoever is here right now is on top.')}</p>"
                f"<form method=get action=/groups class=search>{li('search')}<input type=hidden name=plus value={sgid}>"
                f"<input type=search name=q value='{e(such)}' placeholder='{tr('Search name')}' aria-label='{tr('Search name')}' "
                f"autocomplete=off data-search=plus-list maxlength=30>{hidden(f=filt) if filt else ''}</form>"
                f"<nav class=seg aria-label=Filter>{filter_link('', tr('All'))}{filter_link('on', 'Online')}"
                f"{filter_link('off', 'Offline')}</nav></div>"
                f"<div class=panel-list id=plus-list>{content}</div>"
                f"<div class=panel-footer>{tr('Offline people get the group right away and see it next time they connect.')}"
                f"{time_text}</div></aside>")

    @staticmethod
    def when(moment):
        """„heute 14:02“, „gestern 21:47“, sonst das Datum."""
        if not moment:
            return tr("unknown")
        tag = time.localtime(moment)
        today = time.localtime()
        days = (time.mktime(today[:3] + (0, 0, 0, 0, 0, -1)) - time.mktime(tag[:3] + (0, 0, 0, 0, 0, -1))) // 86400
        if days == 0:
            return tr("today {time}", time=time_of_day(moment))
        if days == 1:
            return tr("yesterday {time}", time=time_of_day(moment))
        return time.strftime(tr("%Y-%m-%d"), tag)

    # --- Rechte wie bei Discord ---

    def read_permissions(self, slow=False):
        """
        Liest die Rechte aller Server- und Channelgruppen aus. Nur auf Knopfdruck, weil das viele Befehle
        hintereinander sind (Flood-Schutz). langsam: eine Sekunde Pause vor jedem Befehl (siehe geduldig). Ändert nichts.
        """
        q = self.bot.q
        if q is None:
            return tr("Not connected to the TS server.")
        cmd = (lambda command, values=None, flags=(): patient(q, command, values, flags)) if slow else q.cmd
        groups = []
        ranks = self.rank_icons()
        owner = str(self.bot.s["rooms"].get("owner_cgid") or "")
        try:
            info = (cmd("serverinfo") or [{}])[0]
            kinds = (("Server", "servergrouplist", "servergrouppermlist", "sgid", "virtualserver_default_server_group"),
                     ("Channel", "channelgrouplist", "channelgrouppermlist", "cgid", "virtualserver_default_channel_group"))
            # Erst beide Listen, dann weiß die Seite, wie viele es sind („3 von 18“). 0 sind Vorlagen, 2 Query-Gruppen.
            all_groups = [(kind, permissions_cmd, keyname, default, g) for kind, list_cmd, permissions_cmd, keyname, default
                            in kinds for g in cmd(list_cmd) if g.get("type") == "1"]
            for i, (kind, permissions_cmd, keyname, default, g) in enumerate(all_groups):
                gid = g[keyname]
                if self.bot.read_job is not None:
                    self.bot.read_job["snapshot"] = tr_bot("Group “{name}”, {n} of {max}", name=g.get("name", ""), n=i + 1,
                                                        max=len(all_groups))
                items = cmd(permissions_cmd, {keyname: gid}, flags=("-permsid",))
                # Rang-Gruppen und Raum-Besitzer verwaltet der Bot selbst, die sind hier nicht änderbar.
                # Trenner (Name ohne Buchstaben und Ziffern) sind keine echten Gruppen, die bleiben auch so.
                # Raum-Besitzer auch am Namen erkennen, falls die Räume noch nie gespeichert wurden.
                room = gid == owner or not owner and g.get("name", "") == OWNER_GROUP
                protected = ("rank" if kind == "Server" and gid in ranks else
                              "bait" if kind == "Server" and gid == self.bot.bait_sgid() else
                              "room" if kind == "Channel" and room else
                              "separator" if is_separator(g.get("name", "")) else "")
                groups.append({"kind": kind, "id": gid, "key": kind[0].lower() + gid, "name": g.get("name", ""),
                                "default": gid == str(info.get(default)), "protected": protected,
                                "iconid": g.get("iconid"),
                                "permissions": {p["permsid"]: p for p in items if p.get("permsid")}})
        except QueryError as err:
            return tr("Could not read the permissions: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        # Die Channelgruppe, die der Ersteller eines Channels bekommt („Channel Admin“), vergeben nur Admins.
        admin = str(info.get("virtualserver_default_channel_admin_group") or "")
        for g in groups:
            g["channel_admin"] = g["kind"] == "Channel" and (g["id"] == admin or not admin and g["name"].lower() == "channel admin")
        # Welche Gruppen nur über die Webseite vergeben werden (benötigte Power 100), auch wenn das schon vorher so war.
        security = self.bot.s["security"]
        only = sorted(g["id"] for g in groups if g["kind"] == "Server" and not g["protected"]
                     and permission_value(g, ASSIGN_PERMISSIONS[0]) >= PROTECTION_ONLY_BOT)
        if only != sorted(map(str, security.get("only_website") or [])):
            security["only_website"] = only
            try:
                save_settings(self.bot.s)
            except OSError:
                pass   # gilt trotzdem bis zum Neustart, beim nächsten Laden wieder
        self.bot.permissions = {"time": time.time(), "groups": groups}
        self.bot.permissions_error = None
        return tr("Loaded permissions of {count} groups.", count=len(groups))

    def read_groups_permissions(self):
        """
        Startet das Lesen der Gruppenrechte im Hintergrund, eine Abfrage pro Sekunde und mit neuem Versuch, wenn der
        TS-Server zu viele Anfragen meldet (Flood-Schutz). Wie auf der Seite Channels. Ändert nichts.
        """
        if self.bot.q is None:
            return tr("Not connected to the TS server.")
        with LOCK:
            if self.bot.read_job or self.bot.permissions_job:
                return tr("The bot is already busy with permissions. Please wait until it is done.")
            self.bot.read_job = {"snapshot": tr_bot("Groups")}
        threading.Thread(target=self.fetch_groups_permissions, daemon=True).start()
        return (tr("The bot is now reading the permissions of all groups, one request per second. This takes about "
                   "half a minute, the page reloads by itself."))

    def fetch_groups_permissions(self):
        """Liest im Hintergrund (siehe gruppen_rechte_lesen). Das Ergebnis steht danach auch unter Aktivität."""
        previous = self.bot.permissions
        try:
            text = self.read_permissions(slow=True)
        finally:
            self.bot.read_job = None
        self.bot.read_error = None if self.bot.permissions and self.bot.permissions is not previous else text
        event(text)

    def permissions_parts(self):
        """(alle Gruppen nach Schlüssel, änderbare Servergruppen, Guest, Admin-Power) aus den geladenen Rechten."""
        groups = self.bot.permissions["groups"]
        # Am stärksten geschützte Gruppen (Admins) zuerst, so stehen sie auch bei den Häkchen vorne.
        server = sorted((g for g in groups if g["kind"] == "Server" and not g["protected"]),
                        key=lambda g: -sum(permission_value(g, needed) for _, _, _, _, needed, _ in TARGET_PERMISSIONS))
        guest = next((g for g in server if g["default"]), None)
        # „Admin“ ist, wer die meiste Gruppen-Vergabe-Power hat (Server Admin: 75). 100 hat nur die Web Query des Bots.
        admin = max((w for w in (permission_value(g, "i_group_member_add_power") for g in server) if w < PROTECTION_ONLY_BOT), default=75)
        return {g["key"]: g for g in groups}, server, guest, admin

    @staticmethod
    def affects(group, power, needed, targets):
        """Die Ziel-Gruppen, die eine Gruppe gerade treffen kann (ihre Power reicht für deren benötigte Power)."""
        p = permission_value(group, power)
        return {z["key"] for z in targets if p > 0 and p >= permission_value(z, needed)}

    def who_affects(self, power, needed, server):
        """
        (Gruppe, Menge der Ziele) für alle Gruppen, die gerade jemanden verschieben, rauswerfen oder bannen können:
        Servergruppen und Channelgruppen mit dieser Power, ohne die Ränge. Stärkste zuerst.
        """
        items = [(g, self.affects(g, power, needed, server)) for g in self.bot.permissions["groups"]
                 if g["protected"] != "rank" and (g["kind"] == "Server" and not g["protected"] or permission_value(g, power))]
        return sorted(items, key=lambda x: -permission_value(x[0], power))

    def who_may_whom(self, server):
        """Übersicht über alle Gruppen: wer wen verschieben, rauswerfen und bannen darf."""
        tables = []
        for _, text, _, power, needed, _ in TARGET_PERMISSIONS:
            lines = "".join(
                f"<tr><td>{e(g['name'])}{'' if g['kind'] == 'Server' else ' <small>Channel</small>'}</td>"
                + "".join(f"<td class=number>{'✓' if z['key'] in m else '<span class=muted>·</span>'}</td>" for z in server)
                + "</tr>" for g, m in self.who_affects(power, needed, server) if m)
            head = "".join(f"<th>{e(z['name'])}</th>" for z in server)
            blank = f"<tr><td>{tr('nobody')}</td></tr>"
            tables.append(f"<h4>{tr(text)}</h4><div class=wide-scroll><table class='table matrix'><thead><tr>"
                            f"<th>{tr('may …')}</th>{head}</tr></thead><tbody>{lines or blank}</tbody></table></div>")
        return (f"<details class=overview><summary>{tr('Overview: who may do what to whom')}</summary><p class=hint>"
                f"{tr('Rows: who may do something, columns: to whom. Ranks count as Guest. Room owner is listed when they may kick.')}</p>"
                f"{''.join(tables)}</details>")

    def assign_options(self, server):
        """Auswahl „wer darf diese Gruppe vergeben“: je Stufe der Gruppen-Vergabe-Power, wer sie hat."""
        levels = sorted({w for w in (permission_value(g, "i_group_member_add_power") for g in server) if 0 < w < PROTECTION_ONLY_BOT})
        return [(w, ", ".join(g["name"] for g in server if permission_value(g, "i_group_member_add_power") >= w)) for w in levels]

    def permissions_plan(self, group, raw):
        """
        Rechnet aus den Schaltern und Häkchen einer Gruppe aus, welche TS-Rechte sich ändern müssen. Das betrifft auch
        andere Gruppen: Verschieben, Rauswerfen und Bannen hängen an Zahlen, die über alle Gruppen zusammenpassen
        müssen, und die Ränge bekommen immer dieselben Werte wie Guest. Gibt (Liste von (Gruppe, Recht, Wert oder
        None), Rauswerf-Power des Raum-Besitzers oder None) zurück. Passen die Häkchen nicht, kommt ValueError.
        """
        all_items, server, guest, admin = self.permissions_parts()
        groups = self.bot.permissions["groups"]
        wanted = collections.defaultdict(dict)   # Gruppen-Schlüssel -> {Recht: Wert oder None}
        is_server = group["kind"] == "Server"

        # Die Schalter der Gruppe. Nur die, die umgelegt wurden, damit unveränderte so bleiben, wie sie sind.
        toggle_switch = SERVER_SWITCH if is_server else CHANNEL_SWITCH
        on = set(raw.get("toggle_switch", []))
        for key, _, _, permissions in toggle_switch:
            if (key in on) == switch_on(group, permissions):
                continue
            for perm, value in permissions.items():
                if key in on:
                    wanted[group["key"]][perm] = max(on_value(value), permission_value(group, perm))
                elif any(k in on and perm in r for k, _, _, r in toggle_switch):
                    continue
                elif isinstance(value, tuple) and guest and group is not guest:
                    wanted[group["key"]][perm] = permission_value(guest, perm) or None
                elif isinstance(value, tuple):  # bei Guest selbst: so wie ein frischer TS-Server (75)
                    wanted[group["key"]][perm] = 75
                else:
                    wanted[group["key"]][perm] = None

        # Wer die Gruppe vergeben darf. „Channel Admin“ immer nur Admins.
        value = (raw.get("assign") or [""])[0]
        previous = (raw.get("assign_previous") or [""])[0]
        if value.isdigit() and value != previous and not group.get("channel_admin"):
            for perm in ASSIGN_PERMISSIONS:
                wanted[group["key"]][perm] = min(int(value), PROTECTION_ONLY_BOT)
            # „Nur über diese Webseite“: Dann darf auch niemand im TS-Programm die Rechte der Gruppe ändern, sonst
            # könnte ein Admin den Schutz dort einfach wieder ausschalten. Zurück: so viel wie die Admins haben.
            if int(value) >= PROTECTION_ONLY_BOT:
                wanted[group["key"]]["i_group_needed_modify_power"] = PROTECTION_ONLY_BOT
            elif previous.isdigit() and int(previous) >= PROTECTION_ONLY_BOT:
                wanted[group["key"]]["i_group_needed_modify_power"] = admin
        # Wie viel hochladen (nur Servergruppen). Nur geänderte Felder, leer heißt unbegrenzt.
        for perm, _ in FILE_LIMITS if is_server else []:
            new = (raw.get("limit_" + perm) or [""])[0].strip()
            if new != (raw.get("limit_" + perm + "_previous") or [""])[0] and (new.isdigit() or not new):
                wanted[group["key"]][perm] = min(int(new), 10 ** 6) if new else -1
        for g in groups:
            if g.get("channel_admin"):
                for perm in ASSIGN_PERMISSIONS:
                    if permission_value(g, perm) < admin:
                        wanted[g["key"]][perm] = admin

        # Verschieben, Rauswerfen, Bannen: aus den Häkchen aller Gruppen neue Zahlen rechnen
        targets = [z["key"] for z in server]
        room_power = None
        rm = self.bot.s["rooms"]
        room = next((g for g in groups if g["protected"] == "room"), None) if "kick" in (rm.get("owner_may") or []) else None
        for key, _, verb, power, needed, extra in TARGET_PERMISSIONS:
            edited = is_server or key == "kick_channel"
            who = {g["key"]: self.affects(g, power, needed, server) for g in groups
                   if not g["protected"] and (g["kind"] == "Server" or permission_value(g, power) or g is group and edited)}
            if edited:
                who[group["key"]] = {x for w in raw.get("target_" + key, []) for x in w.split()} & set(targets)
            # Der Raum-Besitzer darf alle aus seinem Raum werfen, die selbst niemanden aus Channels werfen dürfen.
            rule = {z for z in targets if not who.get(z)} if key == "kick_channel" and room else None
            try:
                try:
                    levels, need = compute_levels(targets, dict(who, **{room["key"]: rule}) if rule else who)
                except Unsuitable:
                    if not rule:
                        raise
                    # Passt nicht zu den anderen: dann nur die, die er sicher treffen darf.
                    levels, need = compute_levels(targets, who)
                    levels[room["key"]] = max((n for n in [0] + list(need.values())
                                               if all(z in rule for z, m in need.items() if m <= n)), default=0)
            except Unsuitable as err:
                a, b, only_a, only_b = (all_items[k]["name"] if k else "" for k in err.args)
                raise ValueError(tr("“{a}” may {verb} {only_a}, “{b}” may not. But “{b}” may {verb} {only_b}, “{a}” "
                                    "may not. TeamSpeak can't do that: it works with levels, whoever ranks higher "
                                    "may do everything those below may do.", a=a, only_a=only_a, verb=tr(verb), b=b, only_b=only_b)) from None
            for k, p in levels.items():
                wanted[k][power] = p or None
            for z, n in need.items():
                wanted[z][needed] = n
            if edited:
                for perm, w in extra.items():
                    wanted[group["key"]][perm] = w if levels[group["key"]] else None
            if rule is not None:
                room_power = levels[room["key"]]

        # Die Ränge sind Kopien von Guest und müssen es bleiben, sonst verliert ein Gast beim ersten Rang Rechte.
        if guest:
            for r in (g for g in groups if g["protected"] == "rank"):
                for _, _, _, power, needed, _ in TARGET_PERMISSIONS:
                    for perm in (power, needed):
                        w = wanted[guest["key"]].get(perm, permission_value(guest, perm) or None)
                        wanted[r["key"]][perm] = w
                for perm, w in wanted[guest["key"]].items():
                    if perm not in ASSIGN_PERMISSIONS:
                        wanted[r["key"]][perm] = w

        changes = []
        for k, permissions in wanted.items():
            g = all_items[k]
            for perm, w in permissions.items():
                actual = g["permissions"].get(perm)
                if w is None and actual is not None:
                    changes.append((g, perm, None))
                elif w is not None and (actual is None or actual.get("permvalue") != str(w) or actual.get("permnegated") == "1"):
                    changes.append((g, perm, w))
        return changes, room_power

    def change_groups(self, raw):
        """Formulare der Seite Gruppen. Nur für den Admin. Gibt (Meldung, Adresse für danach) zurück."""
        def field(name, length=200):
            return (raw.get(name) or [""])[0].strip()[:length]

        op, key = field("op"), field("g", 20)
        back = f"/groups?view=permissions&g={urllib.parse.quote(key)}" if key else "/groups?view=permissions"
        if op == "read_permissions":
            return self.read_groups_permissions(), back
        if op.startswith("wizard_"):
            return self.change_groups_wizard(raw), "/groups?view=permissions"
        if op == "icon_gone":
            sgid = field("sgid", 10)
            return self.remove_icon(sgid), f"/groups?more={sgid}#mehr" if sgid.isdigit() else "/groups"
        if self.bot.q is None:
            return tr("Not connected to the TS server."), back
        if not self.bot.permissions:
            return tr("Please load the permissions first."), back
        if self.bot.read_job:
            return tr("The bot is still reading the permissions. Please wait until it is done."), back
        # Speichern geht auch, während der Bot noch überträgt (er arbeitet der Reihe nach). Kopieren und Co. nicht,
        # sonst bekäme eine Kopie nur einen Teil der Änderungen.
        if op == "ranking":
            return self.save_ranking(raw), "/groups?view=hierarchy"
        if self.bot.permissions_job and op not in ("save", "guest_permissions"):
            return tr("The bot is still transferring permissions. Please wait until it is done."), back
        all_items, server, guest, admin = self.permissions_parts()
        group = all_items.get(field("source", 20) if op == "copy" else key)
        if group is None:
            return tr("I don't know this group. Please reload the permissions."), "/groups?view=permissions"
        if group["protected"]:
            return tr("The bot manages this group itself, it can't be changed here."), back
        kind, field_name = ("server", "sgid") if group["kind"] == "Server" else ("channel", "cgid")
        name = re.sub(r"[\x00-\x1f]", "", field("name", 30)).strip()
        if op in ("copy", "rename"):
            if not name:
                return tr("Please enter a name."), back
            if op == "rename" and name == group["name"]:
                return tr("Nothing changed."), back
            if any(g["kind"] == group["kind"] and g["name"].lower() == name.lower() for g in all_items.values()):
                return (tr("A server group “{name}” already exists.", name=name) if group["kind"] == "Server" else
                        tr("A channel group “{name}” already exists.", name=name)), back
        try:
            if op == "save":
                try:
                    changes, room_power = self.permissions_plan(group, raw)
                except ValueError as err:
                    return tr("Not saved: {error}", error=err), back
                if room_power is not None:
                    self.bot.s["rooms"]["kick_power"] = room_power
                    save_settings(self.bot.s)
                # Beim Wechsel auf eine andere Gruppe speichert die Seite selbst und geht danach dorthin.
                proceed = field("proceed", 20)
                if proceed in all_items:
                    back = f"/groups?view=permissions&g={proceed}"
                if not changes:
                    return ("" if proceed else tr("Nothing changed.")), back
                self.bot.queue_permissions(changes, group["name"])
                self.remember_only_website(group, field("assign", 5))
                n = len(changes)
                text = (tr("Permissions of “{name}” saved (1 change). The bot transfers it to the TS server in the "
                           "background, you can keep going.", name=group["name"]) if n == 1 else
                        tr("Permissions of “{name}” saved ({n} changes). The bot transfers them to the TS server in "
                           "the background, you can keep going.", name=group["name"], n=n))
            elif op == "guest_permissions":
                if guest is None:
                    return tr("I can't find the Guest group. Please reload the permissions."), back
                targets = [g for g in server if g is not guest] if field("everyone", 1) == "1" else [group]
                changes = [(g, p, int(guest["permissions"][p].get("permvalue") or 0)) for g in targets
                               for p in guest_missing(guest, g)]
                if not changes:
                    return tr("No permissions of Guest are missing."), back
                title = group["name"] if len(targets) == 1 else f"{len(targets)} Gruppen"
                self.bot.queue_permissions(changes, title)
                names = ", ".join(sorted({g["name"] for g, _, _ in changes}))
                text = (tr("Missing permissions of “{name}” added: {count} permissions for {names}. The bot "
                           "transfers them to the TS server in the background.", name=guest['name'], count=len(changes), names=names))
            elif op == "copy":
                answer = self.bot.q.cmd(f"{kind}groupcopy", {"s" + field_name: group["id"], "t" + field_name: 0,
                                                              "name": name, "type": 1})
                new = new_groups_id(self.bot.q, kind, answer, name)
                self.bot.groups_time = 0
                text = tr("“{name}” copied, the new group is called “{name2}”.", name=group['name'], name2=name)
                if not new:
                    self.bot.permissions = None
                    return text + tr(" Please reload the permissions."), "/groups?view=permissions"
                # Die Kopie hat genau die Rechte des Originals, deshalb muss nichts neu gelesen werden.
                copy = dict(group, id=new, key=group["key"][0] + new, name=name, default=False, channel_admin=False,
                             permissions={p: dict(w) for p, w in group["permissions"].items()})
                self.bot.permissions["groups"].append(copy)
                back = f"/groups?view=permissions&g={copy['key']}"
            elif op == "rename":
                self.bot.q.cmd(f"{kind}grouprename", {field_name: group["id"], "name": name})
                text = tr("“{name}” is now called “{name2}”.", name=group['name'], name2=name)
                group["name"] = name
                self.bot.groups_time = 0
            elif op == "delete":
                if group["default"] or group.get("channel_admin") or group["name"] == self.bot.s["bot_group"]:
                    return tr("The TS server or the bot needs this group, it can't be deleted."), back
                self.bot.q.cmd(f"{kind}groupdel", {field_name: group["id"], "force": 1})
                self.bot.permissions["groups"].remove(group)
                self.bot.groups_time = 0
                text = tr("Group “{name}” deleted.", name=group['name'])
                back = "/groups?view=permissions"
            else:
                return tr("Unknown action."), back
        except QueryError as err:
            return tr("That didn't work: {error}", error=err), back
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err), back
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text, back

    def group_icon(self, g):
        if g["kind"] == "Server":
            return self.groups_icon(g["id"], g["name"])
        return ts_icon(g.get("iconid")) or icon_for(g["name"], GROUPS_ICONS, "guest")

    def transfer_band(self):
        """Hinweis auf den Seiten Gruppen und Channels, solange der Bot Rechte überträgt oder wenn etwas nicht ankam."""
        job = self.bot.permissions_job
        if job:
            return loading_card(tr("Transferring permissions of “{title}”", title=e(job['title'])),
                              tr("1 change left") if job["opened"] == 1 else tr("{n} changes left", n=job["opened"]),
                              tr("About {seconds} seconds. You can keep changing and saving, the bot works through "
                                 "everything in order.", seconds=job["opened"] + 1), lines=0, seconds=4)
        if self.bot.permissions_error:
            return (f"<p class=warn-box>{e(self.bot.permissions_error)} "
                    f"{tr('So what is shown here may no longer match the TS server. Please reload the permissions.')}</p>")
        return ""

    def permissions_page(self):
        """Rechte wie bei Discord: links alle Gruppen, rechts die Schalter der gewählten Gruppe."""
        snapshot = self.bot.permissions
        read = self.bot.read_job
        load = "" if read else (
            f"<form method=post action=/groups>{hidden(op='read_permissions')}"
            f"<button class='btn{' klein' if snapshot else ' primary'}'>{tr('Reload') if snapshot else tr('Load permissions')}</button></form>")
        notices = ""
        if read:
            notices = loading_card(tr("Loading permissions"), read.get("snapshot", ""),
                                   tr("One request per second so the TS server doesn't slow down. You can leave the "
                                      "page."),
                                   lines=5)
        elif self.bot.read_error:
            notices = f"<p class=warn-box>{tr('Loading failed: {error}', error=e(self.bot.read_error))}</p>"
        if self.bot.groups_wizard is not None:
            return self.groups_wizard_page(notices)
        wizard = ("" if read else f"<form method=post action=/groups>{hidden(op='wizard_start')}"
                     f"<button class='btn small' title='{tr('Goes through all groups once: add Guest permissions, optionally an icon')}'>"
                     f"{tr('Set up groups')}</button></form>")
        if read:
            return f"<div id=permissions>{notices}</div>"
        if not snapshot:
            return (f"<div id=permissions>{notices}<section class='panel empty-card'><span class=empty-sym>{li('plate')}</span>"
                    f"<div><h2>{tr('Permissions not loaded yet')}</h2><p>"
                    f"{tr('Like Discord: per group, what it may do and whom it may move, kick or ban. For this the bot reads all permissions from the TS server once.')}"
                    f"</p></div><div class=buttons>{load}</div><p class='hint u-m0'>"
                    f"{tr('Takes about half a minute, you can close the page.')}</p></section></div>")
        all_items, server, guest, admin = self.permissions_parts()
        groups = snapshot["groups"]
        choice = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("g") or [""])[0]
        group = all_items.get(choice) or (server[0] if server else None)

        def record(g):
            if g["protected"] == "separator":
                return f"<hr class=separator title='{tr('Separator from the TS program')}'>"
            ic = icon(self.group_icon(g))
            if g["protected"]:
                return f"<span class=fold title='{tr('Managed by the bot')}'>{ic}<span>{e(g['name'])}</span><small>Bot</small></span>"
            on = " class=on aria-current=page" if g is group else ""
            return f"<a href='/groups?view=permissions&g={g['key']}'{on}>{ic}<span>{e(g['name'])}</span></a>"

        ranks = [g for g in groups if g["protected"] == "rank"]
        rank_line = (f"<span class=fold title='{tr('Copies of Guest, only the bot assigns them')}'>{icon('rank1')}<span>"
                      f"{tr('{n} ranks', n=len(ranks))}</span><small>{tr('like Guest')}</small></span>" if ranks else "")
        items = f"<span class=lbl2>{tr('Server groups by hierarchy')}</span>"
        for i, st in enumerate(self.levels_from(server, "i_channel_join_power")):
            items += (f"<div class=gl-st><span class=gl-n title='{tr('Level {n}', n=i + 1)}'>{i + 1}</span><div>"
                      + "".join(record(x) for x in st) + (rank_line if any(x["default"] for x in st) else "") + "</div></div>")
        further = [g for g in groups if g["kind"] == "Server" and g["protected"] and g["protected"] != "rank"]
        if further:
            items += f"<span class=lbl2>{tr('Managed by the bot')}</span>" + "".join(record(g) for g in further)
        items += f"<span class=lbl2>{tr('Channel groups')}</span>" + "".join(record(g) for g in groups if g["kind"] == "Channel")
        band = self.transfer_band()
        right = self.role(group, all_items, server, guest, admin) if group else f"<p class=muted>{tr('No groups found.')}</p>"
        ranking = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("view") or [""])[0] == "hierarchy"
        g_param = f"g={group['key']}&" if group else ""
        tabs = ""
        head = (f"<div class=header><div class=head-left>{tabs}{wizard}</div><form method=post action=/groups class=reload>"
                f"{hidden(op='read_permissions')}<span class=dim>{tr('Permissions loaded at {time}', time=time_of_day(snapshot['time']))} · </span>"
                f"<button class=linkknopf>{tr('reload')}</button></form></div>")
        if ranking:
            return f"<div id=permissions>{notices}{band}{head}{self.ranking_page()}</div>"
        return (f"<div id=permissions>{notices}{band}{head}<div class=grid-channel><nav class='panel roles gliste' "
                f"aria-label=Gruppen>{items}</nav>{right}</div>{self.who_may_whom(server)}</div>")

    def role(self, g, everyone, server, guest, admin):
        """
        Eine Gruppe im Aufbau der Channel-Rechte: Satz in Klartext, Schnellwahl, Reihen (Leute, Channels, Dateien,
        Vergeben). Gespeichert wird über die Speichern-Leiste (was=speichern, wie bisher).
        """
        is_server = g["kind"] == "Server"
        members = len([m for m in ((self.bot.groups_state or {}).get("members") or {}).get(g["id"], [])
                          if m.get("cldbid")]) if is_server else None
        kind = tr("Server group") if is_server else tr("Channel group")
        if g["default"]:
            kind += tr(", every newcomer gets it") if is_server else tr(", everyone in channels without another channel "
                                                                    "group has it")
        levels = self.levels_from(server, "i_channel_join_power")
        level = next((i for i, s in enumerate(levels) if g in s), None)
        nested = [x for i, s in enumerate(levels) for x in s if level is not None and i > level]
        if members is not None:
            info = kind + " · " + (tr("1 person") if members == 1 else tr("{n} people", n=members))
        else:
            info = kind
        if level is not None:
            info += " · " + tr("Level {n} of {max}", n=level + 1, max=len(levels))
        deletable = not (g["default"] or g.get("channel_admin") or g["name"] == self.bot.s["bot_group"])
        menu = (f"<details class='menu role-menu'><summary class='ibtn without' aria-label='{tr('More about {name}', name=e(g['name']))}'>"
                 f"{li('dots')}</summary><div class=pop>"
                 f"<div class=row><input type=text name=name form=g-rename maxlength=30 value='{e(g['name'])}' "
                 f"aria-label='{tr('New name')}' required><button class=btn form=g-rename>{tr('Rename')}</button></div>"
                 f"<div class=row><input type=text name=name form=g-copy maxlength=30 placeholder='{tr('Name of the copy')}' "
                 f"aria-label='{tr('Name of the copy')}' required><button class=btn form=g-copy>{tr('Copy')}</button></div>"
                 + (f"<button class='btn quiet danger' form=g-delete>{li('x')}{tr('Delete, also in TeamSpeak')}</button>"
                    if deletable else "")
                 + "</div></details>")
        outside = (f"<form id=g-rename method=post action=/groups>{hidden(op='rename', g=g['key'])}</form>"
                  f"<form id=g-copy method=post action=/groups>{hidden(op='copy', source=g['key'])}</form>"
                  f"<form id=g-delete method=post action=/groups data-question='{tr('Really delete this group? Everyone who has it loses it.')}'>"
                  f"{hidden(op='delete', g=g['key'])}</form>"
                  f"<form id=g-guest-0 method=post action=/groups>{hidden(op='guest_permissions', g=g['key'], everyone='0')}</form>"
                  f"<form id=g-guest-1 method=post action=/groups>{hidden(op='guest_permissions', g=g['key'], everyone='1')}</form>")
        head = (f"<div class=channel-title>{icon(self.group_icon(g))}<div class=role-name><h2>{e(g['name'])}</h2>"
                f"<small class=dim>{e(info)}</small></div>{menu}</div>")
        if g["protected"]:
            return (f"<section class='panel flat'><div class=channel-head>{head}<p class='hint u-m0'>"
                    f"{tr('The bot sets up this group itself (ranks or own rooms). It can’t be changed here.')}"
                    f"</p></div></section>{outside}")

        def entry(title, note, ctrl):
            return (f"<div class=entry><div class=txt><b>{title}</b>{f'<small>{note}</small>' if note else ''}</div>"
                    f"<div class=ctrl>{ctrl}</div></div>")

        def toggle_switch(key, text, on):
            text = tr(text)
            return entry(e(text), "", f"<label class=toggle_switch><input type=checkbox name=toggle_switch value={key}"
                                      f"{' checked' if on else ''} aria-label='{e(text)}'><span class=track></span></label>")

        # Verschieben, Rauswerfen, Bannen: Chips nach der Stufe der Ziele (benötigte Power), wer darunter steht, ist mit drin
        crowd, able = [], []
        for key, text, verb, power, needed, _ in TARGET_PERMISSIONS:
            if not is_server and key != "kick_channel":
                continue
            now = self.affects(g, power, needed, server)
            target_levels = collections.OrderedDict()
            for z in sorted(server, key=lambda z: -permission_value(z, needed)):
                target_levels.setdefault(permission_value(z, needed), []).append(z)
            chips = "".join(
                f"<label class=lchip><input type=checkbox name=target_{key} value='{' '.join(z['key'] for z in s)}'"
                f"{' data-nested=1' if all(z in nested for z in s) else ''}{' checked' if s[0]['key'] in now else ''}>"
                f"{e(' · '.join(z['name'] for z in s))}{' + ' + tr('Ranks') if any(z['default'] for z in s) else ''}</label>"
                for s in target_levels.values())
            crowd.append(entry(tr(text), tr("Whom? Everyone below is included.") if key == "move" else "",
                               f"<div class=lchips data-ladder=down data-target={key}>{chips}</div>"))
            if now:
                able.append((tr(verb), [x["name"] for x in server if x["key"] in now]))
        switch_list = SERVER_SWITCH if is_server else CHANNEL_SWITCH
        crowd += [toggle_switch(k, t, switch_on(g, r)) for k, t, b, r in switch_list if b == "crowd"]
        channels = [toggle_switch(k, t, switch_on(g, r)) for k, t, b, r in switch_list if b in ("channels", "channel")]
        files = []
        if is_server:
            for perm, text in FILE_LIMITS:
                p = g["permissions"].get(perm) or {}
                value = "" if p.get("permvalue", "-1") == "-1" else p.get("permvalue", "")
                files.append(entry(tr(text), tr("Empty means no limit, 0 means nothing at all.") if perm == FILE_LIMITS[0][0] else "",
                                     f"<span class=mb><input type=text inputmode=numeric class=i-s name=limit_{perm} "
                                     f"value='{e(value)}' placeholder=∞ aria-label='{e(tr(text))} (MB)'><span>MB</span></span>"
                                     + hidden(**{f"limit_{perm}_previous": value})))
        if g.get("channel_admin"):
            assign = entry(tr("Who may assign “{name}”", name=e(g['name'])), tr("Fixed so that nobody else hands out "
                                                                                     "Channel Admin."), f"<span class=pill>{li('lock')}{tr('admins only')}</span>")
        else:
            now = permission_value(g, ASSIGN_PERMISSIONS[0])
            options = self.assign_options(server) + [(PROTECTION_ONLY_BOT, tr("Only here on the website"))]
            chosen = next(w for w, _ in options if w >= min(now, PROTECTION_ONLY_BOT))
            selection = "".join(f"<option value={w}{' selected' if w == chosen else ''}>{e(t)}</option>" for w, t in options)
            assign = entry(tr("Who may assign “{name}”", name=e(g['name'])), tr("Give and take in the TeamSpeak program."),
                             f"<select class='dd l' name=assign aria-label='{tr('Who may assign this group')}'>{selection}</select>"
                             + hidden(assign_previous=chosen))

        warning = ""
        if is_server and guest:
            missing = guest_missing(guest, g) if g is not guest else []
            others = [x for x in server if x is not guest and guest_missing(guest, x)]

            def button(text, all_):
                return f"<button class=btn form=g-guest-{all_}>{text}</button>"

            if missing:
                short = (tr("{name} lacks 1 permission of {guest}.", name=e(g["name"]), guest=e(guest["name"])) if len(missing) == 1 else
                        tr("{name} lacks {n} permissions of {guest}.", name=e(g["name"]), n=len(missing), guest=e(guest["name"])))
                warning = (f"<div class=warn-box><p><b>{short}</b> "
                           f"{tr('Whoever gets it loses {guest} and otherwise can’t see anyone, for example.', guest=e(guest['name']))}"
                           f"</p><div class=buttons>{button(tr('Apply the permissions of {guest}', guest=e(guest['name'])), '0')}"
                           + (button(tr("Apply to all {count}", count=len(others)), "1") if len(others) > 1 else "")
                           + "</div></div>")

        and_text = lambda n: (", ".join(n[:-1]) + " " + tr("and") + " " + n[-1]) if len(n) > 1 else (n[0] if n else "")
        sentence = f"<b>{e(g['name'])}</b>"
        sentence += tr(" is on level {level} of {count}. ", level=level + 1, count=len(levels)) if level is not None else ". "
        # Gleiche Ziele zusammenfassen: „Darf A und B verschieben und aus dem Channel werfen.“ statt zwei Sätzen.
        same = {}
        for verb, n in able:
            same.setdefault(tuple(n), []).append(verb)
        sentence += (" ".join(tr("May {what} {whom}.", whom=e(and_text(list(n))), what=and_text(verbs)) for n, verbs in same.items()) if able else
                 tr("May not move, kick or ban anyone."))
        on = [tr(t) for k, t, b, r in switch_list if switch_on(g, r)]
        if on:
            sentence += " " + tr("Also: {what}.", what=e(and_text(on)))
        fast = {tr("Like Guest"): {"toggle_switch": [], "targets": []},
                   tr("Member"): {"toggle_switch": ["poke", "channel_short"], "targets": []},
                   "Moderator": {"toggle_switch": ["poke", "prio", "channel_short", "edit", "see_all"],
                                 "targets": ["move", "kick_channel"]},
                   tr("Everything"): {"toggle_switch": [k for k, _, _, _ in SERVER_SWITCH], "targets": [k for k, *_ in TARGET_PERMISSIONS]}}
        quick_pick = ("" if not is_server else
                       f"<div class=templates><span class=dim>{tr('Quick pick')}</span><div class=seg data-gfast>"
                       + "".join(f"<button type=button data-gvorlage='{e(json.dumps(v))}'>{t}</button>" for t, v in fast.items())
                       + f"<button type=button data-gvorlage='{{}}'>{tr('Custom')}</button></div></div>")
        top = (f"<div class=channel-head>{head}{warning}<div class=sentence>{li('info')}<p>{sentence}</p></div>{quick_pick}</div>")
        parts = [f"<div class=rows-head>{tr('People')}</div>{''.join(crowd)}" if crowd else "",
                 f"<div class=rows-head>{'Channels' if is_server else tr('In the channel')}</div>{''.join(channels)}" if channels else "",
                 f"<div class=rows-head>{tr('Files')}</div>{''.join(files)}" if files else "",
                 f"<div class=rows-head>{tr('Assigning')}</div>{assign}"]
        return (f"<form method=post action=/groups class='panel flat groups-form' data-draft>"
                f"{hidden(op='save', g=g['key'])}{top}<div class=entries>{''.join(parts)}</div></form>{outside}")

    # --- Rangfolge: Stufen der Servergruppen, daraus rechnet der Bot alle Zahlen (rechte.rangfolge_rechnen) ---

    def ranking_parts(self):
        """(feste Gruppen oben, Stufen darunter als Listen von Gruppen) aus den geladenen Rechten."""
        _, server, guest, _ = self.permissions_parts()
        fixed = [g for g in server if permission_value(g, "i_channel_join_power") >= TOP_FIXED and g is not guest]
        rest = [g for g in server if g not in fixed]
        levels = self.levels_from(rest, "i_channel_join_power")
        # Guest steht immer ganz unten, auch wenn die Zahlen gerade etwas anderes sagen
        if guest is not None:
            levels = [st for st in ([g for g in st if g is not guest] for st in levels) if st]
            if levels and permission_value(levels[-1][0], "i_channel_join_power") == permission_value(guest, "i_channel_join_power"):
                levels[-1].append(guest)
            else:
                levels.append([guest])
        return fixed, levels

    def ranking_page(self):
        fixed, levels = self.ranking_parts()
        if not self.bot.channel_permissions:
            return (f"<section class='panel empty-card'><span class=empty-sym>{li('plate')}</span><div><h2>"
                    f"{tr('Load the channel permissions first')}</h2><p>"
                    f"{tr('The hierarchy also adjusts the channels. For that the bot needs their permissions.')}</p></div>"
                    f"<div class=buttons><form method=post action=/channels>{hidden(op='read')}"
                    f"<button class='btn primary'>{tr('Load permissions')}</button></form></div></section>")

        def chip(g, locked=False):
            name = e(g["name"])
            if locked:
                where = tr("Always at the very bottom") if g["default"] else tr("Always at the very top")
                return f"<span class='rchip fixed' data-key={g['key']} title='{where}'>{li('lock')}{icon(self.group_icon(g))}{name}</span>"
            return (f"<span class=rchip draggable=true data-key={g['key']} tabindex=0>{li('handle')}{icon(self.group_icon(g))}"
                    f"{name}<button type=button class='ibtn without' data-level_menu aria-label='{tr('Move {name}', name=name)}'>"
                    f"{li('dots')}</button></span>")

        top = (f"<li class='kkarte stk fixed'><span class=st-n>{li('lock')}</span><div class=st-chips>"
                + "".join(chip(g, True) for g in fixed) + f"</div><span class=st-info>{tr('may always do everything')}</span></li>") if fixed else ""
        lines = []
        for i, st in enumerate(levels):
            ranks = any(g["default"] for g in st)
            lines.append(f"<li class='kkarte stk' data-level><span class=st-n>{i + 1}</span><div class=st-chips>"
                          + "".join(chip(g, g["default"]) for g in st)
                          + (f"<span class='rchip fold'>{icon('rank1')}{tr('Ranks')}</span>" if ranks else "")
                          + f"</div><span class=st-info>{tr('Default for newcomers and all ranks') if ranks else ''}</span></li>")
        value = e(json.dumps([[g["key"] for g in st] for st in levels], separators=(",", ":")))
        explain = [(tr("Joining and uploading"), tr("If a level may enter a channel, everyone above may too.")),
                   (tr("Move, kick, ban"), tr("Only works on people on lower levels. Groups on the same "
                                                          "level can't kick each other.")),
                   (tr("Same level"), tr("Same rights for channels, otherwise they stay different.")),
                   (tr("When saving"), tr("The bot recalculates all numbers. Channels apply from the same level "
                                             "as before.")),
                   (tr("Fixed at top and bottom"), tr("Groups that may go everywhere are at the top. Guest and the ranks "
                                                  "are at the bottom."))]
        right = (f"<section class='panel flat'><div class=ph><h2>{tr('How the hierarchy works')}</h2></div><div class=entries>"
                  + "".join(f"<div class=entry><div class=txt><b>{b}</b><small>{t}</small></div></div>" for b, t in explain)
                  + "</div></section>")
        return (f"<div class=same><form method=post action=/groups class='panel flat ranking' data-draft>"
                f"{hidden(op='ranking')}<input class=still type=text name=levels value='{value}' tabindex=-1 aria-hidden=true>"
                f"<div class=ph><h2>{tr('Hierarchy')}</h2><span class=count>{tr('{n} levels · drag or ⋮ to move', n=len(levels))}"
                f"</span></div><ol class='kliste levels-list'>{top}{''.join(lines)}</ol></form>"
                f"<div class=column>{right}</div></div>")

    def save_ranking(self, raw):
        """Neue Rangfolge: prüfen, alle Zahlen rechnen (rechte.rangfolge_rechnen) und im Hintergrund übertragen."""
        if not self.bot.channel_permissions:
            return tr("Please load the channel permissions first.")
        all_items, server, guest, _ = self.permissions_parts()
        fixed, now = self.ranking_parts()
        expected = {g["key"] for st in now for g in st}
        try:
            levels = [[str(k) for k in st] for st in json.loads((raw.get("levels") or ["[]"])[0]) if st]
        except (ValueError, TypeError):
            return tr("The hierarchy did not arrive properly. Please reload the page.")
        flat = [k for st in levels for k in st]
        if sorted(flat) != sorted(expected) or len(flat) != len(set(flat)):
            return tr("The groups have changed in the meantime. Please reload the permissions.")
        if guest is not None and guest["key"] not in levels[-1]:
            return tr("“{name}” has to be at the very bottom.", name=guest['name'])
        channels = self.bot.channel_permissions["channels"]
        room = next((g["key"] for g in self.bot.permissions["groups"] if g["protected"] == "room"), None)
        wanted = compute_ranking(levels, all_items, channels, [g["key"] for g in fixed], room=room)
        error = check_ranking(levels, wanted, all_items, channels, [g["key"] for g in fixed])
        if error:
            log(tr_bot("Hierarchy not saved: {error}", error="; ".join(error[:5])))
            return tr("Not saved: the calculation doesn't add up (details in the console). Please report this.")
        # Die Ränge sind Kopien von Guest und bekommen dieselben Werte
        if guest is not None:
            for r in (g for g in self.bot.permissions["groups"] if g["protected"] == "rank"):
                wanted[r["key"]] = dict(wanted.get(guest["key"], {}))
        objects = dict(all_items, **{k["key"]: k for k in channels})
        changes = []
        for k, permissions in wanted.items():
            target = objects[k]
            for perm, w in permissions.items():
                actual = target["permissions"].get(perm)
                if w is None and actual is not None:
                    changes.append((target, perm, None))
                elif w is not None and (actual is None or actual.get("permvalue") != str(w) or actual.get("permnegated") == "1"):
                    changes.append((target, perm, w))
        if not changes:
            return tr("Nothing changed.")
        self.bot.queue_permissions(changes, "Rangfolge")
        n = len(changes)
        return (tr("Hierarchy saved (1 change to groups and channels). The bot transfers it in the background.")
                if n == 1 else tr("Hierarchy saved ({n} changes to groups and channels). The bot transfers them in "
                                  "the background, one per second.", n=n))
