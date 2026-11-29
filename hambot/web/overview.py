"""Übersicht, Statistik und Aktivität."""

import collections
import time

from ..common import EVENTS, minutes
from ..helpers import afk_channel
from .layout import avatar, CHANNEL_ICONS, e, icon, icon_for, tile, li, MONTHS, pill, dots_drawer, time_of_day, hidden
from ..i18n import mark, tr, tr_bot


def beginnt(text, word):
    """Ob ein Ereignis mit diesem Wort anfängt, auf Deutsch oder in der Sprache des Bots (so stehen sie im Log)."""
    return text.startswith(word) or text.startswith(tr_bot(word))


def ends(text, sentence):
    """Wie beginnt, für Sätze wie „{name} ist gekommen.“: verglichen wird das Ende nach dem letzten Platzhalter."""
    return any(text.endswith(s.rsplit("}", 1)[-1]) for s in {sentence, tr_bot(sentence)})


def event_kind(text):
    """Grobe Art eines Ereignisses für den Filter unter Aktivität."""
    if beginnt(text, mark("Website")):
        return "web"
    if beginnt(text, "AFK"):
        return "afk"
    if ends(text, mark("{name} joined.")) or ends(text, mark("{name} left.")):
        return "crowd"
    return "bot"


class OverviewPages:
    """Übersicht, Statistik und Aktivität. Teil der Klasse Webseite (web/server.py)."""

    def overview(self, d):
        peak = self.peak()
        up = (f"<span class=count>{tr('Peak {n} at {time}', n=peak[1], time=time_of_day(peak[0]))}</span>"
                if peak else "")
        history = (f"<section class=panel><div class=ph><h2>{tr('Online today')}</h2>{up}</div>"
                   f"{self.history_chart()}</section>")
        games = (f"<section class=panel><div class=ph><h2>Spieleserver</h2></div>"
                  f"<div class=scroll>{self.games_short()}</div></section>")
        log_part = (f"<section class=panel><div class=ph><h2>{tr('Latest events')}</h2>"
                    f"<a class='btn small' href=/activity>{tr('Full log')}{li('right')}</a></div>"
                    f"<div class=scroll>{self.event_list(6)}</div></section>")
        if d:
            humans = sum(1 for c in d['clients'] if self.bot.is_human(c))
            present = (f"<section class='panel here'><div class=ph><h2>{tr('Who is here')}</h2>{pill(tr('{n} online', n=humans), 'accent')}</div>"
                  f"<div class=scroll>{self.who_is_here(d)}</div><a class=more href=/channels>{tr('All channels and actions')}</a></section>")
            kpis = self.kpis(d)
        else:
            present, kpis = self.not_connected(), ""
        return (f"{kpis}<div class=two-one>{history}{present}</div>"
                f"<div class=two-one>{log_part}{games}</div>")

    def kpis(self, d):
        bot = self.bot
        humans = [c for c in d["clients"] if bot.is_human(c)]
        slots = d["slots"]
        share = len(humans) * 100 / slots if slots else 0
        afk_cid = afk_channel(d["channels"], bot.s["afk"].get("channel"))
        in_afk = sum(1 for c in humans if c["cid"] == afk_cid)
        names = {c["cid"]: c.get("channel_name", "") for c in d["channels"]}

        music = bot.music
        if music:
            music_big = tr("Playing") if music["title"] else tr("Paused")
            music_sub = music["title"] or tr("waiting in {cid}", cid=names.get(music['cid'], '?'))
        else:
            music_big, music_sub = "Offline", tr("not on the server")

        games = [bot.games.get(str(s.get("name") or "Server")) for s in bot.s["game_servers"]]
        run = sum(1 for i in games if i and i.get("condition") == "online")
        players = sum(i["online"] for i in games if i and i.get("online"))
        peak = self.peak()

        if not bot.s["afk"].get("active"):
            afk_sub = tr("AFK mover is off")
        elif minutes(bot.s["afk"].get("minutes")):
            afk_sub = tr("AFK mover on · after {n} min", n=f"{minutes(bot.s['afk'].get('minutes')):g}")
        else:
            afk_sub = tr("only when away or sound off")
        online = f"{len(humans)}<small> / {tr('{n} slots', n=slots)}</small>" if slots else str(len(humans))
        # Die Leiste zeigt nur, wie voll der Server ist. Der Höchststand steht als Text darunter, ein Schild auf der
        # Leiste würde ihren gefüllten Teil verdecken.
        drawer = dots_drawer(share)
        nested = tr("without bots · peak {peak}", peak=peak[1]) if peak else tr("People on the server, without bots")
        return "<div class='kpis u-n5'>" + "".join([
            tile(tr("Online"), online, nested, drawer, light=True),
            tile(tr("In AFK"), str(in_afk), e(afk_sub)),
            tile(tr("Music bot"), e(music_big), e(music_sub), link="/music-bot"),
            tile(tr("Game servers"), f"{run}<small> / {tr('{n} running', n=len(games))}</small>" if games else "–",
                   tr("{n} players right now", n=players) if games else tr("none added yet"), link="/game-servers"),
            tile(tr("Here today"), str(len(bot.today)), tr("different people since midnight"), link="/statistics"),
        ]) + "</div>"

    def who_is_here(self, d):
        """Nur die Channels, in denen gerade jemand ist, mit Pfad und Namen."""
        music_name = str(self.bot.s["music_bot"].get("name") or "").lower()
        paths = self.paths(d["channels"])
        crowd = collections.defaultdict(list)
        for c in sorted(d["clients"], key=lambda c: c.get("client_nickname", "").lower()):
            crowd[c["cid"]].append(c)
        rooms = []
        for ch in d["channels"]:
            inside = crowd.get(ch["cid"])
            if not inside:
                continue
            names = []
            for c in inside:
                name = c.get("client_nickname", "")
                image = f"<div class='av img'>{icon('music_bot')}</div>" if music_name and music_name in name.lower() else avatar(name)
                tag = ""
                if c.get("client_away") == "1":
                    tag = f"<span class='tag warn'>{tr('away')}</span>"
                elif c.get("client_output_muted") == "1":
                    tag = f"<span class='tag warn'>{tr('Sound off')}</span>"
                names.append(f"<span class=person>{image}{e(name)}{tag}</span>")
            ic = icon_for(ch.get("channel_name", ""), CHANNEL_ICONS, "channels")
            rooms.append(f"<div class=room><div class=ch>{icon(ic)}{e(paths.get(ch['cid'], ch.get('channel_name', '')).replace('/', ' / '))}"
                          f"<span class=n>{len(inside)}</span></div><div class=crowd>{''.join(names)}</div></div>")
        return "".join(rooms) or f"<p class=muted>{tr('Nobody is here right now.')}</p>"

    def history_chart(self, large=False):
        """
        Schraffierte Balken: wie viele höchstens in jeder Stunde von heute online waren. Die laufende Stunde leuchtet in
        der Akzentfarbe, Stunden, die noch kommen, sind nur gestrichelt.
        """
        now = time.localtime()
        hours = [None] * 24
        for t, n in self.bot.history:
            h = time.localtime(t).tm_hour
            hours[h] = max(n, hours[h] or 0)
        css_class = "chart gross" if large else "chart"
        if not any(n is not None for n in hours):
            return f"<div class='{css_class}'><div class=empty-chart>{tr('No data yet. The bot counts from now on.')}</div></div>"
        top = max(4, max(n or 0 for n in hours))
        top += top % 2   # gerade Zahl, damit die Mitte eine ganze Zahl ist
        bar = []
        for h, n in enumerate(hours):
            if h > now.tm_hour or n is None:
                bar.append(f"<div class='bar blank' title='{tr('{hour}:00', hour=h)}'><i></i><span class=x>{h}</span></div>")
                continue
            height = max(n / top * 100, 1.5)
            run = h == now.tm_hour
            tip = f"<span class='tip bb-{round(height)}'>{tr('now')} · {n}</span>" if run else ""
            bar.append(f"<div class='bar{' now' if run else ''}' title='{tr('{hour}:00: at most {n} online', hour=h, n=n)}'>"
                          f"<i class=bh-{round(height)}></i>{tip}<span class=x>{h}</span></div>")
        yachse = "".join(f"<span>{n}</span>" for n in (0, top // 4, top // 2, top * 3 // 4, top))
        return (f"<div class='{css_class}'><div class=yachse>{yachse}</div><div class=plot role=img "
                f"aria-label='{tr('Online per hour today, peak {n}', n=max(n or 0 for n in hours))}'>{''.join(bar)}</div></div>")

    def games_short(self):
        bot = self.bot
        if not bot.s["game_servers"]:
            if self.is_admin():
                return (f"<p class=muted>{tr('None created yet.')}</p>"
                        f"<a class=more href=/game-servers>{tr('Create game server')}</a>")
            return f"<p class=muted>{tr('None created yet.')}</p>"
        text_map = {"online": ("good", "Online"), "starts": ("warn", tr("Starting …")), "stops": ("warn", tr("Stopping …")),
                 "offline": ("bad", "Offline")}
        lines = []
        for srv in bot.s["game_servers"]:
            name = str(srv.get("name") or "Server")
            info = bot.games.get(name) or {}
            condition = info.get("condition")
            css_class, text = text_map.get(condition, ("", tr("Checking …")))
            if info.get("online") is not None:
                text += ", " + tr("{n} / {max} players", n=info["online"], max=info.get("max"))
            controllable = not bot.control_missing(srv)
            button = ""
            if controllable and condition == "offline" and self.may("games_start"):
                button = (f"<form method=post action=/action>{hidden(op='server_start', server=name)}"
                         f"<button class='btn primary small'>{tr('Start')}</button></form>")
            lines.append(f"<div class=line><span class=fico>{li('pad')}</span><div><b>{e(name)}</b>"
                          f"<small class='state {css_class}'><span class=dot></span>{text}</small></div>{button}</div>")
        return "".join(lines)

    def event_list(self, count=None, kind=""):
        def ic_for(text):
            for key, ic in (("AFK", "afk"), ("Musikbot", "music_bot"), ("Webseite", "admin"), (mark("Welcome message"), "overview")):
                if beginnt(text, key):
                    return ic
            if ends(text, mark("{name} joined.")):
                return "accounts"
            if ends(text, mark("{name} left.")):
                return "account"
            return "game_servers"
        # Links nur die Uhrzeit, das Datum steht im Tooltip.
        records = "".join(f"<li class=ev><time title='{e(t)}'>{e(t.split()[-1])}</time>{icon(ic_for(m))}<p>{e(m)}</p></li>"
                            for t, m in [x for x in EVENTS if not kind or event_kind(x[1]) == kind][:count])
        if not records:
            return ("<p class=muted>" + tr("Nothing happened yet. Here you see who joins and leaves, whom the bot "
                                           "moves to AFK and what was changed on this website.") + "</p>")
        return f"<ul class=feed>{records}</ul>"

    def statistics_page(self, d):
        bot = self.bot
        peak = self.peak()
        now = sum(1 for c in d["clients"] if bot.is_human(c)) if d else 0
        total = sum(p["seconds"] for p in bot.today.values())

        def hours(sec):
            sec = int(sec)
            if sec < 60:
                return tr("under 1 min")
            return f"{sec // 3600} h {sec % 3600 // 60} min" if sec >= 3600 else f"{sec // 60} min"

        values = [(tr("Online now"), "groups", str(now), tr("People without bots")),
                 (tr("Peak today"), "statistics", str(peak[1]) if peak else "–",
                  tr("at {time}", time=time_of_day(peak[0])) if peak else tr("no data yet")),
                 (tr("Here today"), "accounts", str(len(bot.today)), tr("different people")),
                 (tr("Together online"), "activity", hours(total) if total else "–", tr("all times of today added up"))]
        hud = "<div class='kpis u-n4'>" + "".join(tile(t, e(v), e(s), light=i == 0) for i, (t, _, v, s) in enumerate(values)) + "</div>"
        chart = f"<section class=panel><div class=ph><h2>{tr('Online today')}</h2></div>{self.history_chart(large=True)}</section>"

        online = {c.get("client_database_id") or c["clid"] for c in d["clients"]} if d else set()
        dot = f"<span class='dot good' title='{tr('online right now')}'></span>"
        lines = "".join(
            f"<tr><td><span class=name>{dot if k in online else ''}"
            f"{e(p['name'])}</span></td><td class='number gone'>{time_of_day(p['kam'])}</td>"
            f"<td class=number>{tr('now') if k in online else time_of_day(p['last_seen'])}</td><td class=number>{hours(p['seconds'])}</td></tr>"
            for k, p in sorted(bot.today.items(), key=lambda kp: -kp[1]["seconds"]))
        table = (f"<table class=table><thead><tr><th>{tr('Name')}</th><th class=gone>{tr('First seen')}</th><th>{tr('Last')}</th>"
                   f"<th>{tr('Online time')}</th></tr></thead><tbody>{lines}</tbody></table>" if lines
                   else f"<p class=muted>{tr('Nobody has been here today yet.')}</p>")
        who = (f"<section class=panel><div class=ph><h2>{tr('Who was here today')}</h2></div>"
               f"<p class=hint>{tr('Counts from midnight, but at the earliest since the bot last started.')}</p>{table}</section>")
        return hud + chart + self.leaderboard(online, hours) + who

    def leaderboard(self, online, hours):
        """Die Ränge als Leiter und wer insgesamt am längsten online war."""
        def time_text(sec):  # ab 100 Stunden ohne Minuten, die spielen dann keine Rolle mehr
            return f"{int(sec // 3600)} h" if sec >= 100 * 3600 else hours(sec)

        bot = self.bot
        admin = self.is_admin()
        r = bot.s["ranks"]
        levels = r.get("levels") or []
        afk_known = afk_channel((bot.snapshot or {}).get("channels") or [], bot.s["afk"].get("channel"))
        times = sorted(bot.data["times"].items(), key=lambda kp: -kp[1].get("seconds", 0))
        count = collections.Counter(bot.rank(p.get("seconds", 0)) for _, p in times)
        ladder = "".join(
            f"<div class=level-card>{icon(self.bot.rank_image(i))}<b>{e(st.get('name', ''))}</b>"
            f"<small>{tr('from {n} h', n=format(minutes(st.get('hours')), 'g'))}</small><span class=count>{count[i]}</span></div>"
            for i, st in enumerate(levels))
        condition = tr("Ranks are on") if r.get("active") else tr("Ranks are off")
        head = (f"<div class=ph><h2>{tr('Ranks')}</h2><span class=count>{condition}</span></div>"
                f"<p class=hint>{tr('Whoever has been online that long gets the rank as a badge in TeamSpeak. The number shows how many have it right now.')}</p>")
        parts = [f"<section class=panel>{head}<div class=ladder>{ladder}</div></section>"] if levels else []

        lines = []
        for place, (k, p) in enumerate(times[:50], 1):
            sec = p.get("seconds", 0)
            level = bot.rank(sec)
            rank = (f"<span class=name>{icon(self.bot.rank_image(level))}{e(levels[level].get('name', ''))}</span>"
                    if level >= 0 else "<span class=muted>–</span>")
            proceed = f"<span class=muted>{tr('Highest rank')}</span>"
            if level + 1 < len(levels):
                source = minutes(levels[level].get("hours")) * 3600 if level >= 0 else 0
                until = minutes(levels[level + 1].get("hours")) * 3600
                share = (sec - source) * 100 / (until - source) if until > source else 0
                proceed = (f"{self.bar(share)}<small class=muted>"
                          f"{tr('{time} more until {rank}', time=time_text(until - sec), rank=e(levels[level + 1].get('name', '')))}</small>")
            dot = f"<span class='dot good' title='{tr('online right now')}'></span>" if k in online else ""
            # Nur der Admin: Online-Zeit dieser Person auf null (z. B. nach dem Testen)
            null = (f"<td class=end><details class='k-menu menu'><summary class='ibtn without' aria-label='"
                    f"{tr('More about {name}', name=e(p.get('name', '')))}'>{li('dots')}</summary><div class=k-pop><form method=post action=/settings "
                    f"data-question='{tr('Set the online time of {name} to zero? The rank is lost too.', name=e(p.get('name', '')))}'>"
                    f"{hidden(part='reset_rank', cldbid=k)}<button class=danger>{li('x')}{tr('Online time to zero')}"
                    f"</button></form></div></details></td>" if admin else "")
            lines.append(f"<tr><td class=number>{place}</td><td><span class=name>{dot}{e(p.get('name', ''))}</span></td>"
                          f"<td>{rank}</td><td class=number>{time_text(sec)}</td><td class='proceed gone'>{proceed}</td>{null}</tr>")
        table = (f"<table class='table best'><thead><tr><th>#</th><th>{tr('Name')}</th><th>{tr('Rank')}</th><th>{tr('Online time')}</th>"
                   f"<th class=gone>{tr('Next rank')}</th>{'<th></th>' if admin else ''}</tr></thead><tbody>{''.join(lines)}</tbody></table>"
                   if lines else f"<p class=muted>{tr('No data yet.')}</p>")
        since = time.localtime(bot.data.get("since") or time.time())
        date = tr("{month} {day}, {year}", day=since.tm_mday, month=tr(MONTHS[since.tm_mon - 1]), year=since.tm_year)
        sentence = (tr("Total online time since {date}. Bots don't count.", date=date) if r.get("afk_counts") or not afk_known
                else tr("Total online time since {date}, without time in the AFK channel. Bots don't count.", date=date))
        parts.append(f"<section class=panel><div class=ph><h2>{tr('Leaderboard')}</h2><span class=count>{tr('{n} people', n=len(times))}</span></div>"
                     f"<p class=hint>{sentence}</p>{table}</section>")
        return "".join(parts)

    def activity_page(self, d):
        import urllib.parse
        choice = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("filter") or [""])[0]
        kinds = [("", tr("Everything")), ("crowd", tr("Join and leave")), ("afk", "AFK"), ("bot", "Bot"), ("web", tr("Website"))]
        if choice not in dict(kinds):
            choice = ""
        left = "".join(f"<a href='/aktivitaet{'?filter=' + w if w else ''}'{' aria-current=page' if w == choice else ''}>{t}</a>"
                        for w, t in kinds)
        n = sum(1 for _, m in EVENTS if not choice or event_kind(m) == choice)
        return (f"<div class=header><nav class=seg aria-label=Filter>{left}</nav>"
                f"<span class=dim>{tr('The last {n} since the bot started', n=len(EVENTS))}</span></div>"
                f"<section class=panel><div class=ph><h2>Log</h2><span class=count>{tr('1 entry') if n == 1 else tr('{n} entries', n=n)}"
                f"</span></div>{self.event_list(kind=choice)}</section>")
