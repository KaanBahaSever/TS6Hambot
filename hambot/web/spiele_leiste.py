"""
Spieleserver bearbeiten in der Seitenleiste (Klickdummy v7). Anlegen bleibt der Assistent in der Mitte (mehrere
Schritte). Gespeichert wird wie beim Assistenten mit was=speichern an /spieleserver (spieleserver_aendern).
"""

from ..grundlagen import minuten
from .aussehen import e, li
from .teile import chips, dd, reihe, schalter, schublade, stepper, unter
from ..sprache import merken, tr

SPIEL_TEXTE = [("steam", merken("Steam-Spiel")), ("minecraft", "Minecraft"), ("anderes", merken("Anderes Spiel"))]
STEUER_TEXTE = [("panel", "Panel"), ("skript", merken("Eigenes Skript")), ("status", merken("Nur Status"))]
CH_TEXTE = [("status", "Status", merken("Zeigt im Namen, ob er läuft.")), ("start", merken("Starten"), ""),
            ("neustart", merken("Neustart"), ""), ("stopp", merken("Stoppen"), "")]


class SpieleLeiste:
    """Teil der Klasse Webseite (web/server.py)."""

    def spiel_leiste(self, i, eintrag, d, offen):
        """eintrag: ein Server aus spiele_daten(d)["server"] (mit Channels, Eltern und Gruppen)."""
        daten = self.spiele_daten(d)
        channels = {cid: pfad for cid, pfad in daten["channels"]}
        name = eintrag["name"]

        def kanal(kurz):
            cid = eintrag["ch"].get(kurz) or "0"
            optionen = ([(cid, tr("Behalten: {name}", name=channels.get(cid, cid)))] if cid not in ("", "0") else []) + \
                       [("neu", tr("Neu anlegen")), ("0", tr("Keiner"))]
            return dd(f"{kurz}_channel_id", optionen, cid if cid not in ("", "0") else "0", f"Channel {kurz}", "s")

        panels = [(p["id"], p["name"]) for p in daten["panels"]] or [("", tr("Kein Panel verbunden"))]
        alle = eintrag["start_alle"]
        inhalt = (
            "<div class=reihen>"
            + unter(tr("Name"), tr("So heißt er im TeamSpeak und hier."),
                    f"<input type=text name=name maxlength=24 value='{e(name)}'>")
            + reihe(tr("Spiel"), "", dd("spiel", [(k, tr(t)) for k, t in SPIEL_TEXTE], eintrag["spiel"], tr("Spiel")))
            + unter(tr("Adresse mit Query-Port"), tr("Für die Spielerzahl, z. B. 203.0.113.10:2457. Bei Steam meist Spiel-Port plus 1."),
                    f"<input type=text name=adresse maxlength=100 value='{e(eintrag['adresse'])}' placeholder='IP:Port'>")
            + reihe(tr("Steuerung"), tr("Wer startet und stoppt ihn."),
                    dd("steuerung", [(k, tr(t)) for k, t in STEUER_TEXTE], eintrag["steuerung"], tr("Steuerung")).replace("<select ", "<select data-steuert ", 1))
            + f"<div data-bei=panel>"
            + reihe(tr("Panel"), "", dd("panel", panels, eintrag["panel"], tr("Panel")))
            + unter(tr("Server-ID im Panel"), tr("Aus der Adresszeile im Panel: …/server/1a2b3c4d"),
                    f"<input type=text name=panel_server_id maxlength=40 value='{e(eintrag['panel_server_id'])}'>")
            + "</div><div data-bei=skript>"
            + unter(tr("Adresse des Skripts"), tr("Fängt mit https:// an."),
                    f"<input type=text name=skript_url maxlength=200 value='{e(eintrag['skript_url'])}' placeholder='https://…'>")
            + unter(tr("Schlüssel"), tr("Leer lassen, dann bleibt er (nur bei derselben Adresse).") if eintrag["skript_key"] else
                    tr("Denkst du dir aus, dein Skript prüft ihn."),
                    f"<input type=password name=skript_key maxlength=200 autocomplete=off"
                    f"{' placeholder=' + chr(39) + tr('gespeichert') + chr(39) if eintrag['skript_key'] else ''}>")
            + f"</div><div class=reihen-kopf>{tr('Channels im TeamSpeak')}</div>"
            + "".join(("<div>" if kurz == "status" else "<div data-bei='panel skript'>")
                      + reihe(tr(text), tr(hilfe) if hilfe else "", kanal(kurz)) + "</div>" for kurz, text, hilfe in CH_TEXTE)
            + f"<div data-bei='panel skript'>"
            + reihe(tr("Jeder darf per TeamSpeak starten"), tr("Sonst nur die Gruppen darunter."),
                    schalter("start_alle", alle, tr("Jeder darf starten"), "1"))
            + unter(tr("Oder nur diese Gruppen"), "", chips("erlaubte_gruppen", [(g, g) for g in daten["gruppen"]], eintrag["gruppen"]))
            + reihe(tr("Pause zwischen zwei Starts"), tr("Minuten, gegen Doppelklicks."),
                    stepper("sperre_minuten", minuten(eintrag["pause"]), tr("Pause in Minuten")))
            + "</div></div>")
        felder = {"was": "speichern", "alt": name, "eltern": eintrag["eltern"], "leiste": f"sl-s{i}"}
        return schublade(f"sl-s{i}", li("server"), name, inhalt, offen, aktion="/spieleserver", felder=felder,
                         zu_link="/spieleserver")
