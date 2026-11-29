"""
Spieleserver bearbeiten in der Seitenleiste (Klickdummy v7). Anlegen bleibt der Assistent in der Mitte (mehrere
Schritte). Gespeichert wird wie beim Assistenten mit was=speichern an /spieleserver (spieleserver_aendern).
"""

from ..grundlagen import minuten
from .aussehen import e, li
from .teile import chips, dd, reihe, schalter, schublade, stepper, unter
from ..sprache import merken, tr

SPIEL_TEXTE = [("steam", merken("Steam game")), ("minecraft", "Minecraft"), ("anderes", merken("Other game"))]
STEUER_TEXTE = [("panel", "Panel"), ("skript", merken("Own script")), ("status", merken("Status only"))]
CH_TEXTE = [("status", "Status", merken("Shows in its name whether it is running.")), ("start", merken("Start"), ""),
            ("neustart", merken("Restart"), ""), ("stopp", merken("Stop"), "")]


class SpieleLeiste:
    """Teil der Klasse Webseite (web/server.py)."""

    def spiel_leiste(self, i, eintrag, d, offen):
        """eintrag: ein Server aus spiele_daten(d)["server"] (mit Channels, Eltern und Gruppen)."""
        daten = self.spiele_daten(d)
        channels = {cid: pfad for cid, pfad in daten["channels"]}
        name = eintrag["name"]

        def kanal(kurz):
            cid = eintrag["ch"].get(kurz) or "0"
            optionen = ([(cid, tr("Keep: {name}", name=channels.get(cid, cid)))] if cid not in ("", "0") else []) + \
                       [("neu", tr("Create new")), ("0", tr("None"))]
            return dd(f"{kurz}_channel_id", optionen, cid if cid not in ("", "0") else "0", f"Channel {kurz}", "s")

        panels = [(p["id"], p["name"]) for p in daten["panels"]] or [("", tr("No panel connected"))]
        alle = eintrag["start_alle"]
        inhalt = (
            "<div class=reihen>"
            + unter(tr("Name"), tr("That's its name in TeamSpeak and here."),
                    f"<input type=text name=name maxlength=24 value='{e(name)}'>")
            + reihe(tr("Game"), "", dd("spiel", [(k, tr(t)) for k, t in SPIEL_TEXTE], eintrag["spiel"], tr("Game")))
            + unter(tr("Address with query port"), tr("For the player count, e.g. 203.0.113.10:2457. With Steam "
                                                     "usually the game port plus 1."),
                    f"<input type=text name=adresse maxlength=100 value='{e(eintrag['adresse'])}' placeholder='IP:Port'>")
            + reihe(tr("Control"), tr("Who starts and stops it."),
                    dd("steuerung", [(k, tr(t)) for k, t in STEUER_TEXTE], eintrag["steuerung"], tr("Control")).replace("<select ", "<select data-steuert ", 1))
            + f"<div data-bei=panel>"
            + reihe(tr("Panel"), "", dd("panel", panels, eintrag["panel"], tr("Panel")))
            + unter(tr("Server ID in the panel"), tr("From the address bar in the panel: …/server/1a2b3c4d"),
                    f"<input type=text name=panel_server_id maxlength=40 value='{e(eintrag['panel_server_id'])}'>")
            + "</div><div data-bei=skript>"
            + unter(tr("Script address"), tr("Starts with https://."),
                    f"<input type=text name=skript_url maxlength=200 value='{e(eintrag['skript_url'])}' placeholder='https://…'>")
            + unter(tr("Key"), tr("Leave empty to keep it (only with the same address).") if eintrag["skript_key"] else
                    tr("You make it up, your script checks it."),
                    f"<input type=password name=skript_key maxlength=200 autocomplete=off"
                    f"{' placeholder=' + chr(39) + tr('saved') + chr(39) if eintrag['skript_key'] else ''}>")
            + f"</div><div class=reihen-kopf>{tr('Channels in TeamSpeak')}</div>"
            + "".join(("<div>" if kurz == "status" else "<div data-bei='panel skript'>")
                      + reihe(tr(text), tr(hilfe) if hilfe else "", kanal(kurz)) + "</div>" for kurz, text, hilfe in CH_TEXTE)
            + f"<div data-bei='panel skript'>"
            + reihe(tr("Everyone may start via TeamSpeak"), tr("Otherwise only the groups below."),
                    schalter("start_alle", alle, tr("Everyone may start"), "1"))
            + unter(tr("Or only these groups"), "", chips("erlaubte_gruppen", [(g, g) for g in daten["gruppen"]], eintrag["gruppen"]))
            + reihe(tr("Pause between two starts"), tr("Minutes, against double clicks."),
                    stepper("sperre_minuten", minuten(eintrag["pause"]), tr("Pause in minutes")))
            + "</div></div>")
        felder = {"was": "speichern", "alt": name, "eltern": eintrag["eltern"], "leiste": f"sl-s{i}"}
        return schublade(f"sl-s{i}", li("server"), name, inhalt, offen, aktion="/spieleserver", felder=felder,
                         zu_link="/spieleserver")
