"""Aufsicht über automatische Abläufe: anhalten, fortsetzen, Regeln freigeben, Zuständige festlegen und Stichproben prüfen."""
import json
from contextlib import closing
from datetime import date, timedelta

from . import clock
from .paths import contracts_path
from .store import encode, open_store
from ..auth import service as auth
from ..modules.billing.payments import text_input
from ..modules.claims import small_claim_cases
from ..modules.oversight import figures, journal, sampling
from ..modules.oversight.register import PROCESSES, SMALL_CLAIMS

REPORT_MONTHS = 12
MEASURED_DAYS = 90
# Nachweis, ohne den die Geschäftsleitung einen Ablauf nicht freigeben kann
EVIDENCE = {SMALL_CLAIMS: small_claim_cases.evidence}


class UnknownProcess(LookupError):
    pass


class NotResponsible(Exception):
    """Weder Geschäftsleitung noch für den Ablauf zuständig."""


def standing(code, ruleset, path=None):
    """Stand für Abläufe, die nicht am Vertragsbestand arbeiten. Ohne Bestand ist nichts angehalten, und keiner wird dafür angelegt."""
    if path is None and not contracts_path().is_file():
        return "running"
    with closing(open_store(path)) as db:
        return journal.standing(db, code, ruleset)


def may_run(code, ruleset, path=None):
    return standing(code, ruleset, path) == "running"


def _process(code):
    if code not in PROCESSES:
        raise UnknownProcess("Dieser Ablauf steht nicht im Verzeichnis.")
    return PROCESSES[code]


def _write(action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def _check_responsible(db, code, actor, leads):
    owner = journal.last_owner(db, code)
    if not leads and not (owner and actor in (owner["owner"], owner["deputy"])):
        raise NotResponsible("Das dürfen nur die verantwortliche Person, ihre Vertretung und die Geschäftsleitung.")


def assign_owner(code, owner, deputy, actor, path=None):
    """Legt die verantwortliche Person und ihre Vertretung fest. Die Rolle prüft die Schnittstelle."""
    _process(code)
    if owner == deputy:
        raise ValueError("Verantwortung und Vertretung brauchen zwei verschiedene Personen.")
    if not {owner, deputy} <= set(auth.staff_names()):
        raise ValueError("Bitte zwei aktive Konten der internen Steuerung wählen.")

    def action(db, recorded):
        former = journal.last_owner(db, code)
        if former and (former["owner"], former["deputy"]) == (owner, deputy):
            raise ValueError("Diese Personen sind bereits eingetragen.")
        journal.insert(db, "automation_owners", {"process": code, "owner": owner, "deputy": deputy, **journal.entry(actor, recorded)})
        return {"process": code, "owner": owner, "deputy": deputy}
    return _write(action, path)


def switch(code, state, reason, actor, leads, rulesets, path=None):
    """Hält einen Ablauf an oder setzt ihn fort. Eine laufende Transaktion endet vorher, danach entscheidet er nichts mehr."""
    _process(code)
    reason = text_input(reason, "Eine Begründung", required=True)

    def action(db, recorded):
        _check_responsible(db, code, actor, leads)
        current = journal.standing(db, code, rulesets[code])
        if state == "paused" and current != "running":
            raise ValueError("Der Ablauf läuft gerade nicht.")
        if state == "running" and current != "paused":
            raise ValueError("Der Ablauf ist nicht angehalten.")
        journal.insert(db, "automation_switches", {"process": code, "state": state, "reason": reason, **journal.entry(actor, recorded)})
        return {"process": code, "state": journal.standing(db, code, rulesets[code])}
    return _write(action, path)


def release_rules(code, ruleset, test, impact, actor, leads, rulesets, released_opinions, path=None):
    """Gibt die geltende Regelversion nach einem dokumentierten Test frei. ``ruleset`` ist die Version, die der Person vorlag."""
    process = _process(code)
    test = text_input(test, "Eine Beschreibung des Tests", required=True)
    impact = text_input(impact, "Eine Folgenabschätzung", required=process.decides)
    if ruleset != rulesets[code]:
        raise ValueError("Die Regelversion hat sich geändert. Bitte die Seite neu laden.")

    def action(db, recorded):
        _check_responsible(db, code, actor, leads)
        if journal.standing(db, code, ruleset) != "unreleased":
            raise ValueError("Für diesen Ablauf steht keine Freigabe aus.")
        if journal.last_release(db, code) is None and (missing := [item for item in process.opinions if item not in released_opinions]):
            raise ValueError(f"Ein neuer Ablauf startet erst, wenn die Rolle legal diese Gutachten freigegeben hat: {', '.join(missing)}.")
        if code in EVIDENCE and (blocked := EVIDENCE[code](db, ruleset)["blocked"]):
            raise ValueError(f"Diese Regelversion kann nicht freigegeben werden. {blocked}")
        journal.insert(db, "automation_releases", {"process": code, "ruleset": ruleset, "origin": "person", "test": test, "impact": impact or None,
                                                   **journal.entry(actor, recorded)})
        return {"process": code, "state": "running"}
    return _write(action, path)


def review_sample(sample_id, outcome, note, actor, path=None):
    if outcome not in sampling.OUTCOMES:
        raise ValueError("Bitte „Richtig entschieden“ oder „Abweichung“ wählen.")
    note = text_input(note, "Eine Beschreibung der Abweichung", required=outcome == "deviation")

    def action(db, recorded):
        if not db.execute("SELECT 1 FROM automation_samples WHERE id = ?", (sample_id,)).fetchone():
            raise UnknownProcess("Stichprobe nicht gefunden.")
        if db.execute("SELECT 1 FROM automation_sample_results WHERE sample_id = ?", (sample_id,)).fetchone():
            raise ValueError("Diese Stichprobe ist bereits geprüft.")
        journal.insert(db, "automation_sample_results", {"sample_id": sample_id, "outcome": outcome, "note": note or None, **journal.entry(actor, recorded)})
        return {"id": sample_id, "outcome": outcome}
    return _write(action, path)


def supervise(today=None, path=None):
    """Zieht Stichproben und erstellt am ersten Lauf eines Monats den Bericht über den Vormonat. Liefert geprüfte, neue und gescheiterte Einträge."""
    def action(db, recorded):
        day = today or clock.business_day(recorded)
        seen, drawn = sampling.draw(db, day, recorded)
        first = date.fromisoformat(day).replace(day=1)
        start = (first - timedelta(days=1)).replace(day=1)
        period = start.isoformat()[:7]
        if db.execute("SELECT 1 FROM automation_reports WHERE period = ?", (period,)).fetchone():
            return seen, drawn, 0
        span = (clock.day_start(str(start)), clock.day_start(str(first)))
        content = {"processes": figures.measure(db, *span), "deviations": figures.deviations(db, *span),
                   "without_owner": [code for code in PROCESSES if journal.last_owner(db, code) is None]}
        journal.insert(db, "automation_reports", {"period": period, "ruleset": figures.RULESET, "content": encode(content), "recorded_at": recorded, "effective_at": day})
        return seen, drawn + 1, 0
    return _write(action, path)


def overview(rulesets, path=None):
    """Verzeichnis mit Stand, Zuständigen und Kennzahlen, dazu Stichproben und Berichte."""
    staff = auth.staff_names()
    with closing(open_store(path)) as db:
        today = clock.today()
        span = (clock.day_start(str(date.fromisoformat(today) - timedelta(days=MEASURED_DAYS))), clock.utc_now())
        measured, processes = figures.measure(db, *span), []
        for code, process in PROCESSES.items():
            state, owner, last, release = (journal.standing(db, code, rulesets[code]), journal.last_owner(db, code), journal.last_switch(db, code),
                                           journal.last_release(db, code))
            processes.append({
                "code": code, "title": process.title, "purpose": process.purpose, "held": process.held, "page": process.page, "decides": process.decides,
                "provisions": process.provisions, "opinions": list(process.opinions), "ruleset": rulesets[code], "state": state, "state_label": journal.STATES[state],
                "owner": owner and {key: {"name": owner[key], "active": owner[key] in staff} for key in ("owner", "deputy")},
                "switch": last and {key: last[key] for key in ("state", "reason", "recorded_by", "recorded_at")},
                "release": release and {key: release[key] for key in ("ruleset", "origin", "test", "impact", "recorded_by", "recorded_at")},
                "evidence": EVIDENCE[code](db, rulesets[code]) if code in EVIDENCE else None, "figures": measured[code]})
        reports = [{"period": row["period"], "ruleset": row["ruleset"], "recorded_at": row["recorded_at"], **json.loads(row["content"])}
                   for row in db.execute("SELECT * FROM automation_reports ORDER BY period DESC LIMIT ?", (REPORT_MONTHS,))]
        return {"processes": processes, "samples": sampling.listed(db), "deviations": figures.deviations(db, *span), "reports": reports,
                "days": MEASURED_DAYS, "sample_rules": {"version": sampling.RULES.version, "percent": sampling.RULES.percent}, "staff": staff}
