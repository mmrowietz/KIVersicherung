"""Einmalige Codes für Schreiben an eine gespeicherte Anschrift. Gespeichert wird nur ihr Hashwert."""
import hashlib
import hmac
import secrets

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # ohne leicht verwechselbare Zeichen
_LENGTH = 12


def new_code():
    code = "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))
    return "-".join(code[start:start + 4] for start in range(0, _LENGTH, 4))


def new_salt():
    return secrets.token_bytes(16)


def digest(code, salt):
    """Leerzeichen, Striche und Kleinschreibung spielen bei der Eingabe keine Rolle."""
    code = "".join(sign for sign in code.upper() if sign.isalnum())
    return hashlib.scrypt(code.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def matches(code, salt, expected):
    return hmac.compare_digest(digest(code, salt), expected)
