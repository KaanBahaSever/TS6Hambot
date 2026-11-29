"""Die Bot-Runde: AFK, Musikbot, Begrüßung, Spieleserver, Ränge, eigene Räume und Rechte setzen."""

import collections
import contextlib
import math
import threading
import time

from .grundlagen import (
    daten_laden, daten_speichern, ereignis, GRUPPEN_SEKUNDEN, KURZ_SEKUNDEN, log, minuten, RUNDE_SEKUNDEN,
    save_settings,
    SPEICHERN_SEKUNDEN, STATUS_SEKUNDEN, STATUS_SEKUNDEN_WARTEN, SUCHEN_SEKUNDEN, WARTEN_OHNE_SERVER
)
from .rechte import BESITZER_GRUPPE, BESITZER_RECHTE, IMMER, RAUM_WERFEN_POWER, SCHUTZ_NUR_BOT
from .query import absender_ip, find_server, geduldig, neue_gruppen_id, Query, QueryError
from .spiele import Panel, Skript, SPIEL_ARTEN, SPIELE
from .hilfen import (
    afk_channel, channel_pfad, channel_ref, CHANNEL_SPERREN, find_channel, icon_wert, ist_spacer, num, rang_gruppe_name
)
from .icons import ICONS
from .koeder import Koeder
from . import twitch
from .sprache import tr_bot


class Bot(Koeder):
    def __init__(self, settings):
        self.s = settings
        self.q = None
        self.gruppen = {}            # sgid -> Name
        self.gruppen_zeit = 0
        self.gruppen_frisch = False  # schon einmal geholt, seit der Bot verbunden ist?
        self.gruppen_stand = None    # Gruppen mit Mitgliedern und Server-Infos, für die Webseite
        self.stand = None            # letzte Liste von Leuten und Channels, für die Webseite
        self.bekannt = None         # clids, die schon begrüßt wurden bzw. schon da waren
        self.afk_verschoben = {}     # clid -> (vorheriger Channel, Zeitpunkt)
        self.abwesend_seit = {}      # clid -> Zeitpunkt
        self.musik_allein_seit = None
        self.musik_still_seit = None
        self.musik = None            # was der Musikbot gerade macht, für die Webseite
        self.status_zeit = 0
        self.runde_zeit = 0          # wann die letzte ganze Runde begann
        self.befehle_laufen = set()  # Spieleserver, für die gerade ein Befehl ans Kinetic Panel läuft
        self.spiele = {}             # Servername -> letzter Stand (zustand, online, max, host, ...)
        self.letzter_channel = {}    # clid -> Channel vor dem Steuer-Channel
        self.sperre = {}             # Servername -> Zeitpunkt des letzten Starts
        self.warten = {}             # Servername -> (clid, Name, Zeitpunkt): wer auf den Start wartet
        self.warnungen = set()
        self.tag = time.strftime("%Y-%m-%d")
        self.verlauf = []            # (Zeitpunkt, Leute online) von heute, ein Wert pro Minute
        self.heute = {}              # cldbid -> {"name", "kam", "zuletzt", "sekunden"}: wer heute da war
        self.anwesend = None         # clid -> Name, um Kommen und Gehen zu bemerken
        self.rechte = None           # zuletzt ausgelesene Rechte aller Gruppen, für die Webseite
        self.rechte_job = None       # {"titel", "offen"}, solange Rechte-Änderungen im Hintergrund laufen
        self.rechte_schlange = collections.deque()  # (Befehle, Titel), die der Bot noch an den TS-Server schickt
        self.rechte_sperre = threading.Lock()
        self.rechte_fehler = None    # Text, wenn eine Änderung nicht angekommen ist: Dann stimmt die Anzeige nicht mehr
        self.kanal_rechte = None     # zuletzt ausgelesene Channel-Rechte, für die Webseite (Seite Channels)
        self.lese_job = None         # {"stand"}, solange die Channel-Rechte im Hintergrund gelesen werden
        self.lese_fehler = None      # warum das letzte Lesen der Channel-Rechte nicht geklappt hat
        self.channel_ids = None      # bekannte Channels, um neue zu bemerken
        self.channel_selbst = set()  # Channels, die die Webseite angelegt hat (Spieleserver, Knopf): keine Vorlage
        self.channel_warten = set()  # neue Channels, die in der nächsten Runde die Vorlage bekommen
        self.letzte_runde = 0
        self.daten = daten_laden()   # Online-Zeiten und eigene Räume, über Neustarts hinweg (daten.json)
        self.daten_zeit = time.time()
        self.rang_fehler = {}        # cldbid -> Zeitpunkt, als Rang geben nicht ging (nicht alle 5 Sekunden neu versuchen)
        self.leer_seit = {}          # Channel-ID eines eigenen Raums -> seit wann er leer ist
        self.raum_vorher = {}        # clid -> Channel vor dem Knopf-Channel
        self.chat_sperre = threading.Lock()  # für channel_nachricht
        # Verbindung zum TS-Server, für die Webseite: verbunden oder nicht, seit wann, warum nicht, mit welcher Adresse
        self.verbindung = {"verbunden": False, "seit": time.time(), "grund": tr_bot("Noch nicht verbunden."), "adresse": ""}
        self.wecker = threading.Event()  # weckt die Hauptschleife früher, z. B. nach einer neuen Adresse
        self.wechsel = False             # neue Adresse eingetragen: Verbindung neu aufbauen
        self.ts_icon_ids = None          # IDs der eigenen Icons im TeamSpeak, sobald der Assistent der Ränge sie las
        self.ts_icons_alle = False       # ob das alle sind (Dateiliste) oder nur die benutzten (TS6 Web Query)
        self.rang_job = None             # {"stand"}, solange der Bot die Rang-Gruppen einrichtet
        self.gruppen_assistent = None    # {"liste", "i", "ergebnis"}, solange der Gruppen-Assistent offen ist
        self.twitch_api = twitch.Twitch()
        self.twitch_zeit = 0             # wann Twitch zuletzt gefragt wurde
        self.twitch_jetzt = threading.Event()  # von der Webseite: gleich nachsehen, nicht erst nach dem Intervall
        self.twitch_letzte = {}          # Login -> Stream-ID aus der letzten Abfrage seit dem Start (nur im Speicher)
        self.twitch_stand = {"zeit": 0, "fehler": ""}  # für die Webseite
        self.name_zeit = 0               # wann der Name der Web Query (bot_name) zuletzt geprüft wurde
        self.name_stand = None           # {"ok", "name", "grund"}: ob der Name gilt, für die Webseite
        self.bekannte = None             # {"zeit", "liste", "fehler"}: alle, die schon einmal da waren (Gruppen → „+“)
        self.bekannte_job = False        # ob die Webseite die Liste gerade holt
        self.eigene_ip = None            # mit welcher Adresse der Bot beim TS-Server ankommt (Verwaltung → Verbindung)

    def warn_once(self, key, msg):
        if key not in self.warnungen:
            self.warnungen.add(key)
            log(msg)

    # --- Hilfen ---

    def gruppen_ids(self, names):
        wanted = {str(n).strip().lower() for n in names if str(n).strip()}
        return {sgid for sgid, name in self.gruppen.items() if name.strip().lower() in wanted}

    def client_gruppen(self, client):
        return set(filter(None, client.get("client_servergroups", "").split(",")))

    def ist_bot(self, client):
        return bool(self.client_gruppen(client) & self.gruppen_ids([self.s["bot_gruppe"]]))

    def ist_musikbot(self, client):
        # Über den Namen, denn der Musikbot ist nicht unbedingt in der Bot-Gruppe.
        name = str(self.s["musikbot"].get("name") or "").strip().lower()
        return bool(name) and name in client.get("client_nickname", "").lower()

    def ist_mensch(self, client):
        return not self.ist_bot(client) and not self.ist_musikbot(client)

    def raenge_dauerhaft(self, liste):
        """
        Rang-Gruppen sind Kopien von Guest und erben, dass der TS-Server ihre Mitglieder nicht speichert (savedb=0).
        Dann ist der Rang nach dem Verlassen weg und der Bot gibt ihn bei jedem Betreten neu. Hier einmal umstellen.
        """
        sgids = {str(st.get("sgid") or "") for st in self.s["raenge"].get("stufen") or []}
        for g in liste:
            if g.get("sgid") not in sgids or str(g.get("savedb", "1")) != "0":
                continue
            try:
                self.q.cmd("servergroupaddperm", {"sgid": g["sgid"], "permsid": "b_group_is_permanent", "permvalue": 1,
                                                  "permnegated": 0, "permskip": 0})
                g["savedb"] = "1"
                ereignis(tr_bot("Ränge: „{name}“ behält ihre Mitglieder jetzt auch nach dem Verlassen.", name=g.get('name', '')))
            except QueryError as e:
                self.warn_once(f"rang-dauerhaft-{g['sgid']}", tr_bot("Ränge: Konnte „{name}“ nicht auf dauerhaft "
                                                                     "stellen ({e}).", name=g.get('name', ''), e=e))

    def update_gruppen(self, force=False):
        """Gruppen, ihre Mitglieder und die Server-Infos ändern sich selten: nur alle paar Minuten holen."""
        if not force and time.time() - self.gruppen_zeit < GRUPPEN_SEKUNDEN:
            return
        self.gruppen_zeit = time.time()
        liste = self.q.cmd("servergrouplist")
        self.gruppen = {g["sgid"]: g.get("name", "") for g in liste}
        self.raenge_dauerhaft(liste)
        mitglieder = {}
        for g in liste:
            if g.get("type") == "1":  # 0 sind Vorlagen, 2 Query-Gruppen
                try:
                    mitglieder[g["sgid"]] = self.q.cmd("servergroupclientlist", {"sgid": g["sgid"]}, flags=("-names",))
                except QueryError:
                    mitglieder[g["sgid"]] = []
        try:
            info = (self.q.cmd("serverinfo") or [{}])[0]
        except QueryError:
            info = {}
        self.gruppen_stand = {"liste": liste, "mitglieder": mitglieder,
                              "servername": info.get("virtualserver_name") or "TeamSpeak",
                              "slots": num(info, "virtualserver_maxclients"),
                              "standard": str(info.get("virtualserver_default_server_group") or "")}

    def verschieben(self, client, cid):
        try:
            self.q.cmd("clientmove", {"clid": client["clid"], "cid": cid})
            return True
        except QueryError as e:
            log(tr_bot("Konnte {client_nickname} nicht verschieben: {e}", client_nickname=client.get('client_nickname'), e=e))
            return False

    def nachricht(self, client, text):
        if not text:
            return
        try:
            self.q.cmd("sendtextmessage", {"targetmode": 1, "target": client["clid"], "msg": text})
        except QueryError as e:
            log(tr_bot("Konnte {client_nickname} keine Nachricht schicken: {e}", client_nickname=client.get('client_nickname'), e=e))

    def name_wechseln(self, name):
        """
        Gibt der Web Query einen Anzeigenamen (statt „serveradmin“), unter dem ihre Nachrichten im Chat stehen.
        TeamSpeak verlangt eindeutige Namen: Ist der Name belegt, nimmt der Bot „Name 2“ oder „Name 3“.
        Gibt den Namen zurück, der jetzt gilt. Wirft QueryError, wenn der TS-Server das Umbenennen ablehnt.
        """
        fehler = None
        for n in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
            try:
                self.q.cmd("clientupdate", {"client_nickname": n})
                return n
            except QueryError as e:
                if e.code != 513:   # 513: „nickname is already in use“
                    raise
                fehler = e
        raise fehler

    @contextlib.contextmanager
    def als(self, ich, name):
        """Nur innerhalb von chat_sperre: für eine Nachricht kurz einen anderen Namen, danach wieder den alten."""
        alt = str(ich.get("client_nickname") or "")
        neu = None
        if name and name != alt:
            try:
                neu = self.name_wechseln(name)
            except QueryError as e:
                # Die Nachricht geht trotzdem raus, nur eben unter dem bisherigen Namen.
                self.warn_once(f"name-{e.code}", tr_bot("Konnte den Namen der Web Query nicht auf „{name}“ ändern "
                                                        "({e}). Nachrichten kommen unter „{alt}“.", name=name, e=e, alt=alt or 'serveradmin'))
        try:
            yield
        finally:
            if neu and alt:
                try:
                    self.q.cmd("clientupdate", {"client_nickname": alt})
                except QueryError:
                    self.name_zeit = 0   # den allgemeinen Namen setzt bot_name_pruefen gleich wieder

    def channel_nachricht(self, cid, text, name=None):
        """
        Schreibt in den Chat eines Channels. Eine Query-Verbindung schreibt immer in den Channel, in dem sie selbst
        gerade sitzt, die Channel-ID bei sendtextmessage beachtet der TS-Server nicht. Deshalb schiebt sich die
        Web Query kurz in den Channel und danach wieder zurück (so macht es auch TS6 Manager).
        Mit name schreibt sie unter diesem Namen statt ihrem allgemeinen (bot_name).
        Wirft QueryError, wenn der TS-Server etwas davon ablehnt.
        """
        with self.chat_sperre:  # Bot und Webseite dürfen die Web Query nicht gleichzeitig herumschieben
            ich = (self.q.cmd("whoami") or [{}])[0]
            clid, vorher = str(ich.get("client_id") or ""), str(ich.get("client_channel_id") or "")
            if not clid:
                raise QueryError(0, tr_bot("whoami liefert keine eigene Client-ID"))
            with self.als(ich, name):
                if vorher != str(cid):
                    self.q.cmd("clientmove", {"clid": clid, "cid": cid})
                try:
                    self.q.cmd("sendtextmessage", {"targetmode": 2, "target": cid, "msg": text})
                finally:
                    if vorher and vorher != str(cid):
                        try:
                            self.q.cmd("clientmove", {"clid": clid, "cid": vorher})
                        except QueryError:
                            pass  # bleibt sie halt im Channel, unsichtbar und ohne Folgen

    def bot_name_pruefen(self):
        """
        Setzt den allgemeinen Namen der Web Query (bot_name) und prüft mit whoami, ob er wirklich gilt. Läuft nach dem
        Verbinden und dann alle paar Minuten (startet der TS-Server neu, heißt sie sonst wieder „serveradmin“).
        """
        name = str(self.s.get("bot_name") or "").strip()
        if not name:
            self.name_stand = None
            return
        with self.chat_sperre:
            jetzt = str(((self.q.cmd("whoami") or [{}])[0]).get("client_nickname") or "")
            if jetzt in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
                self.name_stand = {"ok": True, "name": jetzt}
                return
            try:
                self.name_wechseln(name)
                jetzt = str(((self.q.cmd("whoami") or [{}])[0]).get("client_nickname") or "")
            except QueryError as e:
                self.name_stand = {"ok": False, "name": jetzt, "grund": tr_bot("Der TS-Server lehnt ab: {e}", e=e)}
                self.warn_once(f"botname-{e.code}", tr_bot("Konnte den Namen der Web Query nicht auf „{name}“ ändern "
                                                           "({e}).", name=name, e=e))
                return
        if jetzt in (name, f"{name[:28]} 2", f"{name[:28]} 3"):
            if jetzt != name:
                log(tr_bot("Der Name „{name}“ ist schon vergeben, die Web Query heißt jetzt „{jetzt}“.", name=name, jetzt=jetzt))
            self.name_stand = {"ok": True, "name": jetzt}
        else:
            # Angenommen, aber nicht übernommen: Dann behält diese TS-Version den Namen über die Web Query nicht.
            self.name_stand = {"ok": False, "name": jetzt, "grund": tr_bot("Der TS-Server nimmt den Namen an, behält ihn aber nicht.")}
            self.warn_once("botname-weg", tr_bot("Die Web Query heißt nach dem Umbenennen weiter „{jetzt}“. Diese "
                                                 "TS-Version behält den Namen über die Web Query offenbar nicht.", jetzt=jetzt))

    def ankuendigen(self, client, text):
        """Schreibt in den Chat des Channels, in dem die Person gerade ist. Lässt der TS-Server das nicht zu, privat."""
        try:
            self.channel_nachricht(client["cid"], text)
            return
        except QueryError as e:
            self.warn_once("channel-chat", tr_bot("In den Channel-Chat schreiben geht nicht ({e}). Ansagen kommen "
                                                  "deshalb als private Nachricht.", e=e))
        self.nachricht(client, text)

    def daten_sichern(self):
        self.daten_zeit = time.time()
        try:
            daten_speichern(self.daten)
        except OSError as e:
            self.warn_once("daten", tr_bot("Konnte daten.json nicht speichern: {e}", e=e))

    # --- Hauptschleife ---

    def neu_verbinden(self):
        """Von der Webseite, nach einer neuen Adresse: Verbindung gleich neu aufbauen, nicht erst nach der Pause."""
        self.wechsel = True
        self.wecker.set()

    def pause(self, sekunden):
        self.wecker.wait(sekunden)
        self.wecker.clear()

    def getrennt(self, grund):
        if self.verbindung["verbunden"]:
            self.verbindung = {"verbunden": False, "seit": time.time(), "grund": grund, "adresse": ""}
        else:
            self.verbindung["grund"] = grund

    def laufen(self):
        # Was lange dauern kann, läuft nebenher, damit der Bot trotzdem sofort merkt, wenn jemand in einen Channel geht.
        threading.Thread(target=self.nebenbei, daemon=True).start()
        threading.Thread(target=self.twitch_schleife, daemon=True).start()
        while True:
            if self.wechsel:
                self.wechsel = False
                if self.q is not None:
                    log(tr_bot("Neue Adresse für den TS-Server eingetragen, verbinde neu."))
                    self.getrennt(tr_bot("Verbindet sich mit der neuen Adresse …"))
                self.q = None
                self.stand = None
            if self.q is None:
                self.q, grund = find_server(self.s)
                if self.q is None:
                    self.getrennt(grund)
                    self.pause(WARTEN_OHNE_SERVER)
                    continue
                log(tr_bot("Verbunden mit dem TS-Server {q}.", q=self.q))
                self.eigene_ip = absender_ip(self.q.host, self.q.port)
                if self.eigene_ip:
                    log(tr_bot("Der Bot kommt beim TS-Server mit der Adresse {eigene_ip} an. Gegen „client is "
                               "flooding“ diese Adresse als eigene Zeile in query_ip_allowlist.txt des TS-Servers "
                               "eintragen und den TS-Server neu starten.", eigene_ip=self.eigene_ip))
                self.verbindung = {"verbunden": True, "seit": time.time(), "grund": "", "adresse": str(self.q)}
                self.bekannt = None
                self.anwesend = None
                self.channel_ids = None
                self.gruppen_zeit = 0
                self.gruppen_frisch = False
                self.name_zeit = 0   # Name gleich setzen
            try:
                if self.stand is None or time.time() - self.runde_zeit >= RUNDE_SEKUNDEN:
                    self.runde_zeit = time.time()
                    self.runde()
                else:
                    self.kurz()
            except QueryError as e:
                if e.code == 524:  # "client is flooding": zu viele Befehle
                    log(tr_bot("Der TS-Server bremst den Bot (Fehler 524: zu viele Anfragen). Eine Minute Pause, "
                               "danach fragt er langsamer. Schneller geht es mit der Allowlist: {eigene_ip} als "
                               "eigene Zeile in query_ip_allowlist.txt des TS-Servers eintragen und ihn neu starten.", eigene_ip=self.eigene_ip or tr_bot('die Adresse des Bots')))
                    time.sleep(60)
                else:
                    log(tr_bot("Fehler vom TS-Server: {e}", e=e))
            except (OSError, ValueError) as e:
                log(tr_bot("Verbindung zum TS-Server verloren ({e}).", e=e))
                if isinstance(e, ConnectionResetError):
                    log(tr_bot("Der TS-Server hat die Verbindung abgewiesen, vermutlich eine Sperre wegen zu vieler "
                        "Anfragen. Sie hält einige Minuten. Ein Neustart des TS-Servers hebt sie sofort auf."))
                self.q = None
                self.stand = None
                self.getrennt(tr_bot("Verbindung verloren ({e}).", e=e))
                self.pause(WARTEN_OHNE_SERVER)
                continue
            # Bremst der TS-Server (Query.ABSTAND wird größer), schaut der Bot entsprechend seltener nach.
            self.pause(max(KURZ_SEKUNDEN, Query.ABSTAND * 2))

    def nebenbei(self):
        """Gruppen und Spieleserver abfragen. Das kann bei ausgeschalteten Servern lange dauern, deshalb nicht in der Runde."""
        while True:
            time.sleep(1)
            stand = self.stand
            if self.q is None or not stand:
                continue
            try:
                self.update_gruppen()
                if time.time() - self.name_zeit >= GRUPPEN_SEKUNDEN:
                    self.name_zeit = time.time()
                    self.bot_name_pruefen()
                intervall = STATUS_SEKUNDEN_WARTEN if self.warten else STATUS_SEKUNDEN
                if self.s["spieleserver"] and time.time() - self.status_zeit > intervall:
                    self.status_zeit = time.time()
                    self.spieleserver(stand["clients"], stand["channels"])
            except QueryError as e:
                log(tr_bot("Fehler vom TS-Server: {e}", e=e))
                if e.code == 524:
                    time.sleep(60)
            except (OSError, ValueError, AttributeError):
                pass  # Verbindung weg: Das merkt und meldet die Hauptschleife.
            except Exception as e:  # sonst stünde der Status der Spieleserver bis zum nächsten Neustart still
                log(tr_bot("Fehler beim Abfragen von Gruppen und Spieleservern: {e}", e=repr(e)))

    # --- Twitch-Live-Meldungen ---

    def twitch_schleife(self):
        """Eigener Thread: Eine langsame Antwort von Twitch hält weder die Runde noch die Spieleserver auf."""
        while True:
            jetzt = self.twitch_jetzt.wait(5)
            self.twitch_jetzt.clear()
            t = self.s["twitch"]
            intervall = min(twitch.INTERVALL_MAX, max(twitch.INTERVALL_MIN, minuten(t.get("intervall"))))
            if not t.get("aktiv") or (not jetzt and time.time() - self.twitch_zeit < intervall):
                continue
            # Ohne TS-Server nicht fragen: Sonst ginge jemand live, ohne dass es eine Meldung gibt.
            if self.q is None or not self.stand:
                continue
            self.twitch_zeit = time.time()
            try:
                self.twitch_pruefen()
            except Exception as e:
                self.twitch_stand = {"zeit": time.time(), "fehler": tr_bot("Unerwarteter Fehler: {e}", e=repr(e))}
                log(tr_bot("Twitch: unerwarteter Fehler {e}", e=repr(e)))

    def twitch_pruefen(self):
        """
        Fragt Twitch nach allen eingetragenen Streamern (eine Anfrage) und meldet, wer seit dem letzten Mal live ging.
        In daten.json steht pro Streamer die Stream-ID, die schon gemeldet ist: Nach einem Neustart gibt es für einen
        laufenden Stream keine zweite Meldung. Wer neu in der Liste steht, wird beim ersten Mal nur gemerkt.
        """
        t = self.s["twitch"]
        logins = list(dict.fromkeys(filter(None, map(twitch.login_sauber, t.get("streamer") or []))))
        try:
            live = self.twitch_api.live(str(t.get("client_id") or "").strip(),
                                        str(t.get("client_secret") or "").strip(), logins)
        except (twitch.TwitchFehler, OSError, ValueError) as e:
            grund = str(e) if isinstance(e, twitch.TwitchFehler) else tr_bot("Twitch nicht erreichbar ({e})", e=e)
            if grund != self.twitch_stand.get("fehler"):
                log(f"Twitch: {grund}")
            self.twitch_stand = {"zeit": time.time(), "fehler": grund}
            return
        if self.twitch_stand.get("fehler"):
            log(tr_bot("Twitch: Abfrage klappt wieder."))
        now = time.time()
        alt = self.daten.get("twitch") or {}
        neu = {}
        for login in logins:
            st = dict(alt.get(login) or {})
            stream = live.get(login)
            vorher_live = self.twitch_letzte.get(login)
            if stream is None:
                if not st.get("offline_seit"):
                    st["offline_seit"] = now
                st["live"] = False
                self.twitch_letzte.pop(login, None)
                neu[login] = st
                continue
            sid = str(stream.get("id") or "")
            st.update(live=True, name=twitch.ohne_bbcode(stream.get("user_name") or login, 40),
                      titel=twitch.ohne_bbcode(stream.get("title"), 200),
                      spiel=twitch.ohne_bbcode(stream.get("game_name"), 60),
                      seit=str(stream.get("started_at") or "")[:30])
            if sid and sid != st.get("gemeldet"):
                kurz_weg = st.get("gemeldet") and now - float(st.get("offline_seit") or 0) < twitch.NEU_LIVE_SEKUNDEN
                if login not in alt:
                    log(tr_bot("Twitch: {login} ist neu in der Liste und schon live, ohne Meldung gemerkt.", login=login))
                elif vorher_live or kurz_weg:
                    # Neue Stream-ID ohne echte Pause (Abbruch, Neustart des Streams): keine zweite Meldung.
                    pass
                elif not self.twitch_melden(login, stream):
                    # Nicht angekommen: beim nächsten Mal wieder versuchen, deshalb noch als offline merken.
                    st["live"] = False
                    neu[login] = st
                    continue
                st["gemeldet"] = sid
            st["offline_seit"] = None
            self.twitch_letzte[login] = sid
            neu[login] = st
        # Ganz ersetzen statt ändern: Die Hauptschleife kann daten.json gerade schreiben.
        self.daten["twitch"] = neu
        if neu != alt:
            self.daten_zeit = 0   # in der nächsten Runde sichern
        self.twitch_stand = {"zeit": now, "fehler": ""}

    def twitch_kandidaten(self):
        """
        Channels für ziel "meiste", der vollste zuerst. Gezählt werden nur echte Leute (keine Query, keine Bots, kein
        Musikbot). Ausgelassen: Spacer, Channels mit Passwort, volle Channels, der AFK-Channel (abschaltbar) und die
        Ausnahmen aus den Einstellungen. Bei Gleichstand gewinnt, wer in der Channel-Liste weiter oben steht.
        """
        t = self.s["twitch"]
        stand = self.stand or {}
        channels = stand.get("channels") or []
        anzahl = collections.Counter(c.get("cid") for c in stand.get("clients") or [] if self.ist_mensch(c))
        aus = {find_channel(channels, p) for p in t.get("meiste_ausnahmen") or []}
        if t.get("meiste_ohne_afk", True):
            aus.add(afk_channel(channels, self.s["afk"].get("channel")))
        kandidaten = []
        for i, c in enumerate(channels):
            cid, drin = c.get("cid"), anzahl.get(c.get("cid"), 0)
            if not drin or cid in aus or ist_spacer(c.get("channel_name", "")) or c.get("channel_flag_password") == "1":
                continue
            plaetze = num(c, "channel_maxclients")
            begrenzt = c.get("channel_flag_maxclients_unlimited") == "0" and "channel_maxclients" in c and plaetze >= 0
            if begrenzt and num(c, "total_clients") >= plaetze:
                continue   # voll: Die Web Query käme vielleicht noch rein, würde aber einen Platz belegen
            kandidaten.append((-drin, i, cid))
        return [cid for _, _, cid in sorted(kandidaten)]

    def twitch_melden(self, login, stream, test=False):
        """
        Schickt die Live-Meldung in einen Channel-Chat. In den Server-Chat schreibt der Bot nicht: Den zeigt der
        TeamSpeak-6-Client nicht an. Gibt zurück, was passiert ist („gemeldet in Community/Streams“ oder „nicht
        gemeldet, …“), oder None, wenn nichts angekommen ist (dann versucht es der Bot bei der nächsten Abfrage wieder).
        """
        t = self.s["twitch"]
        text = twitch.meldung(t.get("text") or tr_bot("{name} ist jetzt live: {link}"), login, stream)
        name = str(t.get("name") or "").strip() or None
        channels = (self.stand or {}).get("channels") or []
        try:
            if t.get("ziel") == "meiste":
                # Lehnt der TS-Server einen Channel ab (Rechte, voll), den nächstvollen probieren, höchstens drei.
                for cid in self.twitch_kandidaten()[:3]:
                    try:
                        self.channel_nachricht(cid, text, name)
                        wo = tr_bot("gemeldet in {channels} (dort waren die meisten)", channels=channel_pfad(channels, cid))
                        break
                    except QueryError as e:
                        log(tr_bot("Twitch: Channel {channels} geht nicht ({e}), nehme den nächsten.", channels=channel_pfad(channels, cid), e=e))
                else:
                    # Niemand da oder kein Channel geht: in den festen Channel, wenn einer eingetragen und gewünscht ist.
                    # Sonst nicht melden, aber unter Aktivität vermerken (der Stream gilt dann als erledigt).
                    fest = str(t.get("channel") or "").strip() if t.get("ersatz", "channel") == "channel" else ""
                    cid = find_channel(channels, fest) if fest else None
                    if cid:
                        self.channel_nachricht(cid, text, name)
                        wo = tr_bot("gemeldet in {channels} (fester Channel, sonst war niemand da)", channels=channel_pfad(channels, cid))
                    elif fest:
                        wo = tr_bot("nicht gemeldet") + ": " + tr_bot("niemand da, und den festen Channel „{fest}“ gibt es nicht", fest=fest)
                    else:
                        wo = tr_bot("nicht gemeldet") + ": " + tr_bot("gerade niemand in einem passenden Channel")
            else:
                cid = find_channel(channels, t.get("channel"))
                if not cid:
                    self.warn_once("twitch-channel", tr_bot("Twitch: Channel \"{channel}\" nicht gefunden.", channel=t.get('channel')))
                    return None
                self.channel_nachricht(cid, text, name)
                wo = tr_bot("gemeldet in {channels}", channels=channel_pfad(channels, cid))
        except QueryError as e:
            # Lehnt er immer wieder ab, nicht bei jedem Versuch neu in die Konsole schreiben.
            self.warn_once(f"twitch-abgelehnt-{e.code}", tr_bot("Twitch: Meldung für {login} hat der TS-Server "
                                                                "abgelehnt ({e}). Der Bot versucht es bei jeder "
                                                                "Abfrage wieder.", login=login, e=e))
            return None
        except (OSError, ValueError, AttributeError) as e:  # AttributeError: Verbindung gerade weg (self.q None)
            log(tr_bot("Twitch: Meldung für {login} nicht verschickt, TS-Server nicht erreichbar ({e}).", login=login, e=e))
            return None
        if not test:
            ereignis(tr_bot("Twitch: {user_name} ist live, {wo}.", user_name=twitch.ohne_bbcode(stream.get('user_name') or login, 40), wo=wo))
        return wo

    def kurz(self):
        """Zwischen den Runden nur schauen, wer wo ist: Knopf-Channel und Steuer-Channels sollen sofort reagieren."""
        clients = self.q.cmd("clientlist", flags=("-times", "-away", "-voice", "-groups"))
        leute = [c for c in clients if c.get("client_type") == "0"]
        channels = self.stand["channels"]
        self.stand = {"clients": leute, "channels": channels, "zeit": time.time()}
        self.koeder_pruefen(leute)
        if self.s["spieleserver"]:
            self.steuerung(leute, channels)
        if self.s["raeume"].get("aktiv") and self.raeume_knopf(leute, channels):
            self.daten_sichern()

    def runde(self):
        if not self.gruppen_frisch:  # die Runde braucht die Gruppen, z. B. um Bots zu erkennen
            self.update_gruppen(force=True)
            self.gruppen_frisch = True
        clients = self.q.cmd("clientlist", flags=("-times", "-away", "-voice", "-groups"))
        channels = self.q.cmd("channellist", flags=("-flags", "-icon", "-limits"))  # -limits: wie voll, für Twitch
        # client_type 0 sind echte Clients (auch Musikbots), 1 sind Query-Verbindungen.
        leute = [c for c in clients if c.get("client_type") == "0"]
        self.stand = {"clients": leute, "channels": channels, "zeit": time.time()}
        self.koeder_pruefen(leute)
        self.statistik(leute, channels)
        self.neue_channels(channels)
        if self.s["spieleserver"]:
            self.steuerung(leute, channels)
        # Offene Räume räumt der Bot auch dann noch weg, wenn die Funktion inzwischen aus ist.
        if self.s["raeume"].get("aktiv") or self.daten["raeume"]:
            self.raeume(leute, channels)
        if self.s["raenge"].get("aktiv"):
            self.raenge(leute)
        if self.s["afk"].get("aktiv"):
            self.afk(leute, channels)
        if self.s["musikbot"].get("aktiv"):
            self.musikbot(leute, channels)
        if self.s["begruessung"].get("aktiv"):
            self.begruessen(leute)

    # --- 1. AFK ---

    def ist_wieder_da(self, client, seit, now):
        # Ob ein Verschieben die Inaktivität zurücksetzt, ist nicht sicher. Deshalb zählt nur
        # Aktivität, die deutlich nach dem Verschieben war.
        if client.get("client_away") == "1" or client.get("client_output_muted") == "1":
            return False
        idle = num(client, "client_idle_time")
        return idle < 10000 and idle + 15000 < (now - seit) * 1000

    def afk(self, leute, channels):
        a = self.s["afk"]
        afk_cid = find_channel(channels, a.get("channel"))
        if not afk_cid:
            self.warn_once("afk-channel", tr_bot("AFK: Channel \"{channel}\" nicht gefunden.", channel=a.get('channel')))
            return
        now = time.time()
        online = {c["clid"]: c for c in leute}
        channel_ids = {c["cid"] for c in channels}

        for clid, (vorher, seit) in list(self.afk_verschoben.items()):
            client = online.get(clid)
            if not client or client["cid"] != afk_cid:
                del self.afk_verschoben[clid]
            elif a.get("zurueckholen") and self.ist_wieder_da(client, seit, now):
                if vorher in channel_ids and self.verschieben(client, vorher):
                    ereignis(tr_bot("AFK: {client_nickname} ist wieder da, zurück in den alten Channel.", client_nickname=client['client_nickname']))
                del self.afk_verschoben[clid]

        ausnahme_gruppen = self.gruppen_ids(list(a.get("ausnahme_gruppen") or []) + [self.s["bot_gruppe"]])
        ausnahme_channels = {find_channel(channels, p) for p in a.get("ausnahme_channels") or []}
        grenze_inaktiv = minuten(a.get("minuten")) * 60
        grenze_abwesend = minuten(a.get("abwesend_minuten")) * 60

        for clid in list(self.abwesend_seit):
            if clid not in online:
                del self.abwesend_seit[clid]
        for client in leute:
            clid = client["clid"]
            if client["cid"] == afk_cid or client["cid"] in ausnahme_channels \
                    or self.client_gruppen(client) & ausnahme_gruppen \
                    or (a.get("musikbot_ausnehmen") and self.ist_musikbot(client)):
                self.abwesend_seit.pop(clid, None)
                continue
            # Abwesend gesetzt oder Lautsprecher aus: hört sowieso nichts.
            if client.get("client_away") == "1" or client.get("client_output_muted") == "1":
                self.abwesend_seit.setdefault(clid, now)
            else:
                self.abwesend_seit.pop(clid, None)

            idle = num(client, "client_idle_time") / 1000
            grund = None
            if grenze_inaktiv and idle >= grenze_inaktiv:
                grund = tr_bot("{n} min inaktiv", n=int(idle // 60))
            elif grenze_abwesend and clid in self.abwesend_seit and now - self.abwesend_seit[clid] >= grenze_abwesend:
                grund = tr_bot("abwesend oder Lautsprecher aus")
            if grund and self.verschieben(client, afk_cid):
                self.afk_verschoben[clid] = (client["cid"], now)
                self.abwesend_seit.pop(clid, None)
                ereignis(f"AFK: {client['client_nickname']} ({grund}) in den AFK-Channel verschoben.")
                self.nachricht(client, a.get("nachricht"))

    # --- 2. Musikbot ---

    def musikbot(self, leute, channels):
        m = self.s["musikbot"]
        name = str(m.get("name") or "").strip().lower()
        bot = next((c for c in leute if name and name in c.get("client_nickname", "").lower()), None)
        heimat = find_channel(channels, m.get("heimat_channel"))
        if not heimat:
            self.warn_once("musik-heimat", tr_bot("Musikbot: Channel \"{heimat_channel}\" nicht gefunden.", heimat_channel=m.get('heimat_channel')))

        # Panda benennt den Song-Channel in "🎵 Titel" um, solange etwas läuft.
        spielt, titel = True, None
        song_cid = str(m.get("song_channel_id") or "0")
        if song_cid != "0":
            song = next((c for c in channels if c["cid"] == song_cid), None)
            if song is None:
                self.warn_once("musik-song", tr_bot("Musikbot: Song-Channel mit der ID {song_cid} nicht gefunden.", song_cid=song_cid))
            else:
                zeichen = str(m.get("laeuft_zeichen") or "🎵")
                spielt = song.get("channel_name", "").startswith(zeichen)
                titel = song["channel_name"][len(zeichen):].strip() if spielt else None
        self.musik = {"name": bot["client_nickname"], "cid": bot["cid"], "titel": titel} if bot else None

        if not bot or not heimat or bot["cid"] == heimat:
            self.musik_allein_seit = self.musik_still_seit = None
            return

        now = time.time()
        zuhoerer = [c for c in leute if c["cid"] == bot["cid"] and c["clid"] != bot["clid"] and not self.ist_bot(c)]
        self.musik_allein_seit = None if zuhoerer else (self.musik_allein_seit or now)
        self.musik_still_seit = None if spielt else (self.musik_still_seit or now)

        grund = None
        grenze_allein = minuten(m.get("allein_minuten")) * 60
        grenze_still = minuten(m.get("ohne_musik_minuten")) * 60
        if grenze_allein and self.musik_allein_seit and now - self.musik_allein_seit >= grenze_allein:
            grund = tr_bot("allein im Channel")
        elif grenze_still and self.musik_still_seit and now - self.musik_still_seit >= grenze_still:
            grund = tr_bot("spielt nichts")
        if grund and self.verschieben(bot, heimat):
            ereignis(tr_bot("Musikbot: {client_nickname} ({grund}) zurück nach {heimat_channel}.", client_nickname=bot['client_nickname'], grund=grund, heimat_channel=m.get('heimat_channel')))
            self.musik_allein_seit = self.musik_still_seit = None

    # --- 3. Begrüßung ---

    def begruessen(self, leute):
        menschen = {c["clid"]: c for c in leute if not self.ist_bot(c)}
        if self.bekannt is None:
            # Nach dem Start: wer schon da ist, wird nicht begrüßt.
            self.bekannt = set(menschen)
            return
        text = str(self.s["begruessung"].get("text") or "")
        for clid in menschen.keys() - self.bekannt:
            client = menschen[clid]
            self.nachricht(client, text.replace("{name}", client.get("client_nickname", ""))
                                       .replace("{online}", str(len(menschen))))
            log(tr_bot("Begrüßt: {client_nickname}", client_nickname=client.get('client_nickname')))
        self.bekannt = set(menschen)

    # --- 4. Statistik für die Webseite ---

    def statistik(self, leute, channels):
        """
        Merkt sich, wie viele heute wann online waren, wer wie lange da war und wer kam und ging. Dazu die gesamte
        Online-Zeit jeder Person für Ränge und Bestenliste, die in daten.json auch einen Neustart übersteht.
        """
        now = time.time()
        tag = time.strftime("%Y-%m-%d")
        if tag != self.tag:
            self.tag, self.verlauf, self.heute = tag, [], {}
        menschen = [c for c in leute if self.ist_mensch(c)]

        # Pro Minute ein Wert, und zwar der höchste in dieser Minute.
        if self.verlauf and int(self.verlauf[-1][0] // 60) == int(now // 60):
            self.verlauf[-1] = (self.verlauf[-1][0], max(self.verlauf[-1][1], len(menschen)))
        else:
            self.verlauf.append((now, len(menschen)))

        # Nach einer Pause (TS-Server weg) zählt die Zeit dazwischen nicht.
        schritt = now - self.letzte_runde if now - self.letzte_runde < 60 else 0
        self.letzte_runde = now

        # Wer mit derselben Identität doppelt drin ist (PC und Handy), hat zwei Verbindungen, aber nur eine Zeit.
        # Deshalb pro Person nur einmal zählen, sonst läuft ihre Online-Zeit doppelt so schnell.
        # Zeit im AFK-Channel zählt nur, wenn das so eingestellt ist. Sonst könnte man sich Ränge erschlafen.
        # Bei mehreren Verbindungen reicht es, wenn eine davon nicht im AFK-Channel ist.
        afk = None if self.s["raenge"].get("afk_zaehlt") else afk_channel(channels, self.s["afk"].get("channel"))
        personen = {}                # Schlüssel -> (Name, zählt für Ränge)
        for c in menschen:
            key = c.get("client_database_id") or c["clid"]
            _, zaehlt = personen.get(key, ("", False))
            personen[key] = (c.get("client_nickname", ""), zaehlt or c["cid"] != afk)

        for key, (name, _) in personen.items():
            eintrag = self.heute.setdefault(key, {"kam": now, "sekunden": 0})
            eintrag.update(name=name, zuletzt=now)
            eintrag["sekunden"] += schritt

        zeiten = self.daten["zeiten"]
        for c in menschen:
            cldbid = c.get("client_database_id")
            if not cldbid or cldbid not in personen:
                continue
            name, zaehlt = personen.pop(cldbid)
            eintrag = zeiten.setdefault(cldbid, {"sekunden": 0})
            eintrag.update(name=name, zuletzt=now)
            if zaehlt:
                eintrag["sekunden"] += schritt
        if now - self.daten_zeit >= SPEICHERN_SEKUNDEN:
            self.daten_sichern()

        da = {c["clid"]: c.get("client_nickname", "") for c in menschen}
        if self.anwesend is not None:
            for clid in da.keys() - self.anwesend.keys():
                ereignis(tr_bot("{name} ist gekommen.", name=da[clid]), konsole=False)
            for clid in self.anwesend.keys() - da.keys():
                ereignis(tr_bot("{name} ist gegangen.", name=self.anwesend[clid]), konsole=False)
        self.anwesend = da

    # --- 5. Spieleserver: Status, Steuer-Channels, Starten ---

    def panel_eintrag(self, panel_id):
        return next((p for p in self.s["panels"] if p.get("id") == panel_id), None)

    def steuerer(self, srv):
        """
        Womit der Bot diesen Server startet und stoppt: (Panel oder Skript, Server-ID, Name für Meldungen), oder
        (None, Grund, "") wenn er ihn nicht steuern kann.
        """
        art = srv.get("steuerung")
        if art == "panel":
            p = self.panel_eintrag(srv.get("panel"))
            sid = str(srv.get("panel_server_id") or "").strip()
            if p is None or not str(p.get("api_key") or "").strip():
                return None, tr_bot("Das Panel dazu ist nicht verbunden (Verwaltung → Verbindung)."), ""
            if not sid:
                return None, tr_bot("Die Server-ID im Panel fehlt (Bearbeiten)."), ""
            return Panel(str(p.get("api_url") or ""), str(p["api_key"]).strip()), sid, str(p.get("name") or "Panel")
        if art == "skript":
            url, key = str(srv.get("skript_url") or "").strip(), str(srv.get("skript_key") or "").strip()
            if not url:
                return None, tr_bot("Die Adresse fürs Skript fehlt (Bearbeiten)."), ""
            return Skript(url, key), str(srv.get("name") or "Server"), tr_bot("Dein Skript")
        return None, tr_bot("Für diesen Server zeigt der Bot nur den Status."), ""

    def steuer_fehlt(self, srv):
        """Leer, wenn der Bot den Server starten und stoppen kann, sonst der Grund."""
        ziel, grund, _ = self.steuerer(srv)
        return "" if ziel is not None else grund

    def abfragen(self, srv):
        """Fragt einen Spieleserver ab und merkt sich das Ergebnis in self.spiele."""
        name = str(srv.get("name") or "Server")
        info = self.spiele.setdefault(name, {"host": None, "gesucht": 0})
        info.update(online=None, max=None, panel=None)
        spiel = str(srv.get("spiel") or "steam").lower()
        host, _, port = str(srv.get("adresse") or "").strip().rpartition(":")

        if spiel not in SPIEL_ARTEN:
            self.warn_once(f"spiel-{name}", tr_bot("{name}: Spiel \"{spiel}\" kenne ich nicht (steam, minecraft oder "
                                                   "anderes).", name=name, spiel=spiel))
        elif spiel in SPIELE and host and port.isdigit():
            abfrage, suche = SPIELE[spiel]

            def versuchen(*hosts):
                for h in dict.fromkeys(filter(None, hosts)):
                    try:
                        info["online"], info["max"] = abfrage(f"{h}:{port}")
                        info["host"] = h
                        return True
                    except (OSError, ValueError):
                        pass
                return False

            # Auf derselben Kinetic-Maschine ist die öffentliche IP oft nicht erreichbar: dann intern suchen.
            if not versuchen(info["host"], host) and time.time() - info["gesucht"] > SUCHEN_SEKUNDEN:
                info["gesucht"] = time.time()
                gefunden = suche(int(port))
                if gefunden and versuchen(gefunden):
                    log(tr_bot("{name}: im internen Netz gefunden unter {gefunden}:{port}.", name=name, gefunden=gefunden, port=port))

        ziel, sid, wer = self.steuerer(srv)
        if ziel is not None:
            try:
                info["panel"] = ziel.zustand(sid)
            except (OSError, ValueError) as e:
                hinweis = (tr_bot("Stimmen Adresse und Schlüssel des Panels und die Server-ID?") if isinstance(ziel, Panel)
                           else tr_bot("Antwortet das Skript auf „status“ mit {\"laeuft\": true}?"))
                self.warn_once(f"panel-{name}", tr_bot("{name}: {wer} antwortet nicht ({e}). {hinweis}", name=name, wer=wer, e=e, hinweis=hinweis))

        if info["online"] is not None:
            info["zustand"] = "online"
        elif info["panel"] == "running" and (not host or spiel == "anderes"):
            info["zustand"] = "online"  # keine Adresse zum Abfragen: dem Panel glauben
        elif info["panel"] in ("running", "starting"):
            info["zustand"] = "startet"  # läuft laut Panel, antwortet aber noch nicht
        elif info["panel"] == "stopping":
            info["zustand"] = "stoppt"
        else:
            info["zustand"] = "offline"
        return info

    def status_text(self, srv, info):
        vorlagen = {
            "online": srv.get("text") or "{name}: {online}/{max}",
            "startet": srv.get("startet_text") or "{name}: startet …",
            "stoppt": "{name}: stoppt …",
            "offline": srv.get("offline_text") or "{name}: offline",
        }
        text = str(vorlagen[info["zustand"]])
        if info["zustand"] == "online" and info["online"] is None:
            text = tr_bot("{name}: läuft")
        text = (text.replace("{name}", str(srv.get("name") or ""))
                    .replace("{online}", str(info["online"])).replace("{max}", str(info["max"])))
        # Vorne steht immer das Zeichen für den Zustand, auch bei eigenen Texten. Nur ältere Emojis: Das TS6-Programm
        # zeigt neuere wie 🟢 gar nicht an. Ein Zeichen, das schon vorne steht, wird ersetzt.
        zeichen = {"online": "✅", "startet": "⏳", "stoppt": "⏳", "offline": "🔴"}
        text = text.lstrip("🟢🟡🟠🔴✅⏳⚪ ")
        return f"{zeichen[info['zustand']]} {text}"

    def spieleserver(self, leute, channels):
        online = {c["clid"]: c for c in leute}
        for srv in self.s["spieleserver"]:
            name = str(srv.get("name") or "Server")
            info = self.abfragen(srv)

            cid = channel_ref(channels, srv.get("status_channel_id"))
            channel = next((c for c in channels if c["cid"] == cid), None)
            neu = self.status_text(srv, info)[:40]  # länger erlaubt TeamSpeak nicht
            if channel and channel.get("channel_name") != neu:
                try:
                    self.q.cmd("channeledit", {"cid": cid, "channel_name": neu})
                except QueryError as e:
                    log(tr_bot("{name}: Konnte den Status-Channel nicht umbenennen: {e}", name=name, e=e))

            # Wer den Server gestartet hat, bekommt Bescheid, sobald er läuft.
            if name in self.warten:
                clid, nickname, seit = self.warten[name]
                client = online.get(clid)
                if info["zustand"] == "online":
                    if client and client.get("client_nickname") == nickname:
                        self.nachricht(client, tr_bot("✅ {name} läuft jetzt. Viel Spaß!", name=name))
                    ereignis(tr_bot("{name} läuft wieder.", name=name))
                    del self.warten[name]
                elif time.time() - seit > 20 * 60:
                    del self.warten[name]

    def steuerung(self, leute, channels):
        """Wer in einen Steuer-Channel geht, startet den Server und wird gleich zurückgeschoben."""
        steuer = {}
        for srv in self.s["spieleserver"]:
            for key, aktion in (("start_channel_id", "start"), ("neustart_channel_id", "restart"),
                                ("stopp_channel_id", "stop")):
                cid = channel_ref(channels, srv.get(key))
                if cid:
                    steuer[cid] = (srv, aktion)
        if not steuer:
            return
        standard = next((c["cid"] for c in channels if c.get("channel_flag_default") == "1"),
                        channels[0]["cid"] if channels else None)
        for client in leute:
            clid = client["clid"]
            if client["cid"] not in steuer:
                self.letzter_channel[clid] = client["cid"]
                continue
            srv, aktion = steuer[client["cid"]]
            self.verschieben(client, self.letzter_channel.get(clid, standard))
            name = str(srv.get("name") or "Server")
            if not self.ist_bot(client) and name not in self.befehle_laufen:
                # Das Kinetic Panel kann bis zu 15 Sekunden brauchen. Verschoben ist die Person da schon.
                self.befehle_laufen.add(name)
                threading.Thread(target=self.steuer_befehl, args=(srv, aktion, client), daemon=True).start()
        online = {c["clid"] for c in leute}
        for clid in list(self.letzter_channel):
            if clid not in online:
                del self.letzter_channel[clid]

    def steuer_befehl(self, srv, aktion, client):
        try:
            self.nachricht(client, self.server_befehl(srv, aktion, client))
        except (OSError, ValueError, AttributeError) as e:
            log(tr_bot("Konnte {client_nickname} keine Nachricht schicken: {e}", client_nickname=client.get('client_nickname'), e=e))
        finally:
            self.befehle_laufen.discard(str(srv.get("name") or "Server"))

    def server_befehl(self, srv, aktion, client=None, von=""):
        """
        Startet, stoppt oder startet einen Spieleserver neu (aktion start, stop oder restart).
        client=None heißt: von der Webseite, von ist dann der Name des Kontos.
        """
        name = str(srv.get("name") or "Server")
        gruppen = list(srv.get("erlaubte_gruppen") or [])
        # Per TeamSpeak: entweder jeder (start_alle) oder nur die angehakten Gruppen. Keine Gruppe heißt niemand,
        # dann geht es nur über die Webseite. Ältere Einträge ohne start_alle: keine Gruppe heißt jeder.
        if client is not None and not srv.get("start_alle", not gruppen):
            if not gruppen:
                return tr_bot("{name} lässt sich nicht per TeamSpeak starten, nur über die Webseite.", name=name)
            if not self.client_gruppen(client) & self.gruppen_ids(gruppen):
                return tr_bot("Das dürfen nur diese Gruppen: {gruppen}.", gruppen=', '.join(gruppen))
        # Über den Stopp-Channel nur, wenn niemand spielt: Wer sich im TeamSpeak verklickt, soll keine Runde beenden.
        spieler = (self.spiele.get(name) or {}).get("online") or 0
        if client is not None and aktion == "stop" and spieler:
            return tr_bot("Auf {name} spielen gerade {spieler} Leute. Stoppen geht dann nur über die Webseite.", name=name, spieler=spieler)
        panel, sid, wer = self.steuerer(srv)
        if panel is None:
            return tr_bot("{name} kann ich nicht steuern. {sid}", name=name, sid=sid)

        now = time.time()
        sperre = minuten(srv.get("sperre_minuten", 5)) * 60
        if client is not None and now - self.sperre.get(name, 0) < sperre:
            rest = int((sperre - (now - self.sperre[name])) // 60) + 1
            return tr_bot("{name} wurde gerade erst gestartet oder gestoppt. Bitte warte noch {rest} min.", name=name, rest=rest)
        try:
            try:
                zustand = panel.zustand(sid)
            except ValueError:
                if isinstance(panel, Panel):
                    raise
                zustand = None  # ein Skript muss „status“ nicht kennen, dann einfach den Befehl schicken
            if aktion == "start" and zustand in ("running", "starting"):
                return tr_bot("{name} läuft schon (oder startet gerade).", name=name)
            if aktion == "stop" and zustand == "offline":
                return tr_bot("{name} ist schon aus.", name=name)
            if aktion == "restart" and zustand == "offline":
                aktion = "start"
            if isinstance(panel, Panel):
                panel.power(sid, aktion)
            else:
                panel.senden(aktion, name)
        except (OSError, ValueError) as e:
            log(tr_bot("{name}: {wer} antwortet nicht: {e}", name=name, wer=wer, e=e))
            return tr_bot("{wer} hat nicht geantwortet. Bitte versuch es später noch einmal.", wer=wer)

        self.sperre[name] = now
        wort = {"start": tr_bot("gestartet"), "restart": tr_bot("neu gestartet"), "stop": tr_bot("gestoppt")}[aktion]
        wer = client.get("client_nickname") if client is not None else tr_bot("{von} über die Webseite", von=von or tr_bot("jemand"))
        ereignis(f"{name} wird {wort} (durch {wer}).")
        if client is not None and aktion != "stop":
            self.warten[name] = (client["clid"], client.get("client_nickname"), now)
        self.status_zeit = 0  # gleich den neuen Zustand anzeigen
        if aktion == "stop":
            return tr_bot("{name} wird gestoppt.", name=name)
        if client is None:
            return tr_bot("{name} wird {wort}. Das dauert ein paar Minuten.", name=name, wort=wort)
        return tr_bot("{name} wird {wort}. Das dauert ein paar Minuten, ich sage dir Bescheid, sobald er läuft.", name=name, wort=wort)

    # --- 6. Ränge nach Online-Zeit ---

    def rang(self, sekunden):
        """Die höchste erreichte Stufe (0 = unterste), -1 = noch keine."""
        stufen = self.s["raenge"].get("stufen") or []
        return max((i for i, st in enumerate(stufen) if sekunden >= minuten(st.get("stunden")) * 3600), default=-1)

    def rang_bild(self, i):
        """
        Name des Abzeichens einer Stufe für die Webseite: das im Assistenten zugeordnete Icon (ts_<ID>), sonst None.
        Absichtlich kein Ersatzbild: Was hier steht, soll auch im TeamSpeak zu sehen sein.
        """
        stufen = self.s["raenge"].get("stufen") or []
        icon_id = stufen[i].get("icon_id") if 0 <= i < len(stufen) else None
        if icon_id and f"ts_{icon_id}" in ICONS:
            return f"ts_{icon_id}"
        return None

    def rang_icon_id(self, i):
        """Wert für i_icon_id der Rang-Gruppe: das im Assistenten zugeordnete Icon. None, wenn der Rang keins hat."""
        icon_id = (self.s["raenge"].get("stufen") or [{}] * (i + 1))[i].get("icon_id")
        return icon_wert(int(icon_id)) if icon_id else None

    def raenge_zuruecksetzen(self, cldbid=None, von=""):
        """
        Online-Zeiten auf null, für alle oder nur für eine Person (cldbid), z. B. nach dem Testen oder beim Umzug auf
        einen neuen TS-Server. Dazu die Rang-Gruppen weg, auch bei Leuten, die gerade offline sind. Viele Befehle,
        deshalb im Hintergrund und langsam (geduldig).
        """
        zeiten = self.daten["zeiten"]
        ziele = [cldbid] if cldbid else list(zeiten)
        namen = [zeiten[k].get("name", "") for k in ziele if k in zeiten]
        for k in ziele:
            if k in zeiten:
                zeiten[k].update(sekunden=0, rang=-1)
        if not cldbid:
            self.daten["seit"] = time.time()
        self.daten_sichern()
        wer = tr_bot("von {name}", name=namen[0] or cldbid) if cldbid else tr_bot("von allen")
        ereignis(tr_bot("Webseite ({von}): Online-Zeit {wer} auf null gesetzt.", von=von, wer=wer))
        q, sgids = self.q, self.rang_gruppen()
        if q is None or not sgids:
            return
        weg = 0
        try:
            for sgid in sgids:
                for m in geduldig(q, "servergroupclientlist", {"sgid": sgid}):
                    if m.get("cldbid") and (not cldbid or str(m["cldbid"]) == str(cldbid)):
                        geduldig(q, "servergroupdelclient", {"sgid": sgid, "cldbid": m["cldbid"]})
                        weg += 1
        except QueryError as e:
            log(tr_bot("Ränge zurücksetzen: Nicht alle Rang-Gruppen weggenommen ({e}). Online-Leute korrigiert der "
                       "Bot selbst.", e=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Ränge zurücksetzen: TS-Server nicht erreichbar ({e}).", e=e))
        self.gruppen_zeit = 0
        ereignis(tr_bot("Ränge zurückgesetzt ({wer}): 1 Rang-Gruppe weggenommen.", wer=wer) if weg == 1 else
                 tr_bot("Ränge zurückgesetzt ({wer}): {n} Rang-Gruppen weggenommen.", wer=wer, n=weg))

    def rang_gruppen(self):
        """Servergruppen-IDs der Stufen von unten nach oben, oder None, solange nicht alle im TeamSpeak angelegt sind."""
        sgids = [str(st.get("sgid") or "") for st in self.s["raenge"].get("stufen") or []]
        return sgids if sgids and all(s in self.gruppen for s in sgids) else None

    def raenge(self, leute):
        """
        Jeder bekommt genau die Rang-Gruppe, die zu seiner Online-Zeit passt. Andere Ränge nimmt der Bot wieder weg,
        auch wenn sie jemand von Hand vergeben hat. Wer aufsteigt, wird im Channel-Chat gefeiert.
        """
        r = self.s["raenge"]
        sgids = self.rang_gruppen()
        if sgids is None:
            if self.rang_job:
                return   # richtet sie gerade ein
            self.warn_once("raenge-gruppen", tr_bot("Ränge: Die Rang-Gruppen fehlen im TeamSpeak. Auf der Webseite unter "
                                             "Bot → Ränge bei „Einstellungen der Ränge“ auf Speichern "
                                             "drücken, dann legt der Bot sie an."))
            return
        alle = set(sgids)
        stufen = r["stufen"]
        now = time.time()
        for c in leute:
            cldbid = c.get("client_database_id")
            if not cldbid or not self.ist_mensch(c) or now - self.rang_fehler.get(cldbid, 0) < 300:
                continue
            eintrag = self.daten["zeiten"].get(cldbid) or {"sekunden": 0}
            stufe = self.rang(eintrag["sekunden"])
            soll = {sgids[stufe]} if stufe >= 0 else set()
            hat = self.client_gruppen(c) & alle
            if hat == soll:
                continue
            try:
                for sgid in hat - soll:
                    self.q.cmd("servergroupdelclient", {"sgid": sgid, "cldbid": cldbid})
                for sgid in soll - hat:
                    self.q.cmd("servergroupaddclient", {"sgid": sgid, "cldbid": cldbid})
            except QueryError as e:
                self.rang_fehler[cldbid] = now
                log(tr_bot("Ränge: Konnte den Rang von {client_nickname} nicht ändern: {e}", client_nickname=c.get('client_nickname'), e=e))
                continue
            if cldbid not in self.daten["zeiten"]:
                continue
            # Nur bei einem echten Aufstieg feiern, nicht wenn jemand den Rang von Hand weggenommen hatte.
            if 0 <= stufe and stufe > eintrag.get("rang", -1):
                name = c.get("client_nickname", "")
                ereignis(tr_bot("Rang: {name} ist jetzt {name2}.", name=name, name2=stufen[stufe].get('name')))
                if r.get("ankuendigen") and r.get("text"):
                    self.ankuendigen(c, str(r["text"]).replace("{name}", name)
                                     .replace("{rang}", str(stufen[stufe].get("name", "")))
                                     .replace("{stunden}", str(int(eintrag["sekunden"] // 3600))))
            eintrag["rang"] = stufe

    def rang_gruppen_einrichten(self, weg=(), anlegen=True):
        """
        Legt die Rang-Gruppen als Kopie der Standardgruppe (Guest) an. Mit einer leeren Gruppe würde ein Gast die
        Guest-Rechte verlieren und niemanden mehr sehen, denn TeamSpeak nimmt ihm Guest weg, sobald er eine andere
        Gruppe hat. Dazu der Schutz, damit niemand außer dem Bot Ränge vergibt, und das passende Abzeichen.
        weg: Gruppen von gelöschten Stufen, die im TeamSpeak gelöscht werden.
        Sind viele Befehle, deshalb im Hintergrund mit einer Sekunde Pause dazwischen (Flood-Schutz).
        """
        q = self.q
        if q is None:
            return
        stufen = self.s["raenge"]["stufen"]
        fertig = 0
        self.rang_job = {"stand": "Anfang"}
        try:
            info = (q.cmd("serverinfo") or [{}])[0]
            guest = str(info.get("virtualserver_default_server_group") or "")
            vorhanden = {g["sgid"]: g.get("name", "") for g in q.cmd("servergrouplist") if g.get("type") == "1"}
            for sgid in weg:
                if sgid in vorhanden:
                    time.sleep(1)
                    q.cmd("servergroupdel", {"sgid": sgid, "force": 1})
                    ereignis(tr_bot("Ränge: Gruppe „{sgid}“ gelöscht.", sgid=vorhanden.pop(sgid)))
            for i, st in enumerate(list(stufen) if anlegen else []):
                self.rang_job = {"stand": tr_bot("Rang {n} von {max}", n=i + 1, max=len(stufen))}
                name = rang_gruppe_name(st)
                sgid = str(st.get("sgid") or "")
                if sgid not in vorhanden:
                    sgid = next((s for s, n in vorhanden.items() if n == name), "")
                time.sleep(1)
                kopiert = not sgid
                if not sgid:
                    antwort = q.cmd("servergroupcopy", {"ssgid": guest, "tsgid": 0, "name": name, "type": 1})
                    sgid = neue_gruppen_id(q, "server", antwort, name)
                    if not sgid:
                        raise ValueError(tr_bot("der TS-Server hat keine Gruppen-ID zurückgegeben ({antwort})", antwort=antwort))
                    log(tr_bot("Ränge: Gruppe „{name}“ angelegt (ID {sgid}).", name=name, sgid=sgid))
                elif vorhanden[sgid] != name:
                    q.cmd("servergrouprename", {"sgid": sgid, "name": name})
                st["sgid"] = int(sgid)
                # b_group_is_permanent: Guest speichert seine Mitglieder nicht, die Kopie erbt das. Ohne das Recht
                # verliert man den Rang beim Verlassen und bekommt ihn bei jedem Betreten neu.
                rechte = [("i_group_needed_member_add_power", SCHUTZ_NUR_BOT),
                          ("i_group_needed_member_remove_power", SCHUTZ_NUR_BOT),
                          ("b_group_is_permanent", 1)]
                # Das Abzeichen, wenn im Assistenten eins zugeordnet ist. Sonst hätte eine frische Kopie das Icon
                # von Guest, das gehört dann weg.
                if self.rang_icon_id(i) is not None:
                    rechte.append(("i_icon_id", self.rang_icon_id(i)))
                elif kopiert:
                    time.sleep(1)
                    try:
                        q.cmd("servergroupdelperm", {"sgid": sgid, "permsid": "i_icon_id"})
                    except QueryError:
                        pass   # Guest hatte keins
                for perm, wert in rechte:
                    time.sleep(1)
                    q.cmd("servergroupaddperm", {"sgid": sgid, "permsid": perm, "permvalue": wert,
                                                 "permnegated": 0, "permskip": 0})
                fertig += 1
        except QueryError as e:
            log(tr_bot("Ränge: Beim Einrichten der Gruppen ging etwas nicht: {e}", e=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Ränge: Gruppen einrichten abgebrochen ({e}).", e=e))
        finally:
            self.rang_job = None
        try:
            save_settings(self.s)
        except OSError as e:
            log(tr_bot("Ränge: Konnte die Gruppen-IDs nicht in manage.json speichern: {e}", e=e))
        self.gruppen_zeit = 0  # gleich neu holen, damit Bot und Webseite die Gruppen kennen
        if anlegen:
            ereignis(tr_bot("Ränge: {fertig} von {anzahl} Gruppen im TeamSpeak eingerichtet.", fertig=fertig, anzahl=len(stufen)))

    # --- 7. Eigene Räume ---

    def raeume(self, leute, channels):
        """
        Wer in den Knopf-Channel geht, bekommt einen eigenen Raum und wird hineingeschoben. Ist ein Raum eine Weile
        leer, löscht ihn der Bot wieder.
        """
        r = self.s["raeume"]
        raeume = self.daten["raeume"]
        now = time.time()
        ids = {c["cid"] for c in channels}
        besetzt = {c["cid"] for c in leute}
        grenze = max(1.0, minuten(r.get("leer_minuten"))) * 60
        geaendert = False
        for cid, raum in list(raeume.items()):
            if cid not in ids:  # von Hand gelöscht, oder der TS-Server wurde neu gestartet
                del raeume[cid]
                self.leer_seit.pop(cid, None)
                geaendert = True
            elif cid in besetzt:
                self.leer_seit.pop(cid, None)
            elif now - self.leer_seit.setdefault(cid, now) >= grenze:
                try:
                    self.q.cmd("channeldelete", {"cid": cid, "force": 0})
                    ereignis(tr_bot("Raum „{titel}“ war leer und ist gelöscht.", titel=raum.get('titel')))
                except QueryError as e:
                    if e.code != 768:  # 768 „invalid channelID“: war schon weg
                        log(tr_bot("Konnte den leeren Raum /{cid} nicht löschen: {e}", cid=cid, e=e))
                        self.leer_seit[cid] = now  # in einer Weile nochmal
                        continue
                del raeume[cid]
                self.leer_seit.pop(cid, None)
                geaendert = True

        if self.raeume_knopf(leute, channels) or geaendert:
            self.daten_sichern()

    def raeume_knopf(self, leute, channels):
        """Wer im Knopf-Channel ist, bekommt seinen Raum. Gibt True zurück, wenn ein neuer Raum entstanden ist."""
        r = self.s["raeume"]
        geaendert = False
        knopf = channel_ref(channels, r.get("knopf_cid")) if r.get("aktiv") else None
        if r.get("aktiv") and not knopf:
            self.warn_once("raeume-knopf", tr_bot("Eigene Räume: Den Knopf-Channel gibt es nicht. Auf der Webseite unter "
                                           "Bot → Funktionen → Eigene Räume auf Speichern drücken, dann legt der Bot ihn an."))
        if knopf:
            for client in leute:
                if client["cid"] != knopf:
                    self.raum_vorher[client["clid"]] = client["cid"]
                elif self.ist_mensch(client):
                    geaendert = self.raum_geben(client, channels, knopf) or geaendert
            online = {c["clid"] for c in leute}
            for clid in list(self.raum_vorher):
                if clid not in online:
                    del self.raum_vorher[clid]
        return geaendert

    def raum_name(self, client, channels, eltern):
        """„Leas Raum“, aus der Vorlage in den Einstellungen. Gibt es den Namen unter eltern schon, mit Nummer dahinter."""
        nick = client.get("client_nickname", "")
        vorlage = str(self.s["raeume"].get("name") or "{name}s Raum")
        if nick[-1:].lower() in ("s", "ß", "x", "z"):
            vorlage = vorlage.replace("{name}s", "{name}'")  # „Jonas' Raum“ statt „Jonass Raum“
        titel = vorlage.replace("{name}", nick).strip()[:40] or nick[:40]  # länger erlaubt TeamSpeak nicht
        vergeben = {c.get("channel_name") for c in channels if c.get("pid") == eltern}
        basis, n = titel, 2
        while titel in vergeben:
            titel = f"{basis[:36]} {n}"
            n += 1
        return titel

    def raum_stufe(self):
        """Index der Rang-Stufe aus „ab Rang“ (Bot → Funktionen → Eigene Räume), None = kein Rang gewählt, -1 = unbekannt."""
        name = str(self.s["raeume"].get("ab_rang") or "").strip().lower()
        if not name:
            return None
        stufen = self.s["raenge"].get("stufen") or []
        return next((i for i, st in enumerate(stufen) if str(st.get("name", "")).strip().lower() == name), -1)

    def raum_verboten(self, client):
        """
        None, wenn jemand sich einen Raum machen darf, sonst die freundliche Nachricht, warum nicht. Erlaubt ist, wer in
        einer angehakten Gruppe ist ODER mindestens den Rang „ab Rang“ hat (nach Online-Zeit, auch höhere Ränge).
        Nichts angehakt und kein Rang gewählt heißt: alle.
        """
        r = self.s["raeume"]
        gruppen = [g for g in r.get("erlaubte_gruppen") or [] if str(g).strip()]
        stufe = self.raum_stufe()
        if not gruppen and stufe is None:
            return None
        if gruppen and self.client_gruppen(client) & self.gruppen_ids(gruppen):
            return None
        if stufe == -1:
            self.warn_once("raeume-rang", tr_bot("Eigene Räume: Den Rang „{ab_rang}“ gibt es nicht mehr. Auf der "
                                                 "Webseite unter Bot → Funktionen → Eigene Räume einen anderen "
                                                 "wählen.", ab_rang=r.get('ab_rang')))
        oder = tr_bot(" oder in der Gruppe {gruppen}", gruppen=' / '.join(gruppen)) if gruppen else ""
        if stufe is None or stufe < 0:
            if not gruppen:
                return tr_bot("Eigene Channels sind gerade nicht freigegeben.")
            return tr_bot("Einen eigenen Channel gibt es nur in der Gruppe {gruppen}.", gruppen=' / '.join(gruppen))
        sekunden = (self.daten["zeiten"].get(client.get("client_database_id") or "") or {}).get("sekunden", 0)
        if self.rang(sekunden) >= stufe:
            return None
        st = self.s["raenge"]["stufen"][stufe]
        fehlt = max(0.0, minuten(st.get("stunden")) * 3600 - sekunden)
        rest = f"{math.ceil(fehlt / 60)} Minuten" if fehlt < 3600 else f"{math.ceil(fehlt / 3600)} h"
        return (tr_bot("Einen eigenen Channel gibt es ab Rang {name}{oder}. Dir fehlen noch {rest} online, dann bist "
                       "du dabei. Bis bald! 🙂", name=st.get('name'), oder=oder, rest=rest))

    @staticmethod
    def knopf_icon(channels, knopf):
        """CRC32 des Icons am Knopf-Channel (für neue Räume), None, wenn er keins hat."""
        roh = next((c.get("channel_icon_id") for c in channels if c.get("cid") == knopf), None)
        try:
            crc = int(roh or 0) % 2 ** 32   # TeamSpeak liefert die Prüfsumme manchmal mit Vorzeichen
        except (TypeError, ValueError):
            return None
        return crc or None

    def raum_geben(self, client, channels, knopf):
        """
        Legt den Raum für jemanden im Knopf-Channel an, als Unterchannel des Knopf-Channels. So bleibt es bei einem
        Channel im Baum, egal wie viele Räume offen sind. Gibt True zurück, wenn ein neuer Raum entstanden ist.
        """
        r = self.s["raeume"]
        raeume = self.daten["raeume"]
        name = client.get("client_nickname", "")
        cldbid = client.get("client_database_id", "")
        standard = next((c["cid"] for c in channels if c.get("channel_flag_default") == "1"), channels[0]["cid"])
        zurueck = self.raum_vorher.get(client["clid"], standard)
        nein = self.raum_verboten(client)
        if nein:
            self.verschieben(client, zurueck)
            self.nachricht(client, nein)
            return False
        # Höchstens ein Raum pro Person: Wer schon einen hat, landet in seinem.
        eigener = next((cid for cid, raum in raeume.items() if cldbid and raum.get("besitzer") == cldbid), None)
        if eigener:
            self.verschieben(client, eigener)
            self.nachricht(client, tr_bot("Du hast schon einen eigenen Raum, ich habe dich hineingeschoben."))
            return False
        titel = self.raum_name(client, channels, knopf)
        try:
            # Halb-dauerhaft: Der Channel überlebt, dass die Web Query sofort wieder weg ist, aber keinen Neustart
            # des TS-Servers. channel_order 0: neue Räume stehen oben.
            antwort = self.q.cmd("channelcreate", {"channel_name": titel, "cpid": knopf, "channel_order": 0,
                                                   "channel_flag_semi_permanent": 1})
            cid = str((antwort or [{}])[0].get("cid") or "")
            if not cid.isdigit():
                raise QueryError(0, tr_bot("keine Channel-ID zurückbekommen"))
        except QueryError as e:
            log(tr_bot("Eigene Räume: Konnte für {name} keinen Raum anlegen: {e}", name=name, e=e))
            self.verschieben(client, zurueck)
            self.nachricht(client, tr_bot("Ich konnte gerade keinen Raum für dich anlegen. Versuch es bitte später noch einmal."))
            return False
        raeume[cid] = {"besitzer": cldbid, "name": name, "titel": titel, "seit": time.time()}
        self.verschieben(client, cid)
        cgid = str(r.get("besitzer_cgid") or "")
        if cgid and cldbid:
            try:
                self.q.cmd("setclientchannelgroup", {"cgid": cgid, "cid": cid, "cldbid": cldbid})
            except QueryError as e:
                log(tr_bot("Eigene Räume: Konnte {name} nicht zum {besitzer_gruppe} machen: {e}", name=name, besitzer_gruppe=BESITZER_GRUPPE, e=e))
        # Die „needed“-Rechte des Bots wieder herausnehmen, sonst darf der Besitzer nichts ändern. Dazu bekommt der Raum
        # das Icon des Knopf-Channels (z. B. das Voice-Icon), sonst sieht er im Baum so leer aus. Hochladen dürfen dort
        # nur Admins, dafür gibt es den Upload-Channel.
        threading.Thread(target=self.channels_einrichten, args=([cid], self.knopf_icon(channels, knopf), True),
                         daemon=True).start()
        ereignis(tr_bot("Raum „{titel}“ für {name} angelegt.", titel=titel, name=name))
        return True

    def raum_einrichten(self, cids):
        """
        Gibt Knopf-Channel (und Bereich) für Admins frei und legt die Channelgruppe „Raum-Besitzer“ an bzw. setzt ihre
        Rechte so, wie es unter Bot → Funktionen → Eigene Räume angehakt ist. Im Hintergrund, mit Pausen (Flood-Schutz).
        """
        self.channels_einrichten(cids, kein_upload=True)   # im Knopf-Channel lädt niemand etwas hoch
        q = self.q
        if q is None:
            return
        r = self.s["raeume"]
        darf = r.get("besitzer_darf") or []
        soll = {"i_group_needed_member_add_power": SCHUTZ_NUR_BOT, "i_group_needed_member_remove_power": SCHUTZ_NUR_BOT}
        verwaltet = set()
        for key, _, rechte in BESITZER_RECHTE:
            verwaltet |= rechte.keys()
            if key in darf:
                soll.update(rechte)
        if "rauswerfen" in darf:  # auf der Seite Gruppen passend zu den anderen Gruppen ausgerechnet
            soll["i_client_kick_from_channel_power"] = int(r.get("werfen_power") or RAUM_WERFEN_POWER)
        try:
            time.sleep(1)
            vorhanden = {g["cgid"]: g.get("name", "") for g in q.cmd("channelgrouplist") if g.get("type") == "1"}
            cgid = str(r.get("besitzer_cgid") or "")
            if cgid not in vorhanden:
                cgid = next((c for c, n in vorhanden.items() if n == BESITZER_GRUPPE), "")
            if not cgid:
                time.sleep(1)
                antwort = q.cmd("channelgroupadd", {"name": BESITZER_GRUPPE, "type": 1})
                cgid = neue_gruppen_id(q, "channel", antwort, BESITZER_GRUPPE)
                if not cgid:
                    raise ValueError(tr_bot("der TS-Server hat keine Gruppen-ID zurückgegeben ({antwort})", antwort=antwort))
                ereignis(f"Channelgruppe „{BESITZER_GRUPPE}“ angelegt.")
            r["besitzer_cgid"] = int(cgid)
            save_settings(self.s)
            time.sleep(1)
            ist = {p.get("permsid"): str(p.get("permvalue"))
                   for p in q.cmd("channelgrouppermlist", {"cgid": cgid}, flags=("-permsid",))}
            befehle = [("channelgroupaddperm", {"cgid": cgid, "permsid": perm, "permvalue": wert})
                       for perm, wert in soll.items() if ist.get(perm) != str(wert)]
            befehle += [("channelgroupdelperm", {"cgid": cgid, "permsid": perm})
                        for perm in verwaltet - soll.keys() if perm in ist]
            for befehl, werte in befehle:
                time.sleep(1)
                q.cmd(befehl, werte)
            # Die ausgelesenen Rechte (Seite Gruppen) gleich mitführen, sonst zeigen sie bis zum Neuladen den alten Stand.
            for g in (self.rechte or {}).get("gruppen", []):
                if g["art"] == "Channel" and g["id"] == cgid:
                    g["geschuetzt"] = "raum"
                    for befehl, werte in befehle:
                        if befehl == "channelgroupaddperm":
                            g["rechte"][werte["permsid"]] = {"permsid": werte["permsid"], "permvalue": str(werte["permvalue"]),
                                                             "permnegated": "0"}
                        else:
                            g["rechte"].pop(werte["permsid"], None)
        except QueryError as e:
            log(tr_bot("Eigene Räume: Die Gruppe „{besitzer_gruppe}“ einrichten ging nicht: {e}", besitzer_gruppe=BESITZER_GRUPPE, e=e))
        except (OSError, ValueError) as e:
            log(tr_bot("Eigene Räume: Gruppe einrichten abgebrochen ({e}).", e=e))

    # --- 8. Rechte der Gruppen (Seite Gruppen) ---

    def rechte_vormerken(self, aenderungen, titel):
        """
        Nimmt Rechte-Änderungen von den Seiten Gruppen und Channels an: Liste von (Gruppe, Recht, Wert), Wert None nimmt
        das Recht heraus. Die ausgelesenen Rechte (self.rechte, self.kanal_rechte) zeigen sie sofort, so kann man gleich
        die nächste Gruppe oder den nächsten Channel einstellen. An den TS-Server schickt sie rechte_setzen im
        Hintergrund, eine pro Sekunde (Flood-Schutz), der Reihe nach.
        """
        befehle = []
        for gruppe, perm, wert in aenderungen:
            # „Kanal“ sind die Rechte eines Channels selbst (Seite Channels), sonst die einer Server- oder Channelgruppe.
            art, feld = {"Server": ("servergroup", "sgid"), "Channel": ("channelgroup", "cgid"),
                         "Kanal": ("channel", "cid")}[gruppe["art"]]
            alt = gruppe["rechte"].get(perm) or {}
            if isinstance(wert, dict):  # Passwort oder Höchstzahl eines Channels: kein Recht, sondern channeledit
                befehle.append((gruppe, perm, "channeledit", dict(wert, cid=gruppe["id"])))
                gruppe[perm] = bool(wert["channel_password"]) if perm == "passwort" else wert.get("channel_maxclients")
            elif wert is None:
                befehle.append((gruppe, perm, f"{art}delperm", {feld: gruppe["id"], "permsid": perm}))
                gruppe["rechte"].pop(perm, None)
            else:
                werte = {feld: gruppe["id"], "permsid": perm, "permvalue": wert}
                if gruppe["art"] == "Server":
                    werte.update(permnegated=0, permskip=alt.get("permskip") or 0)
                befehle.append((gruppe, perm, f"{art}addperm", werte))
                gruppe["rechte"][perm] = {"permsid": perm, "permvalue": str(wert), "permnegated": "0",
                                          "permskip": alt.get("permskip") or "0"}
        with self.rechte_sperre:
            self.rechte_schlange.append((befehle, titel))
            if self.rechte_job:
                self.rechte_job["offen"] += len(befehle)
                return
            self.rechte_job = {"titel": titel, "offen": len(befehle)}
        threading.Thread(target=self.rechte_setzen, daemon=True).start()

    def rechte_setzen(self):
        """
        Schickt die vorgemerkten Rechte-Änderungen (siehe rechte_vormerken) an den TS-Server, bis keine mehr da sind.
        Meldet der TS-Server zu viele Anfragen, wartet geduldig und versucht es noch einmal. Was trotzdem nicht klappt,
        steht unter Aktivität, und die Seiten bitten darum, die Rechte neu zu laden.
        """
        while True:
            with self.rechte_sperre:
                if not self.rechte_schlange:
                    self.rechte_job = None
                    return
                befehle, titel = self.rechte_schlange.popleft()
                self.rechte_job["titel"] = titel
            fehler, fertig, gesendet = [], 0, 0
            for gruppe, perm, befehl, werte in befehle:
                q = self.q
                if q is None:
                    fehler.append(tr_bot("TS-Server nicht verbunden"))
                    break
                gesendet += 1
                try:
                    geduldig(q, befehl, werte)
                    falsch = self.channel_nachlesen(q, gruppe, perm, werte) if befehl == "channeledit" else None
                    if falsch:
                        fehler.append(f"{gruppe['name']}: {falsch}")
                    else:
                        fertig += 1
                except QueryError as err:
                    fehler.append(f"{gruppe['name']}: {perm} ({err})")
                except (OSError, ValueError) as err:
                    fehler.append(tr_bot("TS-Server nicht erreichbar ({err})", err=err))
                    break
                finally:
                    with self.rechte_sperre:
                        self.rechte_job["offen"] -= 1
            with self.rechte_sperre:
                self.rechte_job["offen"] -= len(befehle) - gesendet
            text = (tr_bot("Rechte für „{titel}“ übertragen: {fertig} von 1 Änderung.", titel=titel, fertig=fertig) if len(befehle) == 1 else
                    tr_bot("Rechte für „{titel}“ übertragen: {fertig} von {anzahl} Änderungen.", titel=titel, fertig=fertig, anzahl=len(befehle)))
            if fehler:
                text += tr_bot(" Nicht geklappt: ") + "; ".join(fehler[:4]) + (" …" if len(fehler) > 4 else "")
                self.rechte_fehler = text
            ereignis(text)

    def channel_nachlesen(self, q, kanal, perm, werte):
        """
        Nach channeledit (Passwort oder Höchstzahl, Seite Channels): nachlesen, ob der TS-Server es wirklich übernommen
        hat, und den echten Stand in die ausgelesenen Channel-Rechte eintragen. Gibt einen Fehlertext zurück oder None.
        """
        info = (geduldig(q, "channelinfo", {"cid": werte["cid"]}) or [{}])[0]
        if perm == "passwort":
            if "channel_flag_password" not in info:
                return None   # nichts zum Vergleichen
            kanal["passwort"] = info["channel_flag_password"] == "1"
            if kanal["passwort"] == bool(werte["channel_password"]):
                return None
            return (tr_bot("Passwort entfernen hat der TS-Server nicht übernommen") if kanal["passwort"] else
                    tr_bot("Passwort setzen hat der TS-Server nicht übernommen"))
        if "channel_maxclients" not in info:
            return None
        unbegrenzt = info.get("channel_flag_maxclients_unlimited") == "1" or num(info, "channel_maxclients") < 0
        kanal["plaetze"] = None if unbegrenzt else num(info, "channel_maxclients")
        if kanal["plaetze"] == werte.get("channel_maxclients"):
            return None
        return tr_bot("Höchstzahl hat der TS-Server nicht übernommen (jetzt: {plaetze})", plaetze=kanal['plaetze'] or tr_bot('unbegrenzt'))

    # --- 9. Neue Channels nach Vorlage (Einstellungen) ---

    def neue_channels(self, channels):
        """
        Bemerkt Channels, die seit der letzten Runde dazugekommen sind, und stellt sie einmal nach der Vorlage ein
        (Bot → Funktionen → Neue Channels). Auch eigene Räume, aber nicht, was die Webseite selbst anlegt (Spieleserver,
        Knopf-Channel). Beim Start und nach einem Verbindungsabbruch zählen die vorhandenen Channels nicht als neu.
        """
        ids = {c["cid"] for c in channels}
        neu = ids - self.channel_ids if self.channel_ids is not None else set()
        self.channel_ids = ids
        # Erst eine Runde später, dann hat die Webseite ihre eigenen Channels sicher schon eingetragen.
        neu, self.channel_warten = (self.channel_warten & ids) - self.channel_selbst, neu
        if neu and self.s["neue_channels"].get("aktiv"):
            namen = {c["cid"]: c.get("channel_name", "") for c in channels}
            liste = [(cid, namen[cid]) for cid in sorted(neu, key=int) if not ist_spacer(namen[cid])]
            threading.Thread(target=self.vorlage_setzen, args=(liste,), daemon=True).start()

    def vorlage_setzen(self, kanaele):
        """Stellt neue Channels nach der Vorlage ein: Liste von (Channel-ID, Name). Im Hintergrund, mit Pausen."""
        v = self.s["neue_channels"]
        soll = {"i_channel_needed_join_power": IMMER if v.get("rein") == "admins" else None,
                "i_ft_needed_file_upload_power": IMMER if v.get("hochladen") == "admins" else None,
                # Alle sehen, wer drin ist, und alle dürfen reden.
                "i_channel_needed_subscribe_power": None, "i_client_needed_talk_power": None}
        for cid, name in kanaele:
            q = self.q
            if q is None:
                return
            try:
                time.sleep(1)
                ist = {p.get("permsid"): str(p.get("permvalue"))
                       for p in q.cmd("channelpermlist", {"cid": cid}, flags=("-permsid",))}
                # In eigenen Räumen bleibt Hochladen immer den Admins vorbehalten, auch wenn die Vorlage „alle“ sagt.
                wie = dict(soll, i_ft_needed_file_upload_power=IMMER) if cid in self.daten["raeume"] else soll
                for perm, wert in wie.items():
                    if wert is None and ist.get(perm, "0") != "0":
                        befehl, werte = "channeldelperm", {"cid": cid, "permsid": perm}
                    elif wert is not None and ist.get(perm) != str(wert):
                        befehl, werte = "channeladdperm", {"cid": cid, "permsid": perm, "permvalue": wert}
                    else:
                        continue
                    time.sleep(1)
                    q.cmd(befehl, werte)
                ereignis(tr_bot("Neuer Channel „{name}“ nach der Vorlage eingestellt.", name=name))
            except QueryError as err:
                log(tr_bot("Neuer Channel „{name}“: Vorlage setzen ging nicht: {err}", name=name, err=err))
            except (OSError, ValueError) as err:
                log(tr_bot("Neuer Channel „{name}“: TS-Server nicht erreichbar ({err}).", name=name, err=err))
                return

    def channels_einrichten(self, cids, icon_crc=None, kein_upload=False):
        """
        Der TS-Server gibt einem neuen Channel die „needed“-Rechte seines Erstellers mit, beim Bot also die volle
        Power. Dann darf kein Admin (und kein Raum-Besitzer) den Channel bearbeiten. Diese Rechte nimmt der Bot wieder
        heraus und setzt, falls angegeben, ein Icon (CRC32 der Datei). kein_upload: Hochladen darf dort niemand außer
        Admins (Spieleserver-Channels). Läuft im Hintergrund, mit einer Sekunde Pause zwischen den Befehlen.
        """
        for cid in cids:
            q = self.q
            if q is None:
                return
            try:
                time.sleep(1)
                try:
                    rechte = {p.get("permsid"): str(p.get("permvalue")) for p in q.cmd("channelpermlist", {"cid": cid}, flags=("-permsid",))}
                    weg = [r for r in CHANNEL_SPERREN if r in rechte]
                except QueryError:
                    rechte, weg = {}, list(CHANNEL_SPERREN)  # nicht lesbar: alle versuchen
                befehle = [("channeldelperm", {"cid": cid, "permsid": r}) for r in weg]
                if icon_crc is not None and rechte.get("i_icon_id") != str(icon_wert(icon_crc)):
                    befehle.append(("channeladdperm", {"cid": cid, "permsid": "i_icon_id", "permvalue": icon_wert(icon_crc)}))
                if kein_upload and rechte.get("i_ft_needed_file_upload_power") != str(IMMER):
                    befehle.append(("channeladdperm", {"cid": cid, "permsid": "i_ft_needed_file_upload_power",
                                                       "permvalue": IMMER}))
                for befehl, werte in befehle:
                    time.sleep(1)
                    try:
                        q.cmd(befehl, werte)
                    except QueryError as err:
                        if befehl == "channeladdperm" or rechte:
                            log(tr_bot("Channel /{cid}: {befehl} {permsid} ging nicht: {err}", cid=cid, befehl=befehl, permsid=werte.get('permsid'), err=err))
            except (OSError, ValueError) as err:
                log(tr_bot("Channel /{cid} einrichten: TS-Server nicht erreichbar ({err}).", cid=cid, err=err))
                return
