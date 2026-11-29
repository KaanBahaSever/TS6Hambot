"""Seite Spieleserver: Karten, der Assistent zum Anlegen und Bearbeiten, die Channels dazu und die Panels."""

import json
import re
import threading
import time
import urllib.parse

from ..grundlagen import ereignis, log, minuten, save_settings
from ..rechte import BESITZER_GRUPPE, RAUM_BEREICH, ist_trenner
from ..query import QueryError
from ..spiele import adresse_ok, Panel, Skript, SPIEL_ARTEN, SPIELE
from ..hilfen import channel_ref, find_channel, GAMESERVER_ICON, SPIEL_CHANNELS, spiele_spacer, UEBERCHANNEL
from .aussehen import e, icon, li, versteckt
from .teile import leiste_link, offen_param
from ..sprache import merken, tr, tr_bot

ZUSTAND_TEXTE = {"online": ("good", "Online"), "startet": ("warn", merken("Starting …")), "stoppt": ("warn", merken("Stopping …")),
                 "offline": ("bad", "Offline")}
STEUERUNGEN = ("panel", "skript", "status")
# Kurze Namen der Channels im Assistenten -> Schlüssel in manage.json
CH_NAMEN = {k.split("_")[0]: k for k in SPIEL_CHANNELS}
# Nur eine Prüfung gleichzeitig (Adresse, Skript, Panel): Jede kann bis zu 15 Sekunden dauern.
PRUEFEN = threading.Lock()


def json_fuer_html(daten):
    """JSON für <script type=application/json>: <, > und & als \\u-Folgen, damit nichts den Block beenden kann."""
    return (json.dumps(daten, ensure_ascii=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def ist_kinetic(url):
    return urllib.parse.urlsplit(str(url or "")).hostname in ("kineticpanel.net", "www.kineticpanel.net")


def panel_kurz(p):
    """Was die Webseite von einem Panel zeigen darf: nie den Schlüssel."""
    url = str(p.get("api_url") or "")
    return {"id": p.get("id"), "name": p.get("name") or "Panel", "host": urllib.parse.urlsplit(url).netloc,
            "kinetic": ist_kinetic(url), "schluessel": bool(str(p.get("api_key") or "").strip())}


def fehler_text(err):
    """Fehler einer Anfrage kurz und ohne Innereien für die Webseite."""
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


class SpieleSeiten:
    """Seite Spieleserver: Karten, Assistent und die Channels dazu. Teil der Klasse Webseite (web/server.py)."""

    # --- Seite ---

    def spiele_seite(self, d):
        bot = self.bot
        admin = self.ist_admin()
        karten = [self.spiel_karte(srv, admin, i) for i, srv in enumerate(bot.s["spieleserver"])]
        if admin:
            if d:
                karten.append(f"<button type=button class=neu-karte data-assistent=neu><span class=kreis>{li('plus')}</span>"
                              f"<b>{tr('Add game server')}</b><small>{tr('With a panel, your own script or status only')}"
                              f"</small></button>")
            else:
                karten.append(f"<div class='neu-karte aus'><span class=kreis>{li('plus')}</span><b>{tr('Add game server')}</b>"
                              f"<small>{tr('Only works while the bot is connected to the TS server')}</small></div>")
        if not karten:
            return (f"<div class=panel><div class=empty-state>{icon('spieleserver')}<div><b>{tr('No game servers yet')}</b>"
                    f"<p class=muted>{tr('Only the admin can add them.')}</p></div></div></div>")
        teile = [f"<div class=games data-flip>{''.join(karten)}</div>"]
        if admin and d:
            # Bearbeiten in der Seitenleiste, Anlegen bleibt der Assistent (mehrere Schritte)
            offen = offen_param(self.path)
            teile += [self.spiel_leiste(i, x, d, offen == f"sl-s{i}") for i, x in enumerate(self.spiele_daten(d)["server"])]
        if admin and d:
            # Die Daten für den Assistenten (skript.js). Als JSON-Block, nicht als Skript: Die Seite verbietet Skripte im
            # HTML (Content-Security-Policy), und Daten führt der Browser nicht aus.
            teile.append(f"<script type=application/json id=spiele-daten>{json_fuer_html(self.spiele_daten(d))}</script>")
        return "".join(teile)

    def herkunft(self, srv):
        """(Icon, Text) für die Zeile „wo läuft er“ auf der Karte."""
        art = srv.get("steuerung")
        if art == "panel":
            p = self.bot.panel_eintrag(srv.get("panel"))
            if p is None:
                return "server", tr("Panel missing")
            return ("wolke" if ist_kinetic(p.get("api_url")) else "server"), str(p.get("name") or "Panel")
        if art == "skript":
            return "code", tr("Own script")
        return "auge", tr("Status only")

    def spiel_karte(self, srv, admin, i=0):
        bot = self.bot
        name = str(srv.get("name") or "Server")
        info = bot.spiele.get(name) or {"zustand": None}
        klasse, text = ZUSTAND_TEXTE.get(info.get("zustand"), ("", merken("Checking …")))
        text = tr(text)
        online, maximum = info.get("online"), info.get("max")
        if online is not None:
            zahlen = (f"<div class=nums>{tr('<b>{n}</b> / {max} players', n=online, max=maximum)}</div>"
                      f"{self.balken(online * 100 / maximum if maximum else 0)}")
        else:
            zahlen = f"<div class=nums>{tr('No player count')}</div>{self.balken(0)}"
        ic, wo = self.herkunft(srv)
        adresse = str(srv.get("adresse") or "")
        zeile = (f"<div class=herkunft>{li(ic)}<span>{e(wo)}</span>"
                 + (f"<span class=adr>{e(adresse)}</span>" if adresse else "") + "</div>")
        knoepfe = ""
        if srv.get("steuerung") == "status":
            knoepfe = f"<div class=nur-status>{tr('Status only, starting is not possible here')}</div>"
        elif self.darf("spiele_start") or self.darf("spiele_stopp"):
            fehlt = bot.steuer_fehlt(srv)
            aus = f" disabled title='{e(fehlt)}'" if fehlt else ""
            # Läuft er schon, ist Neustarten die wichtige Aktion, sonst Starten.
            laeuft = info.get("zustand") in ("online", "startet")
            start_aus = aus or (f" disabled title='{tr('Already running')}'" if laeuft else "")
            stopp_aus = aus or (f" disabled title='{tr('Is already off')}'" if info.get("zustand") == "offline" else "")
            if self.darf("spiele_start"):
                knoepfe += (f"<form method=post action=/aktion>{versteckt(was='server_start', server=name)}"
                            f"<button class='btn{'' if laeuft else ' primary'}'{start_aus}>{li('play')}{tr('Start')}</button></form>"
                            f"<form method=post action=/aktion>{versteckt(was='server_neustart', server=name)}"
                            f"<button class='btn{' primary' if laeuft else ''}'{aus}>{li('neustart')}{tr('Restart')}</button></form>")
            if self.darf("spiele_stopp"):
                knoepfe += (f"<form method=post action=/aktion>{versteckt(was='server_stopp', server=name)}"
                            f"<button class='btn gefahr'{stopp_aus} data-frage='{tr('Really stop {name}? Whoever is playing gets kicked out.', name=e(name))}'>"
                            f"{li('stopp')}{tr('Stop')}</button></form>")
            knoepfe = f"<div class=act>{knoepfe}</div>"
        menue = ""
        if admin:
            menue = (f"<details class='k-menue menu'><summary class=ibtn aria-label='{tr('More about {name}', name=e(name))}'>{li('punkte')}</summary>"
                     f"<div class=k-pop>{leiste_link('/spieleserver', f'sl-s{i}', li('stift') + tr('Edit'), 'k-link')}"
                     f"<button type=button class=gefahr data-loeschen='{e(name)}'>{li('x')}{tr('Delete')}</button></div></details>")
        return (f"<div class='panel game {e(info.get('zustand') or '')}' data-leiste-karte=sl-s{i}><div class=t><h3>{e(name)}</h3>"
                f"<span class='st {klasse}'><span class=dot></span>{text}</span>{menue}</div>{zahlen}{zeile}{knoepfe}</div>")

    def spiele_daten(self, d):
        """Was der Assistent braucht: Panels (ohne Schlüssel), Gruppen, Channels und die Server zum Bearbeiten."""
        bot = self.bot
        channels = d["channels"]
        pfade = self.pfade(channels)
        spacer = spiele_spacer(channels)
        raenge = set(self.rang_icons())
        gruppen, rang_gruppen = [], []
        for g in d["gruppen"]:
            n = str(g.get("name") or "")
            if n and n != bot.s["bot_gruppe"] and not ist_trenner(n):
                (rang_gruppen if g.get("sgid") in raenge else gruppen).append(n)
        nach_id = {c["cid"]: c for c in channels}
        server = []
        for srv in bot.s["spieleserver"]:
            ch = {kurz: channel_ref(channels, srv.get(k)) or "0" for kurz, k in CH_NAMEN.items()}
            # Wo die Channels jetzt liegen: über dem ersten vorhandenen. Oberste Ebene mit Spacer heißt „unter dem Spacer“.
            pid = next((nach_id[c].get("pid", "0") for c in ch.values() if c in nach_id), None)
            if ch["status"] in nach_id:
                pid = nach_id[ch["status"]].get("pid", "0")
            eltern = "spacer" if spacer and pid in (None, "0") else (pid or "0")
            status = nach_id.get(ch["status"])
            server.append({
                "name": str(srv.get("name") or ""), "spiel": str(srv.get("spiel") or "steam"),
                "adresse": str(srv.get("adresse") or ""), "steuerung": srv.get("steuerung") or "status",
                "panel": srv.get("panel") or "", "panel_server_id": str(srv.get("panel_server_id") or ""),
                "skript_url": str(srv.get("skript_url") or ""), "skript_key": bool(srv.get("skript_key")),
                "ch": ch, "eltern": eltern, "start_alle": bool(srv.get("start_alle", not srv.get("erlaubte_gruppen"))),
                "gruppen": [str(g) for g in srv.get("erlaubte_gruppen") or []],
                "pause": minuten(srv.get("sperre_minuten", 5)),
                "titel": status.get("channel_name", "") if status else ""})
        return {"panels": [panel_kurz(p) for p in bot.s["panels"]], "server": server, "gruppen": gruppen,
                "raenge": rang_gruppen, "channels": [[cid, p] for cid, p in pfade.items()], "spacer": bool(spacer),
                "spacer_name": UEBERCHANNEL}

    # --- Speichern ---

    def spieleserver_aendern(self, roh):
        """Spieleserver anlegen, ändern und löschen, Panels verbinden und entfernen. Nur für den Admin."""
        def feld(name, laenge=100):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        s = self.bot.s
        was = feld("was")
        if was in ("panel_neu", "panel_aendern", "panel_loeschen"):
            text, ok = self.panel_aendern(was, feld)
            if not ok:
                return text  # nichts geändert, nichts zu speichern
        else:
            liste = list(s["spieleserver"])
            alt = feld("alt")
            vorher = next((x for x in liste if str(x.get("name") or "") == alt), None) if alt else None
            if alt and vorher is None:
                return tr("This game server no longer exists.")
            if was == "loeschen" and vorher is not None:
                fehler = self.channels_loeschen(vorher) if feld("channels_loeschen") else ""
                liste.remove(vorher)
                self.bot.spiele.pop(alt, None)
                text = tr("Game server {old} deleted.", old=alt) + fehler
            elif was == "speichern":
                neu, fehler = self.spiel_aus_formular(feld, roh, vorher, liste)
                if fehler:
                    return fehler
                name = neu["name"]
                wahl = {k: feld(k, 20) for k in SPIEL_CHANNELS}
                if neu["steuerung"] == "status":  # ohne Steuerung keine Start-, Neustart- und Stopp-Channels
                    wahl.update({k: "0" for k in SPIEL_CHANNELS if k != "status_channel_id"})
                # Bei „Neu anlegen“ ersetzt der neue Channel den bisherigen, der danach gelöscht wird.
                channels = (self.bot.stand or {}).get("channels", [])
                ersetzt = {k: channel_ref(channels, vorher.get(k)) for k in SPIEL_CHANNELS
                           if vorher is not None and wahl[k] == "neu" and channel_ref(channels, vorher.get(k))}
                if any(v not in ("", "0") for v in wahl.values()):
                    if self.bot.q is None:
                        return tr("To create the channels the bot has to be connected to the TS server.")
                    try:
                        wahl, geaendert = self.channels_ordnen(name, feld("eltern", 20) or "0", wahl)
                    except QueryError as err:
                        return tr("I could not create or move the channels: {error}", error=err)
                    except (OSError, ValueError) as err:
                        return tr("TS server not reachable: {error}", error=err)
                    alte = [cid for k, cid in ersetzt.items() if cid != wahl.get(k)]
                    if alte:
                        geaendert += self.channel_ids_loeschen(alte, tr("The old channels are deleted."))
                else:
                    geaendert = ""
                for k, v in wahl.items():
                    neu[k] = int(v) if v.isdigit() else 0
                if vorher is not None:
                    liste[liste.index(vorher)] = neu
                    if alt != name:
                        self.bot.spiele.pop(alt, None)
                else:
                    liste.append(neu)
                self.bot.status_zeit = 0  # gleich abfragen und den Status-Channel umbenennen
                text = f"Spieleserver {name} gespeichert." + geaendert
            else:
                return tr("Unknown action.")
            # Neue Liste statt die alte zu ändern, damit der Bot nie eine halb geänderte sieht.
            s["spieleserver"] = liste
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text

    def spiel_aus_formular(self, feld, roh, vorher, liste):
        """Prüft die Felder des Assistenten. Gibt (Eintrag, "") oder (None, Fehlertext) zurück."""
        s = self.bot.s
        name = feld("name", 24)
        if not re.fullmatch(r"[^\x00-\x1f]{1,24}", name):
            return None, tr("Please enter a name (at most 24 characters).")
        if any(x is not vorher and str(x.get("name") or "").lower() == name.lower() for x in liste):
            return None, tr("A game server “{name}” already exists.", name=name)
        spiel, steuerung, adresse = feld("spiel"), feld("steuerung"), feld("adresse")
        if spiel not in SPIEL_ARTEN:
            return None, tr("I don't know this game.")
        if steuerung not in STEUERUNGEN:
            return None, tr("Please choose who starts and stops the server.")
        if spiel == "anderes":
            adresse = ""
        if adresse and not re.fullmatch(r"[A-Za-z0-9.-]+:\d{1,5}", adresse):
            return None, tr("Please write the address as IP:port, e.g. 203.0.113.10:15637.")
        if steuerung == "status" and not adresse:
            return None, (tr("Without a panel or script the bot needs the address, otherwise it sees nothing.") if spiel != "anderes"
                          else tr("With “Other game” it needs a panel or a script, otherwise there is nothing to "
                                  "show."))
        neu = dict(vorher or {})
        for alt_feld in ("panel", "panel_server_id", "skript_url", "skript_key", "kinetic_server_id"):
            neu.pop(alt_feld, None)
        if steuerung == "panel":
            panel, sid = feld("panel", 40), feld("panel_server_id", 40)
            if self.bot.panel_eintrag(panel) is None:
                return None, tr("This panel is not connected.")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid):
                return None, tr("Please choose a server from the panel (the server ID consists of letters and "
                                "digits).")
            neu.update(panel=panel, panel_server_id=sid)
        elif steuerung == "skript":
            url, key = feld("skript_url", 200), feld("skript_key", 200)
            if not re.fullmatch(r"https://[\x21-\x7e]{4,192}", url):
                return None, tr("The script address has to start with https://, without spaces.")
            if key and not re.fullmatch(r"[\x21-\x7e]{1,200}", key):
                return None, tr("The key contains invalid characters, e.g. a space.")
            # Der gespeicherte Schlüssel bleibt nur bei derselben Adresse. Sonst könnte man ihn an eine andere schicken.
            if not key and vorher is not None and vorher.get("skript_url") == url:
                key = str(vorher.get("skript_key") or "")
            if not key:
                return None, tr("Please enter the key for the script (always new with a new address).")
            neu.update(skript_url=url, skript_key=key)
        gruppen = [g[:100] for g in roh.get("erlaubte_gruppen", [])[:60] if g.strip()]
        sperre = minuten(feld("sperre_minuten").replace(",", "."))
        neu.update(name=name, spiel=spiel, adresse=adresse, steuerung=steuerung, start_alle=feld("start_alle") == "1",
                   erlaubte_gruppen=[] if feld("start_alle") == "1" else gruppen,
                   sperre_minuten=int(sperre) if sperre.is_integer() else sperre)
        return neu, ""

    # --- Panels (Verwaltung → Verbindung und der Assistent) ---

    def panel_aendern(self, was, feld):
        """Panel verbinden, Schlüssel oder Adresse ändern, entfernen. Gibt (Meldung, ob etwas geändert wurde) zurück."""
        panels = self.bot.s["panels"]
        if was == "panel_neu":
            p, fehler = self.panel_pruefen(feld("name", 24), feld("api_url", 200), feld("api_key", 300))
            if fehler:
                return fehler, False
            panels.append(p)
            return tr("Panel {name} connected.", name=p["name"]), True
        p = self.bot.panel_eintrag(feld("id", 40))
        if p is None:
            return tr("This panel no longer exists."), False
        # Der Schlüssel steuert alle Server im Panel-Konto: Ändern und Entfernen nur mit dem eigenen Passwort.
        if not self.passwort_bestaetigen(feld("passwort", 200)):
            log(tr_bot("Website: {name} entered a wrong password for panel {panel}.", name=self.konto["name"], panel=p.get("name")))
            return tr("Your password is wrong. Nothing changed."), False
        if was == "panel_loeschen":
            nutzer = [str(x.get("name")) for x in self.bot.s["spieleserver"]
                      if x.get("steuerung") == "panel" and x.get("panel") == p["id"]]
            if nutzer:
                return tr("The panel still controls {users}. Choose something else there first.", users=', '.join(nutzer)), False
            panels.remove(p)
            return tr("Panel {name} removed.", name=p.get("name")), True
        url = feld("api_url", 200).rstrip("/") or p.get("api_url")
        key = feld("api_key", 300) or str(p.get("api_key") or "")
        neu, fehler = self.panel_pruefen(p.get("name"), url, key, p["id"])
        if fehler:
            return fehler, False
        p.update(api_url=neu["api_url"], api_key=neu["api_key"])
        return tr("Panel {name} saved.", name=p.get("name")), True

    def panel_pruefen(self, name, url, key, panel_id=None):
        """Prüft die Angaben und ob das Panel mit dem Schlüssel antwortet. Gibt (Panel, "") oder (None, Fehler) zurück."""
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
            Panel(url, key).server_liste()
        except (OSError, ValueError) as err:
            return None, tr("The panel does not answer properly: {error}", error=fehler_text(err))
        if panel_id is None:
            basis = "kinetic" if ist_kinetic(url) else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "panel"
            panel_id, n = basis, 2
            while self.bot.panel_eintrag(panel_id) is not None:
                panel_id, n = f"{basis}-{n}", n + 1
        return {"id": panel_id, "name": name, "api_url": url, "api_key": key}, ""

    # --- Prüfen für den Assistenten (Antwort als JSON) ---

    def spiele_abfrage(self, roh):
        """Fragen des Assistenten: Server im Panel, Adresse prüfen, Skript testen, Panel verbinden. Nur für den Admin."""
        def feld(name, laenge=100):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        was = feld("was")
        if not PRUEFEN.acquire(blocking=False):
            return {"ok": False, "text": tr("A check is already running. Please wait a moment.")}
        try:
            if was == "server_liste":
                p = self.bot.panel_eintrag(feld("panel", 40))
                if p is None:
                    return {"ok": False, "text": tr("This panel is not connected.")}
                try:
                    return {"ok": True, "server": Panel(str(p.get("api_url") or ""), str(p.get("api_key") or "")).server_liste()}
                except (OSError, ValueError) as err:
                    return {"ok": False, "text": tr("The list did not come: {error} You can also enter the server ID "
                                                    "by hand.", error=fehler_text(err))}
            if was == "adresse":
                return self.adresse_testen(feld("spiel"), feld("adresse"))
            if was == "skript":
                url, key = feld("skript_url", 200), feld("skript_key", 200)
                alt = next((x for x in self.bot.s["spieleserver"] if str(x.get("name") or "") == feld("alt")), None)
                if not key and alt is not None and alt.get("skript_url") == url:
                    key = str(alt.get("skript_key") or "")
                if not re.fullmatch(r"https://[\x21-\x7e]{4,192}", url):
                    return {"ok": False, "text": tr("https only. Otherwise the key would travel unencrypted.")}
                if not key:
                    return {"ok": False, "text": tr("Please enter the key first.")}
                start = time.time()
                try:
                    zustand = Skript(url, key).zustand(feld("name", 24) or "Test")
                except (OSError, ValueError) as err:
                    return {"ok": False, "text": tr("No suitable answer: {error}", error=fehler_text(err))}
                ms = int((time.time() - start) * 1000)
                wort = {"running": tr("is running"), "starting": tr("is starting"), "stopping": tr("is stopping")}.get(zustand, tr("is off"))
                return {"ok": True, "text": tr("Answer in {ms} ms, the server {word}", ms=ms, word=wort)}
            if was == "panel_neu":
                p, fehler = self.panel_pruefen(feld("name", 24), feld("api_url", 200), feld("api_key", 300))
                if fehler:
                    return {"ok": False, "text": fehler}
                self.bot.s["panels"].append(p)
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return {"ok": False, "text": tr("Could not save in manage.json: {error}", error=err)}
                ereignis(tr_bot("Website ({name}): Panel {panel} connected.", name=self.konto["name"], panel=p["name"]))
                return {"ok": True, "panel": panel_kurz(p), "server": Panel(p["api_url"], p["api_key"]).server_liste()}
            return {"ok": False, "text": tr("Unknown question.")}
        finally:
            PRUEFEN.release()

    def adresse_testen(self, spiel, adresse):
        if spiel not in SPIELE:
            return {"ok": False, "text": tr("There is no player count for this game.")}
        if not re.fullmatch(r"[A-Za-z0-9.-]+:\d{1,5}", adresse) or not adresse_ok(adresse):
            return {"ok": False, "text": tr("Please write it as IP:port, e.g. 203.0.113.10:15637.")}
        abfrage, suche = SPIELE[spiel]
        start = time.time()
        try:
            online, maximum = abfrage(adresse)
            return {"ok": True, "text": f"Antwortet: {online} von {maximum} Spielern, {int((time.time() - start) * 1000)} ms"}
        except (OSError, ValueError):
            pass
        # Wie der Bot selbst: Auf derselben Maschine ist die öffentliche Adresse oft nicht erreichbar, dann intern suchen.
        port = int(adresse.rpartition(":")[2])
        gefunden = suche(port) if 0 < port < 65536 else None
        if gefunden:
            return {"ok": True, "text": tr("No answer at that address, but on the internal network at "
                                           "{found}:{port}. The bot uses that then.", found=gefunden, port=port)}
        return {"ok": False, "text": tr("No answer. Is the query port right? If the server is off right now, it "
                                        "doesn't answer either.")}

    def channel_anlegen(self, titel, eltern, davor=None):
        """Legt einen dauerhaften Channel unter eltern an (davor: direkt unter diesem Channel) und gibt seine ID zurück."""
        werte = {"channel_name": titel[:40], "cpid": eltern, "channel_flag_permanent": 1}  # länger als 40 erlaubt TS nicht
        if davor:
            werte["channel_order"] = davor
        antwort = self.bot.q.cmd("channelcreate", werte)
        cid = str((antwort or [{}])[0].get("cid") or "")
        if not cid.isdigit():
            raise ValueError(tr("the TS server returned no channel ID"))
        self.bot.channel_selbst.add(cid)
        log(tr_bot("Channel “{name}” created (ID {cid}).", name=titel[:40], cid=cid))
        return cid

    def channels_ordnen(self, name, eltern, wahl):
        """
        Sorgt dafür, dass der Status-Channel unter eltern liegt und Start-, Neustart- und Stopp-Channel darunter
        (ohne Status-Channel direkt unter eltern), jeweils in dieser Reihenfolge. "neu" wird angelegt (gibt es dort
        schon einen gleichnamigen, wird der genommen), vorhandene Channels werden dorthin verschoben.
        eltern "spacer" heißt: oberste Ebene, direkt hinter den Spieleservern unter dem Spacer „Gameserver“.
        eltern "neu" legt erst den Überchannel „Gameserver“ an. Gibt (wahl mit Channel-IDs, Text für die Meldung) zurück.
        """
        namen = {"status_channel_id": tr_bot("⚪ {name}: checking", name=name),
                 "start_channel_id": tr_bot("▶ Start {name}", name=name),
                 "neustart_channel_id": tr_bot("🔄 Restart {name}", name=name),
                 "stopp_channel_id": tr_bot("⏹ Stop {name}", name=name)}
        channels = (self.bot.stand or {}).get("channels", [])
        meldung = []
        ist_ueber = eltern == "neu" or eltern == find_channel(channels, UEBERCHANNEL)
        davor = {}   # Ziel-Channel -> zuletzt dort einsortierter Channel
        if eltern == "spacer":
            spacer, eltern = spiele_spacer(channels), "0"
            if spacer:
                davor["0"] = self.hinter_spacer(channels, spacer)
        elif eltern == "neu":
            eltern = find_channel(channels, UEBERCHANNEL)
            if eltern is None:
                eltern = self.channel_anlegen(UEBERCHANNEL, "0")
                meldung.append(f"Channel „{UEBERCHANNEL}“ angelegt.")
        elif not eltern.isdigit():
            eltern = "0"  # einen unbekannten Channel lehnt der TS-Server selbst ab
        wahl = dict(wahl)
        angelegt = verschoben = 0
        for k in SPIEL_CHANNELS:
            v = wahl.get(k, "")
            status = wahl.get("status_channel_id", "")
            ziel = status if k != "status_channel_id" and status.isdigit() and status != "0" else eltern
            if v == "neu":
                titel = namen[k][:40]
                cid = next((c["cid"] for c in channels if c.get("pid") == ziel and c.get("channel_name") == titel), None)
                if cid is None:
                    cid = self.channel_anlegen(titel, ziel, davor.get(ziel))
                    angelegt += 1
            elif v.isdigit() and v != "0":
                cid = v
                kanal = next((c for c in channels if c["cid"] == cid), None)
                if kanal is not None and kanal.get("pid") != ziel and cid != ziel:
                    werte = {"cid": cid, "cpid": ziel}
                    if davor.get(ziel):
                        werte["order"] = davor[ziel]
                    self.bot.q.cmd("channelmove", werte)
                    verschoben += 1
            else:
                continue
            wahl[k], davor[ziel] = cid, cid
        for anzahl, wort in ((angelegt, "angelegt"), (verschoben, "verschoben")):
            if anzahl:
                meldung.append(f"{anzahl} Channel{'s' if anzahl > 1 else ''} {wort}.")

        # Für Admins bearbeitbar machen und das Gameserver-Icon setzen. Das sind viele Befehle, deshalb langsam im
        # Hintergrund, sonst bremst der Flood-Schutz des TS-Servers den ganzen Bot aus.
        # Fremde Über-Channels (z. B. „Uploads“) fasst der Bot nicht an.
        auftraege = [eltern] if ist_ueber else []
        auftraege += [wahl[k] for k in SPIEL_CHANNELS if wahl.get(k, "").isdigit() and wahl[k] != "0"]
        threading.Thread(target=self.bot.channels_einrichten, args=(auftraege, GAMESERVER_ICON, True), daemon=True).start()
        meldung.append(tr("The bot sets icons and permissions within the next half minute."))
        return wahl, "".join(" " + m for m in meldung)

    def hinter_spacer(self, channels, spacer):
        """
        Hinter welchen Channel ein neuer Spieleserver unter dem Spacer kommt: hinter den letzten Status-Channel, der
        dort schon steht, sonst direkt hinter den Spacer. channel_order ist beim TS-Server der Channel darüber.
        """
        oben = [c for c in channels if c.get("pid", "0") == "0"]
        status = {channel_ref(channels, s.get("status_channel_id")) for s in self.bot.s["spieleserver"]} - {None}
        anker = spacer
        if any(c.get("channel_order") for c in oben):
            danach = {c.get("channel_order"): c["cid"] for c in oben}
            for _ in oben:  # höchstens so oft, falls die Reihenfolge einmal im Kreis zeigt
                if danach.get(anker) not in status:
                    break
                anker = danach[anker]
        else:  # ohne channel_order: die Reihenfolge der Liste
            ids = [c["cid"] for c in oben]
            for cid in ids[ids.index(spacer) + 1:]:
                if cid not in status:
                    break
                anker = cid
        return anker

    def knopf_einrichten(self, wahl):
        """
        Eigene Räume an: Sorgt dafür, dass der Knopf-Channel als erster Channel unter wahl liegt (Pfad eines Channels
        oder "0" für die oberste Ebene) und so heißt wie eingestellt. Die Räume entstehen darin als Unterchannels.
        Den alten Bereich „Eigene Räume“ (früher lagen die Räume dort neben dem Knopf) löscht der Bot, wenn er leer ist.
        Eigene Räume aus: löscht den Knopf-Channel, damit niemand vergeblich hineingeht.
        Rechte und die Channelgruppe „Raum-Besitzer“ richtet der Bot danach im Hintergrund ein.
        Gibt einen Text für die Meldung zurück.
        """
        r = self.bot.s["raeume"]
        q = self.bot.q
        channels = (self.bot.stand or {}).get("channels", [])
        knopf = channel_ref(channels, r.get("knopf_cid"))
        if not r.get("aktiv"):
            if not knopf:
                return ""
            q.cmd("channeldelete", {"cid": knopf, "force": 1})
            r["knopf_cid"] = 0
            return tr(" The button channel is deleted. The bot deletes open rooms as soon as they are empty.")
        meldung = ""
        if wahl == "0" or not wahl and r.get("eltern") == "":
            eltern = "0"
            r["eltern"] = ""
        else:
            eltern = find_channel(channels, wahl or r.get("eltern"))
            if eltern is None:
                raise ValueError(tr("the channel “{choice}” does not exist", choice=wahl or r.get('eltern')))
            r["eltern"] = wahl or r.get("eltern")
        name = r["knopf"]
        if not knopf:  # vielleicht gibt es ihn schon, nur ohne gespeicherte ID
            knopf = next((c["cid"] for c in channels if c.get("pid") == eltern and c.get("channel_name") == name), None)
        kanal = next((c for c in channels if c["cid"] == knopf), None)
        if kanal is None:
            knopf = self.channel_anlegen(name, eltern, "0")  # channel_order 0: ganz oben
            meldung += " Knopf-Channel angelegt."
        else:
            if kanal.get("pid") != eltern:
                q.cmd("channelmove", {"cid": knopf, "cpid": eltern, "order": 0})
                kanal["pid"] = eltern
                meldung += " Knopf-Channel verschoben."
            if kanal.get("channel_name") != name:
                q.cmd("channeledit", {"cid": knopf, "channel_name": name})
                meldung += " Knopf-Channel umbenannt."
        r["knopf_cid"] = int(knopf)
        bereich = find_channel(channels, RAUM_BEREICH)
        if bereich and bereich != eltern and not any(c.get("pid") == bereich and c["cid"] != knopf for c in channels) \
                and not any(c["cid"] == bereich for c in (self.bot.stand or {}).get("clients", [])):
            try:
                q.cmd("channeldelete", {"cid": bereich, "force": 0})
                meldung += tr(" Deleted the empty section “{room_section}”.", room_section=RAUM_BEREICH)
            except QueryError as err:
                log(tr_bot("Own rooms: Could not delete the old section “{name}”: {error}", name=RAUM_BEREICH, error=err))
        threading.Thread(target=self.bot.raum_einrichten, args=([knopf],), daemon=True).start()
        return meldung + tr(" The bot sets permissions and the group “{owner_group}” within the next half minute.", owner_group=BESITZER_GRUPPE)

    def channels_loeschen(self, srv):
        """Löscht die Channels eines Spieleservers im TeamSpeak. Gibt einen Hinweis zurück, falls etwas nicht ging."""
        if self.bot.q is None:
            return tr(" I could not delete the channels because the bot is not connected to the TS server.")
        channels = (self.bot.stand or {}).get("channels", [])
        cids = [channel_ref(channels, srv.get(k)) for k in SPIEL_CHANNELS]
        return self.channel_ids_loeschen([c for c in cids if c], tr("The channels are deleted."))

    def channel_ids_loeschen(self, cids, erfolg):
        """
        Löscht Channels im TeamSpeak (auch wenn jemand drin ist). cids in der Reihenfolge Status, Start, Neustart,
        Stopp: gelöscht wird von hinten, damit Unter-Channels vor ihrem Status-Channel dran sind.
        """
        fehler = []
        for cid in reversed(cids):
            try:
                self.bot.q.cmd("channeldelete", {"cid": cid, "force": 1})
                log(tr_bot("Channel /{cid} deleted.", cid=cid))
            except QueryError as err:
                if err.code != 768:  # 768 „invalid channelID“: war schon mit seinem Über-Channel weg
                    fehler.append(f"/{cid} ({err})")
            except (OSError, ValueError) as err:
                fehler.append(f"/{cid} ({err})")
        return tr(" I could not delete these channels: {error}.", error=', '.join(fehler)) if fehler else " " + erfolg
