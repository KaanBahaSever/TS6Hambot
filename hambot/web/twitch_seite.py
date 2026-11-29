"""
Bot → Twitch (Klickdummy v7): links die Streamer, „+ Streamer“ öffnet einen Dialog. Rechts der Zugang und die Meldung:
der Text gleich in der Karte (mit Speichern-Leiste), Wohin und wie oft in der Seitenleiste.
Gespeichert wird wie bisher über /einstellungen (teil=twitch_…).
"""

from .. import twitch
from ..hilfen import find_channel
from .aussehen import avatar, e, li, pill, uhrzeit, versteckt
from .teile import dd, leiste_link, offen_param, reihe, schalter, schublade, unter
from ..sprache import tr


class TwitchSeiten:
    """Teil der Klasse Webseite (web/server.py)."""

    def twitch_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        s = self.bot.s
        tw = s["twitch"]
        daten = self.bot.daten.get("twitch") or {}
        stand = self.bot.twitch_stand
        offen = offen_param(self.path)
        an = bool(tw.get("aktiv"))
        if stand.get("fehler"):
            status = f"<span class='state bad'><span class=dot></span>{e(stand['fehler'])}</span>"
        elif stand.get("zeit"):
            status = f"<span class='state good'><span class=dot></span>{tr('checked at {time}', time=uhrzeit(stand['zeit']))}</span>"
        else:
            status = f"<span class=state><span class=dot></span>{tr('not checked yet')}</span>"

        liste = tw.get("streamer") or []
        karten = []
        for login in liste:
            st = daten.get(login) or {}
            if st.get("live"):
                seit = twitch.startzeit(st.get("seit"))
                info = (f"<span class='dot bad'></span>{tr('live since {time}', time=uhrzeit(seit)) if seit else 'live'} · "
                        f"{e(st.get('titel') or '')}")
            else:
                info = "offline" if st else tr("not queried yet")
            menue = (f"<details class='k-menue menu'><summary class='ibtn ohne' aria-label='{tr('More about {name}', name=e(login))}'>{li('punkte')}"
                     f"</summary><div class=k-pop><a class=k-link href='https://twitch.tv/{e(login)}' target=_blank "
                     f"rel='noopener noreferrer'>{li('rechts')}{tr('View on Twitch')}</a>"
                     f"<form method=post action=/einstellungen data-frage='{tr('Remove {name}?', name=e(login))}'>"
                     f"{versteckt(teil='twitch_streamer', weg=login)}<button class=gefahr>{li('x')}{tr('Remove')}</button></form>"
                     f"</div></details>")
            karten.append(f"<li class=luecke></li><li class='kkarte streamer'>{avatar(login)}<div class=lp-nm>"
                          f"<b>{e(login)}</b><small>{info}</small></div>{menue}</li>")
        leer = ("" if liste else "<p class='muted u-p-leer u-m0'>"
                + tr("No streamers yet. “+ Streamer” adds the first one.") + "</p>")
        voll = len(liste) >= twitch.STREAMER_HOECHSTENS
        plus = f"<button type=button class=btn data-dialog=dg-streamer{' disabled' if voll else ''}>{li('plus')}Streamer</button>"
        streamer = (f"<section class='panel flach'><div class=ph><h2>Streamer</h2><span class=count>"
                    f"{tr('{n} of {max} · every {seconds} seconds', n=len(liste), max=twitch.STREAMER_HOECHSTENS, seconds=e(tw.get('intervall') or 90))}</span></div>"
                    f"<ol class=kliste>{''.join(karten)}</ol>{leer}"
                    f"<div class='fk-fuss u-p-fuss'><span class=fk-stand>"
                    f"{tr('Whoever is live already gets announced on the next stream.')}</span>{plus}</div></section>")
        dialog = (f"<dialog class=bestaetigen id=dg-streamer aria-labelledby=dg-streamer-t><form method=post "
                  f"action=/einstellungen>{versteckt(teil='twitch_streamer')}<div class=b-inhalt>"
                  f"<h2 id=dg-streamer-t>{tr('Add streamer')}</h2>"
                  f"<p>{tr('The bot announces in TeamSpeak as soon as this channel goes live on Twitch.')}</p>"
                  f"<label class=feld><span>{tr('Twitch name or link')}</span><input type=text name=neu "
                  f"maxlength=100 required autocomplete=off spellcheck=false placeholder='{tr('e.g. twitch.tv/name')}'></label></div>"
                  f"<div class=b-fuss><button type=button class='btn leise' data-dialog-zu>{tr('Cancel')}</button>"
                  f"<button class='btn primary'>{tr('Add')}</button></div></form></dialog>")

        hat_secret = bool(str(tw.get("client_secret") or "").strip())
        eingetragen = bool(str(tw.get("client_id") or "").strip()) and hat_secret
        zugang = (f"<section class='panel flach' data-leiste-karte=sl-zugang><div class=ph><h2>{tr('Access to Twitch')}</h2>"
                  + (pill(tr("entered"), "ok") if eingetragen else pill(tr("missing"), "warn")) + "</div><div class=reihen>"
                  + reihe(tr("Client ID and secret"), tr("From dev.twitch.tv. The secret is secret and never shown "
                                                         "again."),
                          leiste_link("/twitch", "sl-zugang", tr("Change"))) + "</div></section>")

        if tw.get("ziel") == "meiste":
            ziel_text = tr("To the channel with the most people")
        else:
            ziel_text = tr("To the chat of “{name}”", name=e(tw.get("channel") or "?"))
        vorlage = str(tw.get("text") or "")
        beispiel = next(iter(liste), "streamer")
        bsp = daten.get(beispiel) or {}
        stream = {"user_name": bsp.get("name") or beispiel, "title": bsp.get("titel") or tr("Cozy evening with you"),
                  "game_name": bsp.get("spiel") or "Just Chatting"}
        vorschau = twitch.meldung(vorlage, beispiel, stream)
        absender = str(tw.get("name") or "").strip() or s.get("bot_name") or "serveradmin"
        werte = {"name": twitch.ohne_bbcode(stream["user_name"], 40), "titel": twitch.ohne_bbcode(stream["title"], 200),
                 "spiel": twitch.ohne_bbcode(stream["game_name"], 60), "link": f"https://twitch.tv/{beispiel}"}
        daten_attr = " ".join(f"data-{k}='{e(v)}'" for k, v in werte.items())
        einfueg = "".join(f"<button type=button class=einfueg data-einfuegen='{{{k}}}'>{{{k}}}</button>" for k in werte)
        meldung = (f"<form method=post action=/einstellungen class='panel flach' data-entwurf data-leiste-karte=sl-meldung>"
                   f"{versteckt(teil='twitch_text')}<div class=ph><h2>{tr('Announcement')}</h2>{status}</div><div class=reihen>"
                   + reihe(tr("Where"), ziel_text, leiste_link("/twitch", "sl-meldung", tr("Settings")))
                   + unter(tr("Text"), "", f"<textarea name=text maxlength=500 data-vorschau=tw-vorschau>{e(vorlage)}</textarea>"
                           f"<div class=einfueg-reihe><span class=dim>{tr('Insert:')}</span>{einfueg}</div>"
                           f"<div class=chat><span class=dim>{tr('This is how it looks in the chat')}</span><div class=z><b>{e(absender)}:</b> "
                           f"<span id=tw-vorschau {daten_attr}>{e(vorschau)}</span></div></div>"
                           f"<div><button type=submit class=btn form=twitchtest>{li('senden')}{tr('Send test announcement')}</button></div>")
                   + "</div></form>"
                   f"<form id=twitchtest method=post action=/einstellungen>{versteckt(teil='twitch_test')}</form>")
        wort = tr("Turn off Twitch announcements") if an else tr("Turn on Twitch announcements")
        schalt = (f"<form method=post action=/einstellungen class='schnell tw-schalter'>{versteckt(teil='twitch_schalten')}"
                  f"<span class=dim>{tr('Announcements on') if an else tr('Announcements off')}</span><button class='schalter knopf' name=aktiv "
                  f"value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} aria-label='{wort}'>"
                  f"<span class=spur></span></button></form>")
        leisten = (self.twitch_zugang_leiste(offen == "sl-zugang", hat_secret)
                   + self.twitch_meldung_leiste(d, offen == "sl-meldung"))
        return (f"{schalt}<div class=gleich data-flip>{streamer}<div class=spalte>{zugang}{meldung}</div></div>"
                f"{dialog}{leisten}")

    def twitch_zugang_leiste(self, offen, hat_secret):
        tw = self.bot.s["twitch"]
        secret_hilfe = (tr("Is saved. Leave empty to keep it.") if hat_secret
                        else tr("Secret, don't show it in chats or screenshots."))
        inhalt = ("<div class=reihen>"
                  + unter(tr("Client ID"), tr("From dev.twitch.tv/console."),
                          f"<input type=text name=client_id maxlength=64 autocomplete=off spellcheck=false "
                          f"value='{e(tw.get('client_id') or '')}'>")
                  + unter(tr("Client secret"), secret_hilfe,
                          f"<input type=password name=client_secret maxlength=64 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unchanged') + chr(39) if hat_secret else ''}>")
                  + "</div>")
        return schublade("sl-zugang", li("schloss"), tr("Access to Twitch"), inhalt, offen,
                         felder={"teil": "twitch_zugang", "leiste": "sl-zugang"}, zu_link="/twitch")

    def twitch_meldung_leiste(self, d, offen):
        s = self.bot.s
        tw = s["twitch"]
        channels = d["channels"]
        pfade = self.pfade(channels)
        optionen, aktuell = self.kanal_optionen(channels, tw.get("channel"))
        aus = {find_channel(channels, p) for p in tw.get("meiste_ausnahmen") or []}
        aus_chips = "<div class=lchips>" + "".join(
            f"<label class=lchip><input type=checkbox name=meiste_ausnahmen value='{e(p)}'{' checked' if c in aus else ''}>"
            f"{e(p)}</label>" for c, p in pfade.items()) + "</div>"
        inhalt = ("<div class=reihen>"
                  + reihe(tr("Where"), tr("“Most people” only counts real people, no bots."),
                          dd("ziel", [("channel", tr("Fixed channel")), ("meiste", tr("Most people"))],
                             "meiste" if tw.get("ziel") == "meiste" else "channel", tr("Where")))
                  + reihe(tr("Fixed channel"), tr("Without a password. The fallback for “most people”."),
                          dd("channel", optionen, aktuell, tr("Fixed channel")))
                  + reihe(tr("When nobody is around"), tr("Only with “most people”."),
                          dd("ersatz", [("channel", tr("To the fixed channel")), ("nichts", tr("Don't announce"))],
                             "nichts" if tw.get("ersatz") == "nichts" else "channel", tr("When nobody is around")))
                  + reihe(tr("Skip the AFK channel"), tr("With “most people”."),
                          schalter("meiste_ohne_afk", tw.get("meiste_ohne_afk", True), tr("Skip the AFK channel")))
                  + unter(tr("Skip these channels"), tr("The bot skips channels with a password and full ones "
                                                             "anyway."), aus_chips)
                  + unter(tr("Sender name"), tr("This is how the announcement appears in the chat, e.g. “Twitch”."),
                          f"<input type=text name=name maxlength=30 value='{e(tw.get('name') or '')}' "
                          f"placeholder='{e(s.get('bot_name') or 'serveradmin')}'>")
                  + reihe(tr("Check every"), f"Sekunden, {twitch.INTERVALL_MIN} bis {twitch.INTERVALL_MAX}.",
                          f"<input type=number name=intervall min={twitch.INTERVALL_MIN} max={twitch.INTERVALL_MAX} "
                          f"value='{e(tw.get('intervall') or 90)}' class='u-w100'>")
                  + "</div>")
        return schublade("sl-meldung", li("funk"), tr("Announcement"), inhalt, offen,
                         felder={"teil": "twitch_optionen", "leiste": "sl-meldung"}, zu_link="/twitch")
