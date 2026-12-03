"""Game servers page: cards, the wizard for creating and editing, their channels and the panels."""

import json
import re
import threading
import time
import urllib.parse

from ..common import event, log, minutes, save_settings
from ..permissions import OWNER_GROUP, ROOM_AREA, is_separator
from ..query import QueryError
from ..games import address_ok, Panel, Script, GAME_KINDS, GAMES
from ..helpers import channel_ref, find_channel, GAMESERVER_ICON, GAME_CHANNELS, games_spacer, PARENT_CHANNEL
from .layout import e, icon, li, hidden
from .widgets import drawer_link, open_param
from ..i18n import mark, tr, tr_bot

CONDITION_TEXTS = {"online": ("good", "Online"), "starts": ("warn", mark("Starting …")), "stops": ("warn", mark("Stopping …")),
                 "offline": ("bad", "Offline")}
CONTROLS = ("panel", "script", "status")
# Short names of the channels in the wizard -> key in manage.json
CH_NAMES = {k.split("_")[0]: k for k in GAME_CHANNELS}
# Only one check at a time (address, script, panel): each can take up to 15 seconds.
CHECK = threading.Lock()


def json_for_html(data):
    """JSON for <script type=application/json>: <, > and & as \\u sequences, so nothing can end the block."""
    return (json.dumps(data, ensure_ascii=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def is_kinetic(url):
    return urllib.parse.urlsplit(str(url or "")).hostname in ("kineticpanel.net", "www.kineticpanel.net")


def panel_short(p):
    """What the website may show of a panel: never the key."""
    url = str(p.get("api_url") or "")
    return {"id": p.get("id"), "name": p.get("name") or "Panel", "host": urllib.parse.urlsplit(url).netloc,
            "kinetic": is_kinetic(url), "key": bool(str(p.get("api_key") or "").strip())}


def error_text(err):
    """Error of a request, short and without internals, for the website."""
    code = getattr(err, "code", None)
    if code in (401, 403):
        return tr("The key is not valid (answer 401/403).")
    if code == 404:
        return tr("The API does not exist at this address (answer 404).")
    if code and 300 <= code < 400:
        return tr("The address redirects. Please enter the address where the API answers directly.")
    if code:
        return f"Antwort {code}."
    if isinstance(err, ValueError):
        return str(err)[:160]
    return tr("Not reachable or no answer within 15 seconds.")


class GamesPages:
    """Game servers page: cards, wizard and their channels. Part of the Website class (web/server.py)."""

    # --- Page ---

    def games_page(self, d):
        bot = self.bot
        admin = self.is_admin()
        cards = [self.game_card(srv, admin, i) for i, srv in enumerate(bot.s["game_servers"])]
        if admin:
            if d:
                cards.append(f"<button type=button class=new-card data-wizard=new><span class=circle>{li('plus')}</span>"
                              f"<b>{tr('Add game server')}</b><small>{tr('With a panel, your own script or status only')}"
                              f"</small></button>")
            else:
                cards.append(f"<div class='new-card off'><span class=circle>{li('plus')}</span><b>{tr('Add game server')}</b>"
                              f"<small>{tr('Only works while the bot is connected to the TS server')}</small></div>")
        if not cards:
            return (f"<div class=panel><div class=empty-state>{icon('game_servers')}<div><b>{tr('No game servers yet')}</b>"
                    f"<p class=muted>{tr('Only the admin can add them.')}</p></div></div></div>")
        parts = [f"<div class=games data-flip>{''.join(cards)}</div>"]
        if admin and d:
            # editing in the side drawer, creating stays the wizard (several steps)
            is_open = open_param(self.path)
            parts += [self.game_drawer(i, x, d, is_open == f"sl-s{i}") for i, x in enumerate(self.games_data(d)["server"])]
        if admin and d:
            # The data for the wizard (script.js). As a JSON block, not as a script: the page forbids scripts in the
            # HTML (Content Security Policy), and the browser does not run data.
            parts.append(f"<script type=application/json id=games-data>{json_for_html(self.games_data(d))}</script>")
        return "".join(parts)

    def origin(self, srv):
        """(icon, text) for the line “where does it run” on the card."""
        kind = srv.get("control")
        if kind == "panel":
            p = self.bot.panel_entry(srv.get("panel"))
            if p is None:
                return "server", tr("Panel missing")
            return ("cloud" if is_kinetic(p.get("api_url")) else "server"), str(p.get("name") or "Panel")
        if kind == "script":
            return "code", tr("Own script")
        return "eye", tr("Status only")

    def game_card(self, srv, admin, i=0):
        bot = self.bot
        name = str(srv.get("name") or "Server")
        info = bot.games.get(name) or {"condition": None}
        css_class, text = CONDITION_TEXTS.get(info.get("condition"), ("", mark("Checking …")))
        text = tr(text)
        online, maximum = info.get("online"), info.get("max")
        if online is not None:
            numbers = (f"<div class=nums>{tr('<b>{n}</b> / {max} players', n=online, max=maximum)}</div>"
                      f"{self.bar(online * 100 / maximum if maximum else 0)}")
        else:
            numbers = f"<div class=nums>{tr('No player count')}</div>{self.bar(0)}"
        ic, where = self.origin(srv)
        address = str(srv.get("address") or "")
        line = (f"<div class=origin>{li(ic)}<span>{e(where)}</span>"
                 + (f"<span class=addr>{e(address)}</span>" if address else "") + "</div>")
        buttons = ""
        if srv.get("control") == "status":
            buttons = f"<div class=only-status>{tr('Status only, starting is not possible here')}</div>"
        elif self.may("games_start") or self.may("games_stop"):
            missing = bot.control_missing(srv)
            off = f" disabled title='{e(missing)}'" if missing else ""
            # If it is already running, restart is the important action, otherwise start.
            running = info.get("condition") in ("online", "starts")
            start_off = off or (f" disabled title='{tr('Already running')}'" if running else "")
            stop_off = off or (f" disabled title='{tr('Is already off')}'" if info.get("condition") == "offline" else "")
            if self.may("games_start"):
                buttons += (f"<form method=post action=/action>{hidden(op='server_start', server=name)}"
                            f"<button class='btn{'' if running else ' primary'}'{start_off}>{li('play')}{tr('Start')}</button></form>"
                            f"<form method=post action=/action>{hidden(op='server_restart', server=name)}"
                            f"<button class='btn{' primary' if running else ''}'{off}>{li('restart')}{tr('Restart')}</button></form>")
            if self.may("games_stop"):
                buttons += (f"<form method=post action=/action>{hidden(op='server_stop', server=name)}"
                            f"<button class='btn danger'{stop_off} data-question='{tr('Really stop {name}? Whoever is playing gets kicked out.', name=e(name))}'>"
                            f"{li('stop')}{tr('Stop')}</button></form>")
            buttons = f"<div class=act>{buttons}</div>"
        menu = ""
        if admin:
            menu = (f"<details class='k-menu menu'><summary class=ibtn aria-label='{tr('More about {name}', name=e(name))}'>{li('dots')}</summary>"
                     f"<div class=k-pop>{drawer_link('/game-servers', f'sl-s{i}', li('pen') + tr('Edit'), 'k-link')}"
                     f"<button type=button class=danger data-delete='{e(name)}'>{li('x')}{tr('Delete')}</button></div></details>")
        return (f"<div class='panel game {e(info.get('condition') or '')}' data-drawer-card=sl-s{i}><div class=t><h3>{e(name)}</h3>"
                f"<span class='st {css_class}'><span class=dot></span>{text}</span>{menu}</div>{numbers}{line}{buttons}</div>")

    def games_data(self, d):
        """What the wizard needs: panels (without key), groups, channels and the servers for editing."""
        bot = self.bot
        channels = d["channels"]
        paths = self.paths(channels)
        spacer = games_spacer(channels)
        ranks = set(self.rank_icons())
        groups, rank_groups = [], []
        for g in d["groups"]:
            n = str(g.get("name") or "")
            if n and n != bot.s["bot_group"] and not is_separator(n):
                (rank_groups if g.get("sgid") in ranks else groups).append(n)
        after_id = {c["cid"]: c for c in channels}
        server = []
        for srv in bot.s["game_servers"]:
            ch = {short: channel_ref(channels, srv.get(k)) or "0" for short, k in CH_NAMES.items()}
            # Where the channels are now: above the first existing one. Top level with spacer means “below the spacer”.
            pid = next((after_id[c].get("pid", "0") for c in ch.values() if c in after_id), None)
            if ch["status"] in after_id:
                pid = after_id[ch["status"]].get("pid", "0")
            parent = "spacer" if spacer and pid in (None, "0") else (pid or "0")
            status = after_id.get(ch["status"])
            server.append({
                "name": str(srv.get("name") or ""), "game": str(srv.get("game") or "steam"),
                "address": str(srv.get("address") or ""), "control": srv.get("control") or "status",
                "panel": srv.get("panel") or "", "panel_server_id": str(srv.get("panel_server_id") or ""),
                "script_url": str(srv.get("script_url") or ""), "script_key": bool(srv.get("script_key")),
                "ch": ch, "parent": parent, "start_all": bool(srv.get("start_all", not srv.get("allowed_groups"))),
                "groups": [str(g) for g in srv.get("allowed_groups") or []],
                "pause": minutes(srv.get("lock_minutes", 5)), "scan_lan": bool(srv.get("scan_lan")),
                "title": status.get("channel_name", "") if status else ""})
        return {"panels": [panel_short(p) for p in bot.s["panels"]], "server": server, "groups": groups,
                "ranks": rank_groups, "channels": [[cid, p] for cid, p in paths.items()], "spacer": bool(spacer),
                "spacer_name": PARENT_CHANNEL}

    # --- Save ---

    def change_game_servers(self, raw):
        """Create, change and delete game servers, connect and remove panels. Admin only."""
        def field(name, length=100):
            return (raw.get(name) or [""])[0].strip()[:length]

        s = self.bot.s
        op = field("op")
        if op in ("panel_new", "change_panel", "delete_panel"):
            text, ok = self.change_panel(op, field)
            if not ok:
                return text  # nothing changed, nothing to save
        else:
            items = list(s["game_servers"])
            old = field("old")
            previous = next((x for x in items if str(x.get("name") or "") == old), None) if old else None
            if old and previous is None:
                return tr("This game server no longer exists.")
            if op == "delete" and previous is not None:
                error = self.delete_channels(previous) if field("delete_channels") else ""
                items.remove(previous)
                self.bot.games.pop(old, None)
                text = tr("Game server {old} deleted.", old=old) + error
            elif op == "save":
                new, error = self.game_from_form(field, raw, previous, items)
                if error:
                    return error
                name = new["name"]
                choice = {k: field(k, 20) for k in GAME_CHANNELS}
                if new["control"] == "status":  # without control no start, restart and stop channels
                    choice.update({k: "0" for k in GAME_CHANNELS if k != "status_channel_id"})
                # With “Create new” the new channel replaces the previous one, which is deleted afterwards.
                channels = (self.bot.snapshot or {}).get("channels", [])
                replaced = {k: channel_ref(channels, previous.get(k)) for k in GAME_CHANNELS
                           if previous is not None and choice[k] == "new" and channel_ref(channels, previous.get(k))}
                if any(v not in ("", "0") for v in choice.values()):
                    if self.bot.q is None:
                        return tr("To create the channels the bot has to be connected to the TS server.")
                    try:
                        choice, changed = self.sort_channels(name, field("parent", 20) or "0", choice)
                    except QueryError as err:
                        return tr("I could not create or move the channels: {error}", error=err)
                    except (OSError, ValueError) as err:
                        return tr("TS server not reachable: {error}", error=err)
                    old_ones = [cid for k, cid in replaced.items() if cid != choice.get(k)]
                    if old_ones:
                        changed += self.delete_channel_ids(old_ones, tr("The old channels are deleted."))
                else:
                    changed = ""
                for k, v in choice.items():
                    new[k] = int(v) if v.isdigit() else 0
                if previous is not None:
                    items[items.index(previous)] = new
                    if old != name:
                        self.bot.games.pop(old, None)
                else:
                    items.append(new)
                self.bot.status_time = 0  # query right away and rename the status channel
                text = tr("Game server {name} saved.", name=name) + changed
            else:
                return tr("Unknown action.")
            # New list instead of changing the old one, so the bot never sees a half-changed one.
            s["game_servers"] = items
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    def game_from_form(self, field, raw, previous, items):
        """Checks the fields of the wizard. Returns (record, "") or (None, error text)."""
        s = self.bot.s
        name = field("name", 24)
        if not re.fullmatch(r"[^\x00-\x1f]{1,24}", name):
            return None, tr("Please enter a name (at most 24 characters).")
        if any(x is not previous and str(x.get("name") or "").lower() == name.lower() for x in items):
            return None, tr("A game server “{name}” already exists.", name=name)
        game, control, address = field("game"), field("control"), field("address")
        if game not in GAME_KINDS:
            return None, tr("I don't know this game.")
        if control not in CONTROLS:
            return None, tr("Please choose who starts and stops the server.")
        if game == "other":
            address = ""
        if address and not re.fullmatch(r"[A-Za-z0-9.-]+:\d{1,5}", address):
            return None, tr("Please write the address as IP:port, e.g. 203.0.113.10:15637.")
        if control == "status" and not address:
            return None, (tr("Without a panel or script the bot needs the address, otherwise it sees nothing.") if game != "other"
                          else tr("With “Other game” it needs a panel or a script, otherwise there is nothing to "
                                  "show."))
        new = dict(previous or {})
        for old_field in ("panel", "panel_server_id", "script_url", "script_key", "kinetic_server_id"):
            new.pop(old_field, None)
        if control == "panel":
            panel, sid = field("panel", 40), field("panel_server_id", 40)
            if self.bot.panel_entry(panel) is None:
                return None, tr("This panel is not connected.")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid):
                return None, tr("Please choose a server from the panel (the server ID consists of letters and "
                                "digits).")
            new.update(panel=panel, panel_server_id=sid)
        elif control == "script":
            url, key = field("script_url", 200), field("script_key", 200)
            if not re.fullmatch(r"https://[\x21-\x7e]{4,192}", url):
                return None, tr("The script address has to start with https://, without spaces.")
            if key and not re.fullmatch(r"[\x21-\x7e]{1,200}", key):
                return None, tr("The key contains invalid characters, e.g. a space.")
            # The saved key only stays with the same address. Otherwise it could be sent to another one.
            if not key and previous is not None and previous.get("script_url") == url:
                key = str(previous.get("script_key") or "")
            if not key:
                return None, tr("Please enter the key for the script (always new with a new address).")
            new.update(script_url=url, script_key=key)
        groups = [g[:100] for g in raw.get("allowed_groups", [])[:60] if g.strip()]
        lock = minutes(field("lock_minutes").replace(",", "."))
        new.update(name=name, game=game, address=address, control=control, start_all=field("start_all") == "1",
                   allowed_groups=[] if field("start_all") == "1" else groups,
                   lock_minutes=int(lock) if lock.is_integer() else lock,
                   # Search the internal network: only the drawer has the switch, the wizard keeps what was set.
                   scan_lan=field("scan_lan") == "1" if field("scan_lan_shown") else bool((previous or {}).get("scan_lan")))
        return new, ""

    # --- Panels (Admin → Connection and the wizard) ---

    def change_panel(self, op, field):
        """Connect a panel, change key or address, remove. Returns (message, whether something changed)."""
        panels = self.bot.s["panels"]
        if op == "panel_new":
            p, error = self.check_panel(field("name", 24), field("api_url", 200), field("api_key", 300))
            if error:
                return error, False
            panels.append(p)
            return tr("Panel {name} connected.", name=p["name"]), True
        p = self.bot.panel_entry(field("id", 40))
        if p is None:
            return tr("This panel no longer exists."), False
        # The key controls all servers of the panel account: change and remove only with the own password.
        if not self.confirm_password(field("password", 200)):
            log(tr_bot("Website: {name} entered a wrong password for panel {panel}.", name=self.account["name"], panel=p.get("name")))
            return tr("Your password is wrong. Nothing changed."), False
        if op == "delete_panel":
            user = [str(x.get("name")) for x in self.bot.s["game_servers"]
                      if x.get("control") == "panel" and x.get("panel") == p["id"]]
            if user:
                return tr("The panel still controls {users}. Choose something else there first.", users=', '.join(user)), False
            panels.remove(p)
            return tr("Panel {name} removed.", name=p.get("name")), True
        # The saved key only stays with the same address. Otherwise it would be sent to the new one.
        old_url = str(p.get("api_url") or "").rstrip("/")
        url = field("api_url", 200).rstrip("/") or old_url
        key = field("api_key", 300)
        if not key:
            if url != old_url:
                return tr("Please enter the API key again when changing the panel address."), False
            key = str(p.get("api_key") or "")
        new, error = self.check_panel(p.get("name"), url, key, p["id"])
        if error:
            return error, False
        p.update(api_url=new["api_url"], api_key=new["api_key"])
        return tr("Panel {name} saved.", name=p.get("name")), True

    def check_panel(self, name, url, key, panel_id=None):
        """Checks the details and whether the panel answers with the key. Returns (panel, "") or (None, error)."""
        url = str(url or "").strip().rstrip("/")
        if panel_id is None:
            if not re.fullmatch(r"[^\x00-\x1f]{1,24}", str(name or "")):
                return None, tr("Please enter a name for the panel (at most 24 characters).")
            if any(str(x.get("name") or "").lower() == name.lower() for x in self.bot.s["panels"]):
                return None, tr("A panel “{name}” already exists.", name=name)
        if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d{1,5})?(/[\x21-\x7e]*)?", url):
            return None, tr("The address has to start with https://, e.g. https://panel.example.org.")
        if not re.fullmatch(r"[\x21-\x7e]{8,300}", key or ""):
            return None, tr("Please enter the key (without spaces).")
        try:
            Panel(url, key).server_list()
        except (OSError, ValueError) as err:
            return None, tr("The panel does not answer properly: {error}", error=error_text(err))
        if panel_id is None:
            basis = "kinetic" if is_kinetic(url) else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "panel"
            panel_id, n = basis, 2
            while self.bot.panel_entry(panel_id) is not None:
                panel_id, n = f"{basis}-{n}", n + 1
        return {"id": panel_id, "name": name, "api_url": url, "api_key": key}, ""

    # --- Checks for the wizard (answer as JSON) ---

    def games_query(self, raw):
        """Questions of the wizard: servers in the panel, check address, test script, connect panel. Admin only."""
        def field(name, length=100):
            return (raw.get(name) or [""])[0].strip()[:length]

        op = field("op")
        if not CHECK.acquire(blocking=False):
            return {"ok": False, "text": tr("A check is already running. Please wait a moment.")}
        try:
            if op == "server_list":
                p = self.bot.panel_entry(field("panel", 40))
                if p is None:
                    return {"ok": False, "text": tr("This panel is not connected.")}
                try:
                    return {"ok": True, "server": Panel(str(p.get("api_url") or ""), str(p.get("api_key") or "")).server_list()}
                except (OSError, ValueError) as err:
                    return {"ok": False, "text": tr("The list did not come: {error} You can also enter the server ID "
                                                    "by hand.", error=error_text(err))}
            if op == "address":
                return self.test_address(field("game"), field("address"))
            if op == "script":
                url, key = field("script_url", 200), field("script_key", 200)
                old = next((x for x in self.bot.s["game_servers"] if str(x.get("name") or "") == field("old")), None)
                if not key and old is not None and old.get("script_url") == url:
                    key = str(old.get("script_key") or "")
                if not re.fullmatch(r"https://[\x21-\x7e]{4,192}", url):
                    return {"ok": False, "text": tr("https only. Otherwise the key would travel unencrypted.")}
                if not key:
                    return {"ok": False, "text": tr("Please enter the key first.")}
                start = time.time()
                try:
                    condition = Script(url, key).condition(field("name", 24) or "Test")
                except (OSError, ValueError) as err:
                    return {"ok": False, "text": tr("No suitable answer: {error}", error=error_text(err))}
                ms = int((time.time() - start) * 1000)
                word = {"running": tr("is running"), "starting": tr("is starting"), "stopping": tr("is stopping")}.get(condition, tr("is off"))
                return {"ok": True, "text": tr("Answer in {ms} ms, the server {word}", ms=ms, word=word)}
            if op == "panel_new":
                p, error = self.check_panel(field("name", 24), field("api_url", 200), field("api_key", 300))
                if error:
                    return {"ok": False, "text": error}
                self.bot.s["panels"].append(p)
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return {"ok": False, "text": tr("Could not save in manage.json: {error}", error=err)}
                event(tr_bot("Website ({name}): Panel {panel} connected.", name=self.account["name"], panel=p["name"]))
                return {"ok": True, "panel": panel_short(p), "server": Panel(p["api_url"], p["api_key"]).server_list()}
            return {"ok": False, "text": tr("Unknown question.")}
        finally:
            CHECK.release()

    def test_address(self, game, address):
        if game not in GAMES:
            return {"ok": False, "text": tr("There is no player count for this game.")}
        if not re.fullmatch(r"[A-Za-z0-9.-]+:\d{1,5}", address) or not address_ok(address):
            return {"ok": False, "text": tr("Please write it as IP:port, e.g. 203.0.113.10:15637.")}
        query_res, search = GAMES[game]
        start = time.time()
        try:
            online, maximum = query_res(address)
            return {"ok": True, "text": tr("Answers: {online} of {max} players, {ms} ms", online=online, max=maximum,
                                           ms=int((time.time() - start) * 1000))}
        except (OSError, ValueError):
            pass
        # Like the bot itself: on the same machine the public address is often not reachable, then search internally.
        port = int(address.rpartition(":")[2])
        found = search(port) if 0 < port < 65536 else None
        if found:
            # Taken over only because the admin asked for this test: the wizard puts the internal address into the field.
            return {"ok": True, "address": f"{found}:{port}",
                    "text": tr("No answer at that address, but on the internal network at {found}:{port}. The field "
                               "now has this address. On a shared host, check that it is really your server.",
                               found=found, port=port)}
        return {"ok": False, "text": tr("No answer. Is the query port right? If the server is off right now, it "
                                        "doesn't answer either.")}

    def create_channel(self, title, parent, before=None):
        """Creates a permanent channel under parent (before: right below this channel) and returns its ID."""
        values = {"channel_name": title[:40], "cpid": parent, "channel_flag_permanent": 1}  # TS does not allow more than 40
        if before:
            values["channel_order"] = before
        answer = self.bot.q.cmd("channelcreate", values)
        cid = str((answer or [{}])[0].get("cid") or "")
        if not cid.isdigit():
            raise ValueError(tr("the TS server returned no channel ID"))
        self.bot.channel_itself.add(cid)
        log(tr_bot("Channel “{name}” created (ID {cid}).", name=title[:40], cid=cid))
        return cid

    def sort_channels(self, name, parent, choice):
        """
        Makes sure the status channel is under parent and the start, restart and stop channels below it (without status
        channel directly under parent), each in this order. "new" gets created (if there is already one with the same
        name there, that one is taken), existing channels are moved there. parent "spacer" means: top level, right
        behind the game servers below the spacer “Gameserver”. parent "new" first creates the parent channel
        “Gameserver”. Returns (choice with channel IDs, text for the message).
        """
        names = {"status_channel_id": tr_bot("⚪ {name}: checking", name=name),
                 "start_channel_id": tr_bot("▶ Start {name}", name=name),
                 "restart_channel_id": tr_bot("🔄 Restart {name}", name=name),
                 "stop_channel_id": tr_bot("⏹ Stop {name}", name=name)}
        channels = (self.bot.snapshot or {}).get("channels", [])
        notice = []
        is_about = parent == "new" or parent == find_channel(channels, PARENT_CHANNEL)
        previously = {}   # target channel -> channel last sorted in there
        if parent == "spacer":
            spacer, parent = games_spacer(channels), "0"
            if spacer:
                previously["0"] = self.behind_spacer(channels, spacer)
        elif parent == "new":
            parent = find_channel(channels, PARENT_CHANNEL)
            if parent is None:
                parent = self.create_channel(PARENT_CHANNEL, "0")
                notice.append(f"Channel „{PARENT_CHANNEL}“ angelegt.")
        elif not parent.isdigit():
            parent = "0"  # the TS server itself refuses an unknown channel
        choice = dict(choice)
        created = moved = 0
        for k in GAME_CHANNELS:
            v = choice.get(k, "")
            status = choice.get("status_channel_id", "")
            target = status if k != "status_channel_id" and status.isdigit() and status != "0" else parent
            if v == "new":
                title = names[k][:40]
                cid = next((c["cid"] for c in channels if c.get("pid") == target and c.get("channel_name") == title), None)
                if cid is None:
                    cid = self.create_channel(title, target, previously.get(target))
                    created += 1
            elif v.isdigit() and v != "0":
                cid = v
                channel = next((c for c in channels if c["cid"] == cid), None)
                if channel is not None and channel.get("pid") != target and cid != target:
                    values = {"cid": cid, "cpid": target}
                    if previously.get(target):
                        values["order"] = previously[target]
                    self.bot.q.cmd("channelmove", values)
                    moved += 1
            else:
                continue
            choice[k], previously[target] = cid, cid
        for count, word in ((created, "created"), (moved, "moved")):
            if count:
                notice.append(f"{count} Channel{'s' if count > 1 else ''} {word}.")

        # Make editable for admins and set the gameserver icon. These are many commands, so slowly in the background,
        # otherwise the flood protection of the TS server slows down the whole bot. The bot does not touch foreign
        # parent channels (e.g. “Uploads”).
        jobs = [parent] if is_about else []
        jobs += [choice[k] for k in GAME_CHANNELS if choice.get(k, "").isdigit() and choice[k] != "0"]
        threading.Thread(target=self.bot.set_up_channels, args=(jobs, GAMESERVER_ICON, True), daemon=True).start()
        notice.append(tr("The bot sets icons and permissions within the next half minute."))
        return choice, "".join(" " + m for m in notice)

    def behind_spacer(self, channels, spacer):
        """
        Behind which channel a new game server goes below the spacer: behind the last status channel already there,
        otherwise right behind the spacer. channel_order on the TS server is the channel above.
        """
        top = [c for c in channels if c.get("pid", "0") == "0"]
        status = {channel_ref(channels, s.get("status_channel_id")) for s in self.bot.s["game_servers"]} - {None}
        anchor = spacer
        if any(c.get("channel_order") for c in top):
            after = {c.get("channel_order"): c["cid"] for c in top}
            for _ in top:  # at most this often, in case the order ever points in a circle
                if after.get(anchor) not in status:
                    break
                anchor = after[anchor]
        else:  # without channel_order: the order of the list
            ids = [c["cid"] for c in top]
            for cid in ids[ids.index(spacer) + 1:]:
                if cid not in status:
                    break
                anchor = cid
        return anchor

    def set_up_button(self, choice):
        """
        Own rooms on: makes sure the button channel is the first channel under choice (path of a channel or "0" for the
        top level) and is named as set. The rooms are created inside it as sub-channels. The bot deletes the old area
        “Own rooms” (earlier the rooms were next to the button) when it is empty. Own rooms off: deletes the button
        channel, so nobody joins it in vain. The bot sets up permissions and the channel group “Room owner” afterwards
        in the background. Returns a text for the message.
        """
        r = self.bot.s["rooms"]
        q = self.bot.q
        channels = (self.bot.snapshot or {}).get("channels", [])
        button = channel_ref(channels, r.get("button_cid"))
        if not r.get("active"):
            if not button:
                return ""
            q.cmd("channeldelete", {"cid": button, "force": 1})
            r["button_cid"] = 0
            return tr(" The button channel is deleted. The bot deletes open rooms as soon as they are empty.")
        notice = ""
        if choice == "0" or not choice and r.get("parent") == "":
            parent = "0"
            r["parent"] = ""
        else:
            parent = find_channel(channels, choice or r.get("parent"))
            if parent is None:
                raise ValueError(tr("the channel “{choice}” does not exist", choice=choice or r.get('parent')))
            r["parent"] = choice or r.get("parent")
        name = r["button"]
        if not button:  # maybe it exists already, just without a saved ID
            button = next((c["cid"] for c in channels if c.get("pid") == parent and c.get("channel_name") == name), None)
        channel = next((c for c in channels if c["cid"] == button), None)
        if channel is None:
            button = self.create_channel(name, parent, "0")  # channel_order 0: at the very top
            notice += " Knopf-Channel angelegt."
        else:
            if channel.get("pid") != parent:
                q.cmd("channelmove", {"cid": button, "cpid": parent, "order": 0})
                channel["pid"] = parent
                notice += " Knopf-Channel verschoben."
            if channel.get("channel_name") != name:
                q.cmd("channeledit", {"cid": button, "channel_name": name})
                notice += " Knopf-Channel umbenannt."
        r["button_cid"] = int(button)
        area = find_channel(channels, ROOM_AREA)
        if area and area != parent and not any(c.get("pid") == area and c["cid"] != button for c in channels) \
                and not any(c["cid"] == area for c in (self.bot.snapshot or {}).get("clients", [])):
            try:
                q.cmd("channeldelete", {"cid": area, "force": 0})
                notice += tr(" Deleted the empty section “{room_section}”.", room_section=ROOM_AREA)
            except QueryError as err:
                log(tr_bot("Own rooms: Could not delete the old section “{name}”: {error}", name=ROOM_AREA, error=err))
        threading.Thread(target=self.bot.set_up_room, args=([button],), daemon=True).start()
        return notice + tr(" The bot sets permissions and the group “{owner_group}” within the next half minute.", owner_group=OWNER_GROUP)

    def delete_channels(self, srv):
        """Deletes the channels of a game server in TeamSpeak. Returns a hint in case something didn't work."""
        if self.bot.q is None:
            return tr(" I could not delete the channels because the bot is not connected to the TS server.")
        channels = (self.bot.snapshot or {}).get("channels", [])
        cids = [channel_ref(channels, srv.get(k)) for k in GAME_CHANNELS]
        return self.delete_channel_ids([c for c in cids if c], tr("The channels are deleted."))

    def delete_channel_ids(self, cids, success):
        """
        Deletes channels in TeamSpeak (even if someone is inside). cids in the order status, start, restart, stop:
        deleted from the back, so sub-channels go before their status channel.
        """
        error = []
        for cid in reversed(cids):
            try:
                self.bot.q.cmd("channeldelete", {"cid": cid, "force": 1})
                log(tr_bot("Channel /{cid} deleted.", cid=cid))
            except QueryError as err:
                if err.code != 768:  # 768 “invalid channelID”: was already gone with its parent channel
                    error.append(f"/{cid} ({err})")
            except (OSError, ValueError) as err:
                error.append(f"/{cid} ({err})")
        return tr(" I could not delete these channels: {error}.", error=', '.join(error)) if error else " " + success
