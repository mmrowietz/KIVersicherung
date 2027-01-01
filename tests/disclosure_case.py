"""Ausgangslage für Tests zu falschen Angaben und Gefahrerhöhung: laufender Vertrag, auf Wunsch mit gesondertem Hinweis nach § 19 Abs. 5 VVG."""
from contextlib import closing

from holder_case import HolderCase, RISK
from backend.database import applications as store
from backend.database import disclosure_store
from backend.modules.disclosure import rules


def record_notice(application_id, ruleset=rules.NOTICE_RULESETS[0]):
    with closing(store.open_store()) as db, db:
        now, key = store.clock.utc_now(), "info-" + application_id
        day = store.clock.business_day(now)
        db.execute("""INSERT INTO application_information (id, product_id, product_version, start_at, payment_frequency, premium, currency, early_start, withdrawal_until,
            content, sha256, ruleset, recorded_at, effective_at) VALUES (?, 'p', 'v', ?, 'yearly', '1', 'EUR', 0, ?, 'Text', 'x', ?, ?, ?)""", (key, day, day, ruleset, now, day))
        db.execute("INSERT INTO application_consents (application_id, information_id, early_start, ruleset, recorded_at, effective_at) VALUES (?, ?, 0, ?, ?, ?)",
                   (application_id, key, ruleset, now, day))


class DisclosureCase(HolderCase):
    begins_in = -100
    risk = dict(RISK, birth_date="1991-05-05")
    notice = True

    def setUp(self):
        super().setUp()
        if self.notice:
            record_notice(self.app)

    def open(self, day=100, *, actual=None, kind=rules.STATEMENT, known=None, **more):
        data = {"kind": kind, "cause": None, "actual": actual or {"family": "Couple"}, "occurred_on": None, "known_on": known or self.day(day),
                "evidence": "Schreiben des Kunden", "deception": None, **more}
        with self.at(self.day(day)):
            return disclosure_store.open_case(self.pid, data, "tester")

    def increase(self, day=100, cause="external", since=50, **more):
        return self.open(day, kind=rules.INCREASE, cause=cause, occurred_on=self.day(since), actual=more.pop("actual", {"family": "Couple", "children": 2}), **more)

    def answer(self, case, day=101, position="disputed", content="Ich habe mich vertan.", **more):
        with self.at(self.day(day)):
            return disclosure_store.answer(case["id"], position, content, "ada", **more)

    def decide(self, case, fault, measure, day=102, reason="Die Angabe war leicht zu prüfen."):
        with self.at(self.day(day)):
            return disclosure_store.decide(case["id"], fault, measure, reason, "tester")

    def sign(self, case, day=102):
        with self.at(self.day(day)):
            letter = disclosure_store.details(case["id"])["letter"]
            return letter, disclosure_store.sign(case["id"], letter["sha256"], "tester")

    def policy(self, day):
        """Vertragsstand an ``day``, wie er nach allen Buchungen dieses Tests bekannt ist."""
        with self.at(self.day(1000)):
            return store.policy_at(self.pid, self.day(day))

    def documents(self, kind=None):
        return [row for row in self.rows("SELECT * FROM documents ORDER BY rowid") if kind in (None, row["kind"])]
