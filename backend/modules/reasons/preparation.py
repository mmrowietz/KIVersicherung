"""Aufbereitung eines Falls nach festen Regeln: Tatsachen, Fristen, offene Punkte und passende Begründungen.

Sie entsteht aus dem aktuellen Stand und trägt eine Prüfsumme. Wer entscheidet, nennt die Prüfsumme der gesehenen Aufbereitung. Ein Vorschlag ist
nie vorausgewählt und nennt, warum er in Betracht kommt. Texte des Kunden stehen hier nicht, nur ihre Anzahl und ihr Tag.
"""
import hashlib
import json
from decimal import Decimal

from . import templates
from ...database.clock import business_day

RULESET = "case-preparation-demo-v1"
MAX_SUGGESTIONS = 3  # je Teilschaden, Abschlag oder Vorgang
SMALL_AMOUNT = Decimal("20")  # Darunter kommt in Betracht, einen Kündigungsvorschlag abzulehnen

# Kennung, Bedingung und Grund. Die Reihenfolge bestimmt den Rang.
_DECISION = (
    ("claim-proven", lambda c: c["payable"] and not c["over_limit"] and c["files"], "Die Leistung ist zugeordnet, und es liegen Dateien vor."),
    ("claim-covered", lambda c: c["payable"] and not c["over_limit"] and c["estimated"] and not c["files"], "Die Leistung ist zugeordnet. Die Höhe beruht nur auf Angaben."),
    ("claim-limit", lambda c: c["payable"] and c["over_limit"], "Der geforderte Betrag liegt über der Leistungsgrenze."),
    ("claim-no-cover", lambda c: c["uninsured"] == "contract", "Die Deckungsprüfung hat für den Schadentag keinen Schutz ergeben."),
    ("claim-exclusion", lambda c: c["uninsured"] == "person", "Eine Person hat jede Leistung verneint. Das kann an einem Ausschluss liegen."),
    ("claim-no-benefit", lambda c: c["uninsured"] == "person", "Eine Person hat jede Leistung verneint."),
    ("claim-duplicate", lambda c: c["others"], "Zum selben Schadentag gibt es eine weitere Meldung zu diesem Vertrag."),
    ("claim-deductible", lambda c: c["payable"] and c["deductible"], "Zu dieser Leistung ist eine Selbstbeteiligung vereinbart."),
    ("claim-part-proven", lambda c: c["payable"] and not c["files"], "Es liegt keine Datei zum Schaden vor."),
)
_ADVANCE = (
    ("advance-proven", lambda c: c["files"] and c["assigned"], "Es liegen Dateien vor, die einen Mindestbetrag belegen können."),
    ("advance-estimated", lambda c: c["estimated"] and c["assigned"], "Der Kunde hat einen Betrag genannt."),
    ("advance-cover-open", lambda c: c["unassigned"], "Bei mindestens einem Teilschaden ist die Leistung noch offen."),
    ("advance-unknown-amount", lambda c: not c["files"] and not c["estimated"], "Es gibt weder eine Datei noch einen genannten Betrag."),
)
_TERMINATION = (
    ("default-unpaid", lambda c: "payment_default" in c["allowed"], "Das Mahnverfahren zu einem Folgebeitrag ist abgeschlossen."),
    ("rescission-unpaid", lambda c: "first_premium_rescission" in c["allowed"], "Das Mahnverfahren zum Erstbeitrag ist abgeschlossen."),
    ("keep-open-concern", lambda c: c["proposed"] and c["concern"], "Eine Nachricht des Kunden wartet auf Antwort."),
    ("keep-small-amount", lambda c: c["proposed"] and c["open"] is not None and c["open"] < SMALL_AMOUNT, f"Offen sind weniger als {SMALL_AMOUNT} EUR."),
    ("ordinary-no-renewal", lambda c: c["renewal"] and "insurer_ordinary" in c["allowed"], "Eine Regel hat einen Grund gegen die Verlängerung gefunden."),
    ("keep-renewal", lambda c: c["renewal"], "Die Regel gibt nur einen Hinweis. Der Vertrag darf sich trotzdem verlängern."),
    ("keep-payment-promised", lambda c: c["proposed"], "Hat der Kunde eine Zahlung zugesagt, kommt eine Ablehnung in Betracht."),
)


def _fact(label, value):
    return {"label": label, "value": str(value)}


def _facts(*pairs):
    return [_fact(label, value) for label, value in pairs if value not in (None, "")]


def _money(amount, currency):
    return f"{amount} {currency}" if amount is not None else None


def _received(entries, one, many):
    """Anzahl und letzter Tag, ohne Inhalt."""
    if not entries:
        return "keine"
    last = max(business_day(entry["recorded_at"]) for entry in entries)
    return f"{len(entries)} {one if len(entries) == 1 else many}, zuletzt am {last}"


def _suggest(rules, context, reasons, values, choices):
    known = {item["code"]: item for item in reasons}
    found = [(known[code], why) for code, holds, why in rules if code in known and holds(context)
             and templates.available(known[code]["text"], values, choices)]
    return [{"code": item["code"], "version": item["version"], "event_code": item["event_code"], "outcome": item["outcome"], "title": item["title"], "why": why,
             "favour": templates.outcomes(item["event_code"])[item["outcome"]][1]} for item, why in found[:MAX_SUGGESTIONS]]


def _target(key, label, event_codes, facts, questions, rules, context, reasons, values, choices):
    return {"key": key, "label": label, "events": list(event_codes), "facts": facts, "questions": questions, "values": values, "choices": choices,
            "suggestions": _suggest(rules, context, [item for item in reasons if item["event_code"] in event_codes], values, choices)}


def _complete(case, reasons):
    """Prüfsumme und Katalog. Der Katalog zählt nur über die Vorschläge zur Prüfsumme, eine gewählte Fassung wird einzeln geprüft."""
    content = json.dumps(case, ensure_ascii=False, sort_keys=True)
    return dict(case, fingerprint=hashlib.sha256(content.encode()).hexdigest(), reasons=[
        {key: item[key] for key in ("id", "code", "version", "event_code", "outcome", "title", "text", "condition", "provisions", "fields")} for item in reasons])


def _item(item, files, others, exclusions, reasons):
    finding, currency, estimated = item["finding"], item["currency"], item["estimated_amount"]
    insured = item["outcome"] == "insured"
    leading = next((entry["title"] for entry in finding["coverages"] if entry["leading"]), None) if insured else None
    assigned = insured and finding["outcome"] != "review"
    limit, own = _money(item["coverage_limit"], currency), item["deductible"] and _money(item["deductible"], currency)
    over = insured and item["coverage_limit"] is not None and estimated is not None and Decimal(estimated) > Decimal(item["coverage_limit"])
    decision, talk = item["decision"], item["dialogue"]
    facts = _facts(
        ("Schutz am Schadentag", "Ja" if insured else item["decision_reason"]), ("Führende Leistung", leading),
        ("Zuordnung", {"assigned": "steht fest", "review": "ist zu bestätigen", "not_covered": "keine Leistung"}[finding["outcome"]]),
        ("Leistungsgrenze", limit), ("Selbstbeteiligung", own), ("Betrag nach Angaben des Kunden", _money(estimated, currency) or "nicht genannt"),
        ("Schadendialog", {"open": "begonnen", "completed": "abgeschlossen"}.get(talk["status"], "nicht geführt") if talk["available"] or talk["entries"] else None),
        ("Geltende Entscheidung", decision and " ".join(filter(None, (decision["label"], _money(decision["amount"], currency))))),
        ("Gewährter Abschlag", item["advance"] and _money(item["advance"]["amount"], currency)),
        ("Bereits gezahlt", _money(item["paid"], currency) if Decimal(item["paid"]) else None))
    questions = [text for text, holds in (
        ("Der Vertragsstand hat sich seit der Zuordnung geändert. Bitte zuerst die Zuordnung neu speichern.", item["changed"]),
        ("Welche Leistung gilt, ist offen. Bitte zuerst bestätigen oder verneinen.", insured and finding["outcome"] == "review"),
        ("Zur Höhe gibt es weder einen Betrag noch eine Datei.", insured and estimated is None and not files)) if holds]
    context = {"payable": assigned and not item["changed"], "over_limit": over, "estimated": estimated is not None, "files": files, "deductible": own, "others": others,
               "uninsured": None if insured else "person" if finding["basis"] == "person" else "contract"}
    values = {"coverage": leading, "cover_reason": None if insured else item["decision_reason"], "limit": limit if insured else None,
              "deductible": own if insured else None}
    return _target(str(item["position"]), f"Nr. {item['position']}, {item['damage_label']}", ("claim_decision",), facts, questions, _DECISION, context, reasons,
                   values, {"exclusion": exclusions, "other_claim": {number: number for number in others}})


def of_claim(claim, others, exclusions, reasons):
    """``claim`` ist die interne Sicht auf den Schaden, ``others`` nennt Nummern anderer Meldungen zum selben Tag, ``exclusions`` die Ausschlüsse des Tarifs."""
    files, items = claim["attachments"], claim["items"]
    targets = [_item(item, bool(files), others, exclusions, reasons) for item in items]
    open_items = [item for item in items if item["outcome"] == "insured" and item["decision"] is None]
    if claim["advance"]["request"]:
        context = {"files": bool(files), "estimated": any(item["estimated_amount"] for item in open_items),
                   "assigned": any(item["finding"]["outcome"] != "review" for item in open_items),
                   "unassigned": any(item["finding"]["outcome"] == "review" for item in open_items)}
        targets.append(_target("advance", "Verlangter Abschlag", ("claim_advance_decision",), _facts(
            ("Verlangt am", business_day(claim["advance"]["request"]["recorded_at"])), ("Offene Teilschäden", ", ".join(f"Nr. {item['position']}" for item in open_items))),
            [], _ADVANCE, context, reasons, {}, {}))
    return _complete({
        "ruleset": RULESET, "claim_id": claim["id"], "policy_id": claim["policy_id"],
        "facts": _facts(("Schadentag", claim["occurred_on"]), ("Gemeldet am", business_day(claim["recorded_at"])),
                        ("Tarif am Schadentag", items[0]["product_version"] if items else None),
                        ("Angaben des Kunden", _received(claim["statements"], "Text", "Texte")), ("Dateien", _received(files, "Datei", "Dateien")),
                        ("Interne Notizen", _received(claim["notes"], "Notiz", "Notizen")),
                        ("Weitere Meldungen zum selben Tag", ", ".join(others)), ("Klage gegen den Kunden", "Ja" if claim["in_defence"] else None)),
        "deadlines": [{"label": "Der Kunde kann einen Abschlag verlangen (§ 14 Abs. 2 VVG)", "day": claim["advance"]["from"]}] if claim["advance"]["from"] else [],
        "questions": [text for text, holds in (("Seit der letzten Prüfung gibt es neue Angaben.", claim["new_information"]),
                                               (claim["first_premium_note"], claim["first_premium_note"])) if holds],
        "targets": targets}, reasons)


def of_termination(policy_id, stand, reasons):
    """``stand`` enthält, was der Vertragsbestand zur Beendigung sagt, siehe ``case_store``."""
    open_premium, notice = stand["open_premium"], stand["last_notice"]
    allowed = [event for event in stand["events"] if event["allowed"]]
    renewal, receipt = stand["renewal"], stand["receipt"]
    codes = [event["code"] for event in stand["events"]] + (["termination_proposal_rejection"] if stand["proposed"] or renewal else [])
    context = {"allowed": {event["code"] for event in allowed}, "proposed": stand["proposed"], "renewal": renewal, "concern": stand["concern"],
               "open": open_premium and Decimal(open_premium["amount"])}
    values = {"open_premium": open_premium and _money(open_premium["amount"], open_premium["currency"]), "renewal_finding": renewal and renewal["reason"]}
    facts = _facts(
        ("Vertragsbeginn", stand["start"]), ("Vereinbartes Ende", stand["agreed_end"] or "unbefristet"),
        ("Gegen die Verlängerung spricht", renewal and renewal["reason"]),
        ("Überfällig", _money(stand["overdue"], stand["currency"])), ("Davon aus abgeschlossenem Mahnverfahren", values["open_premium"]),
        ("Letzte Mahnung", notice and f"Stufe {notice['stage']} vom {notice['effective_at']}, Frist bis {notice['deadline']}"),
        ("Zugang der letzten Mahnung", notice and (f"am {receipt['received_on']} nachgewiesen, {receipt['source_label']}" if receipt else "nicht nachgewiesen")),
        ("Mahnsperre", "Ja" if stand["hold"] else "Nein"), ("Gemeldete Schäden", f"{stand['claims']}, davon offen: {stand['open_claims']}"),
        ("Zulässig nach den Regeln", ", ".join(event["label"] for event in allowed) or "keine Beendigung"))
    questions = [text for text, holds in (
        ("Eine Nachricht des Kunden wartet auf Antwort.", stand["concern"]), ("Zum Vertrag ist ein Einspruch offen.", stand["dispute"]),
        ("Zum Vertrag ist ein Schaden offen.", stand["open_claims"]),
        ("Passt ein anderer Tarif? Beruht der Grund auf dem Alter, muss er statistisch belegt sein (§ 20 AGG).", renewal)) if holds]
    target = _target("contract", "Vertrag", codes, [], [], _TERMINATION, context, reasons, values, {})
    return _complete({"ruleset": RULESET, "claim_id": None, "policy_id": policy_id, "facts": facts, "questions": questions, "targets": [target],
                      "deadlines": [{"label": "Letzter Tag für eine Kündigung zum Vertragsende (§ 11 VVG), danach verlängert sich der Vertrag", "day": renewal["decide_until"]}] if renewal else []}, reasons)
