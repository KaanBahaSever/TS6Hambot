"""
Die Falle: eine Köder-Gruppe (z. B. „Admin“), die jeder im TS-Programm vergeben kann, auch Gäste. Sie hat keine Rechte
(eine Kopie von Guest).

Weil der Köder keine Rechte hat, ist es egal, dass der Bot ihn erst in der nächsten Runde (etwa eine Sekunde) bemerkt.
Wer ihn vergeben hat, fliegt, wer ihn bekommen hat, verliert ihn nur (siehe koeder_zuschnappen).
Die echte Admin-Gruppe schützt etwas anderes: benötigte Vergabe-Power 100 (Gruppen → „Nur über diese Webseite“).
"""

import collections
import re
import threading
import time

from .common import event, log, save_settings
from .query import new_groups_id, Query, QueryError
from .i18n import tr_bot

# Benötigte Power, um den Köder zu vergeben. Jede Gruppe bekommt mindestens diese Vergabe-Power, auch Guest.
BAIT_POWER = 1
# Damit die Power 1 nur den Köder trifft, brauchen alle anderen Gruppen zum Vergeben mindestens 2.
OTHER_MIN = 2
# Fehlt die Köder-Gruppe, legt der Bot sie neu an, aber höchstens so oft.
NEW_SECONDS = 60
# Beim Kick nimmt TeamSpeak höchstens 40 Zeichen als Grund.
KICK_LENGTH = 40
# So steht eine Gruppen-Vergabe im Protokoll des TS-Servers (TS3-Format). Passt es bei TS6 nicht, fliegt nur der,
# der den Köder bekommen hat.
ASSIGNMENT = re.compile(r"\(id:(\d+)\) was added to servergroup '.*?'\(id:(\d+)\) by client '.*?'\(id:(\d+)\)")


class Bait:
    """Teil von Bot (bot.py): Köder-Gruppe einrichten, entfernen und in jeder Runde nachsehen, wer sie hat."""

    bait_job = None        # {"stand"}, solange der Bot die Falle einrichtet oder entfernt
    bait_seen = None    # cldbid -> Zeitpunkt, damit derselbe nicht in jeder Runde neu behandelt wird
    bait_lines = None     # schon ausgewertete Zeilen aus dem Protokoll des TS-Servers
    bait_new = None        # wann der Bot die fehlende Köder-Gruppe zuletzt neu angelegt hat

    def bait(self):
        return self.s["security"]["bait"]

    def bait_sgid(self):
        k = self.bait()
        return str(k.get("sgid") or "") if k.get("active") else ""

    # --- Einrichten und Entfernen (im Hintergrund, eine Sekunde zwischen den Befehlen wegen des Flood-Schutzes) ---

    def set_up_bait(self):
        q = self.q
        if q is None:
            return
        k = self.bait()
        name = k.get("name") or "Admin"
        self.bait_job = {"snapshot": "Anfang"}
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
                # Kopie von Guest: Mit einer leeren Gruppe sähe der Gast niemanden mehr (TeamSpeak nimmt ihm Guest weg).
                answer = q.cmd("servergroupcopy", {"ssgid": guest, "tsgid": 0, "name": name, "type": 1})
                sgid = new_groups_id(q, "server", answer, name)
                if not sgid:
                    raise ValueError(tr_bot("the TS server returned no group ID ({response})", response=answer))
                log(f"Falle: Gruppe „{name}“ angelegt (ID {sgid}).")
            elif present[sgid] != name:
                q.cmd("servergrouprename", {"sgid": sgid, "name": name})
            k["sgid"] = int(sgid)
            # Der Köder: jeder darf ihn geben, wegnehmen und ändern nur der Bot.
            for perm, value in (("i_group_needed_member_add_power", BAIT_POWER),
                               ("i_group_needed_member_remove_power", 100),
                               ("i_group_needed_modify_power", 100)):
                time.sleep(1)
                self.bait_permission(q, sgid, perm, value)
            # Alle anderen Gruppen: mindestens Power 1 zum Vergeben (sonst könnte nicht jeder den Köder vergeben),
            # und zum Bekommen mindestens 2 nötig (sonst könnte jeder mit Power 1 auch diese Gruppe vergeben).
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
        self.groups_time = 0   # gleich neu holen, damit Bot und Webseite die Gruppe kennen

    @staticmethod
    def bait_permission(q, sgid, perm, value):
        q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": perm, "permvalue": value, "permnegated": 0, "permskip": 0})

    def sort_bait(self, q, sgid, items=None):
        """
        Stellt die Köder-Gruppe in der Gruppenliste des TS-Programms direkt vor die gewählte Gruppe (Einstellung „vor“,
        z. B. Member), damit sie nicht als neueste ganz unten steht. TeamSpeak sortiert nach Sortier-ID
        (i_group_sort_id), bei gleicher ID nach Gruppen-ID. Haben die Gruppe davor und die gewählte dieselbe Sortier-ID
        (oft alle 0), rücken die gewählte und alle danach gemeinsam eins nach hinten, ihre Reihenfolge bleibt.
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
            target = sortid(chosen) - 1   # ganz oben: einfach eins vor die gewählte
        else:
            previously = entry[position - 1]
            # Der Köder ist meist die neueste Gruppe (höchste ID): mit der Sortier-ID der Gruppe davor steht er direkt
            # hinter ihr, sonst eins mehr.
            target = sortid(previously) if int(sgid) > int(previously["sgid"]) else sortid(previously) + 1
        # Steht die gewählte Gruppe dann nicht mehr hinter dem Köder, rücken sie und alle danach gemeinsam nach hinten.
        behind = sortid(chosen) > target or (sortid(chosen) == target and int(chosen["sgid"]) > int(sgid))
        schub = 0 if behind else target + 1 - sortid(chosen)
        if schub > 0:
            for g in entry[position:]:
                time.sleep(1)
                self.bait_permission(q, g["sgid"], "i_group_sort_id", sortid(g) + schub)
        time.sleep(1)
        self.bait_permission(q, sgid, "i_group_sort_id", target)
        self.groups_time = 0

    def bait_before(self):
        """Vor welcher Gruppe der Köder steht (Gruppen-ID, "" = ganz unten). Ohne eigene Wahl vor „Member“."""
        k = self.bait()
        if "before" in k:
            return str(k["before"] or "")
        return next((s for s, n in self.groups.items() if n.strip().lower() == "member"), "")

    def sort_bait_new(self):
        """Nach dem Speichern der Falle mit anderer Einstellung „vor“: nur einsortieren (im Hintergrund)."""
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
        """Löscht die Köder-Gruppe. Die Power 1 der anderen Gruppen bleibt, sie trifft dann nichts mehr."""
        q = self.q
        if q is None or not sgid:
            return
        self.bait_job = {"snapshot": tr_bot("Delete group")}
        try:
            q.cmd("servergroupdel", {"sgid": sgid, "force": 1})
            event(tr_bot("Trap: Bait group deleted."))
        except QueryError as e:
            log(tr_bot("Trap: Could not delete the bait group: {error}", error=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Trap: TS server not reachable ({error}).", error=e))
        finally:
            self.bait_job = None
        self.groups_time = 0

    # --- In jeder Runde ---

    def check_bait(self, crowd):
        sgid = self.bait_sgid()
        if self.bait_job or not self.bait().get("active"):
            return
        # Fehlt die Gruppe im TeamSpeak (gelöscht, oder noch nie angelegt), legt der Bot sie neu an. Höchstens einmal
        # pro Minute, falls das Anlegen nicht klappt, und nicht gleich nach dem Einrichten (die Gruppenliste
        # self.gruppen kommt erst einen Moment später frisch vom TS-Server).
        if self.groups and sgid not in self.groups and time.time() - (self.bait_new or 0) > NEW_SECONDS:
            self.bait_new = time.time()
            log(tr_bot("Trap: The bait group is missing in TeamSpeak, the bot creates it again."))
            self.bait_job = {"snapshot": "Anfang"}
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
            # Eben erst behandelt: Die Liste vom TS-Server zeigt den Köder manchmal noch ein paar Sekunden. Sonst
            # schnappt die Falle ein zweites Mal zu und schreibt einen Rausgeworfenen an (Fehler 512).
            if now - self.bait_seen.get(cldbid, 0) < 10:
                continue
            self.bait_seen[cldbid] = now
            try:
                with Query.priority():   # andere Befehle des Bots warten, bis die Falle fertig ist
                    self.snap_bait(sgid, c, crowd)
            except QueryError as e:
                self.warn_once(f"koeder-{e.code}", tr_bot("Trap: The TS server refuses ({error}).", error=e))
            except (OSError, ValueError, AttributeError):
                pass   # Verbindung weg, das meldet die Hauptschleife
            finally:
                self.bait_seen[cldbid] = time.time()   # ab dem Ende zählen, das Zuschnappen dauert selbst etwas

    def is_real_admin(self, client):
        """In einer Gruppe, die nur über die Webseite vergeben wird (Gruppen → „Nur über diese Webseite“)."""
        protected = {str(s) for s in self.s["security"].get("only_website") or []}
        return bool(self.client_groups(client) & protected)

    def snap_bait(self, sgid, victim, crowd):
        """
        Fair: Wer den Köder vergibt, fliegt (auch wer ihn sich selbst gibt). Wer ihn bekommt, verliert ihn nur wieder.
        Echte Admins und Bots fliegen nie. Verrät das Protokoll nicht, wer es war, fliegt niemand.
        """
        k = self.bait()
        q = self.q
        start = time.monotonic()
        group = k.get("name")
        cldbid = str(victim.get("client_database_id") or "")
        name = victim.get("client_nickname", "")
        if self.is_bot(victim) or self.is_music_bot(victim):
            q.cmd("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
            event(tr_bot("Trap: {name} (a bot) had “{group}”, the group is gone again.", name=name, group=group))
            return
        # Reihenfolge nach Wichtigkeit: wer war es (Protokoll), rauswerfen, Gruppe wegnehmen, zuletzt die Nachricht.
        assigner = self.bait_assigner(sgid, cldbid)
        culprit = [c for c in crowd if assigner and str(c.get("client_database_id")) == assigner]
        itself = assigner == cldbid
        admin = any(self.is_bot(c) or self.is_music_bot(c) or self.is_real_admin(c) for c in culprit)
        # Jeder Schritt für sich: Ist jemand schon weg (Fehler 512), geht es mit dem nächsten weiter, damit der Köder
        # auf jeden Fall wieder weggenommen wird.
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
        event(f"Falle: {text}")
        # Für die Fehlersuche, falls es wieder dauert: wie lange die Befehle gebraucht haben und mit welchem Abstand.
        log(tr_bot("Trap: done in {seconds} s (gap between commands {gap} s).", seconds=format(time.monotonic() - start, '.1f'), gap=format(Query.GAP, 'g')))
        catch = self.data.setdefault("bait", [])
        catch.insert(0, {"time": time.time(), "text": text})
        del catch[20:]

    def bait_command(self, command, values):
        """Ein Schritt der Falle. „invalid clientID“ (512, schon weg) ist kein Fehler, andere Fehler stehen in der Konsole."""
        try:
            self.q.cmd(command, values)
        except QueryError as e:
            if e.code != 512:
                self.warn_once(f"koeder-{command}-{e.code}", tr_bot("Trap: The TS server refuses {command} ({error}).", command=command, error=e))

    def bait_assigner(self, sgid, cldbid):
        """
        Wer den Köder vergeben hat, aus dem Protokoll des TS-Servers. None, wenn es dort nicht (so) steht. Jede Zeile
        zählt nur einmal: Sonst würde eine alte Zeile von einem früheren Mal den Falschen verraten.
        """
        if self.bait_lines is None:
            self.bait_lines = collections.deque(maxlen=200)
        try:
            lines = self.q.cmd("logview", {"lines": 30, "reverse": 1, "instance": 0})
        except QueryError:
            return None
        for z in lines or []:   # neueste zuerst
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
