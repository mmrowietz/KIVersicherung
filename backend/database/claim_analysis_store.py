"""Transaktionen der Schadenauswertung. Während das Modell antwortet, ist keine offen."""
from contextlib import closing

from . import claim_store, clock
from .store import open_store
from ..modules.claims import analysis, analysis_journal, dialogue, repository
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.policies import tariffs


def _input(db, claim):
    """Heutige Eingabe des Schadens und der Grund, aus dem er nicht ausgewertet wird."""
    version = tariffs.at(db, claim["policy_id"], claim["occurred_on"])
    if reason := analysis.obstacle(claim, version):
        return version, None, reason
    return version, analysis.build(claim, version, identity.version_at(db, claim["customer_id"]) or {}), ""


def start(claim_id, invented, actor, models, path=None):
    """Merkt eine Auswertung vor. Dieselbe Eingabe wird mit denselben Regeln und Modellen nur einmal ausgewertet."""
    if invented is not True:
        raise ValueError("Ausgewertet werden nur erfundene Schäden. Bitte bestätigen, dass die Angaben erfunden sind.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim = claim_store.claim_file(db, claim_id)
        measures.require_unrestricted(db, claim["customer_id"])
        _require_reviewer(claim, actor)
        _, data, reason = _input(db, claim)
        if reason:
            raise ValueError(reason)
        same = [run for run in analysis_journal.runs(db, claim_id) if (run["input_sha256"], run["ruleset"]) == (analysis.checksum(data), analysis.RULESET)]
        if any(run["outcome"] is None for run in same):
            raise ValueError("Diese Auswertung läuft schon.")
        same = [run for run in same if (run["extraction_model"], run["coverage_model"]) == tuple(models)]
        if any(run["outcome"] == "completed" for run in same):
            raise ValueError("Diese Angaben sind mit diesen Modellen schon ausgewertet.")
        if len(same) >= analysis.MAX_RUNS:
            raise ValueError(f"Nach {analysis.MAX_RUNS} Läufen ohne vollständiges Ergebnis bitte selbst prüfen.")
        return analysis_journal.add_run(db, claim_id, data, actor, clock.utc_now())


def _require_reviewer(claim, actor):
    if claim["reviewer"] != actor:
        raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")


def next_run(path=None):
    """Ältester wartender Lauf mit seiner Eingabe. ``problem`` nennt, warum er nicht mehr ausgewertet werden darf."""
    with closing(open_store(path)) as db:
        run = next(iter(analysis_journal.waiting(db)), None)
        if run is None:
            return None
        data, problem = analysis_journal.content(run), ""
        try:
            measures.require_unrestricted(db, repository.get(db, run["claim_id"])["customer_id"])
        except ValueError as error:
            problem = str(error)
        return {"id": run["id"], "input": data, "problem": problem or ("" if data else "Die Angaben wurden gelöscht.")}


def finish(run_id, outcome, models, milliseconds, detail="", findings=None, path=None):
    """Speichert das Ergebnis eines Laufs, je Lauf genau eines. Liefert, ob es neu ist."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if analysis_journal.finished(db, run_id):
            return False
        row = db.execute("SELECT * FROM claim_analysis_runs WHERE id = ?", (run_id,)).fetchone()
        data = analysis_journal.content(row)
        if data is None and outcome != "failed":  # Während der Antwort gelöscht: Kein Text des Kunden kehrt zurück.
            outcome, detail, findings = "failed", "Die Angaben wurden gelöscht.", None
        analysis_journal.add_result(db, run_id, outcome, models, milliseconds, detail, findings or {}, data and data["product_version"], "system", clock.utc_now())
        return True


def review(claim_id, finding_id, outcome, value, reason, actor, path=None):
    """Eine Person übernimmt, berichtigt oder verwirft einen Vorschlag des neuesten Laufs. Am Schaden ändert das nichts."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim = repository.get(db, claim_id)
        measures.require_unrestricted(db, claim["customer_id"])
        _require_reviewer(claim, actor)
        run = next((item for item in analysis_journal.runs(db, claim_id) if item["outcome"]), None)
        finding = run and next((item for item in analysis_journal.findings(db, run["id"]) if type(finding_id) is int and item["id"] == finding_id), None)
        if not finding or finding["value"] == analysis.NOT_STATED and outcome != "corrected":
            raise ValueError("Diesen Vorschlag gibt es nicht. Bitte den Schaden neu öffnen.")
        value, reason = analysis.check_review(finding, outcome, value, reason)
        if finding["review"] and (finding["review"]["outcome"], finding["review"]["value"], finding["review"]["reason"]) == (outcome, value, reason):
            raise ValueError("Diese Prüfung ist bereits gespeichert.")
        analysis_journal.add_review(db, finding_id, outcome, value, reason, actor, clock.utc_now())


def _shown(finding, sources, terms):
    """Vorschlag mit Beschriftungen und Textstellen aus der gespeicherten Eingabe."""
    code, value, source = finding["code"], finding["value"], sources.get(finding["source"])
    feature = analysis.FEATURES.get(code)
    choices = analysis.OPINIONS if feature is None else {**dict(feature.values), analysis.NOT_STATED: "Nicht angegeben"}
    review = finding["review"] and dict(finding["review"], label=analysis.REVIEWS[finding["review"]["outcome"]],
                                        value_label=finding["review"]["value"] and analysis.value_label(code, finding["review"]["value"]))
    cut = lambda text: text[finding["start"]:finding["start"] + finding["length"]]
    return {"id": finding["id"], "code": code, "label": feature.label if feature else "Deckung", "value": value, "value_label": analysis.value_label(code, value),
            "stated": value != analysis.NOT_STATED, "confidence": analysis.CONFIDENCE[finding["confidence"]], "source": finding["source"], "quote": source and cut(source["text"]),
            "explanation": finding["explanation"], "open_questions": finding["open_questions"], "review": review,
            "choices": [{"code": key, "label": label} for key, label in choices.items() if key != value],
            "terms": [{"id": term["term_id"], "coverage": terms[term["term_id"]]["coverage"], "kind": terms[term["term_id"]]["kind"], "effect": analysis.EFFECTS[term["effect"]],
                       "quote": terms[term["term_id"]]["text"][term["start"]:term["start"] + term["length"]], "reasoning": term["reasoning"]} for term in finding["terms"]]}


def view(claim_id, actor, path=None):
    """Interne Ansicht: Sperrgrund, neuester Lauf und Aufbereitung je Teilschaden."""
    with closing(open_store(path)) as db:
        claim = claim_store.claim_file(db, claim_id)
        version, data, reason = _input(db, claim)
        found = analysis_journal.runs(db, claim_id)
        result = {"obstacle": reason, "may_act": claim["reviewer"] == actor, "waiting": any(run["outcome"] is None for run in found), "count": len(found), "run": None}
        run = next((item for item in found if item["outcome"]), None)
        stored = run and analysis_journal.content(run)
        if not run:
            return result
        shown = {name: run[name] for name in ("id", "outcome", "detail", "extraction_model", "coverage_model", "ruleset", "recorded_at", "recorded_by", "finished_at")}
        result["run"] = shown | {"outcome_label": analysis.OUTCOMES[run["outcome"]], "erased": stored is None, "outdated": data is None or analysis.checksum(data) != run["input_sha256"], "items": []}
        if stored is None:
            return result
        sources, terms = {item["code"]: item for item in stored["sources"]}, {item["id"]: item for item in stored["terms"]}
        proposals = analysis_journal.findings(db, run["id"])
        for item in claim["items"]:
            mine = [finding for finding in proposals if finding["item_id"] == item["id"]]
            if mine:
                shown = [_shown(finding, sources, terms) for finding in mine]
                result["run"]["items"].append({"position": item["position"], "damage_label": item["damage_label"], "features": [entry for entry in shown if entry["code"] != analysis.OPINION],
                                               "opinion": next((entry for entry in shown if entry["code"] == analysis.OPINION), None),
                                               "summary": analysis.prepare(version, mine, item, dialogue.current(item["dialogue"]["entries"]))})
        return result
