"""Bestandsänderungen und Fortschreibung geplanter Vertragsstände."""
import json
from uuid import uuid4

from ...database import application_calculations, events, projections
from ...database.clock import business_day
from ...database.temporal import ensure_temporal, utc_now
from ...modules.products.age import age_on, parse_birth_date
from ...modules.products.change_pricing import CHANGE_FIELDS
from . import adjustments, tariffs
from .change_types import BY_KIND
from .tariffs import version_of

RISK = ("postal_code", "age", "family", "children")
ADDRESS = ("street", "house_number", "postal_code", "city")
ERASED = "Die personenbezogenen Daten dieses Vertragszeitraums wurden gelöscht."
HOLDER_FIELDS = ("family", "children", *ADDRESS, "birth_date")


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy_changes (
            id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            kind TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, reason TEXT NOT NULL,
            family TEXT, children INTEGER, postal_code TEXT, street TEXT, house_number TEXT, city TEXT,
            customer_version_id INTEGER REFERENCES customer_versions(id)
        );
        CREATE TABLE IF NOT EXISTS policy_premium_calculations (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            change_id TEXT NOT NULL REFERENCES policy_changes(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            postal_code TEXT NOT NULL, age INTEGER NOT NULL, family TEXT NOT NULL, children INTEGER NOT NULL,
            damage_cost TEXT NOT NULL, fixed_cost TEXT NOT NULL, premium TEXT NOT NULL,
            currency TEXT NOT NULL, period TEXT NOT NULL, contents TEXT, example INTEGER, extra TEXT
        );
        CREATE TABLE IF NOT EXISTS policy_change_evaluations (
            id INTEGER PRIMARY KEY, change_id TEXT NOT NULL REFERENCES policy_changes(id),
            version_id INTEGER NOT NULL UNIQUE REFERENCES policy_versions(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, ruleset TEXT NOT NULL,
            repriced INTEGER NOT NULL, reason TEXT NOT NULL,
            calculation_id INTEGER REFERENCES policy_premium_calculations(id)
        );
    """)
    ensure_temporal(db, ("policy_changes", "policy_premium_calculations", "policy_change_evaluations"))
    db.commit()


def _base(db, policy_id):
    row = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    if not row:
        raise ValueError("Police nicht gefunden.")
    snapshot = json.loads(row["snapshot"])
    calculation = (application_calculations.by_id(db, snapshot["calculation_id"]) if "calculation_id" in snapshot
                   else application_calculations.latest(db, snapshot["application_id"]))
    snapshot.pop("inputs", None)
    snapshot.pop("quote", None)
    if calculation["id"] is not None:
        snapshot["calculation_id"] = calculation["id"]
    for field in RISK:
        snapshot["risk_" + field] = calculation["inputs"][field]
    if calculation["inputs"].get("birth_date"):
        snapshot["birth_date"] = calculation["inputs"]["birth_date"]
    from ..customers.identity import version_at
    customer_id = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
    address = version_at(db, customer_id, row["effective_at"]) if customer_id else None
    if address:
        for field in ADDRESS:
            snapshot["address_" + field] = address[field]
    snapshot["status"] = "active"
    return row, snapshot, calculation["quote"]


def erased_at(db, policy_id, day):
    """Gehört das Datum zu einem Zeitraum, dessen personenbezogene Daten gelöscht sind?"""
    return db.execute("""
        SELECT 1 FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
          AND (i.business_valid_to IS NULL OR ? < i.business_valid_to) AND json_extract(v.snapshot, '$.erased')
    """, (policy_id, day, day)).fetchone() is not None


def used_birth_date(db, policy_id, start):
    """Das zuletzt verwendete Geburtsdatum des Kunden, dessen Zeit an ``start`` beginnt."""
    changed = db.execute("""
        SELECT birth_date FROM policy_changes WHERE policy_id = ? AND birth_date IS NOT NULL AND effective_at = ?
          AND id NOT IN (SELECT change_id FROM policy_change_withdrawals)
        ORDER BY recorded_at DESC, rowid DESC LIMIT 1
    """, (policy_id, start)).fetchone()
    return changed[0] if changed else _base(db, policy_id)[1].get("birth_date")


def state_at(db, policy_id, day, *, before=False):
    """Vertragsstand an ``day`` oder mit ``before`` der letzte davor, samt Tarifmerkmalen.

    Als Zweites folgt die Tarifberechnung bei Vertragsschluss.
    """
    _, state, quote = _base(db, policy_id)
    row = db.execute(f"""
        SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from {'<' if before else '<='} ?
        ORDER BY i.business_valid_from DESC LIMIT 1
    """, (policy_id, day)).fetchone()
    return {**state, **json.loads(row["snapshot"])}, quote


def _superseded(change, changes):
    """Ein später erfasster Wechsel des Versicherungsnehmers hebt frühere Planungen ab seinem Datum auf.

    Laufzeit und Beitragsanpassung gehören zum Vertrag und bleiben bestehen. Ein Tarifwechsel am selben Tag gilt weiter, weil der neue
    Kunde für diesen Tarif geprüft wurde.
    """
    return change["kind"] not in ("renewal", "adjustment") and any(
        c["kind"] == "holder" and (c["effective_at"] < change["effective_at"] or (
            c["effective_at"] == change["effective_at"] and change["kind"] != "tariff"))
        and (c["recorded_at"], c["id"]) > (change["recorded_at"], change["id"]) for c in changes)


def _ineffective(db, policy_id, changes):
    """Zurückgenommene Änderungen und solche, die ein wirksamer späterer Wechsel aufhebt."""
    withdrawn = {row[0] for row in db.execute("""
        SELECT w.change_id FROM policy_change_withdrawals w JOIN policy_changes c ON c.id = w.change_id WHERE c.policy_id = ?
    """, (policy_id,))}
    effective = [c for c in changes if c["id"] not in withdrawn]
    return withdrawn | {c["id"] for c in effective if _superseded(c, effective)}


def planned_tariff_change(db, policy_id, day):
    """Datum des nächsten erfassten Tarifwechsels nach ``day``, auch wenn eine Kündigung ihn vorläufig aufhebt."""
    changes = [dict(row) for row in db.execute("SELECT * FROM policy_changes WHERE policy_id = ?", (policy_id,))]
    ineffective = _ineffective(db, policy_id, changes)
    return min((c["effective_at"] for c in changes
                if c["kind"] == "tariff" and c["effective_at"] > day and c["id"] not in ineffective), default=None)


def withdraw(db, change_ids, reason, actor, recorded):
    """Nimmt Änderungen zurück. Sie bleiben gespeichert, der Vertragsstand ist danach neu abzuleiten."""
    db.executemany("""
        INSERT INTO policy_change_withdrawals (change_id, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?)
    """, [(change_id, reason, actor, recorded, business_day(recorded)) for change_id in change_ids])


def _price(db, policy_id, change, snapshot, quote, recorded):
    inputs = {field: snapshot["risk_" + field] for field in RISK}
    version = version_of(snapshot, quote)
    result = tariffs.price(version, inputs, snapshot.get("premium_adjustments", ()))
    contents = [item.describe() for item in version.contents] if snapshot.get("tariff_version") else quote.get("contents", [])
    cursor = db.execute("""
        INSERT INTO policy_premium_calculations
        (policy_id, change_id, recorded_at, effective_at, product_id, product_version, postal_code, age,
         family, children, damage_cost, fixed_cost, premium, currency, period, contents, example, extra, birth_date, adjustment_factor)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
    """, (policy_id, change["id"], recorded, change["effective_at"], result["product"], result["version"],
          *(inputs[f] for f in RISK), result["damage_cost"], result["fixed_cost"], result["premium"],
          result["currency"], result["period"], json.dumps(contents), int(result.get("example", False)), snapshot.get("birth_date"),
          result.get("adjustment_factor")))
    snapshot["policy_calculation_id"] = cursor.lastrowid
    return result


def _within_term(change, state):
    """Eine Verlängerung schließt genau an das bisherige Ende an, andere Änderungen liegen davor."""
    end = state.get("effective_until")
    return end == change["effective_at"] if change["kind"] == "renewal" else not end or change["effective_at"] < end


def _comparable(snapshot):
    return {key: value for key, value in snapshot.items() if key != "recorded_at"}


def rebuild(db, policy_id, recorded, change_code):
    """Spätere Stände aus den erfassten Änderungen erneut ableiten. ``change_code`` ist der Anlass der Bewegung."""
    issue, state, quote = _base(db, policy_id)
    changes = [dict(row) for row in db.execute(
        "SELECT * FROM policy_changes WHERE policy_id = ? ORDER BY effective_at, recorded_at, id", (policy_id,))]
    latest = {}
    for row in db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id
    """, (policy_id,)):
        latest[row["change_key"]] = dict(row)
    cancellation = latest.get("cancellation")
    timeline = [(c["effective_at"], c["recorded_at"], c["id"], "change", c) for c in changes]
    if cancellation and cancellation["operation"] == "upsert":
        timeline.append((cancellation["effective_at"], cancellation["recorded_at"], "cancellation", "cancel", cancellation))
    ineffective = _ineffective(db, policy_id, changes)
    # Eine Verlängerung zuerst: Erst danach besteht der Vertrag an diesem Tag und kann weitere Änderungen aufnehmen.
    for effective, _, key, kind, event in sorted(
            timeline, key=lambda e: (e[0], e[3] != "cancel", e[4].get("kind") != "renewal", e[1], e[2])):
        old = latest.get(key)
        if old and old["operation"] == "upsert" and key not in ineffective:
            old_snapshot = json.loads(old["snapshot"])
            # Gelöschte Stände und die Übertragung danach gelten weiter. Ihre Grundlagen sind nicht mehr vorhanden.
            if old_snapshot.get("erased") or (state.get("erased") and event.get("kind") == "holder"):
                state = old_snapshot
                continue
        if kind == "cancel":
            desired = dict(state, status="cancelled", effective_at=effective, recorded_at=recorded)
            cancellation_snapshot = json.loads(event["snapshot"])
            desired["cancellation_reason"] = cancellation_snapshot.get("cancellation_reason", "Storno erfasst.")
            for field in ("termination_ruleset", "cancellation_reason_code", "reason_catalog_version", "cancelled_by"):
                if field in cancellation_snapshot:
                    desired[field] = cancellation_snapshot[field]
        elif key in ineffective or state["status"] != "active" or not _within_term(event, state):
            old = latest.get(key)
            if old and old["operation"] == "upsert":
                revision = db.execute("""
                    INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation, change_code)
                    VALUES (?, ?, ?, ?, ?, 'withdraw', ?)
                """, (policy_id, key, recorded, effective, old["snapshot"], change_code)).lastrowid
                withdrawn = dict(json.loads(old["snapshot"]), effective_at=effective, recorded_at=recorded, withdrawn=True)
                events.record(db, policy_id, revision, withdrawn, "PolicyChangeRevised", "correction", recorded)
            continue
        else:
            desired = dict(state, effective_at=effective, recorded_at=recorded)
            for field in ("pricing_rule", "repriced", "pricing_reason"):
                desired.pop(field, None)
            changed = []
            if event["kind"] == "holder":
                desired["customer_id"] = event["customer_id"]
                changed.append("holder")
            if event["kind"] == "renewal":
                desired["effective_until"] = event["renewed_until"]
                changed.append("renewal")
            if event["kind"] == "tariff":
                desired["tariff_version"] = event["tariff_version"]
                changed.append("tariff")
            product = version_of(desired, quote)
            if event["kind"] == "adjustment":
                adjustment = adjustments.get(db, event["adjustment_id"])
                desired["premium_adjustments"] = [*state.get("premium_adjustments", ()), tariffs.adjustment_entry(adjustment)]
                if tariffs.matches(product, adjustment):  # Sonst wirkt sie erst nach einer Rückkehr in diesen Tarif.
                    changed.append("adjustment")
            for field in CHANGE_FIELDS:
                value = event.get(field)
                if value is not None:
                    column = ("birth_date" if field == "birth_date" else
                              "risk_" + field if field in RISK else "address_" + field)
                    if desired.get(column) != value:
                        desired[column] = value
                        changed.append(field)
                    if field == "postal_code":
                        desired["address_postal_code"] = value
            reprice, reason = product.change_pricing_rules.evaluate(changed)
            desired.update(pricing_rule=product.change_pricing_rules.version, repriced=reprice, pricing_reason=reason)
            old = latest.get(key)
            old_snapshot = json.loads(old["snapshot"]) if old else {}
            if reprice:
                if desired.get("birth_date"):
                    # Jede Neuberechnung verwendet das Alter zu ihrem Wirksamkeitsdatum.
                    desired["risk_age"] = age_on(desired["birth_date"], effective)
                    if not {"birth_date", "holder", "tariff"} & set(changed) and not tariffs.has_price(product, desired):
                        desired["risk_age"] = state["risk_age"]  # Der Tarif endet vor diesem Alter, der Vertrag aber nicht.
                same_risk = all(old_snapshot.get(f) == desired.get(f)
                                for f in ("tariff_version", "premium_adjustments", *("risk_" + f for f in RISK)))
                if same_risk and old_snapshot.get("policy_calculation_id"):
                    desired["policy_calculation_id"] = old_snapshot["policy_calculation_id"]
                else:
                    _price(db, policy_id, event, desired, quote, recorded)
        old = latest.get(key)
        if not old or old["operation"] != "upsert" or _comparable(json.loads(old["snapshot"])) != _comparable(desired):
            version_id = db.execute("""
                INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, change_code)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (policy_id, key, recorded, effective, json.dumps(desired, ensure_ascii=False, sort_keys=True), change_code)).lastrowid
            if kind == "change":
                db.execute("""
                    INSERT INTO policy_change_evaluations
                    (change_id, version_id, recorded_at, effective_at, ruleset, repriced, reason, calculation_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (event["id"], version_id, recorded, effective, desired["pricing_rule"],
                      int(desired["repriced"]), desired["pricing_reason"],
                      desired.get("policy_calculation_id") if desired["repriced"] else None))
                if old:
                    events.record(db, policy_id, version_id, desired, "PolicyChangeRevised", "correction", recorded)
        state = desired
    projections.refresh_intervals(db, policy_id)


def add(db, policy_id, kind, effective, changes, reason, customer_version_id=None, *, allow_inactive=False,
        customer_id=None, change_code=None):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    allowed = {"family": ("family", "children"), "address": ADDRESS, "birth_date": ("birth_date",),
               "holder": HOLDER_FIELDS}
    if kind not in allowed or not isinstance(changes, dict) or not changes or set(changes) - set(allowed[kind]):
        raise ValueError("Ungültige Vertragsänderung.")
    if kind == "holder" and set(changes) != set(HOLDER_FIELDS):  # Kein Merkmal des bisherigen Kunden darf fortgelten.
        raise ValueError("Für den neuen Versicherungsnehmer werden alle Merkmale benötigt.")
    if "family" in changes and changes["family"] not in ("Single", "Couple"):
        raise ValueError("Ungültiger Familienstand.")
    if "children" in changes and (type(changes["children"]) is not int or not 0 <= changes["children"] <= 10):
        raise ValueError("Ungültige Kinderzahl.")
    for field in ADDRESS:
        if field in changes and (not isinstance(changes[field], str) or not changes[field].strip() or len(changes[field]) > 160):
            raise ValueError("Ungültige Anschrift.")
    if "postal_code" in changes and (len(changes["postal_code"]) != 5 or not changes["postal_code"].isascii() or not changes["postal_code"].isdigit()):
        raise ValueError("Ungültige Postleitzahl.")
    if "birth_date" in changes:
        parse_birth_date(changes["birth_date"])
    issue, _, _ = _base(db, policy_id)
    if db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'", (policy_id,)).fetchone():
        raise ValueError("Der Vertrag ist widerrufen.")
    if effective < issue["effective_at"]:
        raise ValueError("Die Änderung liegt vor Versicherungsbeginn.")
    row = db.execute("""
        SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
          AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
    """, (policy_id, effective, effective)).fetchone()
    if not row or (not allow_inactive and json.loads(row["snapshot"]).get("status") != "active"):
        raise ValueError("Zum Wirksamkeitsdatum besteht kein aktiver Vertrag.")
    if json.loads(row["snapshot"]).get("erased"):
        raise ValueError(ERASED)
    return _store(db, policy_id, kind, effective, changes, reason.strip(), customer_version_id, customer_id, change_code)


def renew(db, policy_id, effective, until, reason):
    """Verlängert den Vertrag ab seinem bisherigen Ende. Die Voraussetzungen prüft der Aufrufer."""
    result = _store(db, policy_id, "renewal", effective, {"renewed_until": until}, reason)
    if result["version_id"] is None:
        raise ValueError("Der Vertrag läuft nicht bis zu diesem Ende.")
    return result


def change_tariff(db, policy_id, effective, version, reason):
    """Führt den Vertrag ab diesem Tag mit einer anderen Produktversion. Die Voraussetzungen prüft der Aufrufer."""
    result = _store(db, policy_id, "tariff", effective, {"tariff_version": version}, reason)
    if result["version_id"] is None:
        raise ValueError("Zum gewünschten Datum besteht kein aktiver Vertrag.")
    return result


def adjust_premium(db, policy_id, effective, adjustment_id, reason):
    """Merkt eine freigegebene Anpassung vor. Ab einer noch ausstehenden Verlängerung gilt sie erst mit dieser."""
    return _store(db, policy_id, "adjustment", effective, {"adjustment_id": adjustment_id}, reason)


def _store(db, policy_id, kind, effective, changes, reason, customer_version_id=None, customer_id=None, change_code=None):
    change_code = change_code or BY_KIND[kind]
    change_id, recorded = str(uuid4()), utc_now()
    fields = tuple(changes)
    db.execute(f"""
        INSERT INTO policy_changes (id, policy_id, kind, recorded_at, effective_at, reason, customer_version_id, customer_id,
                                    change_code, {', '.join(fields)})
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, {', '.join('?' for _ in fields)})
    """, (change_id, policy_id, kind, recorded, effective, reason, customer_version_id, customer_id, change_code,
          *(changes[f] for f in fields)))
    rebuild(db, policy_id, recorded, change_code)
    version = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = ? ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id, change_id)).fetchone()
    if version is None:
        # Eine geplante Stornierung kann die Änderung vorläufig unwirksam machen.
        return {"change_id": change_id, "version_id": None, "recorded_at": recorded}
    events.record(db, policy_id, version["id"], json.loads(version["snapshot"]),
                  "PolicyRenewed" if kind == "renewal" else "PolicyChanged",
                  "correction" if effective < business_day(recorded) else "regular", recorded)
    return {"change_id": change_id, "version_id": version["id"], "recorded_at": recorded, "snapshot": json.loads(version["snapshot"])}
