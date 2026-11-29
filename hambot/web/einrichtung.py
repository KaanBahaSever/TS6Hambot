"""
Einrichtung in 5 Schritten (Klickdummy, abgenommen): Willkommen (Sprache, Passwort), TS-Server vorbereiten (wo läuft
er, Zertifikat), Verbinden (Adresse, Port, API-Key, Fingerabdruck bestätigen), Funktionen, Fertig.

Der Stand steht in manage.json unter „einrichtung“: "start" (neu installiert), "verbinden", "funktionen", "fertig",
leer = eingerichtet. Alte Installationen ohne den Eintrag sehen die Einrichtung nur, wenn Adresse oder API-Key fehlen.
"""

import os
import time

from ..grundlagen import DATEN_ORDNER, ereignis, minuten, save_settings, standardtexte_uebersetzen
from ..hilfen import find_channel
from ..query import fingerabdruck_normal, server_fingerabdruck
from ..sprache import merken, tr
from .aussehen import e, icon, li, seite, SKRIPT, versteckt
from .einstellungen import adresse_pruefen
from .farben import logo
from .. import sprache

SCHRITTE = [merken("Welcome"), merken("Prepare TS server"), merken("Connect"), merken("Features"),
            merken("Done")]
ORTE = {
    "docker": ("docker", "Docker Compose", merken("TS server and bot run together from our docker-compose.yml."),
               "teamspeak"),
    "gleich": ("server", merken("On the same machine"), merken("TS server and bot run on the same PC or VPS."),
               "127.0.0.1"),
    "panel": ("wolke", merken("At a host with a panel"), merken("Pterodactyl, Pelican or a game server host."), ""),
    "extern": ("stecker", merken("Another server on the internet"),
               merken("The TS server runs somewhere else. Encrypted only."), ""),
}


def zert_ordner():
    return os.path.join(DATEN_ORDNER, "ts-zertifikat")


class EinrichtungSeiten:
    """Teil der Klasse Webseite (web/server.py)."""

    def einrichtung_schritt(self):
        """Welcher Schritt gerade dran ist, oder None (eingerichtet)."""
        s = self.bot.s
        stand = str(s.get("einrichtung") or "")
        fehlt = not str(s.get("api_key") or "").strip() or not str(s.get("ts_adresse") or "").strip()
        if not stand and not fehlt:
            return None
        if self.konto.get("neues_passwort"):
            return 1
        return {"verbinden": 3, "funktionen": 4, "fertig": 5}.get(stand, 2)

    def einrichtung_ort(self):
        s = self.bot.s
        ort = str(s.get("einrichtung_ort") or "")
        if ort not in ORTE:
            ort = "docker" if os.environ.get("HAMBOT_DOCKER") else "gleich"
        return ort

    # --- Seite ---

    def einrichtung_seite(self, schritt, meldung, sitzung):
        liste = "".join(f"<li class='{'on' if i == schritt else 'fertig' if i < schritt else ''}'"
                        f"{' aria-current=step' if i == schritt else ''}><span class=n>{'✓' if i < schritt else i}</span>"
                        f"<span class=lbl>{tr(t)}</span></li>" for i, t in enumerate(SCHRITTE, 1))
        titel, text, inhalt, fuss = [self.ew_schritt1, self.ew_schritt2, self.ew_schritt3, self.ew_schritt4,
                                     self.ew_schritt5][schritt - 1](sitzung)
        toast = f"<p class=ew-meldung role=status>{e(meldung)}</p>" if meldung else ""
        karte = (f"<section class='panel ew-karte'><div class=ew-oben><span class=dim>"
                 f"{tr('Step {n} of 5', n=schritt)}</span><h1>{titel}</h1><p class=muted>{text}</p></div>{toast}"
                 f"<div class=ew-inhalt>{inhalt}</div><div class=ew-fuss>{fuss}</div></section>")
        seite_html = (f"<div class=ew><aside class=ew-seite><div class=brand>{icon(logo(self.farbe()))}"
                      f"<b>{tr('TS Admin')}</b></div><ol class=ew-schritte>{liste}</ol></aside>{karte}</div>")
        return seite(f"{tr('Setup')} · {tr('TS Admin')}", seite_html, SKRIPT, farbe=self.farbe())

    def ew_schritt1(self, sitzung):
        jetzt = sprache.aktuell()
        wahl = "".join(f"<label class=ew-sprache><input type=radio name=sprache value={k}{' checked' if k == jetzt else ''}>"
                       f"<span><span class=kz>{k.upper()}</span>{e(n)}</span></label>" for k, n in sprache.sprachen().items())
        inhalt = (f"<form method=post action=/einrichtung id=ew-form>{versteckt(was='passwort')}"
                  f"<div class=feld><span>{tr('Language')}</span><div class=ew-sprachen>{wahl}</div>"
                  f"<small>{tr('Applies to the dashboard, console and the bot’s messages. More languages go as a file into the sprachen folder.')}</small></div>"
                  f"<div class=felder><label class=feld><span>{tr('New password')}</span><input type=password name=neu minlength=10 "
                  f"required autocomplete=new-password><small>{tr('At least 10 characters. A sentence of several words works well.')}</small></label>"
                  f"<label class=feld><span>{tr('Again')}</span><input type=password name=neu2 minlength=10 required "
                  f"autocomplete=new-password></label></div></form>")
        fuss = f"<button class='btn primary' form=ew-form>{tr('Next')}{li('rechts')}</button>"
        return (tr("Welcome"), tr("First your language and a password of your own. The code from the console "
                                     "stops working afterwards."),
                inhalt, fuss)

    def ew_schritt2(self, sitzung):
        ort = self.einrichtung_ort()
        orte = "".join(
            f"<button class='ort{' on' if k == ort else ''}' name=ort value={k}><span class=sym>{li(ic)}</span>"
            f"<span><b>{tr(t)}</b><small>{tr(s)}</small></span><span class=radio></span></button>"
            for k, (ic, t, s, _) in ORTE.items())
        ordner = zert_ordner()
        da = os.path.exists(os.path.join(ordner, "query.pem")) and os.path.exists(os.path.join(ordner, "query-key.pem"))

        def wo(ic, t):
            return f"<span class=wo>{li(ic)}{t}</span>"

        def code(t):
            return f"<pre class=ew-code>{e(t)}</pre>"

        zert = (f"<li class='{'erledigt' if da else ''}'>{wo('bot', tr('Here in the bot'))}"
                + tr("<b>Create a certificate.</b> It encrypts the way to the TS server. The key never passes "
                     "through the browser.")
                + (f"<div class=ew-pfade><code>{e(ordner)}/query.pem</code><code>{e(ordner)}/query-key.pem</code></div>" if da else
                   f"<div><button class=btn name=was value=zertifikat>{li('schloss')}{tr('Create certificate')}</button></div>")
                + "</li>")
        key = (f"<li>{wo('mic', tr('TS server console'))}"
               + tr("<b>Get the API key.</b> The TS server shows it on first start, you need it in the next step.") + "</li>")
        start = f"--query-https-enable --query-https-certificate {ordner}/query.pem --query-https-private-key {ordner}/query-key.pem"
        if ort == "docker":
            schritte = (f"<li class=erledigt>{wo('code', 'docker-compose.yml')}"
                        + tr("<b>Already done with our docker-compose.yml.</b> Web Query, certificate and allowlist "
                             "are set up there.")
                        + f"</li><li>{wo('mic', tr('Terminal on the server'))}"
                        + tr("<b>Get the API key.</b> It is in the TS server's log:")
                        + f"{code('docker compose logs teamspeak | grep -i key')}</li>")
        elif ort == "gleich":
            schritte = zert + (f"<li>{wo('mic', tr('TS server start command'))}"
                               + tr("<b>Turn on the Web Query with https.</b> Add this to the start command, then "
                                    "restart:")
                               + f"{code(start)}</li>") + key
        elif ort == "panel":
            schritte = zert + (f"<li>{wo('ordner', tr('Panel → TS server → Files'))}"
                               + tr("<b>Upload both files</b> into the TS server's top folder. You find them in the "
                                    "bot's file manager.")
                               + f"</li><li>{wo('server', tr('Panel → TS server → Startup'))}"
                               + tr("<b>Turn on Query HTTPS</b> and enter <code>query.pem</code> and "
                                    "<code>query-key.pem</code>. Then restart.")
                               + f"</li><li>{wo('mic', tr('TS server console'))}"
                               + tr("<b>Get the API key and internal address.</b> Use the internal address (usually "
                                    "172.x.x.x), not the public one.")
                               + "</li>")
        else:
            schritte = zert + (f"<li>{wo('server', tr('On the TS server'))}"
                               + tr("<b>Copy the files over and turn on https,</b> e.g. via SFTP, then extend the "
                                    "start command as in “On the same machine”.")
                               + f"</li><li>{wo('schild', tr('TS server firewall'))}"
                               + tr("<b>Open the port for the bot only.</b>") + "</li>") + key
        inhalt = (f"<form method=post action=/einrichtung>{versteckt(was='ort')}<div class=orte>{orte}</div></form>"
                  f"<form method=post action=/einrichtung class=anleitung>"
                  f"<div class=ak>{li('info')}{tr('How to prepare the TS server')}<small>"
                  f"{tr('Each step says where it belongs. None of it goes into the bot’s console.')}</small></div>"
                  f"<ol class=schritte-ts>{schritte}</ol></form>")
        fuss = (f"<span class=dim>{tr('The bot checks in the next step whether everything fits.')}</span>"
                f"<form method=post action=/einrichtung>{versteckt(was='weiter')}"
                f"<button class='btn primary'>{tr('Next')}{li('rechts')}</button></form>")
        return (tr("Where does your TS server run?"),
                tr("The bot talks to it through the Web Query. Pick where it runs and you only see your steps."),
                inhalt, fuss)

    def ew_schritt3(self, sitzung):
        s, v = self.bot.s, self.bot.verbindung
        ort = self.einrichtung_ort()
        eingetragen = bool(str(s.get("api_key") or "").strip()) and bool(str(s.get("ts_adresse") or "").strip())
        offen = sitzung.get("einrichtung_fp")
        titel = tr("Connect to the TS server")
        zurueck = (f"<form method=post action=/einrichtung>{versteckt(was='zurueck')}"
                   f"<button class='btn leise'>{tr('Back')}</button></form>")
        if eingetragen and v["verbunden"]:
            inhalt = (f"<p class=ok-box>{li('haken')}<span>"
                      + tr("<b>Connected to {address}</b>, encrypted, fingerprint saved.", address=e(v["adresse"]))
                      + "</span></p>")
            if self.bot.eigene_ip and ort in ("panel", "extern"):
                inhalt += ("<div class=warn-box><p>"
                           + tr("<b>Add it to the allowlist.</b> Otherwise the bot asks at most once per second. Put "
                                "this line into the TS server's <code>query_ip_allowlist.txt</code>, then restart it:")
                           + f"</p><pre class=ew-code>{e(self.bot.eigene_ip)}</pre></div>")
            fuss = (zurueck + f"<form method=post action=/einrichtung>{versteckt(was='weiter')}"
                    f"<button class='btn primary'>{tr('Next')}{li('rechts')}</button></form>")
            return titel, tr("The bot is connected."), inhalt, fuss
        if offen:
            inhalt = (f"<form method=post action=/einrichtung class=ew-pruef>{versteckt(was='fp_ok')}"
                      f"<b>{li('schild')}{tr('The TS server shows this fingerprint')}</b><code class=ew-fp>{e(offen['fp'])}</code>"
                      f"<p class=muted>{tr('Compare it with the “fingerprint” line in the TS server’s console or with <code>ts-zertifikat</code> in the bot. Only after you confirm does the bot send the API key.')}</p>"
                      f"<div class=ew-knoepfe><button class='btn primary'>{li('haken')}{tr('Matches, connect')}</button>"
                      f"<button class=btn name=was value=fp_nein formnovalidate>{tr('Doesn’t match')}</button></div></form>")
            return (titel, tr("{target}: compare first, then connect.", target=f"{e(offen['adresse'])}:{e(offen['port'])}"),
                    inhalt, zurueck)
        warten = ""
        if eingetragen and not offen:
            grund = " " + tr("Last: {reason}", reason=e(v["grund"])) if v.get("grund") else ""
            warten = (f"<p class=info-box data-neu-laden=3>"
                      f"{tr('The bot is connecting to {address} …', address=e(s.get('ts_adresse')))}{grund}</p>")
        vorschlag = ORTE[ort][3]
        adresse = str(s.get("ts_adresse") or "") or vorschlag
        hilfe = {"docker": tr("Name of the TS service in the compose file."), "panel": tr("The internal address, not the public "
                                                                                         "one."),
                 "gleich": tr("127.0.0.1 means: this machine."), "extern": tr("IP or name of the TS server.")}[ort]
        hat_key = bool(str(s.get("api_key") or "").strip())
        key_attr = f" placeholder='{tr('already set')}'" if hat_key else " required"
        inhalt = (f"<form method=post action=/einrichtung id=ew-form>{versteckt(was='pruefen')}<div class=felder>"
                  f"<label class=feld><span>{tr('Address')}</span><input type=text name=adresse maxlength=253 required value='{e(adresse)}' "
                  f"placeholder='{'172.18.0.5' if ort == 'panel' else 'ts.example.org'}'><small>{hilfe}</small></label>"
                  f"<label class=feld><span>{tr('Web Query port')}</span><input type=number name=port min=1 max=65535 required "
                  f"value='{e(s.get('webquery_port') or 10443)}'><small>{tr('Usually 10443 for https.')}</small></label></div>"
                  f"<label class=feld><span>API-Key</span><input type=password name=api_key maxlength=300 autocomplete=off{key_attr}>"
                  f"<small>{tr('Secret like a password. Don’t show it in chats or screenshots.')}</small></label></form>")
        inhalt = warten + inhalt
        fuss = zurueck + f"<button class='btn primary' form=ew-form>{tr('Check connection')}</button>"
        text = (tr("Address and port are filled in, only the API key is missing.") if ort == "docker" else
                tr("The bot checks everything before it saves."))
        return titel, text, inhalt, fuss

    def ew_schritt4(self, sitzung):
        s = self.bot.s
        d = self.server_daten()
        channels = (d or {}).get("channels") or []
        pfade = self.pfade(channels) if channels else {}
        a, b, rm = s["afk"], s["begruessung"], s["raeume"]
        afk_cid = find_channel(channels, a.get("channel")) if channels else None
        kanal_opt = "".join(f"<option value='{e(p)}'{' selected' if c == afk_cid else ''}>{e(p)}</option>" for c, p in pfade.items())
        if not afk_cid:
            kanal_opt = f"<option value=''>{tr('Please choose')}</option>" + kanal_opt
        jetzt_min = minuten(a.get("minuten")) or 30
        min_opt = "".join(f"<option value={m}{' selected' if m == jetzt_min else ''}>{tr('{n} minutes', n=m)}</option>"
                          for m in (15, 30, 60, 120))
        gruss = str(b.get("text") or "") or tr("Hi {name}, great to have you here!")

        def schalt(name, an, label):
            return (f"<label class=schalter><input type=checkbox name={name}{' checked' if an else ''} aria-label='{label}'>"
                    f"<span class=spur></span></label>")

        def zeile(titel, hilfe, rechts="", unten=""):
            mehr = " mehr" if unten else ""
            return (f"<div class='reihe{mehr}'><div class=txt><b>{titel}</b><small>{hilfe}</small></div>"
                    + (f"<div class=ctrl>{rechts}</div>" if rechts else "") + (f"<div class=unter>{unten}</div>" if unten else "")
                    + "</div>")

        inhalt = (f"<form method=post action=/einrichtung id=ew-form class='panel flach'>{versteckt(was='funktionen')}<div class=reihen>"
                  + zeile(tr("Name in chat"), tr("The bot's name when it writes."),
                          unten=f"<input type=text name=bot_name maxlength=30 value='{e(s.get('bot_name') or 'Hambot')}'>")
                  + zeile("AFK-Mover", tr("Whoever stays silent for long goes to the AFK channel and comes back on "
                                          "talking."),
                          schalt("afk", a.get("aktiv", True), "AFK-Mover"),
                          f"<div class=felder><label class=feld><span>{tr('AFK channel')}</span><select class='dd voll' "
                          f"name=afk_channel>{kanal_opt}</select></label><label class=feld><span>{tr('After')}</span>"
                          f"<select class='dd voll' name=afk_minuten>{min_opt}</select></label></div>")
                  + zeile(tr("Welcome message"), tr("Everyone who joins gets a private message."),
                          schalt("gruss", b.get("aktiv"), tr("Welcome message")),
                          f"<input type=text name=gruss_text maxlength=1000 value='{e(gruss)}'>"
                          f"<small class=dim>{tr('{name} becomes the person’s name.')}</small>")
                  + zeile(tr("Own rooms"), tr("Own room via a button channel, deleted when empty."),
                          schalt("raeume", rm.get("aktiv"), tr("Own rooms")))
                  + zeile(tr("Ranks by online time"), tr("Has its own assistant."), f"<span class=pill>{tr('later')}</span>")
                  + "</div></form>")
        fuss = (f"<form method=post action=/einrichtung>{versteckt(was='zurueck')}<button class='btn leise'>{tr('Back')}</button></form>"
                f"<button class='btn primary' form=ew-form>{tr('Save and continue')}{li('rechts')}</button>")
        return (tr("What should the bot do?"), tr("The main features. You can change everything later under Bot → "
                                                   "Features."),
                inhalt, fuss)

    def ew_schritt5(self, sitzung):
        s, v = self.bot.s, self.bot.verbindung
        an = [tr(t) for k, t in (("afk", "AFK-Mover"), ("begruessung", merken("Welcome message")), ("raeume", merken("Own rooms")))
              if s[k].get("aktiv")]
        adresse = f"{'https' if self.https else 'http'}://{self.headers.get('Host', '')}"
        inhalt = (f"<ul class=check><li>{li('haken')}{tr('Password set')}</li>"
                  f"<li>{li('haken')}{tr('Connected to {address}, fingerprint saved', address=e(v.get('adresse') or s.get('ts_adresse') or ''))}</li>"
                  f"<li>{li('haken')}{tr('On: {list}', list=', '.join(an)) if an else tr('No feature on yet')}</li>"
                  f"<li class=offen>{li('info')}{tr('Tip: bookmark <b>{address}</b>', address=e(adresse))}</li></ul>"
                  f"<div class=weiter-k><a href=/raenge>{li('rang')}<b>{tr('Set up ranks')}</b><small>{tr('Badges by online time')}</small></a>"
                  f"<a href='/channels?ansicht=rechte'>{li('mic')}<b>{tr('Channel rights')}</b><small>{tr('Who may join and talk where')}</small></a>"
                  f"<a href=/konten>{li('leute')}<b>{tr('Invite friends')}</b><small>{tr('Dashboard accounts')}</small></a></div>")
        fuss = (f"<form method=post action=/einrichtung>{versteckt(was='ende')}"
                f"<button class='btn primary'>{tr('Go to dashboard')}{li('rechts')}</button></form>")
        return tr("Done, the bot is running"), tr("Everything important is set up. Here is what you can do next."), inhalt, fuss

    # --- Formulare ---

    def einrichtung_aendern(self, form, roh, daten):
        """POST /einrichtung. Gibt die Meldung zurück, danach geht es zurück auf /."""
        s = self.bot.s
        schritt = self.einrichtung_schritt()
        if schritt is None:
            return ""
        was = form.get("was", "")

        def setzen(stand):
            s["einrichtung"] = stand
            save_settings(s)

        if schritt == 1 and was == "passwort":
            if sprache.gueltig(form.get("sprache", "")):
                s["sprache"] = form["sprache"]
                sprache.global_setzen(s["sprache"])
                standardtexte_uebersetzen(s, s["sprache"])
                sprache.setzen("")
            text = self.passwort_aendern(form, daten)
            if not self.konto.get("neues_passwort") and not s.get("einrichtung"):
                setzen("start")
            return text
        if schritt == 2:
            if was == "ort" and form.get("ort") in ORTE:
                s["einrichtung_ort"] = form["ort"]
                save_settings(s)
                return ""
            if was == "zertifikat":
                from ..starten import ts_zertifikat
                ts_zertifikat(zert_ordner())
                ereignis(tr("Website ({name}): certificate for the Web Query created.", name=self.konto["name"]))
                return tr("Certificate created.")
            if was == "weiter":
                setzen("verbinden")
                return ""
        if schritt == 3:
            if was == "zurueck":
                daten.pop("einrichtung_fp", None)
                setzen("start")
                return ""
            if was == "weiter" and self.bot.verbindung["verbunden"]:
                setzen("funktionen")
                return tr("Connected. Now the features.")
            if was == "pruefen":
                adresse = form.get("adresse", "").strip()[:253]
                if adresse.count(":") == 1:
                    adresse = adresse.split(":")[0]
                port = form.get("port", "").strip()
                if not port.isdigit() or not 0 < int(port) < 65536:
                    return tr("The port is a number from 1 to 65535, usually 10443 for https.")
                key = form.get("api_key", "").strip()[:300]
                if not key and not str(s.get("api_key") or "").strip():
                    return tr("Please enter the API key.")
                ip, grund = adresse_pruefen(adresse, True)
                if grund:
                    return grund
                try:
                    fp = server_fingerabdruck(ip, int(port))
                except (OSError, ValueError) as err:
                    if "WRONG_VERSION_NUMBER" in str(err).upper():
                        return tr("At {target} the TS server does not speak https. Is the Web Query on with https "
                                  "(step 2)?",
                                  target=f"{ip}:{port}")
                    return tr("Port {port} does not answer. Is the TS server running and the Web Query on (step 2)?", port=port)
                # Der Key bleibt nur im Speicher dieser Sitzung, bis der Fingerabdruck bestätigt ist.
                daten["einrichtung_fp"] = {"adresse": adresse, "port": port, "key": key, "fp": fp, "bis": time.time() + 600}
                return ""
            if was == "fp_nein":
                daten.pop("einrichtung_fp", None)
                return tr("Good that you compared. The bot did not send the API key. Check the address, maybe "
                          "another server answered.")
            if was == "fp_ok":
                offen = daten.pop("einrichtung_fp", None)
                if not offen or offen["bis"] < time.time():
                    return tr("That took too long. Please check again.")
                roh_ts = {"teil": ["ts_server"], "adresse": [offen["adresse"]], "port": [offen["port"]], "art": ["https"],
                          "fingerabdruck": [fingerabdruck_normal(offen["fp"])], "api_key": [offen["key"]]}
                self.einrichtung_frei = True   # in der Einrichtung fragt die Seite nicht nochmal nach dem Passwort
                try:
                    text = self.einstellungen_speichern(roh_ts)
                finally:
                    self.einrichtung_frei = False
                return text
        if schritt == 4:
            if was == "zurueck":
                setzen("verbinden")
                return ""
            if was == "funktionen":
                name = form.get("bot_name", "").strip()[:30]
                if name and len(name) >= 3:
                    s["bot_name"] = name
                if form.get("afk_channel"):
                    s["afk"]["channel"] = form["afk_channel"][:200]
                if form.get("afk_minuten", "").isdigit():
                    s["afk"]["minuten"] = int(form["afk_minuten"])
                s["afk"]["aktiv"] = "afk" in roh
                s["begruessung"].update(aktiv="gruss" in roh, text=form.get("gruss_text", "")[:1000])
                raeume = "raeume" in roh
                save_settings(s)
                if raeume != bool(s["raeume"].get("aktiv")):
                    self.schalten({"was": ["raeume"], "aktiv": ["1" if raeume else "0"]})
                setzen("fertig")
                ereignis(tr("Website ({name}): setup, features saved.", name=self.konto["name"]))
                return tr("Saved.")
        if schritt == 5 and was == "ende":
            setzen("")
            return tr("All set. Have fun!")
        return ""
