"""
Bot → Funktionen und Bot → Musikbot (Klickdummy v7): gleich hohe Karten mit Schalter, „Einstellen“ öffnet rechts die
Seitenleiste mit allen Einstellungen. Gespeichert wird wie bisher über /einstellungen (teil=…).
"""

import collections

from ..grundlagen import minuten
from ..hilfen import channel_ref, find_channel
from ..rechte import BESITZER_GRUPPE, BESITZER_RECHTE
from .aussehen import e, li, pill, versteckt
from .teile import chips, dd, leiste_link, offen_param, reihe, schalter, schublade, stepper, unter
from ..sprache import tr


class FunktionenSeiten:
    """Teil der Klasse Webseite (web/server.py). Ersetzt die aufklappenden Kacheln."""

    def kanal_optionen(self, channels, aktuell, leer_text=""):
        """Optionen fürs Dropdown: Pfad als Wert (so speichert der Bot Channels), dazu ein fehlender alter Wert."""
        pfade = self.pfade(channels)
        cid = find_channel(channels, aktuell)
        optionen = [(p, p) for p in pfade.values()]
        if not str(aktuell or "").strip():
            optionen.insert(0, ("", leer_text or tr("Please choose")))
            return optionen, ""
        if cid is None:
            optionen.insert(0, (aktuell, tr("{name} (not found)", name=aktuell)))
            return optionen, aktuell
        return optionen, pfade.get(cid, aktuell)

    def schalt_form(self, teil, titel, an):
        """Der Schalter auf der Karte: eigenes kleines Formular, wirkt sofort."""
        wort = tr("Turn off {name}", name=titel) if an else tr("Turn on {name}", name=titel)
        return (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='schalten', was=teil)}"
                f"<button class='schalter knopf' name=aktiv value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} "
                f"title='{wort}' aria-label='{wort}'><span class=spur></span></button></form>")

    def fkarte(self, teil, ic, titel, an, text, stand, sid=None, link=None):
        knopf = (f"<a class=btn href='{link}'>{tr('Open')}{li('rechts')}</a>" if link else
                 leiste_link("/funktionen", sid, tr("Settings")))
        schalt = self.schalt_form(teil, titel, an) if not link else ""
        return (f"<article class='panel fkarte{' an' if an else ''}' data-leiste-karte='{sid or ''}'>"
                f"<div class=fk-kopf><span class=fico>{li(ic)}</span><b>{titel}</b>{schalt}</div><p>{text}</p>"
                f"<div class=fk-fuss>{pill(tr('On'), 'ok') if an else pill(tr('Off'))}<span class=fk-stand>{stand}</span>{knopf}</div></article>")

    def funktionen_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        s = self.bot.s
        offen = offen_param(self.path)
        a, b, rm, nc, m, rg = s["afk"], s["begruessung"], s["raeume"], s["neue_channels"], s["musikbot"], s["raenge"]
        if not minuten(a.get("minuten")) and not minuten(a.get("abwesend_minuten")):
            afk_stand = tr("no time set")
        else:
            afk_stand = " · ".join(x for x in (
                tr("after {n} min silent", n=f"{minuten(a.get('minuten')):g}") if minuten(a.get("minuten")) else "",
                tr("away after {n} min", n=f"{minuten(a.get('abwesend_minuten')):g}") if minuten(a.get("abwesend_minuten")) else "") if x)
        text = str(b.get("text") or "").strip()
        gruss_stand = f"„{e(text[:28])}{'…' if len(text) > 28 else ''}“" if text else tr("no text yet")
        raeume_offen = len(self.bot.daten["raeume"])
        karten = [
            self.fkarte("afk", "mond", tr("AFK mover"), a.get("aktiv"),
                        tr("Moves idle people to the AFK channel and brings them back."), afk_stand, "sl-afk"),
            self.fkarte("begruessung", "nachricht", tr("Welcome message"), b.get("aktiv"),
                        tr("Sends everyone who joins a message."), gruss_stand, "sl-begruessung"),
            self.fkarte("raeume", "tuer", tr("Own rooms"), rm.get("aktiv"),
                        tr("Own room via a button channel, deleted when empty."),
                        tr("1 room open") if raeume_offen == 1 else tr("{n} rooms open", n=raeume_offen), "sl-raeume"),
            self.fkarte("neue_channels", "ordner", tr("New channels"), nc.get("aktiv"),
                        tr("Sets up new channels once the way you want."),
                        tr("Join: {join} · Upload: {upload}", join=tr("admins only") if nc.get("rein") == "admins" else tr("everyone"),
                           upload=tr("everyone") if nc.get("hochladen") == "alle" else tr("admins only")), "sl-neue"),
            self.fkarte("musikbot", "musik", tr("Music bot rules"), m.get("aktiv"),
                        tr("Brings it back when it is alone or plays nothing."),
                        tr("Home: {place}", place=e(m.get("heimat_channel") or tr("not chosen yet"))), link="/musikbot"),
            self.fkarte("raenge", "rang", tr("Ranks"), rg.get("aktiv"), tr("Gives ranks by online time, with badges."),
                        tr("{n} ranks", n=len(rg.get("stufen") or [])), link="/raenge"),
        ]
        leisten = (self.afk_leiste(d, offen == "sl-afk") + self.gruss_leiste(offen == "sl-begruessung")
                   + self.raeume_leiste(d, offen == "sl-raeume") + self.neue_leiste(offen == "sl-neue"))
        return ("<p class=hint>" + tr("What the bot does on its own. The switch works right away, “Settings” opens "
                                      "the details on the right.")
                + f"</p><div class=fkarten data-flip>{''.join(karten)}</div>{leisten}")

    # --- Seitenleisten ---

    def afk_leiste(self, d, offen):
        s = self.bot.s
        a = s["afk"]
        channels = d["channels"]
        optionen, aktuell = self.kanal_optionen(channels, a.get("channel"))
        gruppen = [(g.get("name", ""), g.get("name", "")) for g in d["gruppen"] if g.get("name", "") != s["bot_gruppe"]]
        pfade = self.pfade(channels)
        ausnahme_c = {find_channel(channels, p) for p in a.get("ausnahme_channels") or []}
        kanal_chips = "<div class=lchips>" + "".join(
            f"<label class=lchip><input type=checkbox name=ausnahme_channels value='{e(p)}'{' checked' if c in ausnahme_c else ''}>"
            f"{e(p)}</label>" for c, p in pfade.items()) + "</div>"
        inhalt = ("<div class=reihen>"
                  + reihe(tr("AFK after"), tr("Minutes without talking or writing. 0 means never."),
                          stepper("minuten", minuten(a.get("minuten")), tr("Minutes until AFK")))
                  + reihe(tr("When away or sound off"), tr("Minutes with status “away” or speakers off. 0 means "
                                                              "never."),
                          stepper("abwesend_minuten", minuten(a.get("abwesend_minuten")), tr("Minutes when away")))
                  + reihe(tr("AFK channel"), "", dd("channel", optionen, aktuell, tr("AFK channel")))
                  + reihe(tr("Bring back"), tr("As soon as someone talks or writes again."),
                          schalter("zurueckholen", a.get("zurueckholen"), tr("Bring back")))
                  + reihe(tr("Leave the music bot alone"), "", schalter("musikbot_ausnehmen", a.get("musikbot_ausnehmen"), tr("Leave the music bot alone")))
                  + unter(tr("Message after moving"), tr("Empty means no message."),
                          f"<textarea name=nachricht maxlength=1000>{e(a.get('nachricht') or '')}</textarea>")
                  + unter(tr("Never move these groups"), tr("The group “{name}” stays where it is anyway.", name=e(s["bot_gruppe"])),
                          chips("ausnahme_gruppen", gruppen, a.get("ausnahme_gruppen")))
                  + unter(tr("Never move in these channels"), "", kanal_chips) + "</div>")
        felder = {"teil": "afk", "leiste": "sl-afk"}
        if a.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-afk", li("mond"), tr("AFK mover"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def gruss_leiste(self, offen):
        b = self.bot.s["begruessung"]
        beispiel = str(b.get("text") or "").replace("{name}", "Lea").replace("{online}", "7")
        inhalt = ("<div class=reihen>"
                  + unter(tr("Text"), tr("Sent as a private message as soon as someone joins the server."),
                          f"<textarea name=text maxlength=1000 data-vorschau=gruss-vorschau>{e(b.get('text') or '')}</textarea>"
                          f"<div class=einfueg-reihe><span class=dim>{tr('Insert:')}</span>"
                          "<button type=button class=einfueg data-einfuegen='{name}'>{name}</button>"
                          "<button type=button class=einfueg data-einfuegen='{online}'>{online}</button></div>"
                          f"<div class=chat><span class=dim>{tr('This is how it looks in the chat')}</span><div class=z><b>Bot:</b> "
                          f"<span id=gruss-vorschau data-name=Lea data-online=7>{e(beispiel)}</span></div></div>")
                  + "</div>")
        felder = {"teil": "begruessung", "leiste": "sl-begruessung"}
        if b.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-begruessung", li("nachricht"), tr("Welcome message"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def raeume_leiste(self, d, offen):
        s = self.bot.s
        rm, rg = s["raeume"], s["raenge"]
        channels = d["channels"]
        pfade = self.pfade(channels)
        laufend = self.bot.daten["raeume"]
        knopf = channel_ref(channels, rm.get("knopf_cid"))
        oben = rm.get("eltern") == ""
        eltern = "0" if oben else find_channel(channels, rm.get("eltern"))
        eltern_opt = [("0", tr("Top level"))] + [(p, p) for c, p in pfade.items() if c != knopf and c not in laufend]
        eltern_wert = "0" if oben else pfade.get(eltern, rm.get("eltern") or "")
        if eltern is None and rm.get("eltern"):
            eltern_opt.insert(0, (rm.get("eltern"), tr("{name} (not found)", name=rm.get("eltern"))))
        besitzer = chips("besitzer_darf", [(k, tr(t)) for k, t, _ in BESITZER_RECHTE], rm.get("besitzer_darf"))
        gruppen = [(g.get("name", ""), g.get("name", "")) for g in d["gruppen"]
                   if g.get("name", "") != s["bot_gruppe"] and g["sgid"] not in self.rang_icons()]
        ab_rang = str(rm.get("ab_rang") or "")
        rang_opt = [("", tr("No rank"))] + [(str(st.get("name", "")), f"{st.get('name', '')} ({minuten(st.get('stunden')):g} h)")
                                          for st in rg.get("stufen") or []]
        if ab_rang and ab_rang not in [w for w, _ in rang_opt]:
            rang_opt.insert(1, (ab_rang, tr("{name} (not found)", name=ab_rang)))
        drin = collections.Counter(c["cid"] for c in d["clients"])
        liste = "".join(f"<li>{e(r.get('titel', ''))}<span class=muted>&nbsp;{tr('by {name}, {n} inside', name=e(r.get('name', '')), n=drin[cid])}</span></li>"
                        for cid, r in laufend.items())
        inhalt = ("<div class=reihen>"
                  + reihe(tr("Button channel is under"), tr("The rooms are created inside it as subchannels."),
                          dd("eltern", eltern_opt, eltern_wert, tr("Button channel is under")))
                  + unter(tr("Name of the button channel"), "", f"<input type=text name=knopf maxlength=40 value='{e(rm.get('knopf') or '')}'>")
                  + unter(tr("Room name"), tr("{name} becomes the name: “Lea's room”."),
                          f"<input type=text name=name maxlength=40 value='{e(rm.get('name') or '')}'>")
                  + reihe(tr("Delete when empty for"), tr("Minutes, at least 1."),
                          stepper("leer_minuten", minuten(rm.get("leer_minuten")), tr("Minutes until deletion"), "1"))
                  + unter(tr("The owner may do this in their room"), tr("They get the channel group “{name}” there.", name=BESITZER_GRUPPE), besitzer)
                  + unter(tr("Who may create a room"), tr("Nothing picked and no rank means: everyone."),
                          chips("erlaubte_gruppen", gruppen, rm.get("erlaubte_gruppen")))
                  + reihe(tr("Or from rank"), tr("Applies to this and all higher ranks."), dd("ab_rang", rang_opt, ab_rang, tr("From rank")))
                  + unter(tr("Open right now"), "", f"<ul class=regeln>{liste}</ul>" if liste else f"<p class='muted u-m0'>{tr('No own room open.')}</p>")
                  + "</div>")
        felder = {"teil": "raeume", "leiste": "sl-raeume"}
        if rm.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-raeume", li("tuer"), tr("Own rooms"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def neue_leiste(self, offen):
        nc = self.bot.s["neue_channels"]
        inhalt = ("<div class=reihen>"
                  + reihe(tr("Who may join"), tr("Admins only: groups that may go everywhere."),
                          dd("rein", [("alle", tr("All")), ("admins", tr("Admins only"))], nc.get("rein") or "alle", tr("Who may join")))
                  + reihe(tr("Who may upload"), tr("There is the upload channel for uploading."),
                          dd("hochladen", [("admins", tr("Admins only")), ("alle", tr("All"))], nc.get("hochladen") or "admins", tr("Who may upload")))
                  + "<p class=fussnote>" + tr("Only for new channels. You change existing ones under Channels → "
                                              "Permissions.") + "</p></div>")
        felder = {"teil": "neue_channels", "leiste": "sl-neue"}
        if nc.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-neue", li("ordner"), tr("New channels"), inhalt, offen, felder=felder, zu_link="/funktionen")

    # --- Bot → Musikbot ---

    def musikbot_seite(self, d):
        bot = self.bot
        m = bot.s["musikbot"]
        musik = bot.musik
        pfade = self.pfade(d["channels"]) if d else {}
        heimat = find_channel(d["channels"], m.get("heimat_channel")) if d else None
        adresse = str(m.get("oberflaeche") or "").strip()
        if not adresse.lower().startswith(("http://", "https://")):
            adresse = ""
        if musik:
            klasse, status = ("good", tr("on the server"))
            titel = e(musik["titel"]) if musik["titel"] else tr("Nothing is playing")
            ort = e(pfade.get(musik["cid"], "?"))
            zuhoerer = [c.get("client_nickname", "") for c in d["clients"] if c["cid"] == musik["cid"] and bot.ist_mensch(c)] if d else []
            hoeren = str(len(zuhoerer)) if zuhoerer else tr("nobody")
        else:
            klasse, status = "bad", tr("not on the server")
            titel, ort, hoeren = "–", "–", "–"
        knoepfe = []
        if adresse:
            knoepfe.append(f"<a class=btn href='{e(adresse)}' target=_blank rel='noopener noreferrer'>{tr('Open interface')}{li('rechts')}</a>")
        else:
            knoepfe.append(f"<button class=btn disabled title='{tr('Address missing in the settings')}'>{tr('Open interface')}</button>")
        if self.darf("musikbot"):
            daheim = bool(musik and musik["cid"] == heimat)
            aus = f" disabled title='{tr('Is already there')}'" if daheim else (f" disabled title='{tr('Not on the server')}'" if not musik else "")
            knoepfe.append(f"<form method=post action=/aktion>{versteckt(was='musikbot_holen')}"
                           f"<button class=btn{aus}>{tr('Back to {place}', place=e(m.get('heimat_channel') or '?'))}</button></form>")
        kv = "".join(f"<div><span class=dim>{k}</span><b>{v}</b></div>" for k, v in
                     ((tr("Playing"), titel), (tr("Is in"), ort), (tr("Listeners"), hoeren), (tr("Home"), e(m.get("heimat_channel") or "?"))))
        jetzt = (f"<section class='panel flach karte-sp'><div class=ph><h2>{tr('Now')}</h2><span class='state {klasse}'><span class=dot></span>"
                 f"{status}</span></div><div class=kv>{kv}</div><div class=knopfreihe2>{''.join(knoepfe)}</div>"
                 f"<p class='fussnote dim'>{tr('You control the music in its own interface.')}</p></section>")
        heim = e(m.get("heimat_channel") or "?")
        an = m.get("aktiv")
        afk = bot.s["afk"]
        regeln = []
        if minuten(m.get("allein_minuten")):
            regeln.append((an, tr("Back to {place} when it has been alone for {n} minutes", place=heim, n=f"{minuten(m.get('allein_minuten')):g}")))
        if minuten(m.get("ohne_musik_minuten")):
            regeln.append((an, tr("Back to {place} when no music has played for {n} minutes", place=heim, n=f"{minuten(m.get('ohne_musik_minuten')):g}")))
        regeln.append((bool(afk.get("musikbot_ausnehmen") or not afk.get("aktiv")), tr("The AFK mover always leaves it alone")))
        song = str(m.get("song_channel_id") or "0")
        regeln.append((song != "0", tr("A channel shows the current song")))
        zeilen = "".join(f"<div class=reihe><span class='regel{' an' if ok else ''}'>{li('haken' if ok else 'x')}</span>"
                         f"<div class=txt>{t}</div></div>" for ok, t in regeln)
        admin = self.ist_admin() and d
        kopf_schalter = self.schalt_form("musikbot", tr("Music bot rules"), an) if admin else (pill(tr("on"), "ok") if an else pill(tr("off")))
        fuss = (f"<div class='fk-fuss u-p-fuss'><span class=fk-stand>"
                f"{tr('Music bot: “{name}” · Home: {place}', name=e(m.get('name') or '?'), place=heim)}</span>{leiste_link('/musikbot', 'sl-musik', tr('Settings'))}</div>" if admin else "")
        regel_karte = (f"<section class='panel flach karte-sp' data-leiste-karte=sl-musik><div class=ph><h2>{tr('What the bot does with it')}</h2>"
                       f"<span class='u-ml-auto'>{kopf_schalter}</span></div><div class=reihen>{zeilen}</div>{fuss}</section>")
        leiste = self.musik_leiste(d, offen_param(self.path) == "sl-musik") if admin else ""
        return f"<div class=gleich2 data-flip>{jetzt}{regel_karte}</div>{leiste}"

    def musik_leiste(self, d, offen):
        m = self.bot.s["musikbot"]
        channels = d["channels"]
        pfade = self.pfade(channels)
        optionen, aktuell = self.kanal_optionen(channels, m.get("heimat_channel"))
        song = str(m.get("song_channel_id") or "0")
        song_opt = [("0", "Keiner")] + [(c, p) for c, p in pfade.items()]
        inhalt = ("<div class=reihen>"
                  + unter(tr("Name of the music bot"), tr("Part of the name is enough."),
                          f"<input type=text name=name maxlength=100 value='{e(m.get('name') or '')}'>")
                  + reihe(tr("Home"), tr("The bot brings it back here."), dd("heimat_channel", optionen, aktuell, tr("Home")))
                  + reihe(tr("Back when alone"), tr("Minutes without listeners. 0 means never."),
                          stepper("allein_minuten", minuten(m.get("allein_minuten")), tr("Minutes alone")))
                  + reihe(tr("Back when no music"), tr("Minutes without a song. 0 means never."),
                          stepper("ohne_musik_minuten", minuten(m.get("ohne_musik_minuten")), tr("Minutes without music")))
                  + reihe(tr("Channel with the title"), tr("The music bot renames it to the current song."),
                          dd("song_channel_id", song_opt, song, tr("Channel with the title")))
                  + reihe(tr("Sign for “playing”"), tr("Shown before the title while music is playing."),
                          f"<input type=text name=laeuft_zeichen maxlength=10 value='{e(m.get('laeuft_zeichen') or '')}' class='u-w80'>")
                  + unter(tr("Address of its interface"), tr("For the “Open interface” button."),
                          f"<input type=text name=oberflaeche maxlength=300 value='{e(m.get('oberflaeche') or '')}' placeholder='https://…'>")
                  + "</div>")
        felder = {"teil": "musikbot", "leiste": "sl-musik"}
        if m.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-musik", li("musik"), tr("Music bot"), inhalt, offen, felder=felder, zu_link="/musikbot")
