"""The bot cycle: AFK, music bot, welcome, game servers, ranks, own rooms and setting permissions."""

import collections
import contextlib
import math
import threading
import time

from .common import (
    load_data, save_data, event, GROUPS_SECONDS, SHORT_SECONDS, log, minutes, CYCLE_SECONDS,
    save_settings,
    SAVE_SECONDS, STATUS_SECONDS, WAIT_STATUS_SECONDS, SEARCH_SECONDS, WAIT_WITHOUT_SERVER
)
from .permissions import OWNER_GROUP, OWNER_PERMISSIONS, ALWAYS, ROOM_KICK_POWER, PROTECTION_ONLY_BOT, grants_admin
from .query import sender_ip, find_server, patient, new_groups_id, Query, QueryError
from .games import Panel, Script, SetupError, GAME_KINDS, GAMES
from .helpers import (
    afk_channel, channel_path, channel_ref, BLOCK_CHANNEL, find_channel, icon_value, is_spacer, num, rank_group_name
)
from .icons import ICONS
from .trap import Bait
from . import twitch
from .i18n import all_translations, tr_bot


class Bot(Bait):
    def __init__(self, settings):
        self.s = settings
        self.q = None
        self.groups = {}            # sgid -> name
        self.groups_time = 0
        self.groups_fresh = False  # fetched once already since the bot connected?
        self.groups_state = None    # groups with members and server info, for the website
        self.admin_groups = None    # sgids of groups that can change the server (None = not checked yet)
        self.admin_groups_checked = (0, ())   # point in time and sgids of the last check
        self.snapshot = None            # last list of people and channels, for the website
        self.is_known = None         # clids already greeted or already present
        self.afk_moved = {}     # clid -> (previous channel, point in time)
        self.away_since = {}      # clid -> point in time
        self.music_alone_since = None
        self.music_still_since = None
        self.music = None            # what the music bot is doing right now, for the website
        self.status_time = 0
        self.cycle_time = 0          # when the last full cycle started
        self.commands_running = set()  # game servers with a command to the panel running right now
        self.games = {}             # server name -> last snapshot (condition, online, max, host, ...)
        self.last_channel = {}    # clid -> channel before the control channel
        self.lock = {}             # server name -> point in time of the last start
        self.wait = {}             # server name -> (clid, name, point in time): who is waiting for the start
        self.warnings = set()
        self.tag = time.strftime("%Y-%m-%d")
        self.history = []            # (point in time, people online) of today, one value per minute
        self.today = {}              # cldbid -> {"name", "came", "last_seen", "seconds"}: who was here today
        self.present = None         # clid -> name, to notice coming and going
        self.permissions = None           # last read permissions of all groups, for the website
        self.permissions_job = None       # {"title", "opened"} while permission changes run in the background
        self.permissions_queue = collections.deque()  # (commands, title) the bot still sends to the TS server
        self.permissions_lock = threading.Lock()
        self.permissions_error = None    # text when a change did not arrive: then the display is no longer right
        self.channel_permissions = None     # last read channel permissions, for the website (Channels page)
        self.read_job = None         # {"snapshot"} while the channel permissions are read in the background
        self.read_error = None      # why the last reading of the channel permissions did not work
        self.channel_ids = None      # known channels, to notice new ones
        self.channel_itself = set()  # channels the website created (game servers, button): no template
        self.wait_channel = set()  # new channels that get the template in the next cycle
        self.last_cycle = 0
        self.data = load_data()   # online times and own rooms, across restarts (data.json)
        self.data_time = time.time()
        self.rank_error = {}        # cldbid -> point in time when giving the rank failed (don't retry every 5 seconds)
        self.empty_since = {}          # channel ID of an own room -> since when it is empty
        self.room_previous = {}        # clid -> channel before the button channel
        self.chat_lock = threading.Lock()  # for channel_message
        # connection to the TS server, for the website: connected or not, since when, why not, with which address
        self.connection = {"connected": False, "since": time.time(), "reason": tr_bot("Not connected yet."), "address": ""}
        self.alarm = threading.Event()  # wakes the main loop earlier, e.g. after a new address
        self.wechsel = False             # new address entered: reconnect
        self.ts_icon_ids = None          # IDs of the own icons in TeamSpeak, as soon as the rank wizard read them
        self.ts_icons_all = False       # whether these are all (file list) or only the used ones (TS6 Web Query)
        self.rank_job = None             # {"snapshot"} while the bot sets up the rank groups
        self.groups_wizard = None    # {"items", "i", "result"} while the group wizard is open
        self.twitch_api = twitch.Twitch()
        self.twitch_time = 0             # when Twitch was asked last
        self.twitch_now = threading.Event()  # from the website: check right away, not only after the interval
        self.twitch_last = {}          # login -> stream ID from the last query since the start (memory only)
        self.twitch_state = {"time": 0, "error": ""}  # for the website
        self.name_time = 0               # when the name of the Web Query (bot_name) was checked last
        self.name_state = None           # {"ok", "name", "reason"}: whether the name applies, for the website
        self.known = None             # {"time", "items", "error"}: everyone who was ever here (Groups → “+”)
        self.known_job = False        # whether the website is fetching the list right now
        self.own_ip = None            # with which address the bot arrives at the TS server (Admin → Connection)

    def warn_once(self, key, msg):
        if key not in self.warnings:
            self.warnings.add(key)
            log(msg)

    # --- Helpers ---

    def groups_ids(self, names):
        wanted = {str(n).strip().lower() for n in names if str(n).strip()}
        return {sgid for sgid, name in self.groups.items() if name.strip().lower() in wanted}

    def client_groups(self, client):
        return set(filter(None, client.get("client_servergroups", "").split(",")))

    def is_bot(self, client):
        return bool(self.client_groups(client) & self.groups_ids([self.s["bot_group"]]))

    def is_music_bot(self, client):
        """
        By name, because the music bot is not necessarily in the bot group. Part of the name is enough (settings), so
        anyone can look like the music bot: never use this for security decisions (see trap.py).
        """
        name = str(self.s["music_bot"].get("name") or "").strip().lower()
        return bool(name) and name in client.get("client_nickname", "").lower()

    def is_human(self, client):
        return not self.is_bot(client) and not self.is_music_bot(client)

    def ranks_permanent(self, items):
        """
        Rank groups are copies of Guest and inherit that the TS server does not store their members (savedb=0). Then the
        rank is gone after leaving and the bot gives it again at every join. Switch that over once here.
        """
        sgids = {str(st.get("sgid") or "") for st in self.s["ranks"].get("levels") or []}
        for g in items:
            if g.get("sgid") not in sgids or str(g.get("savedb", "1")) != "0":
                continue
            try:
                self.q.cmd("servergroupaddperm", {"sgid": g["sgid"], "permsid": "b_group_is_permanent", "permvalue": 1,
                                                  "permnegated": 0, "permskip": 0})
                g["savedb"] = "1"
                event(tr_bot("Ranks: “{name}” now keeps its members after they leave.", name=g.get('name', '')))
            except QueryError as e:
                self.warn_once(f"rank-permanent-{g['sgid']}", tr_bot("Ranks: Could not make “{name}” permanent "
                                                                     "({error}).", name=g.get('name', ''), error=e))

    def update_groups(self, force=False):
        """Groups, their members and the server info rarely change: only fetch every few minutes."""
        if not force and time.time() - self.groups_time < GROUPS_SECONDS:
            return
        self.groups_time = time.time()
        items = self.q.cmd("servergrouplist")
        self.groups = {g["sgid"]: g.get("name", "") for g in items}
        self.ranks_permanent(items)
        members = {}
        for g in items:
            if g.get("type") == "1":  # 0 are templates, 2 query groups
                try:
                    members[g["sgid"]] = self.q.cmd("servergroupclientlist", {"sgid": g["sgid"]}, flags=("-names",))
                except QueryError:
                    members[g["sgid"]] = []
        try:
            info = (self.q.cmd("serverinfo") or [{}])[0]
        except QueryError:
            info = {}
        self.check_admin_groups(items)
        self.groups_state = {"items": items, "members": members,
                              "servername": info.get("virtualserver_name") or "TeamSpeak",
                              "slots": num(info, "virtualserver_maxclients"),
                              "default": str(info.get("virtualserver_default_server_group") or "")}

    def check_admin_groups(self, items):
        """
        Which server groups can change the server (permissions.grants_admin). Fetched again every 30 minutes or when
        groups were added or removed. If a group can't be checked, it counts as admin group: safe side.
        """
        sgids = tuple(sorted(g["sgid"] for g in items if g.get("type") == "1"))
        last, known = self.admin_groups_checked
        if self.admin_groups is not None and sgids == known and time.time() - last < 1800:
            return
        found = set()
        for sgid in sgids:
            try:
                permissions = {p["permsid"]: p for p in self.q.cmd("servergrouppermlist", {"sgid": sgid},
                                                                   flags=("-permsid",)) if p.get("permsid")}
            except QueryError:
                found.add(sgid)
                continue
            if grants_admin(permissions):
                found.add(sgid)
            self.guard_new_group(sgid, permissions)
        self.admin_groups = found
        self.admin_groups_checked = (time.time(), sgids)

    def may_assign(self, sgid):
        """Whether a friend account may give or take this group: not an admin group and already checked."""
        return self.admin_groups is not None and str(sgid) not in self.admin_groups and \
            str(sgid) in self.admin_groups_checked[1]

    def move(self, client, cid):
        try:
            self.q.cmd("clientmove", {"clid": client["clid"], "cid": cid})
            return True
        except QueryError as e:
            log(tr_bot("Could not move {client_nickname}: {error}", client_nickname=client.get('client_nickname'), error=e))
            return False

    def message(self, client, text):
        if not text:
            return
        try:
            self.q.cmd("sendtextmessage", {"targetmode": 1, "target": client["clid"], "msg": text})
        except QueryError as e:
            log(tr_bot("Could not send {client_nickname} a message: {error}", client_nickname=client.get('client_nickname'), error=e))

    def name_wechseln(self, name):
        """
        Gives the Web Query a display name (instead of “serveradmin”) under which its messages appear in the chat.
        TeamSpeak requires unique names: if the name is taken, the bot takes “Name 2” or “Name 3”. Returns the name that
        applies now. Raises QueryError if the TS server refuses the rename.
        """
        error = None
        for n in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
            try:
                self.q.cmd("clientupdate", {"client_nickname": n})
                return n
            except QueryError as e:
                if e.code != 513:   # 513: “nickname is already in use”
                    raise
                error = e
        raise error

    @contextlib.contextmanager
    def acting_as(self, me, name):
        """Only inside chat_lock: another name for one message, then the old one again."""
        old = str(me.get("client_nickname") or "")
        new = None
        if name and name != old:
            try:
                new = self.name_wechseln(name)
            except QueryError as e:
                # The message goes out anyway, just under the previous name.
                self.warn_once(f"name-{e.code}", tr_bot("Could not change the Web Query name to “{name}” ({error}). "
                                                        "Messages come from “{old}”.", name=name, error=e, old=old or 'serveradmin'))
        try:
            yield
        finally:
            if new and old:
                try:
                    self.q.cmd("clientupdate", {"client_nickname": old})
                except QueryError:
                    self.name_time = 0   # check_bot_name sets the general name again right away

    def channel_message(self, cid, text, name=None):
        """
        Writes into the chat of a channel. A query connection always writes into the channel it sits in itself, the TS
        server ignores the channel ID of sendtextmessage. That's why the Web Query moves into the channel briefly and
        back again afterwards (TS6 Manager does the same). With name it writes under this name instead of its general
        one (bot_name). Raises QueryError if the TS server refuses any of it.
        """
        with self.chat_lock:  # bot and website must not move the Web Query around at the same time
            me = (self.q.cmd("whoami") or [{}])[0]
            clid, previous = str(me.get("client_id") or ""), str(me.get("client_channel_id") or "")
            if not clid:
                raise QueryError(0, tr_bot("whoami returns no client ID of its own"))
            with self.acting_as(me, name):
                if previous != str(cid):
                    self.q.cmd("clientmove", {"clid": clid, "cid": cid})
                try:
                    self.q.cmd("sendtextmessage", {"targetmode": 2, "target": cid, "msg": text})
                finally:
                    if previous and previous != str(cid):
                        try:
                            self.q.cmd("clientmove", {"clid": clid, "cid": previous})
                        except QueryError:
                            pass  # then it just stays in the channel, invisible and without consequences

    def check_bot_name(self):
        """
        Sets the general name of the Web Query (bot_name) and checks with whoami whether it really applies. Runs after
        connecting and then every few minutes (if the TS server restarts, it is called “serveradmin” again otherwise).
        """
        name = str(self.s.get("bot_name") or "").strip()
        if not name:
            self.name_state = None
            return
        with self.chat_lock:
            now = str(((self.q.cmd("whoami") or [{}])[0]).get("client_nickname") or "")
            if now in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
                self.name_state = {"ok": True, "name": now}
                return
            try:
                self.name_wechseln(name)
                now = str(((self.q.cmd("whoami") or [{}])[0]).get("client_nickname") or "")
            except QueryError as e:
                self.name_state = {"ok": False, "name": now, "reason": tr_bot("The TS server refuses: {error}", error=e)}
                self.warn_once(f"botname-{e.code}", tr_bot("Could not change the Web Query name to “{name}” "
                                                           "({error}).", name=name, error=e))
                return
        if now in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
            if now != name:
                log(tr_bot("The name “{name}” is already taken, the Web Query is now called “{current}”.", name=name, current=now))
            self.name_state = {"ok": True, "name": now}
        else:
            # Accepted but not applied: then this TS version does not keep the name via the Web Query.
            self.name_state = {"ok": False, "name": now, "reason": tr_bot("The TS server accepts the name but does "
                                                                           "not keep it.")}
            self.warn_once("botname-gone", tr_bot("After renaming, the Web Query is still called “{current}”. This TS "
                                                 "version apparently does not keep names set via the Web Query.", current=now))

    def announce(self, client, text):
        """
        Writes into the chat of the channel the person is in right now. If the TS server doesn't allow that, privately.
        """
        try:
            self.channel_message(client["cid"], text)
            return
        except QueryError as e:
            self.warn_once("channel-chat", tr_bot("Writing to the channel chat does not work ({error}). "
                                                  "Announcements come as private messages instead.", error=e))
        self.message(client, text)

    def backup_data(self):
        self.data_time = time.time()
        try:
            save_data(self.data)
        except OSError as e:
            self.warn_once("data", tr_bot("Could not save data.json: {error}", error=e))

    # --- Main loop ---

    def connect_new(self):
        """From the website, after a new address: reconnect right away, not only after the pause."""
        self.wechsel = True
        self.alarm.set()

    def pause(self, seconds):
        self.alarm.wait(seconds)
        self.alarm.clear()

    def disconnected(self, reason):
        if self.connection["connected"]:
            self.connection = {"connected": False, "since": time.time(), "reason": reason, "address": ""}
        else:
            self.connection["reason"] = reason

    def run(self):
        # What can take long runs alongside, so the bot still notices right away when someone joins a channel.
        threading.Thread(target=self.background, daemon=True).start()
        threading.Thread(target=self.twitch_loop, daemon=True).start()
        while True:
            if self.wechsel:
                self.wechsel = False
                if self.q is not None:
                    log(tr_bot("New TS server address saved, reconnecting."))
                    self.disconnected(tr_bot("Connecting to the new address …"))
                self.q = None
                self.snapshot = None
            if self.q is None:
                self.q, reason = find_server(self.s)
                if self.q is None:
                    self.disconnected(reason)
                    self.pause(WAIT_WITHOUT_SERVER)
                    continue
                log(tr_bot("Connected to the TS server {server}.", server=self.q))
                self.own_ip = sender_ip(self.q.host, self.q.port)
                if self.own_ip:
                    log(tr_bot("The bot reaches the TS server from address {own_ip}. Against “client is flooding”, "
                               "add this address as its own line to query_ip_allowlist.txt of the TS server and "
                               "restart the TS server.", own_ip=self.own_ip))
                self.connection = {"connected": True, "since": time.time(), "reason": "", "address": str(self.q)}
                self.is_known = None
                self.present = None
                self.channel_ids = None
                self.groups_time = 0
                self.groups_fresh = False
                self.name_time = 0   # set the name right away
            try:
                if self.snapshot is None or time.time() - self.cycle_time >= CYCLE_SECONDS:
                    self.cycle_time = time.time()
                    self.cycle()
                else:
                    self.short()
            except QueryError as e:
                if e.code == 524:  # "client is flooding": too many commands
                    log(tr_bot("The TS server is throttling the bot (error 524: too many requests). Pausing for a "
                               "minute, then it asks more slowly. The allowlist is faster: add {own_ip} as its own "
                               "line to query_ip_allowlist.txt of the TS server and restart it.", own_ip=self.own_ip or tr_bot('the bot’s address')))
                    time.sleep(60)
                else:
                    log(tr_bot("Error from the TS server: {error}", error=e))
            except (OSError, ValueError) as e:
                log(tr_bot("Lost the connection to the TS server ({error}).", error=e))
                if isinstance(e, ConnectionResetError):
                    log(tr_bot("The TS server refused the connection, probably a ban for too many requests. It lasts "
                               "a few minutes. Restarting the TS server lifts it right away."))
                self.q = None
                self.snapshot = None
                self.disconnected(tr_bot("Connection lost ({error}).", error=e))
                self.pause(WAIT_WITHOUT_SERVER)
                continue
            # If the TS server slows down (Query.GAP gets bigger), the bot checks less often accordingly.
            self.pause(max(SHORT_SECONDS, Query.GAP * 2))

    def background(self):
        """Query groups and game servers. That can take long with servers that are off, so not in the cycle."""
        while True:
            time.sleep(1)
            snapshot = self.snapshot
            if self.q is None or not snapshot:
                continue
            try:
                self.update_groups()
                if time.time() - self.name_time >= GROUPS_SECONDS:
                    self.name_time = time.time()
                    self.check_bot_name()
                interval = WAIT_STATUS_SECONDS if self.wait else STATUS_SECONDS
                if self.s["game_servers"] and time.time() - self.status_time > interval:
                    self.status_time = time.time()
                    self.game_servers(snapshot["clients"], snapshot["channels"])
            except QueryError as e:
                log(tr_bot("Error from the TS server: {error}", error=e))
                if e.code == 524:
                    time.sleep(60)
            except (OSError, ValueError, AttributeError):
                pass  # connection gone: the main loop notices and reports that.
            except Exception as e:  # otherwise the status of the game servers would stand still until the next restart
                log(tr_bot("Error while querying groups and game servers: {error}", error=repr(e)))

    # --- Twitch live announcements ---

    def twitch_loop(self):
        """Own thread: a slow answer from Twitch holds up neither the cycle nor the game servers."""
        while True:
            now = self.twitch_now.wait(5)
            self.twitch_now.clear()
            t = self.s["twitch"]
            interval = min(twitch.INTERVAL_MAX, max(twitch.INTERVAL_MIN, minutes(t.get("interval"))))
            if not t.get("active") or (not now and time.time() - self.twitch_time < interval):
                continue
            # Don't ask without TS server: otherwise someone would go live without an announcement.
            if self.q is None or not self.snapshot:
                continue
            self.twitch_time = time.time()
            try:
                self.check_twitch()
            except Exception as e:
                self.twitch_state = {"time": time.time(), "error": tr_bot("Unexpected error: {error}", error=repr(e))}
                log(tr_bot("Twitch: unexpected error {error}", error=repr(e)))

    def check_twitch(self):
        """
        Asks Twitch about all entered streamers (one request) and announces who went live since last time. data.json
        holds per streamer the stream ID already announced: after a restart there is no second announcement for a
        running stream. Whoever is new in the list is only remembered the first time.
        """
        t = self.s["twitch"]
        logins = list(dict.fromkeys(filter(None, map(twitch.login_clean, t.get("streamer") or []))))
        try:
            live = self.twitch_api.live(str(t.get("client_id") or "").strip(),
                                        str(t.get("client_secret") or "").strip(), logins)
        except (twitch.TwitchError, OSError, ValueError) as e:
            reason = str(e) if isinstance(e, twitch.TwitchError) else tr_bot("Twitch not reachable ({error})", error=e)
            if reason != self.twitch_state.get("error"):
                log(f"Twitch: {reason}")
            self.twitch_state = {"time": time.time(), "error": reason}
            return
        if self.twitch_state.get("error"):
            log(tr_bot("Twitch: Requests work again."))
        now = time.time()
        old = self.data.get("twitch") or {}
        new = {}
        for login in logins:
            st = dict(old.get(login) or {})
            stream = live.get(login)
            previous_live = self.twitch_last.get(login)
            if stream is None:
                if not st.get("offline_since"):
                    st["offline_since"] = now
                st["live"] = False
                self.twitch_last.pop(login, None)
                new[login] = st
                continue
            sid = str(stream.get("id") or "")
            st.update(live=True, name=twitch.without_bbcode(stream.get("user_name") or login, 40),
                      title=twitch.without_bbcode(stream.get("title"), 200),
                      game=twitch.without_bbcode(stream.get("game_name"), 60),
                      since=str(stream.get("started_at") or "")[:30])
            if sid and sid != st.get("reported"):
                short_gone = st.get("reported") and now - float(st.get("offline_since") or 0) < twitch.NEW_LIVE_SECONDS
                if login not in old:
                    log(tr_bot("Twitch: {login} is new in the list and already live, noted without announcing.", login=login))
                elif previous_live or short_gone:
                    # New stream ID without a real break (dropout, restart of the stream): no second announcement.
                    pass
                elif not self.report_twitch(login, stream):
                    # Did not arrive: try again next time, so remember it as offline still.
                    st["live"] = False
                    new[login] = st
                    continue
                st["reported"] = sid
            st["offline_since"] = None
            self.twitch_last[login] = sid
            new[login] = st
        # Replace entirely instead of changing: the main loop may be writing data.json right now.
        self.data["twitch"] = new
        if new != old:
            self.data_time = 0   # save in the next cycle
        self.twitch_state = {"time": now, "error": ""}

    def twitch_candidates(self):
        """
        Channels for target "most", the fullest first. Only real people count (no query, no bots, no music bot). Left
        out: spacers, channels with password, full channels, the AFK channel (can be turned off) and the exemptions from
        the settings. On a tie, whoever is higher in the channel list wins.
        """
        t = self.s["twitch"]
        snapshot = self.snapshot or {}
        channels = snapshot.get("channels") or []
        count = collections.Counter(c.get("cid") for c in snapshot.get("clients") or [] if self.is_human(c))
        off = {find_channel(channels, p) for p in t.get("most_exemptions") or []}
        if t.get("most_without_afk", True):
            off.add(afk_channel(channels, self.s["afk"].get("channel")))
        candidates = []
        for i, c in enumerate(channels):
            cid, inside = c.get("cid"), count.get(c.get("cid"), 0)
            if not inside or cid in off or is_spacer(c.get("channel_name", "")) or c.get("channel_flag_password") == "1":
                continue
            places = num(c, "channel_maxclients")
            limited = c.get("channel_flag_maxclients_unlimited") == "0" and "channel_maxclients" in c and places >= 0
            if limited and num(c, "total_clients") >= places:
                continue   # full: the Web Query might still get in, but would take a slot
            candidates.append((-inside, i, cid))
        return [cid for _, _, cid in sorted(candidates)]

    def report_twitch(self, login, stream, test=False):
        """
        Sends the live announcement into a channel chat. The bot does not write into the server chat: the TeamSpeak 6
        client does not show it. Returns what happened (“announced in Community/Streams” or “not announced, …”), or None
        if nothing arrived (then the bot tries again at the next query).
        """
        t = self.s["twitch"]
        text = twitch.notice(t.get("text") or tr_bot("{name} is live now: {link}"), login, stream)
        name = str(t.get("name") or "").strip() or None
        channels = (self.snapshot or {}).get("channels") or []
        try:
            if t.get("target") == "most":
                # If the TS server refuses a channel (permissions, full), try the next fullest, at most three.
                for cid in self.twitch_candidates()[:3]:
                    try:
                        self.channel_message(cid, text, name)
                        where = tr_bot("posted in {channels} (most people were there)", channels=channel_path(channels, cid))
                        break
                    except QueryError as e:
                        log(tr_bot("Twitch: Channel {channels} does not work ({error}), trying the next one.", channels=channel_path(channels, cid), error=e))
                else:
                    # Nobody there or no channel works: into the fixed channel if one is entered and wanted. Otherwise
                    # don't announce, but note it under Activity (the stream then counts as done).
                    fixed = str(t.get("channel") or "").strip() if t.get("fallback", "channel") == "channel" else ""
                    cid = find_channel(channels, fixed) if fixed else None
                    if cid:
                        self.channel_message(cid, text, name)
                        where = tr_bot("posted in {channels} (fixed channel, nobody else was around)", channels=channel_path(channels, cid))
                    elif fixed:
                        where = tr_bot("not posted") + ": " + tr_bot("nobody around, and the fixed channel "
                                                                      "“{fixed}” does not exist", fixed=fixed)
                    else:
                        where = tr_bot("not posted") + ": " + tr_bot("nobody in a suitable channel right now")
            else:
                cid = find_channel(channels, t.get("channel"))
                if not cid:
                    self.warn_once("twitch-channel", tr_bot("Twitch: Channel \"{channel}\" not found.", channel=t.get('channel')))
                    return None
                self.channel_message(cid, text, name)
                where = tr_bot("posted in {channels}", channels=channel_path(channels, cid))
        except QueryError as e:
            # If it keeps refusing, don't write to the console at every attempt.
            self.warn_once(f"twitch-refused-{e.code}", tr_bot("Twitch: The TS server refused the announcement for "
                                                                "{login} ({error}). The bot tries again on every "
                                                                "check.", login=login, error=e))
            return None
        except (OSError, ValueError, AttributeError) as e:  # AttributeError: connection just gone (self.q None)
            log(tr_bot("Twitch: Announcement for {login} not sent, TS server not reachable ({error}).", login=login, error=e))
            return None
        if not test:
            event(tr_bot("Twitch: {user_name} is live, {where}.", user_name=twitch.without_bbcode(stream.get('user_name') or login, 40), where=where))
        return where

    def short(self):
        """Between the cycles only look who is where: button channel and control channels should react right away."""
        clients = self.q.cmd("clientlist", flags=("-times", "-away", "-voice", "-groups"))
        crowd = [c for c in clients if c.get("client_type") == "0"]
        channels = self.snapshot["channels"]
        self.snapshot = {"clients": crowd, "channels": channels, "time": time.time()}
        self.check_bait(crowd)
        if self.s["game_servers"]:
            self.control(crowd, channels)
        if self.s["rooms"].get("active") and self.rooms_button(crowd, channels):
            self.backup_data()

    def cycle(self):
        if not self.groups_fresh:  # the cycle needs the groups, e.g. to recognize bots
            self.update_groups(force=True)
            self.groups_fresh = True
        clients = self.q.cmd("clientlist", flags=("-times", "-away", "-voice", "-groups"))
        channels = self.q.cmd("channellist", flags=("-flags", "-icon", "-limits"))  # -limits: how full, for Twitch
        # client_type 0 are real clients (music bots too), 1 are query connections.
        crowd = [c for c in clients if c.get("client_type") == "0"]
        self.snapshot = {"clients": crowd, "channels": channels, "time": time.time()}
        self.check_bait(crowd)
        self.statistics(crowd, channels)
        self.new_channels(channels)
        if self.s["game_servers"]:
            self.control(crowd, channels)
        # The bot also cleans up open rooms when the feature is off by now.
        if self.s["rooms"].get("active") or self.data["rooms"]:
            self.rooms(crowd, channels)
        if self.s["ranks"].get("active"):
            self.ranks(crowd)
        if self.s["afk"].get("active"):
            self.afk(crowd, channels)
        if self.s["music_bot"].get("active"):
            self.music_bot(crowd, channels)
        if self.s["welcome"].get("active"):
            self.greet(crowd)

    # --- 1. AFK ---

    def is_back(self, client, since, now):
        # Whether a move resets the idle time is not certain. So only activity clearly after the move counts.
        if client.get("client_away") == "1" or client.get("client_output_muted") == "1":
            return False
        idle = num(client, "client_idle_time")
        return idle < 10000 and idle + 15000 < (now - since) * 1000

    def afk(self, crowd, channels):
        a = self.s["afk"]
        afk_cid = find_channel(channels, a.get("channel"))
        if not afk_cid:
            self.warn_once("afk-channel", tr_bot("AFK: Channel \"{channel}\" not found.", channel=a.get('channel')))
            return
        now = time.time()
        online = {c["clid"]: c for c in crowd}
        channel_ids = {c["cid"] for c in channels}

        for clid, (previous, since) in list(self.afk_moved.items()):
            client = online.get(clid)
            if not client or client["cid"] != afk_cid:
                del self.afk_moved[clid]
            elif a.get("bring_back") and self.is_back(client, since, now):
                if previous in channel_ids and self.move(client, previous):
                    event(tr_bot("AFK: {client_nickname} is back, moved to the previous channel.", client_nickname=client['client_nickname']))
                del self.afk_moved[clid]

        exempt_groups = self.groups_ids(list(a.get("exempt_groups") or []) + [self.s["bot_group"]])
        exempt_channels = {find_channel(channels, p) for p in a.get("exempt_channels") or []}
        limit_inactive = minutes(a.get("minutes")) * 60
        limit_away = minutes(a.get("away_minutes")) * 60

        for clid in list(self.away_since):
            if clid not in online:
                del self.away_since[clid]
        for client in crowd:
            clid = client["clid"]
            if client["cid"] == afk_cid or client["cid"] in exempt_channels \
                    or self.client_groups(client) & exempt_groups \
                    or (a.get("music_bot_exempt") and self.is_music_bot(client)):
                self.away_since.pop(clid, None)
                continue
            # Set away or speakers off: hears nothing anyway.
            if client.get("client_away") == "1" or client.get("client_output_muted") == "1":
                self.away_since.setdefault(clid, now)
            else:
                self.away_since.pop(clid, None)

            idle = num(client, "client_idle_time") / 1000
            reason = None
            if limit_inactive and idle >= limit_inactive:
                reason = tr_bot("{n} min idle", n=int(idle // 60))
            elif limit_away and clid in self.away_since and now - self.away_since[clid] >= limit_away:
                reason = tr_bot("away or speakers off")
            if reason and self.move(client, afk_cid):
                self.afk_moved[clid] = (client["cid"], now)
                self.away_since.pop(clid, None)
                event(tr_bot("AFK: {name} ({reason}) moved to the AFK channel.", name=client['client_nickname'], reason=reason))
                self.message(client, a.get("message"))

    # --- 2. Music bot ---

    def music_bot(self, crowd, channels):
        m = self.s["music_bot"]
        name = str(m.get("name") or "").strip().lower()
        bot = next((c for c in crowd if name and self.is_music_bot(c)), None)
        home = find_channel(channels, m.get("home_channel"))
        if not home:
            self.warn_once("music-home", tr_bot("Music bot: Channel \"{home_channel}\" not found.", home_channel=m.get('home_channel')))

        # Panda renames the song channel to "🎵 title" while something is playing.
        plays, title = True, None
        song_cid = str(m.get("song_channel_id") or "0")
        if song_cid != "0":
            song = next((c for c in channels if c["cid"] == song_cid), None)
            if song is None:
                self.warn_once("music-song", tr_bot("Music bot: Song channel with ID {song_cid} not found.", song_cid=song_cid))
            else:
                symbol = str(m.get("playing_symbol") or "🎵")
                plays = song.get("channel_name", "").startswith(symbol)
                title = song["channel_name"][len(symbol):].strip() if plays else None
        self.music = {"name": bot["client_nickname"], "cid": bot["cid"], "title": title} if bot else None

        if not bot or not home or bot["cid"] == home:
            self.music_alone_since = self.music_still_since = None
            return

        now = time.time()
        listeners = [c for c in crowd if c["cid"] == bot["cid"] and c["clid"] != bot["clid"] and not self.is_bot(c)]
        self.music_alone_since = None if listeners else (self.music_alone_since or now)
        self.music_still_since = None if plays else (self.music_still_since or now)

        reason = None
        limit_alone = minutes(m.get("alone_minutes")) * 60
        limit_still = minutes(m.get("without_music_minutes")) * 60
        if limit_alone and self.music_alone_since and now - self.music_alone_since >= limit_alone:
            reason = tr_bot("alone in the channel")
        elif limit_still and self.music_still_since and now - self.music_still_since >= limit_still:
            reason = tr_bot("not playing anything")
        if reason and self.move(bot, home):
            event(tr_bot("Music bot: {client_nickname} ({reason}) back to {home_channel}.", client_nickname=bot['client_nickname'], reason=reason, home_channel=m.get('home_channel')))
            self.music_alone_since = self.music_still_since = None

    # --- 3. Welcome ---

    def greet(self, crowd):
        humans = {c["clid"]: c for c in crowd if not self.is_bot(c)}
        if self.is_known is None:
            # After the start: whoever is already here is not greeted.
            self.is_known = set(humans)
            return
        text = str(self.s["welcome"].get("text") or "")
        for clid in humans.keys() - self.is_known:
            client = humans[clid]
            # The nickname without [ ]: “[url=…]” in a nickname must not become a link in the bot's message.
            self.message(client, text.replace("{name}", twitch.without_bbcode(client.get("client_nickname", ""), 40))
                                       .replace("{online}", str(len(humans))))
            log(tr_bot("Welcomed: {client_nickname}", client_nickname=client.get('client_nickname')))
        self.is_known = set(humans)

    # --- 4. Statistics for the website ---

    def statistics(self, crowd, channels):
        """
        Remembers how many were online when today, who was here how long and who came and went. Plus everyone's total
        online time for ranks and leaderboard, which survives a restart in data.json.
        """
        now = time.time()
        tag = time.strftime("%Y-%m-%d")
        if tag != self.tag:
            self.tag, self.history, self.today = tag, [], {}
        humans = [c for c in crowd if self.is_human(c)]

        # One value per minute, namely the highest in that minute.
        if self.history and int(self.history[-1][0] // 60) == int(now // 60):
            self.history[-1] = (self.history[-1][0], max(self.history[-1][1], len(humans)))
        else:
            self.history.append((now, len(humans)))

        # After a pause (TS server gone) the time in between does not count.
        step = now - self.last_cycle if now - self.last_cycle < 60 else 0
        self.last_cycle = now

        # Whoever is in twice with the same identity (PC and phone) has two connections but only one time. So count each
        # person only once, otherwise their online time runs twice as fast. Time in the AFK channel only counts if set
        # like that. Otherwise ranks could be earned by sleeping. With several connections it is enough if one of them
        # is not in the AFK channel.
        afk = None if self.s["ranks"].get("afk_counts") else afk_channel(channels, self.s["afk"].get("channel"))
        persons = {}                # key -> (name, counts for ranks)
        for c in humans:
            key = c.get("client_database_id") or c["clid"]
            _, counts = persons.get(key, ("", False))
            persons[key] = (c.get("client_nickname", ""), counts or c["cid"] != afk)

        for key, (name, _) in persons.items():
            record = self.today.setdefault(key, {"came": now, "seconds": 0})
            record.update(name=name, last_seen=now)
            record["seconds"] += step

        times = self.data["times"]
        for c in humans:
            cldbid = c.get("client_database_id")
            if not cldbid or cldbid not in persons:
                continue
            name, counts = persons.pop(cldbid)
            record = times.setdefault(cldbid, {"seconds": 0})
            record.update(name=name, last_seen=now)
            if counts:
                record["seconds"] += step
        if now - self.data_time >= SAVE_SECONDS:
            self.backup_data()

        present = {c["clid"]: c.get("client_nickname", "") for c in humans}
        if self.present is not None:
            for clid in present.keys() - self.present.keys():
                event(tr_bot("{name} joined.", name=present[clid]), console=False)
            for clid in self.present.keys() - present.keys():
                event(tr_bot("{name} left.", name=self.present[clid]), console=False)
        self.present = present

    # --- 5. Game servers: status, control channels, starting ---

    def panel_entry(self, panel_id):
        return next((p for p in self.s["panels"] if p.get("id") == panel_id), None)

    def controller(self, srv):
        """
        What the bot starts and stops this server with: (panel or script, server ID, name for messages), or (None,
        reason, "") if it can't control it.
        """
        kind = srv.get("control")
        if kind == "panel":
            p = self.panel_entry(srv.get("panel"))
            sid = str(srv.get("panel_server_id") or "").strip()
            if p is None or not str(p.get("api_key") or "").strip():
                return None, tr_bot("Its panel is not connected (Admin → Connection)."), ""
            if not sid:
                return None, tr_bot("The server ID in the panel is missing (Edit)."), ""
            return Panel(str(p.get("api_url") or ""), str(p["api_key"]).strip()), sid, str(p.get("name") or "Panel")
        if kind == "script":
            url, key = str(srv.get("script_url") or "").strip(), str(srv.get("script_key") or "").strip()
            if not url:
                return None, tr_bot("The script address is missing (Edit)."), ""
            return Script(url, key), str(srv.get("name") or "Server"), tr_bot("Your script")
        return None, tr_bot("For this server the bot only shows the status."), ""

    def control_missing(self, srv):
        """Empty if the bot can start and stop the server, otherwise the reason."""
        target, reason, _ = self.controller(srv)
        return "" if target is not None else reason

    def query(self, srv):
        """Queries a game server and remembers the result in self.games."""
        name = str(srv.get("name") or "Server")
        info = self.games.setdefault(name, {"host": None, "searched": 0})
        info.update(online=None, max=None, panel=None)
        game = str(srv.get("game") or "steam").lower()
        host, _, port = str(srv.get("address") or "").strip().rpartition(":")

        if game not in GAME_KINDS:
            self.warn_once(f"game-{name}", tr_bot("{name}: I don't know the game \"{game}\" (steam, minecraft or "
                                                   "other).", name=name, game=game))
        elif game in GAMES and host and port.isdigit():
            query_res, search = GAMES[game]

            def try_hosts(*hosts):
                for h in dict.fromkeys(filter(None, hosts)):
                    try:
                        info["online"], info["max"] = query_res(f"{h}:{port}")
                        info["host"] = h
                        return True
                    except (OSError, ValueError):
                        pass
                return False

            # On the same Kinetic machine the public IP is often not reachable: then search internally. Only when
            # switched on for this server: on shared hosts the neighbours are other customers, the bot could show
            # their server.
            if not try_hosts(info["host"], host) and srv.get("scan_lan") \
                    and time.time() - info["searched"] > SEARCH_SECONDS:
                info["searched"] = time.time()
                found = search(int(port))
                if found and try_hosts(found):
                    log(tr_bot("{name}: found on the internal network at {found}:{port}.", name=name, found=found, port=port))

        target, sid, who = self.controller(srv)
        if target is not None:
            try:
                info["panel"] = target.condition(sid)
            except (OSError, ValueError) as e:
                hint = (tr_bot("Are the panel address, the key and the server ID right?") if isinstance(target, Panel)
                           else tr_bot("Does the script answer “status” with {\"running\": true}?"))
                self.warn_once(f"panel-{name}", tr_bot("{name}: {who} is not answering ({error}). {hint}", name=name, who=who, error=e, hint=hint))

        if info["online"] is not None:
            info["condition"] = "online"
        elif info["panel"] == "running" and (not host or game == "other"):
            info["condition"] = "online"  # no address to query: trust the panel
        elif info["panel"] in ("running", "starting"):
            info["condition"] = "starts"  # running according to the panel, but not answering yet
        elif info["panel"] == "stopping":
            info["condition"] = "stops"
        else:
            info["condition"] = "offline"
        return info

    def status_text(self, srv, info):
        templates = {
            "online": srv.get("text") or "{name}: {online}/{max}",
            "starts": srv.get("starts_text") or tr_bot("{name}: starting …"),
            "stops": tr_bot("{name}: stopping …"),
            "offline": srv.get("offline_text") or "{name}: offline",
        }
        text = str(templates[info["condition"]])
        if info["condition"] == "online" and info["online"] is None:
            text = tr_bot("{name}: running")
        text = (text.replace("{name}", str(srv.get("name") or ""))
                    .replace("{online}", str(info["online"])).replace("{max}", str(info["max"])))
        # The symbol for the condition always comes first, even with own texts. Only older emojis: the TS6 program does
        # not show newer ones like 🟢 at all. A symbol already at the front gets replaced.
        symbol = {"online": "✅", "starts": "⏳", "stops": "⏳", "offline": "🔴"}
        text = text.lstrip("🟢🟡🟠🔴✅⏳⚪ ")
        return f"{symbol[info['condition']]} {text}"

    def game_servers(self, crowd, channels):
        online = {c["clid"]: c for c in crowd}
        for srv in self.s["game_servers"]:
            name = str(srv.get("name") or "Server")
            try:
                info = self.query(srv)
            except Exception as e:   # one server answering nonsense must not stop the status of all the others
                self.warn_once(f"status-{name}", tr_bot("{name}: status check failed ({error}).", name=name, error=e))
                continue

            cid = channel_ref(channels, srv.get("status_channel_id"))
            channel = next((c for c in channels if c["cid"] == cid), None)
            new = self.status_text(srv, info)[:40]  # TeamSpeak doesn't allow longer
            if channel and channel.get("channel_name") != new:
                try:
                    self.q.cmd("channeledit", {"cid": cid, "channel_name": new})
                except QueryError as e:
                    log(tr_bot("{name}: Could not rename the status channel: {error}", name=name, error=e))

            # Whoever started the server is told as soon as it runs.
            if name in self.wait:
                clid, nickname, since = self.wait[name]
                client = online.get(clid)
                if info["condition"] == "online":
                    if client and client.get("client_nickname") == nickname:
                        self.message(client, tr_bot("✅ {name} is running now. Have fun!", name=name))
                    event(tr_bot("{name} is running again.", name=name))
                    del self.wait[name]
                elif time.time() - since > 20 * 60:
                    del self.wait[name]

    def control(self, crowd, channels):
        """Whoever joins a control channel starts the server and is moved back right away."""
        ctrl = {}
        for srv in self.s["game_servers"]:
            for key, action in (("start_channel_id", "start"), ("restart_channel_id", "restart"),
                                ("stop_channel_id", "stop")):
                cid = channel_ref(channels, srv.get(key))
                if cid:
                    ctrl[cid] = (srv, action)
        if not ctrl:
            return
        default = next((c["cid"] for c in channels if c.get("channel_flag_default") == "1"),
                        channels[0]["cid"] if channels else None)
        for client in crowd:
            clid = client["clid"]
            if client["cid"] not in ctrl:
                self.last_channel[clid] = client["cid"]
                continue
            srv, action = ctrl[client["cid"]]
            self.move(client, self.last_channel.get(clid, default))
            name = str(srv.get("name") or "Server")
            if not self.is_bot(client) and name not in self.commands_running:
                # The panel can take up to 15 seconds. The person has been moved already by then.
                self.commands_running.add(name)
                threading.Thread(target=self.control_command, args=(srv, action, client), daemon=True).start()
        online = {c["clid"] for c in crowd}
        for clid in list(self.last_channel):
            if clid not in online:
                del self.last_channel[clid]

    def control_command(self, srv, action, client):
        try:
            self.message(client, self.server_command(srv, action, client))
        except (OSError, ValueError, AttributeError) as e:
            log(tr_bot("Could not send {client_nickname} a message: {error}", client_nickname=client.get('client_nickname'), error=e))
        finally:
            self.commands_running.discard(str(srv.get("name") or "Server"))

    def server_command(self, srv, action, client=None, source=""):
        """
        Starts, stops or restarts a game server (action start, stop or restart). client=None means: from the website,
        source is then the name of the account.
        """
        name = str(srv.get("name") or "Server")
        groups = list(srv.get("allowed_groups") or [])
        # Via TeamSpeak: either everyone (start_all) or only the ticked groups. No group means nobody, then only via the
        # website. Older entries without start_all: no group means everyone.
        if client is not None and not srv.get("start_all", not groups):
            if not groups:
                return tr_bot("{name} can't be started via TeamSpeak, only on the website.", name=name)
            if not self.client_groups(client) & self.groups_ids(groups):
                return tr_bot("Only these groups may do that: {groups}.", groups=', '.join(groups))
        # Via the stop channel only when nobody is playing: whoever misclicks in TeamSpeak shouldn't end a round.
        players = (self.games.get(name) or {}).get("online") or 0
        if client is not None and action == "stop" and players:
            return tr_bot("{players} people are playing on {name} right now. Stopping is only possible on the "
                          "website then.", name=name, players=players)
        panel, sid, who = self.controller(srv)
        if panel is None:
            return tr_bot("I can't control {name}. {sid}", name=name, sid=sid)

        now = time.time()
        lock = minutes(srv.get("lock_minutes", 5)) * 60
        if client is not None and now - self.lock.get(name, 0) < lock:
            rest = int((lock - (now - self.lock[name])) // 60) + 1
            return tr_bot("{name} was just started or stopped. Please wait another {remaining} min.", name=name, remaining=rest)
        try:
            try:
                condition = panel.condition(sid)
            except ValueError:
                if isinstance(panel, Panel):
                    raise
                condition = None  # a script does not have to know “status”, then just send the command
            if action == "start" and condition in ("running", "starting"):
                return tr_bot("{name} is already running (or starting).", name=name)
            if action == "stop" and condition == "offline":
                return tr_bot("{name} is already off.", name=name)
            if action == "restart" and condition == "offline":
                action = "start"
            if isinstance(panel, Panel):
                panel.power(sid, action)
            else:
                panel.send(action, name)
        except SetupError as e:   # address or server ID in the settings: trying again won't help
            log(tr_bot("{name}: {who} can't be used: {error}", name=name, who=who, error=e))
            return tr_bot("{who} can't be used: {error}", who=who, error=e)
        except (OSError, ValueError) as e:
            log(tr_bot("{name}: {who} is not answering: {error}", name=name, who=who, error=e))
            return tr_bot("{who} did not answer. Please try again later.", who=who)

        self.lock[name] = now
        word = {"start": tr_bot("started"), "restart": tr_bot("restarted"), "stop": tr_bot("stopped")}[action]
        who = client.get("client_nickname") if client is not None else tr_bot("{by} via the website", by=source or tr_bot("someone"))
        event(tr_bot("{name} is being {word} (by {who}).", name=name, word=word, who=who))
        if client is not None and action != "stop":
            self.wait[name] = (client["clid"], client.get("client_nickname"), now)
        self.status_time = 0  # show the new condition right away
        if action == "stop":
            return tr_bot("{name} is stopping.", name=name)
        if client is None:
            return tr_bot("{name} is being {word}. This takes a few minutes.", name=name, word=word)
        return tr_bot("{name} is being {word}. This takes a few minutes, I'll let you know as soon as it's running.", name=name, word=word)

    # --- 6. Ranks by online time ---

    def rank(self, seconds):
        """The highest level reached (0 = lowest), -1 = none yet."""
        levels = self.s["ranks"].get("levels") or []
        return max((i for i, st in enumerate(levels) if seconds >= minutes(st.get("hours")) * 3600), default=-1)

    def rank_image(self, i):
        """
        Name of the badge of a level for the website: the icon mapped in the wizard (ts_<ID>), otherwise None. On
        purpose no fallback image: what shows here should also be visible in TeamSpeak.
        """
        levels = self.s["ranks"].get("levels") or []
        icon_id = levels[i].get("icon_id") if 0 <= i < len(levels) else None
        if icon_id and f"ts_{icon_id}" in ICONS:
            return f"ts_{icon_id}"
        return None

    def rank_icon_id(self, i):
        """Value for i_icon_id of the rank group: the icon mapped in the wizard. None if the rank has none."""
        icon_id = (self.s["ranks"].get("levels") or [{}] * (i + 1))[i].get("icon_id")
        return icon_value(int(icon_id)) if icon_id else None

    def reset_ranks(self, cldbid=None, source=""):
        """
        Online times to zero, for everyone or only for one person (cldbid), e.g. after testing or when moving to a new
        TS server. Plus remove the rank groups, also from people who are offline right now. Many commands, so in the
        background and slowly (patient).
        """
        times = self.data["times"]
        targets = [cldbid] if cldbid else list(times)
        names = [times[k].get("name", "") for k in targets if k in times]
        for k in targets:
            if k in times:
                times[k].update(seconds=0, rank=-1)
        if not cldbid:
            self.data["since"] = time.time()
        self.backup_data()
        who = tr_bot("of {name}", name=names[0] or cldbid) if cldbid else tr_bot("of everyone")
        event(tr_bot("Website ({by}): Online time {who} set to zero.", by=source, who=who))
        q, sgids = self.q, self.rank_groups()
        if q is None or not sgids:
            return
        gone = 0
        try:
            for sgid in sgids:
                for m in patient(q, "servergroupclientlist", {"sgid": sgid}):
                    if m.get("cldbid") and (not cldbid or str(m["cldbid"]) == str(cldbid)):
                        patient(q, "servergroupdelclient", {"sgid": sgid, "cldbid": m["cldbid"]})
                        gone += 1
        except QueryError as e:
            log(tr_bot("Resetting ranks: Not all rank groups were removed ({error}). The bot fixes people who are "
                       "online itself.", error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Resetting ranks: TS server not reachable ({error}).", error=e))
        self.groups_time = 0
        event(tr_bot("Ranks reset ({who}): 1 rank group removed.", who=who) if gone == 1 else
                 tr_bot("Ranks reset ({who}): {n} rank groups removed.", who=who, n=gone))

    def rank_groups(self):
        """Server group IDs of the levels from bottom to top, or None while not all are created in TeamSpeak."""
        sgids = [str(st.get("sgid") or "") for st in self.s["ranks"].get("levels") or []]
        return sgids if sgids and all(s in self.groups for s in sgids) else None

    def ranks(self, crowd):
        """
        Everyone gets exactly the rank group that fits their online time. The bot takes other ranks away again, even if
        someone assigned them by hand. Whoever moves up is celebrated in the channel chat.
        """
        r = self.s["ranks"]
        sgids = self.rank_groups()
        if sgids is None:
            if self.rank_job:
                return   # setting them up right now
            self.warn_once("ranks-groups", tr_bot("Ranks: The rank groups are missing in TeamSpeak. On the "
                                                    "website, press Save under Bot → Ranks and the bot creates them."))
            return
        all_items = set(sgids)
        levels = r["levels"]
        now = time.time()
        for c in crowd:
            cldbid = c.get("client_database_id")
            if not cldbid or not self.is_human(c) or now - self.rank_error.get(cldbid, 0) < 300:
                continue
            record = self.data["times"].get(cldbid) or {"seconds": 0}
            level = self.rank(record["seconds"])
            wanted = {sgids[level]} if level >= 0 else set()
            has = self.client_groups(c) & all_items
            if has == wanted:
                continue
            try:
                for sgid in has - wanted:
                    self.q.cmd("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
                for sgid in wanted - has:
                    self.q.cmd("servergroupaddclient", {"sgid": sgid, "cldbid": cldbid})
            except QueryError as e:
                self.rank_error[cldbid] = now
                log(tr_bot("Ranks: Could not change the rank of {client_nickname}: {error}", client_nickname=c.get('client_nickname'), error=e))
                continue
            if cldbid not in self.data["times"]:
                continue
            # Only celebrate a real promotion, not when someone had taken the rank away by hand.
            if 0 <= level and level > record.get("rank", -1):
                name = c.get("client_nickname", "")
                event(tr_bot("Rank: {name} is now {name2}.", name=name, name2=levels[level].get('name')))
                if r.get("announce") and r.get("text"):
                    rank, hours = str(levels[level].get("name", "")), str(int(record["seconds"] // 3600))
                    # {rang} and {stunden}: placeholders from before 1.0.1, still in saved texts
                    self.announce(c, str(r["text"]).replace("{name}", twitch.without_bbcode(name, 40)).replace("{rank}", rank)
                                  .replace("{hours}", hours).replace("{rang}", rank).replace("{stunden}", hours))
            record["rank"] = level

    def set_up_rank_groups(self, gone=(), create=True):
        """
        Creates the rank groups as copies of the default group (Guest). With an empty group a guest would lose the Guest
        permissions and no longer see anyone, because TeamSpeak takes Guest away as soon as they have another group.
        Plus the protection so nobody but the bot assigns ranks, and the matching badge. gone: groups of deleted levels,
        which are deleted in TeamSpeak. These are many commands, so in the background with a one-second pause in between
        (flood protection).
        """
        q = self.q
        if q is None:
            return
        levels = self.s["ranks"]["levels"]
        done = 0
        self.rank_job = {"snapshot": tr_bot("Beginning")}
        try:
            info = (q.cmd("serverinfo") or [{}])[0]
            guest = str(info.get("virtualserver_default_server_group") or "")
            present = {g["sgid"]: g.get("name", "") for g in q.cmd("servergrouplist") if g.get("type") == "1"}
            for sgid in gone:
                if sgid in present:
                    time.sleep(1)
                    q.cmd("servergroupdel", {"sgid": sgid, "force": 1})
                    event(tr_bot("Ranks: Group “{sgid}” deleted.", sgid=present.pop(sgid)))
            for i, st in enumerate(list(levels) if create else []):
                self.rank_job = {"snapshot": tr_bot("Rank {n} of {max}", n=i + 1, max=len(levels))}
                name = rank_group_name(st)
                sgid = str(st.get("sgid") or "")
                if sgid not in present:
                    sgid = next((s for s, n in present.items() if n == name), "")
                time.sleep(1)
                copied = not sgid
                if not sgid:
                    answer = q.cmd("servergroupcopy", {"ssgid": guest, "tsgid": 0, "name": name, "type": 1})
                    sgid = new_groups_id(q, "server", answer, name)
                    if not sgid:
                        raise ValueError(tr_bot("the TS server returned no group ID ({response})", response=answer))
                    log(tr_bot("Ranks: Group “{name}” created (ID {sgid}).", name=name, sgid=sgid))
                elif present[sgid] != name:
                    q.cmd("servergrouprename", {"sgid": sgid, "name": name})
                st["sgid"] = int(sgid)
                # b_group_is_permanent: Guest does not store its members, the copy inherits that. Without the permission
                # you lose the rank when leaving and get it again at every join.
                permissions = [("i_group_needed_member_add_power", PROTECTION_ONLY_BOT),
                          ("i_group_needed_member_remove_power", PROTECTION_ONLY_BOT),
                          ("b_group_is_permanent", 1)]
                # The badge if one is mapped in the wizard. Otherwise a fresh copy would have the icon of Guest, which
                # has to go then.
                if self.rank_icon_id(i) is not None:
                    permissions.append(("i_icon_id", self.rank_icon_id(i)))
                elif copied:
                    time.sleep(1)
                    try:
                        q.cmd("servergroupdelperm", {"sgid": sgid, "permsid": "i_icon_id"})
                    except QueryError:
                        pass   # Guest had none
                for perm, value in permissions:
                    time.sleep(1)
                    q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": perm, "permvalue": value,
                                                 "permnegated": 0, "permskip": 0})
                done += 1
        except QueryError as e:
            log(tr_bot("Ranks: Something went wrong while setting up the groups: {error}", error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Ranks: Group setup aborted ({error}).", error=e))
        finally:
            self.rank_job = None
        try:
            save_settings(self.s)
        except OSError as e:
            log(tr_bot("Ranks: Could not save the group IDs in manage.json: {error}", error=e))
        self.groups_time = 0  # fetch again right away, so bot and website know the groups
        if create:
            event(tr_bot("Ranks: {done} of {count} groups set up in TeamSpeak.", done=done, count=len(levels)))

    # --- 7. Own rooms ---

    def rooms(self, crowd, channels):
        """
        Whoever joins the button channel gets an own room and is moved into it. If a room is empty for a while, the bot
        deletes it again.
        """
        r = self.s["rooms"]
        rooms = self.data["rooms"]
        now = time.time()
        ids = {c["cid"] for c in channels}
        busy = {c["cid"] for c in crowd}
        limit = max(1.0, minutes(r.get("empty_minutes"))) * 60
        changed = False
        for cid, room in list(rooms.items()):
            if cid not in ids:  # deleted by hand, or the TS server was restarted
                del rooms[cid]
                self.empty_since.pop(cid, None)
                changed = True
            elif cid in busy:
                self.empty_since.pop(cid, None)
            elif now - self.empty_since.setdefault(cid, now) >= limit:
                try:
                    self.q.cmd("channeldelete", {"cid": cid, "force": 0})
                    event(tr_bot("Room “{title}” was empty and has been deleted.", title=room.get('title')))
                except QueryError as e:
                    if e.code != 768:  # 768 “invalid channelID”: was already gone
                        log(tr_bot("Could not delete the empty room /{cid}: {error}", cid=cid, error=e))
                        self.empty_since[cid] = now  # again in a while
                        continue
                del rooms[cid]
                self.empty_since.pop(cid, None)
                changed = True

        if self.rooms_button(crowd, channels) or changed:
            self.backup_data()

    def rooms_button(self, crowd, channels):
        """Whoever is in the button channel gets their room. Returns True if a new room was created."""
        r = self.s["rooms"]
        changed = False
        button = channel_ref(channels, r.get("button_cid")) if r.get("active") else None
        if r.get("active") and not button:
            self.warn_once("rooms-button", tr_bot("Own rooms: The button channel does not exist. On the website, "
                                                  "press Save under Bot → Features → Own rooms and the bot creates "
                                                  "it."))
        if button:
            for client in crowd:
                if client["cid"] != button:
                    self.room_previous[client["clid"]] = client["cid"]
                elif self.is_human(client):
                    changed = self.give_room(client, channels, button) or changed
            online = {c["clid"] for c in crowd}
            for clid in list(self.room_previous):
                if clid not in online:
                    del self.room_previous[clid]
        return changed

    def room_name(self, client, channels, parent):
        """
        “Lea's room”, from the template in the settings. If the name already exists under parent, with a number after
        it.
        """
        nick = client.get("client_nickname", "")
        template = str(self.s["rooms"].get("name") or tr_bot("{name}'s room"))
        if nick[-1:].lower() in ("s", "ß", "x", "z"):
            template = template.replace("{name}s", "{name}'")  # “Jonas' room” instead of “Jonas's room”
        title = template.replace("{name}", nick).strip()[:40] or nick[:40]  # TeamSpeak doesn't allow longer
        assign = {c.get("channel_name") for c in channels if c.get("pid") == parent}
        basis, n = title, 2
        while title in assign:
            title = f"{basis[:36]} {n}"
            n += 1
        return title

    def room_level(self):
        """
        Index of the rank level from “from rank” (Bot → Features → Own rooms), None = no rank chosen, -1 = unknown.
        """
        name = str(self.s["rooms"].get("min_rank") or "").strip().lower()
        if not name:
            return None
        levels = self.s["ranks"].get("levels") or []
        return next((i for i, st in enumerate(levels) if str(st.get("name", "")).strip().lower() == name), -1)

    def room_forbidden(self, client):
        """
        None if someone may make a room, otherwise the friendly message why not. Allowed is whoever is in a ticked group
        OR has at least the rank “from rank” (by online time, higher ranks too). Nothing ticked and no rank chosen
        means: everyone.
        """
        r = self.s["rooms"]
        groups = [g for g in r.get("allowed_groups") or [] if str(g).strip()]
        level = self.room_level()
        if not groups and level is None:
            return None
        if groups and self.client_groups(client) & self.groups_ids(groups):
            return None
        if level == -1:
            self.warn_once("rooms-rank", tr_bot("Own rooms: The rank “{from_rank}” no longer exists. Pick another "
                                                 "one on the website under Bot → Features → Own rooms.", from_rank=r.get('min_rank')))
        or_text = tr_bot(" or in the group {groups}", groups=' / '.join(groups)) if groups else ""
        if level is None or level < 0:
            if not groups:
                return tr_bot("Own channels are not enabled right now.")
            return tr_bot("Own channels are only for the group {groups}.", groups=' / '.join(groups))
        seconds = (self.data["times"].get(client.get("client_database_id") or "") or {}).get("seconds", 0)
        if self.rank(seconds) >= level:
            return None
        st = self.s["ranks"]["levels"][level]
        missing = max(0.0, minutes(st.get("hours")) * 3600 - seconds)
        rest = (tr_bot("{n} minutes", n=math.ceil(missing / 60)) if missing < 3600 else
                f"{math.ceil(missing / 3600)} h")
        return (tr_bot("Your own channel starts at rank {name}{alternative}. You still need {remaining} online, then "
                       "you're in. See you soon! 🙂", name=st.get('name'), alternative=or_text, remaining=rest))

    @staticmethod
    def button_icon(channels, button):
        """CRC32 of the icon on the button channel (for new rooms), None if it has none."""
        raw = next((c.get("channel_icon_id") for c in channels if c.get("cid") == button), None)
        try:
            crc = int(raw or 0) % 2 ** 32   # TeamSpeak sometimes delivers the checksum signed
        except (TypeError, ValueError):
            return None
        return crc or None

    def give_room(self, client, channels, button):
        """
        Creates the room for someone in the button channel, as a sub-channel of the button channel. That way it stays
        one channel in the tree, no matter how many rooms are open. Returns True if a new room was created.
        """
        r = self.s["rooms"]
        rooms = self.data["rooms"]
        name = client.get("client_nickname", "")
        cldbid = client.get("client_database_id", "")
        default = next((c["cid"] for c in channels if c.get("channel_flag_default") == "1"), channels[0]["cid"])
        back = self.room_previous.get(client["clid"], default)
        no = self.room_forbidden(client)
        if no:
            self.move(client, back)
            self.message(client, no)
            return False
        # At most one room per person: whoever already has one ends up in theirs.
        own = next((cid for cid, room in rooms.items() if cldbid and room.get("owner") == cldbid), None)
        if own:
            self.move(client, own)
            self.message(client, tr_bot("You already have your own room, I moved you into it."))
            return False
        title = self.room_name(client, channels, button)
        try:
            # Semi-permanent: the channel survives that the Web Query is gone right away, but not a restart of the TS
            # server. channel_order 0: new rooms are on top.
            answer = self.q.cmd("channelcreate", {"channel_name": title, "cpid": button, "channel_order": 0,
                                                   "channel_flag_semi_permanent": 1})
            cid = str((answer or [{}])[0].get("cid") or "")
            if not cid.isdigit():
                raise QueryError(0, tr_bot("got no channel ID back"))
        except QueryError as e:
            log(tr_bot("Own rooms: Could not create a room for {name}: {error}", name=name, error=e))
            self.move(client, back)
            self.message(client, tr_bot("I could not create a room for you just now. Please try again later."))
            return False
        rooms[cid] = {"owner": cldbid, "name": name, "title": title, "since": time.time()}
        self.move(client, cid)
        cgid = str(r.get("owner_cgid") or "")
        if cgid and cldbid:
            try:
                self.q.cmd("setclientchannelgroup", {"cgid": cgid, "cid": cid, "cldbid": cldbid})
            except QueryError as e:
                log(tr_bot("Own rooms: Could not make {name} the {owner_group}: {error}", name=name, owner_group=tr_bot(OWNER_GROUP), error=e))
        # Take the bot's “needed” permissions out again, otherwise the owner may change nothing. Plus the room gets the
        # icon of the button channel (e.g. the voice icon), otherwise it looks so empty in the tree. Only admins may
        # upload there, that's what the upload channel is for.
        threading.Thread(target=self.set_up_channels, args=([cid], self.button_icon(channels, button), True),
                         daemon=True).start()
        event(tr_bot("Room “{title}” created for {name}.", title=title, name=name))
        return True

    def set_up_room(self, cids):
        """
        Opens the button channel (and area) for admins and creates the channel group “Room owner” or sets its
        permissions the way they are ticked under Bot → Features → Own rooms. In the background, with pauses (flood
        protection).
        """
        self.set_up_channels(cids, no_upload=True)   # nobody uploads anything in the button channel
        q = self.q
        if q is None:
            return
        r = self.s["rooms"]
        may = r.get("owner_may") or []
        wanted = {"i_group_needed_member_add_power": PROTECTION_ONLY_BOT, "i_group_needed_member_remove_power": PROTECTION_ONLY_BOT}
        managed = set()
        for key, _, permissions in OWNER_PERMISSIONS:
            managed |= permissions.keys()
            if key in may:
                wanted.update(permissions)
        if "kick" in may:  # computed on the Groups page to fit the other groups
            wanted["i_client_kick_from_channel_power"] = int(r.get("kick_power") or ROOM_KICK_POWER)
        try:
            time.sleep(1)
            present = {g["cgid"]: g.get("name", "") for g in q.cmd("channelgrouplist") if g.get("type") == "1"}
            cgid = str(r.get("owner_cgid") or "")
            if cgid not in present:
                cgid = next((c for c, n in present.items() if n in all_translations(OWNER_GROUP)), "")
            if not cgid:
                time.sleep(1)
                answer = q.cmd("channelgroupadd", {"name": tr_bot(OWNER_GROUP), "type": 1})
                cgid = new_groups_id(q, "channel", answer, tr_bot(OWNER_GROUP))
                if not cgid:
                    raise ValueError(tr_bot("the TS server returned no group ID ({response})", response=answer))
                event(tr_bot("Channel group “{name}” created.", name=tr_bot(OWNER_GROUP)))
            r["owner_cgid"] = int(cgid)
            save_settings(self.s)
            time.sleep(1)
            actual = {p.get("permsid"): str(p.get("permvalue"))
                   for p in q.cmd("channelgrouppermlist", {"cgid": cgid}, flags=("-permsid",))}
            commands = [("channelgroupaddperm", {"cgid": cgid, "permsid": perm, "permvalue": value})
                       for perm, value in wanted.items() if actual.get(perm) != str(value)]
            commands += [("channelgroupdelperm", {"cgid": cgid, "permsid": perm})
                        for perm in managed - wanted.keys() if perm in actual]
            for command, values in commands:
                time.sleep(1)
                q.cmd(command, values)
            # Update the read permissions (Groups page) along right away, otherwise they show the old state until
            # reloading.
            for g in (self.permissions or {}).get("groups", []):
                if g["kind"] == "Channel" and g["id"] == cgid:
                    g["protected"] = "room"
                    for command, values in commands:
                        if command == "channelgroupaddperm":
                            g["permissions"][values["permsid"]] = {"permsid": values["permsid"], "permvalue": str(values["permvalue"]),
                                                             "permnegated": "0"}
                        else:
                            g["permissions"].pop(values["permsid"], None)
        except QueryError as e:
            log(tr_bot("Own rooms: Setting up the group “{owner_group}” failed: {error}", owner_group=tr_bot(OWNER_GROUP), error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Own rooms: Group setup aborted ({error}).", error=e))

    # --- 8. Permissions of the groups (Groups page) ---

    def queue_permissions(self, changes, title):
        """
        Takes permission changes from the Groups and Channels pages: list of (group, permission, value), value None
        removes the permission. The read permissions (self.permissions, self.channel_permissions) show them right away,
        so the next group or channel can be set up at once. set_permissions sends them to the TS server in the
        background, one per second (flood protection), in order.
        """
        commands = []
        for group, perm, value in changes:
            # “channel” are the permissions of a channel itself (Channels page), otherwise those of a server or channel
            # group.
            kind, field = {"Server": ("servergroup", "sgid"), "Channel": ("channelgroup", "cgid"),
                         "ChannelItself": ("channel", "cid")}[group["kind"]]
            old = group["permissions"].get(perm) or {}
            if isinstance(value, dict):  # password or maximum of a channel: not a permission, but channeledit
                commands.append((group, perm, "channeledit", dict(value, cid=group["id"])))
                group[perm] = bool(value["channel_password"]) if perm == "password" else value.get("channel_maxclients")
            elif value is None:
                commands.append((group, perm, f"{kind}delperm", {field: group["id"], "permsid": perm}))
                group["permissions"].pop(perm, None)
            else:
                values = {field: group["id"], "permsid": perm, "permvalue": value}
                if group["kind"] == "Server":
                    values.update(permnegated=0, permskip=old.get("permskip") or 0)
                commands.append((group, perm, f"{kind}addperm", values))
                group["permissions"][perm] = {"permsid": perm, "permvalue": str(value), "permnegated": "0",
                                          "permskip": old.get("permskip") or "0"}
        with self.permissions_lock:
            self.permissions_queue.append((commands, title))
            if self.permissions_job:
                self.permissions_job["opened"] += len(commands)
                return
            self.permissions_job = {"title": title, "opened": len(commands)}
        threading.Thread(target=self.set_permissions, daemon=True).start()

    def set_permissions(self):
        """
        Sends the queued permission changes (see queue_permissions) to the TS server until none are left. If the TS
        server reports too many requests, waits patiently and tries again. Whatever still fails is under Activity, and
        the pages ask to reload the permissions.
        """
        while True:
            with self.permissions_lock:
                if not self.permissions_queue:
                    self.permissions_job = None
                    return
                commands, title = self.permissions_queue.popleft()
                self.permissions_job["title"] = title
            error, done, sent = [], 0, 0
            for group, perm, command, values in commands:
                q = self.q
                if q is None:
                    error.append(tr_bot("TS server not connected"))
                    break
                sent += 1
                try:
                    patient(q, command, values)
                    wrong = self.read_more_channel(q, group, perm, values) if command == "channeledit" else None
                    if wrong:
                        error.append(f"{group['name']}: {wrong}")
                    else:
                        done += 1
                except QueryError as err:
                    error.append(f"{group['name']}: {perm} ({err})")
                except (OSError, ValueError) as err:
                    error.append(tr_bot("TS server not reachable ({error})", error=err))
                    break
                finally:
                    with self.permissions_lock:
                        self.permissions_job["opened"] -= 1
            with self.permissions_lock:
                self.permissions_job["opened"] -= len(commands) - sent
            text = (tr_bot("Permissions for “{title}” transferred: {done} of 1 change.", title=title, done=done) if len(commands) == 1 else
                    tr_bot("Permissions for “{title}” transferred: {done} of {count} changes.", title=title, done=done, count=len(commands)))
            if error:
                text += tr_bot(" Failed: ") + "; ".join(error[:4]) + (" …" if len(error) > 4 else "")
                self.permissions_error = text
            event(text)

    def read_more_channel(self, q, channel, perm, values):
        """
        After channeledit (password or maximum, Channels page): read back whether the TS server really took it over, and
        put the real state into the read channel permissions. Returns an error text or None.
        """
        info = (patient(q, "channelinfo", {"cid": values["cid"]}) or [{}])[0]
        if perm == "password":
            if "channel_flag_password" not in info:
                return None   # nothing to compare
            channel["password"] = info["channel_flag_password"] == "1"
            if channel["password"] == bool(values["channel_password"]):
                return None
            return (tr_bot("The TS server did not remove the password") if channel["password"] else
                    tr_bot("The TS server did not set the password"))
        if "channel_maxclients" not in info:
            return None
        unlimited = info.get("channel_flag_maxclients_unlimited") == "1" or num(info, "channel_maxclients") < 0
        channel["places"] = None if unlimited else num(info, "channel_maxclients")
        if channel["places"] == values.get("channel_maxclients"):
            return None
        return tr_bot("The TS server did not accept the max. number of people (now: {slots})", slots=channel['places'] or tr_bot('unlimited'))

    # --- 9. New channels by template (settings) ---

    def new_channels(self, channels):
        """
        Notices channels added since the last cycle and sets them up once by the template (Bot → Features → New
        channels). Own rooms too, but not what the website creates itself (game servers, button channel). At the start
        and after a disconnect the existing channels don't count as new.
        """
        ids = {c["cid"] for c in channels}
        new = ids - self.channel_ids if self.channel_ids is not None else set()
        self.channel_ids = ids
        # Only one cycle later, then the website has surely entered its own channels already.
        new, self.wait_channel = (self.wait_channel & ids) - self.channel_itself, new
        if new and self.s["new_channels"].get("active"):
            names = {c["cid"]: c.get("channel_name", "") for c in channels}
            items = [(cid, names[cid]) for cid in sorted(new, key=int) if not is_spacer(names[cid])]
            threading.Thread(target=self.set_template, args=(items,), daemon=True).start()

    def set_template(self, channels):
        """Sets up new channels by the template: list of (channel ID, name). In the background, with pauses."""
        v = self.s["new_channels"]
        wanted = {"i_channel_needed_join_power": ALWAYS if v.get("join") == "admins" else None,
                "i_ft_needed_file_upload_power": ALWAYS if v.get("upload") == "admins" else None,
                # Everyone sees who is inside, and everyone may talk.
                "i_channel_needed_subscribe_power": None, "i_client_needed_talk_power": None}
        for cid, name in channels:
            q = self.q
            if q is None:
                return
            try:
                time.sleep(1)
                actual = {p.get("permsid"): str(p.get("permvalue"))
                       for p in q.cmd("channelpermlist", {"cid": cid}, flags=("-permsid",))}
                # In own rooms uploading always stays reserved for admins, even if the template says “everyone”.
                how = dict(wanted, i_ft_needed_file_upload_power=ALWAYS) if cid in self.data["rooms"] else wanted
                for perm, value in how.items():
                    if value is None and actual.get(perm, "0") != "0":
                        command, values = "channeldelperm", {"cid": cid, "permsid": perm}
                    elif value is not None and actual.get(perm) != str(value):
                        command, values = "channeladdperm", {"cid": cid, "permsid": perm, "permvalue": value}
                    else:
                        continue
                    time.sleep(1)
                    q.cmd(command, values)
                event(tr_bot("New channel “{name}” set up from the template.", name=name))
            except QueryError as err:
                log(tr_bot("New channel “{name}”: Applying the template failed: {error}", name=name, error=err))
            except (OSError, ValueError) as err:
                log(tr_bot("New channel “{name}”: TS server not reachable ({error}).", name=name, error=err))
                return

    def set_up_channels(self, cids, icon_crc=None, no_upload=False):
        """
        The TS server gives a new channel the “needed” permissions of its creator, so for the bot full power. Then no
        admin (and no room owner) may edit the channel. The bot takes these permissions out again and, if given, sets an
        icon (CRC32 of the file). no_upload: nobody but admins may upload there (game server channels). Runs in the
        background, with a one-second pause between commands.
        """
        for cid in cids:
            q = self.q
            if q is None:
                return
            try:
                time.sleep(1)
                try:
                    permissions = {p.get("permsid"): str(p.get("permvalue")) for p in q.cmd("channelpermlist", {"cid": cid}, flags=("-permsid",))}
                    gone = [r for r in BLOCK_CHANNEL if r in permissions]
                except QueryError:
                    permissions, gone = {}, list(BLOCK_CHANNEL)  # not readable: try all
                commands = [("channeldelperm", {"cid": cid, "permsid": r}) for r in gone]
                if icon_crc is not None and permissions.get("i_icon_id") != str(icon_value(icon_crc)):
                    commands.append(("channeladdperm", {"cid": cid, "permsid": "i_icon_id", "permvalue": icon_value(icon_crc)}))
                if no_upload and permissions.get("i_ft_needed_file_upload_power") != str(ALWAYS):
                    commands.append(("channeladdperm", {"cid": cid, "permsid": "i_ft_needed_file_upload_power",
                                                       "permvalue": ALWAYS}))
                for command, values in commands:
                    time.sleep(1)
                    try:
                        q.cmd(command, values)
                    except QueryError as err:
                        if command == "channeladdperm" or permissions:
                            log(tr_bot("Channel /{cid}: {command} {permsid} failed: {error}", cid=cid, command=command, permsid=values.get('permsid'), error=err))
            except (OSError, ValueError) as err:
                log(tr_bot("Setting up channel /{cid}: TS server not reachable ({error}).", cid=cid, error=err))
                return
