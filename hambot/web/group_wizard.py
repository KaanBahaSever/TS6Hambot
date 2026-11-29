"""
Seite Gruppen: Assistent, der alle Servergruppen einmal durchgeht. Pro Gruppe: die Rechte von Guest ergänzen, die ihr
fehlen (TeamSpeak nimmt Guest weg, sobald jemand eine andere Servergruppe hat), und freiwillig ein Icon. Danach baut
jede Gruppe auf Guest auf. Ränge, Trenner und Guest selbst lässt er aus.
"""

from ..permissions import guest_missing
from ..helpers import icon_value
from ..ts_icons import save_icons
from .layout import e, icon, ts_icon, hidden
from ..i18n import tr


class GroupsWizard:
    """Gruppen-Assistent. Teil der Klasse Webseite (web/server.py). Zustand in bot.gruppen_assistent (nur im Speicher)."""

    def wizard_groups(self):
        """Die Gruppen, die der Assistent durchgeht: Servergruppen ohne Guest, Ränge und Trenner, in TS-Reihenfolge."""
        return [g for g in self.bot.permissions["groups"]
                if g["kind"] == "Server" and not g["protected"] and not g["default"]]

    def change_groups_wizard(self, raw):
        """Knöpfe des Assistenten. Gibt die Meldung zurück."""
        def field(name):
            return (raw.get(name) or [""])[0].strip()

        op = field("op")
        condition = self.bot.groups_wizard
        if op == "wizard_start":
            if self.bot.read_job:
                return tr("The bot is already reading the permissions. Please wait a moment.")
            # Immer frisch laden, damit der Assistent sieht, was im TeamSpeak wirklich eingestellt ist.
            text = self.read_groups_permissions()
            if self.bot.read_job:
                self.bot.groups_wizard = {"items": None, "i": 0, "result": {}}
            return text
        if condition is None:
            return tr("The wizard is already finished.")
        if op == "wizard_cancel" or op == "wizard_done":
            self.bot.groups_wizard = None
            return "" if op == "wizard_done" else tr("Wizard closed. What was already applied stays.")
        if condition["items"] is None or not self.bot.permissions:
            return tr("Please wait until the permissions are loaded.")
        all_items = {g["key"]: g for g in self.bot.permissions["groups"]}
        _, _, guest, _ = self.permissions_parts()
        if op == "wizard_back":
            condition["i"] = max(0, condition["i"] - 1)
            return ""
        if condition["i"] >= len(condition["items"]):
            return ""
        g = all_items.get(condition["items"][condition["i"]])
        result = condition["result"].setdefault(condition["items"][condition["i"]], {})
        text = ""
        if g is not None and op == "wizard_next" and guest is not None and "guest" in raw:
            missing = guest_missing(guest, g)
            if missing:
                self.bot.queue_permissions([(g, p, int(guest["permissions"][p].get("permvalue") or 0)) for p in missing],
                                          g["name"])
                result["guest"] = len(missing)
                text = tr("“{name}”: {count} permissions of Guest added, the bot transfers them in the background.", name=g['name'], count=len(missing))
        elif op == "wizard_next" or op == "wizard_skip":
            result.setdefault("guest", 0 if g is None or guest is None or not guest_missing(guest, g) else None)
        condition["i"] += 1
        return text

    def groups_icon_upload(self, key, files):
        """
        Icon für eine Gruppe aus dem Assistenten (Formular an /icons). Ist es das Icon, das die Gruppe im TeamSpeak schon
        hat, zeigt das Dashboard es ab jetzt. Sonst bekommt die Gruppe es auch im TeamSpeak (i_icon_id).
        """
        if not self.bot.permissions or self.bot.groups_wizard is None:
            return tr("The wizard is no longer open.")
        g = next((x for x in self.bot.permissions["groups"] if x["key"] == key and x["kind"] == "Server"), None)
        if g is None or g["protected"]:
            return tr("I don't know this group.")
        new, broken = save_icons(files[:1])
        if not new:
            return tr("Not an image or too large: {broken}.", broken=', '.join(broken)) if broken else tr("No file selected.")
        _, icon_id = new[0]
        result = self.bot.groups_wizard["result"].setdefault(key, {})
        now = str(g.get("iconid") or "0")
        if now.lstrip("-").isdigit() and int(now) & 0xFFFFFFFF == icon_id:
            result["icon"] = "detected"
            return tr("Fits: this is the icon of “{name}” in TeamSpeak. The dashboard shows it from now on.", name=g['name'])
        value = icon_value(icon_id)
        self.bot.queue_permissions([(g, "i_icon_id", value)], g["name"])
        g["iconid"] = str(value)
        for record in (self.bot.groups_state or {}).get("items") or []:
            if record.get("sgid") == g["id"]:
                record["iconid"] = str(value)   # gleich anzeigen, nicht erst nach der nächsten Runde
        result["icon"] = "new"
        return (tr("“{name}” gets this icon, also in TeamSpeak. It only shows there if exactly this file is also "
                   "uploaded in the TS program.", name=g['name']))

    def groups_wizard_page(self, notices):
        condition = self.bot.groups_wizard
        if condition["items"] is None and self.bot.permissions and not self.bot.read_job:
            condition["items"] = [g["key"] for g in self.wizard_groups()]
        head = f"<div class=ph><h2>{tr('Set up groups')}</h2></div>"
        cancel = (f"<form method=post action=/groups>{hidden(op='wizard_cancel')}"
                     f"<button class='btn small'>{tr('Cancel')}</button></form>")
        if condition["items"] is None:
            return (f"<section class='panel once wizard' id=permissions>{head}{notices}<p class=hint>"
                    f"{tr('The bot first reads the permissions of all groups from the TS server, one request per second. Then it starts with the first group.')}"
                    f"</p><div class=footer>{cancel}</div></section>")
        items = condition["items"]
        all_items = {g["key"]: g for g in self.bot.permissions["groups"]}
        _, _, guest, _ = self.permissions_parts()
        if condition["i"] >= len(items):
            return f"<section class='panel once wizard' id=permissions>{head}{notices}{self.wizard_summary(all_items)}</section>"
        g = all_items.get(items[condition["i"]])
        if g is None:   # inzwischen gelöscht
            condition["i"] += 1
            return self.groups_wizard_page(notices)
        dots = "".join(f"<li{' class=on aria-current=step' if n == condition['i'] else ''}><span>{n + 1}</span>"
                         f"{e(all_items[k]['name']) if k in all_items else ''}</li>" for n, k in enumerate(items))

        # Rechte von Guest
        missing = guest_missing(guest, g) if guest else []
        if missing:
            n = len(missing)
            toggle_switch = (tr("Add the missing permission of {name}", name=e(guest['name'])) if n == 1 else
                        tr("Add the {n} missing permissions of {name}", n=n, name=e(guest['name'])))
            sentence = (tr("“{name}” lacks 1 permission that {guest} has.", name=e(g["name"]), guest=e(guest["name"])) if n == 1 else
                    tr("“{name}” lacks {n} permissions that {guest} has.", name=e(g["name"]), n=n, guest=e(guest["name"])))
            permissions = (f"<p>{sentence} " + tr("Whoever joins this group loses {guest} (TeamSpeak does that) and with it "
                                         "these permissions, e.g. seeing others or entering channels.", guest=e(guest["name"]))
                      + f"</p><label class=toggle_switch><input type=checkbox name=guest form=wizard checked>"
                      f"<span class=track></span><span>{toggle_switch}</span></label><details><summary>{tr('Which ones?')}</summary>"
                      f"<div class=chips>"
                      + "".join(f"<span class='chip plain'>{e(p)}</span>" for p in missing) + "</div></details>")
        else:
            permissions = f"<p><span class='tag good'>✓</span> {tr('Has all permissions of {name}.', name=e(guest['name'] if guest else 'Guest'))}</p>"

        # Icon, freiwillig
        now = str(g.get("iconid") or "0")
        is_known = ts_icon(now)
        if is_known:
            snapshot = f"<p>{icon(is_known)} {tr('The dashboard already shows the icon from TeamSpeak.')}</p>"
        elif now.lstrip("-").isdigit() and int(now):
            snapshot = f"<p>{tr('It has an icon in TeamSpeak. Upload the same file here and the page shows it too.')}</p>"
        else:
            snapshot = f"<p>{tr('No icon yet. Upload it in the TS program first, then the same file here.')}</p>"
        upload = (f"<form method=post action=/icons enctype=multipart/form-data class=row>"
                     f"<input type=hidden name=target value='{g['key']}'>"
                     f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' required "
                     f"aria-label='{tr('Icon file for {name}', name=e(g['name']))}'><button class='btn small'>{tr('Upload')}</button></form>")

        back = ("" if condition["i"] == 0 else
                   f"<button class=btn form=wizard name=op value=wizard_back formnovalidate>{tr('Back')}</button>")
        return (f"<section class='panel once wizard' id=permissions>{head}{notices}{self.transfer_band()}"
                f"<ol class=steps>{dots}</ol>"
                f"<div class=role-head>{icon(self.group_icon(g))}<div><h3>{e(g['name'])}</h3><small class=muted>"
                f"{tr('Group {n} of {max}', n=condition['i'] + 1, max=len(items))}</small></div></div>"
                # Die Knöpfe gehören über form=assistent zum Formular oben, das Icon hat sein eigenes zum Hochladen.
                f"<form method=post action=/groups id=wizard><button class=default name=op value=wizard_next "
                f"tabindex=-1 aria-hidden=true></button></form>"
                f"<fieldset class=area><legend>{tr('Permissions of Guest')}</legend>{permissions}</fieldset>"
                f"<fieldset class=area><legend>{tr('Icon (optional)')}</legend>{snapshot}{upload}</fieldset>"
                f"<div class=footer><button class='btn small' form=wizard name=op value=wizard_cancel "
                f"formnovalidate>{tr('Cancel')}</button>{back}<button class=btn form=wizard name=op "
                f"value=wizard_skip>{tr('Skip')}</button><button class='btn primary' form=wizard "
                f"name=op value=wizard_next>{tr('Next')}</button></div></section>")

    def wizard_summary(self, everyone):
        lines = []
        for key in self.bot.groups_wizard["items"]:
            g = everyone.get(key)
            if g is None:
                continue
            r = self.bot.groups_wizard["result"].get(key, {})
            guest = ((tr("1 permission of Guest added") if r["guest"] == 1 else tr("{n} permissions of Guest added", n=r["guest"])) if r.get("guest") else
                     tr("already had all permissions of Guest") if r.get("guest") == 0 else tr("skipped"))
            image = {"detected": tr("Icon recognized"), "new": tr("new icon")}.get(r.get("icon"), "")
            lines.append(f"<tr><td class=emb>{icon(self.group_icon(g))}</td><td><b>{e(g['name'])}</b></td>"
                          f"<td>{guest}</td><td>{image}</td></tr>")
        return (f"<p class=hint>{tr('Done. This is how it looks now. What the bot is still transferring is shown in the yellow bar at the top, the result afterwards under Activity.')}</p>"
                f"{self.transfer_band()}"
                f"<table class='table ranks'><tbody>{''.join(lines)}</tbody></table>"
                f"<form method=post action=/groups>{hidden(op='wizard_done')}<div class=footer>"
                f"<button class='btn primary'>{tr('Done')}</button></div></form>")
