"""
Verwaltung → Sicherheit, Konten, Verbindung und Mein Konto im Aufbau des Klickdummys v7:
Karten zeigen den Stand, Bearbeiten öffnet die Seitenleiste, Anlegen und Bestätigen ein Dialog in der Mitte.
Gespeichert wird über die bisherigen Wege (/einstellungen, /konten, /spieleserver, /konto, /farbe).
"""

import time

from ..query import fingerabdruck_normal
from .aussehen import avatar, e, kachel, lade_karte, li, pill, uhrzeit, versteckt
from .konten import RECHTE, SITZUNGEN, SPERRE
from .spieleserver import panel_kurz
from .teile import dd, leiste_link, offen_param, reihe, schublade, unter
from .ts_verknuepfung import ts_zeile
from .. import sprache, update
from ..grundlagen import VERSION
from ..sprache import tr


def dialog(did, titel, text, inhalt, knopf, aktion, felder, rot=False, sofort=False):
    """Dialog in der Mitte zum Anlegen oder Bestätigen. sofort: geht beim Laden der Seite auf."""
    return (f"<dialog class=bestaetigen id={did} aria-labelledby={did}-t{' data-sofort' if sofort else ''}>"
            f"<form method=post action='{aktion}'>{versteckt(**felder)}<div class=b-inhalt><h2 id={did}-t>{titel}</h2>"
            f"{f'<p>{text}</p>' if text else ''}{inhalt}</div><div class=b-fuss><button type=button class='btn leise' "
            f"data-dialog-zu>{tr('Cancel')}</button><button class='btn {'rot' if rot else 'primary'}'>{knopf}</button></div>"
            f"</form></dialog>")


def menue(name, eintraege):
    """⋮ mit Einträgen (fertiges HTML: Knöpfe, Links oder kleine Formulare)."""
    return (f"<details class='k-menue menu'><summary class='ibtn ohne' aria-label='{tr('More about {name}', name=e(name))}'>{li('punkte')}</summary>"
            f"<div class=k-pop>{''.join(eintraege)}</div></details>")


class VerwaltungSeiten:
    """Teil der Klasse Webseite (web/server.py). Steht vor den älteren Klassen und ersetzt deren Seiten."""

    # --- Sicherheit: die Falle als Karte, Einstellen in der Seitenleiste ---

    def sicherheit_seite(self, d):
        bot = self.bot
        k = bot.s["sicherheit"]["koeder"]
        if bot.koeder_job:
            falle = "…", tr("being set up right now")
        elif k.get("aktiv") and k.get("sgid"):
            falle = tr("Armed"), tr("Bait group “{name}”", name=e(k.get("name")))
        else:
            falle = tr("Off"), tr("no bait group")
        fang = bot.daten.get("koeder") or []
        monat = sum(1 for f in fang if time.time() - f.get("zeit", 0) < 30 * 86400)
        geschuetzt = [str(s) for s in bot.s["sicherheit"].get("nur_webseite") or []]
        fehl = self.fehlversuche()
        gesperrt = sum(1 for _, _, _, bis in fehl if bis)
        kacheln = (kachel(tr("Trap"), falle[0], falle[1], hell=bool(k.get("aktiv") and k.get("sgid")))
                   + kachel(tr("Caught"), str(monat), tr("in the last 30 days"))
                   + kachel(tr("Protected groups"), str(len(geschuetzt)), tr("only via this website"))
                   + kachel(tr("Failed attempts"), str(sum(n for art, _, n, _ in fehl if art == "Adresse")),
                            pill(tr("{n} locked", n=gesperrt), "bad") if gesperrt else tr("in the last 15 minutes")))
        return (f"<div class='kpis u-n4'>{kacheln}</div><div class=zwei-eins data-flip>{self.koeder_formular()}"
                f"<div class=stapel>{self.vergessen_karte()}{self.geschuetzt_karte(geschuetzt, d)}{self.ip_karte()}{self.fehlversuche_karte(fehl)}"
                f"</div></div>{self.koeder_leiste(offen_param(self.path) == 'sl-falle')}")

    def vergessen_karte(self):
        an = self.bot.s["sicherheit"].get("ts_reset", True)
        konten = self.konten()
        verknuepft = sum(1 for k in konten if k.get("ts_uid"))
        schalt = (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='ts_reset', **({} if an else {'aktiv': 'on'}))}"
                  f"<button class='schalter knopf' aria-pressed={'true' if an else 'false'} aria-label='"
                  f"{tr('Turn off code via TeamSpeak message') if an else tr('Turn on code via TeamSpeak message')}'>"
                  f"<span class=spur></span></button></form>")
        return (f"<section class='panel flach'><div class=ph><h2>{tr('Forgot password')}</h2></div><div class=reihen>"
                + reihe(tr("Code via TeamSpeak message"), tr("Only for linked accounts, only to that identity."), schalt)
                + reihe(tr("Linked accounts"), tr("{n} of {max}. Without a link only the bot console works.", n=verknuepft, max=len(konten)))
                + "</div></section>")

    def koeder_werte(self, aktiv):
        k = self.bot.s["sicherheit"]["koeder"]
        return dict(teil="koeder", name=k.get("name") or "Admin", grund=k.get("grund") or "",
                    nachricht=k.get("nachricht") or "", vor=self.bot.koeder_vor() or "", **({"aktiv": "on"} if aktiv else {}))

    def koeder_formular(self):
        """Die Karte der Falle: Schalter, Stand, zuletzt erwischt. Einstellen öffnet die Seitenleiste."""
        bot = self.bot
        k = bot.s["sicherheit"]["koeder"]
        job = bot.koeder_job
        an = bool(k.get("aktiv"))
        if job:
            status = pill(tr("being set up"), "warn")
        else:
            status = pill(tr("armed"), "ok") if an and k.get("sgid") else pill(tr("off"))
        wort = tr("Turn off trap") if an else tr("Turn on trap")
        frage = f" data-frage='{tr('Turn off the trap? The bot deletes the bait group.')}'" if an else ""
        schalt = (f"<form method=post action=/einstellungen class=schnell{frage}>"
                  f"{versteckt(**self.koeder_werte(not an))}<button class='schalter knopf' aria-pressed={'true' if an else 'false'} "
                  f"aria-label='{wort}'{' disabled' if job else ''}><span class=spur></span></button></form>")
        vor = bot.gruppen.get(bot.koeder_vor() or "", "") or tr("at the very bottom")
        kv = "".join(f"<div><span class=dim>{t}</span><b>{v}</b></div>" for t, v in (
            (tr("Name in TeamSpeak"), e(k.get("name") or "Admin")), (tr("Before in the list"), e(vor)),
            (tr("Kick reason"), e(k.get("grund") or "–")), (tr("Message to whoever got it"), e(k.get("nachricht") or "–"))))
        laden = (lade_karte(tr("The bot is setting up the trap"), job.get("stand", ""),
                            tr("About one second per group so the TS server doesn't lock out the bot."), zeilen=0) if job else "")
        fang = bot.daten.get("koeder") or []
        liste = "".join(f"<tr><td class=zahl>{time.strftime('%d.%m.', time.localtime(f['zeit']))} {uhrzeit(f['zeit'])}</td>"
                        f"<td>{e(f['text'])}</td></tr>" for f in fang[:10])
        erwischt = (f"<span class='lbl2 u-p-lbl'>{tr('Recently caught')}</span><div class=breit-scroll>"
                    f"<table class=tabelle><tbody>{liste}</tbody></table></div>" if liste else
                    f"<p class='muted u-px20'>{tr('Nobody caught yet.')}</p>")
        return (f"<section class='panel flach karte-sp' data-leiste-karte=sl-falle><div class=ph><h2>{tr('Trap')}</h2>{status}"
                f"<span class='u-ml-auto'>{schalt}</span></div>{laden}"
                f"<p class='hint u-p-oben u-m0'>"
                f"{tr('A group anyone can assign. <b>Whoever assigns it gets kicked from the server.</b> Never admins and bots.')}</p>"
                f"<div class=kv>{kv}</div>{erwischt}"
                f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>"
                f"{tr('Every other group needs at least power 2 to assign.')}</span>"
                f"{leiste_link('/sicherheit', 'sl-falle', tr('Settings'))}</div></section>")

    def koeder_leiste(self, offen):
        k = self.bot.s["sicherheit"]["koeder"]
        inhalt = ("<div class=reihen>"
                  + unter(tr("Group name"), tr("This is how it looks in the right-click menu. Not the name of a "
                                                    "real group."),
                          f"<input type=text name=name maxlength=30 required value='{e(k.get('name') or 'Admin')}'>")
                  + reihe(tr("Before in the list"), tr("Its place in the group list."),
                          f"<select class=dd name=vor aria-label='{tr('Before in the list')}'>{self.koeder_vor_optionen()}</select>")
                  + unter(tr("Kick reason"), tr("Sees who assigned it. At most 40 characters."),
                          f"<input type=text name=grund maxlength=40 value='{e(k.get('grund') or '')}'>")
                  + unter(tr("Message to whoever got it"), tr("Private in the chat. Empty means no message."),
                          f"<textarea name=nachricht maxlength=200>{e(k.get('nachricht') or '')}</textarea>")
                  + "<p class=fussnote>" + tr("Other groups then need power 2 to assign. Turning it off deletes the "
                                              "bait group.") + "</p></div>")
        felder = {"teil": "koeder", "leiste": "sl-falle"}
        if k.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-falle", li("ziel"), tr("Trap"), inhalt, offen, felder=felder, zu_link="/sicherheit")

    # --- Konten: Karten, „+ Konto“ als Dialog, Bearbeiten in der Seitenleiste ---

    def konten_seite(self, sitzung):
        offen = offen_param(self.path)
        texte = {r: tr(t) for r, t in RECHTE}
        karten, leisten = [], []
        for k in sorted(self.konten(), key=lambda k: (not k.get("admin"), str(k.get("name", "")).lower())):
            name = str(k.get("name", ""))
            if k.get("admin"):
                rechte = f"<span class='lchip fest an'>{tr('May do everything')}</span>"
                knopf = f"<span class=dim title='{tr('You change your own account under My account')}'>{li('schloss')}</span>"
            else:
                rechte = ("".join(f"<span class='lchip fest'>{e(texte[r])}</span>" for r, _ in RECHTE if r in (k.get("rechte") or []))
                          or f"<span class=dim>{tr('View only')}</span>")
                sid = f"sl-k-{abs(hash(name)) % 10**8}"
                knopf = leiste_link("/konten", sid, tr("Edit"))
                leisten.append(self.konto_leiste(sid, k, offen == sid))
            karten.append(f"<article class='panel gcard' data-leiste-karte='{'' if k.get('admin') else sid}'><div class=gkopf>"
                          f"{avatar(name)}<div class=lp-nm><b>{e(name)}</b><small>{'Admin' if k.get('admin') else tr('Friend')}{ts_zeile(k)}</small>"
                          f"</div><div class=rechts>{knopf}</div></div><div class='lchips u-jc-start'>{rechte}</div></article>")
        wahl = "".join(f"<label class=lchip><input type=checkbox name=rechte value={r}>{e(tr(t))}</label>" for r, t in RECHTE)
        neu = dialog("dg-konto", tr("Create account"), tr("The bot creates the start password and shows it once right "
                                                         "away."),
                     f"<label class=feld><span>{tr('Name')}</span><input type=text name=name maxlength=32 required autocomplete=off>"
                     f"<small>{tr('The person signs in with this. 3 to 32 characters.')}</small></label>"
                     f"<div class=feld><span>{tr('Allowed')}</span><div class='lchips u-jc-start'>{wahl}</div>"
                     f"<small>{tr('Everyone may view.')}</small></div>", tr("Create account"), "/konten", {"was": "anlegen"})
        einmal = sitzung.pop("einmal", None)
        zeigen = ""
        if einmal:
            zeigen = (f"<dialog class=bestaetigen id=dg-pw data-sofort aria-labelledby=dg-pw-t><div class=b-inhalt>"
                      f"<h2 id=dg-pw-t>{tr('Password for {name}', name=e(einmal[0]))}</h2>"
                      f"<p>{tr('Shown only this once. Give it to {name} in person or by private message, not in an open chat.', name=e(einmal[0]))}</p>"
                      f"<div class=pw-zeige><code class=pw>{e(einmal[1])}</code><button type=button class=btn data-kopieren>"
                      f"{tr('Copy')}</button></div><p class='hint u-m0'>"
                      f"{tr('Sign in with it and set your own password under “My account”.')}</p></div>"
                      f"<div class=b-fuss><button type=button class='btn primary' data-dialog-zu>{tr('Done')}</button></div></dialog>")
        kopf = (f"<div class=kopfzeile><p class='hint u-m0'>{tr('Accounts for friends. Everyone may view, only you change settings and accounts.')}</p>"
                f"<button type=button class=btn data-dialog=dg-konto>{li('plus')}{tr('Account')}</button></div>")
        return f"{kopf}<div class=groups data-flip>{''.join(karten)}</div>{neu}{zeigen}{''.join(leisten)}"

    def konto_leiste(self, sid, k, offen):
        name = str(k.get("name", ""))
        wahl = "".join(f"<label class=lchip><input type=checkbox name=rechte value={r}{' checked' if r in (k.get('rechte') or []) else ''}>"
                       f"{e(tr(t))}</label>" for r, t in RECHTE)
        inhalt = ("<div class=reihen>"
                  + unter(tr("Allowed"), tr("Every account may view."), f"<div class='lchips u-jc-start'>{wahl}</div>")
                  + reihe(tr("Password"), tr("A new start password. The old one stops working and all devices are "
                                             "signed out."),
                          f"<button class=btn name=was value=passwort_neu data-frage='{tr('Create a new password for {name}? The old one stops working.', name=e(name))}'>"
                          f"{tr('New password')}</button>")
                  + (reihe(tr("TeamSpeak"), tr("Linked with “{name}”.", name=e(k.get("ts_name") or "?")),
                           f"<button class='btn leise gefahr' name=was value=ts_trennen data-frage='{tr('Unlink {name}?', name=e(name))}'>"
                           f"{tr('Unlink')}</button>") if k.get("ts_uid") else
                     reihe(tr("TeamSpeak"), tr("Not linked. The person does that under My account.")))
                  + reihe(tr("Delete account"), "", f"<button class='btn leise gefahr' name=was value=loeschen "
                          f"data-frage='{tr('Really delete account {name}?', name=e(name))}'>{tr('Delete')}</button>")
                  + "</div>")
        fuss = (f"<button type=button class='btn leise' data-leiste-zu>{tr('Cancel')}</button>"
                f"<button class='btn primary' name=was value=rechte>{tr('Save')}</button>")
        return schublade(sid, avatar(name), name, inhalt, offen, aktion="/konten", felder={"name": name}, fuss=fuss,
                         zu_link="/konten")

    # --- Verbindung: TS-Server als Karte (Ändern in der Seitenleiste), Name des Bots, Panels ---

    def verbindung_seite(self, d):
        s, v = self.bot.s, self.bot.verbindung
        offen = offen_param(self.path)
        https = s.get("webquery_https") is not False
        gepinnt = fingerabdruck_normal(s.get("webquery_fingerabdruck"))
        if v["verbunden"]:
            status = pill(tr("connected"), "ok")
            satz = (tr("Connected to <b>{address}</b>, encrypted, since {time}.", address=e(v["adresse"]), time=uhrzeit(v["seit"]))
                    if https else tr("Connected to <b>{address}</b>, <b>unencrypted</b>, since {time}.",
                                     address=e(v["adresse"]), time=uhrzeit(v["seit"])))
        else:
            status = pill(tr("not connected"), "bad")
            satz = tr("Not connected since {time}: {reason}", time=uhrzeit(v["seit"]), reason=e(v["grund"]))
        werte = [(tr("Address"), e(s.get("ts_adresse") or "–")), (tr("Web Query port"), e(s.get("webquery_port") or "–")),
                 (tr("Connection"), tr("encrypted (https)") if https else tr("unencrypted (http)")),
                 (tr("Fingerprint"), tr("saved · {start}…", start=e(gepinnt[:8])) if gepinnt and https else "–"),
                 ("API-Key", tr("saved") if str(s.get("api_key") or "").strip() else tr("missing"))]
        if self.bot.eigene_ip:
            werte.append((tr("Bot connects as"), e(self.bot.eigene_ip)))
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in werte)
        allow = ("<p class='info-box u-m-box'>"
                 + tr("If the TS server reports “too many requests”: add <code>{ip}</code> as its own line to "
                      "<code>query_ip_allowlist.txt</code> of the TS server and restart it.", ip=e(self.bot.eigene_ip))
                 + "</p>" if self.bot.eigene_ip else "")
        warn = ("" if https else "<p class='warn-box u-m-box'>"
                + tr("The Web Query runs unencrypted: the API key travels in plain text. Switch to “encrypted” as "
                     "soon as the TS server supports https.") + "</p>")
        ts = (f"<section class='panel flach karte-sp' data-leiste-karte=sl-ts><div class=ph><h2>TS-Server</h2>{status}</div>"
              f"<p class='hint u-p-oben u-m0'>{satz}</p><div class=kv>{kv}</div>{allow}{warn}"
              f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>"
              f"{tr('Changing needs your password.')}</span>{leiste_link('/verbindung', 'sl-ts', tr('Change'))}</div></section>")
        return (f"<div class=zwei-eins data-flip><div class='stapel fuellen'>{ts}{self.version_karte()}</div>"
                f"<div class='stapel fuellen'>{self.bot_name_karte()}{self.panels_karte()}</div></div>"
                f"{self.ts_leiste(offen == 'sl-ts')}{''.join(self.panel_leisten(offen))}{self.update_leiste(offen == 'sl-update')}")

    # --- Version und Hinweis auf neue Versionen (hambot/update.py) ---

    def version_karte(self):
        u = self.bot.s["update"]
        st = update.STAND
        an = u.get("pruefen", True)
        neu = st["neu"] if an else ""
        status = pill(tr("{version} available", version=e(neu)), "ok") if neu else pill(tr("up to date")) if an and st["zeit"] else ""
        ort = {"docker": "Docker", "egg": "Pterodactyl-Egg", "python": "Python"}[update.installiert_mit()]
        werte = [(tr("Installed"), e(VERSION)), (tr("Latest"), e(neu or (VERSION if an and st["zeit"] else "–"))),
                 (tr("Installed with"), ort)]
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in werte)
        schalt = (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='update_pruefen')}"
                  f"<button class='schalter knopf' name=aktiv value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} "
                  f"aria-label='{tr('Check for new versions')}'><span class=spur></span></button></form>")
        if not an:
            stand = tr("Off. You then only see new versions on GitHub.")
        elif not update.REPO:
            stand = tr("No public repo set yet.")
        elif st["fehler"]:
            stand = tr("GitHub not reachable: {error}", error=e(st["fehler"]))
        elif st["zeit"]:
            stand = tr("Last checked {time}", time=self.wann(st["zeit"]))
        else:
            stand = tr("Checks for the first time shortly after starting.")
        knopf = leiste_link("/verbindung", "sl-update", tr("What's new")) if neu else ""
        return (f"<section class='panel flach karte-sp' data-leiste-karte=sl-update><div class=ph><h2>{tr('Version')}</h2>{status}</div>"
                f"<div class=kv>{kv}</div><div class=reihen>"
                + reihe(tr("Check for new versions"), tr("Once a day on GitHub. GitHub sees the server's address."), schalt)
                + f"</div><div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{stand}</span>{knopf}</div></section>")

    def update_leiste(self, offen):
        st = update.STAND
        if not st["neu"]:
            return ""
        ort = update.installiert_mit()
        anleitung = {
            "docker": ("Docker", tr("In the folder with the docker-compose.yml:"), "docker compose pull\ndocker compose up -d",
                       tr("Your settings stay, they are in the data folder.")),
            "egg": ("Pterodactyl", tr("In the panel, keep “Automatically update” on under Startup, then:"),
                    tr("Restart the server"), tr("On start the bot fetches the new version. Without the switch: "
                                                 "“Reinstall” in the panel.")),
            "python": ("Python", tr("In the bot's folder, if you got it with git:"), "git pull\npython start.py",
                       tr("Otherwise download the new version from GitHub and replace the files. manage.json stays.")),
        }
        wahl = "".join(f"<input type=radio class=upd-wahl name=upd-ort id=uo-{k}{' checked' if k == ort else ''}>" for k in anleitung)
        seg = "".join(f"<label for=uo-{k}>{v[0]}</label>" for k, v in anleitung.items())
        teile = "".join(f"<div class='upd-teil uo-{k}'><small class=dim>{v[1]}</small><div class=upd-code><pre>{e(v[2])}</pre>"
                        f"<button type=button class=btn data-kopieren>{tr('Copy')}</button></div><p class=hint>{v[3]}</p></div>"
                        for k, v in anleitung.items())
        punkte = "".join(f"<li>{e(p)}</li>" for p in st["punkte"]) or f"<li>{tr('See the release notes on GitHub.')}</li>"
        inhalt = ("<div class=reihen>"
                  + unter(tr("What's new"), "", f"<ul class=neu-liste>{punkte}</ul>")
                  + unter(tr("How to update"), tr("The bot detected how it is installed. If that's wrong, "
                                                        "choose below."),
                          f"<div class=upd-orte>{wahl}<div class='seg upd-seg'>{seg}</div><div class=upd-teile>{teile}</div></div>")
                  + "</div>")
        fuss = (f"<a class='btn leise' href='{e(st['url'])}' target=_blank rel='noopener noreferrer'>{li('rechts')}{tr('On GitHub')}</a>"
                f"<form method=post action=/einstellungen>{versteckt(teil='update_spaeter')}<button class='btn leise'>"
                f"{tr('Remind me later')}</button></form><button type=button class='btn primary' data-leiste-zu>{tr('Close')}</button>")
        return schublade("sl-update", li("info"), tr("Version {version}", version=st["neu"]), inhalt, offen, aktion=None, fuss=fuss,
                         zu_link="/verbindung")

    def update_band(self):
        """Oben im Dashboard, nur für den Admin: Eine neue Version ist da (bis „Später“ für genau diese Version)."""
        u = self.bot.s["update"]
        neu = update.STAND["neu"]
        if not self.ist_admin() or not u.get("pruefen", True) or not neu or u.get("spaeter") == neu:
            return ""
        return (f"<div class=updband role=status>{li('info')}<b>{tr('Version {version} is available.', version=e(neu))}</b>"
                f"<span class=muted>{tr('You have {version}. Updating takes about a minute.', version=e(VERSION))}</span>"
                f"<a class=btn href='/verbindung?offen=sl-update' data-leiste=sl-update>{tr('What’s new')}</a>"
                f"<form method=post action=/einstellungen>{versteckt(teil='update_spaeter')}<button class='btn leise'>"
                f"{tr('Later')}</button></form></div>")

    def ts_leiste(self, offen):
        s = self.bot.s
        hat_key = bool(str(s.get("api_key") or "").strip())
        https = s.get("webquery_https") is not False
        gepinnt = fingerabdruck_normal(s.get("webquery_fingerabdruck"))
        art = (f"<select class=dd name=art aria-label='{tr('Connection')}'><option value=https{' selected' if https else ''}>"
               f"{tr('encrypted (https)')}</option><option value=http{'' if https else ' selected'}>"
               f"{tr('unencrypted, for testing only')}</option></select>")
        inhalt = ("<div class=reihen>"
                  + unter(tr("Address"), tr("Name or IP. If the TS server runs on the same computer: 127.0.0.1. Over "
                                            "the internet only with https."),
                          f"<input type=text name=adresse maxlength=253 required value='{e(s.get('ts_adresse') or '')}'>")
                  + reihe(tr("Web Query port"), tr("Usually 10443 for https."),
                          f"<input type=number name=port min=1 max=65535 required value='{e(s.get('webquery_port') or 10443)}' class='u-w110'>")
                  + reihe(tr("Connection"), "", art)
                  + unter(tr("Fingerprint (SHA-256)"), tr("Saved: {start}… Leave empty to keep it.", start=e(gepinnt[:23])) if gepinnt and https
                          else tr("Leave empty: when saving, the page shows which one the server presents, to "
                                  "compare."),
                          "<input type=text name=fingerabdruck maxlength=200 autocomplete=off spellcheck=false placeholder='AB:12:…'>")
                  + unter(tr("API key"), tr("Leave empty to keep the current one.") if hat_key else tr("Secret, don't show it in chats or "
                                                                                                          "screenshots."),
                          f"<input type=password name=api_key maxlength=300 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unchanged') + chr(39) if hat_key else ' required'}>")
                  + (unter(tr("Your password"), tr("The secret API key goes to this address. That's why the page "
                                                   "asks for your password."),
                           "<input type=password name=passwort required autocomplete=current-password>") if hat_key else "")
                  + "<p class=fussnote>" + tr("The bot tests the connection before saving.") + "</p></div>")
        fuss = (f"<button type=button class='btn leise' data-leiste-zu>{tr('Cancel')}</button>"
                f"<button class='btn primary'>{tr('Save and connect')}</button>")
        return schublade("sl-ts", li("stecker"), tr("TS server"), inhalt, offen, felder={"teil": "ts_server", "leiste": "sl-ts"},
                         fuss=fuss, zu_link="/verbindung")

    def bot_name_karte(self):
        name, stand = str(self.bot.s.get("bot_name") or ""), self.bot.name_stand
        if not name:
            status = f"<span class=fk-stand>{tr('Called “{name}” in TeamSpeak', name='serveradmin')}</span>"
        elif stand is None:
            status = f"<span class='state fk-stand'><span class=dot></span>{tr('Being set in a moment …')}</span>"
        elif stand.get("ok"):
            status = f"<span class='state good fk-stand'><span class=dot></span>{tr('Called “{name}” in TeamSpeak', name=e(stand['name']))}</span>"
        else:
            status = (f"<span class='state bad fk-stand'><span class=dot></span>"
                      f"{tr('That didn’t work: {reason}', reason=e(stand.get('grund') or ''))}</span>")
        return (f"<form method=post action=/einstellungen class='panel flach karte-sp' data-entwurf>{versteckt(teil='bot_name')}"
                f"<div class=ph><h2>{tr('Bot name in the chat')}</h2></div><div class=reihen>"
                + unter(tr("Name"), tr("Instead of “serveradmin”. If it is taken, the bot uses “Name 2”. 3 to 30 "
                                       "characters."),
                        f"<input type=text name=bot_name maxlength=30 value='{e(name)}' placeholder=serveradmin>")
                + f"</div><div class='fk-fuss u-p-fuss u-mt-auto'>{status}</div></form>")

    def panels_karte(self):
        panels = self.bot.s["panels"]
        zeilen = ""
        dialoge = ""
        for i, p in enumerate(panels):
            k = panel_kurz(p)
            nutzer = sum(1 for x in self.bot.s["spieleserver"] if x.get("steuerung") == "panel" and x.get("panel") == p["id"])
            sid = f"sl-p{i}"
            zeilen += (f"<div class=reihe><span class=fico>{li('server')}</span><div class=txt><b>{e(k['name'])}</b>"
                       f"<small>{e(k['host'])} · {tr('{n} game servers', n=nutzer)}</small></div><div class=ctrl>"
                       + menue(k["name"], [leiste_link("/verbindung", sid, f"{li('stift')}{tr('Change')}", "k-link"),
                                           f"<button type=button class=gefahr data-dialog=dg-pweg{i}>{li('x')}{tr('Remove')}</button>"])
                       + "</div></div>")
            dialoge += dialog(f"dg-pweg{i}", tr("Remove panel {name}?", name=e(k["name"])),
                              tr("Game servers on it can then no longer be started and stopped."),
                              f"<label class=feld><span>{tr('Your password')}</span><input type=password name=passwort required "
                              "autocomplete=current-password></label>", tr("Remove"), "/spieleserver",
                              {"was": "panel_loeschen", "id": p["id"]}, rot=True)
        leer = "" if panels else f"<p class='muted u-px20'>{tr('No panel connected yet.')}</p>"
        neu = dialog("dg-panel", tr("Connect panel"), tr("Pterodactyl or Pelican. The bot checks right away "
                                                           "whether it answers."),
                     f"<label class=feld><span>{tr('Name')}</span><input type=text name=name maxlength=24 required placeholder='{tr('e.g. Homelab')}'></label>"
                     f"<label class=feld><span>{tr('Address')}</span><input type=text name=api_url maxlength=200 required "
                     "placeholder='https://panel.example.org'></label>"
                     f"<label class=feld><span>{tr('Key')}</span><input type=password name=api_key maxlength=300 required "
                     f"autocomplete=off placeholder='ptlc_…'><small>{tr('In the panel under Account, API Credentials. The page never shows it again.')}"
                     "</small></label>", tr("Connect"), "/spieleserver", {"was": "panel_neu"})
        return (f"<section class='panel flach karte-sp'><div class=ph><h2>{tr('Panels for game servers')}</h2>"
                f"<span class=count>{tr('{n} connected', n=len(panels))}</span></div>"
                ""
                f"<div class=reihen>{zeilen}</div>{leer}"
                f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{tr('Changing needs your password.')}"
                f"</span><button type=button class=btn data-dialog=dg-panel>{li('plus')}Panel</button></div></section>"
                f"{neu}{dialoge}")

    def panel_leisten(self, offen):
        leisten = []
        for i, p in enumerate(self.bot.s["panels"]):
            k = panel_kurz(p)
            sid = f"sl-p{i}"
            inhalt = ("<div class=reihen>"
                      + unter(tr("Address"), "", f"<input type=text name=api_url maxlength=200 value='{e(p.get('api_url') or '')}'>")
                      + unter(tr("New key"), tr("Leave empty to keep it. The page never shows it again."),
                              "<input type=password name=api_key maxlength=300 autocomplete=off placeholder='ptlc_…'>")
                      + unter(tr("Your password"), "", "<input type=password name=passwort required autocomplete=current-password>")
                      + "</div>")
            leisten.append(schublade(sid, li("server"), k["name"], inhalt, offen == sid, aktion="/spieleserver",
                                     felder={"was": "panel_aendern", "id": p["id"]}, zu_link="/verbindung"))
        return leisten

    # --- Mein Konto ---

    def konto_seite(self):
        k = self.konto
        if k.get("admin"):
            darf = tr("Everything, including settings and accounts.")
        else:
            darf = ", ".join(tr(t) for r, t in RECHTE if r in (k.get("rechte") or [])) or tr("View only.")
        with SPERRE:
            andere = sum(1 for s in SITZUNGEN.values() if s.get("name") == k.get("name") and s.get("stand") == k.get("stand")
                         and s.get("bis", 0) > time.time()) - 1
        wer = (f"<section class='panel flach karte-sp'><div class=ph>{avatar(k['name'])}<h2>{e(k['name'])}</h2>"
               f"{pill('Admin' if k.get('admin') else tr('Friend'))}</div><div class=reihen>"
               + reihe(tr("You may"), e(darf))
               + reihe(tr("Other devices"), tr("1 more session with this account.") if andere == 1 else
                       tr("{n} more sessions with this account.", n=max(andere, 0)),
                       f"<form method=post action=/konto>{versteckt(was='andere_abmelden')}<button class=btn"
                       f"{' disabled' if andere <= 0 else ''}>{tr('Sign out others')}</button></form>")
               + self.ts_reihe()
               + self.sprache_reihen()
               + f"</div><div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{tr('A session expires after 12 hours.')}"
               f"</span><form method=post action=/logout><button class=btn>{li('raus')}{tr('Sign out')}</button></form></div></section>")
        pw = (f"<form method=post action=/konto class='panel flach karte-sp'><div class=ph><h2>{tr('Change password')}</h2></div>"
              "<div class=reihen>"
              + unter(tr("Current password"), "", "<input type=password name=alt autocomplete=current-password required>")
              + unter(tr("New password"), tr("At least 10 characters. After that all other devices are signed out."),
                      "<input type=password name=neu autocomplete=new-password minlength=10 required>")
              + unter(tr("New password again"), "", "<input type=password name=neu2 autocomplete=new-password minlength=10 required>")
              + "</div><div class='fk-fuss u-p-fuss u-mt-auto u-jc-end'>"
                f"<button class='btn primary'>{tr('Change password')}</button></div></form>")
        return f"<div class=gleich2>{wer}{pw}</div>{self.farbe_formular()}{self.ts_dialoge()}"

    def sprache_reihen(self):
        """Mein Konto: eigene Sprache, für den Admin dazu die Sprache des Bots (Konsole, TeamSpeak, Anmeldeseite)."""
        namen = sprache.sprachen()
        bot = self.bot.s.get("sprache") or sprache.STANDARD

        def wahl(was, name, optionen, aktuell, titel):
            return (f"<form method=post action=/konto class=sprachwahl>{versteckt(was=was)}"
                    f"{dd(name, optionen, aktuell, titel, 's')}<button class=btn>{tr('Save')}</button></form>")

        eigene = [("", tr("Same as the bot ({name})", name=namen.get(bot, bot)))] + sorted(namen.items(), key=lambda x: x[1])
        zeilen = reihe(tr("Language"), tr("Only for you, on every device."),
                       wahl("sprache", "sprache", eigene, sprache.gueltig(self.konto.get("sprache") or ""), tr("Language")))
        if self.ist_admin():
            zeilen += reihe(tr("Bot language"), tr("Console, TeamSpeak and sign-in page."),
                            wahl("bot_sprache", "sprache", sorted(namen.items(), key=lambda x: x[1]), bot, tr("Bot language")))
        return zeilen

    def ts_reihe(self):
        k = self.konto
        if k.get("ts_uid"):
            return reihe(tr("TeamSpeak"), tr("Linked with “{name}”. The code for “Forgot password” goes there.", name=e(k.get("ts_name") or "?")),
                         f"<form method=post action=/konto data-frage='{tr('Unlink from TeamSpeak?')}'>"
                         f"{versteckt(was='ts_trennen')}<button class='btn leise gefahr'>{tr('Unlink')}</button></form>")
        if self.ts_link_offen():
            return reihe(tr("TeamSpeak"), tr("Code sent. It is valid for 10 minutes."),
                         f"<button type=button class=btn data-dialog=dg-ts2>{tr('Enter code')}</button>"
                         f"<button type=button class='btn leise' data-dialog=dg-ts>{tr('New code')}</button>")
        return reihe(tr("TeamSpeak"), tr("With this, the code for “Forgot password” comes as a TS message."),
                     f"<button type=button class=btn data-dialog=dg-ts>{tr('Link')}</button>")

    def ts_link_offen(self):
        """Der Code zum Verknüpfen, der gerade in dieser Sitzung wartet (oder None)."""
        from .konten import SITZUNGEN
        token, _ = self.sitzung()
        link = (SITZUNGEN.get(token) or {}).get("ts_link") if token else None
        return link if link and link["bis"] > time.time() else None

    def ts_dialoge(self):
        """Schritt 1: sich unter den Leuten online wählen. Schritt 2 (nach dem Schicken): Code eingeben."""
        if self.konto.get("ts_uid"):
            return ""
        link = self.ts_link_offen()
        dialoge = ""
        if link:
            # Gleich nach dem Schicken geht der Dialog von selbst auf, danach über „Code eingeben“.
            erstes = not link.get("gezeigt")
            link["gezeigt"] = True
            dialoge = dialog("dg-ts2", tr("Enter code"), tr("We sent “{name}” a message in TeamSpeak.", name=e(link["name"])),
                          f"<label class=feld><span>{tr('Code')}</span><input type=text name=code inputmode=numeric maxlength=6 "
                          "autocomplete=one-time-code required class=code-feld></label>", tr("Link"), "/konto",
                          {"was": "ts_verknuepfen"}, sofort=erstes)
        leute = self.ts_leute_online()
        if leute:
            optionen = "".join(f"<option value={e(c)}>{e(n)}{' · ' + e(ch) if ch else ''}</option>" for c, n, ch in leute)
            feld = (f"<div class=feld><span>{tr('This is me')}</span><select class='dd voll' name=clid aria-label='{tr('This is me')}'>"
                    f"{optionen}</select><small>{tr('Not listed? Connect in TeamSpeak first.')}</small></div>")
        else:
            feld = f"<p class=muted>{tr('Nobody is online right now. Connect in TeamSpeak first.')}</p>"
        return dialoge + dialog("dg-ts", tr("Link with TeamSpeak"), tr("Pick yourself among the people online. "
                                                                            "You get a code there."),
                                feld, tr("Send code"), "/konto", {"was": "ts_code"})
