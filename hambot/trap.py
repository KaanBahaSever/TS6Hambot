"""
The trap: a bait group (e.g. “Admin”) that anyone can assign in the TS program, even guests. It has no permissions (a
copy of Guest).

Because the bait has no permissions, it does not matter that the bot only notices it in the next cycle (about one
second). Whoever assigned it gets kicked, whoever received it only loses it (see snap_bait). The real admin group is
protected by something else: needed assign power 100 (Groups → “Only via this website”).
"""

import collections
import re
import threading
import time

from .common import event, log, save_settings
from .query import new_groups_id, Query, QueryError
from .i18n import tr_bot

# Power needed to assign the bait. Every group gets at least this assign power, Guest too.
BAIT_POWER = 1
# So that power 1 only hits the bait, all other groups need at least 2 to be assigned.
OTHER_MIN = 2
# If the bait group is missing, the bot creates it again, but at most this often.
NEW_SECONDS = 60
# When kicking, TeamSpeak takes at most 40 characters as reason.
KICK_LENGTH = 40
# This is how a group assignment shows in the log of the TS server (TS3 format). If it doesn't fit with TS6, only the
# one who received the bait gets kicked.
# The one who assigned is the last “(id:N)” at the end of the line: greedy and anchored, so a nickname like
# “x'(id:42) by client 'y” can't push another person's ID in. The group name is set by admins: lazy, so such a
# nickname can't shift the group ID either.
ASSIGNMENT = re.compile(r"\(id:(\d+)\) was added to servergroup '.*?'\(id:(\d+)\) by client '.*'\(id:(\d+)\)\s*$")


class Bait:
    """Part of Bot (bot.py): set up and remove the bait group and check every cycle who has it."""

    bait_job = None        # {"snapshot"} while the bot sets up or removes the trap
    bait_seen = None    # cldbid -> point in time, so the same person is not handled again every cycle
    bait_lines = None     # lines from the TS server's log already evaluated
    bait_new = None        # when the bot last recreated the missing bait group

    def bait(self):
        return self.s["security"]["bait"]

    def bait_sgid(self):
        k = self.bait()
        return str(k.get("sgid") or "") if k.get("active") else ""

    # --- Set up and remove (in the background, one second between commands because of the flood protection) ---

    def set_up_bait(self):
        q = self.q
        if q is None:
            return
        k = self.bait()
        name = k.get("name") or "Admin"
        self.bait_job = {"snapshot": tr_bot("Beginning")}
        try:
            info = (q.cmd("serverinfo") or [{}])[0]
            guest = str(info.get("virtualserver_default_server_group") or "")
            time.sleep(1)
            items = [g for g in q.cmd("servergrouplist") if g.get("type") == "1"]
            present = {g["sgid"]: g.get("name", "") for g in items}
            sgid = str(k.get("sgid") or "")
            if sgid not in present:
                sgid = next((s for s, n in present.items() if n == name), "")
            time.sleep(1)
            if not sgid:
                # Copy of Guest: with an empty group the guest would no longer see anyone (TeamSpeak takes Guest away).
                answer = q.cmd("servergroupcopy", {"ssgid": guest, "tsgid": 0, "name": name, "type": 1})
                sgid = new_groups_id(q, "server", answer, name)
                if not sgid:
                    raise ValueError(tr_bot("the TS server returned no group ID ({response})", response=answer))
                log(tr_bot("Trap: group “{name}” created (ID {sgid}).", name=name, sgid=sgid))
            elif present[sgid] != name:
                q.cmd("servergrouprename", {"sgid": sgid, "name": name})
            k["sgid"] = int(sgid)
            # The bait: anyone may give it, only the bot takes it away and changes it.
            for perm, value in (("i_group_needed_member_add_power", BAIT_POWER),
                               ("i_group_needed_member_remove_power", 100),
                               ("i_group_needed_modify_power", 100)):
                time.sleep(1)
                self.bait_permission(q, sgid, perm, value)
            # All other groups: at least power 1 for assigning (otherwise not everyone could assign the bait), and at
            # least 2 needed to receive (otherwise anyone with power 1 could assign this group too).
            others = [s for s in present if s != sgid]
            for i, s in enumerate(others):
                self.bait_job = {"snapshot": tr_bot("Group {n} of {max}", n=i + 1, max=len(others))}
                time.sleep(1)
                permissions = {p["permsid"]: p for p in q.cmd("servergrouppermlist", {"sgid": s}, flags=("-permsid",))
                          if p.get("permsid")}
                if value_from(permissions, "i_group_needed_member_add_power") < OTHER_MIN:
                    time.sleep(1)
                    self.bait_permission(q, s, "i_group_needed_member_add_power", OTHER_MIN)
                if value_from(permissions, "i_group_member_add_power") < BAIT_POWER:
                    time.sleep(1)
                    self.bait_permission(q, s, "i_group_member_add_power", BAIT_POWER)
            self.bait_job = {"snapshot": tr_bot("Sorting into the group list")}
            self.sort_bait(q, sgid, items)
            event(tr_bot("Trap: Bait group “{name}” is armed. Anyone can assign it, whoever assigns it gets "
                            "kicked.", name=name))
        except QueryError as e:
            log(tr_bot("Trap: Something went wrong during setup: {error}", error=e))
            event(tr_bot("Trap: Setup failed ({error}).", error=e), console=False)
        except (OSError, ValueError) as e:
            log(tr_bot("Trap: Setup aborted ({error}).", error=e))
        finally:
            self.bait_job = None
            self.bait_new = time.time()
        try:
            save_settings(self.s)
        except OSError as e:
            log(tr_bot("Trap: Could not save the group ID in manage.json: {error}", error=e))
        self.groups_time = 0   # fetch again right away, so bot and website know the group

    @staticmethod
    def bait_permission(q, sgid, perm, value):
        q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": perm, "permvalue": value, "permnegated": 0, "permskip": 0})

    def sort_bait(self, q, sgid, items=None):
        """
        Puts the bait group in the group list of the TS program right before the chosen group (setting “before”, e.g.
        Member), so it doesn't sit at the very bottom as the newest. TeamSpeak sorts by sort ID (i_group_sort_id), with
        the same ID by group ID. If the group before and the chosen one have the same sort ID (often all 0), the chosen
        one and all after it move back by one together, their order stays.
        """
        before = self.bait_before()
        if not before:
            return
        if items is None:
            items = [g for g in q.cmd("servergrouplist") if g.get("type") == "1"]

        def sortid(g):
            try:
                return int(g.get("sortid") or 0)
            except ValueError:
                return 0
        entry = sorted((g for g in items if str(g["sgid"]) != str(sgid)), key=lambda g: (sortid(g), int(g["sgid"])))
        position = next((i for i, g in enumerate(entry) if str(g["sgid"]) == before), None)
        if position is None:
            return
        chosen = entry[position]
        if position == 0:
            target = sortid(chosen) - 1   # at the very top: simply one before the chosen one
        else:
            previously = entry[position - 1]
            # The bait is usually the newest group (highest ID): with the sort ID of the group before it sits right
            # behind it, otherwise one more.
            target = sortid(previously) if int(sgid) > int(previously["sgid"]) else sortid(previously) + 1
        # If the chosen group is then no longer behind the bait, it and all after it move back together.
        behind = sortid(chosen) > target or (sortid(chosen) == target and int(chosen["sgid"]) > int(sgid))
        shift = 0 if behind else target + 1 - sortid(chosen)
        if shift > 0:
            for g in entry[position:]:
                time.sleep(1)
                self.bait_permission(q, g["sgid"], "i_group_sort_id", sortid(g) + shift)
        time.sleep(1)
        self.bait_permission(q, sgid, "i_group_sort_id", target)
        self.groups_time = 0

    def bait_before(self):
        """Before which group the bait sits (group ID, "" = at the bottom). Without an own choice before “Member”."""
        k = self.bait()
        if "before" in k:
            return str(k["before"] or "")
        return next((s for s, n in self.groups.items() if n.strip().lower() == "member"), "")

    def sort_bait_new(self):
        """After saving the trap with another setting “before”: only sort it in (in the background)."""
        q, sgid = self.q, self.bait_sgid()
        if q is None or not sgid:
            return
        self.bait_job = {"snapshot": tr_bot("Sorting into the group list")}
        try:
            self.sort_bait(q, sgid)
        except QueryError as e:
            log(tr_bot("Trap: Sorting failed: {error}", error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Trap: TS server not reachable ({error}).", error=e))
        finally:
            self.bait_job = None

    def remove_bait(self, sgid):
        """
        Deletes the bait group and takes back the power 1 for assigning that the trap gave all groups. Otherwise a group
        created later with a low needed power could be assigned by everyone.
        """
        q = self.q
        if q is None or not sgid:
            return
        self.bait_job = {"snapshot": tr_bot("Delete group")}
        try:
            q.cmd("servergroupdel", {"sgid": sgid, "force": 1})
            event(tr_bot("Trap: Bait group deleted."))
            for g in [g for g in q.cmd("servergrouplist") if g.get("type") == "1"]:
                time.sleep(1)
                permissions = {p["permsid"]: p for p in q.cmd("servergrouppermlist", {"sgid": g["sgid"]},
                                                              flags=("-permsid",)) if p.get("permsid")}
                if value_from(permissions, "i_group_member_add_power") == BAIT_POWER:
                    time.sleep(1)
                    q.cmd("servergroupdelperm", {"sgid": g["sgid"], "permsid": "i_group_member_add_power"})
        except QueryError as e:
            log(tr_bot("Trap: Could not delete the bait group: {error}", error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Trap: TS server not reachable ({error}).", error=e))
        finally:
            self.bait_job = None
        self.groups_time = 0

    # --- Every cycle ---

    def check_bait(self, crowd):
        sgid = self.bait_sgid()
        if self.bait_job or not self.bait().get("active"):
            return
        # If the group is missing in TeamSpeak (deleted, or never created), the bot creates it again. At most once per
        # minute in case creating fails, and not right after setting up (the group list self.groups only comes fresh
        # from the TS server a moment later).
        if self.groups and sgid not in self.groups and time.time() - (self.bait_new or 0) > NEW_SECONDS:
            self.bait_new = time.time()
            log(tr_bot("Trap: The bait group is missing in TeamSpeak, the bot creates it again."))
            self.bait_job = {"snapshot": tr_bot("Beginning")}
            threading.Thread(target=self.set_up_bait, daemon=True).start()
            return
        if not sgid:
            return
        if self.bait_seen is None:
            self.bait_seen = {}
        now = time.time()
        for c in crowd:
            if sgid not in self.client_groups(c):
                continue
            cldbid = str(c.get("client_database_id") or "")
            # Just handled: the list from the TS server sometimes still shows the bait for a few seconds. Otherwise the
            # trap would snap a second time and message someone already kicked (error 512).
            if now - self.bait_seen.get(cldbid, 0) < 10:
                continue
            self.bait_seen[cldbid] = now
            try:
                with Query.priority():   # other commands of the bot wait until the trap is done
                    self.snap_bait(sgid, c, crowd)
            except QueryError as e:
                self.warn_once(f"bait-{e.code}", tr_bot("Trap: The TS server refuses ({error}).", error=e))
            except (OSError, ValueError, AttributeError):
                pass   # connection gone, the main loop reports that
            finally:
                self.bait_seen[cldbid] = time.time()   # count from the end, snapping itself takes a moment

    def guard_new_group(self, sgid, permissions):
        """
        While the trap is armed, every group needs at least OTHER_MIN to be assigned, also groups created later.
        Otherwise everyone could assign such a group with the power 1 the trap gives out. Called by check_admin_groups.
        """
        if not self.bait_sgid() or str(sgid) == self.bait_sgid():
            return
        if value_from(permissions, "i_group_needed_member_add_power") < OTHER_MIN:
            try:
                self.bait_permission(self.q, sgid, "i_group_needed_member_add_power", OTHER_MIN)
                log(tr_bot("Trap: protected the new group {sgid} (needed power to assign it is now {n}).",
                           sgid=sgid, n=OTHER_MIN))
            except QueryError as e:
                self.warn_once(f"bait-guard-{sgid}", tr_bot("Trap: could not protect group {sgid} ({error}).",
                                                            sgid=sgid, error=e))

    def is_real_admin(self, client):
        """In a group that is assigned only via the website (Groups → “Only via this website”)."""
        protected = {str(s) for s in self.s["security"].get("only_website") or []}
        return bool(self.client_groups(client) & protected)

    def snap_bait(self, sgid, victim, crowd):
        """
        Fair: whoever assigns the bait gets kicked (also whoever gives it to themselves). Whoever receives it only loses
        it again. Real admins and bots never get kicked. If the log does not reveal who it was, nobody gets kicked.
        """
        k = self.bait()
        q = self.q
        start = time.monotonic()
        group = k.get("name")
        cldbid = str(victim.get("client_database_id") or "")
        name = victim.get("client_nickname", "")
        # Not is_music_bot: anyone can call themselves like the music bot and would then escape the trap.
        if self.is_bot(victim):
            q.cmd("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
            event(tr_bot("Trap: {name} (a bot) had “{group}”, the group is gone again.", name=name, group=group))
            return
        # Order by importance: who was it (log), kick, take the group away, the message last.
        assigner = self.bait_assigner(sgid, cldbid)
        culprit = [c for c in crowd if assigner and str(c.get("client_database_id")) == assigner]
        itself = assigner == cldbid
        admin = any(self.is_bot(c) or self.is_real_admin(c) for c in culprit)
        # Each step on its own: if someone is already gone (error 512), it goes on with the next one, so the bait is
        # taken away in any case.
        if culprit and not admin:
            for c in culprit:
                self.bait_command("clientkick", {"clid": c["clid"], "reasonid": 5,
                                                  "reasonmsg": str(k.get("reason") or tr_bot("Nice try"))[:KICK_LENGTH]})
        self.bait_command("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
        if not itself and k.get("message"):
            self.bait_command("sendtextmessage", {"targetmode": 1, "target": victim["clid"],
                                                   "msg": str(k["message"])[:1000]})
        if assigner is None:
            text = (tr_bot("{name} had “{group}”. The TS server log does not reveal who assigned it, so it was only "
                           "removed.", name=name, group=group))
        elif not culprit:
            text = tr_bot("{name} got “{group}” (from database ID {giver}, no longer online). Removed.", name=name, group=group, giver=assigner)
        elif admin:
            who = culprit[0].get("client_nickname", "")
            text = (tr_bot("{who} (admin) gave themselves “{group}”, removed again.", who=who, group=group) if itself else
                    tr_bot("{who} (admin) gave {name} “{group}”. Admins are not kicked, only removed.", who=who, name=name, group=group))
        else:
            who = culprit[0].get("client_nickname", "")
            text = (tr_bot("{who} gave themselves “{group}” and gets kicked from the server.", who=who, group=group) if itself else
                    tr_bot("{who} gave {name} “{group}” and gets kicked from the server. {name} only lost it again.", who=who, name=name, group=group))
        event(tr_bot("Trap: {text}", text=text))
        # For debugging, in case it takes long again: how long the commands took and with which gap.
        log(tr_bot("Trap: done in {seconds} s (gap between commands {gap} s).", seconds=format(time.monotonic() - start, '.1f'), gap=format(Query.GAP, 'g')))
        catch = self.data.setdefault("bait", [])
        catch.insert(0, {"time": time.time(), "text": text})
        del catch[20:]

    def bait_command(self, command, values):
        """
        One step of the trap. “invalid clientID” (512, already gone) is not an error, other errors go to the console.
        """
        try:
            self.q.cmd(command, values)
        except QueryError as e:
            if e.code != 512:
                self.warn_once(f"bait-{command}-{e.code}", tr_bot("Trap: The TS server refuses {command} ({error}).", command=command, error=e))

    def bait_assigner(self, sgid, cldbid):
        """
        Who assigned the bait, from the TS server's log. None if it is not (like that) in there. Each line counts only
        once: otherwise an old line from an earlier time would give away the wrong person.
        """
        if self.bait_lines is None:
            self.bait_lines = collections.deque(maxlen=200)
        try:
            lines = self.q.cmd("logview", {"lines": 30, "reverse": 1, "instance": 0})
        except QueryError:
            return None
        for z in lines or []:   # newest first
            line = str(z.get("l", ""))
            m = ASSIGNMENT.search(line)
            if m and m.group(1) == cldbid and m.group(2) == sgid and line not in self.bait_lines:
                self.bait_lines.append(line)
                return m.group(3)
        return None


def value_from(permissions, perm):
    try:
        return int((permissions.get(perm) or {}).get("permvalue") or 0)
    except ValueError:
        return 0
