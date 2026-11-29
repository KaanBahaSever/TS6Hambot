"""Seiten Einstellungen, Musikbot, Konten und Mein Konto."""

import email.parser
import email.policy
import ipaddress
import itertools
import re
import secrets
import socket
import threading

from ..common import DEFAULT_SETTINGS, event, log, minutes, save_settings
from ..permissions import OWNER_PERMISSIONS
from ..query import fingerprint_normal, Query, QueryError, server_fingerprint
from ..helpers import afk_channel, find_channel
from ..ts_icons import save_icons
from .. import twitch, update
from .accounts import ACCOUNT_NAME, password_hash, check_password, PASSWORD_CHARS, PERMISSIONS, LOCK
from .layout import e, hidden
from .. import i18n
from ..i18n import tr, tr_bot

# Anzeigename im TeamSpeak: 3 bis 30 Zeichen, keine Steuerzeichen, nicht mit Leerzeichen am Rand.
DISPLAY_NAME = re.compile(r"[^\x00-\x1f\x7f\s](?:[^\x00-\x1f\x7f]{1,28})[^\x00-\x1f\x7f\s]")

# So viel darf auf einmal hochgeladen werden (Icons, siehe icons_hochladen). TeamSpeak-Icons sind höchstens 8 KB groß.
UPLOAD_MAX = 512 * 1024



def check_address(address, https):
    """
    Adresse des TS-Servers: IP oder Name (z. B. „teamspeak“ in Docker, „ts.example.org“). Gibt (Adresse, None) oder
    (None, Fehlertext) zurück. Interne Adressen gehen immer. Liegt der TS-Server im Internet, geht der API-Key nur
    verschlüsselt dorthin (https mit angepinntem Fingerabdruck).
    """
    if not address or not re.fullmatch(r"[A-Za-z0-9.:-]{1,253}", address):
        return None, tr("Please enter an IP address or a name, e.g. 172.18.0.5, teamspeak or ts.example.org.")
    try:
        ips = [ipaddress.ip_address(address)]
    except ValueError:
        try:
            ips = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(address, None)}
        except (OSError, ValueError, UnicodeError):
            return None, (tr("This computer can't find the name “{address}”. Is it right? In Docker it is the "
                             "service name in docker-compose.yml, usually “teamspeak”.", address=address))
    if not https and any(not (ip.is_private or ip.is_loopback) for ip in ips):
        return None, (tr("This address is on the internet. The API key only goes there encrypted: please choose "
                         "“encrypted (https)”."))
    return address, None

class SettingsPages:
    """Seiten Einstellungen, Musikbot, Konten und Mein Konto. Teil der Klasse Webseite (web/server.py)."""

    def change_accounts(self, raw, data):
        """Konten anlegen, Rechte setzen, Passwort neu erzeugen, löschen. Nur für den Admin."""
        def field(name):
            return (raw.get(name) or [""])[0].strip()

        op, name = field("op"), field("name")
        permissions = [r for r, _ in PERMISSIONS if r in raw.get("permissions", [])]
        with LOCK:
            account = self.find_account(name)
            if op == "create":
                if not ACCOUNT_NAME.fullmatch(name):
                    return tr("The name needs 3 to 32 characters: letters, digits, spaces, dot, dash.")
                if account is not None:
                    return tr("An account “{name}” already exists.", name=name)
                account = {"name": name, "admin": False, "permissions": permissions, "snapshot": 0}
                self.accounts().append(account)
                text = f"Konto {name} angelegt."
            elif account is None or account.get("admin"):
                return tr("This account can't be changed here.")
            elif op == "permissions":
                account["permissions"] = permissions
                text = tr("Permissions of {name} saved.", name=name)
            elif op == "ts_unlink":
                account.pop("ts_uid", None)
                account.pop("ts_name", None)
                text = tr("Link of {name} with TeamSpeak removed.", name=name)
            elif op == "delete":
                self.accounts().remove(account)
                text = tr("Account {name} deleted.", name=name)
            elif op != "password_new":
                return tr("Unknown action.")
            else:
                text = tr("New password for {name} created.", name=name)
            if op in ("create", "password_new"):
                # Zufälliges Start-Passwort, wird genau einmal angezeigt. Ändern meldet alle Sitzungen ab.
                new = "".join(secrets.choice(PASSWORD_CHARS) for _ in range(14))
                account.update(hash=password_hash(new), snapshot=account.get("snapshot", 0) + 1)
                data["once"] = (account["name"], new)
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    def change_language(self, form):
        """Mein Konto: eigene Sprache (leer = wie der Bot) oder, nur Admin, die Sprache des Bots."""
        code = str(form.get("language", ""))[:8]
        if form.get("op") == "bot_language":
            if not self.is_admin():
                return tr("You're not allowed to do that.")
            if not i18n.is_valid(code):
                return tr("This language doesn't exist.")
            with LOCK:
                self.bot.s["language"] = code
                i18n.set_global(code)
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return tr("Active now, but could not be saved in manage.json: {error}", error=err)
            event(tr_bot("Website ({name}): The bot language is now {language}.", name=self.account["name"],
                            language=i18n.languages().get(code, code)))
            return tr("Bot language saved.")
        if code and not i18n.is_valid(code):
            return tr("This language doesn't exist.")
        with LOCK:
            if code:
                self.account["language"] = code
            else:
                self.account.pop("language", None)
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        i18n.put(code)   # die Rückmeldung schon in der neuen Sprache
        return tr("Language saved.")

    def change_password(self, form, data):
        if str(form.get("op", "")).startswith("ts_"):
            return self.ts_account(form, data)   # Mit TeamSpeak verknüpfen (web/ts_verknuepfung.py)
        if form.get("op") in ("language", "bot_language"):
            return self.change_language(form)
        if form.get("op") == "logout_other":
            # Mein Konto → „Andere abmelden“: alle anderen Sitzungen dieses Kontos werden ungültig, diese bleibt.
            with LOCK:
                self.account.update(snapshot=self.account.get("snapshot", 0) + 1)
                data["snapshot"] = self.account["snapshot"]
                try:
                    save_settings(self.bot.s)
                except OSError as err:
                    return tr("Active now, but could not be saved in manage.json: {error}", error=err)
            log(tr_bot("Website: {name} signed out the other devices.", name=self.account["name"]))
            return tr("Other devices are signed out now.")
        old, new, new2 = form.get("old", ""), form.get("new", ""), form.get("new2", "")
        # Gleich nach der Anmeldung mit dem Start-Passwort (Einrichtung) muss man es nicht noch einmal eintippen.
        first = bool(self.account.get("new_password"))
        if not first and not self.confirm_password(old):
            return tr("The current password is wrong.")
        if len(new) < 10:
            return tr("The new password needs at least 10 characters.")
        if new != new2:
            return tr("The two new passwords don't match.")
        if first and check_password(new, self.account.get("hash")):
            return tr("Please use your own password, not the start password from the console.")
        with LOCK:
            # Alle anderen Sitzungen dieses Kontos werden damit ungültig, diese hier bleibt.
            self.account.pop("new_password", None)
            self.account.update(hash=password_hash(new), snapshot=self.account.get("snapshot", 0) + 1)
            data["snapshot"] = self.account["snapshot"]
            try:
                save_settings(self.bot.s)
            except OSError as err:
                return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        log(tr_bot("Website: {name} changed their own password.", name=self.account["name"]))
        if first:
            return tr("Password set. The start password from the console no longer works.")
        return tr("Password changed. Other devices with this account are signed out now.")

    def icons_upload(self):
        """
        Nimmt hochgeladene Icon-Dateien aus den Assistenten der Ränge und der Gruppen an (Formular mit enctype
        multipart/form-data, deshalb nicht über einstellungen_speichern). Nur für den Admin, höchstens
        HOCHLADEN_HOECHSTENS Bytes auf einmal.
        """
        token, data = self.session()
        if not token or not self.is_admin() or self.account.get("new_password"):
            return self.redirect()
        length_val = self.headers.get("Content-Length") or ""
        kind = self.headers.get("Content-Type") or ""
        if not length_val.isdigit() or not kind.startswith("multipart/form-data"):
            data["notice"] = tr("That didn't work, please try again.")
        elif int(length_val) > UPLOAD_MAX:
            data["notice"] = tr("Too much at once, at most {kb} KB. Please upload in parts.", kb=UPLOAD_MAX // 1024)
        else:
            raw = self.rfile.read(int(length_val))
            message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + kind.encode("latin-1", "replace") + b"\r\n\r\n" + raw)
            parts = list(message.iter_parts()) if message.is_multipart() else []
            files = [(re.sub(r"[^\w. -]", "", part.get_filename())[:60], part.get_payload(decode=True) or b"")
                       for part in parts if part.get_filename()]
            # Kommt das Formular aus dem Gruppen-Assistenten, steht dort die Gruppe (Feld „ziel“, z. B. s7).
            target = next(((part.get_payload(decode=True) or b"").decode("utf-8", "replace").strip()[:20] for part in parts
                         if not part.get_filename() and part.get_param("name", header="content-disposition") == "target"), "")
            ent = self.bot.s["ranks"].get("draft")
            group = next(((part.get_payload(decode=True) or b"").decode("utf-8", "replace").strip()[:10] for part in parts
                           if not part.get_filename() and part.get_param("name", header="content-disposition") == "group"), "")
            if group.isdigit():
                data["notice"] = self.set_group_icon(group, files)
                return self.redirect(target=f"/groups?more={group}#mehr")
            if target:
                data["notice"] = self.groups_icon_upload(target, files)
                return self.redirect(target="/groups?view=permissions")
            if not files:
                data["notice"] = tr("No file selected.")
            elif not ent or ent["step"] != "icons":
                data["notice"] = tr("Icons are uploaded in the rank wizard.")
            else:
                new, broken = save_icons(files)
                for name, icon_id in new:
                    if icon_id not in ent["icons"]:
                        ent["icons"].append(icon_id)
                    ent["names"][str(icon_id)] = name
                error = self.check_icons()
                save_settings(self.bot.s)
                in_ts = sum(1 for _, i in new if self.in_ts(i))
                parts = [tr("{count} files uploaded.", count=len(new))]
                if self.checkable():
                    missing = len(new) - in_ts
                    parts.append(tr("{in_ts} of them are in TeamSpeak.", in_ts=in_ts)
                                 + ((" " + (tr("1 is still missing there.") if missing == 1 else tr("{n} are still missing there.", n=missing))) if missing else ""))
                if broken:
                    parts.append(tr("Not an image or too large: {broken}.", broken=', '.join(broken[:5])))
                if error:
                    parts.append(error)
                data["notice"] = " ".join(parts)
        self.redirect(target="/ranks")

    def ranks_reset_form(self):
        """Schmale Karte mit rotem Knopf. Bestätigt wird in einem Dialog mit dem eigenen Passwort."""
        return (f"<section class='panel flat'><div class=entry><div class=txt><b>{tr('Reset ranks')}</b>"
                f"<small>{tr('All online times to zero, everyone loses their rank. Single people are under Statistics.')}</small></div>"
                f"<div class=ctrl><button type=button class='btn danger' data-dialog=ranks-reset>{tr('Reset')}</button></div>"
                "</div></section><dialog id=ranks-reset class=confirm aria-labelledby=ranks-reset-title>"
                f"<form method=post action=/settings>{hidden(part='reset_ranks')}"
                f"<div class=b-content><h2 id=ranks-reset-title>{tr('Reset all ranks?')}</h2>"
                f"<p>{tr('All online times go to zero and everyone loses their rank group. This can’t be undone.')}</p>"
                f"<label class=field><span>{tr('Your password')}</span><input type=password name=password required "
                "autocomplete=current-password></label></div>"
                f"<div class=b-footer><button type=button class='btn quiet' data-dialog-close>{tr('Cancel')}</button>"
                f"<button class='btn red'>{tr('Reset all')}</button></div></form></dialog>")

    def first_password_form(self):
        return (f"<form method=post action=/account class='panel once'><div class=ph><h2>{tr('Set your own password')}</h2></div>"
                f"<p class=hint>{tr('The previous password was only for the start. Set your own now, after that only yours works.')}</p>"
                f"<div class=form><label class=field><span>{tr('New password')}</span><input type=password name=new "
                f"autocomplete=new-password minlength=10 required autofocus><small>"
                f"{tr('At least 10 characters. Pick one you don’t use anywhere else.')}</small></label>"
                f"<label class=field><span>{tr('New password again')}</span><input type=password name=new2 "
                "autocomplete=new-password minlength=10 required></label>"
                f"</div><div class=footer><button class='btn primary'>{tr('Next')}</button></div></form>")

    def store_settings(self, raw):
        """Übernimmt die Einstellungen von der Webseite. Der Bot nutzt sie ab der nächsten Runde."""
        def field(name, length=200):
            return (raw.get(name) or [""])[0].strip()[:length]

        def number(name):
            value = minutes(field(name).replace(",", "."))
            return int(value) if value.is_integer() else value

        def on(name):
            return name in raw

        s = self.bot.s
        part = field("part")
        if part == "toggle":
            return self.toggle(raw)   # Schalter einer Kachel unter Bot → Funktionen, speichert selbst
        if part == "ts_server":
            # Der API-Key geht an diese Adresse. Steht schon einer in manage.json, deshalb nur mit dem eigenen
            # Passwort, damit eine fremde Sitzung ihn nicht an einen eigenen Server umleiten kann. Und nur interne
            # Adressen. Bei der Einrichtung (noch kein Key) gibt es nichts umzuleiten.
            alter_key = str(s.get("api_key") or "").strip()
            if alter_key and not getattr(self, "setup_free", False) and not self.confirm_password(field("password")):
                return tr("Your password is wrong. Nothing changed.")
            key = field("api_key", 300)
            if not key and not alter_key:
                return tr("Please enter the API key (webquery_api_key from the TS server's ts6.json).")
            if key and (not key.isprintable() or " " in key):
                return tr("The API key doesn't look right. Please copy it exactly as it is in ts6.json.")
            address, port = field("address", 253).strip(), field("port", 10)
            if address.count(":") == 1:  # „172.18.0.36:10443“ aus der TS-Konsole: der Port dahinter gehört nicht dazu
                address = address.split(":")[0]
            if not port.isdigit() or not 0 < int(port) < 65536:
                return tr("The port is a number from 1 to 65535, usually 10443 for https.")
            https = field("kind") != "http"
            ip, reason = check_address(address.strip("[]"), https)
            if reason:
                return reason
            user_input = field("fingerprint", 200)
            fingerprint = fingerprint_normal(user_input)
            if user_input and not fingerprint:
                return (tr("The fingerprint doesn't look right: 32 pairs of 0-9 and A-F, e.g. “AB:12:…”. Please copy "
                           "the whole line from the TS server's console."))
            if https and not fingerprint:
                old = fingerprint_normal(s.get("webquery_fingerprint"))
                if old and ip == s.get("ts_address") and int(port) == int(s.get("webquery_port") or 0):
                    fingerprint = old   # Feld leer gelassen: der bisherige gilt weiter
                else:
                    # Anpinnen geht nur bewusst: Der Bot zeigt, was der Server vorlegt, der Admin vergleicht es mit
                    # der Konsole des TS-Servers. Der API-Key geht dabei noch nicht raus.
                    try:
                        seen = server_fingerprint(ip, int(port))
                    except (OSError, ValueError) as err:
                        if "WRONG_VERSION_NUMBER" in str(err).upper():
                            return tr("Not saved. The TS server at {ip}:{port} does not speak https. Turn on the Web "
                                      "Query with https on the TS server and restart it.", ip=ip, port=port)
                        return tr("Not saved. No https possible at {ip}:{port}: {error}", ip=ip, port=port, error=err)
                    return (tr("Not saved yet. The TS server at {ip}:{port} shows this fingerprint: {seen} — Compare "
                               "it with the line “Fingerabdruck der Web Query (SHA-256)” in the TS server's console. "
                               "Only if both match: copy it into the “Fingerprint” field and save again.", ip=ip, port=port, seen=seen))
            # Erst testen, dann speichern: Nur eine Adresse, unter der ein TS-Server antwortet und den Key annimmt,
            # wird übernommen. Sein Name zeigt, dass es der richtige ist.
            probe = Query(ip, int(port), key or alter_key, int(s.get("server_id") or 1), https, fingerprint)
            reason = probe.check()
            if reason is not None:
                return tr("Not saved. At {ip}:{port}: {reason}", ip=ip, port=port, reason=reason)
            try:
                name = (probe.cmd("serverinfo") or [{}])[0].get("virtualserver_name") or ""
            except (QueryError, OSError, ValueError):
                name = ""
            s.update(ts_address=ip, webquery_port=int(port), webquery_https=https)
            if https:
                s["webquery_fingerprint"] = fingerprint
            if key:
                s["api_key"] = key
            self.bot.connect_new()
            how = tr("encrypted") if https else tr("UNENCRYPTED")
            text = (tr("Connection to “{name}” works ({ip}:{port}, {how}).", name=name, ip=ip, port=port, how=how) if name else
                    tr("Connection works ({ip}:{port}, {how}).", ip=ip, port=port, how=how))
            text += " " + (tr("Saved, with a new API key. The bot is connecting now.") if key and key != alter_key else
                           tr("Saved, the bot is connecting now."))
        elif part == "ts_reset":
            s["security"]["ts_reset"] = on("active")
            text = (tr("Forgot password via TeamSpeak is on.") if on("active") else
                    tr("Forgot password now only works via the bot console."))
        elif part == "afk":
            s["afk"].update(active=on("active"), minutes=number("minutes"), away_minutes=number("away_minutes"),
                            channel=field("channel") or s["afk"]["channel"], bring_back=on("bring_back"),
                            music_bot_exempt=on("music_bot_exempt"), message=field("message", 1000),
                            exempt_groups=[g[:100] for g in raw.get("exempt_groups", [])],
                            exempt_channels=[c[:200] for c in raw.get("exempt_channels", [])])
            text = "AFK-Mover gespeichert."
        elif part == "music_bot":
            song = field("song_channel_id")
            address = field("interface", 300)
            if address and not address.lower().startswith(("http://", "https://")):
                return tr("The address of the music bot interface has to start with http:// or https://.")
            s["music_bot"]["interface"] = address
            s["music_bot"].update(active=on("active"), name=field("name") or s["music_bot"]["name"],
                                 home_channel=field("home_channel") or s["music_bot"]["home_channel"],
                                 alone_minutes=number("alone_minutes"), without_music_minutes=number("without_music_minutes"),
                                 song_channel_id=int(song) if song.isdigit() else 0,
                                 playing_symbol=field("playing_symbol", 10) or "🎵")
            text = tr("Music bot saved.")
        elif part == "welcome":
            s["welcome"].update(active=on("active"), text=field("text", 1000))
            text = tr("Welcome message saved.")
        elif part == "ranks":
            # Pro Zeile Name, Stunden und die ID der Gruppe im TeamSpeak. Leerer Name = Stufe löschen. Neue Stufen
            # kommen über den Assistenten (web/raenge.py), hier nur die vorhandenen.
            # Jede Zeile weiß, welche Stufe sie war (stufe_nr), so bleiben Gruppe und Abzeichen auch bei Stufen, deren
            # Gruppe im TeamSpeak noch fehlt. Ältere Formulare schicken nur die Gruppen-ID (stufe_sgid).
            so_far = list(s["ranks"]["levels"])
            old_levels = {str(st["sgid"]): st for st in so_far if st.get("sgid")}
            old = {k: st["sgid"] for k, st in old_levels.items()}
            levels = []
            for name, hours, sgid, nr in itertools.zip_longest(raw.get("level_name", []), raw.get("level_hours", []),
                                                                 raw.get("level_sgid", []), raw.get("level_nr", []),
                                                                 fillvalue=""):
                name = re.sub(r"[\x00-\x1f]", "", name).strip()[:20]
                if not name:
                    continue
                value = minutes(hours.replace(",", "."))
                if not value:
                    return tr("The hours for “{name}” are missing.", name=name)
                level = {"name": name, "hours": int(value) if value.is_integer() else value}
                previous = so_far[int(nr)] if nr.isdigit() and int(nr) < len(so_far) else old_levels.get(sgid)
                if previous:
                    if previous.get("name") and previous["name"] == s["rooms"].get("min_rank"):
                        s["rooms"]["min_rank"] = name   # umbenannt: Eigene Räume gelten weiter ab dieser Stufe
                    if previous.get("sgid"):
                        level["sgid"] = previous["sgid"]
                    if previous.get("icon_id"):   # zugeordnetes Abzeichen behalten
                        level["icon_id"] = previous["icon_id"]
                levels.append(level)
            if len(levels) > 12:
                return tr("At most 12 levels.")
            if len({st["hours"] for st in levels}) < len(levels):
                return tr("Two levels have the same hours.")
            if on("active") and not levels:
                return tr("Without levels there are no ranks.")
            levels.sort(key=lambda st: st["hours"])
            gone = [sgid for sgid in old if sgid not in {str(st.get("sgid")) for st in levels}]
            s["ranks"].update(active=on("active"), afk_counts=on("afk_counts"), announce=on("announce"),
                               text=field("text", 500), levels=levels)
            text = tr("Ranks saved.")
            if (on("active") or gone) and self.bot.q is None:
                text += tr(" The bot sets up the groups in TeamSpeak as soon as it is connected and you save again.")
            elif on("active") or gone:
                threading.Thread(target=self.bot.set_up_rank_groups, args=(gone, on("active")), daemon=True).start()
                text += tr(" The bot sets up the groups in TeamSpeak within the next minute.")
        elif part == "rank_start":
            return self.start_rank(raw)
        elif part == "rank_wizard":
            return self.rank_wizard(raw)
        elif part == "delete_rank":
            return self.delete_rank(raw)
        elif part == "check_update":
            on = (raw.get("active") or [""])[0] == "1"
            s["update"]["check"] = on
            if on:
                threading.Thread(target=update.look_up, daemon=True).start()
            text = tr("The bot now checks for new versions once a day.") if on else tr("The bot no longer checks for new "
                                                                                               "versions.")
        elif part == "update_later":
            s["update"]["later"] = update.STATE["new"]
            text = tr("The notice comes back with the next version.")
        elif part == "reset_ranks":
            if not self.confirm_password(field("password")):
                return tr("Your password is wrong. Nothing was reset.")
            threading.Thread(target=self.bot.reset_ranks, args=(None, self.account["name"]), daemon=True).start()
            return (tr("All online times are zero now. The bot removes the rank groups in the background, one "
                       "request per second."))
        elif part == "reset_rank":
            cldbid = field("cldbid", 20)
            person = self.bot.data["times"].get(cldbid) if cldbid.isdigit() else None
            if person is None:
                return tr("I don't know this person.")
            threading.Thread(target=self.bot.reset_ranks, args=(cldbid, self.account["name"]), daemon=True).start()
            return tr("The online time of {name} is now zero, the rank is gone right away.", name=person.get('name') or cldbid)
        elif part == "rooms":
            template = field("name", 40)
            if "{name}" not in template:
                return tr("The room name has to contain {name}, otherwise all rooms are called the same.")
            r = s["rooms"]
            min_rank = field("min_rank", 20)
            if min_rank and min_rank not in {st.get("name") for st in s["ranks"].get("levels") or []}:
                return tr("The rank “{from_rank}” does not exist.", from_rank=min_rank)
            r.update(active=on("active"), button=field("button", 40) or DEFAULT_SETTINGS["rooms"]["button"], name=template,
                     empty_minutes=number("empty_minutes"),
                     allowed_groups=[g[:100] for g in raw.get("allowed_groups", [])], min_rank=min_rank,
                     owner_may=[k for k, _, _ in OWNER_PERMISSIONS if k in raw.get("owner_may", [])])
            text = tr("Own rooms saved.")
            if self.bot.q is None:
                if r["active"]:
                    text += tr(" The bot sets up the button channel as soon as it is connected and you save again.")
            else:
                try:
                    text += self.set_up_button(field("parent"))
                except (QueryError, OSError, ValueError) as err:
                    text += tr(" I could not set up the button channel: {error}", error=err)
        elif part == "new_channels":
            s["new_channels"].update(active=on("active"), join="admins" if field("join") == "admins" else "everyone",
                                      upload="everyone" if field("upload") == "everyone" else "admins")
            text = tr("New channels saved.")
        elif part.startswith("twitch_") and part != "twitch_test":
            return self.save_twitch(part, field, number, on, raw)   # speichert selbst
        elif part == "twitch":
            t = s["twitch"]
            client_id, secret = field("client_id", 100), field("client_secret", 100)
            if client_id and not re.fullmatch(r"[A-Za-z0-9]{10,64}", client_id):
                return tr("The client ID doesn't look right (letters and digits only, as in the Twitch console).")
            if secret and not re.fullmatch(r"[A-Za-z0-9]{10,64}", secret):
                return tr("The client secret doesn't look right (letters and digits only, as in the Twitch console).")
            inputs = [x for x in re.split(r"[\s,;]+", field("streamer", 5000)) if x]
            streamer, wrong = [], []
            for user_input in inputs:
                login = twitch.login_clean(user_input)
                if login is None:
                    wrong.append(user_input[:30])
                elif login not in streamer:
                    streamer.append(login)
            if wrong:
                return (tr("Not a valid Twitch name: ") + ", ".join(wrong[:5]) + tr(". Allowed are 4 to 25 characters: "
                                                                                       "letters, digits and _. Nothing changed."))
            if len(streamer) > twitch.STREAMER_MAX:
                return tr("At most {streamer_limit} streamers.", streamer_limit=twitch.STREAMER_MAX)
            target = "most" if field("target") == "most" else "channel"
            fallback = "nothing" if field("fallback") == "nothing" else "channel"
            exemptions = [c[:200] for c in raw.get("most_exemptions", [])][:200]
            channel = field("channel")
            name = field("name", 60)
            if name and not DISPLAY_NAME.fullmatch(name):
                return tr("The sender name needs 3 to 30 characters, no line break. Nothing changed.")
            template = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", field("text", 500)).strip()
            if not template:
                return tr("Please enter a text for the announcement.")
            interval = int(number("interval"))
            if not twitch.INTERVAL_MIN <= interval <= twitch.INTERVAL_MAX:
                return (tr("The interval is a number from {interval_min} to {interval_max} seconds (don't ask Twitch "
                           "more often than needed).", interval_min=twitch.INTERVAL_MIN, interval_max=twitch.INTERVAL_MAX))
            if on("active"):
                if not (client_id or t.get("client_id")) or not (secret or t.get("client_secret")):
                    return tr("Turning it on needs a client ID and client secret from Twitch (dev.twitch.tv/console).")
                if target == "channel" and not channel:
                    return tr("Please choose the channel for the announcements.")
            t.update(active=on("active"), streamer=streamer, target=target, channel=channel or t.get("channel") or "",
                     interval=interval, text=template, name=name, fallback=fallback, most_exemptions=exemptions,
                     most_without_afk=on("most_without_afk"))
            if client_id:
                t["client_id"] = client_id
            if secret:
                t["client_secret"] = secret
            self.bot.twitch_now.set()   # gleich nachsehen, nicht erst nach dem Intervall
            text = (tr("Twitch saved, {count} streamers, with a new client secret.", count=len(streamer)) if secret else
                    tr("Twitch saved, {count} streamers.", count=len(streamer)))
        elif part == "bait":
            return self.save_bait(raw)   # speichert und protokolliert selbst (web/sicherheit.py)
        elif part == "bot_name":
            name = field("bot_name", 60)
            if name and not DISPLAY_NAME.fullmatch(name):
                return tr("The name needs 3 to 30 characters, no line break. Nothing changed.")
            s["bot_name"] = name
            self.bot.name_time = 0   # gleich setzen und prüfen, nicht erst nach ein paar Minuten
            text = (tr("From now on the bot writes as “{name}”. Whether the TS server takes the name shows here in a "
                       "few seconds.", name=name) if name else tr("No custom name anymore. After the next TS "
                                                                        "server restart the Web Query is called "
                                                                        "“serveradmin” again."))
        elif part == "twitch_test":
            t = s["twitch"]
            if self.bot.q is None or not self.bot.snapshot:
                return tr("Not connected to the TS server.")
            login = next(iter(t.get("streamer") or []), "teststreamer")
            where = self.bot.report_twitch(login, {"user_name": login, "title": tr("Test announcement from the admin bot"),
                                                "game_name": "Just Chatting"}, test=True)
            if not where:
                return tr("The test announcement did not arrive. What the TS server reported is in the console.")
            if where.startswith(tr_bot("not posted")):
                return tr("No test announcement sent, {where}.", where=where)
            event(tr_bot("Website ({name}): Twitch test announcement {where}.", name=self.account["name"], where=where))
            return tr("Test announcement {where}. Check the chat there to see whether it arrived.", where=where)
        elif part == "test_message":
            cid = field("cid", 20)
            if self.bot.q is None:
                return tr("Not connected to the TS server.")
            if not cid.isdigit():
                return tr("Please choose a channel.")
            try:
                self.bot.channel_message(cid, tr("🎉 Test from the admin bot: whoever reads this in this channel's "
                                                   "chat also sees the rank announcements."))
            except QueryError as err:
                return tr("The TS server refuses messages in the channel chat ({error}). Announcements then come "
                          "privately.", error=err)
            except (OSError, ValueError) as err:
                return tr("TS server not reachable: {error}", error=err)
            return (tr("The TS server accepted the test message. Check the channel chat to see whether it arrived."))
        else:
            return tr("Unknown setting.")
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    # --- Bot → Funktionen, Ränge, Twitch und Verwaltung → Verbindung ---

    def ranks_page(self, d):
        return self.ranks_parts(d) if d else self.not_connected()

    def toggle(self, raw):
        """Der Schalter auf einer Kachel unter Bot → Funktionen: nur an oder aus, die übrigen Einstellungen bleiben."""
        op = (raw.get("op") or [""])[0]
        on = (raw.get("active") or [""])[0] == "1"
        s = self.bot.s
        names = {"afk": "AFK-Mover", "music_bot": "Musikbot", "welcome": tr("Welcome message"), "rooms": tr("Own rooms"),
                 "new_channels": tr("New channels")}
        if op not in names:
            return tr("Unknown setting.")
        s[op]["active"] = on
        text = tr("{name} is on now.", name=names[op]) if on else tr("{name} is off now.", name=names[op])
        if op == "rooms":
            # Wie beim Speichern: Der Knopf-Channel kommt mit dem Einschalten und geht mit dem Ausschalten.
            r = s["rooms"]
            if self.bot.q is None:
                if on:
                    text += tr(" The bot sets up the button channel as soon as it is connected and you save again.")
            else:
                channels = (self.bot.snapshot or {}).get("channels", [])
                parent = "0" if r.get("parent") == "" else (r.get("parent") or "0")
                if parent != "0" and find_channel(channels, parent) is None:
                    parent = "0"
                try:
                    text += self.set_up_button(parent)
                except (QueryError, OSError, ValueError) as err:
                    text += tr(" I could not set up the button channel: {error}", error=err)
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text

    def ranks_parts(self, d):
        """Was die Seite Ränge von hier braucht: Hinweis zum AFK-Channel, Channels für die Testnachricht, Zurücksetzen."""
        s = self.bot.s
        channels = d["channels"]
        paths = self.paths(channels)
        a, rg = s["afk"], s["ranks"]
        # Woher der Bot den AFK-Channel kennt: vom AFK-Mover, sonst am Namen. Kennt er keinen, zählt alles mit.
        afk_hint = ""
        if not rg.get("afk_counts"):
            afk_cid = afk_channel(channels, a.get("channel"))
            to_mover = "<a href='/features?open=sl-afk'>" + tr("Features → AFK mover") + "</a>"
            if afk_cid and afk_cid == find_channel(channels, a.get("channel")):
                afk_hint = ("<small class=muted>" + tr("The AFK channel is “{name}” from {link}.",
                                                          name=e(paths.get(afk_cid, afk_cid)), link=to_mover) + "</small>")
            elif afk_cid:
                afk_hint = ("<small class=muted>" + tr("The AFK channel is “{name}”, recognized by its name. You "
                                                          "can pick it for sure under {link}.", name=e(paths.get(afk_cid, afk_cid)), link=to_mover)
                               + "</small>")
            elif channels:
                afk_hint = ("<p class=warn-box>" + tr("The bot knows no AFK channel, so all time counts right "
                                                         "now. Choose it under {link}, even if the AFK mover stays "
                                                         "off.", link=to_mover)
                               + "</p>")
        channel_options = "".join(f"<option value={e(c)}>{e(p)}</option>" for c, p in paths.items())
        return self.ranks_area(d, {"afk_hint": afk_hint, "channel_options": channel_options,
                                       "reset": self.ranks_reset_form()})

    # --- Bot → Twitch: vier Karten (Zugang, Streamer, wohin, Text der Meldung) ---

    def save_twitch(self, part, field, number, on, raw):
        """Die Karten der Seite Twitch. Jede speichert nur ihren Teil."""
        s = self.bot.s
        t = s["twitch"]
        if part == "twitch_toggle":
            enabled = (raw.get("active") or [""])[0] == "1"
            if enabled and not (t.get("client_id") and t.get("client_secret")):
                return tr("Turning it on needs a client ID and client secret from Twitch (dev.twitch.tv/console).")
            if enabled and t.get("target") != "most" and not str(t.get("channel") or "").strip():
                return tr("Please choose the channel under “Where and how often” first.")
            t["active"] = enabled
            text = tr("Twitch announcements are on now.") if enabled else tr("Twitch announcements are off now.")
        elif part == "twitch_access":
            client_id, secret = field("client_id", 100), field("client_secret", 100)
            if client_id and not re.fullmatch(r"[A-Za-z0-9]{10,64}", client_id):
                return tr("The client ID doesn't look right (letters and digits only, as in the Twitch console).")
            if secret and not re.fullmatch(r"[A-Za-z0-9]{10,64}", secret):
                return tr("The client secret doesn't look right (letters and digits only, as in the Twitch console).")
            if client_id:
                t["client_id"] = client_id
            if secret:
                t["client_secret"] = secret
            text = tr("Twitch access saved, with a new client secret.") if secret else tr("Twitch access saved.")
        elif part == "twitch_streamer":
            items = list(t.get("streamer") or [])
            gone, new = field("gone", 100), field("new", 100)
            if gone:
                if gone not in items:
                    return tr("I don't know this streamer.")
                items.remove(gone)
                text = f"Streamer {gone} entfernt."
            else:
                login = twitch.login_clean(new)
                if login is None:
                    return (tr("“{new}” is not a valid Twitch name. Allowed are 4 to 25 characters: letters, digits "
                               "and _, or the link to the channel.", new=new[:30]))
                if login in items:
                    return tr("{login} is already in the list.", login=login)
                if len(items) >= twitch.STREAMER_MAX:
                    return tr("At most {streamer_limit} streamers.", streamer_limit=twitch.STREAMER_MAX)
                items.append(login)
                text = tr("Streamer {login} added.", login=login)
            t["streamer"] = items
        elif part == "twitch_options":
            target = "most" if field("target") == "most" else "channel"
            channel = field("channel")
            name = field("name", 60)
            if name and not DISPLAY_NAME.fullmatch(name):
                return tr("The sender name needs 3 to 30 characters, no line break. Nothing changed.")
            interval = int(number("interval"))
            if not twitch.INTERVAL_MIN <= interval <= twitch.INTERVAL_MAX:
                return tr("The interval is a number from {interval_min} to {interval_max} seconds.", interval_min=twitch.INTERVAL_MIN, interval_max=twitch.INTERVAL_MAX)
            if t.get("active") and target == "channel" and not channel:
                return tr("Please choose the channel for the announcements.")
            t.update(target=target, channel=channel or t.get("channel") or "", fallback="nothing" if field("fallback") == "nothing" else "channel",
                     name=name, interval=interval, most_without_afk=on("most_without_afk"),
                     most_exemptions=[c[:200] for c in raw.get("most_exemptions", [])][:200])
            text = tr("Twitch: Where and how often saved.")
        elif part == "twitch_text":
            template = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", field("text", 500)).strip()
            if not template:
                return tr("Please enter a text for the announcement.")
            t["text"] = template
            text = tr("Text of the Twitch announcement saved.")
        else:
            return tr("Unknown setting.")
        self.bot.twitch_now.set()   # gleich nachsehen, nicht erst nach dem Intervall
        try:
            save_settings(s)
        except OSError as err:
            return tr("Active now, but could not be saved in manage.json: {error}", error=err)
        event(tr_bot("Website ({name}): {content}", name=self.account["name"], content=text))
        return text
