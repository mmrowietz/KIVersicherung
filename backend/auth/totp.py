"""Zeitabhängige Codes nach RFC 6238, wie sie Authenticator-Apps erzeugen: SHA-1, sechs Ziffern, 30 Sekunden."""
import base64
import hmac
import secrets
import struct
from urllib.parse import quote, urlencode

STEP_SECONDS = 30
DIGITS = 6
WINDOW = 1  # Ein Schritt Abweichung je Richtung für ungenaue Uhren (RFC 6238, Abschnitt 5.2)
ISSUER = "KIVersicherung"


def new_secret():
    """160 Bit, wie RFC 4226 empfiehlt."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code(secret, step):
    digest = hmac.digest(base64.b32decode(secret), struct.pack(">Q", step), "sha1")
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7fffffff) % 10 ** DIGITS:0{DIGITS}d}"


def matching_step(secret, value, moment, after=-1):
    """Zeitschritt, zu dem der Code passt, sonst ``None``. Schritte bis ``after`` sind verbraucht, damit kein Code zweimal gilt."""
    value = "".join(value.split()) if isinstance(value, str) else ""
    if len(value) != DIGITS or not value.isascii() or not value.isdigit():
        return None
    now = int(moment.timestamp()) // STEP_SECONDS
    found = None
    for step in range(now - WINDOW, now + WINDOW + 1):
        if hmac.compare_digest(code(secret, step), value) and step > after:
            found = step
    return found


def uri(secret, username):
    """Inhalt des QR-Codes. Ziffern und Dauer entsprechen den üblichen Vorgaben und fehlen deshalb."""
    return f"otpauth://totp/{quote(f'{ISSUER}:{username}')}?" + urlencode({"secret": secret, "issuer": ISSUER})
