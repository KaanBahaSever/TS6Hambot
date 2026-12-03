"""
Self-signed certificate for https, only with the Python standard library (without the openssl program, which is missing
e.g. in the Python container of Kinetic). RSA 2048 bit, signed with SHA-256, valid for 10 years.

The TLS part (encrypting the connection) is still done by Python's ssl module. This only creates the two files: the
private key (PKCS#1) and the certificate (X.509 v3), both in PEM format.
"""

import base64
import datetime
import hashlib
import ipaddress
import math
import os
import secrets

from .i18n import tr_bot

E = 65537
SMALL_PRIMES = [p for p in range(3, 2000, 2) if all(p % t for t in range(3, int(p ** 0.5) + 1, 2))]


# --- Primes and RSA key ---

def is_prime(n, cycles=40):
    """Miller-Rabin with random bases from secrets. With 40 rounds an error is practically impossible."""
    if n < 2:
        return False
    for p in SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(cycles):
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


def prime(bits):
    while True:
        # the top two bits set, so p * q is exactly 2 * bits long; odd
        candidate = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if is_prime(candidate) and math.gcd(E, candidate - 1) == 1:
            return candidate


def rsa_key(bits=2048):
    while True:
        p, q = prime(bits // 2), prime(bits // 2)
        n = p * q
        if p != q and n.bit_length() == bits:
            break
    d = pow(E, -1, (p - 1) * (q - 1) // math.gcd(p - 1, q - 1))
    return {"n": n, "e": E, "d": d, "p": p, "q": q, "dp": d % (p - 1), "dq": d % (q - 1), "qinv": pow(q, -1, p)}


# --- ASN.1 / DER: how key and certificate are built ---

def _length(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, content):
    return bytes([tag]) + _length(len(content)) + content


def _int(n):
    b = n.to_bytes(max(1, (n.bit_length() + 8) // 8), "big")   # one byte more, so the number stays positive
    return _tlv(0x02, b)


def _seq(*parts):
    return _tlv(0x30, b"".join(parts))


def _oid(dots):
    numbers = [int(x) for x in dots.split(".")]
    out = bytes([40 * numbers[0] + numbers[1]])
    for z in numbers[2:]:
        pieces = [z & 0x7F]
        z >>= 7
        while z:
            pieces.append(0x80 | (z & 0x7F))
            z >>= 7
        out += bytes(reversed(pieces))
    return _tlv(0x06, out)


NULL = b"\x05\x00"
RSA = _seq(_oid("1.2.840.113549.1.1.1"), NULL)
SHA256_RSA = _seq(_oid("1.2.840.113549.1.1.11"), NULL)
SHA256_DIGESTINFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _name(cn):
    return _seq(_tlv(0x31, _seq(_oid("2.5.4.3"), _tlv(0x0C, cn.encode("utf-8")))))


def _time(t):
    if t.year < 2050:
        return _tlv(0x17, t.strftime("%y%m%d%H%M%SZ").encode())   # UTCTime
    return _tlv(0x18, t.strftime("%Y%m%d%H%M%SZ").encode())       # GeneralizedTime from 2050 on


def _alt_names(names):
    """subjectAltName: DNS names and IP addresses the certificate is meant for (browsers ignore the CN)."""
    items = []
    for n in dict.fromkeys(str(x).strip().lower() for x in names if str(x or "").strip()):
        try:
            items.append(_tlv(0x87, ipaddress.ip_address(n.strip("[]")).packed))
        except ValueError:
            if all(part and len(part) < 64 for part in n.split(".")) and len(n) < 254 and n.isascii():
                items.append(_tlv(0x82, n.encode("ascii")))
    return _seq(*items)


def _pem(kind, the):
    b64 = base64.b64encode(the).decode()
    lines = "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64))
    return f"-----BEGIN {kind}-----\n{lines}\n-----END {kind}-----\n"


def generate_cert(name="localhost", days=397, alt_names=()):
    """
    Returns (certificate as PEM, private key as PEM, SHA-256 fingerprint). 397 days: Apple devices and browsers refuse
    server certificates that are valid much longer, and without subjectAltName.
    """
    k = rsa_key()
    keyname = _seq(_int(0), *(_int(k[x]) for x in ("n", "e", "d", "p", "q", "dp", "dq", "qinv")))
    public = _seq(RSA, _tlv(0x03, b"\x00" + _seq(_int(k["n"]), _int(k["e"]))))
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    extensions = _seq(
        _seq(_oid("2.5.29.19"), b"\x01\x01\xff", _tlv(0x04, _seq())),                # basicConstraints: no CA
        _seq(_oid("2.5.29.15"), b"\x01\x01\xff", _tlv(0x04, _tlv(0x03, b"\x05\xa0"))),  # keyUsage: signature, key
        _seq(_oid("2.5.29.37"), _tlv(0x04, _seq(_oid("1.3.6.1.5.5.7.3.1")))),          # extKeyUsage: server
        *([_seq(_oid("2.5.29.17"), _tlv(0x04, _alt_names(alt_names)))] if alt_names else []),  # subjectAltName
    )
    tbs = _seq(
        _tlv(0xA0, _int(2)),                                    # version 3
        _int(secrets.randbits(63) | 1),                         # serial number
        SHA256_RSA,
        _name(name),
        _seq(_time(now - datetime.timedelta(days=1)), _time(now + datetime.timedelta(days=days))),
        _name(name),
        public,
        _tlv(0xA3, extensions),
    )
    # signature per PKCS#1 v1.5: 00 01 FF … FF 00 DigestInfo(SHA-256)
    digest = SHA256_DIGESTINFO + hashlib.sha256(tbs).digest()
    length_val = (k["n"].bit_length() + 7) // 8
    em = b"\x00\x01" + b"\xff" * (length_val - len(digest) - 3) + b"\x00" + digest
    signature = pow(int.from_bytes(em, "big"), k["d"], k["n"]).to_bytes(length_val, "big")
    if pow(int.from_bytes(signature, "big"), k["e"], k["n"]) != int.from_bytes(em, "big"):
        raise ValueError(tr_bot("Signature does not match"))
    cert = _seq(tbs, SHA256_RSA, _tlv(0x03, b"\x00" + signature))
    return _pem("CERTIFICATE", cert), _pem("RSA PRIVATE KEY", keyname), fingerprint(cert)


def fingerprint(the):
    return ":".join(f"{b:02X}" for b in hashlib.sha256(the).digest())


def fingerprint_from_file(path):
    with open(path, encoding="ascii") as f:
        text = f.read()
    b64 = text.split("-----BEGIN CERTIFICATE-----")[1].split("-----END CERTIFICATE-----")[0]
    return fingerprint(base64.b64decode("".join(b64.split())))


def write(path, content, secret=False):
    """Writes the file; the private key readable only by the own user (0600) right away."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if secret else 0o644)
    if secret:
        try:
            os.chmod(path, 0o600)   # also for an existing file
        except OSError:
            pass
    with os.fdopen(fd, "w", encoding="ascii", newline="\n") as f:
        f.write(content)
