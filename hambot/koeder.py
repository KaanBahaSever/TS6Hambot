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

from .grundlagen import ereignis, log, save_settings
from .query import neue_gruppen_id, Query, QueryError
from .sprache import tr_bot

# Benötigte Power, um den Köder zu vergeben. Jede Gruppe bekommt mindestens diese Vergabe-Power, auch Guest.
KOEDER_POWER = 1
# Damit die Power 1 nur den Köder trifft, brauchen alle anderen Gruppen zum Vergeben mindestens 2.
ANDERE_MINDESTENS = 2
# Fehlt die Köder-Gruppe, legt der Bot sie neu an, aber höchstens so oft.
NEU_SEKUNDEN = 60
# Beim Kick nimmt TeamSpeak höchstens 40 Zeichen als Grund.
KICK_LAENGE = 40
# So steht eine Gruppen-Vergabe im Protokoll des TS-Servers (TS3-Format). Passt es bei TS6 nicht, fliegt nur der,
# der den Köder bekommen hat.
VERGABE = re.compile(r"\(id:(\d+)\) was added to servergroup '.*?'\(id:(\d+)\) by client '.*?'\(id:(\d+)\)")


class Koeder:
    """Teil von Bot (bot.py): Köder-Gruppe einrichten, entfernen und in jeder Runde nachsehen, wer sie hat."""

    koeder_job = None        # {"stand"}, solange der Bot die Falle einrichtet oder entfernt
    koeder_gesehen = None    # cldbid -> Zeitpunkt, damit derselbe nicht in jeder Runde neu behandelt wird
    koeder_zeilen = None     # schon ausgewertete Zeilen aus dem Protokoll des TS-Servers
    koeder_neu = None        # wann der Bot die fehlende Köder-Gruppe zuletzt neu angelegt hat

    def koeder(self):
        return self.s["sicherheit"]["koeder"]

    def koeder_sgid(self):
        k = self.koeder()
        return str(k.get("sgid") or "") if k.get("aktiv") else ""

    # --- Einrichten und Entfernen (im Hintergrund, eine Sekunde zwischen den Befehlen wegen des Flood-Schutzes) ---

    def koeder_einrichten(self):
        q = self.q
        if q is None:
            return
        k = self.koeder()
        name = k.get("name") or "Admin"
        self.koeder_job = {"stand": "Anfang"}
        try:
            info = (q.cmd("serverinfo") or [{}])[0]
            guest = str(info.get("virtualserver_default_server_group") or "")
            time.sleep(1)
            liste = [g for g in q.cmd("servergrouplist") if g.get("type") == "1"]
            vorhanden = {g["sgid"]: g.get("name", "") for g in liste}
            sgid = str(k.get("sgid") or "")
            if sgid not in vorhanden:
                sgid = next((s for s, n in vorhanden.items() if n == name), "")
            time.sleep(1)
            if not sgid:
                # Kopie von Guest: Mit einer leeren Gruppe sähe der Gast niemanden mehr (TeamSpeak nimmt ihm Guest weg).
                antwort = q.cmd("servergroupcopy", {"ssgid": guest, "tsgid": 0, "name": name, "type": 1})
                sgid = neue_gruppen_id(q, "server", antwort, name)
                if not sgid:
                    raise ValueError(tr_bot("der TS-Server hat keine Gruppen-ID zurückgegeben ({antwort})", antwort=antwort))
                log(f"Falle: Gruppe „{name}“ angelegt (ID {sgid}).")
            elif vorhanden[sgid] != name:
                q.cmd("servergrouprename", {"sgid": sgid, "name": name})
            k["sgid"] = int(sgid)
            # Der Köder: jeder darf ihn geben, wegnehmen und ändern nur der Bot.
            for perm, wert in (("i_group_needed_member_add_power", KOEDER_POWER),
                               ("i_group_needed_member_remove_power", 100),
                               ("i_group_needed_modify_power", 100)):
                time.sleep(1)
                self.koeder_recht(q, sgid, perm, wert)
            # Alle anderen Gruppen: mindestens Power 1 zum Vergeben (sonst könnte nicht jeder den Köder vergeben),
            # und zum Bekommen mindestens 2 nötig (sonst könnte jeder mit Power 1 auch diese Gruppe vergeben).
            andere = [s for s in vorhanden if s != sgid]
            for i, s in enumerate(andere):
                self.koeder_job = {"stand": tr_bot("Gruppe {n} von {max}", n=i + 1, max=len(andere))}
                time.sleep(1)
                rechte = {p["permsid"]: p for p in q.cmd("servergrouppermlist", {"sgid": s}, flags=("-permsid",))
                          if p.get("permsid")}
                if wert_von(rechte, "i_group_needed_member_add_power") < ANDERE_MINDESTENS:
                    time.sleep(1)
                    self.koeder_recht(q, s, "i_group_needed_member_add_power", ANDERE_MINDESTENS)
                if wert_von(rechte, "i_group_member_add_power") < KOEDER_POWER:
                    time.sleep(1)
                    self.koeder_recht(q, s, "i_group_member_add_power", KOEDER_POWER)
            self.koeder_job = {"stand": tr_bot("In der Gruppenliste einsortieren")}
            self.koeder_sortieren(q, sgid, liste)
            ereignis(tr_bot("Falle: Köder-Gruppe „{name}“ ist scharf. Jeder kann sie vergeben, wer sie vergibt, "
                            "fliegt.", name=name))
        except QueryError as e:
            log(tr_bot("Falle: Beim Einrichten ging etwas nicht: {e}", e=e))
            ereignis(tr_bot("Falle: Einrichten ging nicht ({e}).", e=e), konsole=False)
        except (OSError, ValueError) as e:
            log(tr_bot("Falle: Einrichten abgebrochen ({e}).", e=e))
        finally:
            self.koeder_job = None
            self.koeder_neu = time.time()
        try:
            save_settings(self.s)
        except OSError as e:
            log(tr_bot("Falle: Konnte die Gruppen-ID nicht in manage.json speichern: {e}", e=e))
        self.gruppen_zeit = 0   # gleich neu holen, damit Bot und Webseite die Gruppe kennen

    @staticmethod
    def koeder_recht(q, sgid, perm, wert):
        q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": perm, "permvalue": wert, "permnegated": 0, "permskip": 0})

    def koeder_sortieren(self, q, sgid, liste=None):
        """
        Stellt die Köder-Gruppe in der Gruppenliste des TS-Programms direkt vor die gewählte Gruppe (Einstellung „vor“,
        z. B. Member), damit sie nicht als neueste ganz unten steht. TeamSpeak sortiert nach Sortier-ID
        (i_group_sort_id), bei gleicher ID nach Gruppen-ID. Haben die Gruppe davor und die gewählte dieselbe Sortier-ID
        (oft alle 0), rücken die gewählte und alle danach gemeinsam eins nach hinten, ihre Reihenfolge bleibt.
        """
        vor = self.koeder_vor()
        if not vor:
            return
        if liste is None:
            liste = [g for g in q.cmd("servergrouplist") if g.get("type") == "1"]

        def sortid(g):
            try:
                return int(g.get("sortid") or 0)
            except ValueError:
                return 0
        reihe = sorted((g for g in liste if str(g["sgid"]) != str(sgid)), key=lambda g: (sortid(g), int(g["sgid"])))
        stelle = next((i for i, g in enumerate(reihe) if str(g["sgid"]) == vor), None)
        if stelle is None:
            return
        gewaehlt = reihe[stelle]
        if stelle == 0:
            ziel = sortid(gewaehlt) - 1   # ganz oben: einfach eins vor die gewählte
        else:
            davor = reihe[stelle - 1]
            # Der Köder ist meist die neueste Gruppe (höchste ID): mit der Sortier-ID der Gruppe davor steht er direkt
            # hinter ihr, sonst eins mehr.
            ziel = sortid(davor) if int(sgid) > int(davor["sgid"]) else sortid(davor) + 1
        # Steht die gewählte Gruppe dann nicht mehr hinter dem Köder, rücken sie und alle danach gemeinsam nach hinten.
        hinter = sortid(gewaehlt) > ziel or (sortid(gewaehlt) == ziel and int(gewaehlt["sgid"]) > int(sgid))
        schub = 0 if hinter else ziel + 1 - sortid(gewaehlt)
        if schub > 0:
            for g in reihe[stelle:]:
                time.sleep(1)
                self.koeder_recht(q, g["sgid"], "i_group_sort_id", sortid(g) + schub)
        time.sleep(1)
        self.koeder_recht(q, sgid, "i_group_sort_id", ziel)
        self.gruppen_zeit = 0

    def koeder_vor(self):
        """Vor welcher Gruppe der Köder steht (Gruppen-ID, "" = ganz unten). Ohne eigene Wahl vor „Member“."""
        k = self.koeder()
        if "vor" in k:
            return str(k["vor"] or "")
        return next((s for s, n in self.gruppen.items() if n.strip().lower() == "member"), "")

    def koeder_neu_sortieren(self):
        """Nach dem Speichern der Falle mit anderer Einstellung „vor“: nur einsortieren (im Hintergrund)."""
        q, sgid = self.q, self.koeder_sgid()
        if q is None or not sgid:
            return
        self.koeder_job = {"stand": tr_bot("In der Gruppenliste einsortieren")}
        try:
            self.koeder_sortieren(q, sgid)
        except QueryError as e:
            log(tr_bot("Falle: Einsortieren ging nicht: {e}", e=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Falle: TS-Server nicht erreichbar ({e}).", e=e))
        finally:
            self.koeder_job = None

    def koeder_entfernen(self, sgid):
        """Löscht die Köder-Gruppe. Die Power 1 der anderen Gruppen bleibt, sie trifft dann nichts mehr."""
        q = self.q
        if q is None or not sgid:
            return
        self.koeder_job = {"stand": tr_bot("Gruppe löschen")}
        try:
            q.cmd("servergroupdel", {"sgid": sgid, "force": 1})
            ereignis(tr_bot("Falle: Köder-Gruppe gelöscht."))
        except QueryError as e:
            log(tr_bot("Falle: Konnte die Köder-Gruppe nicht löschen: {e}", e=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Falle: TS-Server nicht erreichbar ({e}).", e=e))
        finally:
            self.koeder_job = None
        self.gruppen_zeit = 0

    # --- In jeder Runde ---

    def koeder_pruefen(self, leute):
        sgid = self.koeder_sgid()
        if self.koeder_job or not self.koeder().get("aktiv"):
            return
        # Fehlt die Gruppe im TeamSpeak (gelöscht, oder noch nie angelegt), legt der Bot sie neu an. Höchstens einmal
        # pro Minute, falls das Anlegen nicht klappt, und nicht gleich nach dem Einrichten (die Gruppenliste
        # self.gruppen kommt erst einen Moment später frisch vom TS-Server).
        if self.gruppen and sgid not in self.gruppen and time.time() - (self.koeder_neu or 0) > NEU_SEKUNDEN:
            self.koeder_neu = time.time()
            log(tr_bot("Falle: Die Köder-Gruppe fehlt im TeamSpeak, der Bot legt sie neu an."))
            self.koeder_job = {"stand": "Anfang"}
            threading.Thread(target=self.koeder_einrichten, daemon=True).start()
            return
        if not sgid:
            return
        if self.koeder_gesehen is None:
            self.koeder_gesehen = {}
        now = time.time()
        for c in leute:
            if sgid not in self.client_gruppen(c):
                continue
            cldbid = str(c.get("client_database_id") or "")
            # Eben erst behandelt: Die Liste vom TS-Server zeigt den Köder manchmal noch ein paar Sekunden. Sonst
            # schnappt die Falle ein zweites Mal zu und schreibt einen Rausgeworfenen an (Fehler 512).
            if now - self.koeder_gesehen.get(cldbid, 0) < 10:
                continue
            self.koeder_gesehen[cldbid] = now
            try:
                with Query.vorrang():   # andere Befehle des Bots warten, bis die Falle fertig ist
                    self.koeder_zuschnappen(sgid, c, leute)
            except QueryError as e:
                self.warn_once(f"koeder-{e.code}", tr_bot("Falle: Der TS-Server lehnt ab ({e}).", e=e))
            except (OSError, ValueError, AttributeError):
                pass   # Verbindung weg, das meldet die Hauptschleife
            finally:
                self.koeder_gesehen[cldbid] = time.time()   # ab dem Ende zählen, das Zuschnappen dauert selbst etwas

    def ist_echter_admin(self, client):
        """In einer Gruppe, die nur über die Webseite vergeben wird (Gruppen → „Nur über diese Webseite“)."""
        geschuetzt = {str(s) for s in self.s["sicherheit"].get("nur_webseite") or []}
        return bool(self.client_gruppen(client) & geschuetzt)

    def koeder_zuschnappen(self, sgid, opfer, leute):
        """
        Fair: Wer den Köder vergibt, fliegt (auch wer ihn sich selbst gibt). Wer ihn bekommt, verliert ihn nur wieder.
        Echte Admins und Bots fliegen nie. Verrät das Protokoll nicht, wer es war, fliegt niemand.
        """
        k = self.koeder()
        q = self.q
        start = time.monotonic()
        gruppe = k.get("name")
        cldbid = str(opfer.get("client_database_id") or "")
        name = opfer.get("client_nickname", "")
        if self.ist_bot(opfer) or self.ist_musikbot(opfer):
            q.cmd("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
            ereignis(tr_bot("Falle: {name} (ein Bot) hatte „{gruppe}“, die Gruppe ist wieder weg.", name=name, gruppe=gruppe))
            return
        # Reihenfolge nach Wichtigkeit: wer war es (Protokoll), rauswerfen, Gruppe wegnehmen, zuletzt die Nachricht.
        vergeber = self.koeder_vergeber(sgid, cldbid)
        taeter = [c for c in leute if vergeber and str(c.get("client_database_id")) == vergeber]
        selbst = vergeber == cldbid
        admin = any(self.ist_bot(c) or self.ist_musikbot(c) or self.ist_echter_admin(c) for c in taeter)
        # Jeder Schritt für sich: Ist jemand schon weg (Fehler 512), geht es mit dem nächsten weiter, damit der Köder
        # auf jeden Fall wieder weggenommen wird.
        if taeter and not admin:
            for c in taeter:
                self.koeder_befehl("clientkick", {"clid": c["clid"], "reasonid": 5,
                                                  "reasonmsg": str(k.get("grund") or tr_bot("Netter Versuch"))[:KICK_LAENGE]})
        self.koeder_befehl("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
        if not selbst and k.get("nachricht"):
            self.koeder_befehl("sendtextmessage", {"targetmode": 1, "target": opfer["clid"],
                                                   "msg": str(k["nachricht"])[:1000]})
        if vergeber is None:
            text = (tr_bot("{name} hatte „{gruppe}“. Wer sie vergeben hat, verrät das Protokoll des TS-Servers "
                           "nicht, deshalb nur weggenommen.", name=name, gruppe=gruppe))
        elif not taeter:
            text = tr_bot("{name} hat „{gruppe}“ bekommen (von Datenbank-ID {vergeber}, nicht mehr online). "
                          "Weggenommen.", name=name, gruppe=gruppe, vergeber=vergeber)
        elif admin:
            wer = taeter[0].get("client_nickname", "")
            text = (tr_bot("{wer} (Admin) hat sich „{gruppe}“ gegeben, wieder weggenommen.", wer=wer, gruppe=gruppe) if selbst else
                    tr_bot("{wer} (Admin) hat {name} „{gruppe}“ gegeben. Admins fliegen nicht, nur weggenommen.", wer=wer, name=name, gruppe=gruppe))
        else:
            wer = taeter[0].get("client_nickname", "")
            text = (tr_bot("{wer} hat sich „{gruppe}“ selbst gegeben und fliegt vom Server.", wer=wer, gruppe=gruppe) if selbst else
                    tr_bot("{wer} hat {name} „{gruppe}“ gegeben und fliegt vom Server. {name} hat sie nur wieder "
                           "verloren.", wer=wer, name=name, gruppe=gruppe))
        ereignis(f"Falle: {text}")
        # Für die Fehlersuche, falls es wieder dauert: wie lange die Befehle gebraucht haben und mit welchem Abstand.
        log(tr_bot("Falle: in {sekunden} s erledigt (Abstand zwischen Befehlen {abstand} s).", sekunden=format(time.monotonic() - start, '.1f'), abstand=format(Query.ABSTAND, 'g')))
        fang = self.daten.setdefault("koeder", [])
        fang.insert(0, {"zeit": time.time(), "text": text})
        del fang[20:]

    def koeder_befehl(self, befehl, werte):
        """Ein Schritt der Falle. „invalid clientID“ (512, schon weg) ist kein Fehler, andere Fehler stehen in der Konsole."""
        try:
            self.q.cmd(befehl, werte)
        except QueryError as e:
            if e.code != 512:
                self.warn_once(f"koeder-{befehl}-{e.code}", tr_bot("Falle: {befehl} lehnt der TS-Server ab ({e}).", befehl=befehl, e=e))

    def koeder_vergeber(self, sgid, cldbid):
        """
        Wer den Köder vergeben hat, aus dem Protokoll des TS-Servers. None, wenn es dort nicht (so) steht. Jede Zeile
        zählt nur einmal: Sonst würde eine alte Zeile von einem früheren Mal den Falschen verraten.
        """
        if self.koeder_zeilen is None:
            self.koeder_zeilen = collections.deque(maxlen=200)
        try:
            zeilen = self.q.cmd("logview", {"lines": 30, "reverse": 1, "instance": 0})
        except QueryError:
            return None
        for z in zeilen or []:   # neueste zuerst
            zeile = str(z.get("l", ""))
            m = VERGABE.search(zeile)
            if m and m.group(1) == cldbid and m.group(2) == sgid and zeile not in self.koeder_zeilen:
                self.koeder_zeilen.append(zeile)
                return m.group(3)
        return None


def wert_von(rechte, perm):
    try:
        return int((rechte.get(perm) or {}).get("permvalue") or 0)
    except ValueError:
        return 0
