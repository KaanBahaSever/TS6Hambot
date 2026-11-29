"""Konten der Webseite: Rechte, Passwort-Hashes und Sitzungen."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from ..i18n import mark
from ..migrate import migrate


SESSION_HOURS = 12
SESSIONS = {}            # Cookie -> {"bis": Zeitpunkt, "meldung": Text, "name": Konto, "stand": Passwort-Stand}
FAILED_ATTEMPTS = {}         # IP oder "konto:Name" -> [Zeitpunkte]
LOCK = threading.Lock()


# Was Freunde dürfen, pro Konto per Häkchen. Der Admin darf alles, Einstellungen und Konten nur er.
PERMISSIONS = [("games_start", mark("Start and restart game servers")), ("games_stop", mark("Stop game servers")),
          ("music_bot", mark("Bring back the music bot")), ("crowd", mark("Move, poke and message people")),
          ("manage", mark("Change groups and kick people"))]
ACTION_PERMISSION = {"server_start": "games_start", "server_restart": "games_start", "server_stop": "games_stop",
                "fetch_music_bot": "music_bot", "move": "crowd", "poke": "crowd", "message": "crowd",
                "give_group": "manage", "take_group": "manage",
                "kick_channel": "manage", "kick_server": "manage"}

# Passwörter stehen nur als Hash in manage.json (PBKDF2, absichtlich langsam gegen Durchprobieren).
HASH_CYCLES = 300000
# Für Start-Passwörter: ohne Zeichen, die man leicht verwechselt (0/O, 1/l/I)
PASSWORD_CHARS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ACCOUNT_NAME = re.compile(r"[A-Za-z0-9ÄÖÜäöüß _.-]{3,32}")


def password_hash(password):
    salt = secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, HASH_CYCLES)
    return f"pbkdf2_sha256${HASH_CYCLES}${base64.b64encode(salt).decode()}${base64.b64encode(value).decode()}"


def check_password(password, saved):
    try:
        kind, cycles, salt, value = str(saved).split("$")
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(cycles))
        return kind == "pbkdf2_sha256" and hmac.compare_digest(new, base64.b64decode(value))
    except ValueError:
        return False


# Für unbekannte Namen wird gegen diesen Hash geprüft, damit die Antwort gleich lange dauert und
# man nicht an der Zeit erkennt, welche Namen es gibt.
BLIND_HASH = password_hash(secrets.token_urlsafe(16))


# ---------------------------------------------------------------------------------------------
# Einmal-Codes: für die erste Anmeldung (Konsole beim Start) und zum Zurücksetzen eines Passworts
# (reset-password in der Konsole des Bots). In one_time_code.json steht nur der Hash, nie der Code selbst.
# Ein Code gilt einmal, bis zu seinem Ablauf und höchstens für CODE_VERSUCHE falsche Eingaben.
# ---------------------------------------------------------------------------------------------

CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # ohne 0/O und 1/I, gut abzutippen
CODE_ATTEMPTS = 5


def code_file():
    from ..common import DATA_FOLDER
    return os.path.join(DATA_FOLDER, "one_time_code.json")


def _code_hash(code):
    clean = "".join(z for z in str(code).upper() if z.isalnum())
    return hashlib.sha256(("hambot-einmal:" + clean).encode()).hexdigest()


def generate_one_time_code(name, purpose, minutes, groups=3):
    """Neuer Code für das Konto name (ersetzt einen alten). Gibt den Code zurück, z. B. „7K4P-M2QX-9TRB“."""
    from ..common import only_for_me
    code = "-".join("".join(secrets.choice(CODE_CHARS) for _ in range(4)) for _ in range(groups))
    with LOCK, only_for_me(code_file()) as f:
        json.dump({"name": str(name), "purpose": purpose, "hash": _code_hash(code), "until": time.time() + minutes * 60,
                   "error": 0}, f)
    return code


def one_time_code_open():
    """Der gültige Code-Eintrag (ohne den Code) oder None."""
    try:
        with open(code_file(), encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    migrate(record)   # code file from before 1.0.1 (German names)
    if record.get("until", 0) < time.time() or record.get("error", 0) >= CODE_ATTEMPTS:
        return None
    return record


def redeem_one_time_code(name, code):
    """
    True, wenn der Code für dieses Konto stimmt. Dann ist er verbraucht. Ein falscher Code zählt als Fehlversuch,
    nach CODE_VERSUCHE gilt er nicht mehr. Gibt (ok, eintrag) zurück.
    """
    from ..common import only_for_me
    record = one_time_code_open()
    if not record or str(record.get("name", "")).lower() != str(name).strip().lower():
        return False, None
    ok = hmac.compare_digest(record["hash"], _code_hash(code))
    with LOCK:
        if ok:
            try:
                os.remove(code_file())
            except OSError:
                pass
        else:
            record["error"] = record.get("error", 0) + 1
            with only_for_me(code_file()) as f:
                json.dump(record, f)
    return ok, record


CODE_PATTERN = re.compile(r"[A-Za-z2-9]{4}(-[A-Za-z2-9]{4}){1,2}")


def looks_like_code(text):
    return bool(CODE_PATTERN.fullmatch(str(text or "").strip()))
