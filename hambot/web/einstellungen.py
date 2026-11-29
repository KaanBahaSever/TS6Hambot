"""Seiten Einstellungen, Musikbot, Konten und Mein Konto."""

import email.parser
import email.policy
import ipaddress
import itertools
import re
import secrets
import socket
import threading

from ..grundlagen import DEFAULT_SETTINGS, ereignis, log, minuten, save_settings
from ..rechte import BESITZER_RECHTE
from ..query import fingerabdruck_normal, Query, QueryError, server_fingerabdruck
from ..hilfen import afk_channel, find_channel
from ..ts_icons import icons_speichern
from .. import twitch, update
from .konten import KONTO_NAME, passwort_hash, passwort_pruefen, PASSWORT_ZEICHEN, RECHTE, SPERRE
from .aussehen import e, versteckt
from .. import sprache
from ..sprache import tr, tr_bot

# Anzeigename im TeamSpeak: 3 bis 30 Zeichen, keine Steuerzeichen, nicht mit Leerzeichen am Rand.
ANZEIGENAME = re.compile(r"[^\x00-\x1f\x7f\s](?:[^\x00-\x1f\x7f]{1,28})[^\x00-\x1f\x7f\s]")

# So viel darf auf einmal hochgeladen werden (Icons, siehe icons_hochladen). TeamSpeak-Icons sind höchstens 8 KB groß.
HOCHLADEN_HOECHSTENS = 512 * 1024



def adresse_pruefen(adresse, https):
    """
    Adresse des TS-Servers: IP oder Name (z. B. „teamspeak“ in Docker, „ts.example.org“). Gibt (Adresse, None) oder
    (None, Fehlertext) zurück. Interne Adressen gehen immer. Liegt der TS-Server im Internet, geht der API-Key nur
    verschlüsselt dorthin (https mit angepinntem Fingerabdruck).
    """
    if not adresse or not re.fullmatch(r"[A-Za-z0-9.:-]{1,253}", adresse):
        return None, tr("Please enter an IP address or a name, e.g. 172.18.0.5, teamspeak or ts.example.org.")
    try:
        ips = [ipaddress.ip_address(adresse)]
    except ValueError:
        try:
            ips = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(adresse, None)}
        except (OSError, ValueError, UnicodeError):
            return None, (tr("This computer can't find the name “{address}”. Is it right? In Docker it is the "
                             "service name in docker-compose.yml, usually “teamspeak”.", address=adresse))
    if not https and any(not (ip.is_private or ip.is_loopback) for ip in ips):
        return None, (tr("This address is on the internet. The API key only goes there encrypted: please choose "
                         "“encrypted (https)”."))
    return adresse, None

class EinstellungenSeiten:
    """Seiten Einstellungen, Musikbot, Konten und Mein Konto. Teil der Klasse Webseite (web/server.py)."""

    def konten_aendern(self, roh, daten):
        """Konten anlegen, Rechte setzen, Passwort neu erzeugen, löschen. Nur für den Admin."""
        def feld(name):
            return (roh.get(name) or [""])[0].strip()

        was, name = feld("was"), feld("name")
        rechte = [r for r, _ in RECHTE if r in roh.get("rechte", [])]
        with SPERRE:
            konto = self.finde_konto(name)
            if was == "anlegen":
                if not KONTO_NAME.fullmatch(name):
                    return tr("The name needs 3 to 32 characters: letters, digits, spaces, dot, dash.")
                if konto is not None:
                    return tr("An account “{name}” already exists.", name=name)
                konto = {"name": name, "admin": False, "rechte": rechte, "stand": 0}
                self.konten().append(konto)
                text = f"Konto {name} angelegt."
            elif konto is None or konto.get("admin"):
                return tr("This account can't be changed here.")
            elif was == "rechte":
                konto["rechte"] = rechte
                text = tr("Permissions of {name} saved.", name=name)
            elif was == "ts_trennen":
                konto.pop("ts_uid", None)
                konto.pop("ts_name", None)
                text = tr("Link of {name} with TeamSpeak removed.", name=name)
            elif was == "loeschen":
                self.konten().remove(konto)
                text = tr("Account {name} deleted.", name=name)
            elif was != "passwort_neu":
                return tr("Unknown action.")
            else:
                text = tr("New password for {name} created.", name=name)
            if was in ("anlegen", "passwort_neu"):
                # Zufälliges Start-Passwort, wird genau einmal angezeigt. Ändern meldet alle Sitzungen ab.
                neu = "".join(secrets.choice(PASSWORT_ZEICHEN) for _ in range(14))
                konto.update(hash=passwort_hash(neu), stand=konto.get("stand", 0) + 1)
                daten["einmal"] = (konto["name"], neu)
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text

    def sprache_aendern(self, form):
        """Mein Konto: eigene Sprache (leer = wie der Bot) oder, nur Admin, die Sprache des Bots."""
        code = str(form.get("sprache", ""))[:8]
        if form.get("was") == "bot_sprache":
            if not self.ist_admin():
                return tr("You're not allowed to do that.")
            if not sprache.gueltig(code):
                return tr("This language doesn't exist.")
            with SPERRE:
                self.bot.s["sprache"] = code
                sprache.global_setzen(code)
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return tr("Active now, but could not be saved in manage.json: {error}", error=err)
            ereignis(tr_bot("Website ({name}): The bot language is now {language}.", name=self.konto["name"],
                            language=sprache.sprachen().get(code, code)))
            return tr("Bot language saved.")
        if code and not sprache.gueltig(code):
            return tr("This language doesn't exist.")
        with SPERRE:
            if code:
                self.konto["sprache"] = code
            else:
                self.konto.pop("sprache", None)
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        sprache.setzen(code)   # die Rückmeldung schon in der neuen Sprache
        return tr("Language saved.")

    def passwort_aendern(self, form, daten):
        if str(form.get("was", "")).startswith("ts_"):
            return self.ts_konto(form, daten)   # Mit TeamSpeak verknüpfen (web/ts_verknuepfung.py)
        if form.get("was") in ("sprache", "bot_sprache"):
            return self.sprache_aendern(form)
        if form.get("was") == "andere_abmelden":
            # Mein Konto → „Andere abmelden“: alle anderen Sitzungen dieses Kontos werden ungültig, diese bleibt.
            with SPERRE:
                self.konto.update(stand=self.konto.get("stand", 0) + 1)
                daten["stand"] = self.konto["stand"]
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return tr("Active now, but could not be saved in manage.json: {error}", error=err)
            log(tr_bot("Website: {name} signed out the other devices.", name=self.konto["name"]))
            return tr("Other devices are signed out now.")
        alt, neu, neu2 = form.get("alt", ""), form.get("neu", ""), form.get("neu2", "")
        # Gleich nach der Anmeldung mit dem Start-Passwort (Einrichtung) muss man es nicht noch einmal eintippen.
        erstes = bool(self.konto.get("neues_passwort"))
        if not erstes and not self.passwort_bestaetigen(alt):
            return tr("The current password is wrong.")
        if len(neu) < 10:
            return tr("The new password needs at least 10 characters.")
        if neu != neu2:
            return tr("The two new passwords don't match.")
        if erstes and passwort_pruefen(neu, self.konto.get("hash")):
            return tr("Please use your own password, not the start password from the console.")
        with SPERRE:
            # Alle anderen Sitzungen dieses Kontos werden damit ungültig, diese hier bleibt.
            self.konto.pop("neues_passwort", None)
            self.konto.update(hash=passwort_hash(neu), stand=self.konto.get("stand", 0) + 1)
            daten["stand"] = self.konto["stand"]
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        log(tr_bot("Website: {name} changed their own password.", name=self.konto["name"]))
        if erstes:
            return tr("Password set. The start password from the console no longer works.")
        return tr("Password changed. Other devices with this account are signed out now.")

    def icons_hochladen(self):
        """
        Nimmt hochgeladene Icon-Dateien aus den Assistenten der Ränge und der Gruppen an (Formular mit enctype
        multipart/form-data, deshalb nicht über einstellungen_speichern). Nur für den Admin, höchstens
        HOCHLADEN_HOECHSTENS Bytes auf einmal.
        """
        token, daten = self.sitzung()
        if not token or not self.ist_admin() or self.konto.get("neues_passwort"):
            return self.weiter()
        laenge = self.headers.get("Content-Length") or ""
        art = self.headers.get("Content-Type") or ""
        if not laenge.isdigit() or not art.startswith("multipart/form-data"):
            daten["meldung"] = tr("That didn't work, please try again.")
        elif int(laenge) > HOCHLADEN_HOECHSTENS:
            daten["meldung"] = tr("Too much at once, at most {kb} KB. Please upload in parts.", kb=HOCHLADEN_HOECHSTENS // 1024)
        else:
            roh = self.rfile.read(int(laenge))
            nachricht = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + art.encode("latin-1", "replace") + b"\r\n\r\n" + roh)
            teile = list(nachricht.iter_parts()) if nachricht.is_multipart() else []
            dateien = [(re.sub(r"[^\w. -]", "", teil.get_filename())[:60], teil.get_payload(decode=True) or b"")
                       for teil in teile if teil.get_filename()]
            # Kommt das Formular aus dem Gruppen-Assistenten, steht dort die Gruppe (Feld „ziel“, z. B. s7).
            ziel = next(((teil.get_payload(decode=True) or b"").decode("utf-8", "replace").strip()[:20] for teil in teile
                         if not teil.get_filename() and teil.get_param("name", header="content-disposition") == "ziel"), "")
            ent = self.bot.s["raenge"].get("entwurf")
            gruppe = next(((teil.get_payload(decode=True) or b"").decode("utf-8", "replace").strip()[:10] for teil in teile
                           if not teil.get_filename() and teil.get_param("name", header="content-disposition") == "gruppe"), "")
            if gruppe.isdigit():
                daten["meldung"] = self.gruppe_icon_setzen(gruppe, dateien)
                return self.weiter(ziel=f"/gruppen?mehr={gruppe}#mehr")
            if ziel:
                daten["meldung"] = self.gruppen_icon_hochladen(ziel, dateien)
                return self.weiter(ziel="/gruppen?ansicht=rechte")
            if not dateien:
                daten["meldung"] = tr("No file selected.")
            elif not ent or ent["schritt"] != "icons":
                daten["meldung"] = tr("Icons are uploaded in the rank wizard.")
            else:
                neu, kaputt = icons_speichern(dateien)
                for name, icon_id in neu:
                    if icon_id not in ent["icons"]:
                        ent["icons"].append(icon_id)
                    ent["namen"][str(icon_id)] = name
                fehler = self.icons_pruefen()
                save_settings(self.bot.s)
                im_ts = sum(1 for _, i in neu if self.im_ts(i))
                teile = [tr("{count} files uploaded.", count=len(neu))]
                if self.pruefbar():
                    fehlt = len(neu) - im_ts
                    teile.append(tr("{in_ts} of them are in TeamSpeak.", in_ts=im_ts)
                                 + ((" " + (tr("1 is still missing there.") if fehlt == 1 else tr("{n} are still missing there.", n=fehlt))) if fehlt else ""))
                if kaputt:
                    teile.append(tr("Not an image or too large: {broken}.", broken=', '.join(kaputt[:5])))
                if fehler:
                    teile.append(fehler)
                daten["meldung"] = " ".join(teile)
        self.weiter(ziel="/raenge")

    def raenge_zuruecksetzen_formular(self):
        """Schmale Karte mit rotem Knopf. Bestätigt wird in einem Dialog mit dem eigenen Passwort."""
        return (f"<section class='panel flach'><div class=reihe><div class=txt><b>{tr('Reset ranks')}</b>"
                f"<small>{tr('All online times to zero, everyone loses their rank. Single people are under Statistics.')}</small></div>"
                f"<div class=ctrl><button type=button class='btn gefahr' data-dialog=raenge-reset>{tr('Reset')}</button></div>"
                "</div></section><dialog id=raenge-reset class=bestaetigen aria-labelledby=raenge-reset-titel>"
                f"<form method=post action=/einstellungen>{versteckt(teil='raenge_zuruecksetzen')}"
                f"<div class=b-inhalt><h2 id=raenge-reset-titel>{tr('Reset all ranks?')}</h2>"
                f"<p>{tr('All online times go to zero and everyone loses their rank group. This can’t be undone.')}</p>"
                f"<label class=feld><span>{tr('Your password')}</span><input type=password name=passwort required "
                "autocomplete=current-password></label></div>"
                f"<div class=b-fuss><button type=button class='btn leise' data-dialog-zu>{tr('Cancel')}</button>"
                f"<button class='btn rot'>{tr('Reset all')}</button></div></form></dialog>")

    def erstes_passwort_formular(self):
        return (f"<form method=post action=/konto class='panel einst'><div class=ph><h2>{tr('Set your own password')}</h2></div>"
                f"<p class=hint>{tr('The previous password was only for the start. Set your own now, after that only yours works.')}</p>"
                f"<div class=formular><label class=feld><span>{tr('New password')}</span><input type=password name=neu "
                f"autocomplete=new-password minlength=10 required autofocus><small>"
                f"{tr('At least 10 characters. Pick one you don’t use anywhere else.')}</small></label>"
                f"<label class=feld><span>{tr('New password again')}</span><input type=password name=neu2 "
                "autocomplete=new-password minlength=10 required></label>"
                f"</div><div class=fuss><button class='btn primary'>{tr('Next')}</button></div></form>")

    def einstellungen_speichern(self, roh):
        """Übernimmt die Einstellungen von der Webseite. Der Bot nutzt sie ab der nächsten Runde."""
        def feld(name, laenge=200):
            return (roh.get(name) or [""])[0].strip()[:laenge]

        def zahl(name):
            wert = minuten(feld(name).replace(",", "."))
            return int(wert) if wert.is_integer() else wert

        def an(name):
            return name in roh

        s = self.bot.s
        teil = feld("teil")
        if teil == "schalten":
            return self.schalten(roh)   # Schalter einer Kachel unter Bot → Funktionen, speichert selbst
        if teil == "ts_server":
            # Der API-Key geht an diese Adresse. Steht schon einer in manage.json, deshalb nur mit dem eigenen
            # Passwort, damit eine fremde Sitzung ihn nicht an einen eigenen Server umleiten kann. Und nur interne
            # Adressen. Bei der Einrichtung (noch kein Key) gibt es nichts umzuleiten.
            alter_key = str(s.get("api_key") or "").strip()
            if alter_key and not getattr(self, "einrichtung_frei", False) and not self.passwort_bestaetigen(feld("passwort")):
                return tr("Your password is wrong. Nothing changed.")
            key = feld("api_key", 300)
            if not key and not alter_key:
                return tr("Please enter the API key (webquery_api_key from the TS server's ts6.json).")
            if key and (not key.isprintable() or " " in key):
                return tr("The API key doesn't look right. Please copy it exactly as it is in ts6.json.")
            adresse, port = feld("adresse", 253).strip(), feld("port", 10)
            if adresse.count(":") == 1:  # „172.18.0.36:10443“ aus der TS-Konsole: der Port dahinter gehört nicht dazu
                adresse = adresse.split(":")[0]
            if not port.isdigit() or not 0 < int(port) < 65536:
                return tr("The port is a number from 1 to 65535, usually 10443 for https.")
            https = feld("art") != "http"
            ip, grund = adresse_pruefen(adresse.strip("[]"), https)
            if grund:
                return grund
            eingabe = feld("fingerabdruck", 200)
            fingerabdruck = fingerabdruck_normal(eingabe)
            if eingabe and not fingerabdruck:
                return (tr("The fingerprint doesn't look right: 32 pairs of 0-9 and A-F, e.g. “AB:12:…”. Please copy "
                           "the whole line from the TS server's console."))
            if https and not fingerabdruck:
                alt = fingerabdruck_normal(s.get("webquery_fingerabdruck"))
                if alt and ip == s.get("ts_adresse") and int(port) == int(s.get("webquery_port") or 0):
                    fingerabdruck = alt   # Feld leer gelassen: der bisherige gilt weiter
                else:
                    # Anpinnen geht nur bewusst: Der Bot zeigt, was der Server vorlegt, der Admin vergleicht es mit
                    # der Konsole des TS-Servers. Der API-Key geht dabei noch nicht raus.
                    try:
                        gesehen = server_fingerabdruck(ip, int(port))
                    except (OSError, ValueError) as err:
                        if "WRONG_VERSION_NUMBER" in str(err).upper():
                            return tr("Not saved. The TS server at {ip}:{port} does not speak https. Turn on the Web "
                                      "Query with https on the TS server and restart it.", ip=ip, port=port)
                        return tr("Not saved. No https possible at {ip}:{port}: {error}", ip=ip, port=port, error=err)
                    return (tr("Not saved yet. The TS server at {ip}:{port} shows this fingerprint: {seen} — Compare "
                               "it with the line “Fingerabdruck der Web Query (SHA-256)” in the TS server's console. "
                               "Only if both match: copy it into the “Fingerprint” field and save again.", ip=ip, port=port, seen=gesehen))
            # Erst testen, dann speichern: Nur eine Adresse, unter der ein TS-Server antwortet und den Key annimmt,
            # wird übernommen. Sein Name zeigt, dass es der richtige ist.
            probe = Query(ip, int(port), key or alter_key, int(s.get("server_id") or 1), https, fingerabdruck)
            grund = probe.check()
            if grund is not None:
                return tr("Not saved. At {ip}:{port}: {reason}", ip=ip, port=port, reason=grund)
            try:
                name = (probe.cmd("serverinfo") or [{}])[0].get("virtualserver_name") or ""
            except (QueryError, OSError, ValueError):
                name = ""
            s.update(ts_adresse=ip, webquery_port=int(port), webquery_https=https)
            if https:
                s["webquery_fingerabdruck"] = fingerabdruck
            if key:
                s["api_key"] = key
            self.bot.neu_verbinden()
            wie = tr("encrypted") if https else tr("UNENCRYPTED")
            text = (tr("Connection to “{name}” works ({ip}:{port}, {how}).", name=name, ip=ip, port=port, how=wie) if name else
                    tr("Connection works ({ip}:{port}, {how}).", ip=ip, port=port, how=wie))
            text += " " + (tr("Saved, with a new API key. The bot is connecting now.") if key and key != alter_key else
                           tr("Saved, the bot is connecting now."))
        elif teil == "ts_reset":
            s["sicherheit"]["ts_reset"] = an("aktiv")
            text = (tr("Forgot password via TeamSpeak is on.") if an("aktiv") else
                    tr("Forgot password now only works via the bot console."))
        elif teil == "afk":
            s["afk"].update(aktiv=an("aktiv"), minuten=zahl("minuten"), abwesend_minuten=zahl("abwesend_minuten"),
                            channel=feld("channel") or s["afk"]["channel"], zurueckholen=an("zurueckholen"),
                            musikbot_ausnehmen=an("musikbot_ausnehmen"), nachricht=feld("nachricht", 1000),
                            ausnahme_gruppen=[g[:100] for g in roh.get("ausnahme_gruppen", [])],
                            ausnahme_channels=[c[:200] for c in roh.get("ausnahme_channels", [])])
            text = "AFK-Mover gespeichert."
        elif teil == "musikbot":
            song = feld("song_channel_id")
            adresse = feld("oberflaeche", 300)
            if adresse and not adresse.lower().startswith(("http://", "https://")):
                return tr("The address of the music bot interface has to start with http:// or https://.")
            s["musikbot"]["oberflaeche"] = adresse
            s["musikbot"].update(aktiv=an("aktiv"), name=feld("name") or s["musikbot"]["name"],
                                 heimat_channel=feld("heimat_channel") or s["musikbot"]["heimat_channel"],
                                 allein_minuten=zahl("allein_minuten"), ohne_musik_minuten=zahl("ohne_musik_minuten"),
                                 song_channel_id=int(song) if song.isdigit() else 0,
                                 laeuft_zeichen=feld("laeuft_zeichen", 10) or "🎵")
            text = tr("Music bot saved.")
        elif teil == "begruessung":
            s["begruessung"].update(aktiv=an("aktiv"), text=feld("text", 1000))
            text = tr("Welcome message saved.")
        elif teil == "raenge":
            # Pro Zeile Name, Stunden und die ID der Gruppe im TeamSpeak. Leerer Name = Stufe löschen. Neue Stufen
            # kommen über den Assistenten (web/raenge.py), hier nur die vorhandenen.
            # Jede Zeile weiß, welche Stufe sie war (stufe_nr), so bleiben Gruppe und Abzeichen auch bei Stufen, deren
            # Gruppe im TeamSpeak noch fehlt. Ältere Formulare schicken nur die Gruppen-ID (stufe_sgid).
            bisher = list(s["raenge"]["stufen"])
            alt_stufen = {str(st["sgid"]): st for st in bisher if st.get("sgid")}
            alt = {k: st["sgid"] for k, st in alt_stufen.items()}
            stufen = []
            for name, stunden, sgid, nr in itertools.zip_longest(roh.get("stufe_name", []), roh.get("stufe_stunden", []),
                                                                 roh.get("stufe_sgid", []), roh.get("stufe_nr", []),
                                                                 fillvalue=""):
                name = re.sub(r"[\x00-\x1f]", "", name).strip()[:20]
                if not name:
                    continue
                wert = minuten(stunden.replace(",", "."))
                if not wert:
                    return tr("The hours for “{name}” are missing.", name=name)
                stufe = {"name": name, "stunden": int(wert) if wert.is_integer() else wert}
                vorher = bisher[int(nr)] if nr.isdigit() and int(nr) < len(bisher) else alt_stufen.get(sgid)
                if vorher:
                    if vorher.get("name") and vorher["name"] == s["raeume"].get("ab_rang"):
                        s["raeume"]["ab_rang"] = name   # umbenannt: Eigene Räume gelten weiter ab dieser Stufe
                    if vorher.get("sgid"):
                        stufe["sgid"] = vorher["sgid"]
                    if vorher.get("icon_id"):   # zugeordnetes Abzeichen behalten
                        stufe["icon_id"] = vorher["icon_id"]
                stufen.append(stufe)
            if len(stufen) > 12:
                return tr("At most 12 levels.")
            if len({st["stunden"] for st in stufen}) < len(stufen):
                return tr("Two levels have the same hours.")
            if an("aktiv") and not stufen:
                return tr("Without levels there are no ranks.")
            stufen.sort(key=lambda st: st["stunden"])
            weg = [sgid for sgid in alt if sgid not in {str(st.get("sgid")) for st in stufen}]
            s["raenge"].update(aktiv=an("aktiv"), afk_zaehlt=an("afk_zaehlt"), ankuendigen=an("ankuendigen"),
                               text=feld("text", 500), stufen=stufen)
            text = tr("Ranks saved.")
            if (an("aktiv") or weg) and self.bot.q is None:
                text += tr(" The bot sets up the groups in TeamSpeak as soon as it is connected and you save again.")
            elif an("aktiv") or weg:
                threading.Thread(target=self.bot.rang_gruppen_einrichten, args=(weg, an("aktiv")), daemon=True).start()
                text += tr(" The bot sets up the groups in TeamSpeak within the next minute.")
        elif teil == "rang_start":
            return self.rang_starten(roh)
        elif teil == "rang_assistent":
            return self.rang_assistent(roh)
        elif teil == "rang_loeschen":
            return self.rang_loeschen(roh)
        elif teil == "update_pruefen":
            an = (roh.get("aktiv") or [""])[0] == "1"
            s["update"]["pruefen"] = an
            if an:
                threading.Thread(target=update.nachsehen, daemon=True).start()
            text = tr("The bot now checks for new versions once a day.") if an else tr("The bot no longer checks for new "
                                                                                               "versions.")
        elif teil == "update_spaeter":
            s["update"]["spaeter"] = update.STAND["neu"]
            text = tr("The notice comes back with the next version.")
        elif teil == "raenge_zuruecksetzen":
            if not self.passwort_bestaetigen(feld("passwort")):
                return tr("Your password is wrong. Nothing was reset.")
            threading.Thread(target=self.bot.raenge_zuruecksetzen, args=(None, self.konto["name"]), daemon=True).start()
            return (tr("All online times are zero now. The bot removes the rank groups in the background, one "
                       "request per second."))
        elif teil == "rang_zuruecksetzen":
            cldbid = feld("cldbid", 20)
            person = self.bot.daten["zeiten"].get(cldbid) if cldbid.isdigit() else None
            if person is None:
                return tr("I don't know this person.")
            threading.Thread(target=self.bot.raenge_zuruecksetzen, args=(cldbid, self.konto["name"]), daemon=True).start()
            return tr("The online time of {name} is now zero, the rank is gone right away.", name=person.get('name') or cldbid)
        elif teil == "raeume":
            vorlage = feld("name", 40)
            if "{name}" not in vorlage:
                return tr("The room name has to contain {name}, otherwise all rooms are called the same.")
            r = s["raeume"]
            ab_rang = feld("ab_rang", 20)
            if ab_rang and ab_rang not in {st.get("name") for st in s["raenge"].get("stufen") or []}:
                return tr("The rank “{from_rank}” does not exist.", from_rank=ab_rang)
            r.update(aktiv=an("aktiv"), knopf=feld("knopf", 40) or DEFAULT_SETTINGS["raeume"]["knopf"], name=vorlage,
                     leer_minuten=zahl("leer_minuten"),
                     erlaubte_gruppen=[g[:100] for g in roh.get("erlaubte_gruppen", [])], ab_rang=ab_rang,
                     besitzer_darf=[k for k, _, _ in BESITZER_RECHTE if k in roh.get("besitzer_darf", [])])
            text = tr("Own rooms saved.")
            if self.bot.q is None:
                if r["aktiv"]:
                    text += tr(" The bot sets up the button channel as soon as it is connected and you save again.")
            else:
                try:
                    text += self.knopf_einrichten(feld("eltern"))
                except (QueryError, OSError, ValueError) as err:
                    text += tr(" I could not set up the button channel: {error}", error=err)
        elif teil == "neue_channels":
            s["neue_channels"].update(aktiv=an("aktiv"), rein="admins" if feld("rein") == "admins" else "alle",
                                      hochladen="alle" if feld("hochladen") == "alle" else "admins")
            text = tr("New channels saved.")
        elif teil.startswith("twitch_") and teil != "twitch_test":
            return self.twitch_speichern(teil, feld, zahl, an, roh)   # speichert selbst
        elif teil == "twitch":
            t = s["twitch"]
            client_id, secret = feld("client_id", 100), feld("client_secret", 100)
            if client_id and not re.fullmatch(r"[A-Za-z0-9]{10,64}", client_id):
                return tr("The client ID doesn't look right (letters and digits only, as in the Twitch console).")
            if secret and not re.fullmatch(r"[A-Za-z0-9]{10,64}", secret):
                return tr("The client secret doesn't look right (letters and digits only, as in the Twitch console).")
            eingaben = [x for x in re.split(r"[\s,;]+", feld("streamer", 5000)) if x]
            streamer, falsch = [], []
            for eingabe in eingaben:
                login = twitch.login_sauber(eingabe)
                if login is None:
                    falsch.append(eingabe[:30])
                elif login not in streamer:
                    streamer.append(login)
            if falsch:
                return (tr("Not a valid Twitch name: ") + ", ".join(falsch[:5]) + tr(". Allowed are 4 to 25 characters: "
                                                                                       "letters, digits and _. Nothing changed."))
            if len(streamer) > twitch.STREAMER_HOECHSTENS:
                return tr("At most {streamer_limit} streamers.", streamer_limit=twitch.STREAMER_HOECHSTENS)
            ziel = "meiste" if feld("ziel") == "meiste" else "channel"
            ersatz = "nichts" if feld("ersatz") == "nichts" else "channel"
            ausnahmen = [c[:200] for c in roh.get("meiste_ausnahmen", [])][:200]
            channel = feld("channel")
            name = feld("name", 60)
            if name and not ANZEIGENAME.fullmatch(name):
                return tr("The sender name needs 3 to 30 characters, no line break. Nothing changed.")
            vorlage = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", feld("text", 500)).strip()
            if not vorlage:
                return tr("Please enter a text for the announcement.")
            intervall = int(zahl("intervall"))
            if not twitch.INTERVALL_MIN <= intervall <= twitch.INTERVALL_MAX:
                return (tr("The interval is a number from {interval_min} to {interval_max} seconds (don't ask Twitch "
                           "more often than needed).", interval_min=twitch.INTERVALL_MIN, interval_max=twitch.INTERVALL_MAX))
            if an("aktiv"):
                if not (client_id or t.get("client_id")) or not (secret or t.get("client_secret")):
                    return tr("Turning it on needs a client ID and client secret from Twitch (dev.twitch.tv/console).")
                if ziel == "channel" and not channel:
                    return tr("Please choose the channel for the announcements.")
            t.update(aktiv=an("aktiv"), streamer=streamer, ziel=ziel, channel=channel or t.get("channel") or "",
                     intervall=intervall, text=vorlage, name=name, ersatz=ersatz, meiste_ausnahmen=ausnahmen,
                     meiste_ohne_afk=an("meiste_ohne_afk"))
            if client_id:
                t["client_id"] = client_id
            if secret:
                t["client_secret"] = secret
            self.bot.twitch_jetzt.set()   # gleich nachsehen, nicht erst nach dem Intervall
            text = (tr("Twitch saved, {count} streamers, with a new client secret.", count=len(streamer)) if secret else
                    tr("Twitch saved, {count} streamers.", count=len(streamer)))
        elif teil == "koeder":
            return self.koeder_speichern(roh)   # speichert und protokolliert selbst (web/sicherheit.py)
        elif teil == "bot_name":
            name = feld("bot_name", 60)
            if name and not ANZEIGENAME.fullmatch(name):
                return tr("The name needs 3 to 30 characters, no line break. Nothing changed.")
            s["bot_name"] = name
            self.bot.name_zeit = 0   # gleich setzen und prüfen, nicht erst nach ein paar Minuten
            text = (tr("From now on the bot writes as “{name}”. Whether the TS server takes the name shows here in a "
                       "few seconds.", name=name) if name else tr("No custom name anymore. After the next TS "
                                                                        "server restart the Web Query is called "
                                                                        "“serveradmin” again."))
        elif teil == "twitch_test":
            t = s["twitch"]
            if self.bot.q is None or not self.bot.stand:
                return tr("Not connected to the TS server.")
            login = next(iter(t.get("streamer") or []), "teststreamer")
            wo = self.bot.twitch_melden(login, {"user_name": login, "title": tr("Test announcement from the admin bot"),
                                                "game_name": "Just Chatting"}, test=True)
            if not wo:
                return tr("The test announcement did not arrive. What the TS server reported is in the console.")
            if wo.startswith(tr_bot("not posted")):
                return tr("No test announcement sent, {where}.", where=wo)
            ereignis(tr_bot("Website ({name}): Twitch test announcement {where}.", name=self.konto["name"], where=wo))
            return tr("Test announcement {where}. Check the chat there to see whether it arrived.", where=wo)
        elif teil == "test_nachricht":
            cid = feld("cid", 20)
            if self.bot.q is None:
                return tr("Not connected to the TS server.")
            if not cid.isdigit():
                return tr("Please choose a channel.")
            try:
                self.bot.channel_nachricht(cid, tr("🎉 Test from the admin bot: whoever reads this in this channel's "
                                                   "chat also sees the rank announcements."))
            except QueryError as err:
                return tr("The TS server refuses messages in the channel chat ({error}). Announcements then come "
                          "privately.", error=err)
            except (OSError, ValueError) as err:
                return tr("TS server not reachable: {error}", error=err)
            return (tr("The TS server accepted the test message. Check the channel chat to see whether it arrived."))
        else:
            return tr("Unknown setting.")
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text

    # --- Bot → Funktionen, Ränge, Twitch und Verwaltung → Verbindung ---

    def raenge_seite(self, d):
        return self.raenge_teile(d) if d else self.nicht_verbunden()

    def schalten(self, roh):
        """Der Schalter auf einer Kachel unter Bot → Funktionen: nur an oder aus, die übrigen Einstellungen bleiben."""
        was = (roh.get("was") or [""])[0]
        an = (roh.get("aktiv") or [""])[0] == "1"
        s = self.bot.s
        namen = {"afk": "AFK-Mover", "musikbot": "Musikbot", "begruessung": tr("Welcome message"), "raeume": tr("Own rooms"),
                 "neue_channels": tr("New channels")}
        if was not in namen:
            return tr("Unknown setting.")
        s[was]["aktiv"] = an
        text = tr("{name} is on now.", name=namen[was]) if an else tr("{name} is off now.", name=namen[was])
        if was == "raeume":
            # Wie beim Speichern: Der Knopf-Channel kommt mit dem Einschalten und geht mit dem Ausschalten.
            r = s["raeume"]
            if self.bot.q is None:
                if an:
                    text += tr(" The bot sets up the button channel as soon as it is connected and you save again.")
            else:
                channels = (self.bot.stand or {}).get("channels", [])
                eltern = "0" if r.get("eltern") == "" else (r.get("eltern") or "0")
                if eltern != "0" and find_channel(channels, eltern) is None:
                    eltern = "0"
                try:
                    text += self.knopf_einrichten(eltern)
                except (QueryError, OSError, ValueError) as err:
                    text += tr(" I could not set up the button channel: {error}", error=err)
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text

    def raenge_teile(self, d):
        """Was die Seite Ränge von hier braucht: Hinweis zum AFK-Channel, Channels für die Testnachricht, Zurücksetzen."""
        s = self.bot.s
        channels = d["channels"]
        pfade = self.pfade(channels)
        a, rg = s["afk"], s["raenge"]
        # Woher der Bot den AFK-Channel kennt: vom AFK-Mover, sonst am Namen. Kennt er keinen, zählt alles mit.
        afk_hinweis = ""
        if not rg.get("afk_zaehlt"):
            afk_cid = afk_channel(channels, a.get("channel"))
            zum_mover = "<a href='/funktionen?offen=sl-afk'>" + tr("Features → AFK mover") + "</a>"
            if afk_cid and afk_cid == find_channel(channels, a.get("channel")):
                afk_hinweis = ("<small class=muted>" + tr("The AFK channel is “{name}” from {link}.",
                                                          name=e(pfade.get(afk_cid, afk_cid)), link=zum_mover) + "</small>")
            elif afk_cid:
                afk_hinweis = ("<small class=muted>" + tr("The AFK channel is “{name}”, recognized by its name. You "
                                                          "can pick it for sure under {link}.", name=e(pfade.get(afk_cid, afk_cid)), link=zum_mover)
                               + "</small>")
            elif channels:
                afk_hinweis = ("<p class=warn-box>" + tr("The bot knows no AFK channel, so all time counts right "
                                                         "now. Choose it under {link}, even if the AFK mover stays "
                                                         "off.", link=zum_mover)
                               + "</p>")
        channel_optionen = "".join(f"<option value={e(c)}>{e(p)}</option>" for c, p in pfade.items())
        return self.raenge_bereich(d, {"afk_hinweis": afk_hinweis, "channel_optionen": channel_optionen,
                                       "zuruecksetzen": self.raenge_zuruecksetzen_formular()})

    # --- Bot → Twitch: vier Karten (Zugang, Streamer, wohin, Text der Meldung) ---

    def twitch_speichern(self, teil, feld, zahl, an, roh):
        """Die Karten der Seite Twitch. Jede speichert nur ihren Teil."""
        s = self.bot.s
        t = s["twitch"]
        if teil == "twitch_schalten":
            ein = (roh.get("aktiv") or [""])[0] == "1"
            if ein and not (t.get("client_id") and t.get("client_secret")):
                return tr("Turning it on needs a client ID and client secret from Twitch (dev.twitch.tv/console).")
            if ein and t.get("ziel") != "meiste" and not str(t.get("channel") or "").strip():
                return tr("Please choose the channel under “Where and how often” first.")
            t["aktiv"] = ein
            text = tr("Twitch announcements are on now.") if ein else tr("Twitch announcements are off now.")
        elif teil == "twitch_zugang":
            client_id, secret = feld("client_id", 100), feld("client_secret", 100)
            if client_id and not re.fullmatch(r"[A-Za-z0-9]{10,64}", client_id):
                return tr("The client ID doesn't look right (letters and digits only, as in the Twitch console).")
            if secret and not re.fullmatch(r"[A-Za-z0-9]{10,64}", secret):
                return tr("The client secret doesn't look right (letters and digits only, as in the Twitch console).")
            if client_id:
                t["client_id"] = client_id
            if secret:
                t["client_secret"] = secret
            text = tr("Twitch access saved, with a new client secret.") if secret else tr("Twitch access saved.")
        elif teil == "twitch_streamer":
            liste = list(t.get("streamer") or [])
            weg, neu = feld("weg", 100), feld("neu", 100)
            if weg:
                if weg not in liste:
                    return tr("I don't know this streamer.")
                liste.remove(weg)
                text = f"Streamer {weg} entfernt."
            else:
                login = twitch.login_sauber(neu)
                if login is None:
                    return (tr("“{new}” is not a valid Twitch name. Allowed are 4 to 25 characters: letters, digits "
                               "and _, or the link to the channel.", new=neu[:30]))
                if login in liste:
                    return tr("{login} is already in the list.", login=login)
                if len(liste) >= twitch.STREAMER_HOECHSTENS:
                    return tr("At most {streamer_limit} streamers.", streamer_limit=twitch.STREAMER_HOECHSTENS)
                liste.append(login)
                text = tr("Streamer {login} added.", login=login)
            t["streamer"] = liste
        elif teil == "twitch_optionen":
            ziel = "meiste" if feld("ziel") == "meiste" else "channel"
            channel = feld("channel")
            name = feld("name", 60)
            if name and not ANZEIGENAME.fullmatch(name):
                return tr("The sender name needs 3 to 30 characters, no line break. Nothing changed.")
            intervall = int(zahl("intervall"))
            if not twitch.INTERVALL_MIN <= intervall <= twitch.INTERVALL_MAX:
                return tr("The interval is a number from {interval_min} to {interval_max} seconds.", interval_min=twitch.INTERVALL_MIN, interval_max=twitch.INTERVALL_MAX)
            if t.get("aktiv") and ziel == "channel" and not channel:
                return tr("Please choose the channel for the announcements.")
            t.update(ziel=ziel, channel=channel or t.get("channel") or "", ersatz="nichts" if feld("ersatz") == "nichts" else "channel",
                     name=name, intervall=intervall, meiste_ohne_afk=an("meiste_ohne_afk"),
                     meiste_ausnahmen=[c[:200] for c in roh.get("meiste_ausnahmen", [])][:200])
            text = tr("Twitch: Where and how often saved.")
        elif teil == "twitch_text":
            vorlage = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", feld("text", 500)).strip()
            if not vorlage:
                return tr("Please enter a text for the announcement.")
            t["text"] = vorlage
            text = tr("Text of the Twitch announcement saved.")
        else:
            return tr("Unknown setting.")
        self.bot.twitch_jetzt.set()   # gleich nachsehen, nicht erst nach dem Intervall
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        ereignis(tr_bot("Website ({name}): {content}", name=self.konto["name"], content=text))
        return text
