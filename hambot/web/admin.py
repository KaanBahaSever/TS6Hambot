"""
Admin → Security, Accounts, Connection and My account in the layout of click dummy v7: cards show the state, Edit opens
the side drawer, Create and Confirm a dialog in the middle. Saved via the existing routes (/settings, /accounts,
/game-servers, /account, /color).
"""

import hashlib
import time

from ..query import fingerprint_normal
from .layout import avatar, e, tile, loading_card, li, pill, time_of_day, hidden
from .accounts import PERMISSIONS, SESSIONS, LOCK
from .game_servers import panel_short
from .widgets import dd, drawer_link, open_param, entry, tray, nested
from .ts_link import ts_line
from .. import i18n, update
from ..common import VERSION
from ..i18n import tr


def dialog(did, title, text, content, button, action, fields, red=False, instant=False):
    """Dialog in the middle for creating or confirming. instant: opens when the page loads."""
    return (f"<dialog class=confirm id={did} aria-labelledby={did}-t{' data-instant' if instant else ''}>"
            f"<form method=post action='{action}'>{hidden(**fields)}<div class=b-content><h2 id={did}-t>{title}</h2>"
            f"{f'<p>{text}</p>' if text else ''}{content}</div><div class=b-footer><button type=button class='btn quiet' "
            f"data-dialog-close>{tr('Cancel')}</button><button class='btn {'red' if red else 'primary'}'>{button}</button></div>"
            f"</form></dialog>")


def menu(name, records):
    """⋮ with entries (finished HTML: buttons, links or small forms)."""
    return (f"<details class='k-menu menu'><summary class='ibtn without' aria-label='{tr('More about {name}', name=e(name))}'>{li('dots')}</summary>"
            f"<div class=k-pop>{''.join(records)}</div></details>")


class AdminPages:
    """Part of the Website class (web/server.py). Comes before the older classes and replaces their pages."""

    # --- Security: the trap as a card, configure in the side drawer ---

    def security_page(self, d):
        bot = self.bot
        k = bot.s["security"]["bait"]
        if bot.bait_job:
            trap = "…", tr("being set up right now")
        elif k.get("active") and k.get("sgid"):
            trap = tr("Armed"), tr("Bait group “{name}”", name=e(k.get("name")))
        else:
            trap = tr("Off"), tr("no bait group")
        catch = bot.data.get("bait") or []
        month = sum(1 for f in catch if time.time() - f.get("time", 0) < 30 * 86400)
        protected = [str(s) for s in bot.s["security"].get("only_website") or []]
        fail = self.failed_attempts()
        locked = sum(1 for _, _, _, until in fail if until)
        tiles = (tile(tr("Trap"), trap[0], trap[1], light=bool(k.get("active") and k.get("sgid")))
                   + tile(tr("Caught"), str(month), tr("in the last 30 days"))
                   + tile(tr("Protected groups"), str(len(protected)), tr("only via this website"))
                   + tile(tr("Failed attempts"), str(sum(n for kind, _, n, _ in fail if kind == "address")),
                            pill(tr("{n} locked", n=locked), "bad") if locked else tr("in the last 15 minutes")))
        return (f"<div class='kpis u-n4'>{tiles}</div><div class=two-one data-flip>{self.bait_form()}"
                f"<div class=stack>{self.forgot_card()}{self.protected_card(protected, d)}{self.ip_card()}{self.failed_attempts_card(fail)}"
                f"</div></div>{self.bait_drawer(open_param(self.path) == 'sl-trap')}")

    def forgot_card(self):
        on = self.bot.s["security"].get("ts_reset", True)
        accounts = self.accounts()
        linked = sum(1 for k in accounts if k.get("ts_uid"))
        toggle = (f"<form method=post action=/settings class=fast>{hidden(part='ts_reset', **({} if on else {'active': 'on'}))}"
                  f"<button class='toggle_switch button' aria-pressed={'true' if on else 'false'} aria-label='"
                  f"{tr('Turn off code via TeamSpeak message') if on else tr('Turn on code via TeamSpeak message')}'>"
                  f"<span class=track></span></button></form>")
        return (f"<section class='panel flat'><div class=ph><h2>{tr('Forgot password')}</h2></div><div class=entries>"
                + entry(tr("Code via TeamSpeak message"), tr("Only for linked accounts, only to that identity."), toggle)
                + entry(tr("Linked accounts"), tr("{n} of {max}. Without a link only the bot console works.", n=linked, max=len(accounts)))
                + "</div></section>")

    def bait_values(self, active):
        k = self.bot.s["security"]["bait"]
        return dict(part="bait", name=k.get("name") or "Admin", reason=k.get("reason") or "",
                    message=k.get("message") or "", before=self.bot.bait_before() or "", **({"active": "on"} if active else {}))

    def bait_form(self):
        """The card of the trap: switch, state, last caught. Configure opens the side drawer."""
        bot = self.bot
        k = bot.s["security"]["bait"]
        job = bot.bait_job
        on = bool(k.get("active"))
        if job:
            status = pill(tr("being set up"), "warn")
        else:
            status = pill(tr("armed"), "ok") if on and k.get("sgid") else pill(tr("off"))
        word = tr("Turn off trap") if on else tr("Turn on trap")
        question = f" data-question='{tr('Turn off the trap? The bot deletes the bait group.')}'" if on else ""
        toggle = (f"<form method=post action=/settings class=fast{question}>"
                  f"{hidden(**self.bait_values(not on))}<button class='toggle_switch button' aria-pressed={'true' if on else 'false'} "
                  f"aria-label='{word}'{' disabled' if job else ''}><span class=track></span></button></form>")
        before = bot.groups.get(bot.bait_before() or "", "") or tr("at the very bottom")
        kv = "".join(f"<div><span class=dim>{t}</span><b>{v}</b></div>" for t, v in (
            (tr("Name in TeamSpeak"), e(k.get("name") or "Admin")), (tr("Before in the list"), e(before)),
            (tr("Kick reason"), e(k.get("reason") or "–")), (tr("Message to whoever got it"), e(k.get("message") or "–"))))
        load = (loading_card(tr("The bot is setting up the trap"), job.get("snapshot", ""),
                            tr("About one second per group so the TS server doesn't lock out the bot."), lines=0) if job else "")
        catch = bot.data.get("bait") or []
        items = "".join(f"<tr><td class=number>{time.strftime('%d.%m.', time.localtime(f['time']))} {time_of_day(f['time'])}</td>"
                        f"<td>{e(f['text'])}</td></tr>" for f in catch[:10])
        caught = (f"<span class='lbl2 u-p-lbl'>{tr('Recently caught')}</span><div class=wide-scroll>"
                    f"<table class=table><tbody>{items}</tbody></table></div>" if items else
                    f"<p class='muted u-px20'>{tr('Nobody caught yet.')}</p>")
        return (f"<section class='panel flat card-sp' data-drawer-card=sl-trap><div class=ph><h2>{tr('Trap')}</h2>{status}"
                f"<span class='u-ml-auto'>{toggle}</span></div>{load}"
                f"<p class='hint u-p-top u-m0'>"
                f"{tr('A group anyone can assign. <b>Whoever assigns it gets kicked from the server.</b> Never admins and bots.')}</p>"
                f"<div class=kv>{kv}</div>{caught}"
                f"<div class='fk-footer u-p-footer u-mt-auto'><span class=fk-state>"
                f"{tr('Every other group needs at least power 2 to assign.')}</span>"
                f"{drawer_link('/security', 'sl-trap', tr('Settings'))}</div></section>")

    def bait_drawer(self, opened):
        k = self.bot.s["security"]["bait"]
        content = ("<div class=entries>"
                  + nested(tr("Group name"), tr("This is how it looks in the right-click menu. Not the name of a "
                                                    "real group."),
                          f"<input type=text name=name maxlength=30 required value='{e(k.get('name') or 'Admin')}'>")
                  + entry(tr("Before in the list"), tr("Its place in the group list."),
                          f"<select class=dd name=before aria-label='{tr('Before in the list')}'>{self.bait_before_options()}</select>")
                  + nested(tr("Kick reason"), tr("Sees who assigned it. At most 40 characters."),
                          f"<input type=text name=reason maxlength=40 value='{e(k.get('reason') or '')}'>")
                  + nested(tr("Message to whoever got it"), tr("Private in the chat. Empty means no message."),
                          f"<textarea name=message maxlength=200>{e(k.get('message') or '')}</textarea>")
                  + "<p class=footnote>" + tr("Other groups then need power 2 to assign. Turning it off deletes the "
                                              "bait group.") + "</p></div>")
        fields = {"part": "bait", "drawer": "sl-trap"}
        if k.get("active"):
            fields["active"] = "on"
        return tray("sl-trap", li("target"), tr("Trap"), content, opened, fields=fields, close_link="/security")

    # --- Accounts: cards, “+ Account” as a dialog, edit in the side drawer ---

    def accounts_page(self, session):
        is_open = open_param(self.path)
        text_map = {r: tr(t) for r, t in PERMISSIONS}
        cards, drawers = [], []
        for k in sorted(self.accounts(), key=lambda k: (not k.get("admin"), str(k.get("name", "")).lower())):
            name = str(k.get("name", ""))
            if k.get("admin"):
                permissions = f"<span class='lchip fixed on'>{tr('May do everything')}</span>"
                button = f"<span class=dim title='{tr('You change your own account under My account')}'>{li('lock')}</span>"
            else:
                permissions = ("".join(f"<span class='lchip fixed'>{e(text_map[r])}</span>" for r, _ in PERMISSIONS if r in (k.get("permissions") or []))
                          or f"<span class=dim>{tr('View only')}</span>")
                # Same ID after every restart (hash() changes with each Python start): open links keep working.
                sid = f"sl-k-{hashlib.sha256(name.lower().encode()).hexdigest()[:8]}"
                button = drawer_link("/accounts", sid, tr("Edit"))
                drawers.append(self.account_drawer(sid, k, is_open == sid))
            cards.append(f"<article class='panel gcard' data-drawer-card='{'' if k.get('admin') else sid}'><div class=gkopf>"
                          f"{avatar(name)}<div class=lp-nm><b>{e(name)}</b><small>{'Admin' if k.get('admin') else tr('Friend')}{ts_line(k)}</small>"
                          f"</div><div class=right>{button}</div></div><div class='lchips u-jc-start'>{permissions}</div></article>")
        choice = "".join(f"<label class=lchip><input type=checkbox name=permissions value={r}>{e(tr(t))}</label>" for r, t in PERMISSIONS)
        new = dialog("dg-account", tr("Create account"), tr("The bot creates the start password and shows it once right "
                                                         "away."),
                     f"<label class=field><span>{tr('Name')}</span><input type=text name=name maxlength=32 required autocomplete=off>"
                     f"<small>{tr('The person signs in with this. 3 to 32 characters.')}</small></label>"
                     f"<div class=field><span>{tr('Allowed')}</span><div class='lchips u-jc-start'>{choice}</div>"
                     f"<small>{tr('Everyone may view.')}</small></div>", tr("Create account"), "/accounts", {"op": "create"})
        once = session.pop("once", None)
        show = ""
        if once:
            show = (f"<dialog class=confirm id=dg-pw data-instant aria-labelledby=dg-pw-t><div class=b-content>"
                      f"<h2 id=dg-pw-t>{tr('Password for {name}', name=e(once[0]))}</h2>"
                      f"<p>{tr('Shown only this once. Give it to {name} in person or by private message, not in an open chat.', name=e(once[0]))}</p>"
                      f"<div class=pw-show><code class=pw>{e(once[1])}</code><button type=button class=btn data-copy>"
                      f"{tr('Copy')}</button></div><p class='hint u-m0'>"
                      f"{tr('Sign in with it and set your own password under “My account”.')}</p></div>"
                      f"<div class=b-footer><button type=button class='btn primary' data-dialog-close>{tr('Done')}</button></div></dialog>")
        head = (f"<div class=header><p class='hint u-m0'>{tr('Accounts for friends. Everyone may view, only you change settings and accounts.')}</p>"
                f"<button type=button class=btn data-dialog=dg-account>{li('plus')}{tr('Account')}</button></div>")
        return f"{head}<div class=groups data-flip>{''.join(cards)}</div>{new}{show}{''.join(drawers)}"

    def account_drawer(self, sid, k, opened):
        name = str(k.get("name", ""))
        choice = "".join(f"<label class=lchip><input type=checkbox name=permissions value={r}{' checked' if r in (k.get('permissions') or []) else ''}>"
                       f"{e(tr(t))}</label>" for r, t in PERMISSIONS)
        content = ("<div class=entries>"
                  + nested(tr("Allowed"), tr("Every account may view."), f"<div class='lchips u-jc-start'>{choice}</div>")
                  + entry(tr("Password"), tr("A new start password. The old one stops working and all devices are "
                                             "signed out."),
                          f"<button class=btn name=op value=password_new data-question='{tr('Create a new password for {name}? The old one stops working.', name=e(name))}'>"
                          f"{tr('New password')}</button>")
                  + (entry(tr("TeamSpeak"), tr("Linked with “{name}”.", name=e(k.get("ts_name") or "?")),
                           f"<button class='btn quiet danger' name=op value=ts_unlink data-question='{tr('Unlink {name}?', name=e(name))}'>"
                           f"{tr('Unlink')}</button>") if k.get("ts_uid") else
                     entry(tr("TeamSpeak"), tr("Not linked. The person does that under My account.")))
                  + entry(tr("Delete account"), "", f"<button class='btn quiet danger' name=op value=delete "
                          f"data-question='{tr('Really delete account {name}?', name=e(name))}'>{tr('Delete')}</button>")
                  + "</div>")
        footer = (f"<button type=button class='btn quiet' data-drawer-close>{tr('Cancel')}</button>"
                f"<button class='btn primary' name=op value=permissions>{tr('Save')}</button>")
        return tray(sid, avatar(name), name, content, opened, action="/accounts", fields={"name": name}, footer=footer,
                         close_link="/accounts")

    # --- Connection: TS server as a card (change in the side drawer), name of the bot, panels ---

    def connection_page(self, d):
        s, v = self.bot.s, self.bot.connection
        is_open = open_param(self.path)
        https = s.get("webquery_https") is not False
        pinned = fingerprint_normal(s.get("webquery_fingerprint"))
        if v["connected"]:
            status = pill(tr("connected"), "ok")
            sentence = (tr("Connected to <b>{address}</b>, encrypted, since {time}.", address=e(v["address"]), time=time_of_day(v["since"]))
                    if https else tr("Connected to <b>{address}</b>, <b>unencrypted</b>, since {time}.",
                                     address=e(v["address"]), time=time_of_day(v["since"])))
        else:
            status = pill(tr("not connected"), "bad")
            sentence = tr("Not connected since {time}: {reason}", time=time_of_day(v["since"]), reason=e(v["reason"]))
        values = [(tr("Address"), e(s.get("ts_address") or "–")), (tr("Web Query port"), e(s.get("webquery_port") or "–")),
                 (tr("Connection"), tr("encrypted (https)") if https else tr("unencrypted (http)")),
                 (tr("Fingerprint"), tr("saved · {start}…", start=e(pinned[:8])) if pinned and https else "–"),
                 ("API-Key", tr("saved") if str(s.get("api_key") or "").strip() else tr("missing"))]
        if self.bot.own_ip:
            values.append((tr("Bot connects as"), e(self.bot.own_ip)))
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in values)
        allow = ("<p class='info-box u-m-box'>"
                 + tr("If the TS server reports “too many requests”: add <code>{ip}</code> as its own line to "
                      "<code>query_ip_allowlist.txt</code> of the TS server and restart it.", ip=e(self.bot.own_ip))
                 + "</p>" if self.bot.own_ip else "")
        warn = ("" if https else "<p class='warn-box u-m-box'>"
                + tr("The Web Query runs unencrypted: the API key travels in plain text. Switch to “encrypted” as "
                     "soon as the TS server supports https.") + "</p>")
        ts = (f"<section class='panel flat card-sp' data-drawer-card=sl-ts><div class=ph><h2>TS-Server</h2>{status}</div>"
              f"<p class='hint u-p-top u-m0'>{sentence}</p><div class=kv>{kv}</div>{allow}{warn}"
              f"<div class='fk-footer u-p-footer u-mt-auto'><span class=fk-state>"
              f"{tr('Changing needs your password.')}</span>{drawer_link('/connection', 'sl-ts', tr('Change'))}</div></section>")
        return (f"<div class=two-one data-flip><div class='stack fill'>{ts}{self.version_card()}</div>"
                f"<div class='stack fill'>{self.bot_name_card()}{self.panels_card()}</div></div>"
                f"{self.ts_drawer(is_open == 'sl-ts')}{''.join(self.panel_drawers(is_open))}{self.update_drawer(is_open == 'sl-update')}")

    # --- Version and notice about new versions (hambot/update.py) ---

    def version_card(self):
        u = self.bot.s["update"]
        st = update.STATE
        on = u.get("check", True)
        new = st["new"] if on else ""
        status = pill(tr("{version} available", version=e(new)), "ok") if new else pill(tr("up to date")) if on and st["time"] else ""
        place = {"docker": "Docker", "egg": "Pterodactyl-Egg", "python": "Python"}[update.installed_with()]
        values = [(tr("Installed"), e(VERSION)), (tr("Latest"), e(new or (VERSION if on and st["time"] else "–"))),
                 (tr("Installed with"), place)]
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in values)
        toggle = (f"<form method=post action=/settings class=fast>{hidden(part='check_update')}"
                  f"<button class='toggle_switch button' name=active value={'0' if on else '1'} aria-pressed={'true' if on else 'false'} "
                  f"aria-label='{tr('Check for new versions')}'><span class=track></span></button></form>")
        if not on:
            snapshot = tr("Off. You then only see new versions on GitHub.")
        elif not update.REPO:
            snapshot = tr("No public repo set yet.")
        elif st["error"]:
            snapshot = tr("GitHub not reachable: {error}", error=e(st["error"]))
        elif st["time"]:
            snapshot = tr("Last checked {time}", time=self.when(st["time"]))
        else:
            snapshot = tr("Checks for the first time shortly after starting.")
        button = drawer_link("/connection", "sl-update", tr("What's new")) if new else ""
        return (f"<section class='panel flat card-sp' data-drawer-card=sl-update><div class=ph><h2>{tr('Version')}</h2>{status}</div>"
                f"<div class=kv>{kv}</div><div class=entries>"
                + entry(tr("Check for new versions"), tr("Once a day on GitHub. GitHub sees the server's address."), toggle)
                + f"</div><div class='fk-footer u-p-footer u-mt-auto'><span class=fk-state>{snapshot}</span>{button}</div></section>")

    def update_drawer(self, opened):
        st = update.STATE
        if not st["new"]:
            return ""
        place = update.installed_with()
        guide = {
            "docker": ("Docker", tr("In the bot’s folder:"), "git pull\ncd install/docker\ndocker compose up -d --build",
                       tr("Your settings stay, they are in the data folder.")),
            "egg": ("Pterodactyl", tr("In the panel, keep “Automatically update” on under Startup, then:"),
                    tr("Restart the server"), tr("On start the bot fetches the new version. Without the switch: "
                                                 "“Reinstall” in the panel.")),
            "python": ("Python", tr("In the bot's folder, if you got it with git:"), "git pull\npython start.py",
                       tr("Otherwise download the new version from GitHub and replace the files. manage.json stays.")),
        }
        choice = "".join(f"<input type=radio class=upd-choice name=upd-place id=uo-{k}{' checked' if k == place else ''}>" for k in guide)
        seg = "".join(f"<label for=uo-{k}>{v[0]}</label>" for k, v in guide.items())
        parts = "".join(f"<div class='upd-part uo-{k}'><small class=dim>{v[1]}</small><div class=upd-code><pre>{e(v[2])}</pre>"
                        f"<button type=button class=btn data-copy>{tr('Copy')}</button></div><p class=hint>{v[3]}</p></div>"
                        for k, v in guide.items())
        dots = "".join(f"<li>{e(p)}</li>" for p in st["dots"]) or f"<li>{tr('See the release notes on GitHub.')}</li>"
        content = ("<div class=entries>"
                  + nested(tr("What's new"), "", f"<ul class=new-list>{dots}</ul>")
                  + nested(tr("How to update"), tr("The bot detected how it is installed. If that's wrong, "
                                                        "choose below."),
                          f"<div class=upd-places>{choice}<div class='seg upd-seg'>{seg}</div><div class=upd-parts>{parts}</div></div>")
                  + "</div>")
        footer = (f"<a class='btn quiet' href='{e(st['url'])}' target=_blank rel='noopener noreferrer'>{li('right')}{tr('On GitHub')}</a>"
                f"<form method=post action=/settings>{hidden(part='update_later')}<button class='btn quiet'>"
                f"{tr('Remind me later')}</button></form><button type=button class='btn primary' data-drawer-close>{tr('Close')}</button>")
        return tray("sl-update", li("info"), tr("Version {version}", version=st["new"]), content, opened, action=None, footer=footer,
                         close_link="/connection")

    def update_band(self):
        """At the top of the dashboard, admin only: a new version is out (until “Later” for exactly this version)."""
        u = self.bot.s["update"]
        new = update.STATE["new"]
        if not self.is_admin() or not u.get("check", True) or not new or u.get("later") == new:
            return ""
        return (f"<div class=updband role=status>{li('info')}<b>{tr('Version {version} is available.', version=e(new))}</b>"
                f"<span class=muted>{tr('You have {version}. Updating takes about a minute.', version=e(VERSION))}</span>"
                f"<a class=btn href='/connection?open=sl-update' data-drawer=sl-update>{tr('What’s new')}</a>"
                f"<form method=post action=/settings>{hidden(part='update_later')}<button class='btn quiet'>"
                f"{tr('Later')}</button></form></div>")

    def ts_drawer(self, opened):
        s = self.bot.s
        has_key = bool(str(s.get("api_key") or "").strip())
        https = s.get("webquery_https") is not False
        pinned = fingerprint_normal(s.get("webquery_fingerprint"))
        kind = (f"<select class=dd name=kind aria-label='{tr('Connection')}'><option value=https{' selected' if https else ''}>"
               f"{tr('encrypted (https)')}</option><option value=http{'' if https else ' selected'}>"
               f"{tr('unencrypted, for testing only')}</option></select>")
        content = ("<div class=entries>"
                  + nested(tr("Address"), tr("Name or IP. If the TS server runs on the same computer: 127.0.0.1. Over "
                                            "the internet only with https."),
                          f"<input type=text name=address maxlength=253 required value='{e(s.get('ts_address') or '')}'>")
                  + entry(tr("Web Query port"), tr("Usually 10443 for https."),
                          f"<input type=number name=port min=1 max=65535 required value='{e(s.get('webquery_port') or 10443)}' class='u-w110'>")
                  + entry(tr("Connection"), "", kind)
                  + nested(tr("Fingerprint (SHA-256)"), tr("Saved: {start}… Leave empty to keep it.", start=e(pinned[:23])) if pinned and https
                          else tr("Leave empty: when saving, the page shows which one the server presents, to "
                                  "compare."),
                          "<input type=text name=fingerprint maxlength=200 autocomplete=off spellcheck=false placeholder='AB:12:…'>")
                  + nested(tr("API key"), tr("Leave empty to keep the current one (only with the same address).") if has_key else tr("Secret, don't show it in chats or "
                                                                                                          "screenshots."),
                          f"<input type=password name=api_key maxlength=300 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unchanged') + chr(39) if has_key else ' required'}>")
                  + (nested(tr("Your password"), tr("The secret API key goes to this address. That's why the page "
                                                   "asks for your password."),
                           "<input type=password name=password required autocomplete=current-password>") if has_key else "")
                  + "<p class=footnote>" + tr("The bot tests the connection before saving.") + "</p></div>")
        footer = (f"<button type=button class='btn quiet' data-drawer-close>{tr('Cancel')}</button>"
                f"<button class='btn primary'>{tr('Save and connect')}</button>")
        return tray("sl-ts", li("plug"), tr("TS server"), content, opened, fields={"part": "ts_server", "drawer": "sl-ts"},
                         footer=footer, close_link="/connection")

    def bot_name_card(self):
        name, snapshot = str(self.bot.s.get("bot_name") or ""), self.bot.name_state
        if not name:
            status = f"<span class=fk-state>{tr('Called “{name}” in TeamSpeak', name='serveradmin')}</span>"
        elif snapshot is None:
            status = f"<span class='state fk-state'><span class=dot></span>{tr('Being set in a moment …')}</span>"
        elif snapshot.get("ok"):
            status = f"<span class='state good fk-state'><span class=dot></span>{tr('Called “{name}” in TeamSpeak', name=e(snapshot['name']))}</span>"
        else:
            status = (f"<span class='state bad fk-state'><span class=dot></span>"
                      f"{tr('That didn’t work: {reason}', reason=e(snapshot.get('reason') or ''))}</span>")
        return (f"<form method=post action=/settings class='panel flat card-sp' data-draft>{hidden(part='bot_name')}"
                f"<div class=ph><h2>{tr('Bot name in the chat')}</h2></div><div class=entries>"
                + nested(tr("Name"), tr("Instead of “serveradmin”. If it is taken, the bot uses “Name 2”. 3 to 30 "
                                       "characters."),
                        f"<input type=text name=bot_name maxlength=30 value='{e(name)}' placeholder=serveradmin>")
                + f"</div><div class='fk-footer u-p-footer u-mt-auto'>{status}</div></form>")

    def panels_card(self):
        panels = self.bot.s["panels"]
        lines = ""
        dialoge = ""
        for i, p in enumerate(panels):
            k = panel_short(p)
            user = sum(1 for x in self.bot.s["game_servers"] if x.get("control") == "panel" and x.get("panel") == p["id"])
            sid = f"sl-p{i}"
            lines += (f"<div class=entry><span class=fico>{li('server')}</span><div class=txt><b>{e(k['name'])}</b>"
                       f"<small>{e(k['host'])} · {tr('{n} game servers', n=user)}</small></div><div class=ctrl>"
                       + menu(k["name"], [drawer_link("/connection", sid, f"{li('pen')}{tr('Change')}", "k-link"),
                                           f"<button type=button class=danger data-dialog=dg-pweg{i}>{li('x')}{tr('Remove')}</button>"])
                       + "</div></div>")
            dialoge += dialog(f"dg-pweg{i}", tr("Remove panel {name}?", name=e(k["name"])),
                              tr("Game servers on it can then no longer be started and stopped."),
                              f"<label class=field><span>{tr('Your password')}</span><input type=password name=password required "
                              "autocomplete=current-password></label>", tr("Remove"), "/game-servers",
                              {"op": "delete_panel", "id": p["id"]}, red=True)
        blank = "" if panels else f"<p class='muted u-px20'>{tr('No panel connected yet.')}</p>"
        new = dialog("dg-panel", tr("Connect panel"), tr("Pterodactyl or Pelican. The bot checks right away "
                                                           "whether it answers."),
                     f"<label class=field><span>{tr('Name')}</span><input type=text name=name maxlength=24 required placeholder='{tr('e.g. Homelab')}'></label>"
                     f"<label class=field><span>{tr('Address')}</span><input type=text name=api_url maxlength=200 required "
                     "placeholder='https://panel.example.org'></label>"
                     f"<label class=field><span>{tr('Key')}</span><input type=password name=api_key maxlength=300 required "
                     f"autocomplete=off placeholder='ptlc_…'><small>{tr('In the panel under Account, API Credentials. The page never shows it again.')}"
                     "</small></label>", tr("Connect"), "/game-servers", {"op": "panel_new"})
        return (f"<section class='panel flat card-sp'><div class=ph><h2>{tr('Panels for game servers')}</h2>"
                f"<span class=count>{tr('{n} connected', n=len(panels))}</span></div>"
                ""
                f"<div class=entries>{lines}</div>{blank}"
                f"<div class='fk-footer u-p-footer u-mt-auto'><span class=fk-state>{tr('Changing needs your password.')}"
                f"</span><button type=button class=btn data-dialog=dg-panel>{li('plus')}Panel</button></div></section>"
                f"{new}{dialoge}")

    def panel_drawers(self, opened):
        drawers = []
        for i, p in enumerate(self.bot.s["panels"]):
            k = panel_short(p)
            sid = f"sl-p{i}"
            content = ("<div class=entries>"
                      + nested(tr("Address"), "", f"<input type=text name=api_url maxlength=200 value='{e(p.get('api_url') or '')}'>")
                      + nested(tr("New key"), tr("Leave empty to keep it (only with the same address). The page never shows it again."),
                              "<input type=password name=api_key maxlength=300 autocomplete=off placeholder='ptlc_…'>")
                      + nested(tr("Your password"), "", "<input type=password name=password required autocomplete=current-password>")
                      + "</div>")
            drawers.append(tray(sid, li("server"), k["name"], content, opened == sid, action="/game-servers",
                                     fields={"op": "change_panel", "id": p["id"]}, close_link="/connection"))
        return drawers

    # --- My account ---

    def account_page(self):
        k = self.account
        if k.get("admin"):
            may = tr("Everything, including settings and accounts.")
        else:
            may = ", ".join(tr(t) for r, t in PERMISSIONS if r in (k.get("permissions") or [])) or tr("View only.")
        with LOCK:
            others = sum(1 for s in SESSIONS.values() if s.get("name") == k.get("name") and s.get("snapshot") == k.get("snapshot")
                         and s.get("until", 0) > time.time()) - 1
        who = (f"<section class='panel flat card-sp'><div class=ph>{avatar(k['name'])}<h2>{e(k['name'])}</h2>"
               f"{pill('Admin' if k.get('admin') else tr('Friend'))}</div><div class=entries>"
               + entry(tr("You may"), e(may))
               + entry(tr("Other devices"), tr("1 more session with this account.") if others == 1 else
                       tr("{n} more sessions with this account.", n=max(others, 0)),
                       f"<form method=post action=/account>{hidden(op='logout_other')}<button class=btn"
                       f"{' disabled' if others <= 0 else ''}>{tr('Sign out others')}</button></form>")
               + self.ts_row()
               + self.language_rows()
               + f"</div><div class='fk-footer u-p-footer u-mt-auto'><span class=fk-state>{tr('A session expires after 12 hours.')}"
               f"</span><form method=post action=/logout><button class=btn>{li('out')}{tr('Sign out')}</button></form></div></section>")
        pw = (f"<form method=post action=/account class='panel flat card-sp'><div class=ph><h2>{tr('Change password')}</h2></div>"
              "<div class=entries>"
              + nested(tr("Current password"), "", "<input type=password name=old autocomplete=current-password required>")
              + nested(tr("New password"), tr("At least 12 characters. After that all other devices are signed out."),
                      "<input type=password name=new autocomplete=new-password minlength=12 maxlength=256 required>")
              + nested(tr("New password again"), "", "<input type=password name=new2 autocomplete=new-password minlength=12 maxlength=256 required>")
              + "</div><div class='fk-footer u-p-footer u-mt-auto u-jc-end'>"
                f"<button class='btn primary'>{tr('Change password')}</button></div></form>")
        return f"<div class=same2>{who}{pw}</div>{self.color_form()}{self.ts_dialoge()}"

    def language_rows(self):
        """My account: own language, for the admin also the bot's language (console, TeamSpeak, sign-in page)."""
        names = i18n.languages()
        bot = self.bot.s.get("language") or i18n.DEFAULT

        def choice(op, name, options, current, title):
            return (f"<form method=post action=/account class=language_picker>{hidden(op=op)}"
                    f"{dd(name, options, current, title, 's')}<button class=btn>{tr('Save')}</button></form>")

        own = [("", tr("Same as the bot ({name})", name=names.get(bot, bot)))] + sorted(names.items(), key=lambda x: x[1])
        lines = entry(tr("Language"), tr("Only for you, on every device."),
                       choice("language", "language", own, i18n.is_valid(self.account.get("language") or ""), tr("Language")))
        if self.is_admin():
            lines += entry(tr("Bot language"), tr("Console, TeamSpeak and sign-in page."),
                            choice("bot_language", "language", sorted(names.items(), key=lambda x: x[1]), bot, tr("Bot language")))
        return lines

    def ts_row(self):
        k = self.account
        if k.get("ts_uid"):
            return entry(tr("TeamSpeak"), tr("Linked with “{name}”. The code for “Forgot password” goes there.", name=e(k.get("ts_name") or "?")),
                         f"<form method=post action=/account data-question='{tr('Unlink from TeamSpeak?')}'>"
                         f"{hidden(op='ts_unlink')}<button class='btn quiet danger'>{tr('Unlink')}</button></form>")
        if self.ts_link_open():
            return entry(tr("TeamSpeak"), tr("Code sent. It is valid for 10 minutes."),
                         f"<button type=button class=btn data-dialog=dg-ts2>{tr('Enter code')}</button>"
                         f"<button type=button class='btn quiet' data-dialog=dg-ts>{tr('New code')}</button>")
        return entry(tr("TeamSpeak"), tr("With this, the code for “Forgot password” comes as a TS message."),
                     f"<button type=button class=btn data-dialog=dg-ts>{tr('Link')}</button>")

    def ts_link_open(self):
        """The linking code waiting in this session right now (or None)."""
        from .accounts import SESSIONS
        token, _ = self.session()
        link = (SESSIONS.get(token) or {}).get("ts_link") if token else None
        return link if link and link["until"] > time.time() else None

    def ts_dialoge(self):
        """Step 1: pick yourself among the people online. Step 2 (after sending): enter the code."""
        if self.account.get("ts_uid"):
            return ""
        link = self.ts_link_open()
        dialoge = ""
        if link:
            # Right after sending the dialog opens by itself, later via “Enter code”.
            first = not link.get("shown")
            link["shown"] = True
            dialoge = dialog("dg-ts2", tr("Enter code"), tr("We sent “{name}” a message in TeamSpeak.", name=e(link["name"])),
                          f"<label class=field><span>{tr('Code')}</span><input type=text name=code inputmode=numeric maxlength=6 "
                          "autocomplete=one-time-code required class=code-field></label>", tr("Link"), "/account",
                          {"op": "ts_confirm"}, instant=first)
        crowd = self.ts_people_online()
        if crowd:
            options = "".join(f"<option value={e(c)}>{e(n)}{' · ' + e(ch) if ch else ''}</option>" for c, n, ch in crowd)
            field = (f"<div class=field><span>{tr('This is me')}</span><select class='dd full' name=clid aria-label='{tr('This is me')}'>"
                    f"{options}</select><small>{tr('Not listed? Connect in TeamSpeak first.')}</small></div>")
        else:
            field = f"<p class=muted>{tr('Nobody is online right now. Connect in TeamSpeak first.')}</p>"
        return dialoge + dialog("dg-ts", tr("Link with TeamSpeak"), tr("Pick yourself among the people online. "
                                                                            "You get a code there."),
                                field, tr("Send code"), "/account", {"op": "ts_code"})
