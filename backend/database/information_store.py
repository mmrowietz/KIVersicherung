"""Unterlagen vor dem Antrag bereitstellen und die Zustimmungen des Kunden mit dem Antrag speichern (§§ 7, 9 Abs. 2 VVG)."""
import hashlib
from contextlib import closing
from datetime import date, timedelta
from uuid import uuid4

from . import clock
from .store import open_store
from ..modules.documents import pre_contract
from ..modules.documents.service import NOTICE
from ..modules.products.business_events import DELIVERY_DAYS
from ..modules.products.catalog import product_version

OUTDATED = "Die Unterlagen passen nicht mehr zu Ihrem Antrag. Bitte lassen Sie sie erneut anzeigen."


def _withdrawal_until(product, today):
    """Voraussichtlich letzter Tag der Widerrufsfrist bei Abschluss heute, Versand am nächsten Tag und angenommener Laufzeit."""
    received = date.fromisoformat(today) + timedelta(days=1 + DELIVERY_DAYS)
    return str(product.termination_terms.withdrawal_deadline(date.fromisoformat(today), received, received))


def provide(quote, start, end, frequency, path=None):
    """Erstellt die Unterlagen zu Tarif, Beginn und Beitrag. Sie enthalten keine Angaben zur Person."""
    product = product_version(quote["product"], quote["version"])
    recorded = clock.utc_now()
    today = clock.business_day(recorded)
    until = _withdrawal_until(product, today)
    early = start <= until
    content = pre_contract.information(product, quote, start, end, frequency, until, early, NOTICE)
    row = {"id": str(uuid4()), "product_id": quote["product"], "product_version": quote["version"], "start_at": start, "end_at": end,
           "payment_frequency": frequency, "premium": quote["premium"], "currency": quote["currency"], "early_start": int(early),
           "withdrawal_until": until, "content": content, "sha256": hashlib.sha256(content.encode()).hexdigest(),
           "ruleset": pre_contract.RULESET, "recorded_at": recorded, "effective_at": today}
    with closing(open_store(path)) as db, db:
        db.execute(f"INSERT INTO application_information ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()))
    return {"reference": row["id"], "content": content, "early_start": early, "withdrawal_until": until,
            **{key: quote[key] for key in ("premium", "currency", "period")}, "effective_at": start}


def _validated(consents):
    if not isinstance(consents, dict) or set(consents) != {"information", "received", "early_start"} \
            or not isinstance(consents["information"], str) or type(consents["early_start"]) is not bool:
        raise ValueError("Bitte lassen Sie sich zuerst die Unterlagen zum Vertrag anzeigen.")
    if consents["received"] is not True:
        raise ValueError("Bitte bestätigen Sie, dass Sie die Unterlagen erhalten haben.")
    return consents


def record_consents(db, application, consents):
    """Prüft die Unterlagen gegen den Antrag und hält die Zustimmungen in seiner Transaktion fest."""
    consents, quote, recorded = _validated(consents), application["quote"], application["recorded_at"]
    given = db.execute("SELECT * FROM application_information WHERE id = ?", (consents["information"],)).fetchone()
    wanted = (quote["product"], quote["version"], application["effective_at"], application["effective_until"], application["payment_frequency"],
              quote["premium"], quote["currency"], pre_contract.RULESET)
    if given is None or wanted != tuple(given[key] for key in (
            "product_id", "product_version", "start_at", "end_at", "payment_frequency", "premium", "currency", "ruleset")) \
            or db.execute("SELECT 1 FROM application_consents WHERE information_id = ?", (given["id"],)).fetchone():
        raise ValueError(OUTDATED)
    today = clock.business_day(recorded)
    until = _withdrawal_until(product_version(quote["product"], quote["version"]), today)
    early = application["effective_at"] <= until
    if early and not given["early_start"]:
        raise ValueError(OUTDATED)
    if early and not consents["early_start"]:
        first = date.fromisoformat(until) + timedelta(days=1)
        raise ValueError("Ohne Ihre Zustimmung beginnt der Versicherungsschutz nicht vor dem Ende der Widerrufsfrist. "
                         f"Stimmen Sie zu oder wählen Sie einen Beginn ab dem {first}.")
    # Eine Zustimmung ohne vorherigen Hinweis zählt nicht, der Hinweis steht nur bei frühem Beginn in den Unterlagen.
    db.execute("""
        INSERT INTO application_consents (application_id, information_id, early_start, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?)
    """, (application["id"], given["id"], int(bool(given["early_start"]) and consents["early_start"]), pre_contract.RULESET, recorded, today))


_UNUSED = "effective_at < ? AND NOT EXISTS (SELECT 1 FROM application_consents c WHERE c.information_id = application_information.id)"


def count_unused(db, cutoff):
    return db.execute(f"SELECT COUNT(*) FROM application_information WHERE {_UNUSED}", (cutoff,)).fetchone()[0]


def delete_unused(db, cutoff):
    """Entfernt Unterlagen, aus denen vor dem Stichtag kein Antrag wurde."""
    return db.execute(f"DELETE FROM application_information WHERE {_UNUSED}", (cutoff,)).rowcount
