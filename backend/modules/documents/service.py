"""Unveränderliche Textdokumente zu Policen und Rechnungen."""
import hashlib
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from . import defences, deliveries, pre_contract, recoveries, remedies
from .deliveries import INFORMATIVE_KINDS  # noqa: F401  Gehört zu den Dokumentarten, die Versandregel braucht es auch.
from ...database.clock import BUSINESS_ZONE, business_day

# Alle übrigen Arten brauchen einen gesicherten Zugang, weil Rechte oder Fristen an ihnen hängen können. Neue Arten zählen dazu.
INTERNAL_KINDS = ("death",)  # Schreiben an Dritte, im Kundenportal nicht sichtbar

NOTICE = "Fiktives Demodokument ohne Rechtswirkung."


def _store(db, policy_id, kind, title, customer, lines, recorded, invoice_id=None, claim_id=None):
    """``customer`` ist der Empfänger mit ``id`` und Anschrift. Nur er sieht das Dokument im Portal."""
    content = "\n".join([title, "", *_name_and_address(customer), "", *lines, "", NOTICE]) + "\n"
    document_id = str(uuid4())
    db.execute("""
        INSERT INTO documents (id, policy_id, customer_id, invoice_id, claim_id, kind, title, content, sha256, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (document_id, policy_id, customer["id"], invoice_id, claim_id, kind, title, content,
          hashlib.sha256(content.encode()).hexdigest(), recorded, business_day(recorded)))
    deliveries.order(db, document_id, recorded)
    return document_id


def _name_and_address(customer):
    return [f"{customer['first_name']} {customer['last_name']}",
            f"{customer['street']} {customer['house_number']}",
            f"{customer['postal_code']} {customer['city']}"]


def _benefits(quote):
    return ["", "Leistungen:", *pre_contract.benefits(quote)]


def _term(end, renews):
    lines = [f"Ende: {end or 'offen'}"]
    if end and renews:
        lines.append("Der Vertrag verlängert sich danach jeweils, sofern er nicht gekündigt wird. "
                     "Den Beitrag berechnen wir dann neu. Wollen wir den Vertrag nicht verlängern, kündigen wir rechtzeitig.")
    return lines


REISSUED = "Nachträglich erstellt: "  # Steht vor dem Titel eines Dokuments, das erst später entstand.


def create_policy_document(db, policy, quote, customer, recorded, product, frequency, early_agreed, *, reissued=False):
    """Versicherungsschein mit Bedingungen, Vertragsinformationen und Belehrung. Ihr Zugang setzt die Widerrufsfrist in Gang."""
    return _store(db, policy["policy_id"], "policy", (REISSUED if reissued else "") + "Versicherungsschein " + policy["policy_id"], customer, [
        f"Produkt: {quote['product']} · Tarif {quote['version']}",
        f"Beginn: {policy['effective_at']}",
        *_term(policy.get("effective_until"), policy.get("renewal_ruleset")),
        f"Jahresbeitrag: {quote['premium']} {quote['currency']} einschließlich Versicherungsteuer",
        *_benefits(quote),
        "", "Widerrufsbelehrung:", *pre_contract.instruction(product.termination_terms.application_withdrawal_days, early_agreed),
        "", "Unterlagen zum Vertrag:", *pre_contract.terms(product, quote, policy["effective_at"], policy.get("effective_until"), frequency),
    ], recorded)


FREQUENCY_LABELS = pre_contract.LABELS

CHANGE_LABELS = (("family", "Familienstand"), ("children", "Kinder"), ("street", "Straße"),
                 ("house_number", "Hausnummer"), ("postal_code", "Postleitzahl"), ("city", "Ort"),
                 ("birth_date", "Geburtsdatum"), ("tariff_version", "Tarif"))


def create_endorsement(db, policy_id, change, premium, currency, repriced, customer, recorded, *, updated=False,
                       benefits=None):
    """Nachtrag zum Versicherungsschein. ``benefits`` ist die Berechnung eines neuen Tarifs mit seinen Leistungen."""
    title = ("Aktualisierter Nachtrag " if updated else "Nachtrag ") + "zum Versicherungsschein " + policy_id
    changed = [f"- {label}: {'Paar' if change[field] == 'Couple' else change[field]}"
               for field, label in CHANGE_LABELS if change[field] is not None]
    _store(db, policy_id, "endorsement", title, customer, [
        f"Wirksam ab: {change['effective_at']}",
        "Neue Angaben:", *changed,
        f"Jahresbeitrag ab diesem Datum: {premium} {currency}",
        "Der Beitrag wurde neu berechnet." if repriced else "Die Änderung wirkt sich nicht auf den Beitrag aus.",
        *(_benefits(benefits) if benefits else ()),
    ], recorded)


def create_cancellation_document(db, policy_id, snapshot, customer, recorded, *, updated=False, reissued=False):
    title = (REISSUED if reissued else "") + ("Aktualisierte Kündigungsbestätigung " if updated else "Kündigungsbestätigung ") + policy_id
    _store(db, policy_id, "cancellation", title, customer, [
        f"Der Vertrag endet zum {snapshot['effective_at']}. Ab diesem Tag besteht kein Versicherungsschutz mehr.",
        f"Grund: {snapshot['cancellation_reason']}",
    ], recorded)


def create_insurer_cancellation_document(db, policy_id, snapshot, customer, recorded, cure=None, *, rescission=False, reason=None):
    """``reason`` ist der Wortlaut aus dem Begründungskatalog."""
    if rescission:
        return _store(db, policy_id, "cancellation", "Rücktritt vom Vertrag " + policy_id, customer, [
            "Der erste Beitrag zu Ihrem Vertrag ist trotz unserer Mahnungen nicht gezahlt. Wir treten deshalb vom Vertrag zurück.",
            *([f"Begründung: {reason}"] if reason else []),
            f"Damit entfällt der Vertrag ab Beginn, dem {snapshot['effective_at']}. Es besteht kein Versicherungsschutz.",
            "Einen Beitrag schulden Sie nicht. Eine Geschäftsgebühr erheben wir nicht. Bereits gezahlte Teilbeträge sind Ihr Guthaben.",
            f"Der Rücktritt ist unwirksam, wenn Sie {cure['amount']} {cure['currency']} schon gezahlt hatten, bevor Sie dieses Schreiben erhalten haben, "
            "oder wenn Sie die Nichtzahlung nicht zu vertreten haben. Bitte teilen Sie uns das mit.",
            *remedies.notice(),
        ], recorded)
    return _store(db, policy_id, "cancellation", "Kündigung durch den Versicherer " + policy_id, customer, [
        f"Wir kündigen den Vertrag zum {snapshot['effective_at']}. Ab diesem Tag besteht kein Versicherungsschutz mehr.",
        f"Grund: {snapshot['cancellation_reason']}", *([f"Begründung: {reason}"] if reason else []),
        *([f"Die Kündigung wird unwirksam, wenn Sie innerhalb eines Monats nach Zugang dieses Schreibens {cure['amount']} "
           f"{cure['currency']} zahlen. Der Vertrag besteht dann fort."] if cure else []),
        *remedies.notice(),
    ], recorded)


def create_disclosure_document(db, policy_id, kind, title, lines, customer, recorded):
    """Schreiben zu falschen Angaben oder Gefahrerhöhung. Der Wortlaut steht in ``modules/disclosure/letters.py``."""
    return _store(db, policy_id, kind, title, customer, lines, recorded)


def create_cure_document(db, policy_id, effective, restored_end, customer, recorded, *, rescission=False):
    """Der Betrag aus dem Kündigungsschreiben ist rechtzeitig gezahlt. ``restored_end`` ist ein früher gekündigtes Ende."""
    _store(db, policy_id, "reinstatement", ("Unwirksamer Rücktritt " if rescission else "Unwirksame Kündigung ") + policy_id, customer, [
        "Sie haben den ersten Beitrag gezahlt, bevor Sie unseren Rücktritt erhalten haben. Der Rücktritt ist damit unwirksam." if rescission else
        f"Ihre Zahlung ist rechtzeitig eingegangen. Unsere Kündigung zum {effective} ist damit unwirksam.",
        f"Ihre eigene Kündigung zum {restored_end} gilt weiter." if restored_end else "Der Vertrag besteht unverändert fort.",
    ], recorded)


def create_holder_documents(db, policy_id, change, premium, quote, end, previous, customer, recorded, *, updated=False,
                            renews=False):
    """Schreiben an beide Kunden. Keiner erfährt daraus, wer der andere ist. ``previous`` entfällt nach einem Todesfall."""
    start = change["effective_at"]
    prefix = "Aktualisiert: " if updated else ""
    if previous:
        _store(db, policy_id, "holder_change", f"{prefix}Vertragsübergang zu Police {policy_id}", previous, [
            f"Sie sind bis zum {start} (ausschließlich) Versicherungsnehmer. Danach führt eine andere Person den Vertrag.",
            "Der Beitrag wird zu diesem Tag abgerechnet. Offene Beträge aus Ihrer Zeit bleiben von Ihnen zu zahlen.",
            "Ein von Ihnen erteiltes Lastschriftmandat wird ab diesem Tag nicht mehr verwendet.",
        ], recorded)
    _store(db, policy_id, "policy", f"{prefix}Versicherungsschein {policy_id}", customer, [
        f"Produkt: {quote['product']} · Tarif {quote['version']}",
        f"Sie sind Versicherungsnehmer ab: {start}",
        *_term(end, renews),
        f"Familienstand: {'Paar' if change['family'] == 'Couple' else change['family']} · Kinder: {change['children']}",
        f"Jahresbeitrag: {premium} {quote['currency']}",
        *_benefits(quote),
    ], recorded)


def create_renewal_document(db, policy_id, start, until, premium, currency, notice_days, year_end, customer, recorded, *, updated=False):
    title = ("Aktualisierte Mitteilung" if updated else "Mitteilung") + " zur Verlängerung der Police " + policy_id
    _store(db, policy_id, "renewal", title, customer, [
        f"Ihr Vertrag verlängert sich vom {start} bis zum {until} (ausschließlich).",
        f"Jahresbeitrag ab dem {start}: {premium} {currency}. Er berücksichtigt Ihr Alter an diesem Tag.",
        f"Sie können den Vertrag mit einer Frist von {notice_days} Tagen{' zum Ende eines Versicherungsjahres' if year_end else ''} kündigen, auch zum {start}.",
    ], recorded)


def create_adjustment_document(db, policy_id, adjustment, customer, recorded, *, updated=False):
    day, currency, until = adjustment["effective_at"], adjustment["currency"], adjustment["terminable_until"]
    title = ("Aktualisierte Mitteilung" if updated else "Mitteilung") + " zur Beitragsanpassung der Police " + policy_id
    _store(db, policy_id, "premium_adjustment", title, customer, [
        f"Zum {day} ändern wir die Beiträge im Tarif {adjustment['product_version']} um {adjustment['percent']} %.",
        f"Grund: {adjustment['reason']}",
        *([] if updated else [f"Bisheriger Jahresbeitrag: {adjustment['previous_premium']} {currency}"]),
        f"Jahresbeitrag ab dem {day}: {adjustment['premium']} {currency}. Er berücksichtigt Ihr Alter an diesem Tag.",
        *([f"Sie können den Vertrag bis einschließlich {until} zum {day} kündigen. Die übliche Kündigungsfrist gilt dafür nicht."]
          if until else []),
        *remedies.notice(),
    ], recorded)


CLAIM_OCCASIONS = {
    "report": ("Eingangsbestätigung zum Schaden", "Wir haben Ihre Schadenmeldung erhalten."),
    "item": ("Nachmeldung zum Schaden", "Wir haben einen weiteren Teilschaden aufgenommen."),
    "assignment": ("Geänderte Zuordnung zum Schaden", "Wir haben die Zuordnung Ihres Schadens geändert."),
    "coverage": ("Geprüfte Leistung zum Schaden", "Wir haben geprüft, welche Leistung für Ihren Schaden gilt."),
}


def create_claim_document(db, claim, items, customer, recorded, occasion, revoked=False):
    """``items`` sind die Teilschäden mit Bezeichnung und Deckung. ``revoked``: Frühere Entscheidungen entfallen."""
    title, opening = CLAIM_OCCASIONS[occasion]
    lines = [opening, f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}", "", "Teilschäden:"]
    lines += [f"- Nr. {item['position']}, {item['label']}: {item['decision_reason']}" for item in items]
    if revoked:
        lines += ["", "Unsere bisherige Entscheidung zu diesem Schaden gilt nicht mehr. Wir entscheiden neu."]
    lines += ["", "Wir prüfen Ihre Angaben noch. Dieses Schreiben ist weder eine Zusage noch eine Ablehnung."]
    if any(item["outcome"] == "not_insured" for item in items):
        lines += ["", "Für einzelne Teilschäden haben wir bisher keinen Versicherungsschutz gefunden. Das ist ein vorläufiger Befund. "
                  "Eine Person prüft ihn und entscheidet, danach schreiben wir Ihnen erneut. "
                  "Ist eine Angabe falsch oder unvollständig, ergänzen Sie bitte Ihre Meldung."]
    if revoked:
        lines += remedies.notice()
    _store(db, claim["policy_id"], "claim", f"{title} {claim['number']}", customer, lines, recorded, claim_id=claim["id"])


def create_claim_decision_document(db, claim, items, customer, recorded, automatic=False):
    """``items`` sind die jetzt entschiedenen Teilschäden mit Bezeichnungen, ``replaced`` kennzeichnet eine ersetzte Entscheidung, ``automatic`` eine Zusage nach Regel."""
    lines = ["Wir haben über Ihren Schaden entschieden.", f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}"]
    for item in items:
        decision = item["decision"]
        amount = f", {decision['amount']} {decision['currency']}" if decision["amount"] else ""
        lines += ["", f"Teilschaden Nr. {item['position']}, {item['label']}: {decision['label']}{amount}",
                  f"Begründung: {decision['reason']}"]
        if item["replaced"]:
            lines.append("Diese Entscheidung ersetzt unsere frühere Entscheidung zu diesem Teilschaden.")
        if item["reclaim"] != "0.00":
            lines.append(f"Gezahlt sind bereits {item['paid']} {item['currency']}. Davon fordern wir {item['reclaim']} {item['currency']} zurück.")
    if automatic:
        lines += ["", "Diese Zusage hat eine feste Regel ohne eine Person getroffen. Stimmt etwas nicht, prüft auf Ihren Wunsch eine Person den Schaden."]
    elif any(item["payable"] != "0.00" for item in items):
        lines += ["", "Vor einer Auszahlung folgt noch eine interne Freigabe."]
    if any(item["decision"] is None for item in claim["items"]):
        lines += ["", "Weitere Teilschäden prüfen wir noch."]
    if any(item["decision"]["outcome"] != "full" or item["reclaim"] != "0.00" for item in items):
        lines += remedies.notice()
    _store(db, claim["policy_id"], "claim", f"Entscheidung zum Schaden {claim['number']}", customer, lines, recorded, claim_id=claim["id"])


def create_claim_advance_document(db, claim, items, ground, reason, customer, recorded):
    """Abschlag nach § 14 Abs. 2 VVG. ``items`` sind die Teilschäden mit Abschlag, ``ground`` der gesetzliche Grund einer Ablehnung."""
    lines = ["Sie haben einen Abschlag auf Ihren Schaden verlangt.", f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}", ""]
    if ground:
        lines += [f"Derzeit können wir keinen Abschlag zahlen. {ground}.", f"Begründung: {reason}",
                  "Sie können erneut einen Abschlag verlangen, sobald sich daran etwas ändert.", *remedies.notice()]
    else:
        for item in items:
            lines += [f"Teilschaden Nr. {item['position']}, {item['label']}: Abschlag, insgesamt {item['advance']['amount']} {item['currency']}"]
        lines += [f"Begründung: {reason}", "Vor der Auszahlung folgt noch eine interne Freigabe.", "",
                  "Der Abschlag ist der Betrag, den wir nach heutigem Stand voraussichtlich mindestens zahlen müssen. Über den Schaden entscheiden wir danach. "
                  "Den Abschlag rechnen wir auf die Leistung an. Ist die Leistung am Ende niedriger, können wir den Unterschied zurückfordern.", *remedies.notice()]
    _store(db, claim["policy_id"], "claim", f"Abschlag zum Schaden {claim['number']}", customer, lines, recorded, claim_id=claim["id"])


def create_defence_opening(db, claim, item, positions, excess, customer, recorded, *, internal=False):
    """``internal``: an eine Kontaktperson nach einem Todesfall, im Portal nicht sichtbar."""
    _store(db, claim["policy_id"], "death" if internal else "claim", f"{defences.TITLES['opening']} {claim['number']}", customer,
           defences.opening(claim, item, positions, excess), recorded, claim_id=claim["id"])


def create_defence_result(db, claim, item, positions, customer, recorded, *, internal=False, **contents):
    _store(db, claim["policy_id"], "death" if internal else "claim", f"{defences.TITLES['result']} {claim['number']}", customer,
           defences.result(claim, item, positions, **contents), recorded, claim_id=claim["id"])


def create_recovery_result(db, recovery, item, customer, recorded, *, internal=False, **contents):
    _store(db, recovery["policy_id"], "death" if internal else "claim" if recovery["claim_id"] else "dunning", f"{recoveries.TITLE} {recovery['number']}", customer,
           recoveries.result(recovery, item, **contents), recorded, claim_id=recovery["claim_id"])


def create_annuity_document(db, claim, annuity, decision, customer, recorded):
    """Nennt weder die verletzte Person noch Angaben zu ihrer Gesundheit."""
    told = {"grant": f"Wir zahlen der geschädigten Person ab dem {decision['starts_on']} eine Rente von {decision['amount']} {annuity['currency']} für je drei Monate im Voraus"
                     + (f", letztmals für die Zeit bis zum {decision['ends_on']}." if decision["ends_on"] else "."),
            "change": f"Die Rente an die geschädigte Person beträgt ab dem {decision['starts_on']} {decision['amount']} {annuity['currency']} für je drei Monate.",
            "end": f"Die Rente an die geschädigte Person endet am {decision['ends_on']}."}
    _store(db, claim["policy_id"], "claim", f"Rente zum Schaden {claim['number']}", customer, [
        told[decision["kind"]], f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}", "", "Sie müssen nichts tun."], recorded, claim_id=claim["id"])


def create_claim_payment_document(db, claim, item, payment, customer, recorded):
    """Nennt die geschädigte Person nicht beim Namen."""
    target = "an Sie" if payment["recipient"] == "customer" else "an die geschädigte Person"
    _store(db, claim["policy_id"], "claim", f"Zahlung zum Schaden {claim['number']}", customer, [
        f"Wir haben zu Teilschaden Nr. {item['position']} {payment['amount']} {payment['currency']} {target} gezahlt.",
        *(["Das ist ein Abschlag. Die Entscheidung über den Schaden folgt."] if item["advance"] else []),
        f"Schadentag: {claim['occurred_on']}", f"Police: {claim['policy_id']}",
        *(["", "Damit ist der Schaden abgeschlossen."] if claim["status"] == "closed" else []),
    ], recorded, claim_id=claim["id"])


def _received(stamp):
    return f"{datetime.fromisoformat(stamp).astimezone(BUSINESS_ZONE):%d.%m.%Y um %H:%M:%S} Uhr"


def _refund_lines(refund):
    amount, account = f"{refund['amount']} {refund['currency']}", refund["account"]
    if account and refund["waits_until"]:
        return [f"Wir erstatten {amount} ab dem {refund['waits_until']} auf das Konto {account['iban']} von {account['account_holder']}. Die Bankverbindung ist neu, "
                "deshalb warten wir sieben Tage. Haben Sie sie nicht selbst geändert, melden Sie sich bitte sofort."]
    if account:
        return [f"Wir erstatten {amount} bis zum {refund['due_date']} auf das Konto {account['iban']} von {account['account_holder']}."]
    return [f"Wir erstatten Ihnen {amount}. Bitte nennen Sie uns dafür im Kundenportal beim Vertrag unter „Guthaben“ ein Konto."]


def create_withdrawal_document(db, policy_id, received_at, covered_until, early_agreed, refund, customer, recorded):
    """``covered_until`` ist gesetzt, wenn der Kunde dem frühen Beginn zugestimmt hat oder zum Vertrag Leistungen gehören."""
    _store(db, policy_id, "withdrawal", "Bestätigung des Widerrufs zu Police " + policy_id, customer, [
        f"Ihr Widerruf ist am {_received(received_at)} eingegangen und wirksam.",
        *(["Der Vertrag entfällt von Anfang an. Es besteht kein Versicherungsschutz."] if not covered_until else [
            "Sie haben zugestimmt, dass der Versicherungsschutz vor dem Ende der Widerrufsfrist beginnt. Er bestand deshalb bis zum "
            f"{covered_until} (ausschließlich). Den Beitrag bis dahin behalten wir. Offene Schäden aus dieser Zeit prüfen wir weiter."
            if early_agreed else
            f"Zum Vertrag ist ein Schaden gemeldet. Ihr Versicherungsschutz bestand deshalb bis zum {covered_until} (ausschließlich). "
            "Den Beitrag bis dahin behalten wir, höchstens aber den Wert der Leistungen. Offene Schäden prüfen wir weiter."]),
        *(_refund_lines(refund) if refund else ["Zu erstatten ist derzeit nichts."]),
        "Haben Sie den Widerruf nicht selbst erklärt, wenden Sie sich bitte sofort an uns.",
    ], recorded)


def create_withdrawal_rejection(db, policy_id, received_at, reason, earliest, customer, recorded):
    _store(db, policy_id, "withdrawal", "Ihr Widerruf zu Police " + policy_id, customer, [
        f"Ihr Widerruf ist am {_received(received_at)} eingegangen. Er ist nicht wirksam, der Vertrag besteht unverändert.",
        f"Grund: {reason}",
        f"Läuft der Vertrag noch, können Sie ihn heute frühestens zum {earliest} kündigen. Wir kündigen nicht für Sie.",
        "Diese Entscheidung ist automatisch entstanden. Sie können verlangen, dass ein Mensch sie prüft.",
        *remedies.notice(),
    ], recorded)


def create_refund_document(db, policy_id, refund, customer, recorded):
    _store(db, policy_id, "refund", "Erstattung zu Police " + policy_id, customer, [
        f"Zu Ihrem Vertrag besteht ein Guthaben. Anlass: {refund['cause_label']}.", *_refund_lines(refund)], recorded)


def create_payout_document(db, policy_id, amount, currency, account, customer, recorded):
    _store(db, policy_id, "refund", "Auszahlung zu Police " + policy_id, customer, [
        f"Wir haben {amount} {currency} auf das Konto {account['iban']} von {account['account_holder']} ausgezahlt.",
        "In dieser Demo ist die Auszahlung simuliert."], recorded)


def create_chargeback_document(db, policy_id, amount, currency, booked_on, customer, recorded):
    """Der Grund der Bank fehlt bewusst, er kann etwas über das Konto verraten."""
    _store(db, policy_id, "chargeback", "Zurückgebuchte Zahlung zu Police " + policy_id, customer, [
        f"Ihre Zahlung über {amount} {currency} wurde am {booked_on} von der Bank zurückgebucht. Der Betrag ist damit wieder offen.",
        "Bitte prüfen Sie Ihre Bankverbindung und überweisen Sie den Betrag mit der Nummer der Rechnung. Den offenen Stand sehen Sie im Kundenportal.",
        "Gebühren berechnen wir nicht."], recorded)


def create_death_letter(db, policy_id, contact, deceased, effective, continued, account, recorded):
    """Schreiben an den Ansprechpartner. Es gehört zum Vertrag des Verstorbenen und bleibt intern."""
    amount = (f"Guthaben: {account['credit']} {account['currency']}. Bitte teilen Sie uns mit, wohin wir es auszahlen dürfen."
              if Decimal(account["credit"]) > 0 else f"Noch offen: {account['balance']} {account['currency']}"
              if Decimal(account["balance"]) > 0 else "Es ist kein Betrag offen.")
    _store(db, policy_id, "death", "Mitteilung zum Todesfall, Police " + policy_id, dict(contact, id=deceased["id"]), [
        f"Uns wurde der Tod von {deceased['first_name']} {deceased['last_name']} gemeldet.",
        f"Der Vertrag wird ab dem {effective} von einer anderen Person fortgeführt." if continued else
        f"Der Vertrag endet zum {effective}. Ab diesem Tag besteht kein Versicherungsschutz mehr.",
        amount,
        "Mahnungen sind angehalten. Ein erteiltes Lastschriftmandat wird nicht mehr verwendet.",
        "Ist die Meldung falsch, wenden Sie sich bitte an uns.",
    ], recorded)


def create_death_retraction_document(db, policy_id, customer, end, recorded):
    _store(db, policy_id, "reinstatement", "Korrektur zu Police " + policy_id, customer, [
        "Eine irrtümliche Meldung zu Ihrer Person wurde zurückgenommen.",
        f"Das zuvor erfasste Vertragsende zum {end} gilt weiter." if end else "Ihr Vertrag besteht unverändert fort.",
    ], recorded)


def create_transfer_reversal_document(db, policy_id, customer, recorded):
    _store(db, policy_id, "holder_change", "Aufhebung des Vertragsübergangs zu Police " + policy_id, customer, [
        "Der Übergang dieses Vertrags auf Sie wurde aufgehoben, weil seine Grundlage entfallen ist.",
        "Sie schulden daraus keinen Beitrag. Bereits gezahlte Beträge stehen als Guthaben auf Ihrem Konto.",
    ], recorded)


def create_reinstatement_document(db, policy_id, effective, customer, recorded, restored_end=None):
    _store(db, policy_id, "reinstatement", "Rücknahme der Kündigung " + policy_id, customer, [
        f"Die Kündigung zum {effective} wurde zurückgenommen. "
        + (f"Ihre eigene Kündigung zum {restored_end} gilt weiter." if restored_end else "Der Vertrag besteht unverändert fort."),
    ], recorded)


INVOICE_TITLES = {"premium": "Beitragsrechnung ", "adjustment": "Nachbelastung ", "credit": "Gutschrift ", "goodwill": "Verzicht "}


def create_invoice_document(db, invoice, customer, *, reissued=False):
    title = (REISSUED if reissued else "") + INVOICE_TITLES[invoice["kind"]] + invoice["number"]
    basis = []
    if "segments" in invoice:
        basis = ["Berechnung:", *(f"- {s['period_from']} bis {s['period_to']} (ausschließlich): {s['amount']} "
                                  f"{invoice['currency']} bei {s['annual_premium']} {invoice['currency']} Jahresbeitrag"
                                  for s in invoice["segments"])]
    if "billed" in invoice:
        basis += [f"Beitrag für den Zeitraum: {invoice['owed']} {invoice['currency']}",
                  f"Bisher berechnet: {invoice['billed']} {invoice['currency']}"]
    if invoice.get("limited"):
        basis.append("Nach Ihrem Widerruf schulden Sie höchstens den Wert der erhaltenen Leistungen.")
    if Decimal(invoice.get("surcharge_percent") or 0):
        basis.append(f"Im Betrag enthalten: {invoice['surcharge_percent']} % Zuschlag für die Zahlweise")
    parts = invoice.get("installments") or []
    _store(db, invoice["policy_id"], "invoice", title, customer, [
        f"Police: {invoice['policy_id']}",
        f"Zeitraum: {invoice['period_from']} bis {invoice['period_to']} (ausschließlich)",
        *basis,
        f"Betrag: {invoice['amount']} {invoice['currency']}",
        f"Darin enthalten: {invoice['net_amount']} {invoice['currency']} ohne Steuer und {invoice['tax_amount']} {invoice['currency']} "
        f"Versicherungsteuer ({invoice['tax_rate']} %)",
        "Versicherungsteuernummer: in der Demo nicht vergeben",
        *([f"Zahlbar in {len(parts)} Raten:",
           *(f"- {r['position']}. Rate, fällig am {r['due_date']}: {r['amount']} {invoice['currency']}" for r in parts)]
          if parts else [f"Fällig am: {invoice['due_date']}"]),
        *(remedies.notice() if invoice["kind"] == "adjustment" else []),
    ], invoice["recorded_at"], invoice["id"])


def create_payment_frequency_document(db, policy_id, frequency, effective, surcharge, customer, recorded):
    _store(db, policy_id, "payment_terms", "Zahlweise zu Police " + policy_id, customer, [
        f"Zahlweise ab {effective}: {FREQUENCY_LABELS[frequency]}",
        f"Zuschlag: {surcharge} %",
        "Bereits erstellte Rechnungen und ihre Fälligkeiten bleiben unverändert.",
    ], recorded)


def create_mandate_document(db, policy_id, mandate, customer, recorded, *, revoked=False):
    title = "Widerruf des Lastschriftmandats " if revoked else "Lastschriftmandat "
    _store(db, policy_id, "mandate", title + mandate["reference"], customer, [
        f"Police: {policy_id}",
        f"Kontoinhaber: {mandate['account_holder']}",
        f"IBAN: {mandate['iban']}",
        f"Das Mandat endet am {business_day(recorded)}." if revoked else f"Erteilt am: {mandate['effective_at']}",
        "In dieser Demo wird nichts eingezogen. Bitte überweisen Sie fällige Beträge.",
    ], recorded)


def create_dunning_document(db, policy_id, stage, expected, charges, amount, currency, deadline, customer, recorded):
    """Mahnung mit den noch offenen Forderungen. Gebühren werden nicht erhoben.

    ``expected`` ist nur in der letzten Mahnung gesetzt: der angenommene letzte Tag des Zugangs. ``initial`` kennzeichnet den Erstbeitrag,
    für den § 37 VVG statt § 38 VVG gilt.
    """
    initial, later = any(c["initial"] for c in charges), not all(c["initial"] for c in charges)
    return _store(db, policy_id, "dunning", f"{stage}. Mahnung zu Police {policy_id}", customer, [
        "Folgende Beträge sind überfällig:",
        *(f"- {c['label']}, fällig am {c['due']}: noch offen {c['open']} {currency}" for c in charges),
        f"Gesamtbetrag: {amount} {currency}. Es entstehen keine Mahngebühren.",
        f"Bitte zahlen Sie bis zum {deadline}.",
        *([f"Erhalten Sie dieses Schreiben nach dem {expected}, haben Sie ab Zugang zwei Wochen Zeit.",
           "", "Dies ist die letzte Mahnung. Zahlen Sie einen Beitrag nicht innerhalb der Frist, hat das folgende Folgen:",
           "- Tritt danach ein Schaden ein und sind Sie dann noch mit der Zahlung im Verzug, besteht dafür kein Versicherungsschutz.",
           *(["- Der erste Beitrag Ihres Vertrags ist noch offen. Solange er nicht gezahlt ist, können wir vom Vertrag zurücktreten. "
              "Der Vertrag entfällt dann ab Beginn.",
              "- Beides gilt nicht, wenn Sie nicht zu vertreten haben, dass der erste Beitrag nicht gezahlt ist."] if initial else []),
           *(["- Sind Sie nach Ablauf der Frist mit einem späteren Beitrag noch im Verzug, können wir den Vertrag ohne weitere Frist kündigen." if initial else
              "- Sind Sie nach Ablauf der Frist noch im Verzug, können wir den Vertrag ohne weitere Frist kündigen.",
              "- Zahlen Sie innerhalb eines Monats nach einer Kündigung, wird diese unwirksam. "
              "Für Schäden, die nach Fristablauf und vor der Zahlung eintreten, besteht weiter kein Versicherungsschutz."] if later else [])] if expected else []),
        *remedies.notice(),
    ], recorded)


def create_deferral_document(db, policy_id, until, customer, recorded):
    return _store(db, policy_id, "dunning", f"Zahlungsaufschub zu Police {policy_id}", customer, [
        f"Wir mahnen die offenen Beiträge bis zum {until} nicht.",
        "Die Beiträge bleiben geschuldet. Nach diesem Tag setzt das Mahnverfahren wieder ein.",
    ], recorded)


def create_dispute_document(db, dispute, decision, recipient, recorded, write, *, internal=False, **contents):
    """Schreiben zu einem Einspruch, siehe ``remedies.lines``. ``internal``: an eine Kontaktperson nach einem Todesfall."""
    _store(db, dispute["policy_id"], "death" if internal else "dispute", remedies.title(dispute, write), recipient,
           remedies.lines(dispute, decision, write, business_day(recorded), **contents), recorded, claim_id=dispute["claim_id"])


def list_documents(db, policy_id):
    return [dict(row) for row in db.execute("""
        SELECT id, customer_id, invoice_id, kind, title, content, sha256, recorded_at FROM documents
        WHERE policy_id = ? ORDER BY recorded_at, rowid
    """, (policy_id,))]
