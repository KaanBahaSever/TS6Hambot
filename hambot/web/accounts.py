"""Accounts of the website: permissions, password hashes and sessions."""

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time

from ..i18n import mark, tr
from ..migrate import migrate


SESSION_HOURS = 12
SESSIONS = {}            # cookie -> {"until": point in time, "notice": text, "name": account, "snapshot": password generation}
FAILED_ATTEMPTS = {}         # address, "account:name" or "confirm:name" -> [points in time]
LOCK = threading.Lock()
ATTEMPT_WINDOW = 900         # failed attempts count for 15 minutes
ATTEMPT_KEYS_MAX = 5000      # at most this many addresses/names are remembered at once


def printable(text, empty=""):
    """Text from a visitor for console and Activity: without control characters, so nobody can fake extra lines."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(text or "")) or empty


def address_key(ip):
    """Key for counting attempts per address. IPv6 by /64: one connection usually gets a whole /64 network."""
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return str(ip)
    if a.version == 6 and a.ipv4_mapped:
        return str(a.ipv4_mapped)
    if a.version == 6:
        return str(ipaddress.ip_network(f"{a}/64", strict=False))
    return str(a)


def _make_room(table, now):
    """Old entries out first. If it is still too full: the keys with the fewest attempts, never the locked ones first."""
    if len(table) <= ATTEMPT_KEYS_MAX:
        return
    for key in [k for k, v in table.items() if not v or now - v[-1] >= ATTEMPT_WINDOW]:
        del table[key]
    if len(table) > ATTEMPT_KEYS_MAX:
        for key in sorted(table, key=lambda k: (len(table[k]), table[k][-1]))[:len(table) - ATTEMPT_KEYS_MAX]:
            del table[key]


def reserve_attempt(table, limits, now):
    """
    Checks and counts an attempt in one step under the lock: {key: allowed attempts}. Returns the key that is locked,
    or None if the attempt may go ahead (it is counted already). Parallel requests can't slip through between checking
    and counting, and a locked key gets nothing added, so the lock doesn't get longer.
    """
    with LOCK:
        _make_room(table, now)
        for key, limit in limits.items():
            table[key] = [t for t in table.get(key, []) if now - t < ATTEMPT_WINDOW]
            if len(table[key]) >= limit:
                return key
        for key in limits:
            table[key].append(now)
        return None


def attempt_succeeded(table, keys, now, forget=()):
    """A reserved attempt was right: it doesn't count. The keys in forget start from zero again."""
    with LOCK:
        for key in keys:
            if key in forget:
                table.pop(key, None)
            elif now in table.get(key, []):
                table[key].remove(now)


# What friends may do, per account by tick. The admin may do everything, settings and accounts only they.
PERMISSIONS = [("games_start", mark("Start and restart game servers")), ("games_stop", mark("Stop game servers")),
          ("music_bot", mark("Bring back the music bot")), ("crowd", mark("Move, poke and message people")),
          ("manage", mark("Change groups and kick people"))]
ACTION_PERMISSION = {"server_start": "games_start", "server_restart": "games_start", "server_stop": "games_stop",
                "fetch_music_bot": "music_bot", "move": "crowd", "poke": "crowd", "message": "crowd",
                "give_group": "manage", "take_group": "manage",
                "kick_channel": "manage", "kick_server": "manage"}

# Passwords are only stored as a hash in manage.json (PBKDF2, slow on purpose against guessing). 600000 rounds as
# OWASP recommends for PBKDF2-SHA256; hashes with fewer rounds are renewed at the next sign-in (needs_new_hash).
HASH_CYCLES = 600000
PASSWORD_MIN, PASSWORD_MAX = 12, 256
# For start passwords: without characters that are easy to mix up (0/O, 1/l/I)
PASSWORD_CHARS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ACCOUNT_NAME = re.compile(r"[A-Za-z0-9ÄÖÜäöüß _.-]{3,32}")
# Words that guessing lists try first, also with digits or characters before and after (“Passwort2024!”).
COMMON_WORDS = {
    "password", "passwort", "passwd", "kennwort", "geheim", "secret", "qwertz", "qwerty", "asdf", "letmein", "iloveyou",
    "ichliebedich", "welcome", "willkommen", "hallo", "hello", "admin", "administrator", "root", "user", "test",
    "teamspeak", "hambot", "server", "login", "master", "dragon", "monkey", "football", "fussball", "sommer", "summer",
    "winter", "baseball", "superman", "batman", "pokemon", "minecraft", "princess", "sunshine", "shadow", "starwars",
    "schalke", "dortmund", "bayern", "hamburg", "berlin", "changeme", "default", "abc", "abcdef",
}
# Rows that are often typed in one go: “123456789012”, “qwertzuiopü”, “asdfghjkl”.
SEQUENCES = ("01234567890123456789", "9876543210987654321", "abcdefghijklmnopqrstuvwxyz",
             "qwertzuiopü", "qwertyuiop", "asdfghjklöä", "yxcvbnm", "zxcvbnm")  # release-check: ok (keyboard rows)


def password_problem(password, name=""):
    """Why this password is not allowed, otherwise "". Only for new passwords: old ones keep working."""
    if len(password) < PASSWORD_MIN:
        return tr("The new password needs at least {n} characters.", n=PASSWORD_MIN)
    if len(password) > PASSWORD_MAX:
        return tr("The new password may have at most {n} characters.", n=PASSWORD_MAX)
    low = password.lower()
    core = re.sub(r"^[\W\d_]+|[\W\d_]+$", "", low)   # “!!Passwort2024!” → “passwort”
    name = str(name or "").strip().lower()
    if (len(set(low)) < 5 or core in COMMON_WORDS or (len(name) >= 3 and name in low)
            or any(low in s * 2 for s in SEQUENCES)):
        return tr("This password is too easy to guess. A sentence of several words works well.")
    return ""


def password_hash(password):
    salt = secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, HASH_CYCLES)
    return f"pbkdf2_sha256${HASH_CYCLES}${base64.b64encode(salt).decode()}${base64.b64encode(value).decode()}"


def check_password(password, saved):
    if len(password) > PASSWORD_MAX:   # never longer than allowed: don't spend time on it
        return False
    try:
        kind, cycles, salt, value = str(saved).split("$")
        new = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(cycles))
        return kind == "pbkdf2_sha256" and hmac.compare_digest(new, base64.b64decode(value))
    except ValueError:
        return False


def needs_new_hash(saved):
    """True for a hash from an older version with fewer rounds: renewed after a successful sign-in."""
    try:
        return int(str(saved).split("$")[1]) < HASH_CYCLES
    except (IndexError, ValueError):
        return False


# Unknown names are checked against this hash, so the answer takes the same time and the timing does not reveal which
# names exist.
BLIND_HASH = password_hash(secrets.token_urlsafe(16))


# ---------------------------------------------------------------------------------------------
# One-time codes: for the first sign-in (console at start) and for resetting a password (reset-password in the bot's
# console). one_time_code.json only holds the hash, never the code itself. A code is valid once, until it expires and
# for at most CODE_ATTEMPTS wrong entries.
# ---------------------------------------------------------------------------------------------

CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # without 0/O and 1/I, easy to type
CODE_ATTEMPTS = 5


def code_file():
    from ..common import DATA_FOLDER
    return os.path.join(DATA_FOLDER, "one_time_code.json")


def _code_hash(code, salt=""):
    """Hash of a code. With a random salt per code (HMAC); codes from before 1.0.2 have none."""
    clean = "".join(z for z in str(code).upper() if z.isalnum())
    if salt:
        return hmac.new(bytes.fromhex(salt), ("hambot-code:" + clean).encode(), hashlib.sha256).hexdigest()
    return hashlib.sha256(("hambot-einmal:" + clean).encode()).hexdigest()


def _read_codes():
    """All codes per account name (lower case). Call under LOCK. A file from before 1.0.2 had a single code."""
    try:
        with open(code_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if "codes" not in data:
        migrate(data)   # code file from before 1.0.1 (German names)
        return {str(data.get("name", "")).lower(): data} if data.get("hash") else {}
    codes = data.get("codes")
    return {k: v for k, v in codes.items() if isinstance(v, dict)} if isinstance(codes, dict) else {}


def _valid(record, now):
    return record.get("until", 0) >= now and record.get("error", 0) < CODE_ATTEMPTS


def _write_codes(codes):
    """Saves the valid codes (atomically, 0600). Call under LOCK. Without codes the file goes away."""
    from ..common import write_json
    now = time.time()
    codes = {k: v for k, v in codes.items() if _valid(v, now)}
    if codes:
        write_json(code_file(), {"codes": codes})
    else:
        try:
            os.remove(code_file())
        except OSError:
            pass


def generate_one_time_code(name, purpose, minutes, groups=3):
    """
    New code for the account name (replaces an older one of this account, codes of other accounts stay). Returns the
    code, e.g. “7K4P-M2QX-9TRB”.
    """
    code = "-".join("".join(secrets.choice(CODE_CHARS) for _ in range(4)) for _ in range(groups))
    salt = secrets.token_hex(16)
    with LOCK:
        codes = _read_codes()
        codes[str(name).lower()] = {"name": str(name), "purpose": purpose, "salt": salt, "hash": _code_hash(code, salt),
                                    "until": time.time() + minutes * 60, "error": 0}
        _write_codes(codes)
    return code


def one_time_code_open(name=None):
    """The valid code record of this account (without the code), with name=None any valid one, otherwise None."""
    now = time.time()
    with LOCK:
        codes = _read_codes()
    if name is not None:
        record = codes.get(str(name).strip().lower())
        return record if record and _valid(record, now) else None
    return next((r for r in codes.values() if _valid(r, now)), None)


def redeem_one_time_code(name, code):
    """
    True if the code is right for this account. Then it is used up. A wrong code counts as a failed attempt, after
    CODE_ATTEMPTS it is no longer valid. Reading, checking and counting happen in one step under the lock, so two
    requests at the same time can't both use the same code or both get a guess for free. Returns (ok, record).
    """
    key = str(name).strip().lower()
    with LOCK:
        codes = _read_codes()
        record = codes.get(key)
        if not record or not _valid(record, time.time()):
            return False, None
        ok = hmac.compare_digest(str(record.get("hash", "")), _code_hash(code, record.get("salt", "")))
        if ok:
            codes.pop(key)
        else:
            record["error"] = record.get("error", 0) + 1
        _write_codes(codes)
    return ok, record


CODE_PATTERN = re.compile(r"[A-Za-z2-9]{4}(-[A-Za-z2-9]{4}){1,2}")


def looks_like_code(text):
    return bool(CODE_PATTERN.fullmatch(str(text or "").strip()))
