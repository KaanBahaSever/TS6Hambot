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
            optionen.insert(0, ("", leer_text or tr("Bitte wählen")))
            return optionen, ""
        if cid is None:
            optionen.insert(0, (aktuell, tr("{name} (nicht gefunden)", name=aktuell)))
            return optionen, aktuell
        return optionen, pfade.get(cid, aktuell)

    def schalt_form(self, teil, titel, an):
        """Der Schalter auf der Karte: eigenes kleines Formular, wirkt sofort."""
        wort = tr("{name} ausschalten", name=titel) if an else tr("{name} einschalten", name=titel)
        return (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='schalten', was=teil)}"
                f"<button class='schalter knopf' name=aktiv value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} "
                f"title='{wort}' aria-label='{wort}'><span class=spur></span></button></form>")

    def fkarte(self, teil, ic, titel, an, text, stand, sid=None, link=None):
        knopf = (f"<a class=btn href='{link}'>{tr('Öffnen')}{li('rechts')}</a>" if link else
                 leiste_link("/funktionen", sid, tr("Einstellen")))
        schalt = self.schalt_form(teil, titel, an) if not link else ""
        return (f"<article class='panel fkarte{' an' if an else ''}' data-leiste-karte='{sid or ''}'>"
                f"<div class=fk-kopf><span class=fico>{li(ic)}</span><b>{titel}</b>{schalt}</div><p>{text}</p>"
                f"<div class=fk-fuss>{pill(tr('An'), 'ok') if an else pill(tr('Aus'))}<span class=fk-stand>{stand}</span>{knopf}</div></article>")

    def funktionen_seite(self, d):
        if not d:
            return self.nicht_verbunden()
        s = self.bot.s
        offen = offen_param(self.path)
        a, b, rm, nc, m, rg = s["afk"], s["begruessung"], s["raeume"], s["neue_channels"], s["musikbot"], s["raenge"]
        if not minuten(a.get("minuten")) and not minuten(a.get("abwesend_minuten")):
            afk_stand = tr("keine Zeit eingestellt")
        else:
            afk_stand = " · ".join(x for x in (
                tr("nach {n} min still", n=f"{minuten(a.get('minuten')):g}") if minuten(a.get("minuten")) else "",
                tr("abwesend nach {n} min", n=f"{minuten(a.get('abwesend_minuten')):g}") if minuten(a.get("abwesend_minuten")) else "") if x)
        text = str(b.get("text") or "").strip()
        gruss_stand = f"„{e(text[:28])}{'…' if len(text) > 28 else ''}“" if text else tr("noch kein Text")
        raeume_offen = len(self.bot.daten["raeume"])
        karten = [
            self.fkarte("afk", "mond", tr("AFK-Mover"), a.get("aktiv"),
                        tr("Schiebt Inaktive in den AFK-Channel und holt sie zurück."), afk_stand, "sl-afk"),
            self.fkarte("begruessung", "nachricht", tr("Begrüßung"), b.get("aktiv"),
                        tr("Schreibt allen, die kommen, eine Nachricht."), gruss_stand, "sl-begruessung"),
            self.fkarte("raeume", "tuer", tr("Eigene Räume"), rm.get("aktiv"),
                        tr("Eigener Raum per Knopf-Channel, leer wird er gelöscht."),
                        tr("1 Raum offen") if raeume_offen == 1 else tr("{n} Räume offen", n=raeume_offen), "sl-raeume"),
            self.fkarte("neue_channels", "ordner", tr("Neue Channels"), nc.get("aktiv"),
                        tr("Stellt neue Channels einmal so ein, wie du willst."),
                        tr("Rein: {rein} · Hochladen: {hoch}", rein=tr("nur Admins") if nc.get("rein") == "admins" else tr("alle"),
                           hoch=tr("alle") if nc.get("hochladen") == "alle" else tr("nur Admins")), "sl-neue"),
            self.fkarte("musikbot", "musik", tr("Musikbot-Regeln"), m.get("aktiv"),
                        tr("Holt ihn zurück, wenn er allein ist oder nichts spielt."),
                        tr("Zuhause: {ort}", ort=e(m.get("heimat_channel") or tr("noch nicht gewählt"))), link="/musikbot"),
            self.fkarte("raenge", "rang", tr("Ränge"), rg.get("aktiv"), tr("Vergibt Ränge nach Online-Zeit, mit Abzeichen."),
                        tr("{n} Ränge", n=len(rg.get("stufen") or [])), link="/raenge"),
        ]
        leisten = (self.afk_leiste(d, offen == "sl-afk") + self.gruss_leiste(offen == "sl-begruessung")
                   + self.raeume_leiste(d, offen == "sl-raeume") + self.neue_leiste(offen == "sl-neue"))
        return ("<p class=hint>" + tr("Was der Bot von selbst macht. Der Schalter wirkt sofort, „Einstellen“ öffnet rechts die Einzelheiten.")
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
                  + reihe(tr("Ins AFK nach"), tr("Minuten ohne Sprechen oder Schreiben. 0 heißt nie."),
                          stepper("minuten", minuten(a.get("minuten")), tr("Minuten bis AFK")))
                  + reihe(tr("Bei Abwesend oder Ton aus"), tr("Minuten mit Status „Abwesend“ oder Lautsprecher aus. 0 heißt nie."),
                          stepper("abwesend_minuten", minuten(a.get("abwesend_minuten")), tr("Minuten bei Abwesend")))
                  + reihe(tr("AFK-Channel"), "", dd("channel", optionen, aktuell, tr("AFK-Channel")))
                  + reihe(tr("Zurückholen"), tr("Sobald jemand wieder spricht oder schreibt."),
                          schalter("zurueckholen", a.get("zurueckholen"), tr("Zurückholen")))
                  + reihe(tr("Musikbot in Ruhe lassen"), "", schalter("musikbot_ausnehmen", a.get("musikbot_ausnehmen"), tr("Musikbot in Ruhe lassen")))
                  + unter(tr("Nachricht nach dem Verschieben"), tr("Leer heißt keine Nachricht."),
                          f"<textarea name=nachricht maxlength=1000>{e(a.get('nachricht') or '')}</textarea>")
                  + unter(tr("Diese Gruppen nie verschieben"), tr("Die Gruppe „{name}“ bleibt sowieso, wo sie ist.", name=e(s["bot_gruppe"])),
                          chips("ausnahme_gruppen", gruppen, a.get("ausnahme_gruppen")))
                  + unter(tr("In diesen Channels nie verschieben"), "", kanal_chips) + "</div>")
        felder = {"teil": "afk", "leiste": "sl-afk"}
        if a.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-afk", li("mond"), tr("AFK-Mover"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def gruss_leiste(self, offen):
        b = self.bot.s["begruessung"]
        beispiel = str(b.get("text") or "").replace("{name}", "Lea").replace("{online}", "7")
        inhalt = ("<div class=reihen>"
                  + unter(tr("Text"), tr("Kommt als private Nachricht, sobald jemand den Server betritt."),
                          f"<textarea name=text maxlength=1000 data-vorschau=gruss-vorschau>{e(b.get('text') or '')}</textarea>"
                          f"<div class=einfueg-reihe><span class=dim>{tr('Einfügen:')}</span>"
                          "<button type=button class=einfueg data-einfuegen='{name}'>{name}</button>"
                          "<button type=button class=einfueg data-einfuegen='{online}'>{online}</button></div>"
                          f"<div class=chat><span class=dim>{tr('So sieht es im Chat aus')}</span><div class=z><b>Bot:</b> "
                          f"<span id=gruss-vorschau data-name=Lea data-online=7>{e(beispiel)}</span></div></div>")
                  + "</div>")
        felder = {"teil": "begruessung", "leiste": "sl-begruessung"}
        if b.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-begruessung", li("nachricht"), tr("Begrüßung"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def raeume_leiste(self, d, offen):
        s = self.bot.s
        rm, rg = s["raeume"], s["raenge"]
        channels = d["channels"]
        pfade = self.pfade(channels)
        laufend = self.bot.daten["raeume"]
        knopf = channel_ref(channels, rm.get("knopf_cid"))
        oben = rm.get("eltern") == ""
        eltern = "0" if oben else find_channel(channels, rm.get("eltern"))
        eltern_opt = [("0", tr("Oberste Ebene"))] + [(p, p) for c, p in pfade.items() if c != knopf and c not in laufend]
        eltern_wert = "0" if oben else pfade.get(eltern, rm.get("eltern") or "")
        if eltern is None and rm.get("eltern"):
            eltern_opt.insert(0, (rm.get("eltern"), tr("{name} (nicht gefunden)", name=rm.get("eltern"))))
        besitzer = chips("besitzer_darf", [(k, tr(t)) for k, t, _ in BESITZER_RECHTE], rm.get("besitzer_darf"))
        gruppen = [(g.get("name", ""), g.get("name", "")) for g in d["gruppen"]
                   if g.get("name", "") != s["bot_gruppe"] and g["sgid"] not in self.rang_icons()]
        ab_rang = str(rm.get("ab_rang") or "")
        rang_opt = [("", tr("Kein Rang"))] + [(str(st.get("name", "")), f"{st.get('name', '')} ({minuten(st.get('stunden')):g} h)")
                                          for st in rg.get("stufen") or []]
        if ab_rang and ab_rang not in [w for w, _ in rang_opt]:
            rang_opt.insert(1, (ab_rang, tr("{name} (nicht gefunden)", name=ab_rang)))
        drin = collections.Counter(c["cid"] for c in d["clients"])
        liste = "".join(f"<li>{e(r.get('titel', ''))}<span class=muted>&nbsp;{tr('von {name}, {n} drin', name=e(r.get('name', '')), n=drin[cid])}</span></li>"
                        for cid, r in laufend.items())
        inhalt = ("<div class=reihen>"
                  + reihe(tr("Knopf-Channel liegt unter"), tr("Die Räume entstehen darin als Unterchannels."),
                          dd("eltern", eltern_opt, eltern_wert, tr("Knopf-Channel liegt unter")))
                  + unter(tr("Name des Knopf-Channels"), "", f"<input type=text name=knopf maxlength=40 value='{e(rm.get('knopf') or '')}'>")
                  + unter(tr("Name der Räume"), tr("{name} wird zum Namen: „Leas Raum“, bei Namen auf s „Jonas' Raum“."),
                          f"<input type=text name=name maxlength=40 value='{e(rm.get('name') or '')}'>")
                  + reihe(tr("Löschen, wenn leer seit"), tr("Minuten, mindestens 1."),
                          stepper("leer_minuten", minuten(rm.get("leer_minuten")), tr("Minuten bis zum Löschen"), "1"))
                  + unter(tr("Der Besitzer darf in seinem Raum"), tr("Er bekommt dort die Channelgruppe „{name}“.", name=BESITZER_GRUPPE), besitzer)
                  + unter(tr("Wer darf sich einen Raum machen"), tr("Nichts gewählt und kein Rang heißt: alle."),
                          chips("erlaubte_gruppen", gruppen, rm.get("erlaubte_gruppen")))
                  + reihe(tr("Oder ab Rang"), tr("Gilt für diesen und alle höheren Ränge."), dd("ab_rang", rang_opt, ab_rang, tr("Ab Rang")))
                  + unter(tr("Gerade offen"), "", f"<ul class=regeln>{liste}</ul>" if liste else f"<p class='muted u-m0'>{tr('Kein eigener Raum offen.')}</p>")
                  + "</div>")
        felder = {"teil": "raeume", "leiste": "sl-raeume"}
        if rm.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-raeume", li("tuer"), tr("Eigene Räume"), inhalt, offen, felder=felder, zu_link="/funktionen")

    def neue_leiste(self, offen):
        nc = self.bot.s["neue_channels"]
        inhalt = ("<div class=reihen>"
                  + reihe(tr("Wer darf rein"), tr("Nur Admins: Gruppen, die überall hindürfen."),
                          dd("rein", [("alle", tr("Alle")), ("admins", tr("Nur Admins"))], nc.get("rein") or "alle", tr("Wer darf rein")))
                  + reihe(tr("Wer darf hochladen"), tr("Zum Hochladen gibt es den Upload-Channel."),
                          dd("hochladen", [("admins", tr("Nur Admins")), ("alle", tr("Alle"))], nc.get("hochladen") or "admins", tr("Wer darf hochladen")))
                  + "<p class=fussnote>" + tr("Gilt nur für neue Channels. Bestehende änderst du unter Channels → Rechte.") + "</p></div>")
        felder = {"teil": "neue_channels", "leiste": "sl-neue"}
        if nc.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-neue", li("ordner"), tr("Neue Channels"), inhalt, offen, felder=felder, zu_link="/funktionen")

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
            klasse, status = ("good", tr("auf dem Server"))
            titel = e(musik["titel"]) if musik["titel"] else tr("Gerade läuft nichts")
            ort = e(pfade.get(musik["cid"], "?"))
            zuhoerer = [c.get("client_nickname", "") for c in d["clients"] if c["cid"] == musik["cid"] and bot.ist_mensch(c)] if d else []
            hoeren = str(len(zuhoerer)) if zuhoerer else tr("niemand")
        else:
            klasse, status = "bad", tr("nicht auf dem Server")
            titel, ort, hoeren = "–", "–", "–"
        knoepfe = []
        if adresse:
            knoepfe.append(f"<a class=btn href='{e(adresse)}' target=_blank rel='noopener noreferrer'>{tr('Oberfläche öffnen')}{li('rechts')}</a>")
        else:
            knoepfe.append(f"<button class=btn disabled title='{tr('Adresse fehlt in den Einstellungen')}'>{tr('Oberfläche öffnen')}</button>")
        if self.darf("musikbot"):
            daheim = bool(musik and musik["cid"] == heimat)
            aus = f" disabled title='{tr('Ist schon dort')}'" if daheim else (f" disabled title='{tr('Nicht auf dem Server')}'" if not musik else "")
            knoepfe.append(f"<form method=post action=/aktion>{versteckt(was='musikbot_holen')}"
                           f"<button class=btn{aus}>{tr('Zurück nach {ort}', ort=e(m.get('heimat_channel') or '?'))}</button></form>")
        kv = "".join(f"<div><span class=dim>{k}</span><b>{v}</b></div>" for k, v in
                     ((tr("Spielt"), titel), (tr("Ist in"), ort), (tr("Zuhörer"), hoeren), (tr("Zuhause"), e(m.get("heimat_channel") or "?"))))
        jetzt = (f"<section class='panel flach karte-sp'><div class=ph><h2>{tr('Jetzt')}</h2><span class='state {klasse}'><span class=dot></span>"
                 f"{status}</span></div><div class=kv>{kv}</div><div class=knopfreihe2>{''.join(knoepfe)}</div>"
                 f"<p class='fussnote dim'>{tr('Musik steuerst du in seiner Oberfläche.')}</p></section>")
        heim = e(m.get("heimat_channel") or "?")
        an = m.get("aktiv")
        afk = bot.s["afk"]
        regeln = []
        if minuten(m.get("allein_minuten")):
            regeln.append((an, tr("Zurück nach {ort}, wenn er {n} Minuten allein ist", ort=heim, n=f"{minuten(m.get('allein_minuten')):g}")))
        if minuten(m.get("ohne_musik_minuten")):
            regeln.append((an, tr("Zurück nach {ort}, wenn {n} Minuten keine Musik läuft", ort=heim, n=f"{minuten(m.get('ohne_musik_minuten')):g}")))
        regeln.append((bool(afk.get("musikbot_ausnehmen") or not afk.get("aktiv")), tr("Der AFK-Mover lässt ihn immer in Ruhe")))
        song = str(m.get("song_channel_id") or "0")
        regeln.append((song != "0", tr("Ein Channel zeigt den laufenden Titel")))
        zeilen = "".join(f"<div class=reihe><span class='regel{' an' if ok else ''}'>{li('haken' if ok else 'x')}</span>"
                         f"<div class=txt>{t}</div></div>" for ok, t in regeln)
        admin = self.ist_admin() and d
        kopf_schalter = self.schalt_form("musikbot", tr("Musikbot-Regeln"), an) if admin else (pill(tr("an"), "ok") if an else pill(tr("aus")))
        fuss = (f"<div class='fk-fuss u-p-fuss'><span class=fk-stand>"
                f"{tr('Musikbot: „{name}“ · Zuhause: {ort}', name=e(m.get('name') or '?'), ort=heim)}</span>{leiste_link('/musikbot', 'sl-musik', tr('Einstellen'))}</div>" if admin else "")
        regel_karte = (f"<section class='panel flach karte-sp' data-leiste-karte=sl-musik><div class=ph><h2>{tr('Was der Bot mit ihm macht')}</h2>"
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
                  + unter(tr("Name des Musikbots"), tr("Ein Teil des Namens reicht."),
                          f"<input type=text name=name maxlength=100 value='{e(m.get('name') or '')}'>")
                  + reihe(tr("Zuhause"), tr("Hierhin holt der Bot ihn zurück."), dd("heimat_channel", optionen, aktuell, tr("Zuhause")))
                  + reihe(tr("Zurück, wenn allein"), tr("Minuten ohne Zuhörer. 0 heißt nie."),
                          stepper("allein_minuten", minuten(m.get("allein_minuten")), tr("Minuten allein")))
                  + reihe(tr("Zurück, wenn keine Musik"), tr("Minuten ohne Song. 0 heißt nie."),
                          stepper("ohne_musik_minuten", minuten(m.get("ohne_musik_minuten")), tr("Minuten ohne Musik")))
                  + reihe(tr("Channel mit dem Titel"), tr("Den benennt der Musikbot in den laufenden Titel um."),
                          dd("song_channel_id", song_opt, song, tr("Channel mit dem Titel")))
                  + reihe(tr("Zeichen für „läuft“"), tr("Steht vor dem Titel, solange Musik läuft."),
                          f"<input type=text name=laeuft_zeichen maxlength=10 value='{e(m.get('laeuft_zeichen') or '')}' class='u-w80'>")
                  + unter(tr("Adresse seiner Oberfläche"), tr("Für den Knopf „Oberfläche öffnen“."),
                          f"<input type=text name=oberflaeche maxlength=300 value='{e(m.get('oberflaeche') or '')}' placeholder='https://…'>")
                  + "</div>")
        felder = {"teil": "musikbot", "leiste": "sl-musik"}
        if m.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-musik", li("musik"), tr("Musikbot"), inhalt, offen, felder=felder, zu_link="/musikbot")
