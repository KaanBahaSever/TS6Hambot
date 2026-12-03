"""
Editing a game server in the side drawer (click dummy v7). Creating stays the wizard in the middle (several steps).
Saved like the wizard with op=save to /game-servers (change_game_servers).
"""

from ..common import minutes
from .layout import e, li
from .widgets import chips, dd, entry, toggle_switch, tray, stepper, nested
from ..i18n import mark, tr

GAME_TEXTS = [("steam", mark("Steam game")), ("minecraft", "Minecraft"), ("other", mark("Other game"))]
CONTROL_TEXTS = [("panel", "Panel"), ("script", mark("Own script")), ("status", mark("Status only"))]
CH_TEXTS = [("status", "Status", mark("Shows in its name whether it is running.")), ("start", mark("Start"), ""),
            ("restart", mark("Restart"), ""), ("stop", mark("Stop"), "")]


class GamesDrawer:
    """Part of the Website class (web/server.py)."""

    def game_drawer(self, i, record, d, opened):
        """record: one server from games_data(d)["server"] (with channels, parent and groups)."""
        data = self.games_data(d)
        channels = {cid: path for cid, path in data["channels"]}
        name = record["name"]

        def channel(short):
            cid = record["ch"].get(short) or "0"
            options = ([(cid, tr("Keep: {name}", name=channels.get(cid, cid)))] if cid not in ("", "0") else []) + \
                       [("new", tr("Create new")), ("0", tr("None"))]
            return dd(f"{short}_channel_id", options, cid if cid not in ("", "0") else "0", f"Channel {short}", "s")

        panels = [(p["id"], p["name"]) for p in data["panels"]] or [("", tr("No panel connected"))]
        all_items = record["start_all"]
        content = (
            "<div class=entries>"
            + nested(tr("Name"), tr("That's its name in TeamSpeak and here."),
                    f"<input type=text name=name maxlength=24 value='{e(name)}'>")
            + entry(tr("Game"), "", dd("game", [(k, tr(t)) for k, t in GAME_TEXTS], record["game"], tr("Game")))
            + nested(tr("Address with query port"), tr("For the player count, e.g. 203.0.113.10:2457. With Steam "
                                                     "usually the game port plus 1."),
                    f"<input type=text name=address maxlength=100 value='{e(record['address'])}' placeholder='IP:Port'>")
            + entry(tr("Control"), tr("Who starts and stops it."),
                    dd("control", [(k, tr(t)) for k, t in CONTROL_TEXTS], record["control"], tr("Control")).replace("<select ", "<select data-controls ", 1))
            + f"<div data-at=panel>"
            + entry(tr("Panel"), "", dd("panel", panels, record["panel"], tr("Panel")))
            + nested(tr("Server ID in the panel"), tr("From the address bar in the panel: …/server/1a2b3c4d"),
                    f"<input type=text name=panel_server_id maxlength=40 value='{e(record['panel_server_id'])}'>")
            + "</div><div data-at=script>"
            + nested(tr("Script address"), tr("Starts with https://."),
                    f"<input type=text name=script_url maxlength=200 value='{e(record['script_url'])}' placeholder='https://…'>")
            + nested(tr("Key"), tr("Leave empty to keep it (only with the same address).") if record["script_key"] else
                    tr("You make it up, your script checks it."),
                    f"<input type=password name=script_key maxlength=200 autocomplete=off"
                    f"{' placeholder=' + chr(39) + tr('saved') + chr(39) if record['script_key'] else ''}>")
            + f"</div><div class=rows-head>{tr('Channels in TeamSpeak')}</div>"
            + "".join(("<div>" if short == "status" else "<div data-at='panel script'>")
                      + entry(tr(text), tr(note) if note else "", channel(short)) + "</div>" for short, text, note in CH_TEXTS)
            + f"<div data-at='panel script'>"
            + entry(tr("Everyone may start via TeamSpeak"), tr("Otherwise only the groups below."),
                    toggle_switch("start_all", all_items, tr("Everyone may start"), "1"))
            + nested(tr("Or only these groups"), "", chips("allowed_groups", [(g, g) for g in data["groups"]], record["groups"]))
            + entry(tr("Pause between two starts"), tr("Minutes, against double clicks."),
                    stepper("lock_minutes", minutes(record["pause"]), tr("Pause in minutes")))
            + "</div>"
            + entry(tr("Search the internal network"), tr("If the address doesn't answer. Only on your own network: on "
                                                          "shared hosts it can find servers of other customers."),
                    toggle_switch("scan_lan", record.get("scan_lan"), tr("Search the internal network"), "1"))
            + "<input type=hidden name=scan_lan_shown value=1></div>")
        fields = {"op": "save", "old": name, "parent": record["parent"], "drawer": f"sl-s{i}"}
        return tray(f"sl-s{i}", li("server"), name, content, opened, action="/game-servers", fields=fields,
                         close_link="/game-servers")
