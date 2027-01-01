"""Liest Kontoauszüge im Format camt.053 (ISO 20022), eine Teilmenge ohne Sammelbuchungen und Fremdwährung.

Eine Datei wird ganz angenommen oder ganz abgelehnt. Saldo, Zahl und Richtung der Umsätze müssen zusammenpassen, sonst fehlte womöglich eine Zahlung.
"""
import hashlib
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree

from ..billing.mandates import normalize_iban

FORMAT = "camt.053-auszug-v1"
CURRENCY = "EUR"
# Die Bankleitzahl 00000000 ist nicht vergeben. Ein Auszug eines echten Kontos wird deshalb immer abgelehnt.
ACCOUNT = "DE76000000000000005100"
MAX_ENTRIES, MAX_TEXT = 2000, 500
_DIRECTIONS = {"CRDT": "credit", "DBIT": "debit"}
_AMOUNT = re.compile(r"[0-9]{1,11}(\.[0-9]{1,2})?")


def _local(element):
    return element.tag.rsplit("}", 1)[-1]


def _all(element, *path):
    found = [element]
    for name in path:
        found = [child for parent in found for child in parent if _local(child) == name]
    return found


def _text(element, *path):
    return next((text for text in ((child.text or "").strip() for child in _all(element, *path)) if text), None)


def _amount(element, what):
    found = next(iter(_all(element, "Amt")), None)
    text = (found.text or "").strip() if found is not None else ""
    if not _AMOUNT.fullmatch(text):
        raise ValueError(f"{what}: Der Betrag fehlt oder ist ungültig.")
    if found.get("Ccy") != CURRENCY:
        raise ValueError(f"{what}: Angenommen wird nur {CURRENCY}.")
    return Decimal(text).quantize(Decimal("0.01"))


def _direction(element, what):
    code = _text(element, "CdtDbtInd")
    if code not in _DIRECTIONS:
        raise ValueError(f"{what}: Es fehlt, ob der Betrag eingeht oder abgeht.")
    return _DIRECTIONS[code]


def _day(element, name, what):
    value = _text(element, name, "Dt") or (_text(element, name, "DtTm") or "")[:10]
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValueError(f"{what}: Das Datum fehlt oder ist ungültig.") from None


def _balance(statement, code):
    for balance in _all(statement, "Bal"):
        if _text(balance, "Tp", "CdOrPrtry", "Cd") == code:
            amount = _amount(balance, "Saldo")
            return (amount if _direction(balance, "Saldo") == "credit" else -amount), _day(balance, "Dt", "Saldo")
    raise ValueError("Dem Auszug fehlt der Anfangs- oder Endsaldo.")


def _iban(value):
    try:
        return normalize_iban(value)
    except ValueError:
        return None  # Konten außerhalb des SEPA-Raums bleiben ungenannt, der Umsatz zählt trotzdem.


def _given(value):
    return None if value in (None, "NOTPROVIDED") else value[:MAX_TEXT]


def _entry(element, position):
    what = f"Umsatz {position}"
    details = _all(element, "NtryDtls", "TxDtls")
    if len(details) > 1:
        raise ValueError(f"{what}: Sammelbuchungen werden nicht angenommen, bitte den Auszug mit einzelnen Umsätzen abrufen.")
    if _text(element, "Sts", "Cd") not in (None, "BOOK") or _text(element, "Sts") not in (None, "BOOK"):
        raise ValueError(f"{what}: Vorgemerkte Umsätze werden nicht angenommen.")
    detail, direction = details[0] if details else element, _direction(element, what)
    reference = _text(element, "AcctSvcrRef") or _text(detail, "Refs", "AcctSvcrRef")
    if not reference:
        raise ValueError(f"{what}: Die Kennung der Bank fehlt. Ohne sie ließe sich eine doppelte Buchung nicht erkennen.")
    amount = _amount(element, what)
    if not amount:
        raise ValueError(f"{what}: Der Betrag ist null.")
    other = "Dbtr" if direction == "credit" else "Cdtr"  # Die Gegenseite der Buchung
    values = {"bank_reference": reference[:MAX_TEXT], "direction": direction, "amount": str(amount), "currency": CURRENCY,
              "booked_on": _day(element, "BookgDt", what), "valued_on": _day(element, "ValDt" if _all(element, "ValDt") else "BookgDt", what),
              "party_name": _given(_text(detail, "RltdPties", other, "Nm") or _text(detail, "RltdPties", other, "Pty", "Nm")),
              "iban": _iban(_text(detail, "RltdPties", other + "Acct", "Id", "IBAN")), "end_to_end": _given(_text(detail, "Refs", "EndToEndId")),
              "mandate_reference": _given(_text(detail, "Refs", "MndtId")),
              "purpose": _given(" ".join((part.text or "").strip() for part in _all(detail, "RmtInf", "Ustrd")).strip() or _text(detail, "RmtInf", "Strd", "CdtrRefInf", "Ref")),
              "return_code": _given(_text(detail, "RtrInf", "Rsn", "Cd"))}
    return dict(values, content_key=hashlib.sha256(json.dumps(values, ensure_ascii=False, sort_keys=True).encode()).hexdigest())


def _statement(element):
    account = _iban(_text(element, "Acct", "Id", "IBAN"))
    if account != ACCOUNT:
        raise ValueError("Der Auszug gehört nicht zum Demokonto. Auszüge echter Konten werden nicht angenommen.")
    entries = [_entry(item, position) for position, item in enumerate(_all(element, "Ntry"), 1)]
    if len(entries) > MAX_ENTRIES:
        raise ValueError(f"Ein Auszug enthält höchstens {MAX_ENTRIES} Umsätze.")
    (opening, opened_on), (closing, closed_on) = _balance(element, "OPBD"), _balance(element, "CLBD")
    total = sum((Decimal(item["amount"]) * (1 if item["direction"] == "credit" else -1) for item in entries), Decimal("0.00"))
    if opening + total != closing:
        raise ValueError(f"Die Umsätze ergeben {opening + total} statt des Endsaldos {closing}. Der Auszug ist unvollständig.")
    if opened_on > closed_on or any(item["booked_on"] > closed_on for item in entries):
        raise ValueError("Die Tage des Auszugs passen nicht zu seinen Umsätzen.")
    if len({item["bank_reference"] for item in entries}) != len(entries):
        raise ValueError("Der Auszug nennt eine Kennung der Bank doppelt.")
    reference = _text(element, "Id")
    if not reference:
        raise ValueError("Dem Auszug fehlt seine Nummer.")
    return {"reference": reference[:MAX_TEXT], "iban": account, "opened_on": opened_on, "closed_on": closed_on, "opening": str(opening), "closing": str(closing),
            "currency": CURRENCY, "entries": entries}


def read(content):
    """Ein Auszug mit seinen Umsätzen. Dokumenttypen sind verboten, sie erlauben Verweise auf andere Dateien."""
    try:
        if "<!DOCTYPE" in content.decode("utf-8").upper():
            raise ValueError("Die Datei enthält eine Dokumenttyp-Angabe und wird nicht gelesen.")
        root = ElementTree.fromstring(content)
    except (UnicodeDecodeError, ElementTree.ParseError):
        raise ValueError("Die Datei ist kein gültiges XML in UTF-8.") from None
    statements = _all(root, "BkToCstmrStmt", "Stmt")
    if _local(root) != "Document" or len(statements) != 1:
        raise ValueError("Die Datei ist kein Kontoauszug im Format camt.053 mit genau einem Auszug.")
    try:
        return dict(_statement(statements[0]), sha256=hashlib.sha256(content).hexdigest())
    except InvalidOperation:
        raise ValueError("Der Auszug enthält einen ungültigen Betrag.") from None
