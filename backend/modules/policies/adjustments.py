"""Protokoll der Beitragsanpassungen: Vorschau, Beschluss durch zwei Personen der Geschäftsleitung und Ergebnis je Vertrag."""
from . import change_reviews
from ...database.clock import business_day

APPROVALS = 2  # Nach § 23 VAG in der Auslegung der BaFin, siehe Gutachten B7
_RESULTS = change_reviews.ADJUSTMENT.rows
_VALID = "change_id NOT IN (SELECT change_id FROM policy_change_withdrawals)"  # Nach einem Einspruch zurückgenommene zählen nicht mehr.
_PENDING = """
    FROM premium_adjustment_items i JOIN premium_adjustments a ON a.id = i.adjustment_id
    JOIN premium_adjustment_decisions d ON d.adjustment_id = a.id AND d.outcome = 'approved'
    WHERE NOT EXISTS (SELECT 1 FROM change_reviews r WHERE r.adjustment_id = a.id AND r.policy_id = i.policy_id)
"""


def create(db, values, items, recorded):
    adjustment_id = db.execute("""
        INSERT INTO premium_adjustments
        (product_id, product_version, percent, ruleset, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (values["product_id"], values["product_version"], values["percent"], values["ruleset"], values["reason"],
          values["actor"], recorded, values["effective_at"])).lastrowid
    db.executemany("""
        INSERT INTO premium_adjustment_items
        (adjustment_id, policy_id, previous_premium, premium, currency, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, [(adjustment_id, item["policy_id"], item["previous_premium"], item["premium"], item["currency"], recorded,
           item["effective_at"]) for item in items])
    return adjustment_id


def get(db, adjustment_id):
    row = db.execute("SELECT * FROM premium_adjustments WHERE id = ?", (adjustment_id,)).fetchone()
    if row is None:
        raise ValueError("Beitragsanpassung nicht gefunden.")
    return dict(row)


def undecided(db, product_id, product_version):
    return db.execute("""
        SELECT id FROM premium_adjustments a WHERE product_id = ? AND product_version = ?
          AND NOT EXISTS (SELECT 1 FROM premium_adjustment_decisions d WHERE d.adjustment_id = a.id)
    """, (product_id, product_version)).fetchone()


def last_approved_day(db, product_id, product_version):
    return db.execute("""
        SELECT MAX(a.effective_at) FROM premium_adjustments a
        JOIN premium_adjustment_decisions d ON d.adjustment_id = a.id AND d.outcome = 'approved'
        WHERE a.product_id = ? AND a.product_version = ?
    """, (product_id, product_version)).fetchone()[0]


def approvals(db, adjustment_id):
    return [row[0] for row in db.execute("SELECT recorded_by FROM premium_adjustment_approvals WHERE adjustment_id = ? ORDER BY id", (adjustment_id,))]


def approve(db, adjustment_id, actor, recorded):
    """Hält eine Zustimmung fest. Erst die zweite Person beschließt die Anpassung, auch die Datenbank prüft das."""
    _undecided(db, adjustment_id)
    if actor in approvals(db, adjustment_id):
        raise ValueError("Sie haben bereits zugestimmt. Den Beschluss braucht eine zweite Person der Geschäftsleitung.")
    db.execute("INSERT INTO premium_adjustment_approvals (adjustment_id, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
               (adjustment_id, actor, recorded, business_day(recorded)))
    if len(approvals(db, adjustment_id)) >= APPROVALS:
        decide(db, adjustment_id, "approved", None, actor, recorded)


def _undecided(db, adjustment_id):
    get(db, adjustment_id)
    if db.execute("SELECT 1 FROM premium_adjustment_decisions WHERE adjustment_id = ?", (adjustment_id,)).fetchone():
        raise ValueError("Über diese Beitragsanpassung wurde bereits entschieden.")


def decide(db, adjustment_id, outcome, reason, actor, recorded):
    _undecided(db, adjustment_id)
    db.execute("""
        INSERT INTO premium_adjustment_decisions (adjustment_id, outcome, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (adjustment_id, outcome, reason, actor, recorded, business_day(recorded)))


def policies_due(db, horizon):
    """Verträge mit freigegebener, noch nicht umgesetzter Anpassung bis zum ``horizon``."""
    return [row[0] for row in db.execute(
        f"SELECT DISTINCT i.policy_id {_PENDING} AND i.effective_at <= ? ORDER BY 1", (horizon,))]


def pending(db, policy_id, horizon):
    return [dict(row) for row in db.execute(
        f"SELECT a.* {_PENDING} AND i.policy_id = ? AND i.effective_at <= ? ORDER BY a.effective_at, a.id",
        (policy_id, horizon))]


def last_day(db, policy_id):
    """Letzter Anpassungstag des Vertrags, auch wenn eine Kündigung ihn vorläufig aufhebt."""
    return db.execute("SELECT MAX(effective_at) FROM policy_changes WHERE policy_id = ? AND kind = 'adjustment' AND id NOT IN "
                      "(SELECT change_id FROM policy_change_withdrawals)",
                      (policy_id,)).fetchone()[0]


def record(db, policy_id, adjustment, decision, outcome, recorded, change_id=None):
    amounts = ("previous_premium", "premium", "currency", "terminable_until") if outcome == "adjusted" else ()
    change_reviews.record(
        db, "premium_adjustment", outcome, decision["reason"], adjustment["ruleset"], recorded, decision["effective_at"],
        adjustment_id=adjustment["id"], policy_id=policy_id, customer_id=decision["customer_id"], change_id=change_id,
        **{key: decision[key] for key in amounts})


def announced(db, change_id):
    """Mitgeteilte Werte und Prozentsatz zu einer Vertragsänderung."""
    return dict(db.execute(f"""
        SELECT r.*, a.percent, a.product_version, a.reason FROM {_RESULTS} r
        JOIN premium_adjustments a ON a.id = r.adjustment_id WHERE r.change_id = ?
    """, (change_id,)).fetchone())


def last_increase(db, policy_id):
    """Letzte Anpassung mit Sonderkündigungsrecht, auch nach Ablauf der Frist."""
    row = db.execute(f"""
        SELECT r.*, a.product_id, a.product_version FROM {_RESULTS} r JOIN premium_adjustments a ON a.id = r.adjustment_id
        WHERE r.policy_id = ? AND r.terminable_until IS NOT NULL AND r.{_VALID} ORDER BY r.effective_at DESC LIMIT 1
    """, (policy_id,)).fetchone()
    return dict(row) if row else None


def overview(db, adjustment_id=None):
    """Anpassungen mit Summen der Vorschau und Stand der Umsetzung. Die neueste zuerst."""
    rows = [dict(row) for row in db.execute("""
        SELECT a.id, a.product_id, a.product_version, a.percent, a.reason, a.ruleset, a.recorded_by, a.recorded_at,
               a.effective_at, d.outcome, d.reason AS decision_reason, d.recorded_by AS decided_by, d.recorded_at AS decided_at
        FROM premium_adjustments a LEFT JOIN premium_adjustment_decisions d ON d.adjustment_id = a.id
        WHERE ? IS NULL OR a.id = ? ORDER BY a.id DESC
    """, (adjustment_id, adjustment_id))]
    for row in rows:
        # Beträge in Cent summieren, damit keine Gleitkommafehler entstehen.
        totals = db.execute("""
            SELECT COUNT(*) AS policies, SUM(CAST(ROUND(previous_premium * 100) AS INTEGER)) AS previous,
                   SUM(CAST(ROUND(premium * 100) AS INTEGER)) AS adjusted, MIN(currency) AS currency,
                   SUM(CAST(ROUND(premium * 100) AS INTEGER) > CAST(ROUND(previous_premium * 100) AS INTEGER)) AS increases
            FROM premium_adjustment_items WHERE adjustment_id = ?
        """, (row["id"],)).fetchone()
        results = dict(db.execute(
            "SELECT outcome, COUNT(*) FROM change_reviews WHERE adjustment_id = ? GROUP BY outcome", (row["id"],)).fetchall())
        cents = lambda value: f"{'-' if value < 0 else ''}{abs(value) // 100}.{abs(value) % 100:02d}"
        row["approvals"] = approvals(db, row["id"])
        row.update(policies=totals["policies"], increases=totals["increases"], currency=totals["currency"],
                   previous_total=cents(totals["previous"]), total=cents(totals["adjusted"]),
                   difference=cents(totals["adjusted"] - totals["previous"]),
                   adjusted=results.get("adjusted", 0), skipped=results.get("skipped", 0))
    return rows


def items(db, adjustment_id, limit):
    return [dict(row) for row in db.execute("""
        SELECT i.policy_id, COALESCE(r.effective_at, i.effective_at) AS effective_at,
               COALESCE(r.previous_premium, i.previous_premium) AS previous_premium, COALESCE(r.premium, i.premium) AS premium,
               i.currency, r.outcome, r.decision_reason, r.terminable_until
        FROM premium_adjustment_items i
        LEFT JOIN change_reviews r ON r.adjustment_id = i.adjustment_id AND r.policy_id = i.policy_id
        WHERE i.adjustment_id = ? ORDER BY i.effective_at, i.policy_id LIMIT ?
    """, (adjustment_id, limit))]
