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

SCHRITTE = [merken("Willkommen"), merken("TS-Server vorbereiten"), merken("Verbinden"), merken("Funktionen"),
            merken("Fertig")]
ORTE = {
    "docker": ("docker", "Docker Compose", merken("TS-Server und Bot laufen zusammen aus unserer docker-compose.yml."),
               "teamspeak"),
    "gleich": ("server", merken("Auf demselben Rechner"), merken("TS-Server und Bot laufen auf demselben PC oder vServer."),
               "127.0.0.1"),
    "panel": ("wolke", merken("Bei einem Hoster mit Panel"), merken("Pterodactyl, Pelican oder ein Gameserver-Hoster."), ""),
    "extern": ("stecker", merken("Anderer Server im Internet"),
               merken("Der TS-Server steht woanders. Geht nur verschlüsselt."), ""),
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
                 f"{tr('Schritt {n} von 5', n=schritt)}</span><h1>{titel}</h1><p class=muted>{text}</p></div>{toast}"
                 f"<div class=ew-inhalt>{inhalt}</div><div class=ew-fuss>{fuss}</div></section>")
        seite_html = (f"<div class=ew><aside class=ew-seite><div class=brand>{icon(logo(self.farbe()))}"
                      f"<b>{tr('TS Verwaltung')}</b></div><ol class=ew-schritte>{liste}</ol></aside>{karte}</div>")
        return seite(f"{tr('Einrichtung')} · {tr('TS Verwaltung')}", seite_html, SKRIPT, farbe=self.farbe())

    def ew_schritt1(self, sitzung):
        jetzt = sprache.aktuell()
        wahl = "".join(f"<label class=ew-sprache><input type=radio name=sprache value={k}{' checked' if k == jetzt else ''}>"
                       f"<span><span class=kz>{k.upper()}</span>{e(n)}</span></label>" for k, n in sprache.sprachen().items())
        inhalt = (f"<form method=post action=/einrichtung id=ew-form>{versteckt(was='passwort')}"
                  f"<div class=feld><span>{tr('Sprache')}</span><div class=ew-sprachen>{wahl}</div>"
                  f"<small>{tr('Gilt für Dashboard, Konsole und Nachrichten des Bots. Weitere Sprachen kommen als Datei in den Ordner sprachen.')}</small></div>"
                  f"<div class=felder><label class=feld><span>{tr('Neues Passwort')}</span><input type=password name=neu minlength=10 "
                  f"required autocomplete=new-password><small>{tr('Mindestens 10 Zeichen. Ein Satz aus mehreren Wörtern ist gut.')}</small></label>"
                  f"<label class=feld><span>{tr('Noch einmal')}</span><input type=password name=neu2 minlength=10 required "
                  f"autocomplete=new-password></label></div></form>")
        fuss = f"<button class='btn primary' form=ew-form>{tr('Weiter')}{li('rechts')}</button>"
        return (tr("Willkommen"), tr("Zuerst die Sprache und ein eigenes Passwort. Der Code aus der Konsole gilt danach nicht mehr."),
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

        zert = (f"<li class='{'erledigt' if da else ''}'>{wo('bot', tr('Hier im Bot'))}"
                + tr("<b>Zertifikat erzeugen.</b> Damit ist der Weg zum TS-Server verschlüsselt. Der Schlüssel geht nicht durch den Browser.")
                + (f"<div class=ew-pfade><code>{e(ordner)}/query.pem</code><code>{e(ordner)}/query-key.pem</code></div>" if da else
                   f"<div><button class=btn name=was value=zertifikat>{li('schloss')}{tr('Zertifikat erzeugen')}</button></div>")
                + "</li>")
        key = (f"<li>{wo('mic', tr('Konsole des TS-Servers'))}"
               + tr("<b>API-Key holen.</b> Der TS-Server zeigt ihn beim ersten Start, du brauchst ihn im nächsten Schritt.") + "</li>")
        start = f"--query-https-enable --query-https-certificate {ordner}/query.pem --query-https-private-key {ordner}/query-key.pem"
        if ort == "docker":
            schritte = (f"<li class=erledigt>{wo('code', 'docker-compose.yml')}"
                        + tr("<b>Schon erledigt mit unserer docker-compose.yml.</b> Web Query, Zertifikat und Allowlist sind dort eingestellt.")
                        + f"</li><li>{wo('mic', tr('Terminal auf dem Server'))}"
                        + tr("<b>API-Key holen.</b> Steht im Log des TS-Servers:")
                        + f"{code('docker compose logs teamspeak | grep -i key')}</li>")
        elif ort == "gleich":
            schritte = zert + (f"<li>{wo('mic', tr('Startbefehl des TS-Servers'))}"
                               + tr("<b>Web Query mit https einschalten.</b> Das an den Startbefehl hängen, dann neu starten:")
                               + f"{code(start)}</li>") + key
        elif ort == "panel":
            schritte = zert + (f"<li>{wo('ordner', tr('Panel → TS-Server → Dateien'))}"
                               + tr("<b>Beide Dateien hochladen,</b> in den obersten Ordner des TS-Servers. Du findest sie im Dateimanager des Bots.")
                               + f"</li><li>{wo('server', tr('Panel → TS-Server → Startup'))}"
                               + tr("<b>Query HTTPS einschalten</b> und <code>query.pem</code> und <code>query-key.pem</code> eintragen. Dann neu starten.")
                               + f"</li><li>{wo('mic', tr('Konsole des TS-Servers'))}"
                               + tr("<b>API-Key und interne Adresse holen.</b> Nimm die interne Adresse (meist 172.x.x.x), nicht die öffentliche.")
                               + "</li>")
        else:
            schritte = zert + (f"<li>{wo('server', tr('Auf dem TS-Server'))}"
                               + tr("<b>Dateien hinüberkopieren und https einschalten,</b> z. B. per SFTP, dann den Startbefehl ergänzen wie bei „Auf demselben Rechner“.")
                               + f"</li><li>{wo('schild', tr('Firewall des TS-Servers'))}"
                               + tr("<b>Port nur für den Bot öffnen.</b>") + "</li>") + key
        inhalt = (f"<form method=post action=/einrichtung>{versteckt(was='ort')}<div class=orte>{orte}</div></form>"
                  f"<form method=post action=/einrichtung class=anleitung>"
                  f"<div class=ak>{li('info')}{tr('So bereitest du den TS-Server vor')}<small>"
                  f"{tr('Jeder Schritt sagt, wo er hingehört. Nichts davon tippst du in die Konsole des Bots.')}</small></div>"
                  f"<ol class=schritte-ts>{schritte}</ol></form>")
        fuss = (f"<span class=dim>{tr('Der Bot prüft im nächsten Schritt, ob alles passt.')}</span>"
                f"<form method=post action=/einrichtung>{versteckt(was='weiter')}"
                f"<button class='btn primary'>{tr('Weiter')}{li('rechts')}</button></form>")
        return (tr("Wo läuft dein TS-Server?"),
                tr("Der Bot spricht über die Web Query mit ihm. Wähle, wo er läuft, dann siehst du nur deine Schritte."),
                inhalt, fuss)

    def ew_schritt3(self, sitzung):
        s, v = self.bot.s, self.bot.verbindung
        ort = self.einrichtung_ort()
        eingetragen = bool(str(s.get("api_key") or "").strip()) and bool(str(s.get("ts_adresse") or "").strip())
        offen = sitzung.get("einrichtung_fp")
        titel = tr("Mit dem TS-Server verbinden")
        zurueck = (f"<form method=post action=/einrichtung>{versteckt(was='zurueck')}"
                   f"<button class='btn leise'>{tr('Zurück')}</button></form>")
        if eingetragen and v["verbunden"]:
            inhalt = (f"<p class=ok-box>{li('haken')}<span>"
                      + tr("<b>Verbunden mit {adresse}</b>, verschlüsselt, Fingerabdruck gemerkt.", adresse=e(v["adresse"]))
                      + "</span></p>")
            if self.bot.eigene_ip and ort in ("panel", "extern"):
                inhalt += ("<div class=warn-box><p>"
                           + tr("<b>Noch auf die Allowlist setzen.</b> Sonst fragt der Bot höchstens einmal pro Sekunde. Diese "
                                "Zeile in <code>query_ip_allowlist.txt</code> des TS-Servers, dann neu starten:")
                           + f"</p><pre class=ew-code>{e(self.bot.eigene_ip)}</pre></div>")
            fuss = (zurueck + f"<form method=post action=/einrichtung>{versteckt(was='weiter')}"
                    f"<button class='btn primary'>{tr('Weiter')}{li('rechts')}</button></form>")
            return titel, tr("Der Bot ist verbunden."), inhalt, fuss
        if offen:
            inhalt = (f"<form method=post action=/einrichtung class=ew-pruef>{versteckt(was='fp_ok')}"
                      f"<b>{li('schild')}{tr('Der TS-Server zeigt diesen Fingerabdruck')}</b><code class=ew-fp>{e(offen['fp'])}</code>"
                      f"<p class=muted>{tr('Vergleiche ihn mit der Zeile „Fingerabdruck“ in der Konsole des TS-Servers oder mit <code>ts-zertifikat</code> im Bot. Erst wenn du bestätigst, schickt der Bot den API-Key.')}</p>"
                      f"<div class=ew-knoepfe><button class='btn primary'>{li('haken')}{tr('Stimmt, verbinden')}</button>"
                      f"<button class=btn name=was value=fp_nein formnovalidate>{tr('Stimmt nicht')}</button></div></form>")
            return (titel, tr("{ziel}: erst vergleichen, dann verbinden.", ziel=f"{e(offen['adresse'])}:{e(offen['port'])}"),
                    inhalt, zurueck)
        warten = ""
        if eingetragen and not offen:
            grund = " " + tr("Zuletzt: {grund}", grund=e(v["grund"])) if v.get("grund") else ""
            warten = (f"<p class=info-box data-neu-laden=3>"
                      f"{tr('Der Bot verbindet sich mit {adresse} …', adresse=e(s.get('ts_adresse')))}{grund}</p>")
        vorschlag = ORTE[ort][3]
        adresse = str(s.get("ts_adresse") or "") or vorschlag
        hilfe = {"docker": tr("Name des TS-Dienstes in der Compose-Datei."), "panel": tr("Die interne Adresse, nicht die öffentliche."),
                 "gleich": tr("127.0.0.1 heißt: dieser Rechner."), "extern": tr("IP oder Name des TS-Servers.")}[ort]
        hat_key = bool(str(s.get("api_key") or "").strip())
        key_attr = f" placeholder='{tr('schon eingetragen')}'" if hat_key else " required"
        inhalt = (f"<form method=post action=/einrichtung id=ew-form>{versteckt(was='pruefen')}<div class=felder>"
                  f"<label class=feld><span>{tr('Adresse')}</span><input type=text name=adresse maxlength=253 required value='{e(adresse)}' "
                  f"placeholder='{'172.18.0.5' if ort == 'panel' else 'ts.example.org'}'><small>{hilfe}</small></label>"
                  f"<label class=feld><span>{tr('Port der Web Query')}</span><input type=number name=port min=1 max=65535 required "
                  f"value='{e(s.get('webquery_port') or 10443)}'><small>{tr('Für https meist 10443.')}</small></label></div>"
                  f"<label class=feld><span>API-Key</span><input type=password name=api_key maxlength=300 autocomplete=off{key_attr}>"
                  f"<small>{tr('Geheim wie ein Passwort. Nicht in Chats oder auf Screenshots zeigen.')}</small></label></form>")
        inhalt = warten + inhalt
        fuss = zurueck + f"<button class='btn primary' form=ew-form>{tr('Verbindung prüfen')}</button>"
        text = (tr("Adresse und Port sind schon eingetragen, es fehlt nur der API-Key.") if ort == "docker" else
                tr("Der Bot prüft alles, bevor er etwas speichert."))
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
            kanal_opt = f"<option value=''>{tr('Bitte wählen')}</option>" + kanal_opt
        jetzt_min = minuten(a.get("minuten")) or 30
        min_opt = "".join(f"<option value={m}{' selected' if m == jetzt_min else ''}>{tr('{n} Minuten', n=m)}</option>"
                          for m in (15, 30, 60, 120))
        gruss = str(b.get("text") or "") or tr("Hallo {name}, schön, dass du da bist!")

        def schalt(name, an, label):
            return (f"<label class=schalter><input type=checkbox name={name}{' checked' if an else ''} aria-label='{label}'>"
                    f"<span class=spur></span></label>")

        def zeile(titel, hilfe, rechts="", unten=""):
            mehr = " mehr" if unten else ""
            return (f"<div class='reihe{mehr}'><div class=txt><b>{titel}</b><small>{hilfe}</small></div>"
                    + (f"<div class=ctrl>{rechts}</div>" if rechts else "") + (f"<div class=unter>{unten}</div>" if unten else "")
                    + "</div>")

        inhalt = (f"<form method=post action=/einrichtung id=ew-form class='panel flach'>{versteckt(was='funktionen')}<div class=reihen>"
                  + zeile(tr("Name im Chat"), tr("So heißt der Bot, wenn er schreibt."),
                          unten=f"<input type=text name=bot_name maxlength=30 value='{e(s.get('bot_name') or 'Hambot')}'>")
                  + zeile("AFK-Mover", tr("Wer lange still ist, kommt in den AFK-Channel und zurück, sobald er spricht."),
                          schalt("afk", a.get("aktiv", True), "AFK-Mover"),
                          f"<div class=felder><label class=feld><span>{tr('AFK-Channel')}</span><select class='dd voll' "
                          f"name=afk_channel>{kanal_opt}</select></label><label class=feld><span>{tr('Nach')}</span>"
                          f"<select class='dd voll' name=afk_minuten>{min_opt}</select></label></div>")
                  + zeile(tr("Begrüßung"), tr("Jeder, der kommt, bekommt eine private Nachricht."),
                          schalt("gruss", b.get("aktiv"), tr("Begrüßung")),
                          f"<input type=text name=gruss_text maxlength=1000 value='{e(gruss)}'>"
                          f"<small class=dim>{tr('{name} wird zum Namen der Person.')}</small>")
                  + zeile(tr("Eigene Räume"), tr("Eigener Raum per Knopf-Channel, leer wird er gelöscht."),
                          schalt("raeume", rm.get("aktiv"), tr("Eigene Räume")))
                  + zeile(tr("Ränge nach Online-Zeit"), tr("Hat einen eigenen Assistenten."), f"<span class=pill>{tr('später')}</span>")
                  + "</div></form>")
        fuss = (f"<form method=post action=/einrichtung>{versteckt(was='zurueck')}<button class='btn leise'>{tr('Zurück')}</button></form>"
                f"<button class='btn primary' form=ew-form>{tr('Speichern und weiter')}{li('rechts')}</button>")
        return (tr("Was soll der Bot machen?"), tr("Die wichtigsten Funktionen. Alles lässt sich später unter Bot → Funktionen ändern."),
                inhalt, fuss)

    def ew_schritt5(self, sitzung):
        s, v = self.bot.s, self.bot.verbindung
        an = [tr(t) for k, t in (("afk", "AFK-Mover"), ("begruessung", merken("Begrüßung")), ("raeume", merken("Eigene Räume")))
              if s[k].get("aktiv")]
        adresse = f"{'https' if self.https else 'http'}://{self.headers.get('Host', '')}"
        inhalt = (f"<ul class=check><li>{li('haken')}{tr('Eigenes Passwort festgelegt')}</li>"
                  f"<li>{li('haken')}{tr('Verbunden mit {adresse}, Fingerabdruck gemerkt', adresse=e(v.get('adresse') or s.get('ts_adresse') or ''))}</li>"
                  f"<li>{li('haken')}{tr('An: {liste}', liste=', '.join(an)) if an else tr('Noch keine Funktion an')}</li>"
                  f"<li class=offen>{li('info')}{tr('Tipp: <b>{adresse}</b> als Lesezeichen speichern', adresse=e(adresse))}</li></ul>"
                  f"<div class=weiter-k><a href=/raenge>{li('rang')}<b>{tr('Ränge einrichten')}</b><small>{tr('Abzeichen nach Online-Zeit')}</small></a>"
                  f"<a href='/channels?ansicht=rechte'>{li('mic')}<b>{tr('Channel-Rechte')}</b><small>{tr('Wer darf wo rein und reden')}</small></a>"
                  f"<a href=/konten>{li('leute')}<b>{tr('Freunde einladen')}</b><small>{tr('Konten fürs Dashboard')}</small></a></div>")
        fuss = (f"<form method=post action=/einrichtung>{versteckt(was='ende')}"
                f"<button class='btn primary'>{tr('Zum Dashboard')}{li('rechts')}</button></form>")
        return tr("Fertig, der Bot läuft"), tr("Alles Wichtige ist eingerichtet. Das kannst du als Nächstes machen."), inhalt, fuss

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
                ereignis(tr("Webseite ({name}): Zertifikat für die Web Query erzeugt.", name=self.konto["name"]))
                return tr("Zertifikat erzeugt.")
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
                return tr("Verbunden. Jetzt die Funktionen.")
            if was == "pruefen":
                adresse = form.get("adresse", "").strip()[:253]
                if adresse.count(":") == 1:
                    adresse = adresse.split(":")[0]
                port = form.get("port", "").strip()
                if not port.isdigit() or not 0 < int(port) < 65536:
                    return tr("Der Port ist eine Zahl von 1 bis 65535, für https meist 10443.")
                key = form.get("api_key", "").strip()[:300]
                if not key and not str(s.get("api_key") or "").strip():
                    return tr("Bitte den API-Key eintragen.")
                ip, grund = adresse_pruefen(adresse, True)
                if grund:
                    return grund
                try:
                    fp = server_fingerabdruck(ip, int(port))
                except (OSError, ValueError) as err:
                    if "WRONG_VERSION_NUMBER" in str(err).upper():
                        return tr("Unter {ziel} spricht der TS-Server kein https. Ist die Web Query mit https an (Schritt 2)?",
                                  ziel=f"{ip}:{port}")
                    return tr("Port {port} antwortet nicht. Läuft der TS-Server und ist die Web Query an (Schritt 2)?", port=port)
                # Der Key bleibt nur im Speicher dieser Sitzung, bis der Fingerabdruck bestätigt ist.
                daten["einrichtung_fp"] = {"adresse": adresse, "port": port, "key": key, "fp": fp, "bis": time.time() + 600}
                return ""
            if was == "fp_nein":
                daten.pop("einrichtung_fp", None)
                return tr("Gut, dass du verglichen hast. Der Bot hat den API-Key nicht geschickt. Prüfe die Adresse, "
                          "vielleicht antwortet ein anderer Server.")
            if was == "fp_ok":
                offen = daten.pop("einrichtung_fp", None)
                if not offen or offen["bis"] < time.time():
                    return tr("Das hat zu lange gedauert. Bitte nochmal prüfen.")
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
                ereignis(tr("Webseite ({name}): Einrichtung, Funktionen gespeichert.", name=self.konto["name"]))
                return tr("Gespeichert.")
        if schritt == 5 and was == "ende":
            setzen("")
            return tr("Eingerichtet. Viel Spaß!")
        return ""
