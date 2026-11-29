"""Übersicht, Statistik und Aktivität."""

import collections
import time

from ..grundlagen import EREIGNISSE, minuten
from ..hilfen import afk_channel
from .aussehen import avatar, CHANNEL_ICONS, e, icon, icon_fuer, kachel, li, MONATE, pill, punkte_leiste, uhrzeit, versteckt
from ..sprache import merken, tr, tr_bot


def beginnt(text, wort):
    """Ob ein Ereignis mit diesem Wort anfängt, auf Deutsch oder in der Sprache des Bots (so stehen sie im Log)."""
    return text.startswith(wort) or text.startswith(tr_bot(wort))


def endet(text, satz):
    """Wie beginnt, für Sätze wie „{name} ist gekommen.“: verglichen wird das Ende nach dem letzten Platzhalter."""
    return any(text.endswith(s.rsplit("}", 1)[-1]) for s in {satz, tr_bot(satz)})


def ereignis_art(text):
    """Grobe Art eines Ereignisses für den Filter unter Aktivität."""
    if beginnt(text, merken("Website")):
        return "web"
    if beginnt(text, "AFK"):
        return "afk"
    if endet(text, merken("{name} joined.")) or endet(text, merken("{name} left.")):
        return "leute"
    return "bot"


class UebersichtSeiten:
    """Übersicht, Statistik und Aktivität. Teil der Klasse Webseite (web/server.py)."""

    def uebersicht(self, d):
        spitze = self.hoechststand()
        hoch = (f"<span class=count>{tr('Peak {n} at {time}', n=spitze[1], time=uhrzeit(spitze[0]))}</span>"
                if spitze else "")
        verlauf = (f"<section class=panel><div class=ph><h2>{tr('Online today')}</h2>{hoch}</div>"
                   f"{self.verlauf_grafik()}</section>")
        spiele = (f"<section class=panel><div class=ph><h2>Spieleserver</h2></div>"
                  f"<div class=scroll>{self.spiele_kurz()}</div></section>")
        log_teil = (f"<section class=panel><div class=ph><h2>{tr('Latest events')}</h2>"
                    f"<a class='btn klein' href=/aktivitaet>{tr('Full log')}{li('rechts')}</a></div>"
                    f"<div class=scroll>{self.ereignis_liste(6)}</div></section>")
        if d:
            menschen = sum(1 for c in d['clients'] if self.bot.ist_mensch(c))
            da = (f"<section class='panel da'><div class=ph><h2>{tr('Who is here')}</h2>{pill(tr('{n} online', n=menschen), 'akzent')}</div>"
                  f"<div class=scroll>{self.wer_ist_da(d)}</div><a class=mehr href=/channels>{tr('All channels and actions')}</a></section>")
            kpis = self.kpis(d)
        else:
            da, kpis = self.nicht_verbunden(), ""
        return (f"{kpis}<div class=zwei-eins>{verlauf}{da}</div>"
                f"<div class=zwei-eins>{log_teil}{spiele}</div>")

    def kpis(self, d):
        bot = self.bot
        menschen = [c for c in d["clients"] if bot.ist_mensch(c)]
        slots = d["slots"]
        anteil = len(menschen) * 100 / slots if slots else 0
        afk_cid = afk_channel(d["channels"], bot.s["afk"].get("channel"))
        im_afk = sum(1 for c in menschen if c["cid"] == afk_cid)
        namen = {c["cid"]: c.get("channel_name", "") for c in d["channels"]}

        musik = bot.musik
        if musik:
            musik_big = tr("Playing") if musik["titel"] else tr("Paused")
            musik_sub = musik["titel"] or tr("waiting in {cid}", cid=namen.get(musik['cid'], '?'))
        else:
            musik_big, musik_sub = "Offline", tr("not on the server")

        spiele = [bot.spiele.get(str(s.get("name") or "Server")) for s in bot.s["spieleserver"]]
        laufen = sum(1 for i in spiele if i and i.get("zustand") == "online")
        spieler = sum(i["online"] for i in spiele if i and i.get("online"))
        spitze = self.hoechststand()

        if not bot.s["afk"].get("aktiv"):
            afk_sub = tr("AFK mover is off")
        elif minuten(bot.s["afk"].get("minuten")):
            afk_sub = tr("AFK mover on · after {n} min", n=f"{minuten(bot.s['afk'].get('minuten')):g}")
        else:
            afk_sub = tr("only when away or sound off")
        online = f"{len(menschen)}<small> / {tr('{n} slots', n=slots)}</small>" if slots else str(len(menschen))
        # Die Leiste zeigt nur, wie voll der Server ist. Der Höchststand steht als Text darunter, ein Schild auf der
        # Leiste würde ihren gefüllten Teil verdecken.
        leiste = punkte_leiste(anteil)
        unter = tr("without bots · peak {peak}", peak=spitze[1]) if spitze else tr("People on the server, without bots")
        return "<div class='kpis u-n5'>" + "".join([
            kachel(tr("Online"), online, unter, leiste, hell=True),
            kachel(tr("In AFK"), str(im_afk), e(afk_sub)),
            kachel(tr("Music bot"), e(musik_big), e(musik_sub), link="/musikbot"),
            kachel(tr("Game servers"), f"{laufen}<small> / {tr('{n} running', n=len(spiele))}</small>" if spiele else "–",
                   tr("{n} players right now", n=spieler) if spiele else tr("none added yet"), link="/spieleserver"),
            kachel(tr("Here today"), str(len(bot.heute)), tr("different people since midnight"), link="/statistik"),
        ]) + "</div>"

    def wer_ist_da(self, d):
        """Nur die Channels, in denen gerade jemand ist, mit Pfad und Namen."""
        musik_name = str(self.bot.s["musikbot"].get("name") or "").lower()
        pfade = self.pfade(d["channels"])
        leute = collections.defaultdict(list)
        for c in sorted(d["clients"], key=lambda c: c.get("client_nickname", "").lower()):
            leute[c["cid"]].append(c)
        raeume = []
        for ch in d["channels"]:
            drin = leute.get(ch["cid"])
            if not drin:
                continue
            namen = []
            for c in drin:
                name = c.get("client_nickname", "")
                bild = f"<div class='av img'>{icon('musikbot')}</div>" if musik_name and musik_name in name.lower() else avatar(name)
                tag = ""
                if c.get("client_away") == "1":
                    tag = f"<span class='tag warn'>{tr('away')}</span>"
                elif c.get("client_output_muted") == "1":
                    tag = f"<span class='tag warn'>{tr('Sound off')}</span>"
                namen.append(f"<span class=wer>{bild}{e(name)}{tag}</span>")
            ic = icon_fuer(ch.get("channel_name", ""), CHANNEL_ICONS, "channels")
            raeume.append(f"<div class=raum><div class=ch>{icon(ic)}{e(pfade.get(ch['cid'], ch.get('channel_name', '')).replace('/', ' / '))}"
                          f"<span class=n>{len(drin)}</span></div><div class=leute>{''.join(namen)}</div></div>")
        return "".join(raeume) or f"<p class=muted>{tr('Nobody is here right now.')}</p>"

    def verlauf_grafik(self, gross=False):
        """
        Schraffierte Balken: wie viele höchstens in jeder Stunde von heute online waren. Die laufende Stunde leuchtet in
        der Akzentfarbe, Stunden, die noch kommen, sind nur gestrichelt.
        """
        jetzt = time.localtime()
        stunden = [None] * 24
        for t, n in self.bot.verlauf:
            h = time.localtime(t).tm_hour
            stunden[h] = max(n, stunden[h] or 0)
        klasse = "chart gross" if gross else "chart"
        if not any(n is not None for n in stunden):
            return f"<div class='{klasse}'><div class=leer-chart>{tr('No data yet. The bot counts from now on.')}</div></div>"
        oben = max(4, max(n or 0 for n in stunden))
        oben += oben % 2   # gerade Zahl, damit die Mitte eine ganze Zahl ist
        balken = []
        for h, n in enumerate(stunden):
            if h > jetzt.tm_hour or n is None:
                balken.append(f"<div class='bar leer' title='{tr('{hour}:00', hour=h)}'><i></i><span class=x>{h}</span></div>")
                continue
            hoehe = max(n / oben * 100, 1.5)
            lauf = h == jetzt.tm_hour
            tip = f"<span class='tip bb-{round(hoehe)}'>{tr('now')} · {n}</span>" if lauf else ""
            balken.append(f"<div class='bar{' jetzt' if lauf else ''}' title='{tr('{hour}:00: at most {n} online', hour=h, n=n)}'>"
                          f"<i class=bh-{round(hoehe)}></i>{tip}<span class=x>{h}</span></div>")
        yachse = "".join(f"<span>{n}</span>" for n in (0, oben // 4, oben // 2, oben * 3 // 4, oben))
        return (f"<div class='{klasse}'><div class=yachse>{yachse}</div><div class=plot role=img "
                f"aria-label='{tr('Online per hour today, peak {n}', n=max(n or 0 for n in stunden))}'>{''.join(balken)}</div></div>")

    def spiele_kurz(self):
        bot = self.bot
        if not bot.s["spieleserver"]:
            if self.ist_admin():
                return (f"<p class=muted>{tr('None created yet.')}</p>"
                        f"<a class=mehr href=/spieleserver>{tr('Create game server')}</a>")
            return f"<p class=muted>{tr('None created yet.')}</p>"
        texte = {"online": ("good", "Online"), "startet": ("warn", tr("Starting …")), "stoppt": ("warn", tr("Stopping …")),
                 "offline": ("bad", "Offline")}
        zeilen = []
        for srv in bot.s["spieleserver"]:
            name = str(srv.get("name") or "Server")
            info = bot.spiele.get(name) or {}
            zustand = info.get("zustand")
            klasse, text = texte.get(zustand, ("", tr("Checking …")))
            if info.get("online") is not None:
                text += ", " + tr("{n} / {max} players", n=info["online"], max=info.get("max"))
            steuerbar = not bot.steuer_fehlt(srv)
            knopf = ""
            if steuerbar and zustand == "offline" and self.darf("spiele_start"):
                knopf = (f"<form method=post action=/aktion>{versteckt(was='server_start', server=name)}"
                         f"<button class='btn primary klein'>{tr('Start')}</button></form>")
            zeilen.append(f"<div class=zeile><span class=fico>{li('pad')}</span><div><b>{e(name)}</b>"
                          f"<small class='state {klasse}'><span class=dot></span>{text}</small></div>{knopf}</div>")
        return "".join(zeilen)

    def ereignis_liste(self, anzahl=None, art=""):
        def ic_fuer(text):
            for key, ic in (("AFK", "afk"), ("Musikbot", "musikbot"), ("Webseite", "admin"), (merken("Welcome message"), "uebersicht")):
                if beginnt(text, key):
                    return ic
            if endet(text, merken("{name} joined.")):
                return "konten"
            if endet(text, merken("{name} left.")):
                return "konto"
            return "spieleserver"
        # Links nur die Uhrzeit, das Datum steht im Tooltip.
        eintraege = "".join(f"<li class=ev><time title='{e(t)}'>{e(t.split()[-1])}</time>{icon(ic_fuer(m))}<p>{e(m)}</p></li>"
                            for t, m in [x for x in EREIGNISSE if not art or ereignis_art(x[1]) == art][:anzahl])
        if not eintraege:
            return ("<p class=muted>" + tr("Nothing happened yet. Here you see who joins and leaves, whom the bot "
                                           "moves to AFK and what was changed on this website.") + "</p>")
        return f"<ul class=feed>{eintraege}</ul>"

    def statistik_seite(self, d):
        bot = self.bot
        spitze = self.hoechststand()
        jetzt = sum(1 for c in d["clients"] if bot.ist_mensch(c)) if d else 0
        gesamt = sum(p["sekunden"] for p in bot.heute.values())

        def stunden(sek):
            sek = int(sek)
            if sek < 60:
                return tr("under 1 min")
            return f"{sek // 3600} h {sek % 3600 // 60} min" if sek >= 3600 else f"{sek // 60} min"

        werte = [(tr("Online now"), "gruppen", str(jetzt), tr("People without bots")),
                 (tr("Peak today"), "statistik", str(spitze[1]) if spitze else "–",
                  tr("at {time}", time=uhrzeit(spitze[0])) if spitze else tr("no data yet")),
                 (tr("Here today"), "konten", str(len(bot.heute)), tr("different people")),
                 (tr("Together online"), "aktivitaet", stunden(gesamt) if gesamt else "–", tr("all times of today added up"))]
        hud = "<div class='kpis u-n4'>" + "".join(kachel(t, e(v), e(s), hell=i == 0) for i, (t, _, v, s) in enumerate(werte)) + "</div>"
        grafik = f"<section class=panel><div class=ph><h2>{tr('Online today')}</h2></div>{self.verlauf_grafik(gross=True)}</section>"

        online = {c.get("client_database_id") or c["clid"] for c in d["clients"]} if d else set()
        punkt = f"<span class='dot good' title='{tr('online right now')}'></span>"
        zeilen = "".join(
            f"<tr><td><span class=name>{punkt if k in online else ''}"
            f"{e(p['name'])}</span></td><td class='zahl weg'>{uhrzeit(p['kam'])}</td>"
            f"<td class=zahl>{tr('now') if k in online else uhrzeit(p['zuletzt'])}</td><td class=zahl>{stunden(p['sekunden'])}</td></tr>"
            for k, p in sorted(bot.heute.items(), key=lambda kp: -kp[1]["sekunden"]))
        tabelle = (f"<table class=tabelle><thead><tr><th>{tr('Name')}</th><th class=weg>{tr('First seen')}</th><th>{tr('Last')}</th>"
                   f"<th>{tr('Online time')}</th></tr></thead><tbody>{zeilen}</tbody></table>" if zeilen
                   else f"<p class=muted>{tr('Nobody has been here today yet.')}</p>")
        wer = (f"<section class=panel><div class=ph><h2>{tr('Who was here today')}</h2></div>"
               f"<p class=hint>{tr('Counts from midnight, but at the earliest since the bot last started.')}</p>{tabelle}</section>")
        return hud + grafik + self.bestenliste(online, stunden) + wer

    def bestenliste(self, online, stunden):
        """Die Ränge als Leiter und wer insgesamt am längsten online war."""
        def zeit(sek):  # ab 100 Stunden ohne Minuten, die spielen dann keine Rolle mehr
            return f"{int(sek // 3600)} h" if sek >= 100 * 3600 else stunden(sek)

        bot = self.bot
        admin = self.ist_admin()
        r = bot.s["raenge"]
        stufen = r.get("stufen") or []
        afk_bekannt = afk_channel((bot.stand or {}).get("channels") or [], bot.s["afk"].get("channel"))
        zeiten = sorted(bot.daten["zeiten"].items(), key=lambda kp: -kp[1].get("sekunden", 0))
        anzahl = collections.Counter(bot.rang(p.get("sekunden", 0)) for _, p in zeiten)
        leiter = "".join(
            f"<div class=stufe-karte>{icon(self.bot.rang_bild(i))}<b>{e(st.get('name', ''))}</b>"
            f"<small>{tr('from {n} h', n=format(minuten(st.get('stunden')), 'g'))}</small><span class=count>{anzahl[i]}</span></div>"
            for i, st in enumerate(stufen))
        zustand = tr("Ranks are on") if r.get("aktiv") else tr("Ranks are off")
        kopf = (f"<div class=ph><h2>{tr('Ranks')}</h2><span class=count>{zustand}</span></div>"
                f"<p class=hint>{tr('Whoever has been online that long gets the rank as a badge in TeamSpeak. The number shows how many have it right now.')}</p>")
        teile = [f"<section class=panel>{kopf}<div class=leiter>{leiter}</div></section>"] if stufen else []

        zeilen = []
        for platz, (k, p) in enumerate(zeiten[:50], 1):
            sek = p.get("sekunden", 0)
            stufe = bot.rang(sek)
            rang = (f"<span class=name>{icon(self.bot.rang_bild(stufe))}{e(stufen[stufe].get('name', ''))}</span>"
                    if stufe >= 0 else "<span class=muted>–</span>")
            weiter = f"<span class=muted>{tr('Highest rank')}</span>"
            if stufe + 1 < len(stufen):
                von = minuten(stufen[stufe].get("stunden")) * 3600 if stufe >= 0 else 0
                bis = minuten(stufen[stufe + 1].get("stunden")) * 3600
                anteil = (sek - von) * 100 / (bis - von) if bis > von else 0
                weiter = (f"{self.balken(anteil)}<small class=muted>"
                          f"{tr('{time} more until {rank}', time=zeit(bis - sek), rank=e(stufen[stufe + 1].get('name', '')))}</small>")
            punkt = f"<span class='dot good' title='{tr('online right now')}'></span>" if k in online else ""
            # Nur der Admin: Online-Zeit dieser Person auf null (z. B. nach dem Testen)
            null = (f"<td class=ende><details class='k-menue menu'><summary class='ibtn ohne' aria-label='"
                    f"{tr('More about {name}', name=e(p.get('name', '')))}'>{li('punkte')}</summary><div class=k-pop><form method=post action=/einstellungen "
                    f"data-frage='{tr('Set the online time of {name} to zero? The rank is lost too.', name=e(p.get('name', '')))}'>"
                    f"{versteckt(teil='rang_zuruecksetzen', cldbid=k)}<button class=gefahr>{li('x')}{tr('Online time to zero')}"
                    f"</button></form></div></details></td>" if admin else "")
            zeilen.append(f"<tr><td class=zahl>{platz}</td><td><span class=name>{punkt}{e(p.get('name', ''))}</span></td>"
                          f"<td>{rang}</td><td class=zahl>{zeit(sek)}</td><td class='weiter weg'>{weiter}</td>{null}</tr>")
        tabelle = (f"<table class='tabelle beste'><thead><tr><th>#</th><th>{tr('Name')}</th><th>{tr('Rank')}</th><th>{tr('Online time')}</th>"
                   f"<th class=weg>{tr('Next rank')}</th>{'<th></th>' if admin else ''}</tr></thead><tbody>{''.join(zeilen)}</tbody></table>"
                   if zeilen else f"<p class=muted>{tr('No data yet.')}</p>")
        seit = time.localtime(bot.daten.get("seit") or time.time())
        datum = tr("{month} {day}, {year}", day=seit.tm_mday, month=tr(MONATE[seit.tm_mon - 1]), year=seit.tm_year)
        satz = (tr("Total online time since {date}. Bots don't count.", date=datum) if r.get("afk_zaehlt") or not afk_bekannt
                else tr("Total online time since {date}, without time in the AFK channel. Bots don't count.", date=datum))
        teile.append(f"<section class=panel><div class=ph><h2>{tr('Leaderboard')}</h2><span class=count>{tr('{n} people', n=len(zeiten))}</span></div>"
                     f"<p class=hint>{satz}</p>{tabelle}</section>")
        return "".join(teile)

    def aktivitaet_seite(self, d):
        import urllib.parse
        wahl = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("filter") or [""])[0]
        arten = [("", tr("Everything")), ("leute", tr("Join and leave")), ("afk", "AFK"), ("bot", "Bot"), ("web", tr("Website"))]
        if wahl not in dict(arten):
            wahl = ""
        links = "".join(f"<a href='/aktivitaet{'?filter=' + w if w else ''}'{' aria-current=page' if w == wahl else ''}>{t}</a>"
                        for w, t in arten)
        n = sum(1 for _, m in EREIGNISSE if not wahl or ereignis_art(m) == wahl)
        return (f"<div class=kopfzeile><nav class=seg aria-label=Filter>{links}</nav>"
                f"<span class=dim>{tr('The last {n} since the bot started', n=len(EREIGNISSE))}</span></div>"
                f"<section class=panel><div class=ph><h2>Log</h2><span class=count>{tr('1 entry') if n == 1 else tr('{n} entries', n=n)}"
                f"</span></div>{self.ereignis_liste(art=wahl)}</section>")
