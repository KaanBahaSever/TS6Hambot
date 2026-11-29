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
            status = f"<span class='state good'><span class=dot></span>{tr('nachgesehen um {zeit}', zeit=uhrzeit(stand['zeit']))}</span>"
        else:
            status = f"<span class=state><span class=dot></span>{tr('noch nicht nachgesehen')}</span>"

        liste = tw.get("streamer") or []
        karten = []
        for login in liste:
            st = daten.get(login) or {}
            if st.get("live"):
                seit = twitch.startzeit(st.get("seit"))
                info = (f"<span class='dot bad'></span>{tr('live seit {zeit}', zeit=uhrzeit(seit)) if seit else 'live'} · "
                        f"{e(st.get('titel') or '')}")
            else:
                info = "offline" if st else tr("noch nicht abgefragt")
            menue = (f"<details class='k-menue menu'><summary class='ibtn ohne' aria-label='{tr('Mehr zu {name}', name=e(login))}'>{li('punkte')}"
                     f"</summary><div class=k-pop><a class=k-link href='https://twitch.tv/{e(login)}' target=_blank "
                     f"rel='noopener noreferrer'>{li('rechts')}{tr('Auf Twitch ansehen')}</a>"
                     f"<form method=post action=/einstellungen data-frage='{tr('{name} entfernen?', name=e(login))}'>"
                     f"{versteckt(teil='twitch_streamer', weg=login)}<button class=gefahr>{li('x')}{tr('Entfernen')}</button></form>"
                     f"</div></details>")
            karten.append(f"<li class=luecke></li><li class='kkarte streamer'>{avatar(login)}<div class=lp-nm>"
                          f"<b>{e(login)}</b><small>{info}</small></div>{menue}</li>")
        leer = ("" if liste else "<p class='muted u-p-leer u-m0'>"
                + tr("Noch keine Streamer. Mit „+ Streamer“ kommt der erste dazu.") + "</p>")
        voll = len(liste) >= twitch.STREAMER_HOECHSTENS
        plus = f"<button type=button class=btn data-dialog=dg-streamer{' disabled' if voll else ''}>{li('plus')}Streamer</button>"
        streamer = (f"<section class='panel flach'><div class=ph><h2>Streamer</h2><span class=count>"
                    f"{tr('{n} von {max} · alle {s} Sekunden', n=len(liste), max=twitch.STREAMER_HOECHSTENS, s=e(tw.get('intervall') or 90))}</span></div>"
                    f"<ol class=kliste>{''.join(karten)}</ol>{leer}"
                    f"<div class='fk-fuss u-p-fuss'><span class=fk-stand>"
                    f"{tr('Wer schon live ist, kommt beim nächsten Stream.')}</span>{plus}</div></section>")
        dialog = (f"<dialog class=bestaetigen id=dg-streamer aria-labelledby=dg-streamer-t><form method=post "
                  f"action=/einstellungen>{versteckt(teil='twitch_streamer')}<div class=b-inhalt>"
                  f"<h2 id=dg-streamer-t>{tr('Streamer hinzufügen')}</h2>"
                  f"<p>{tr('Der Bot meldet im TeamSpeak, sobald dieser Kanal auf Twitch live geht.')}</p>"
                  f"<label class=feld><span>{tr('Twitch-Name oder Link')}</span><input type=text name=neu "
                  f"maxlength=100 required autocomplete=off spellcheck=false placeholder='{tr('z. B. twitch.tv/name')}'></label></div>"
                  f"<div class=b-fuss><button type=button class='btn leise' data-dialog-zu>{tr('Abbrechen')}</button>"
                  f"<button class='btn primary'>{tr('Hinzufügen')}</button></div></form></dialog>")

        hat_secret = bool(str(tw.get("client_secret") or "").strip())
        eingetragen = bool(str(tw.get("client_id") or "").strip()) and hat_secret
        zugang = (f"<section class='panel flach' data-leiste-karte=sl-zugang><div class=ph><h2>{tr('Zugang zu Twitch')}</h2>"
                  + (pill(tr("eingetragen"), "ok") if eingetragen else pill(tr("fehlt"), "warn")) + "</div><div class=reihen>"
                  + reihe(tr("Client-ID und Secret"), tr("Von dev.twitch.tv. Das Secret ist geheim und wird nie wieder angezeigt."),
                          leiste_link("/twitch", "sl-zugang", tr("Ändern"))) + "</div></section>")

        if tw.get("ziel") == "meiste":
            ziel_text = tr("In den Channel mit den meisten Leuten")
        else:
            ziel_text = tr("In den Chat von „{name}“", name=e(tw.get("channel") or "?"))
        vorlage = str(tw.get("text") or "")
        beispiel = next(iter(liste), "streamer")
        bsp = daten.get(beispiel) or {}
        stream = {"user_name": bsp.get("name") or beispiel, "title": bsp.get("titel") or tr("Gemütlicher Abend mit euch"),
                  "game_name": bsp.get("spiel") or "Just Chatting"}
        vorschau = twitch.meldung(vorlage, beispiel, stream)
        absender = str(tw.get("name") or "").strip() or s.get("bot_name") or "serveradmin"
        werte = {"name": twitch.ohne_bbcode(stream["user_name"], 40), "titel": twitch.ohne_bbcode(stream["title"], 200),
                 "spiel": twitch.ohne_bbcode(stream["game_name"], 60), "link": f"https://twitch.tv/{beispiel}"}
        daten_attr = " ".join(f"data-{k}='{e(v)}'" for k, v in werte.items())
        einfueg = "".join(f"<button type=button class=einfueg data-einfuegen='{{{k}}}'>{{{k}}}</button>" for k in werte)
        meldung = (f"<form method=post action=/einstellungen class='panel flach' data-entwurf data-leiste-karte=sl-meldung>"
                   f"{versteckt(teil='twitch_text')}<div class=ph><h2>{tr('Meldung')}</h2>{status}</div><div class=reihen>"
                   + reihe(tr("Wohin"), ziel_text, leiste_link("/twitch", "sl-meldung", tr("Einstellen")))
                   + unter(tr("Text"), "", f"<textarea name=text maxlength=500 data-vorschau=tw-vorschau>{e(vorlage)}</textarea>"
                           f"<div class=einfueg-reihe><span class=dim>{tr('Einfügen:')}</span>{einfueg}</div>"
                           f"<div class=chat><span class=dim>{tr('So sieht es im Chat aus')}</span><div class=z><b>{e(absender)}:</b> "
                           f"<span id=tw-vorschau {daten_attr}>{e(vorschau)}</span></div></div>"
                           f"<div><button type=submit class=btn form=twitchtest>{li('senden')}{tr('Testmeldung schicken')}</button></div>")
                   + "</div></form>"
                   f"<form id=twitchtest method=post action=/einstellungen>{versteckt(teil='twitch_test')}</form>")
        wort = tr("Twitch-Meldungen ausschalten") if an else tr("Twitch-Meldungen einschalten")
        schalt = (f"<form method=post action=/einstellungen class='schnell tw-schalter'>{versteckt(teil='twitch_schalten')}"
                  f"<span class=dim>{tr('Meldungen an') if an else tr('Meldungen aus')}</span><button class='schalter knopf' name=aktiv "
                  f"value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} aria-label='{wort}'>"
                  f"<span class=spur></span></button></form>")
        leisten = (self.twitch_zugang_leiste(offen == "sl-zugang", hat_secret)
                   + self.twitch_meldung_leiste(d, offen == "sl-meldung"))
        return (f"{schalt}<div class=gleich data-flip>{streamer}<div class=spalte>{zugang}{meldung}</div></div>"
                f"{dialog}{leisten}")

    def twitch_zugang_leiste(self, offen, hat_secret):
        tw = self.bot.s["twitch"]
        secret_hilfe = (tr("Ist gespeichert. Leer lassen, dann bleibt es.") if hat_secret
                        else tr("Geheim, nicht in Chats oder auf Screenshots zeigen."))
        inhalt = ("<div class=reihen>"
                  + unter(tr("Client-ID"), tr("Von dev.twitch.tv/console."),
                          f"<input type=text name=client_id maxlength=64 autocomplete=off spellcheck=false "
                          f"value='{e(tw.get('client_id') or '')}'>")
                  + unter(tr("Client-Secret"), secret_hilfe,
                          f"<input type=password name=client_secret maxlength=64 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unverändert') + chr(39) if hat_secret else ''}>")
                  + "</div>")
        return schublade("sl-zugang", li("schloss"), tr("Zugang zu Twitch"), inhalt, offen,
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
                  + reihe(tr("Wohin"), tr("„Meiste Leute“ zählt nur echte Leute, keine Bots."),
                          dd("ziel", [("channel", tr("Fester Channel")), ("meiste", tr("Meiste Leute"))],
                             "meiste" if tw.get("ziel") == "meiste" else "channel", tr("Wohin")))
                  + reihe(tr("Fester Channel"), tr("Ohne Passwort. Bei „meiste Leute“ der Ersatz."),
                          dd("channel", optionen, aktuell, tr("Fester Channel")))
                  + reihe(tr("Wenn niemand da ist"), tr("Nur bei „meiste Leute“."),
                          dd("ersatz", [("channel", tr("In den festen Channel")), ("nichts", tr("Gar nicht melden"))],
                             "nichts" if tw.get("ersatz") == "nichts" else "channel", tr("Wenn niemand da ist")))
                  + reihe(tr("AFK-Channel auslassen"), tr("Bei „meiste Leute“."),
                          schalter("meiste_ohne_afk", tw.get("meiste_ohne_afk", True), tr("AFK-Channel auslassen")))
                  + unter(tr("Diese Channels auslassen"), tr("Channels mit Passwort und volle lässt der Bot sowieso aus."), aus_chips)
                  + unter(tr("Absendername"), tr("So steht die Meldung im Chat, z. B. „Twitch“."),
                          f"<input type=text name=name maxlength=30 value='{e(tw.get('name') or '')}' "
                          f"placeholder='{e(s.get('bot_name') or 'serveradmin')}'>")
                  + reihe(tr("Nachsehen alle"), f"Sekunden, {twitch.INTERVALL_MIN} bis {twitch.INTERVALL_MAX}.",
                          f"<input type=number name=intervall min={twitch.INTERVALL_MIN} max={twitch.INTERVALL_MAX} "
                          f"value='{e(tw.get('intervall') or 90)}' class='u-w100'>")
                  + "</div>")
        return schublade("sl-meldung", li("funk"), tr("Meldung"), inhalt, offen,
                         felder={"teil": "twitch_optionen", "leiste": "sl-meldung"}, zu_link="/twitch")
