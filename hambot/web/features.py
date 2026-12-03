"""
Bot → Features and Bot → Music bot (click dummy v7): cards of equal height with a switch, “Configure” opens the side
drawer on the right with all settings. Saved as before via /settings (part=…).
"""

import collections

from ..common import minutes
from ..helpers import channel_ref, find_channel
from ..permissions import OWNER_GROUP, OWNER_PERMISSIONS
from .layout import e, li, pill, hidden
from .widgets import chips, dd, drawer_link, open_param, entry, toggle_switch, tray, stepper, nested
from ..i18n import tr

PANDA_URL = "https://github.com/KaanBahaSever/panda"


class FeaturesPages:
    """Part of the Website class (web/server.py). Replaces the expanding tiles."""

    def channel_options(self, channels, current, empty_text=""):
        """Options for the dropdown: path as value (that is how the bot stores channels), plus a missing old value."""
        paths = self.paths(channels)
        cid = find_channel(channels, current)
        options = [(p, p) for p in paths.values()]
        if not str(current or "").strip():
            options.insert(0, ("", empty_text or tr("Please choose")))
            return options, ""
        if cid is None:
            options.insert(0, (current, tr("{name} (not found)", name=current)))
            return options, current
        return options, paths.get(cid, current)

    def toggle_form(self, part, title, on):
        """The switch on the card: its own small form, works right away."""
        word = tr("Turn off {name}", name=title) if on else tr("Turn on {name}", name=title)
        return (f"<form method=post action=/settings class=fast>{hidden(part='toggle', op=part)}"
                f"<button class='toggle_switch button' name=active value={'0' if on else '1'} aria-pressed={'true' if on else 'false'} "
                f"title='{word}' aria-label='{word}'><span class=track></span></button></form>")

    def fkarte(self, part, ic, title, on, text, snapshot, sid=None, link=None):
        button = (f"<a class=btn href='{link}'>{tr('Open')}{li('right')}</a>" if link else
                 drawer_link("/features", sid, tr("Settings")))
        toggle = self.toggle_form(part, title, on) if not link else ""
        return (f"<article class='panel fkarte{' on' if on else ''}' data-drawer-card='{sid or ''}'>"
                f"<div class=fk-head><span class=fico>{li(ic)}</span><b>{title}</b>{toggle}</div><p>{text}</p>"
                f"<div class=fk-footer>{pill(tr('On'), 'ok') if on else pill(tr('Off'))}<span class=fk-state>{snapshot}</span>{button}</div></article>")

    def features_page(self, d):
        if not d:
            return self.not_connected()
        s = self.bot.s
        is_open = open_param(self.path)
        a, b, rm, nc, m, rg = s["afk"], s["welcome"], s["rooms"], s["new_channels"], s["music_bot"], s["ranks"]
        if not minutes(a.get("minutes")) and not minutes(a.get("away_minutes")):
            afk_state = tr("no time set")
        else:
            afk_state = " · ".join(x for x in (
                tr("after {n} min silent", n=f"{minutes(a.get('minutes')):g}") if minutes(a.get("minutes")) else "",
                tr("away after {n} min", n=f"{minutes(a.get('away_minutes')):g}") if minutes(a.get("away_minutes")) else "") if x)
        text = str(b.get("text") or "").strip()
        greeting_state = (tr("“{text}”", text=e(text[:28]) + ('…' if len(text) > 28 else '')) if text else
                          tr("no text yet"))
        rooms_open = len(self.bot.data["rooms"])
        cards = [
            self.fkarte("afk", "moon", tr("AFK mover"), a.get("active"),
                        tr("Moves idle people to the AFK channel and brings them back."), afk_state, "sl-afk"),
            self.fkarte("welcome", "message", tr("Welcome message"), b.get("active"),
                        tr("Sends everyone who joins a message."), greeting_state, "sl-welcome"),
            self.fkarte("rooms", "door", tr("Own rooms"), rm.get("active"),
                        tr("Own room via a button channel, deleted when empty."),
                        tr("1 room open") if rooms_open == 1 else tr("{n} rooms open", n=rooms_open), "sl-rooms"),
            self.fkarte("new_channels", "folder", tr("New channels"), nc.get("active"),
                        tr("Sets up new channels once the way you want."),
                        tr("Join: {join} · Upload: {upload}", join=tr("admins only") if nc.get("join") == "admins" else tr("everyone"),
                           upload=tr("everyone") if nc.get("upload") in ("everyone", "alle") else tr("admins only")), "sl-new"),
            self.fkarte("music_bot", "music", tr("Music bot rules"), m.get("active"),
                        tr("Brings it back when it is alone or plays nothing."),
                        tr("Home: {place}", place=e(m.get("home_channel") or tr("not chosen yet"))), link="/music-bot"),
            self.fkarte("ranks", "rank", tr("Ranks"), rg.get("active"), tr("Gives ranks by online time, with badges."),
                        tr("{n} ranks", n=len(rg.get("levels") or [])), link="/ranks"),
        ]
        drawers = (self.afk_drawer(d, is_open == "sl-afk") + self.greeting_drawer(is_open == "sl-welcome")
                   + self.rooms_drawer(d, is_open == "sl-rooms") + self.new_drawer(is_open == "sl-new"))
        return ("<p class=hint>" + tr("What the bot does on its own. The switch works right away, “Settings” opens "
                                      "the details on the right.")
                + f"</p><div class=fcards data-flip>{''.join(cards)}</div>{drawers}")

    # --- Side drawers ---

    def afk_drawer(self, d, opened):
        s = self.bot.s
        a = s["afk"]
        channels = d["channels"]
        options, current = self.channel_options(channels, a.get("channel"))
        groups = [(g.get("name", ""), g.get("name", "")) for g in d["groups"] if g.get("name", "") != s["bot_group"]]
        paths = self.paths(channels)
        exempt_c = {find_channel(channels, p) for p in a.get("exempt_channels") or []}
        channel_chips = "<div class=lchips>" + "".join(
            f"<label class=lchip><input type=checkbox name=exempt_channels value='{e(p)}'{' checked' if c in exempt_c else ''}>"
            f"{e(p)}</label>" for c, p in paths.items()) + "</div>"
        content = ("<div class=entries>"
                  + entry(tr("AFK after"), tr("Minutes without talking or writing. 0 means never."),
                          stepper("minutes", minutes(a.get("minutes")), tr("Minutes until AFK")))
                  + entry(tr("When away or sound off"), tr("Minutes with status “away” or speakers off. 0 means "
                                                              "never."),
                          stepper("away_minutes", minutes(a.get("away_minutes")), tr("Minutes when away")))
                  + entry(tr("AFK channel"), "", dd("channel", options, current, tr("AFK channel")))
                  + entry(tr("Bring back"), tr("As soon as someone talks or writes again."),
                          toggle_switch("bring_back", a.get("bring_back"), tr("Bring back")))
                  + entry(tr("Leave the music bot alone"), "", toggle_switch("music_bot_exempt", a.get("music_bot_exempt"), tr("Leave the music bot alone")))
                  + nested(tr("Message after moving"), tr("Empty means no message."),
                          f"<textarea name=message maxlength=1000>{e(a.get('message') or '')}</textarea>")
                  + nested(tr("Never move these groups"), tr("The group “{name}” stays where it is anyway.", name=e(s["bot_group"])),
                          chips("exempt_groups", groups, a.get("exempt_groups")))
                  + nested(tr("Never move in these channels"), "", channel_chips) + "</div>")
        fields = {"part": "afk", "drawer": "sl-afk"}
        if a.get("active"):
            fields["active"] = "on"
        return tray("sl-afk", li("moon"), tr("AFK mover"), content, opened, fields=fields, close_link="/features")

    def greeting_drawer(self, opened):
        b = self.bot.s["welcome"]
        example = str(b.get("text") or "").replace("{name}", "Lea").replace("{online}", "7")
        content = ("<div class=entries>"
                  + nested(tr("Text"), tr("Sent as a private message as soon as someone joins the server."),
                          f"<textarea id=welcome-text name=text maxlength=1000 data-preview=greeting-preview>{e(b.get('text') or '')}</textarea>"
                          f"<div class=insert-row><span class=dim>{tr('Insert:')}</span>"
                          "<button type=button class=insert data-insert='{name}' data-target=welcome-text>{name}</button>"
                          "<button type=button class=insert data-insert='{online}' data-target=welcome-text>{online}</button></div>"
                          f"<div class=chat><span class=dim>{tr('This is how it looks in the chat')}</span><div class=z><b>Bot:</b> "
                          f"<span id=greeting-preview data-name=Lea data-online=7>{e(example)}</span></div></div>")
                  + "</div>")
        fields = {"part": "welcome", "drawer": "sl-welcome"}
        if b.get("active"):
            fields["active"] = "on"
        return tray("sl-welcome", li("message"), tr("Welcome message"), content, opened, fields=fields, close_link="/features")

    def rooms_drawer(self, d, opened):
        s = self.bot.s
        rm, rg = s["rooms"], s["ranks"]
        channels = d["channels"]
        paths = self.paths(channels)
        running = self.bot.data["rooms"]
        button = channel_ref(channels, rm.get("button_cid"))
        top = rm.get("parent") == ""
        parent = "0" if top else find_channel(channels, rm.get("parent"))
        parent_opt = [("0", tr("Top level"))] + [(p, p) for c, p in paths.items() if c != button and c not in running]
        parent_value = "0" if top else paths.get(parent, rm.get("parent") or "")
        if parent is None and rm.get("parent"):
            parent_opt.insert(0, (rm.get("parent"), tr("{name} (not found)", name=rm.get("parent"))))
        owner = chips("owner_may", [(k, tr(t)) for k, t, _ in OWNER_PERMISSIONS], rm.get("owner_may"))
        groups = [(g.get("name", ""), g.get("name", "")) for g in d["groups"]
                   if g.get("name", "") != s["bot_group"] and g["sgid"] not in self.rank_icons()]
        min_rank = str(rm.get("min_rank") or "")
        rank_opt = [("", tr("No rank"))] + [(str(st.get("name", "")), f"{st.get('name', '')} ({minutes(st.get('hours')):g} h)")
                                          for st in rg.get("levels") or []]
        if min_rank and min_rank not in [w for w, _ in rank_opt]:
            rank_opt.insert(1, (min_rank, tr("{name} (not found)", name=min_rank)))
        inside = collections.Counter(c["cid"] for c in d["clients"])
        items = "".join(f"<li>{e(r.get('title', ''))}<span class=muted>&nbsp;{tr('by {name}, {n} inside', name=e(r.get('name', '')), n=inside[cid])}</span></li>"
                        for cid, r in running.items())
        content = ("<div class=entries>"
                  + entry(tr("Button channel is under"), tr("The rooms are created inside it as subchannels."),
                          dd("parent", parent_opt, parent_value, tr("Button channel is under")))
                  + nested(tr("Name of the button channel"), "", f"<input type=text name=button maxlength=40 value='{e(rm.get('button') or '')}'>")
                  + nested(tr("Room name"), tr("{name} becomes the name: “Lea's room”."),
                          f"<input type=text name=name maxlength=40 value='{e(rm.get('name') or '')}'>")
                  + entry(tr("Delete when empty for"), tr("Minutes, at least 1."),
                          stepper("empty_minutes", minutes(rm.get("empty_minutes")), tr("Minutes until deletion"), "1"))
                  + nested(tr("The owner may do this in their room"), tr("They get the channel group “{name}” there.", name=tr(OWNER_GROUP)), owner)
                  + nested(tr("Who may create a room"), tr("Nothing picked and no rank means: everyone."),
                          chips("allowed_groups", groups, rm.get("allowed_groups")))
                  + entry(tr("Or from rank"), tr("Applies to this and all higher ranks."), dd("min_rank", rank_opt, min_rank, tr("From rank")))
                  + nested(tr("Open right now"), "", f"<ul class=rules>{items}</ul>" if items else f"<p class='muted u-m0'>{tr('No own room open.')}</p>")
                  + "</div>")
        fields = {"part": "rooms", "drawer": "sl-rooms"}
        if rm.get("active"):
            fields["active"] = "on"
        return tray("sl-rooms", li("door"), tr("Own rooms"), content, opened, fields=fields, close_link="/features")

    def new_drawer(self, opened):
        nc = self.bot.s["new_channels"]
        content = ("<div class=entries>"
                  + entry(tr("Who may join"), tr("Admins only: groups that may go everywhere."),
                          dd("join", [("everyone", tr("All")), ("admins", tr("Admins only"))], nc.get("join") or "everyone", tr("Who may join")))
                  + entry(tr("Who may upload"), tr("There is the upload channel for uploading."),
                          dd("upload", [("admins", tr("Admins only")), ("everyone", tr("All"))], nc.get("upload") or "admins", tr("Who may upload")))
                  + "<p class=footnote>" + tr("Only for new channels. You change existing ones under Channels → "
                                              "Permissions.") + "</p></div>")
        fields = {"part": "new_channels", "drawer": "sl-new"}
        if nc.get("active"):
            fields["active"] = "on"
        return tray("sl-new", li("folder"), tr("New channels"), content, opened, fields=fields, close_link="/features")

    # --- Bot → Music bot ---

    def music_bot_page(self, d):
        bot = self.bot
        m = bot.s["music_bot"]
        music = bot.music
        paths = self.paths(d["channels"]) if d else {}
        home = find_channel(d["channels"], m.get("home_channel")) if d else None
        address = str(m.get("interface") or "").strip()
        if not address.lower().startswith(("http://", "https://")):
            address = ""
        if music:
            css_class, status = ("good", tr("on the server"))
            title = e(music["title"]) if music["title"] else tr("Nothing is playing")
            place = e(paths.get(music["cid"], "?"))
            listeners = [c.get("client_nickname", "") for c in d["clients"] if c["cid"] == music["cid"] and bot.is_human(c)] if d else []
            listen = str(len(listeners)) if listeners else tr("nobody")
        else:
            css_class, status = "bad", tr("not on the server")
            title, place, listen = "–", "–", "–"
        buttons = []
        if address:
            buttons.append(f"<a class=btn href='{e(address)}' target=_blank rel='noopener noreferrer'>{tr('Open interface')}{li('right')}</a>")
        else:
            buttons.append(f"<button class=btn disabled title='{tr('Address missing in the settings')}'>{tr('Open interface')}</button>")
        if self.may("music_bot"):
            at_home = bool(music and music["cid"] == home)
            off = f" disabled title='{tr('Is already there')}'" if at_home else (f" disabled title='{tr('Not on the server')}'" if not music else "")
            buttons.append(f"<form method=post action=/action>{hidden(op='fetch_music_bot')}"
                           f"<button class=btn{off}>{tr('Back to {place}', place=e(m.get('home_channel') or '?'))}</button></form>")
        kv = "".join(f"<div><span class=dim>{k}</span><b>{v}</b></div>" for k, v in
                     ((tr("Playing"), title), (tr("Is in"), place), (tr("Listeners"), listen), (tr("Home"), e(m.get("home_channel") or "?"))))
        now = (f"<section class='panel flat card-sp'><div class=ph><h2>{tr('Now')}</h2><span class='state {css_class}'><span class=dot></span>"
                 f"{status}</span></div><div class=kv>{kv}</div><div class=button_row2>{''.join(buttons)}</div>"
                 f"<p class='footnote dim'>{tr('You control the music in its own interface.')}</p></section>")
        home_cid = e(m.get("home_channel") or "?")
        on = m.get("active")
        afk = bot.s["afk"]
        rules = []
        if minutes(m.get("alone_minutes")):
            rules.append((on, tr("Back to {place} when it has been alone for {n} minutes", place=home_cid, n=f"{minutes(m.get('alone_minutes')):g}")))
        if minutes(m.get("without_music_minutes")):
            rules.append((on, tr("Back to {place} when no music has played for {n} minutes", place=home_cid, n=f"{minutes(m.get('without_music_minutes')):g}")))
        rules.append((bool(afk.get("music_bot_exempt") or not afk.get("active")), tr("The AFK mover always leaves it alone")))
        song = str(m.get("song_channel_id") or "0")
        rules.append((song != "0", tr("A channel shows the current song")))
        lines = "".join(f"<div class=entry><span class='rule{' on' if ok else ''}'>{li('tick' if ok else 'x')}</span>"
                         f"<div class=txt>{t}</div></div>" for ok, t in rules)
        admin = self.is_admin() and d
        head_switch = self.toggle_form("music_bot", tr("Music bot rules"), on) if admin else (pill(tr("on"), "ok") if on else pill(tr("off")))
        footer = (f"<div class='fk-footer u-p-footer'><span class=fk-state>"
                f"{tr('Music bot: “{name}” · Home: {place}', name=e(m.get('name') or '?'), place=home_cid)}</span>{drawer_link('/music-bot', 'sl-music', tr('Settings'))}</div>" if admin else "")
        rule_card = (f"<section class='panel flat card-sp' data-drawer-card=sl-music><div class=ph><h2>{tr('What the bot does with it')}</h2>"
                       f"<span class='u-ml-auto'>{head_switch}</span></div><div class=entries>{lines}</div>{footer}</section>")
        drawer = self.music_drawer(d, open_param(self.path) == "sl-music") if admin else ""
        intro = ("<p class=hint>" + tr("The bot plays no music itself. It looks after your music bot: it brings it home when "
                                       "it is alone or nothing plays, and shows here what is running. You control the "
                                       "music in the music bot itself.") + "</p>")
        if not str(m.get("name") or "").strip():
            # Not set up yet: no empty status cards that look as if a music bot existed, only the way to set one up.
            # data-flip: script.js starts the drawer at the height of this area (otherwise it would hang at the top).
            return f"<div data-flip>{self.panda_card(self.is_admin(), setup=True, connected=bool(d))}</div>{drawer}"
        # Panda always below: the drawer opens next to the rule card, so that card has to stay at the top.
        return f"{intro}<div class=same2 data-flip>{now}{rule_card}</div>{self.panda_card(self.is_admin(), connected=bool(d))}{drawer}"

    def panda_card(self, admin, setup=False, connected=True):
        """
        Panda (Kaan Baha Sever's music bot) as the recommended music bot. Only a hint and a link: the bot never
        controls Panda, the music stays in Panda's own interface. With setup=True it is the whole page as long as no
        music bot is set up (then the drawer opens next to it). The settings drawer only exists while the bot is
        connected (it needs the channels), so without a connection admins get the steps but no button for it.
        """
        github = (f"<a class=btn href='{PANDA_URL}' target=_blank rel='noopener noreferrer'>{tr('Panda on GitHub')}"
                  f"{li('up')}</a>")
        if admin:
            items = [tr("Install Panda (guide on GitHub) and connect it to your TeamSpeak under Settings → Connection.")] if setup else []
            items += [
                tr("In Panda: let it show the current song in the name of a channel. Panda needs the permission "
                   "b_channel_modify_name for it."),
                tr("In TS6Hambot: Panda's name, its home, the same channel as “Channel with the title” and the "
                   "address of Panda's interface."),
                tr("Panda has its own AFK mover too. Turn on only one of the two, otherwise they get in each other's way."),
            ]
            button = ("" if not connected else drawer_link("/music-bot", "sl-music", tr("Set up"), "btn primary") if setup
                      else drawer_link("/music-bot", "sl-music", tr("Settings")))
            steps = ("<div class=entries>"
                     + "".join(f"<div class=entry><span class='rule num'>{n}</span><div class=txt>{t}</div></div>"
                               for n, t in enumerate(items, 1))
                     + f"</div><div class=button_row2>{button}{github}</div>")
        else:
            steps = f"<div class=button_row2>{github}</div>"
        if setup:
            title, by = tr("No music bot set up yet"), tr("Recommended: Panda by Kaan Baha Sever")
            text = tr("TS6Hambot brings no music bot of its own. It looks after one that runs on your TeamSpeak: it "
                      "brings it home when it is alone or nothing plays, and shows here what is running. Panda fits "
                      "best: free, open source and made for TeamSpeak 6.")
            if not admin:
                text += " " + tr("An admin can set it up here.")
            elif not connected:
                text += " " + tr("Setting it up works as soon as the bot is connected to the TS server.")
            foot = tr("Another music bot works too, the bot only needs its name. Panda is its own project: TS6Hambot "
                      "only links to it and never controls it.")
        else:
            title, by = "Panda", tr("Music bot by Kaan Baha Sever")
            text = tr("Free and open source music bot for TeamSpeak 6. Songs, playlists, radio and who may do what: all of that stays in Panda.")
            foot = tr("Panda is its own project. TS6Hambot only links to it and never controls it.")
        anchor = " data-drawer-card=sl-music" if setup else ""
        return (f"<section class='panel flat card-sp panda'{anchor}><div class=ph><span class=fico>{li('music')}</span>"
                f"<h2>{title}</h2><span class=dim>{by}</span></div><p class=panda-text>{text}</p>"
                f"{steps}<p class='footnote dim'>{foot}</p></section>")

    def music_drawer(self, d, opened):
        m = self.bot.s["music_bot"]
        channels = d["channels"]
        paths = self.paths(channels)
        options, current = self.channel_options(channels, m.get("home_channel"))
        song = str(m.get("song_channel_id") or "0")
        song_opt = [("0", tr("None"))] + [(c, p) for c, p in paths.items()]
        content = ("<div class=entries>"
                  + nested(tr("Name of the music bot"), tr("Part of the name is enough."),
                          f"<input type=text name=name maxlength=100 value='{e(m.get('name') or '')}'>")
                  + entry(tr("Home"), tr("The bot brings it back here."), dd("home_channel", options, current, tr("Home")))
                  + entry(tr("Back when alone"), tr("Minutes without listeners. 0 means never."),
                          stepper("alone_minutes", minutes(m.get("alone_minutes")), tr("Minutes alone")))
                  + entry(tr("Back when no music"), tr("Minutes without a song. 0 means never."),
                          stepper("without_music_minutes", minutes(m.get("without_music_minutes")), tr("Minutes without music")))
                  + entry(tr("Channel with the title"), tr("The music bot renames it to the current song."),
                          dd("song_channel_id", song_opt, song, tr("Channel with the title")))
                  + entry(tr("Sign for “playing”"), tr("Shown before the title while music is playing."),
                          f"<input type=text name=playing_symbol maxlength=10 value='{e(m.get('playing_symbol') or '')}' class='u-w80'>")
                  + nested(tr("Address of its interface"), tr("For the “Open interface” button."),
                          f"<input type=text name=interface maxlength=300 value='{e(m.get('interface') or '')}' placeholder='https://…'>")
                  + "</div>")
        fields = {"part": "music_bot", "drawer": "sl-music"}
        if m.get("active"):
            fields["active"] = "on"
        return tray("sl-music", li("music"), tr("Music bot"), content, opened, fields=fields, close_link="/music-bot")
