"""
Bot → Twitch (click dummy v7): the streamers on the left, “+ Streamer” opens a dialog. On the right the access and the
announcement: the text right in the card (with save bar), where to and how often in the side drawer. Saved as before via
/settings (part=twitch_…).
"""

from .. import twitch
from ..helpers import find_channel
from .layout import avatar, e, li, pill, time_of_day, hidden
from .widgets import dd, drawer_link, open_param, entry, toggle_switch, tray, nested
from ..i18n import tr


class TwitchPages:
    """Part of the Website class (web/server.py)."""

    def twitch_page(self, d):
        if not d:
            return self.not_connected()
        s = self.bot.s
        tw = s["twitch"]
        data = self.bot.data.get("twitch") or {}
        snapshot = self.bot.twitch_state
        is_open = open_param(self.path)
        on = bool(tw.get("active"))
        if snapshot.get("error"):
            status = f"<span class='state bad'><span class=dot></span>{e(snapshot['error'])}</span>"
        elif snapshot.get("time"):
            status = f"<span class='state good'><span class=dot></span>{tr('checked at {time}', time=time_of_day(snapshot['time']))}</span>"
        else:
            status = f"<span class=state><span class=dot></span>{tr('not checked yet')}</span>"

        items = tw.get("streamer") or []
        cards = []
        for login in items:
            st = data.get(login) or {}
            if st.get("live"):
                since = twitch.start_time(st.get("since"))
                info = (f"<span class='dot bad'></span>{tr('live since {time}', time=time_of_day(since)) if since else 'live'} · "
                        f"{e(st.get('title') or '')}")
            else:
                info = "offline" if st else tr("not queried yet")
            menu = (f"<details class='k-menu menu'><summary class='ibtn without' aria-label='{tr('More about {name}', name=e(login))}'>{li('dots')}"
                     f"</summary><div class=k-pop><a class=k-link href='https://twitch.tv/{e(login)}' target=_blank "
                     f"rel='noopener noreferrer'>{li('right')}{tr('View on Twitch')}</a>"
                     f"<form method=post action=/settings data-question='{tr('Remove {name}?', name=e(login))}'>"
                     f"{hidden(part='twitch_streamer', gone=login)}<button class=danger>{li('x')}{tr('Remove')}</button></form>"
                     f"</div></details>")
            cards.append(f"<li class=gap></li><li class='kkarte streamer'>{avatar(login)}<div class=lp-nm>"
                          f"<b>{e(login)}</b><small>{info}</small></div>{menu}</li>")
        blank = ("" if items else "<p class='muted u-p-empty u-m0'>"
                + tr("No streamers yet. “+ Streamer” adds the first one.") + "</p>")
        full = len(items) >= twitch.STREAMER_MAX
        plus = f"<button type=button class=btn data-dialog=dg-streamer{' disabled' if full else ''}>{li('plus')}Streamer</button>"
        streamer = (f"<section class='panel flat'><div class=ph><h2>Streamer</h2><span class=count>"
                    f"{tr('{n} of {max} · every {seconds} seconds', n=len(items), max=twitch.STREAMER_MAX, seconds=e(tw.get('interval') or 90))}</span></div>"
                    f"<ol class=kliste>{''.join(cards)}</ol>{blank}"
                    f"<div class='fk-footer u-p-footer'><span class=fk-state>"
                    f"{tr('Whoever is live already gets announced on the next stream.')}</span>{plus}</div></section>")
        dialog = (f"<dialog class=confirm id=dg-streamer aria-labelledby=dg-streamer-t><form method=post "
                  f"action=/settings>{hidden(part='twitch_streamer')}<div class=b-content>"
                  f"<h2 id=dg-streamer-t>{tr('Add streamer')}</h2>"
                  f"<p>{tr('The bot announces in TeamSpeak as soon as this channel goes live on Twitch.')}</p>"
                  f"<label class=field><span>{tr('Twitch name or link')}</span><input type=text name=new "
                  f"maxlength=100 required autocomplete=off spellcheck=false placeholder='{tr('e.g. twitch.tv/name')}'></label></div>"
                  f"<div class=b-footer><button type=button class='btn quiet' data-dialog-close>{tr('Cancel')}</button>"
                  f"<button class='btn primary'>{tr('Add')}</button></div></form></dialog>")

        has_secret = bool(str(tw.get("client_secret") or "").strip())
        entered = bool(str(tw.get("client_id") or "").strip()) and has_secret
        access = (f"<section class='panel flat' data-drawer-card=sl-access><div class=ph><h2>{tr('Access to Twitch')}</h2>"
                  + (pill(tr("entered"), "ok") if entered else pill(tr("missing"), "warn")) + "</div><div class=entries>"
                  + entry(tr("Client ID and secret"), tr("From dev.twitch.tv. The secret is secret and never shown "
                                                         "again."),
                          drawer_link("/twitch", "sl-access", tr("Change"))) + "</div></section>")

        if tw.get("target") == "most":
            target_text = tr("To the channel with the most people")
        else:
            target_text = tr("To the chat of “{name}”", name=e(tw.get("channel") or "?"))
        template = str(tw.get("text") or "")
        example = next(iter(items), "streamer")
        sample = data.get(example) or {}
        stream = {"user_name": sample.get("name") or example, "title": sample.get("title") or tr("Cozy evening with you"),
                  "game_name": sample.get("game") or "Just Chatting"}
        preview = twitch.notice(template, example, stream)
        sender = str(tw.get("name") or "").strip() or s.get("bot_name") or "serveradmin"
        values = {"name": twitch.without_bbcode(stream["user_name"], 40), "title": twitch.without_bbcode(stream["title"], 200),
                 "game": twitch.without_bbcode(stream["game_name"], 60), "link": f"https://twitch.tv/{example}"}
        data_attr = " ".join(f"data-{k}='{e(v)}'" for k, v in values.items())
        insert = "".join(f"<button type=button class=insert data-insert='{{{k}}}' data-target=tw-text>{{{k}}}</button>"
                         for k in values)
        notice = (f"<form method=post action=/settings class='panel flat' data-draft data-drawer-card=sl-notice>"
                   f"{hidden(part='twitch_text')}<div class=ph><h2>{tr('Announcement')}</h2>{status}</div><div class=entries>"
                   + entry(tr("Where"), target_text, drawer_link("/twitch", "sl-notice", tr("Settings")))
                   + nested(tr("Text"), "", f"<textarea id=tw-text name=text maxlength=500 data-preview=tw-preview>{e(template)}</textarea>"
                           f"<div class=insert-row><span class=dim>{tr('Insert:')}</span>{insert}</div>"
                           f"<div class=chat><span class=dim>{tr('This is how it looks in the chat')}</span><div class=z><b>{e(sender)}:</b> "
                           f"<span id=tw-preview {data_attr}>{e(preview)}</span></div></div>"
                           f"<div><button type=submit class=btn form=twitchtest>{li('send')}{tr('Send test announcement')}</button></div>")
                   + "</div></form>"
                   f"<form id=twitchtest method=post action=/settings>{hidden(part='twitch_test')}</form>")
        word = tr("Turn off Twitch announcements") if on else tr("Turn on Twitch announcements")
        toggle = (f"<form method=post action=/settings class='fast tw-switch'>{hidden(part='twitch_toggle')}"
                  f"<span class=dim>{tr('Announcements on') if on else tr('Announcements off')}</span><button class='toggle_switch button' name=active "
                  f"value={'0' if on else '1'} aria-pressed={'true' if on else 'false'} aria-label='{word}'>"
                  f"<span class=track></span></button></form>")
        drawers = (self.twitch_access_drawer(is_open == "sl-access", has_secret)
                   + self.twitch_notice_drawer(d, is_open == "sl-notice"))
        return (f"{toggle}<div class=same data-flip>{streamer}<div class=column>{access}{notice}</div></div>"
                f"{dialog}{drawers}")

    def twitch_access_drawer(self, opened, has_secret):
        tw = self.bot.s["twitch"]
        secret_help = (tr("Is saved. Leave empty to keep it.") if has_secret
                        else tr("Secret, don't show it in chats or screenshots."))
        content = ("<div class=entries>"
                  + nested(tr("Client ID"), tr("From dev.twitch.tv/console."),
                          f"<input type=text name=client_id maxlength=64 autocomplete=off spellcheck=false "
                          f"value='{e(tw.get('client_id') or '')}'>")
                  + nested(tr("Client secret"), secret_help,
                          f"<input type=password name=client_secret maxlength=64 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unchanged') + chr(39) if has_secret else ''}>")
                  + "</div>")
        return tray("sl-access", li("lock"), tr("Access to Twitch"), content, opened,
                         fields={"part": "twitch_access", "drawer": "sl-access"}, close_link="/twitch")

    def twitch_notice_drawer(self, d, opened):
        s = self.bot.s
        tw = s["twitch"]
        channels = d["channels"]
        paths = self.paths(channels)
        options, current = self.channel_options(channels, tw.get("channel"))
        off = {find_channel(channels, p) for p in tw.get("most_exemptions") or []}
        off_chips = "<div class=lchips>" + "".join(
            f"<label class=lchip><input type=checkbox name=most_exemptions value='{e(p)}'{' checked' if c in off else ''}>"
            f"{e(p)}</label>" for c, p in paths.items()) + "</div>"
        content = ("<div class=entries>"
                  + entry(tr("Where"), tr("“Most people” only counts real people, no bots."),
                          dd("target", [("channel", tr("Fixed channel")), ("most", tr("Most people"))],
                             "most" if tw.get("target") == "most" else "channel", tr("Where")))
                  + entry(tr("Fixed channel"), tr("Without a password. The fallback for “most people”."),
                          dd("channel", options, current, tr("Fixed channel")))
                  + entry(tr("When nobody is around"), tr("Only with “most people”."),
                          dd("fallback", [("channel", tr("To the fixed channel")), ("nothing", tr("Don't announce"))],
                             "nothing" if tw.get("fallback") == "nothing" else "channel", tr("When nobody is around")))
                  + entry(tr("Skip the AFK channel"), tr("With “most people”."),
                          toggle_switch("most_without_afk", tw.get("most_without_afk", True), tr("Skip the AFK channel")))
                  + nested(tr("Skip these channels"), tr("The bot skips channels with a password and full ones "
                                                             "anyway."), off_chips)
                  + nested(tr("Sender name"), tr("This is how the announcement appears in the chat, e.g. “Twitch”."),
                          f"<input type=text name=name maxlength=30 value='{e(tw.get('name') or '')}' "
                          f"placeholder='{e(s.get('bot_name') or 'serveradmin')}'>")
                  + entry(tr("Check every"), tr("Seconds, {min} to {max}.", min=twitch.INTERVAL_MIN, max=twitch.INTERVAL_MAX),
                          f"<input type=number name=interval min={twitch.INTERVAL_MIN} max={twitch.INTERVAL_MAX} "
                          f"value='{e(tw.get('interval') or 90)}' class='u-w100'>")
                  + "</div>")
        return tray("sl-notice", li("funk"), tr("Announcement"), content, opened,
                         fields={"part": "twitch_options", "drawer": "sl-notice"}, close_link="/twitch")
