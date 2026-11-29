"""
Migration of settings and data from versions before 1.0.1, which used German names for keys and values
(manage.json, data.json, one_time_code.json). Runs at every start, changes nothing once everything is English.
The bot backs up both files before (common.backup_on_new_version), so nothing gets lost if something goes wrong.
"""

# Old key -> new key. Applied to every dict in the files, except to the user-chosen keys (DATA_USER_KEYED).
KEYS = {
    "_hinweis": "_hint",
    "ab_rang": "min_rank", "abbrechen": "cancel", "abwesend_minuten": "away_minutes", "adresse": "address",
    "afk_hinweis": "afk_hint", "afk_minuten": "afk_minutes", "afk_zaehlt": "afk_counts", "aktion": "action",
    "aktiv": "active", "aktivitaet": "activity", "akzent": "accent", "alle": "everyone", "alle_sehen": "see_all",
    "allein_minuten": "alone_minutes", "alt": "old", "andere_abmelden": "logout_other", "anderes": "other",
    "angelegt": "created", "ankuendigen": "announce", "anlegen": "create", "anschreiben": "message",
    "ansicht": "view", "anstupsen": "poke", "anzahl": "count", "art": "kind", "assistent_": "wizard_",
    "assistent_abbrechen": "wizard_cancel", "assistent_fertig": "wizard_done", "assistent_start": "wizard_start",
    "assistent_ueberspringen": "wizard_skip", "assistent_weiter": "wizard_next", "assistent_zurueck": "wizard_back",
    "auge": "eye", "ausnahme_channels": "exempt_channels", "ausnahme_gruppen": "exempt_groups",
    "ausweis": "identity", "bannen": "ban", "bearbeiten": "edit", "begruessung": "welcome", "besitzer": "owner",
    "besitzer_cgid": "owner_cgid", "besitzer_darf": "owner_may", "bestaetigt": "confirmed", "bild": "image",
    "bis": "until", "blase": "bubble", "blau": "blue", "bot_gruppe": "bot_group", "bot_sprache": "bot_language",
    "channel_fest": "channel_fixed", "channel_kurz": "channel_short", "channel_optionen": "channel_options",
    "channels_loeschen": "delete_channels", "daten": "data", "davor": "before", "einmal": "once",
    "einrichtung": "setup", "einrichtung_fp": "setup_fp", "einrichtung_frei": "setup_free",
    "einrichtung_ort": "setup_place", "einstellungen": "settings", "eltern": "parent", "ende": "end",
    "entfernen": "remove", "entwurf": "draft", "ergebnis": "result", "erkannt": "detected",
    "erlaubte_gruppen": "allowed_groups", "erledigt": "completed", "ersatz": "fallback", "erstellen": "create",
    "erststart": "first_start", "farbe": "color", "fehler": "error", "felder": "fields", "fertig": "done",
    "fingerabdruck": "fingerprint", "flach": "flat", "fp_nein": "fp_no", "freund": "friend",
    "funktionen": "features", "fuss": "footer", "gast": "guest", "geheim": "secret", "gemeldet": "reported",
    "geschuetzt": "protected", "gesendet": "sent", "gesperrt": "locked", "gesucht": "searched", "gezeigt": "shown",
    "gleich": "same", "grenze_": "limit_", "griff": "handle", "groesse": "size", "gross": "large", "gruen": "green",
    "grund": "reason", "gruppe": "group", "gruppe_geben": "give_group", "gruppe_nehmen": "take_group",
    "gruppen": "groups", "gruppen_namen": "groups_names", "gruss": "greeting", "gruss_text": "greeting_text",
    "guest_rechte": "guest_permissions", "haken": "tick", "heimat_channel": "home_channel", "hell": "light",
    "hilfe": "note", "hinweis": "hint", "hoch": "up", "hochladen": "upload", "hoechstens": "at_most",
    "icon_weg": "icon_gone", "intervall": "interval", "ip_sehen": "see_ip", "kanaele": "channels",
    "kein_upload": "no_upload", "keine": "none", "klasse": "css_class", "knoepfe": "buttons", "knopf": "button",
    "knopf_cid": "button_cid", "koeder": "bait", "konsole": "console", "konten": "accounts", "konto": "account",
    "kopf": "head", "kopfhoerer": "headphones", "kopieren": "copy", "laenge": "length", "laeuft": "running",
    "laeuft_zeichen": "playing_symbol", "langsam": "slow", "leer": "blank", "leer_minuten": "empty_minutes",
    "leer_text": "empty_text", "leiste": "drawer", "lesen": "read", "leute": "crowd", "lila": "purple",
    "liste": "items", "loeschen": "delete", "mehr": "more", "meiste": "most",
    "meiste_ausnahmen": "most_exemptions", "meiste_ohne_afk": "most_without_afk", "meldung": "notice",
    "menue": "menu", "minuten": "minutes", "mitglieder": "members", "modus": "mode", "mond": "moon",
    "musik": "music", "musikbot": "music_bot", "musikbot_ausnehmen": "music_bot_exempt",
    "musikbot_holen": "fetch_music_bot", "nachricht": "message", "namen": "names", "neu": "new", "neu2": "new2",
    "neue_channels": "new_channels", "neues_passwort": "new_password", "neustart": "restart",
    "neustart_channel_id": "restart_channel_id", "nichts": "nothing", "niemand": "nobody",
    "nur_webseite": "only_website", "oben": "top", "oberflaeche": "interface", "offen": "opened",
    "offline_seit": "offline_since", "ohne": "without", "ohne_gast": "without_guest",
    "ohne_musik_minuten": "without_music_minutes", "ordner": "folder", "ort": "place",
    "panel_aendern": "change_panel", "panel_loeschen": "delete_panel", "panel_neu": "panel_new",
    "passwort": "password", "passwort_neu": "password_new", "passwort_weg": "password_gone", "plaetze": "places",
    "plaetze_vorher": "places_previous", "pruefen": "check", "punkte": "dots", "quelle": "source", "raenge": "ranks",
    "raenge_zuruecksetzen": "reset_ranks", "raeume": "rooms", "rang": "rank", "rang1": "rank1",
    "rang_assistent": "rank_wizard", "rang_loeschen": "delete_rank", "rang_start": "rank_start",
    "rang_zuruecksetzen": "reset_rank", "rangfolge": "ranking", "raum": "room", "raus": "out", "rauswerfen": "kick",
    "rechte": "permissions", "rechte_lesen": "read_permissions", "rechts": "right", "reden": "talk",
    "reden_feld": "talk_field", "rein": "join", "rosa": "pink", "rot": "red", "runden": "cycles", "runter": "down",
    "schalten": "toggle", "schalter": "toggle_switch", "schild": "plate", "schloss": "lock", "schluessel": "key",
    "schritt": "step", "seit": "since", "sekunden": "seconds", "senden": "send", "server_liste": "server_list",
    "server_neustart": "server_restart", "server_stopp": "server_stop", "sicherheit": "security",
    "sicherungen": "backups", "sitzung": "session", "skript": "script", "skript_key": "script_key",
    "skript_url": "script_url", "sofort": "instant", "spacer_entsperren": "unlock_spacer",
    "spacer_sperren": "block_spacer", "spaeter": "later", "speichern": "save", "sperre_minuten": "lock_minutes",
    "spiel": "game", "spiele": "games", "spiele_start": "games_start", "spiele_stopp": "games_stop",
    "spieleserver": "game_servers", "sprache": "language", "stand": "snapshot", "standard": "default",
    "start_alle": "start_all", "startet": "starts", "startet_text": "starts_text", "statistik": "statistics",
    "stecker": "plug", "steuerung": "control", "stift": "pen", "stopp": "stop",
    "stopp_channel_id": "stop_channel_id", "stoppt": "stops", "stufe_name": "level_name", "stufe_nr": "level_nr",
    "stufe_sgid": "level_sgid", "stufe_stunden": "level_hours", "stufen": "levels", "stumm": "silent",
    "stunden": "hours", "suche": "search", "tage": "days", "teil": "part", "test_nachricht": "test_message",
    "text_vergeber": "text_assigner", "tiefe": "depth", "titel": "title", "trenner": "separator",
    "ts_abbrechen": "ts_cancel", "ts_adresse": "ts_address", "ts_gesendet": "ts_sent", "ts_trennen": "ts_unlink",
    "ts_verknuepfen": "ts_confirm", "tuer": "door", "twitch_optionen": "twitch_options",
    "twitch_schalten": "twitch_toggle", "twitch_zugang": "twitch_access", "ueberall_rein": "everywhere_join",
    "uebersicht": "overview", "uhr": "clock", "umbenennen": "rename", "unbekannt": "unknown", "unten": "bottom",
    "unter": "nested", "update_pruefen": "check_update", "update_spaeter": "update_later", "verbinden": "connect",
    "verbunden": "connected", "vergeben": "assign", "vergeben_vorher": "assign_previous",
    "vergeber_kicken": "kick_assigner", "vergessen": "forgot", "verschieben": "move", "verschoben": "moved",
    "version_zuletzt": "last_version", "verwalten": "manage", "von": "source", "vor": "before", "was": "op",
    "webquery_fingerabdruck": "webquery_fingerprint", "webseite": "website", "weg": "gone", "weiter": "next_",
    "werfen_channel": "kick_channel", "werfen_power": "kick_power", "werfen_server": "kick_server", "wert": "value",
    "werte": "values", "wolke": "cloud", "zeilen": "lines", "zeit": "time", "zeiten": "times",
    "zeitzone": "timezone", "zertifikat": "cert", "ziel": "target", "ziel_": "target_", "ziele": "targets",
    "zu_link": "close_link", "zuletzt": "last_seen", "zuordnen": "map", "zurueck": "back",
    "zurueckholen": "bring_back", "zuruecksetzen": "reset", "zustand": "condition", "zweck": "purpose",
}

# Dicts in data.json whose own keys are IDs or names (TS database ID, channel ID, Twitch login): keep those keys,
# but migrate what is inside. (manage.json has none, its "rooms" and "twitch" are settings.)
DATA_USER_KEYED = frozenset({("times",), ("rooms",), ("twitch",)})

# Values that are names from a fixed list (not free text), by path. "*" stands for every list entry.
VALUE_PATHS = [
    ("setup",), ("setup_place",), ("new_channels", "join"), ("new_channels", "upload"), ("twitch", "target"),
    ("twitch", "fallback"), ("game_servers", "*", "game"), ("game_servers", "*", "control"),
    ("rooms", "owner_may", "*"), ("website", "accounts", "*", "permissions", "*"), ("website", "accounts", "*", "color"),
    ("purpose",),
]


def _value(v):
    return KEYS.get(v, v) if isinstance(v, str) else v


def _keys(obj, user_keyed, path=()):
    """Renames old keys everywhere below obj. Returns the number of changes."""
    n = 0
    if isinstance(obj, dict):
        if path not in user_keyed:
            for old in [k for k in obj if k in KEYS]:
                new = KEYS[old]
                value = obj.pop(old)
                if new not in obj:   # half migrated: the new key wins
                    obj[new] = value
                n += 1
        for k, v in obj.items():
            n += _keys(v, user_keyed, path + ("*" if path in user_keyed else k,))
    elif isinstance(obj, list):
        for v in obj:
            n += _keys(v, user_keyed, path + ("*",))
    return n


def _values(obj, path):
    """Translates the fixed values at path (see VALUE_PATHS)."""
    if not path:
        return 0
    head, rest = path[0], path[1:]
    n = 0
    if head == "*":
        if not isinstance(obj, list):
            return 0
        for i, v in enumerate(obj):
            if rest:
                n += _values(v, rest)
            elif _value(v) != v:
                obj[i] = _value(v)
                n += 1
        return n
    if not isinstance(obj, dict) or head not in obj:
        return 0
    if rest:
        return _values(obj[head], rest)
    if _value(obj[head]) != obj[head]:
        obj[head] = _value(obj[head])
        return 1
    return 0


def migrate(obj, user_keyed=frozenset()):
    """
    Migrates a loaded manage.json, data.json (user_keyed=DATA_USER_KEYED) or one_time_code.json in place.
    Returns the number of changes, 0 when there was nothing old.
    """
    if not isinstance(obj, dict):
        return 0
    n = _keys(obj, user_keyed)
    for path in VALUE_PATHS:
        n += _values(obj, path)
    return n
