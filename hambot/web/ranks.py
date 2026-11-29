"""
Bot → Ränge: Übersicht der Ränge und der Assistent, der sie einrichtet (Ränge festlegen, Icons hochladen und
prüfen, Icons zuordnen, erstellen). Der Bot kann über die Web Query keine Dateien vom TS-Server holen oder dorthin
laden. Deshalb lädt man die Abzeichen zweimal hoch: im TS-Programm und hier. Der Bot vergleicht die Prüfsummen.
"""

import re
import threading

from ..common import DEFAULT_SETTINGS, event, minutes, save_settings
from ..icons import ICONS
from ..query import QueryError
from ..ts_icons import clean_up, icon_ids
from .layout import loading_card, e, icon, li, hidden
from ..i18n import mark, tr, tr_bot

MAX = 12   # Ränge insgesamt
# Schritte des Assistenten je Art: alles neu einrichten, einen Rang dazu, das Icon eines Rangs ändern
STEPS = {
    "everyone": [("ranks", mark("Ranks")), ("icons", "Icons"), ("map", mark("Assign")), ("create", mark("Create"))],
    "new": [("ranks", mark("Rank")), ("icons", "Icon"), ("create", mark("Create"))],
    "icon": [("icons", "Icon"), ("create", mark("Apply"))],
}


class RanksPages:
    """Ränge: Übersicht und Assistent. Teil der Klasse Webseite (web/server.py)."""

    # --- Hilfen ---

    def rank_groups_in_ts(self):
        """sgid -> Anzahl Mitglieder, für alle Servergruppen, die es im TeamSpeak gerade gibt."""
        snapshot = self.bot.groups_state or {}
        return {g.get("sgid"): len([m for m in snapshot.get("members", {}).get(g.get("sgid"), []) if m.get("cldbid")])
                for g in snapshot.get("items") or []}

    def check_icons(self):
        """Liest neu, welche Icons es im TeamSpeak gibt (bot.ts_icon_ids). Gibt None oder den Fehler als Text zurück."""
        q = self.bot.q
        if q is None:
            return tr("Not connected to the TS server.")
        try:
            ids, self.bot.ts_icons_all = icon_ids(q)
            self.bot.ts_icon_ids = set(ids)
        except QueryError as err:
            return tr("Could not read the icons in TeamSpeak: {error}", error=err)
        except (OSError, ValueError) as err:
            return tr("TS server not reachable: {error}", error=err)
        return None

    def in_ts(self, icon_id):
        return self.bot.ts_icon_ids is not None and int(icon_id) in self.bot.ts_icon_ids

    def checkable(self):
        """Ob der Bot sicher sagen kann, dass ein Icon fehlt (nur mit der Dateiliste, siehe ts_icons.icon_ids)."""
        return self.bot.ts_icons_all

    def clean_up_draft(self):
        """Hochgeladene Icons, die weder im TeamSpeak liegen noch ein Rang benutzt, wieder wegräumen."""
        if self.bot.ts_icon_ids is None:
            return
        used = {int(st["icon_id"]) for st in self.bot.s["ranks"].get("levels") or [] if st.get("icon_id")}
        clean_up(self.bot.ts_icon_ids | used)

    # --- Seite ---

    def ranks_area(self, d, parts):
        """
        Bot → Ränge: links die Leiter (kleine Karten, Klick öffnet rechts die Seitenleiste), rechts die Optionen. Alles in
        einem Formular mit Speichern-Leiste (teil=raenge, wie bisher). Neue Ränge und Abzeichen gehen weiter über den
        Assistenten, der die Gruppen im TeamSpeak anlegt.
        """
        rg = self.bot.s["ranks"]
        if rg.get("draft"):
            return self.rank_wizard_page(rg["draft"])
        band = ""
        if self.bot.rank_job:
            band = loading_card(tr("The bot is setting up the rank groups"), self.bot.rank_job.get("snapshot", ""),
                              tr("One request per second so the TS server doesn't slow down. You can leave the page."),
                              lines=3)
        levels = rg.get("levels") or []
        if not any(st.get("sgid") for st in levels):
            return (f"{band}<section class='panel empty-card'><span class=empty-sym>{li('rank')}</span><div><h2>"
                    f"{tr('No ranks yet')}</h2><p>"
                    f"{tr('Ranks by online time, with badges. The wizard goes through everything with you, easiest with the suggestion (9 levels).')}"
                    f"</p></div><div class=buttons><form method=post action=/settings>{hidden(part='rank_start', mode='everyone')}"
                    f"<button class='btn primary'>{tr('Set up ranks')}</button></form></div></section>")
        return band + self.rank_page(levels, parts)

    def rank_page(self, levels, parts):
        rg = self.bot.s["ranks"]
        in_ts = self.rank_groups_in_ts()
        crowd = [in_ts.get(str(st.get("sgid") or ""), 0) for st in levels]
        most = max(crowd + [1])
        lacking = [st for st in levels if str(st.get("sgid") or "") not in in_ts]
        lines = []
        for i, st in enumerate(levels):
            sgid = str(st.get("sgid") or "")
            present = sgid in in_ts
            hours = minutes(st.get("hours"))
            n = crowd[i]
            who = tr("1 person") if n == 1 else tr("{n} people", n=n)
            image = icon(self.bot.rank_image(i)) or f"<span class=abz-empty title='{tr('No badge yet')}'>{li('rank')}</span>"
            condition = (f"<span class='dot good'></span>{tr('in TeamSpeak')}" if present else
                       f"<span class='dot warn'></span>{tr('missing in TeamSpeak')}")
            start_from = f"{hours:,.0f}".replace(",", ".") if hours.is_integer() else f"{hours:g}".replace(".", ",")
            lines.append(
                f"<li class=gap><button type=submit form=rank-new class=zone aria-label='{tr('Insert a new rank')}'>"
                f"<span class=divider></span><span class=plus>{li('plus')}</span></button></li>"
                f"<li class='kkarte clickable rank' data-rank={i} data-crowd='{e(who)}' tabindex=0 role=button "
                f"aria-label='{tr('Edit {name}', name=e(st.get('name', '')))}'><span class=emb>{image}</span>"
                f"<div class=nm><b data-shows=level_name>{e(st.get('name', ''))}</b><small>{condition}</small></div>"
                f"<span class=h>{tr('from {n} h', n='<span data-zeigt=stufe_stunden>' + start_from + '</span>')}</span>"
                f"<span class=rleute><span class=lbar><i class=bw-{round(n * 100 / most)}></i></span><span>{who}</span></span>"
                f"<span class='ibtn without' aria-hidden=true>{li('dots')}</span>"
                f"<input class=still type=text name=level_name value='{e(st.get('name', ''))}' tabindex=-1 aria-hidden=true>"
                f"<input class=still type=text name=level_hours value='{hours:g}' tabindex=-1 aria-hidden=true>"
                f"<input type=hidden name=level_sgid value='{e(sgid)}'><input type=hidden name=level_nr value={i}></li>")
        summe = sum(crowd)
        voll = len(levels) >= MAX
        ladder = (f"<section class='panel flat'><div class=ph><h2>{tr('Ladder')}</h2><span class=count>"
                  f"{tr('{n} ranks · {people} people with a rank', n=len(levels), people=summe)}</span>"
                  f"<button type=submit form=rank-new class=btn{' disabled' if voll else ''}>"
                  f"{li('plus')}{tr('Rank')}</button></div><ol class='kliste ranks-ladder'>{''.join(lines)}</ol>"
                  f"<p class='hint footnote'>{tr('Click a rank to edit, the + between two ranks inserts one. Ranks have the permissions of Guest.')}"
                  f"</p></section>")
        warn = ""
        if lacking:
            names = ", ".join(f"„{e(st.get('name', ''))}“" for st in lacking)
            short = (tr("{names} is missing in TeamSpeak.", names=names) if len(lacking) == 1 else
                    tr("{names} are missing in TeamSpeak.", names=names))
            warn = (f"<div class=warn-box><p><b>{short}</b> "
                    f"{tr('Someone deleted the group there, or it hasn’t been created yet.')}</p>"
                    f"<div class=buttons><button class=btn>{tr('Create again')}</button></div></div>")

        def toggle_switch(name, on, title, note, nested=""):
            return (f"<div class='entry{' more' if nested else ''}'><div class=txt><b>{title}</b><small>{note}</small></div>"
                    f"<div class=ctrl><label class=toggle_switch><input type=checkbox name={name}{' checked' if on else ''} "
                    f"aria-label='{e(title)}'><span class=track></span></label></div>{nested}</div>")

        insert = "".join(f"<button type=button class=insert data-insert='{{{k}}}' data-target=rank-text>{{{k}}}</button>"
                            for k in ("name", "rank", "hours"))
        example = {"name": "Lea", "rank": levels[min(1, len(levels) - 1)].get("name", "") if levels else "", "hours": "20"}
        example.update(rang=example["rank"], stunden=example["hours"])   # placeholders from before 1.0.1
        preview = re.sub(r"\{(name|rank|hours|rang|stunden)\}", lambda m: example[m.group(1)], rg.get("text") or "")
        afk = parts["afk_hint"]
        afk_text = re.sub(r"<[^>]+>", "", afk) if "<small" in afk else tr("Otherwise only time outside the AFK "
                                                                          "channel counts.")
        celebrate = (f"<div class=nested><textarea id=rank-text name=text maxlength=500 data-preview=rank-preview "
                  f"aria-label='{tr('Text for the promotion')}'>{e(rg.get('text') or '')}</textarea>"
                  f"<div class=insert-row><span class=dim>{tr('Insert:')}</span>{insert}</div>"
                  f"<div class=chat><span class=dim>{tr('This is how it looks in the chat')}</span><div class=z><span class=t>20:14</span>"
                  f"<b>{e(self.bot.s.get('bot_name') or 'Hambot')}:</b> <span id=rank-preview data-name='{e(example['name'])}' "
                  f"data-rank='{e(example['rank'])}' data-hours=20>{e(preview)}</span></div></div>"
                  f"<div class=test-row><select class=dd name=cid form=test_message aria-label='{tr('Channel for the test message')}'>"
                  f"{parts['channel_options']}</select><button type=submit class=btn form=test_message>"
                  f"{li('message')}{tr('Send test message')}</button></div></div>")
        options = (f"<section class='panel flat'><div class=ph><h2>{tr('Options')}</h2></div><div class=entries>"
                    + toggle_switch("active", rg.get("active"), tr("Assign ranks"), tr("Off means: nobody moves up, the groups "
                                                                                  "stay."))
                    + toggle_switch("afk_counts", rg.get("afk_counts"), tr("Time in the AFK channel counts"), afk_text)
                    + (f"<div class=entry>{afk}</div>" if "warn-box" in afk else "")
                    + toggle_switch("announce", rg.get("announce"), tr("Celebrate promotions in the chat"),
                               tr("Goes to the chat of the channel the person is in right now."), celebrate)
                    + "</div></section>")
        tray = (f"<aside class=tray id=rank-tray hidden aria-label='{tr('Edit rank')}'>"
                     f"<div class=sk-head><span class=abz-large></span><h2>{tr('Rank')}</h2><button type=button class='ibtn without' "
                     f"data-tray=fold aria-label='{tr('Close')}'>{li('x')}</button></div><div class=sk-content>"
                     f"<div class='fields u-grid-110'>"
                     f"<label class=field><span>{tr('Name')}</span><input type=text data-mirror=level_name maxlength=20></label>"
                     f"<label class=field><span>{tr('From hours')}</span><input type=number data-mirror=level_hours min=0 step=any>"
                     f"</label></div>"
                     f"<div class=field><span>{tr('Badge')}</span><div class=badge-row><span class=abz-large></span>"
                     f"<button type=submit form=rank-icon class=btn>{li('image')}{tr('Change badge')}</button></div>"
                     f"<small class=muted>{tr('You upload a badge in the TS program and here, the wizard guides you.')}</small></div>"
                     f"<p class='hint people-info'></p>"
                     f"<button type=submit form=rank-gone class='btn quiet danger u-as-start'>"
                     f"{li('x')}{tr('Delete, also in TeamSpeak')}</button></div>"
                     f"<div class=sk-footer><button type=button class='btn quiet' data-tray=fold>{tr('Cancel')}</button>"
                     f"<button type=button class='btn primary' data-tray=ok>{tr('Apply')}</button></div></aside>")
        forms = (f"<form id=rank-new method=post action=/settings>{hidden(part='rank_start', mode='new')}</form>"
                     f"<form id=rank-icon method=post action=/settings data-rank-index>"
                     f"{hidden(part='rank_start', mode='icon')}<input type=hidden name=index value=0></form>"
                     f"<form id=rank-gone method=post action=/settings data-rank-index data-question='{tr('Delete this rank, including the group in TeamSpeak?')}'>"
                     f"{hidden(part='delete_rank')}<input type=hidden name=index value=0></form>"
                     f"<form id=test_message method=post action=/settings>{hidden(part='test_message')}</form>")
        return (f"<form method=post action=/settings data-draft class=same data-flip>{hidden(part='ranks')}{ladder}"
                f"<div class=column>{warn}{options}</div></form>"
                f"<div class='u-mt16'>{parts['reset']}</div>{forms}{tray}")

    def rank_wizard_page(self, ent):
        steps = STEPS[ent["mode"]]
        now = ent["step"]
        head = "".join(f"<li{' class=on aria-current=step' if k == now else ''}><span>{n}</span>{tr(t)}</li>"
                       for n, (k, t) in enumerate(steps, 1))
        title = {"everyone": tr("Set up ranks"), "new": tr("New rank"), "icon": tr("Change icon")}[ent["mode"]]
        content = {"ranks": self.step_ranks, "icons": self.step_icons, "map": self.map_step,
                  "create": self.step_create}[now](ent)
        first = now == steps[0][0]
        back = "" if first else f"<button class=btn name=button value=back formnovalidate>{tr('Back')}</button>"
        return (f"<section class='panel once wizard'><div class=ph><h2>{title}</h2></div>"
                f"<ol class=steps>{head}</ol>{content['top'] if 'top' in content else ''}"
                f"<form method=post action=/settings>{hidden(part='rank_wizard')}"
                f"<button class=default name=button value=proceed tabindex=-1 aria-hidden=true></button>{content['form']}"
                f"<div class=footer><button class='btn small' name=button value=cancel formnovalidate>{tr('Cancel')}"
                f"</button>{back}{content['buttons']}</div></form></section>")

    def step_ranks(self, ent):
        lines = []
        for i, st in enumerate(ent["levels"]):
            hours = f"{minutes(st.get('hours')):g}" if st.get("hours") else ""
            lines.append(f"<div class=level><span class=nr>{i + 1}</span>"
                          f"<input type=text name=level_name maxlength=20 value='{e(st.get('name', ''))}' "
                          f"placeholder='{tr('Name, e.g. Regular')}' aria-label='{tr('Name of rank {n}', n=i + 1)}'>"
                          f"<label class=hours><input type=number name=level_hours min=0 step=any value='{hours}' "
                          f"aria-label='{tr('Hours for rank {n}', n=i + 1)}'><span>h</span></label>"
                          + (f"<button class=x name=remove value={i} title='{tr('Remove this rank')}' "
                             f"aria-label='{tr('Remove rank {n}', n=i + 1)}' formnovalidate>×</button>"
                             if ent["mode"] == "everyone" and len(ent["levels"]) > 1 else "")
                          + "</div>")
        more = (f"<div class=more><button class='btn small' name=button value=more>+ {tr('Another rank')}</button></div>"
                if ent["mode"] == "everyone" and len(ent["levels"]) < MAX else "")
        hint = (tr("One name per rank and from how many hours online you get it. The bot sorts them by hours "
                      "itself. Leaving a row empty means: this rank doesn't exist."))
        if ent["mode"] == "new":
            hint = tr("Name of the new rank and from how many hours online you get it.")
        return {"form": f"<p class=hint>{hint}</p><div class='levels one-column'>{''.join(lines)}</div>{more}",
                "buttons": f"<button class='btn primary' name=button value=proceed>{tr('Next')}</button>"}

    def step_icons(self, ent):
        n = len(ent["levels"])
        icons = ent.get("icons") or []
        tiles = []
        for icon_id in icons:
            name = (ent.get("names") or {}).get(str(icon_id)) or f"Icon {icon_id}"
            if self.in_ts(icon_id):
                condition = f"<span class='tag good'>✓ {tr('is in TeamSpeak')}</span>"
            elif self.checkable():
                condition = f"<span class='tag warn'>✗ {tr('still missing in TeamSpeak')}</span>"
            else:
                condition = f"<span class=tag>{tr('uploaded')}</span>"
            tiles.append(f"<div class=icon-tile>{icon(f'ts_{icon_id}')}<span>{e(name)}</span>{condition}"
                           f"<button class=x name=gone value={icon_id} title='{tr('Remove again')}' "
                           f"aria-label='{tr('Remove {name}', name=e(name))}' formnovalidate>×</button></div>")
        lacking = [i for i in icons if not self.in_ts(i)]
        word = tr("the badge") if n == 1 else tr("the {n} badges", n=n)
        templates = "".join(f"<a href='/icon/rank{k}.png' download='rank-{k}.png' title='{tr('Download template {n}', n=k)}'>"
                           f"{icon(f'rank{k}')}</a>" for k in range(1, 10) if f"rank{k}" in ICONS)
        top = ("<ol class=guide><li>"
                + tr("<b>Upload in the TS program:</b> upload {what} as icons to the TS server, e.g. while editing a "
                     "channel under Icon → Upload (then set the channel back to its old icon). TeamSpeak takes icons "
                     "up to 8 KB.", what=word)
                + "</li><li>"
                + tr("<b>Upload exactly the same files here.</b> The bot can't fetch them from the TS server itself. "
                     "TeamSpeak recognizes an icon by its file, so it has to be the same one, not saved again or "
                     "resized.")
                + "</li></ol>"
                + (f"<p class=hint>{tr('Templates from hambot/icons:')} <span class=emblem>{templates}</span></p>" if templates else "")
                + f"<form method=post action=/icons enctype=multipart/form-data class=row>"
                f"<input type=file name=icons accept='image/png,image/jpeg,image/gif' multiple required "
                f"aria-label='{tr('Icon files')}'><button class='btn primary small'>{tr('Upload')}</button></form>")
        if not icons:
            items = f"<p class=muted>{tr('No file uploaded yet.')}</p>"
        else:
            items = f"<div class=icon-list>{''.join(tiles)}</div>"
            if lacking and self.checkable():
                items += ("<p class=warn-box>" + tr("{n} of them are not in TeamSpeak yet. Upload them in the TS "
                                                    "program first, then “Check again”. Or remove them with ×.", n=len(lacking)) + "</p>")
            elif lacking:
                # TS6: Unbenutzte Icons sieht der Bot nicht, das muss der Mensch bestätigen.
                items += (f"<div class=warn-box><p>{tr('The bot can’t check whether the badges are in TeamSpeak. After creating, you see them there next to the ranks.')}"
                          f"</p><label class=toggle_switch><input type=checkbox name=confirmed><span class=track></span>"
                          f"<span>{tr('I uploaded exactly these files in the TS program')}</span></label></div>")
        ready = icons and (not lacking or not self.checkable())
        buttons = (f"<button class=btn name=button value=check formnovalidate>{tr('Check again')}</button>"
                   + (f"<button class=btn name=button value=without formnovalidate>{tr('Continue without icons')}</button>"
                      if ent["mode"] != "icon" else "")
                   + f"<button class='btn primary' name=button value=proceed{'' if ready else ' disabled'}>{tr('Next')}</button>")
        return {"top": top, "form": items, "buttons": buttons}

    def map_step(self, ent):
        icons = ent.get("icons") or []
        names = ent.get("names") or {}
        # Pro Rang ein Ausklappfeld mit allen Icons und ihren Dateinamen (Radio-Knöpfe, geht auch ohne Skript)
        options = [("", tr("no badge"), "<span class=blank>–</span>")]
        options += [(str(k), names.get(str(k)) or f"Icon {k}", icon(f"ts_{k}")) for k in icons]
        lines = []
        for i, st in enumerate(ent["levels"]):
            chosen = str(st.get("icon_id") or "")
            _, text, image = next((o for o in options if o[0] == chosen), options[0])
            items = "".join(f"<label><input type=radio name=mapping_{i} value='{value}'"
                            f"{' checked' if value == chosen else ''}>{b}<span>{e(t)}</span></label>"
                            for value, t, b in options)
            lines.append(f"<div class=entry><b>{e(st['name'])}</b><small class=muted>{minutes(st['hours']):g} h</small>"
                          f"<details class=dropdown><summary aria-label='{tr('Badge for {name}', name=e(st['name']))}'>{image}"
                          f"<span>{e(text)}</span></summary><div class=items>{items}</div></details></div>")
        return {"form": f"<p class=hint>{tr('Suggested in upload order. Only change what doesn’t fit.')}</p>"
                        f"<div class=badge-choice>{''.join(lines)}</div>",
                "buttons": f"<button class='btn primary' name=button value=proceed>{tr('Next')}</button>"}

    def step_create(self, ent):
        rg = self.bot.s["ranks"]
        lines = ""
        for st in ent["levels"]:
            image = icon(f"ts_{st['icon_id']}") if st.get("icon_id") else f"<span class=muted>{tr('no badge')}</span>"
            lines += (f"<tr><td class=emb>{image}</td><td><b>{e(st['name'])}</b></td>"
                       f"<td class=number>{minutes(st['hours']):g} h</td></tr>")
        hint = {"everyone": tr("The bot creates these ranks in TeamSpeak as copies of Guest with the badge. This "
                              "takes about half a minute per rank (flood protection)."),
                   "new": tr("The bot creates the rank in TeamSpeak as a copy of Guest with the badge."),
                   "icon": tr("The bot sets the new badge on the rank group in TeamSpeak.")}[ent["mode"]]
        if ent["mode"] == "everyone":
            new = {st["name"] for st in ent["levels"]}
            gone = [st["name"] for st in rg.get("levels") or [] if st.get("sgid") and st["name"] not in new]
            if gone:
                hint += tr(" It also deletes these previous ranks, in TeamSpeak too: {removed}.", removed=', '.join(gone))
        button = {"everyone": tr("Create ranks"), "new": tr("Create rank"), "icon": tr("Apply")}[ent["mode"]]
        return {"form": f"<p class=hint>{e(hint)}</p><table class='table ranks'><tbody>{lines}</tbody></table>",
                "buttons": f"<button class='btn primary' name=button value=create>{button}</button>"}

    # --- Formulare ---

    def start_rank(self, raw):
        """Startet den Assistenten: alles neu (modus alle), einen neuen Rang oder ein neues Icon für einen Rang."""
        rg = self.bot.s["ranks"]
        levels = rg.get("levels") or []
        mode = (raw.get("mode") or [""])[0]
        if mode == "everyone":
            suggestion = [st for st in levels if st.get("sgid")] or DEFAULT_SETTINGS["ranks"]["levels"]
            ent = {"mode": "everyone", "step": "ranks",
                   "levels": [{"name": st["name"], "hours": st["hours"]} for st in suggestion]}
        elif mode == "new":
            if len(levels) >= MAX:
                return tr("At most {limit} ranks.", limit=MAX)
            ent = {"mode": "new", "step": "ranks", "levels": [{"name": "", "hours": ""}]}
        elif mode == "icon":
            i = (raw.get("index") or [""])[0]
            if not i.isdigit() or int(i) >= len(levels):
                return tr("This rank no longer exists.")
            st = levels[int(i)]
            ent = {"mode": "icon", "step": "icons", "index": int(i),
                   "levels": [{"name": st["name"], "hours": st["hours"]}]}
        else:
            return tr("Unknown action.")
        ent.update(icons=[], names={})
        rg["draft"] = ent
        self.check_icons()   # damit hochgeladene Icons gleich richtig als „liegt im TS“ erscheinen
        save_settings(self.bot.s)
        return ""

    def rank_wizard(self, raw):
        """Ein Knopf im Assistenten: weiter, zurück, abbrechen, Zeile dazu, prüfen, ohne Icons, Icon entfernen."""
        def field(name):
            return (raw.get(name) or [""])[0].strip()

        s = self.bot.s
        rg = s["ranks"]
        ent = rg.get("draft")
        if not ent:
            return tr("The wizard is already finished.")
        steps = [k for k, _ in STEPS[ent["mode"]]]
        button = field("button")
        if field("gone"):
            gone = field("gone")
            ent["icons"] = [i for i in ent["icons"] if str(i) != gone]
            save_settings(s)
            return ""
        if button == "cancel":
            rg.pop("draft", None)
            self.clean_up_draft()
            save_settings(s)
            return tr("Cancelled, nothing changed.")
        if button == "back":
            ent["step"] = steps[max(0, steps.index(ent["step"]) - 1)]
            save_settings(s)
            return ""

        notice = ""
        if ent["step"] == "ranks":
            lines = list(zip(raw.get("level_name", []), raw.get("level_hours", [])))
            if field("remove").isdigit() and int(field("remove")) < len(lines):
                lines.pop(int(field("remove")))   # × neben einer Zeile
            levels = []
            for name, hours in lines:
                name = re.sub(r"[\x00-\x1f]", "", name).strip()[:20]
                value = minutes(hours.replace(",", "."))
                if not name and not hours.strip():
                    continue
                levels.append({"name": name, "hours": int(value) if value.is_integer() else value})
            ent["levels"] = levels or [{"name": "", "hours": ""}]
            if field("remove"):
                save_settings(s)
                return ""
            if button == "more":
                ent["levels"].append({"name": "", "hours": ""})
                save_settings(s)
                return ""
            others = [st for st in rg.get("levels") or [] if st.get("sgid")] if ent["mode"] == "new" else []
            error = next((tr("The hours for “{name}” are missing.", name=st['name']) if st["name"] else tr("A rank has no name.")
                           for st in levels if not st["name"] or not st["hours"]), None)
            if not levels:
                error = tr("Please enter at least one rank.")
            elif len({st["hours"] for st in levels + others}) < len(levels + others):
                error = tr("Two ranks have the same hours.")
            elif len({st["name"].lower() for st in levels + others}) < len(levels + others):
                error = tr("Two ranks have the same name.")
            elif len(levels + others) > MAX:
                error = tr("At most {limit} ranks.", limit=MAX)
            if error:
                save_settings(s)
                return error
            ent["levels"].sort(key=lambda st: st["hours"])
            ent["step"] = "icons"
        elif ent["step"] == "icons":
            if button == "check":
                error = self.check_icons()
                save_settings(s)
                return error or tr("Checked again.")
            if button == "without":
                ent["icons"] = []
            elif not ent["icons"]:
                return tr("Please upload the icons first (or “Continue without icons”).")
            elif any(not self.in_ts(i) for i in ent["icons"]) and self.checkable():
                return tr("Not all icons are in TeamSpeak yet.")
            elif any(not self.in_ts(i) for i in ent["icons"]) and "confirmed" not in raw:
                return tr("Please confirm that you uploaded exactly these files in the TS program.")
            # Vorschlag: in der Reihenfolge, in der sie hochgeladen wurden
            for st, icon_id in zip(ent["levels"], ent["icons"] + [None] * len(ent["levels"])):
                if icon_id:
                    st["icon_id"] = icon_id
                else:
                    st.pop("icon_id", None)
            ent["step"] = "map" if ent["mode"] == "everyone" and ent["icons"] else "create"
        elif ent["step"] == "map":
            for i, st in enumerate(ent["levels"]):
                value = field(f"mapping_{i}")
                if value.isdigit() and int(value) in ent["icons"]:
                    st["icon_id"] = int(value)
                else:
                    st.pop("icon_id", None)
            ent["step"] = "create"
        elif ent["step"] == "create" and button == "create":
            notice = self.create_rank(ent)
        save_settings(s)
        return notice

    def create_rank(self, ent):
        """Übernimmt den Entwurf in die Ränge und lässt den Bot die Gruppen im TeamSpeak einrichten."""
        rg = self.bot.s["ranks"]
        old = list(rg.get("levels") or [])
        if self.bot.q is None:
            return tr("Not connected to the TS server. Please press “Create” again later.")
        gone = []
        if ent["mode"] == "everyone":
            # Gleichnamige Ränge behalten ihre Gruppe im TeamSpeak, die anderen werden gelöscht.
            old_ones = {st["name"]: st for st in old if st.get("sgid")}
            levels = []
            for st in ent["levels"]:
                new = {k: v for k, v in st.items() if k in ("name", "hours", "icon_id")}
                if st["name"] in old_ones:
                    new["sgid"] = old_ones.pop(st["name"])["sgid"]
                levels.append(new)
            gone = [str(st["sgid"]) for st in old_ones.values()]
            text = tr("{count} ranks saved.", count=len(levels))
        elif ent["mode"] == "new":
            levels = old + [{k: v for k, v in ent["levels"][0].items() if k in ("name", "hours", "icon_id")}]
            text = tr("Rank “{name}” saved.", name=ent["levels"][0]["name"])
        else:
            i = ent["index"]
            if i >= len(old) or old[i]["name"] != ent["levels"][0]["name"]:
                rg.pop("draft", None)
                return tr("The rank has changed in the meantime. Please use “Change icon” again.")
            levels = old
            if ent["levels"][0].get("icon_id"):
                levels[i]["icon_id"] = ent["levels"][0]["icon_id"]
            text = tr("New badge for “{name}” saved.", name=old[i]['name'])
        levels.sort(key=lambda st: minutes(st.get("hours")))
        rg.update(levels=levels, active=True)
        rg.pop("draft", None)
        self.clean_up_draft()
        threading.Thread(target=self.bot.set_up_rank_groups, args=(gone, True), daemon=True).start()
        text += tr(" The bot is setting up the groups in TeamSpeak now.")
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    def delete_rank(self, raw):
        rg = self.bot.s["ranks"]
        levels = list(rg.get("levels") or [])
        i = (raw.get("index") or [""])[0]
        if not i.isdigit() or int(i) >= len(levels):
            return tr("This rank no longer exists.")
        st = levels.pop(int(i))
        rg["levels"] = levels
        save_settings(self.bot.s)
        text = tr("Rank “{name}” deleted.", name=st['name'])
        if st.get("sgid") and self.bot.q is not None:
            threading.Thread(target=self.bot.set_up_rank_groups, args=([str(st["sgid"])], False), daemon=True).start()
            text += tr(" The bot deletes the group in TeamSpeak in a moment.")
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text
