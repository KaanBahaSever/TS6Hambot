"""
Selbst ausgestelltes Zertifikat für https, nur mit der Python-Standardbibliothek (ohne das Programm openssl, das
z. B. im Python-Container von Kinetic fehlt). RSA 2048 Bit, signiert mit SHA-256, 10 Jahre gültig.

Den TLS-Teil (Verschlüsselung der Verbindung) macht weiter das ssl-Modul von Python. Hier entstehen nur die beiden
Dateien: der private Schlüssel (PKCS#1) und das Zertifikat (X.509 v3), beide im PEM-Format.
"""

import base64
import datetime
import hashlib
import math
import os
import secrets

from .sprache import tr_bot

E = 65537
KLEINE_PRIMZAHLEN = [p for p in range(3, 2000, 2) if all(p % t for t in range(3, int(p ** 0.5) + 1, 2))]


# --- Primzahlen und RSA-Schlüssel ---

def ist_primzahl(n, runden=40):
    """Miller-Rabin mit zufälligen Basen aus secrets. Bei 40 Runden ist ein Irrtum praktisch ausgeschlossen."""
    if n < 2:
        return False
    for p in KLEINE_PRIMZAHLEN:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(runden):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def primzahl(bits):
    while True:
        # die obersten zwei Bits gesetzt, damit p * q genau 2 * bits lang wird; ungerade
        kandidat = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if ist_primzahl(kandidat) and math.gcd(E, kandidat - 1) == 1:
            return kandidat


def rsa_schluessel(bits=2048):
    while True:
        p, q = primzahl(bits // 2), primzahl(bits // 2)
        n = p * q
        if p != q and n.bit_length() == bits:
            break
    d = pow(E, -1, (p - 1) * (q - 1) // math.gcd(p - 1, q - 1))
    return {"n": n, "e": E, "d": d, "p": p, "q": q, "dp": d % (p - 1), "dq": d % (q - 1), "qinv": pow(q, -1, p)}


# --- ASN.1 / DER: so sind Schlüssel und Zertifikat aufgebaut ---

def _laenge(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, inhalt):
    return bytes([tag]) + _laenge(len(inhalt)) + inhalt


def _int(n):
    b = n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big")   # ein Byte mehr, damit die Zahl positiv bleibt
    return _tlv(0x02, b)


def _seq(*teile):
    return _tlv(0x30, b"".join(teile))


def _oid(punkte):
    zahlen = [int(x) for x in punkte.split(".")]
    out = bytes([40 * zahlen[0] + zahlen[1]])
    for z in zahlen[2:]:
        stuecke = [z & 0x7F]
        z >>= 7
        while z:
            stuecke.append(0x80 | (z & 0x7F))
            z >>= 7
        out += bytes(reversed(stuecke))
    return _tlv(0x06, out)


NULL = b"\x05\x00"
RSA = _seq(_oid("1.2.840.113549.1.1.1"), NULL)
SHA256_RSA = _seq(_oid("1.2.840.113549.1.1.11"), NULL)
SHA256_DIGESTINFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _name(cn):
    return _seq(_tlv(0x31, _seq(_oid("2.5.4.3"), _tlv(0x0C, cn.encode("utf-8")))))


def _zeit(t):
    return _tlv(0x17, t.strftime("%y%m%d%H%M%SZ").encode())   # UTCTime, gilt bis 2049


def _pem(art, der):
    b64 = base64.b64encode(der).decode()
    zeilen = "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64))
    return f"-----BEGIN {art}-----\n{zeilen}\n-----END {art}-----\n"


def zertifikat_erzeugen(name="TS Verwaltung", tage=3650):
    """Gibt (Zertifikat als PEM, privater Schlüssel als PEM, SHA-256-Fingerabdruck) zurück."""
    k = rsa_schluessel()
    schluessel = _seq(_int(0), *(_int(k[x]) for x in ("n", "e", "d", "p", "q", "dp", "dq", "qinv")))
    oeffentlich = _seq(RSA, _tlv(0x03, b"\x00" + _seq(_int(k["n"]), _int(k["e"]))))
    jetzt = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    erweiterungen = _seq(
        _seq(_oid("2.5.29.19"), b"\x01\x01\xff", _tlv(0x04, _seq())),                # basicConstraints: kein CA
        _seq(_oid("2.5.29.15"), b"\x01\x01\xff", _tlv(0x04, _tlv(0x03, b"\x05\xa0"))),  # keyUsage: Signatur, Schlüssel
        _seq(_oid("2.5.29.37"), _tlv(0x04, _seq(_oid("1.3.6.1.5.5.7.3.1")))),          # extKeyUsage: Server
    )
    tbs = _seq(
        _tlv(0xA0, _int(2)),                                    # Version 3
        _int(secrets.randbits(63) | 1),                         # Seriennummer
        SHA256_RSA,
        _name(name),
        _seq(_zeit(jetzt - datetime.timedelta(days=1)), _zeit(jetzt + datetime.timedelta(days=tage))),
        _name(name),
        oeffentlich,
        _tlv(0xA3, erweiterungen),
    )
    # Signatur nach PKCS#1 v1.5: 00 01 FF … FF 00 DigestInfo(SHA-256)
    digest = SHA256_DIGESTINFO + hashlib.sha256(tbs).digest()
    laenge = (k["n"].bit_length() + 7) // 8
    em = b"\x00\x01" + b"\xff" * (laenge - len(digest) - 3) + b"\x00" + digest
    signatur = pow(int.from_bytes(em, "big"), k["d"], k["n"]).to_bytes(laenge, "big")
    if pow(int.from_bytes(signatur, "big"), k["e"], k["n"]) != int.from_bytes(em, "big"):
        raise ValueError(tr_bot("Signature does not match"))
    zert = _seq(tbs, SHA256_RSA, _tlv(0x03, b"\x00" + signatur))
    return _pem("CERTIFICATE", zert), _pem("RSA PRIVATE KEY", schluessel), fingerabdruck(zert)


def fingerabdruck(der):
    return ":".join(f"{b:02X}" for b in hashlib.sha256(der).digest())


def fingerabdruck_aus_datei(pfad):
    with open(pfad, encoding="ascii") as f:
        text = f.read()
    b64 = text.split("-----BEGIN CERTIFICATE-----")[1].split("-----END CERTIFICATE-----")[0]
    return fingerabdruck(base64.b64decode("".join(b64.split())))


def schreiben(pfad, inhalt, geheim=False):
    """Schreibt die Datei; den privaten Schlüssel gleich nur für den eigenen Benutzer lesbar (0600)."""
    fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if geheim else 0o644)
    if geheim:
        try:
            os.chmod(pfad, 0o600)   # auch bei einer schon vorhandenen Datei
        except OSError:
            pass
    with os.fdopen(fd, "w", encoding="ascii", newline="\n") as f:
        f.write(inhalt)
