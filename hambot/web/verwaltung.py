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
            f"data-dialog-zu>{tr('Abbrechen')}</button><button class='btn {'rot' if rot else 'primary'}'>{knopf}</button></div>"
            f"</form></dialog>")


def menue(name, eintraege):
    """⋮ mit Einträgen (fertiges HTML: Knöpfe, Links oder kleine Formulare)."""
    return (f"<details class='k-menue menu'><summary class='ibtn ohne' aria-label='{tr('Mehr zu {name}', name=e(name))}'>{li('punkte')}</summary>"
            f"<div class=k-pop>{''.join(eintraege)}</div></details>")


class VerwaltungSeiten:
    """Teil der Klasse Webseite (web/server.py). Steht vor den älteren Klassen und ersetzt deren Seiten."""

    # --- Sicherheit: die Falle als Karte, Einstellen in der Seitenleiste ---

    def sicherheit_seite(self, d):
        bot = self.bot
        k = bot.s["sicherheit"]["koeder"]
        if bot.koeder_job:
            falle = "…", tr("wird gerade eingerichtet")
        elif k.get("aktiv") and k.get("sgid"):
            falle = tr("Scharf"), tr("Köder-Gruppe „{name}“", name=e(k.get("name")))
        else:
            falle = tr("Aus"), tr("keine Köder-Gruppe")
        fang = bot.daten.get("koeder") or []
        monat = sum(1 for f in fang if time.time() - f.get("zeit", 0) < 30 * 86400)
        geschuetzt = [str(s) for s in bot.s["sicherheit"].get("nur_webseite") or []]
        fehl = self.fehlversuche()
        gesperrt = sum(1 for _, _, _, bis in fehl if bis)
        kacheln = (kachel(tr("Falle"), falle[0], falle[1], hell=bool(k.get("aktiv") and k.get("sgid")))
                   + kachel(tr("Erwischt"), str(monat), tr("in den letzten 30 Tagen"))
                   + kachel(tr("Geschützte Gruppen"), str(len(geschuetzt)), tr("nur über diese Webseite"))
                   + kachel(tr("Fehlversuche"), str(sum(n for art, _, n, _ in fehl if art == "Adresse")),
                            pill(tr("{n} gesperrt", n=gesperrt), "bad") if gesperrt else tr("in den letzten 15 Minuten")))
        return (f"<div class='kpis u-n4'>{kacheln}</div><div class=zwei-eins data-flip>{self.koeder_formular()}"
                f"<div class=stapel>{self.vergessen_karte()}{self.geschuetzt_karte(geschuetzt, d)}{self.ip_karte()}{self.fehlversuche_karte(fehl)}"
                f"</div></div>{self.koeder_leiste(offen_param(self.path) == 'sl-falle')}")

    def vergessen_karte(self):
        an = self.bot.s["sicherheit"].get("ts_reset", True)
        konten = self.konten()
        verknuepft = sum(1 for k in konten if k.get("ts_uid"))
        schalt = (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='ts_reset', **({} if an else {'aktiv': 'on'}))}"
                  f"<button class='schalter knopf' aria-pressed={'true' if an else 'false'} aria-label='"
                  f"{tr('Code per TeamSpeak-Nachricht ausschalten') if an else tr('Code per TeamSpeak-Nachricht einschalten')}'>"
                  f"<span class=spur></span></button></form>")
        return (f"<section class='panel flach'><div class=ph><h2>{tr('Passwort vergessen')}</h2></div><div class=reihen>"
                + reihe(tr("Code per TeamSpeak-Nachricht"), tr("Nur für verknüpfte Konten, nur an diese Identität."), schalt)
                + reihe(tr("Verknüpfte Konten"), tr("{n} von {max}. Ohne Verknüpfung geht nur die Bot-Konsole.", n=verknuepft, max=len(konten)))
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
            status = pill(tr("wird eingerichtet"), "warn")
        else:
            status = pill(tr("scharf"), "ok") if an and k.get("sgid") else pill(tr("aus"))
        wort = tr("Falle ausschalten") if an else tr("Falle einschalten")
        frage = f" data-frage='{tr('Falle ausschalten? Der Bot löscht die Köder-Gruppe.')}'" if an else ""
        schalt = (f"<form method=post action=/einstellungen class=schnell{frage}>"
                  f"{versteckt(**self.koeder_werte(not an))}<button class='schalter knopf' aria-pressed={'true' if an else 'false'} "
                  f"aria-label='{wort}'{' disabled' if job else ''}><span class=spur></span></button></form>")
        vor = bot.gruppen.get(bot.koeder_vor() or "", "") or tr("ganz unten")
        kv = "".join(f"<div><span class=dim>{t}</span><b>{v}</b></div>" for t, v in (
            (tr("Name im TeamSpeak"), e(k.get("name") or "Admin")), (tr("Steht in der Liste vor"), e(vor)),
            (tr("Grund beim Kick"), e(k.get("grund") or "–")), (tr("Nachricht an den, der sie bekam"), e(k.get("nachricht") or "–"))))
        laden = (lade_karte(tr("Der Bot richtet die Falle ein"), job.get("stand", ""),
                            tr("Etwa eine Sekunde pro Gruppe, damit der TS-Server den Bot nicht aussperrt."), zeilen=0) if job else "")
        fang = bot.daten.get("koeder") or []
        liste = "".join(f"<tr><td class=zahl>{time.strftime('%d.%m.', time.localtime(f['zeit']))} {uhrzeit(f['zeit'])}</td>"
                        f"<td>{e(f['text'])}</td></tr>" for f in fang[:10])
        erwischt = (f"<span class='lbl2 u-p-lbl'>{tr('Zuletzt erwischt')}</span><div class=breit-scroll>"
                    f"<table class=tabelle><tbody>{liste}</tbody></table></div>" if liste else
                    f"<p class='muted u-px20'>{tr('Bisher niemand erwischt.')}</p>")
        return (f"<section class='panel flach karte-sp' data-leiste-karte=sl-falle><div class=ph><h2>{tr('Falle')}</h2>{status}"
                f"<span class='u-ml-auto'>{schalt}</span></div>{laden}"
                f"<p class='hint u-p-oben u-m0'>"
                f"{tr('Eine Gruppe, die jeder vergeben kann. <b>Wer sie vergibt, fliegt vom Server.</b> Admins und Bots nie.')}</p>"
                f"<div class=kv>{kv}</div>{erwischt}"
                f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>"
                f"{tr('Jede andere Gruppe braucht zum Vergeben mindestens Power 2.')}</span>"
                f"{leiste_link('/sicherheit', 'sl-falle', tr('Einstellen'))}</div></section>")

    def koeder_leiste(self, offen):
        k = self.bot.s["sicherheit"]["koeder"]
        inhalt = ("<div class=reihen>"
                  + unter(tr("Name der Gruppe"), tr("So sieht sie im Rechtsklick-Menü aus. Nicht der Name einer echten Gruppe."),
                          f"<input type=text name=name maxlength=30 required value='{e(k.get('name') or 'Admin')}'>")
                  + reihe(tr("In der Liste vor"), tr("Ihr Platz in der Gruppenliste."),
                          f"<select class=dd name=vor aria-label='{tr('In der Liste vor')}'>{self.koeder_vor_optionen()}</select>")
                  + unter(tr("Grund beim Kick"), tr("Sieht, wer sie vergeben hat. Höchstens 40 Zeichen."),
                          f"<input type=text name=grund maxlength=40 value='{e(k.get('grund') or '')}'>")
                  + unter(tr("Nachricht an den, der sie bekam"), tr("Privat im Chat. Leer heißt keine Nachricht."),
                          f"<textarea name=nachricht maxlength=200>{e(k.get('nachricht') or '')}</textarea>")
                  + "<p class=fussnote>" + tr("Andere Gruppen brauchen zum Vergeben dann Power 2. Ausschalten löscht die Köder-Gruppe.") + "</p></div>")
        felder = {"teil": "koeder", "leiste": "sl-falle"}
        if k.get("aktiv"):
            felder["aktiv"] = "on"
        return schublade("sl-falle", li("ziel"), tr("Falle"), inhalt, offen, felder=felder, zu_link="/sicherheit")

    # --- Konten: Karten, „+ Konto“ als Dialog, Bearbeiten in der Seitenleiste ---

    def konten_seite(self, sitzung):
        offen = offen_param(self.path)
        texte = {r: tr(t) for r, t in RECHTE}
        karten, leisten = [], []
        for k in sorted(self.konten(), key=lambda k: (not k.get("admin"), str(k.get("name", "")).lower())):
            name = str(k.get("name", ""))
            if k.get("admin"):
                rechte = f"<span class='lchip fest an'>{tr('Darf alles')}</span>"
                knopf = f"<span class=dim title='{tr('Das eigene Konto änderst du unter Mein Konto')}'>{li('schloss')}</span>"
            else:
                rechte = ("".join(f"<span class='lchip fest'>{e(texte[r])}</span>" for r, _ in RECHTE if r in (k.get("rechte") or []))
                          or f"<span class=dim>{tr('Nur ansehen')}</span>")
                sid = f"sl-k-{abs(hash(name)) % 10**8}"
                knopf = leiste_link("/konten", sid, tr("Bearbeiten"))
                leisten.append(self.konto_leiste(sid, k, offen == sid))
            karten.append(f"<article class='panel gcard' data-leiste-karte='{'' if k.get('admin') else sid}'><div class=gkopf>"
                          f"{avatar(name)}<div class=lp-nm><b>{e(name)}</b><small>{'Admin' if k.get('admin') else tr('Freund')}{ts_zeile(k)}</small>"
                          f"</div><div class=rechts>{knopf}</div></div><div class='lchips u-jc-start'>{rechte}</div></article>")
        wahl = "".join(f"<label class=lchip><input type=checkbox name=rechte value={r}>{e(tr(t))}</label>" for r, t in RECHTE)
        neu = dialog("dg-konto", tr("Konto anlegen"), tr("Das Start-Passwort erzeugt der Bot und zeigt es gleich einmal an."),
                     f"<label class=feld><span>{tr('Name')}</span><input type=text name=name maxlength=32 required autocomplete=off>"
                     f"<small>{tr('Damit meldet sich die Person an. 3 bis 32 Zeichen.')}</small></label>"
                     f"<div class=feld><span>{tr('Darf')}</span><div class='lchips u-jc-start'>{wahl}</div>"
                     f"<small>{tr('Ansehen dürfen alle.')}</small></div>", tr("Konto anlegen"), "/konten", {"was": "anlegen"})
        einmal = sitzung.pop("einmal", None)
        zeigen = ""
        if einmal:
            zeigen = (f"<dialog class=bestaetigen id=dg-pw data-sofort aria-labelledby=dg-pw-t><div class=b-inhalt>"
                      f"<h2 id=dg-pw-t>{tr('Passwort für {name}', name=e(einmal[0]))}</h2>"
                      f"<p>{tr('Wird nur dieses eine Mal angezeigt. Gib es {name} persönlich oder per Privatnachricht weiter, nicht in einem offenen Chat.', name=e(einmal[0]))}</p>"
                      f"<div class=pw-zeige><code class=pw>{e(einmal[1])}</code><button type=button class=btn data-kopieren>"
                      f"{tr('Kopieren')}</button></div><p class='hint u-m0'>"
                      f"{tr('Damit anmelden und unter „Mein Konto“ ein eigenes Passwort setzen.')}</p></div>"
                      f"<div class=b-fuss><button type=button class='btn primary' data-dialog-zu>{tr('Fertig')}</button></div></dialog>")
        kopf = (f"<div class=kopfzeile><p class='hint u-m0'>{tr('Konten für Freunde. Ansehen dürfen alle, Einstellungen und Konten nur du.')}</p>"
                f"<button type=button class=btn data-dialog=dg-konto>{li('plus')}{tr('Konto')}</button></div>")
        return f"{kopf}<div class=groups data-flip>{''.join(karten)}</div>{neu}{zeigen}{''.join(leisten)}"

    def konto_leiste(self, sid, k, offen):
        name = str(k.get("name", ""))
        wahl = "".join(f"<label class=lchip><input type=checkbox name=rechte value={r}{' checked' if r in (k.get('rechte') or []) else ''}>"
                       f"{e(tr(t))}</label>" for r, t in RECHTE)
        inhalt = ("<div class=reihen>"
                  + unter(tr("Darf"), tr("Ansehen darf jedes Konto."), f"<div class='lchips u-jc-start'>{wahl}</div>")
                  + reihe(tr("Passwort"), tr("Ein neues Start-Passwort. Das alte gilt dann nicht mehr, alle Geräte werden abgemeldet."),
                          f"<button class=btn name=was value=passwort_neu data-frage='{tr('Neues Passwort für {name} erzeugen? Das alte gilt dann nicht mehr.', name=e(name))}'>"
                          f"{tr('Neues Passwort')}</button>")
                  + (reihe(tr("TeamSpeak"), tr("Verknüpft mit „{name}“.", name=e(k.get("ts_name") or "?")),
                           f"<button class='btn leise gefahr' name=was value=ts_trennen data-frage='{tr('Verknüpfung von {name} trennen?', name=e(name))}'>"
                           f"{tr('Trennen')}</button>") if k.get("ts_uid") else
                     reihe(tr("TeamSpeak"), tr("Nicht verknüpft. Das macht die Person unter Mein Konto.")))
                  + reihe(tr("Konto löschen"), "", f"<button class='btn leise gefahr' name=was value=loeschen "
                          f"data-frage='{tr('Konto {name} wirklich löschen?', name=e(name))}'>{tr('Löschen')}</button>")
                  + "</div>")
        fuss = (f"<button type=button class='btn leise' data-leiste-zu>{tr('Abbrechen')}</button>"
                f"<button class='btn primary' name=was value=rechte>{tr('Speichern')}</button>")
        return schublade(sid, avatar(name), name, inhalt, offen, aktion="/konten", felder={"name": name}, fuss=fuss,
                         zu_link="/konten")

    # --- Verbindung: TS-Server als Karte (Ändern in der Seitenleiste), Name des Bots, Panels ---

    def verbindung_seite(self, d):
        s, v = self.bot.s, self.bot.verbindung
        offen = offen_param(self.path)
        https = s.get("webquery_https") is not False
        gepinnt = fingerabdruck_normal(s.get("webquery_fingerabdruck"))
        if v["verbunden"]:
            status = pill(tr("verbunden"), "ok")
            satz = (tr("Verbunden mit <b>{adresse}</b>, verschlüsselt, seit {zeit} Uhr.", adresse=e(v["adresse"]), zeit=uhrzeit(v["seit"]))
                    if https else tr("Verbunden mit <b>{adresse}</b>, <b>unverschlüsselt</b>, seit {zeit} Uhr.",
                                     adresse=e(v["adresse"]), zeit=uhrzeit(v["seit"])))
        else:
            status = pill(tr("nicht verbunden"), "bad")
            satz = tr("Nicht verbunden seit {zeit} Uhr: {grund}", zeit=uhrzeit(v["seit"]), grund=e(v["grund"]))
        werte = [(tr("Adresse"), e(s.get("ts_adresse") or "–")), (tr("Port der Web Query"), e(s.get("webquery_port") or "–")),
                 (tr("Verbindung"), tr("verschlüsselt (https)") if https else tr("unverschlüsselt (http)")),
                 (tr("Fingerabdruck"), tr("gemerkt · {anfang}…", anfang=e(gepinnt[:8])) if gepinnt and https else "–"),
                 ("API-Key", tr("gespeichert") if str(s.get("api_key") or "").strip() else tr("fehlt"))]
        if self.bot.eigene_ip:
            werte.append((tr("Bot kommt an als"), e(self.bot.eigene_ip)))
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in werte)
        allow = ("<p class='info-box u-m-box'>"
                 + tr("Meldet der TS-Server „zu viele Anfragen“: <code>{ip}</code> als eigene Zeile in "
                      "<code>query_ip_allowlist.txt</code> des TS-Servers eintragen und ihn neu starten.", ip=e(self.bot.eigene_ip))
                 + "</p>" if self.bot.eigene_ip else "")
        warn = ("" if https else "<p class='warn-box u-m-box'>"
                + tr("Die Web Query läuft unverschlüsselt: Der API-Key geht im Klartext durchs Netz. Auf „verschlüsselt“ "
                     "umstellen, sobald der TS-Server https kann.") + "</p>")
        ts = (f"<section class='panel flach karte-sp' data-leiste-karte=sl-ts><div class=ph><h2>TS-Server</h2>{status}</div>"
              f"<p class='hint u-p-oben u-m0'>{satz}</p><div class=kv>{kv}</div>{allow}{warn}"
              f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>"
              f"{tr('Ändern geht nur mit deinem Passwort.')}</span>{leiste_link('/verbindung', 'sl-ts', tr('Ändern'))}</div></section>")
        return (f"<div class=zwei-eins data-flip><div class='stapel fuellen'>{ts}{self.version_karte()}</div>"
                f"<div class='stapel fuellen'>{self.bot_name_karte()}{self.panels_karte()}</div></div>"
                f"{self.ts_leiste(offen == 'sl-ts')}{''.join(self.panel_leisten(offen))}{self.update_leiste(offen == 'sl-update')}")

    # --- Version und Hinweis auf neue Versionen (hambot/update.py) ---

    def version_karte(self):
        u = self.bot.s["update"]
        st = update.STAND
        an = u.get("pruefen", True)
        neu = st["neu"] if an else ""
        status = pill(tr("{version} ist da", version=e(neu)), "ok") if neu else pill(tr("aktuell")) if an and st["zeit"] else ""
        ort = {"docker": "Docker", "egg": "Pterodactyl-Egg", "python": "Python"}[update.installiert_mit()]
        werte = [(tr("Installiert"), e(VERSION)), (tr("Neueste"), e(neu or (VERSION if an and st["zeit"] else "–"))),
                 (tr("Installiert mit"), ort)]
        kv = "".join(f"<div><span class=dim>{t}</span><b>{w}</b></div>" for t, w in werte)
        schalt = (f"<form method=post action=/einstellungen class=schnell>{versteckt(teil='update_pruefen')}"
                  f"<button class='schalter knopf' name=aktiv value={'0' if an else '1'} aria-pressed={'true' if an else 'false'} "
                  f"aria-label='{tr('Nach neuen Versionen sehen')}'><span class=spur></span></button></form>")
        if not an:
            stand = tr("Aus. Neue Versionen siehst du dann nur auf GitHub.")
        elif not update.REPO:
            stand = tr("Noch kein öffentliches Repo eingetragen.")
        elif st["fehler"]:
            stand = tr("GitHub nicht erreichbar: {fehler}", fehler=e(st["fehler"]))
        elif st["zeit"]:
            stand = tr("Zuletzt nachgesehen {zeit}", zeit=self.wann(st["zeit"]))
        else:
            stand = tr("Sieht kurz nach dem Start zum ersten Mal nach.")
        knopf = leiste_link("/verbindung", "sl-update", tr("Was ist neu")) if neu else ""
        return (f"<section class='panel flach karte-sp' data-leiste-karte=sl-update><div class=ph><h2>{tr('Version')}</h2>{status}</div>"
                f"<div class=kv>{kv}</div><div class=reihen>"
                + reihe(tr("Nach neuen Versionen sehen"), tr("Einmal am Tag bei GitHub. GitHub sieht dabei die Adresse des Servers."), schalt)
                + f"</div><div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{stand}</span>{knopf}</div></section>")

    def update_leiste(self, offen):
        st = update.STAND
        if not st["neu"]:
            return ""
        ort = update.installiert_mit()
        anleitung = {
            "docker": ("Docker", tr("Im Ordner mit der docker-compose.yml:"), "docker compose pull\ndocker compose up -d",
                       tr("Die Einstellungen bleiben, sie liegen im Ordner daten.")),
            "egg": ("Pterodactyl", tr("Im Panel beim Bot unter Startup „Automatisch aktualisieren“ anlassen, dann:"),
                    tr("Server neu starten"), tr("Beim Start holt der Bot die neue Version. Ohne den Schalter: im Panel „Neu installieren“.")),
            "python": ("Python", tr("Im Ordner des Bots, wenn er mit git geholt wurde:"), "git pull\npython start.py",
                       tr("Sonst die neue Version von GitHub laden und die Dateien ersetzen. manage.json bleibt.")),
        }
        wahl = "".join(f"<input type=radio class=upd-wahl name=upd-ort id=uo-{k}{' checked' if k == ort else ''}>" for k in anleitung)
        seg = "".join(f"<label for=uo-{k}>{v[0]}</label>" for k, v in anleitung.items())
        teile = "".join(f"<div class='upd-teil uo-{k}'><small class=dim>{v[1]}</small><div class=upd-code><pre>{e(v[2])}</pre>"
                        f"<button type=button class=btn data-kopieren>{tr('Kopieren')}</button></div><p class=hint>{v[3]}</p></div>"
                        for k, v in anleitung.items())
        punkte = "".join(f"<li>{e(p)}</li>" for p in st["punkte"]) or f"<li>{tr('Steht in den Release-Notizen auf GitHub.')}</li>"
        inhalt = ("<div class=reihen>"
                  + unter(tr("Was ist neu"), "", f"<ul class=neu-liste>{punkte}</ul>")
                  + unter(tr("So aktualisierst du"), tr("Der Bot hat erkannt, wie er installiert ist. Stimmt das nicht, wähle unten."),
                          f"<div class=upd-orte>{wahl}<div class='seg upd-seg'>{seg}</div><div class=upd-teile>{teile}</div></div>")
                  + "</div>")
        fuss = (f"<a class='btn leise' href='{e(st['url'])}' target=_blank rel='noopener noreferrer'>{li('rechts')}{tr('Auf GitHub')}</a>"
                f"<form method=post action=/einstellungen>{versteckt(teil='update_spaeter')}<button class='btn leise'>"
                f"{tr('Später erinnern')}</button></form><button type=button class='btn primary' data-leiste-zu>{tr('Schließen')}</button>")
        return schublade("sl-update", li("info"), tr("Version {version}", version=st["neu"]), inhalt, offen, aktion=None, fuss=fuss,
                         zu_link="/verbindung")

    def update_band(self):
        """Oben im Dashboard, nur für den Admin: Eine neue Version ist da (bis „Später“ für genau diese Version)."""
        u = self.bot.s["update"]
        neu = update.STAND["neu"]
        if not self.ist_admin() or not u.get("pruefen", True) or not neu or u.get("spaeter") == neu:
            return ""
        return (f"<div class=updband role=status>{li('info')}<b>{tr('Version {version} ist da.', version=e(neu))}</b>"
                f"<span class=muted>{tr('Du hast {version}. Aktualisieren dauert etwa eine Minute.', version=e(VERSION))}</span>"
                f"<a class=btn href='/verbindung?offen=sl-update' data-leiste=sl-update>{tr('Was ist neu')}</a>"
                f"<form method=post action=/einstellungen>{versteckt(teil='update_spaeter')}<button class='btn leise'>"
                f"{tr('Später')}</button></form></div>")

    def ts_leiste(self, offen):
        s = self.bot.s
        hat_key = bool(str(s.get("api_key") or "").strip())
        https = s.get("webquery_https") is not False
        gepinnt = fingerabdruck_normal(s.get("webquery_fingerabdruck"))
        art = (f"<select class=dd name=art aria-label='{tr('Verbindung')}'><option value=https{' selected' if https else ''}>"
               f"{tr('verschlüsselt (https)')}</option><option value=http{'' if https else ' selected'}>"
               f"{tr('unverschlüsselt, nur zum Testen')}</option></select>")
        inhalt = ("<div class=reihen>"
                  + unter(tr("Adresse"), tr("Name oder IP. Läuft der TS-Server auf demselben Rechner: 127.0.0.1. Im Internet nur mit https."),
                          f"<input type=text name=adresse maxlength=253 required value='{e(s.get('ts_adresse') or '')}'>")
                  + reihe(tr("Port der Web Query"), tr("Für https meist 10443."),
                          f"<input type=number name=port min=1 max=65535 required value='{e(s.get('webquery_port') or 10443)}' class='u-w110'>")
                  + reihe(tr("Verbindung"), "", art)
                  + unter(tr("Fingerabdruck (SHA-256)"), tr("Gemerkt: {anfang}… Leer lassen, dann bleibt er.", anfang=e(gepinnt[:23])) if gepinnt and https
                          else tr("Leer lassen: Beim Speichern zeigt die Seite, welchen der Server vorlegt, zum Vergleichen."),
                          "<input type=text name=fingerabdruck maxlength=200 autocomplete=off spellcheck=false placeholder='AB:12:…'>")
                  + unter(tr("API-Key"), tr("Leer lassen, dann bleibt der bisherige.") if hat_key else tr("Geheim, nicht in Chats oder auf Screenshots zeigen."),
                          f"<input type=password name=api_key maxlength=300 autocomplete=off"
                          f"{' placeholder=' + chr(39) + tr('unverändert') + chr(39) if hat_key else ' required'}>")
                  + (unter(tr("Dein Passwort"), tr("Der geheime API-Key geht an diese Adresse. Deshalb fragt die Seite nach deinem Passwort."),
                           "<input type=password name=passwort required autocomplete=current-password>") if hat_key else "")
                  + "<p class=fussnote>" + tr("Der Bot testet die Verbindung, bevor er speichert.") + "</p></div>")
        fuss = (f"<button type=button class='btn leise' data-leiste-zu>{tr('Abbrechen')}</button>"
                f"<button class='btn primary'>{tr('Speichern und verbinden')}</button>")
        return schublade("sl-ts", li("stecker"), tr("TS-Server"), inhalt, offen, felder={"teil": "ts_server", "leiste": "sl-ts"},
                         fuss=fuss, zu_link="/verbindung")

    def bot_name_karte(self):
        name, stand = str(self.bot.s.get("bot_name") or ""), self.bot.name_stand
        if not name:
            status = f"<span class=fk-stand>{tr('Heißt im TeamSpeak „{name}“', name='serveradmin')}</span>"
        elif stand is None:
            status = f"<span class='state fk-stand'><span class=dot></span>{tr('Wird gleich gesetzt …')}</span>"
        elif stand.get("ok"):
            status = f"<span class='state good fk-stand'><span class=dot></span>{tr('Heißt im TeamSpeak „{name}“', name=e(stand['name']))}</span>"
        else:
            status = (f"<span class='state bad fk-stand'><span class=dot></span>"
                      f"{tr('Hat nicht geklappt: {grund}', grund=e(stand.get('grund') or ''))}</span>")
        return (f"<form method=post action=/einstellungen class='panel flach karte-sp' data-entwurf>{versteckt(teil='bot_name')}"
                f"<div class=ph><h2>{tr('Name des Bots im Chat')}</h2></div><div class=reihen>"
                + unter(tr("Name"), tr("Statt „serveradmin“. Ist er vergeben, nimmt der Bot „Name 2“. 3 bis 30 Zeichen."),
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
                       f"<small>{e(k['host'])} · {tr('{n} Spieleserver', n=nutzer)}</small></div><div class=ctrl>"
                       + menue(k["name"], [leiste_link("/verbindung", sid, f"{li('stift')}{tr('Ändern')}", "k-link"),
                                           f"<button type=button class=gefahr data-dialog=dg-pweg{i}>{li('x')}{tr('Entfernen')}</button>"])
                       + "</div></div>")
            dialoge += dialog(f"dg-pweg{i}", tr("Panel {name} entfernen?", name=e(k["name"])),
                              tr("Spieleserver darüber lassen sich dann nicht mehr starten und stoppen."),
                              f"<label class=feld><span>{tr('Dein Passwort')}</span><input type=password name=passwort required "
                              "autocomplete=current-password></label>", tr("Entfernen"), "/spieleserver",
                              {"was": "panel_loeschen", "id": p["id"]}, rot=True)
        leer = "" if panels else f"<p class='muted u-px20'>{tr('Noch kein Panel verbunden.')}</p>"
        neu = dialog("dg-panel", tr("Panel verbinden"), tr("Pterodactyl oder Pelican. Der Bot prüft gleich, ob es antwortet."),
                     f"<label class=feld><span>{tr('Name')}</span><input type=text name=name maxlength=24 required placeholder='{tr('z. B. Homelab')}'></label>"
                     f"<label class=feld><span>{tr('Adresse')}</span><input type=text name=api_url maxlength=200 required "
                     "placeholder='https://panel.example.org'></label>"
                     f"<label class=feld><span>{tr('Schlüssel')}</span><input type=password name=api_key maxlength=300 required "
                     f"autocomplete=off placeholder='ptlc_…'><small>{tr('Im Panel unter Account, API Credentials. Die Seite zeigt ihn nie wieder an.')}"
                     "</small></label>", tr("Verbinden"), "/spieleserver", {"was": "panel_neu"})
        return (f"<section class='panel flach karte-sp'><div class=ph><h2>{tr('Panels für Spieleserver')}</h2>"
                f"<span class=count>{tr('{n} verbunden', n=len(panels))}</span></div>"
                ""
                f"<div class=reihen>{zeilen}</div>{leer}"
                f"<div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{tr('Ändern nur mit deinem Passwort.')}"
                f"</span><button type=button class=btn data-dialog=dg-panel>{li('plus')}Panel</button></div></section>"
                f"{neu}{dialoge}")

    def panel_leisten(self, offen):
        leisten = []
        for i, p in enumerate(self.bot.s["panels"]):
            k = panel_kurz(p)
            sid = f"sl-p{i}"
            inhalt = ("<div class=reihen>"
                      + unter(tr("Adresse"), "", f"<input type=text name=api_url maxlength=200 value='{e(p.get('api_url') or '')}'>")
                      + unter(tr("Neuer Schlüssel"), tr("Leer lassen, um ihn zu behalten. Die Seite zeigt ihn nie wieder an."),
                              "<input type=password name=api_key maxlength=300 autocomplete=off placeholder='ptlc_…'>")
                      + unter(tr("Dein Passwort"), "", "<input type=password name=passwort required autocomplete=current-password>")
                      + "</div>")
            leisten.append(schublade(sid, li("server"), k["name"], inhalt, offen == sid, aktion="/spieleserver",
                                     felder={"was": "panel_aendern", "id": p["id"]}, zu_link="/verbindung"))
        return leisten

    # --- Mein Konto ---

    def konto_seite(self):
        k = self.konto
        if k.get("admin"):
            darf = tr("Alles, auch Einstellungen und Konten.")
        else:
            darf = ", ".join(tr(t) for r, t in RECHTE if r in (k.get("rechte") or [])) or tr("Nur ansehen.")
        with SPERRE:
            andere = sum(1 for s in SITZUNGEN.values() if s.get("name") == k.get("name") and s.get("stand") == k.get("stand")
                         and s.get("bis", 0) > time.time()) - 1
        wer = (f"<section class='panel flach karte-sp'><div class=ph>{avatar(k['name'])}<h2>{e(k['name'])}</h2>"
               f"{pill('Admin' if k.get('admin') else tr('Freund'))}</div><div class=reihen>"
               + reihe(tr("Du darfst"), e(darf))
               + reihe(tr("Andere Geräte"), tr("1 weitere Sitzung mit diesem Konto.") if andere == 1 else
                       tr("{n} weitere Sitzungen mit diesem Konto.", n=max(andere, 0)),
                       f"<form method=post action=/konto>{versteckt(was='andere_abmelden')}<button class=btn"
                       f"{' disabled' if andere <= 0 else ''}>{tr('Andere abmelden')}</button></form>")
               + self.ts_reihe()
               + self.sprache_reihen()
               + f"</div><div class='fk-fuss u-p-fuss u-mt-auto'><span class=fk-stand>{tr('Eine Sitzung läuft nach 12 Stunden ab.')}"
               f"</span><form method=post action=/logout><button class=btn>{li('raus')}{tr('Abmelden')}</button></form></div></section>")
        pw = (f"<form method=post action=/konto class='panel flach karte-sp'><div class=ph><h2>{tr('Passwort ändern')}</h2></div>"
              "<div class=reihen>"
              + unter(tr("Bisheriges Passwort"), "", "<input type=password name=alt autocomplete=current-password required>")
              + unter(tr("Neues Passwort"), tr("Mindestens 10 Zeichen. Danach sind alle anderen Geräte abgemeldet."),
                      "<input type=password name=neu autocomplete=new-password minlength=10 required>")
              + unter(tr("Neues Passwort nochmal"), "", "<input type=password name=neu2 autocomplete=new-password minlength=10 required>")
              + "</div><div class='fk-fuss u-p-fuss u-mt-auto u-jc-end'>"
                f"<button class='btn primary'>{tr('Passwort ändern')}</button></div></form>")
        return f"<div class=gleich2>{wer}{pw}</div>{self.farbe_formular()}{self.ts_dialoge()}"

    def sprache_reihen(self):
        """Mein Konto: eigene Sprache, für den Admin dazu die Sprache des Bots (Konsole, TeamSpeak, Anmeldeseite)."""
        namen = sprache.sprachen()
        bot = self.bot.s.get("sprache") or sprache.STANDARD

        def wahl(was, name, optionen, aktuell, titel):
            return (f"<form method=post action=/konto class=sprachwahl>{versteckt(was=was)}"
                    f"{dd(name, optionen, aktuell, titel, 's')}<button class=btn>{tr('Speichern')}</button></form>")

        eigene = [("", tr("Wie der Bot ({name})", name=namen.get(bot, bot)))] + sorted(namen.items(), key=lambda x: x[1])
        zeilen = reihe(tr("Sprache"), tr("Nur für dich, auf jedem Gerät."),
                       wahl("sprache", "sprache", eigene, sprache.gueltig(self.konto.get("sprache") or ""), tr("Sprache")))
        if self.ist_admin():
            zeilen += reihe(tr("Sprache des Bots"), tr("Konsole, TeamSpeak und Anmeldeseite."),
                            wahl("bot_sprache", "sprache", sorted(namen.items(), key=lambda x: x[1]), bot, tr("Sprache des Bots")))
        return zeilen

    def ts_reihe(self):
        k = self.konto
        if k.get("ts_uid"):
            return reihe(tr("TeamSpeak"), tr("Verknüpft mit „{name}“. Dorthin kommt der Code bei „Passwort vergessen“.", name=e(k.get("ts_name") or "?")),
                         f"<form method=post action=/konto data-frage='{tr('Verknüpfung mit TeamSpeak trennen?')}'>"
                         f"{versteckt(was='ts_trennen')}<button class='btn leise gefahr'>{tr('Trennen')}</button></form>")
        if self.ts_link_offen():
            return reihe(tr("TeamSpeak"), tr("Code geschickt. Er gilt 10 Minuten."),
                         f"<button type=button class=btn data-dialog=dg-ts2>{tr('Code eingeben')}</button>"
                         f"<button type=button class='btn leise' data-dialog=dg-ts>{tr('Neuer Code')}</button>")
        return reihe(tr("TeamSpeak"), tr("Damit kommt der Code bei „Passwort vergessen“ als TS-Nachricht."),
                     f"<button type=button class=btn data-dialog=dg-ts>{tr('Verknüpfen')}</button>")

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
            dialoge = dialog("dg-ts2", tr("Code eingeben"), tr("Wir haben „{name}“ im TeamSpeak eine Nachricht geschickt.", name=e(link["name"])),
                          f"<label class=feld><span>{tr('Code')}</span><input type=text name=code inputmode=numeric maxlength=6 "
                          "autocomplete=one-time-code required class=code-feld></label>", tr("Verknüpfen"), "/konto",
                          {"was": "ts_verknuepfen"}, sofort=erstes)
        leute = self.ts_leute_online()
        if leute:
            optionen = "".join(f"<option value={e(c)}>{e(n)}{' · ' + e(ch) if ch else ''}</option>" for c, n, ch in leute)
            feld = (f"<div class=feld><span>{tr('Das bin ich')}</span><select class='dd voll' name=clid aria-label='{tr('Das bin ich')}'>"
                    f"{optionen}</select><small>{tr('Nicht dabei? Erst im TeamSpeak verbinden.')}</small></div>")
        else:
            feld = f"<p class=muted>{tr('Gerade ist niemand online. Erst im TeamSpeak verbinden.')}</p>"
        return dialoge + dialog("dg-ts", tr("Mit TeamSpeak verknüpfen"), tr("Wähle dich unter den Leuten online. Du bekommst dort einen Code."),
                                feld, tr("Code schicken"), "/konto", {"was": "ts_code"})
