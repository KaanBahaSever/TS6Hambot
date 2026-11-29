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

from ..sprache import merken


SITZUNG_STUNDEN = 12
SITZUNGEN = {}            # Cookie -> {"bis": Zeitpunkt, "meldung": Text, "name": Konto, "stand": Passwort-Stand}
FEHLVERSUCHE = {}         # IP oder "konto:Name" -> [Zeitpunkte]
SPERRE = threading.Lock()


# Was Freunde dürfen, pro Konto per Häkchen. Der Admin darf alles, Einstellungen und Konten nur er.
RECHTE = [("spiele_start", merken("Spieleserver starten und neu starten")), ("spiele_stopp", merken("Spieleserver stoppen")),
          ("musikbot", merken("Musikbot zurückholen")), ("leute", merken("Leute verschieben, anstupsen und anschreiben")),
          ("verwalten", merken("Gruppen ändern und Leute rauswerfen"))]
AKTION_RECHT = {"server_start": "spiele_start", "server_neustart": "spiele_start", "server_stopp": "spiele_stopp",
                "musikbot_holen": "musikbot", "verschieben": "leute", "anstupsen": "leute", "anschreiben": "leute",
                "gruppe_geben": "verwalten", "gruppe_nehmen": "verwalten",
                "kick_channel": "verwalten", "kick_server": "verwalten"}

# Passwörter stehen nur als Hash in manage.json (PBKDF2, absichtlich langsam gegen Durchprobieren).
HASH_RUNDEN = 300000
# Für Start-Passwörter: ohne Zeichen, die man leicht verwechselt (0/O, 1/l/I)
PASSWORT_ZEICHEN = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
KONTO_NAME = re.compile(r"[A-Za-z0-9ÄÖÜäöüß _.-]{3,32}")


def passwort_hash(passwort):
    salz = secrets.token_bytes(16)
    wert = hashlib.pbkdf2_hmac("sha256", passwort.encode(), salz, HASH_RUNDEN)
    return f"pbkdf2_sha256${HASH_RUNDEN}${base64.b64encode(salz).decode()}${base64.b64encode(wert).decode()}"


def passwort_pruefen(passwort, gespeichert):
    try:
        art, runden, salz, wert = str(gespeichert).split("$")
        neu = hashlib.pbkdf2_hmac("sha256", passwort.encode(), base64.b64decode(salz), int(runden))
        return art == "pbkdf2_sha256" and hmac.compare_digest(neu, base64.b64decode(wert))
    except ValueError:
        return False


# Für unbekannte Namen wird gegen diesen Hash geprüft, damit die Antwort gleich lange dauert und
# man nicht an der Zeit erkennt, welche Namen es gibt.
BLIND_HASH = passwort_hash(secrets.token_urlsafe(16))


# ---------------------------------------------------------------------------------------------
# Einmal-Codes: für die erste Anmeldung (Konsole beim Start) und zum Zurücksetzen eines Passworts
# (reset-password in der Konsole des Bots). In einmal_code.json steht nur der Hash, nie der Code selbst.
# Ein Code gilt einmal, bis zu seinem Ablauf und höchstens für CODE_VERSUCHE falsche Eingaben.
# ---------------------------------------------------------------------------------------------

CODE_ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # ohne 0/O und 1/I, gut abzutippen
CODE_VERSUCHE = 5


def _code_datei():
    from ..grundlagen import DATEN_ORDNER
    return os.path.join(DATEN_ORDNER, "einmal_code.json")


def _code_hash(code):
    sauber = "".join(z for z in str(code).upper() if z.isalnum())
    return hashlib.sha256(("hambot-einmal:" + sauber).encode()).hexdigest()


def einmal_code_erzeugen(name, zweck, minuten, gruppen=3):
    """Neuer Code für das Konto name (ersetzt einen alten). Gibt den Code zurück, z. B. „7K4P-M2QX-9TRB“."""
    from ..grundlagen import nur_fuer_mich
    code = "-".join("".join(secrets.choice(CODE_ZEICHEN) for _ in range(4)) for _ in range(gruppen))
    with SPERRE, nur_fuer_mich(_code_datei()) as f:
        json.dump({"name": str(name), "zweck": zweck, "hash": _code_hash(code), "bis": time.time() + minuten * 60,
                   "fehler": 0}, f)
    return code


def einmal_code_offen():
    """Der gültige Code-Eintrag (ohne den Code) oder None."""
    try:
        with open(_code_datei(), encoding="utf-8") as f:
            eintrag = json.load(f)
    except (OSError, ValueError):
        return None
    if eintrag.get("bis", 0) < time.time() or eintrag.get("fehler", 0) >= CODE_VERSUCHE:
        return None
    return eintrag


def einmal_code_einloesen(name, code):
    """
    True, wenn der Code für dieses Konto stimmt. Dann ist er verbraucht. Ein falscher Code zählt als Fehlversuch,
    nach CODE_VERSUCHE gilt er nicht mehr. Gibt (ok, eintrag) zurück.
    """
    from ..grundlagen import nur_fuer_mich
    eintrag = einmal_code_offen()
    if not eintrag or str(eintrag.get("name", "")).lower() != str(name).strip().lower():
        return False, None
    ok = hmac.compare_digest(eintrag["hash"], _code_hash(code))
    with SPERRE:
        if ok:
            try:
                os.remove(_code_datei())
            except OSError:
                pass
        else:
            eintrag["fehler"] = eintrag.get("fehler", 0) + 1
            with nur_fuer_mich(_code_datei()) as f:
                json.dump(eintrag, f)
    return ok, eintrag


CODE_MUSTER = re.compile(r"[A-Za-z2-9]{4}(-[A-Za-z2-9]{4}){1,2}")


def sieht_wie_code(text):
    return bool(CODE_MUSTER.fullmatch(str(text or "").strip()))
