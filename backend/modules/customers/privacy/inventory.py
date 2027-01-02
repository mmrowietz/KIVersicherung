"""Personenbezugskatalog: Wo personenbezogene Daten stehen, zu wem sie gehören und was sie bei der Löschung ersetzt.

Auskunft und Löschung lesen denselben Katalog. Jede Tabelle des Vertragsbestands steht in ``TABLES`` oder
``WITHOUT_PERSON``. Eine neue Tabelle ist hier einzuordnen, sonst schlägt ``tests/test_datenschutz.py`` fehl.
"""
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from .. import identity
from ..service import ADDRESS_FIELDS, FIELDS
from ...billing.mandates import mask_iban
from ...policies import holders
from ...policies.change_reviews import ADJUSTMENT, HOLDER, RENEWAL, TARIFF, TERMINATION
from ....database.clock import day_start

ERASED = "gelöscht"
ERASED_HASH = hashlib.sha256(ERASED.encode()).hexdigest()
ERASED_ACCOUNT = "gelöschtes Konto"
OTHER_PERSON = "andere Person"
WITHHELD = "nicht enthalten, kann Angaben zu Dritten enthalten"
SECURITY = "nicht enthalten, schützt Ihren Zugang"
SECURITY_COLUMNS = {"salt", "code_hash", "session_ref"}  # Prüfwerte von Codes und Sitzungen
IN_REVIEW = "wird von einer Person geprüft, kann Angaben zu Dritten enthalten"
# Spalten mit freiem Text. Im Portal prüft eine Person, was davon intern bleibt.
FREE_TEXT = {"reason", "request_reason", "note", "reference", "content", "remedy_details", "facts", "fields", "text", "missing", "evidence", "deception"}
AUTOMATED = {"Regel", "Kleinschadenregel", "Testregel", "Tarifregel", "Personalregel", "Rechenregel", "Rückgriffsregel", "system"}  # Erfasser, hinter denen keine Person steht
# Freitexte, die der Kunde schon kennt. Jede andere Spalte steht bei ihrer Tabelle in ``staff_text`` oder ``withheld``.
KNOWN_TEXT = {
    **dict.fromkeys(("portal_letters", "customer_letters", "documents", "application_letters"), "Schreiben an den Kunden"),
    **dict.fromkeys(("conversation_entries", "dispute_entries", "claim_statements", "claim_dialogue_entries"), "Angaben des Kunden oder Antwort an ihn"),
    **dict.fromkeys(("claim_decisions", "claim_advance_answers"), "Steht im Schreiben zur Entscheidung"),
    **dict.fromkeys(("disclosure_answers", "risk_end_reports"), "Eigene Angaben des Kunden"),
    "disclosure_results": "Steht im Schreiben oder ist ein fester Satz der Regel",
    "policy_changes": "Steht im Portal bei den Vertragsänderungen",
    **dict.fromkeys(("proceedings", "proceeding_entries"), "Ergebnis eines Verfahrens, an dem der Kunde beteiligt ist"),
}

_TIME_COLUMNS = {"technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to"}
_CUSTOMER_COLUMNS = {"customer_id", "previous_customer_id", "source_id", "target_id"}
_NAMES = {name: "" if name == "first_name" else ERASED for name in FIELDS}
# Schlüssel in gespeicherten Vertragsständen, auch in älteren Formaten.
_SNAPSHOT = {**_NAMES, **{"address_" + name: ERASED for name in ("street", "house_number", "postal_code", "city")},
             "risk_postal_code": ERASED, "birth_date": None, "cancellation_reason": ERASED, "revocation_reason": ERASED}


@dataclass(frozen=True)
class Subject:
    """Datensätze, die zu einer Person gehören. Mehrere Kennungen nach einer Zusammenführung."""
    customers: tuple = ()
    policies: tuple = ()
    applications: tuple = ()
    versions: tuple = ()
    snapshots: tuple = ()
    changes: tuple = ()
    spans: tuple = ()

    def params(self):
        return {name: json.dumps(getattr(self, name)) for name in self.__dataclass_fields__}


def _in(column, name):
    return f"{column} IN (SELECT value FROM json_each(:{name}))"


_OWN = f"{_in('policy_id', 'policies')} AND {_in('customer_id', 'customers')}"
# Einträge ohne eigenen Kundenbezug gehören dem, der bei ihrer Erfassung Versicherungsnehmer war.
_DURING = """EXISTS (SELECT 1 FROM json_each(:spans) s WHERE json_extract(s.value, '$.policy_id') = policy_id
    AND recorded_at >= json_extract(s.value, '$.from')
    AND (json_extract(s.value, '$.to') IS NULL OR recorded_at < json_extract(s.value, '$.to')))"""
_DURING_OR_ENDING = _DURING.replace("recorded_at < ", "recorded_at <= ")
_CHANGE_CASES = f"case_id IN (SELECT id FROM change_cases WHERE {_in('customer_id', 'customers')})"
_INVOICES = f"invoice_id IN (SELECT id FROM invoices WHERE {_OWN})"
# Schreiben zu einem Todesfall gehen an andere Personen und sind nicht Teil der Auskunft.
_DOCUMENTS = f"document_id IN (SELECT id FROM documents WHERE {_OWN} AND kind <> 'death')"
_MAIL_CODES = f"code_id IN (SELECT id FROM mail_codes WHERE {_in('customer_id', 'customers')})"
_DELIVERIES = f"delivery_id IN (SELECT id FROM document_deliveries WHERE {_DOCUMENTS})"
_CASES = f"case_id IN (SELECT id FROM dunning_cases WHERE {_OWN})"
# Ein Schaden gehört zum Kunden und zum zuletzt zugeordneten Vertrag.
_CLAIMS = f"""(SELECT c.id FROM claims c WHERE {_in('c.customer_id', 'customers')} AND {_in(
    '(SELECT policy_id FROM claim_assignments WHERE claim_id = c.id ORDER BY id DESC LIMIT 1)', 'policies')})"""
_CLAIM_ITEMS = f"item_id IN (SELECT id FROM claim_items WHERE claim_id IN {_CLAIMS})"
# Eine Aufbereitung zur Beendigung gehört dem damaligen Versicherungsnehmer, eine zum Schaden dessen Kunden.
_PREPARED = f"(claim_id IN {_CLAIMS} OR claim_id IS NULL AND {_DURING})"
_ANALYSES = f"(SELECT id FROM claim_analysis_runs WHERE claim_id IN {_CLAIMS})"
_ANALYSIS_FINDINGS = f"finding_id IN (SELECT id FROM claim_analysis_findings WHERE run_id IN {_ANALYSES})"
_REASONED = f"preparation_id IN (SELECT id FROM case_preparations WHERE {_PREPARED})"
# Ein allgemeines Anliegen gehört nur zum Kunden, jedes andere zum Vertrag oder zum Schaden.
_GENERAL_CONVERSATIONS = f"(SELECT id FROM conversations WHERE topic = 'general' AND {_in('customer_id', 'customers')})"
_CONTRACT_CONVERSATIONS = f"""(SELECT id FROM conversations WHERE topic IN ('contract', 'invoice') AND {_OWN}
    UNION ALL SELECT id FROM conversations WHERE topic = 'claim' AND claim_id IN {_CLAIMS})"""
_DISCLOSED = f"case_id IN (SELECT id FROM disclosure_cases WHERE {_OWN})"
_DECLARATIONS = f"(SELECT declaration_id FROM withdrawal_results WHERE {_in('application_id', 'applications')})"
_INQUIRIES = f"inquiry_id IN (SELECT id FROM application_inquiries WHERE {_in('application_id', 'applications')})"
_REFUNDS = f"order_id IN (SELECT id FROM refund_orders WHERE {_OWN})"
_ANNUITIES = f"annuity_id IN (SELECT id FROM annuities WHERE claim_id IN {_CLAIMS})"
_RECOURSE = f"case_id IN (SELECT id FROM recourse_cases WHERE claim_id IN {_CLAIMS})"
_COMMISSIONS = f"commission_id IN (SELECT id FROM expert_commissions WHERE claim_id IN {_CLAIMS})"
_ORDERS = f"""({_OWN} OR claim_payment_id IN (SELECT id FROM claim_payments WHERE {_CLAIM_ITEMS}) OR annuity_payment_id IN (SELECT id FROM annuity_payments WHERE {_ANNUITIES})
    OR expert_invoice_id IN (SELECT id FROM expert_invoices WHERE {_COMMISSIONS}))"""
_BANK_ENTRIES = f"(SELECT entry_id FROM bank_assignments WHERE {_OWN})"
_CANDIDATE_ENTRIES = f"(SELECT entry_id FROM bank_candidates WHERE {_in('customer_id', 'customers')})"
# Prüfungen gehören zum Kunden, auch wenn eine Schadenzahlung an jemand anderen ging.
_SCREENED = f"({_in('customer_id', 'customers')} OR claim_id IN (SELECT id FROM claims WHERE {_in('customer_id', 'customers')}))"
_HITS = f"check_id IN (SELECT id FROM sanctions_checks WHERE {_SCREENED})"
_HIT_IDS = f"hit_id IN (SELECT id FROM sanctions_hits WHERE {_HITS})"
_BY_CUSTOMER = f"policy_id IS NULL AND application_id IS NULL AND {_in('customer_id', 'customers')}"
_CUSTOMER_SAMPLES = f"source = 'rule_decisions' AND source_id IN (SELECT id FROM rule_decisions WHERE {_BY_CUSTOMER})"
_CONFIRMATIONS = f"code_id IN (SELECT id FROM portal_confirmation_codes WHERE {_in('customer_id', 'customers')})"
_SAMPLED = f"({_in('application_id', 'applications')} OR application_id IS NULL AND {_DURING})"
_MERGED = f"({_in('source_id', 'customers')} OR {_in('target_id', 'customers')})"
_DEATH_REPORTS = f"report_id IN (SELECT id FROM online_death_reports WHERE {_in('customer_id', 'customers')})"
_OWN_TRANSFERS = f"transfer_id IN (SELECT id FROM policy_transfers WHERE {_in('previous_customer_id', 'customers')})"
_EITHER = f"({_in('previous_customer_id', 'customers')} OR {_in('customer_id', 'customers')})"


@dataclass(frozen=True)
class Table:
    """``link`` wählt die Zeilen einer Person. ``early`` ist die Bedingung für eine Löschung vor dem Vertragsende."""
    name: str
    scope: str
    label: str
    link: str
    personal: dict = field(default_factory=dict)
    disclosed: bool = True
    only: str = "1"
    withheld: Callable = lambda row: ()
    early: str | None = None
    columns: str = "*"
    section: str | None = None  # Name in der Auskunft, wenn er vom Tabellennamen abweicht
    staff_text: tuple = ()  # Freitexte, die Mitarbeitende schreiben und der Kunde noch nicht kennt


def _reviews(section, scope, label, kind, link, *args, **options):
    """Eine Art von Prüfungen. Ihr Schlüssel fehlt in der Auskunft, er kann einen Todesfall verraten."""
    return Table("change_reviews", scope, label, f"{kind.condition} AND {link}", *args, columns=kind.columns, section=section,
                 **options)


def _internal_entry(row):
    """Notizen, Gründe eines Abschlusses und Namen der Mitarbeitenden bleiben intern."""
    return ("assignee", *(("content",) if row["kind"] in ("note", "closure") else ()))


def _proceeding_result(row):
    return ("remedy_details", *(("content",) if row["kind"] == "effect" else ()))


def _defence_result(row):
    """Der Inhalt eines Urteils gegen den Kunden kann die geschädigte Person nennen."""
    return ("remedy_details", *(("content",) if row["kind"] != "implementation" else ()))


def _proceedings(scope, suffix, link, title, hidden=(), result=_proceeding_result):
    """Verfahren zu Einsprüchen und Abwehr zu Schäden, ``hidden`` nennt Angaben, die eine andere Person betreffen. Notizen, Fristen, Kosten und Reserve sind interne Verteidigung, ihre Auskunft ist rechtlich zu klären."""
    inside = f"proceeding_id IN (SELECT id FROM proceedings WHERE {link})"
    return (Table("proceedings", scope, f"Verfahren, {title}", link, {"body": ERASED, "reference": ERASED, "subject": ERASED, "claimant": ERASED, "venue": ERASED, "residence": ERASED},
                  withheld=lambda row: hidden, section="proceedings" + suffix),
            Table("proceeding_entries", scope, f"Ergebnisse von Verfahren, {title}", inside, {"content": ERASED, "remedy_details": ERASED},
                  only="kind IN ('result', 'effect', 'implementation')", withheld=result,
                  section="proceeding_entries" + suffix),
            Table("proceeding_deadlines", scope, f"Fristen in Verfahren, {title}", inside, {"label": ERASED, "source": ERASED}, disclosed=False),
            Table("proceeding_deadline_entries", scope, f"Bearbeitung der Fristen, {title}",
                  f"deadline_id IN (SELECT id FROM proceeding_deadlines WHERE {inside})", {"content": ERASED}, disclosed=False),
            *_letters(scope, title, inside),
            Table("proceeding_costs", scope, f"Kosten von Verfahren, {title}", inside, {"description": ERASED}, disclosed=False),
            Table("proceeding_reserves", scope, f"Reserven für Verfahren, {title}", inside, disclosed=False))


def _letters(scope, title, inside):
    """Schreiben zu Verfahren mit möglichen Fristen. Wie Fristen und Notizen gehören sie zur internen Verteidigung."""
    found = f"letter_id IN (SELECT id FROM proceeding_letters WHERE {inside})"
    runs = f"run_id IN (SELECT id FROM reading_runs WHERE {found})"
    return (Table("proceeding_letters", scope, f"Schreiben in Verfahren, {title}", inside, {"sender": ERASED, "content": ERASED}, disclosed=False),
            Table("proceeding_letter_findings", scope, f"Mögliche Fristen in Schreiben, {title}", found, {"label": ERASED}, disclosed=False),
            Table("proceeding_letter_checks", scope, f"Prüfung möglicher Fristen, {title}", found, {"reason": ERASED}, disclosed=False),
            Table("reading_runs", scope, f"Schreiben, die eine KI gelesen hat, {title}", found, {"input": ERASED, "input_sha256": ERASED_HASH}, disclosed=False),
            Table("reading_results", scope, f"Ergebnisse der KI zu Schreiben, {title}", runs, {"detail": ERASED}, disclosed=False))


def _recoveries(suffix, condition, title, disclosed=True):
    """Eigene Forderungssachen mit ihren Verfahren. Warum der Versicherer klagt oder nicht, ist interne Einschätzung. Ihre Auskunft ist rechtlich zu klären.

    Ein Rückgriff betrifft einen Dritten. Ihn nennt die Auskunft an den Kunden nicht.
    """
    own = f"{_OWN} AND {condition}"
    inside = f"recovery_id IN (SELECT id FROM recoveries WHERE {own})"
    suits = f"proceeding_id IN (SELECT id FROM proceedings WHERE {inside})"
    named = lambda name: {"section": name + suffix} if suffix else {}
    found = (
        *_proceedings("contract", suffix or "_recovery", inside, title, result=_recovery_result),
        Table("recoveries", "contract", f"Gerichtlich geltend gemachte Forderungen, {title}", own, {"reason": ERASED}, withheld=lambda row: ("reason",), **named("recoveries")),
        Table("recovery_items", "contract", f"Forderungen je Vorschlag oder Klage, {title}", inside, **named("recovery_items")),
        Table("recovery_decisions", "contract", f"Freigabe, {title}", inside, {"reason": ERASED}, withheld=lambda row: ("reason",), **named("recovery_decisions")),
        Table("recovery_statements", "contract", f"Zinsen und Gerichtsgebühr, {title}", suits, **named("recovery_statements")),
        Table("recovery_statement_items", "contract", f"Zinsen und Verjährung je Forderung, {title}", f"statement_id IN (SELECT id FROM recovery_statements WHERE {suits})", **named("recovery_statement_items")),
        Table("proceeding_recovery_items", "contract", f"Eingereichte Beträge, {title}", suits, **named("proceeding_recovery_items")))
    return found if disclosed else tuple(replace(table, disclosed=False) for table in found)


def _recovery_result(row):
    """Ergebnis und Umsetzung kennt der Kunde aus dem Verfahren, den Nachweis der Rechtskraft nicht."""
    return ("remedy_details", *(("content",) if row["kind"] == "effect" else ()))


def _disputes(scope, suffix, link, title):
    """Einsprüche mit Vorbringen. Wer zuständig ist, bleibt intern."""
    return (Table("disputes", scope, f"Einsprüche, {title}", link, section="disputes" + suffix),
            Table("dispute_entries", scope, f"Angaben zu Einsprüchen, {title}", f"dispute_id IN (SELECT id FROM disputes WHERE {link})", {"content": ERASED},
                  withheld=lambda row: ("assignee",), section="dispute_entries" + suffix),
            # Interne Einschätzung der Rechtslage. Ob und wie weit sie zur Auskunft gehört, ist rechtlich zu klären.
            Table("dispute_assessments", scope, f"Bewertungen von Einsprüchen, {title}", f"dispute_id IN (SELECT id FROM disputes WHERE {link})",
                  {"summary": ERASED}, disclosed=False),
            Table("dispute_assessment_points", scope, f"Prüfpunkte zu Einsprüchen, {title}",
                  f"assessment_id IN (SELECT id FROM dispute_assessments WHERE dispute_id IN (SELECT id FROM disputes WHERE {link}))", {"evidence": ERASED}, disclosed=False),
            Table("dispute_decisions", scope, f"Entscheidungen über Einsprüche, {title}", f"dispute_id IN (SELECT id FROM disputes WHERE {link})",
                  {"remedy_details": ERASED}, withheld=lambda row: ("assessment_id", "remedy_details"), section="dispute_decisions" + suffix),
            *_proceedings(scope, suffix, f"dispute_id IN (SELECT id FROM disputes WHERE {link})", title))


def _internal_file(row):
    return ("file_name", "sha256") if row["claim_id"] and row["sender"] == "insurer" else ()


def _mailbox(scope, suffix, found, files, title):
    """Anliegen mit Einträgen, Lesestand und Dateien, je für allgemeine und für vertragsbezogene Anliegen."""
    own_files = f"attachment_id IN (SELECT id FROM attachments WHERE {files})"
    return (
        Table("conversations", scope, f"Anliegen im Postfach, {title}", f"id IN {found}", {"subject": ERASED}, section="conversations" + suffix),
        Table("conversation_entries", scope, f"Nachrichten im Postfach, {title}", f"conversation_id IN {found}", {"content": ERASED},
              withheld=_internal_entry, section="conversation_entries" + suffix),
        Table("conversation_reads", scope, f"Lesestand im Postfach, {title}", f"conversation_id IN {found}", section="conversation_reads" + suffix),
        Table("attachments", scope, f"Dateien, {title}", files, {"file_name": ERASED, "sha256": ERASED_HASH}, withheld=_internal_file,
              section="attachments" + suffix),
        # Hinweise und Einordnung sind interne Bearbeitung. Eine Antwort steht schon als Nachricht in der Auskunft.
        Table("message_marks", scope, f"Hinweise zu Nachrichten, {title}", f"conversation_id IN {found}", disclosed=False),
        Table("message_reviews", scope, f"Einordnung von Nachrichten, {title}", f"conversation_id IN {found}", {"reason": ERASED}, disclosed=False),
        Table("reading_runs", scope, f"Nachrichten, die eine KI gelesen hat, {title}", f"conversation_id IN {found}", {"input": ERASED, "input_sha256": ERASED_HASH},
              withheld=lambda row: ("input",), section="reading_runs" + suffix),
        Table("reading_results", scope, f"Ergebnisse der KI zu Nachrichten, {title}", f"run_id IN (SELECT id FROM reading_runs WHERE conversation_id IN {found})", {"detail": ERASED}, disclosed=False),
        Table("message_answers", scope, f"Automatische Antworten, {title}", f"conversation_id IN {found}", {"facts": ERASED, "content": ERASED}, disclosed=False),
        Table("attachment_checks", scope, f"Prüfung der Dateien, {title}", own_files, section="attachment_checks" + suffix))


def _cause(row):
    """Der Schlüssel kann den Tod eines anderen Versicherungsnehmers verraten."""
    return ("change_code",) if (row["change_code"] or "").startswith("policyholder_death") else ()


def _reason_of_transfer(row):
    return (*(("reason",) if row["kind"] == "holder" else ()), *_cause(row))


TABLES = (
    Table("customers", "customer", "Kundendatensatz", _in("id", "customers"),
          {**_NAMES, **{"norm_" + name: value for name, value in _NAMES.items()}}),
    Table("customer_versions", "customer", "Kundenmerkmale im Zeitverlauf", _in("customer_id", "customers"),
          {**_NAMES, "birth_date": None}),
    Table("customer_change_reasons", "customer", "Gründe für Änderungen der Kundenmerkmale",
          f"version_id IN (SELECT id FROM customer_versions WHERE {_in('customer_id', 'customers')})", {"reason": ERASED}, staff_text=("reason",)),
    Table("customer_merges", "customer", "Zusammenführungen", _MERGED, {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("customer_merge_reversals", "customer", "Rücknahmen von Zusammenführungen",
          f"merge_id IN (SELECT id FROM customer_merges WHERE {_MERGED})", {"reason": ERASED},
          withheld=lambda row: ("reason",)),
    # Wer als Zahler infrage kam, hat vielleicht nichts gezahlt. Die Auskunft nennt nur zugeordnete Umsätze.
    Table("bank_reviews", "customer", "Unklare Umsätze", f"entry_id IN {_CANDIDATE_ENTRIES}", disclosed=False),
    Table("bank_candidates", "customer", "Mögliche Zahler unklarer Umsätze", _in("customer_id", "customers"), disclosed=False),
    # Ob und wann Betroffene von einem Treffer erfahren, klärt die Rolle legal im Einzelfall (Gutachten B34).
    Table("sanctions_checks", "customer", "Sanktionsprüfungen", _SCREENED, {"names": ERASED, "birth_date": None, "person_key": ERASED}, disclosed=False),
    Table("sanctions_hits", "customer", "Mögliche Sanktionstreffer", _HITS, {"name": ERASED, "person_key": ERASED}, disclosed=False),
    Table("sanctions_decisions", "customer", "Klärung von Sanktionstreffern", _HIT_IDS, {"reason": ERASED}, disclosed=False),
    Table("sanctions_reports", "customer", "Meldungen von Sanktionstreffern", _HIT_IDS, disclosed=False),
    Table("change_cases", "customer", "Todesfallmeldungen und ihre Rücknahme", _in("customer_id", "customers"),
          {"reason": ERASED, **{"contact_" + name: _NAMES[name] for name in ADDRESS_FIELDS}},
          withheld=lambda row: ("reason", *("contact_" + name for name in ADDRESS_FIELDS))),
    Table("change_effects", "customer", "Folgen einer Todesfallmeldung", _CHANGE_CASES),
    # Kontakt und Verhältnis nennen eine andere Person. Meldungen ohne passenden Kunden gehören zu niemandem.
    Table("online_death_reports", "customer", "Online-Meldungen eines Todesfalls", _in("customer_id", "customers"),
          {**dict.fromkeys(("last_name", "birth_date", "date_of_death", "relation"), ERASED), **{"contact_" + name: ERASED for name in ADDRESS_FIELDS}},
          withheld=lambda row: ("relation", *("contact_" + name for name in ADDRESS_FIELDS))),
    Table("online_death_report_files", "customer", "Urkunden zu Online-Meldungen", _DEATH_REPORTS, {"file_name": ERASED, "sha256": ERASED_HASH},
          withheld=lambda row: ("file_name", "sha256")),
    Table("online_death_report_results", "customer", "Prüfung der Online-Meldungen", _DEATH_REPORTS, {"reason": ERASED}, staff_text=("reason",)),
    Table("incident_recipients", "customer", "Schreiben zu Vorfällen", _in("customer_id", "customers")),
    # Übertragungen: Der bisherige Versicherungsnehmer sieht nie Angaben der neuen Person.
    Table("policy_transfers", "customer", "Von Ihnen eingeleitete Übertragungen", _in("previous_customer_id", "customers"),
          {"salt": ERASED, "code_hash": ERASED}, withheld=lambda row: ("salt", "code_hash")),
    Table("policy_transfer_steps", "customer", "Ihre Vertragsübernahme", _in("customer_id", "customers"), {"person": None, "reason": ERASED},
          staff_text=("reason",)),
    Table("policy_transfer_steps", "customer", "Stand Ihrer Übertragungen", _OWN_TRANSFERS,
          columns="id, transfer_id, state, takes_effect, recorded_at", section="policy_transfer_progress"),
    # Wer nie Kunde wurde, ist nur über den Vertrag erreichbar, zu dem die Einladung gehörte.
    Table("policy_transfer_steps", "customer", "Angaben Eingeladener", f"customer_id IS NULL AND {_OWN_TRANSFERS}",
          {"person": None, "reason": ERASED}, disclosed=False),
    Table("policy_transfer_attempts", "customer", "Fehlversuche beim Einladungscode", _OWN_TRANSFERS, disclosed=False),
    Table("customer_privacy_requests", "customer", "Datenschutzersuchen", _in("customer_id", "customers"), {"reason": ERASED}, staff_text=("reason",)),
    Table("customer_privacy_measures", "customer", "Einschränkungen und Löschsperren", _in("customer_id", "customers"),
          {"reason": ERASED}, staff_text=("reason",)),
    Table("customer_privacy_measure_endings", "customer", "Aufhebungen von Einschränkungen und Löschsperren",
          f"measure_id IN (SELECT id FROM customer_privacy_measures WHERE {_in('customer_id', 'customers')})",
          {"reason": ERASED}, staff_text=("reason",)),
    Table("portal_invitation_orders", "customer", "Aufträge für Schreiben zum Portalzugang", _in("customer_id", "customers")),
    Table("portal_invitation_results", "customer", "Ergebnis der Aufträge zum Portalzugang",
          f"order_id IN (SELECT id FROM portal_invitation_orders WHERE {_in('customer_id', 'customers')})"),
    Table("portal_letters", "customer", "Schreiben zum Portalzugang", _in("customer_id", "customers"), {"content": ERASED}),
    Table("customer_letters", "customer", "Schreiben zu Zugang und Datenschutz", _in("customer_id", "customers"), {"content": ERASED}),
    Table("portal_confirmation_codes", "customer", "Codes für den zweiten Faktor", _in("customer_id", "customers"), {"session_ref": None, "salt": None, "code_hash": None},
          withheld=lambda row: ("session_ref", "salt", "code_hash")),
    Table("portal_confirmation_entries", "customer", "Eingaben zum zweiten Faktor", _CONFIRMATIONS, {"session_ref": None}, withheld=lambda row: ("session_ref",)),
    Table("security_notices", "customer", "Hinweise auf Änderungen im Portal", _in("customer_id", "customers")),
    Table("rule_decisions", "customer", "Entscheidungen von Regeln zu Ihren Daten", _BY_CUSTOMER, {"summary": ERASED, "inputs": "{}"}, section="rule_decisions_customer"),
    Table("automation_samples", "customer", "Stichproben aus Entscheidungen zu Ihren Daten", _CUSTOMER_SAMPLES, section="automation_samples_customer"),
    Table("automation_sample_results", "customer", "Prüfung dieser Stichproben", f"sample_id IN (SELECT id FROM automation_samples WHERE {_CUSTOMER_SAMPLES})",
          {"note": ERASED}, section="automation_sample_results_customer", staff_text=("note",)),
    Table("mail_preferences", "customer", "Einstellungen zu Hinweisen per E-Mail", _in("customer_id", "customers"), {"reason": ERASED}, staff_text=("reason",)),
    Table("instant_decision_consents", "customer", "Einwilligungen in die Sofortbearbeitung durch KI", _in("customer_id", "customers"), {"reason": ERASED}, staff_text=("reason",)),
    Table("mail_notices", "customer", "Hinweise per E-Mail", _in("customer_id", "customers")),
    Table("mail_codes", "customer", "Codes zur Bestätigung der E-Mail-Adresse", _in("customer_id", "customers"), {"salt": None, "code_hash": None}, withheld=lambda row: ("salt", "code_hash")),
    Table("mail_code_entries", "customer", "Eingaben zur Bestätigung der E-Mail-Adresse", _MAIL_CODES),
    Table("mail_returns", "customer", "Unzustellbare E-Mails", f"(notice_id IN (SELECT id FROM mail_notices WHERE {_in('customer_id', 'customers')}) OR {_MAIL_CODES})"),
    *_mailbox("customer", "_general", _GENERAL_CONVERSATIONS, f"conversation_id IN {_GENERAL_CONVERSATIONS}", "allgemein"),
    # Abgelehnte Übertragungen führen zu keinem Vertrag, die Begründung bleibt sonst am Kunden hängen.
    _reviews("policy_holder_requests", "customer", "Übertragungen", HOLDER, _EITHER, {"reason": ERASED}, disclosed=False),

    Table("applications", "application", "Anträge", _in("id", "applications")),
    # Nicht angenommene Angebote gehören zu keiner Person. Der Löschlauf bereinigt sie nach ihrem Ablauf.
    Table("offers", "application", "Angenommene Angebote", f"id IN (SELECT offer_id FROM offer_acceptances WHERE {_in('application_id', 'applications')})",
          {"postal_code": ERASED, "birth_date": None}),
    Table("application_information", "application", "Unterlagen vor dem Antrag", f"id IN (SELECT information_id FROM application_consents WHERE {_in('application_id', 'applications')})"),
    Table("application_consents", "application", "Erhaltene Unterlagen und Zustimmungen zum Antrag", _in("application_id", "applications")),
    Table("application_intakes", "application", "Kanal und Angabe, ob der Antragsteller Kunde ist", _in("application_id", "applications")),
    Table("application_inquiries", "application", "Anfragen zu Identität und Beginn", _in("application_id", "applications"),
          {}, columns="id, application_id, kind, deadline, ruleset, recorded_at, effective_at"),
    Table("application_inquiry_results", "application", "Ergebnis der Anfragen zum Antrag", _INQUIRIES),
    Table("application_inquiry_attempts", "application", "Fehlversuche bei der Codeeingabe", _INQUIRIES),
    # Ein Code kann an einen Kunden gegangen sein, der den Antrag nicht gestellt hat.
    Table("application_letters", "application", "Schreiben zum Antrag", _in("application_id", "applications"), {"title": ERASED, "content": ERASED},
          withheld=lambda row: ("content",) if row["kind"] == "identity_code" else ()),
    *_disputes("application", "_application", _in("application_id", "applications"), "zu Anträgen"),
    Table("application_start_changes", "application", "Verschobener Vertragsbeginn", _in("application_id", "applications")),
    Table("offer_acceptances", "application", "Annahme von Angeboten", _in("application_id", "applications")),
    Table("identity_requests", "application", "Angaben zur Person im Antrag", _in("application_id", "applications"),
          {**_NAMES, "birth_date": None}),
    Table("identity_decisions", "application", "Zuordnung des Antrags zum Kunden", _in("application_id", "applications")),
    Table("application_calculations", "application", "Beitragsberechnungen im Antrag", _in("application_id", "applications"),
          {"postal_code": ERASED, "birth_date": None}),
    Table("application_decisions", "application", "Entscheidungen zum Antrag", _in("application_id", "applications")),
    _reviews("termination_requests", "application", "Widerrufe ohne Vertrag", TERMINATION,
             f"policy_id IS NULL AND {_in('application_id', 'applications')}", {"reason": ERASED}, staff_text=("request_reason",)),

    # Öffentliche Erklärungen kann auch eine andere Person mit ihrer Adresse abgegeben haben. Nicht zugeordnete bereinigt der Löschlauf.
    Table("withdrawal_declarations", "application", "Widerrufserklärungen", f"id IN {_DECLARATIONS}",
          {**{name: _NAMES[name] for name in ("first_name", "last_name", "email")}, "contract_number": ERASED, "confirmation": ERASED},
          withheld=lambda row: ("email", "confirmation") if row["channel"] == "public" else ()),
    Table("withdrawal_supplements", "application", "Berichtigungen von Widerrufserklärungen", f"declaration_id IN {_DECLARATIONS}",
          {**{name: _NAMES[name] for name in ("first_name", "last_name")}, "contract_number": ERASED}),
    Table("withdrawal_results", "application", "Prüfungen von Widerrufserklärungen", f"declaration_id IN {_DECLARATIONS}"),
    Table("withdrawal_decisions", "application", "Entscheidungen über Widerrufe", _in("application_id", "applications")),

    Table("issued_policies", "contract", "Verträge", _in("id", "policies")),
    Table("policy_versions", "contract", "Vertragsstände", _in("id", "versions"), {"snapshot": _SNAPSHOT}, withheld=_cause),
    Table("policy_snapshots", "contract", "Vertragsstände in Ereignissen", _in("id", "snapshots"), {"snapshot": _SNAPSHOT},
          disclosed=False),
    Table("policy_changes", "contract", "Vertragsänderungen", _in("id", "changes"),
          {"reason": ERASED, "street": ERASED, "house_number": ERASED, "postal_code": ERASED, "city": ERASED,
           "birth_date": None}, withheld=_reason_of_transfer),
    # Die Begründung einer Übertragung kann beide Personen nennen. Sie endet mit der ersten Löschung.
    Table("policy_changes", "contract", "Übertragung an eine andere Person", f"""id IN (
        SELECT change_id FROM change_reviews WHERE {HOLDER.condition} AND {_in('policy_id', 'policies')}
        AND {_in('previous_customer_id', 'customers')})""", {"reason": ERASED}, disclosed=False),
    Table("policy_change_withdrawals", "contract", "Rücknahmen von Vertragsänderungen", _in("change_id", "changes"),
          {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("policy_change_evaluations", "contract", "Preisentscheidungen zu Vertragsänderungen", _in("version_id", "versions")),
    _reviews("policy_holder_requests", "contract", "Übertragungen", HOLDER, f"{_in('policy_id', 'policies')} AND {_EITHER}",
             {"reason": ERASED}, withheld=lambda row: ("reason",)),
    _reviews("policy_renewals", "contract", "Entscheidungen zur Vertragsverlängerung", RENEWAL, _OWN),
    _reviews("policy_tariff_requests", "contract", "Tarifwechsel und ihre Prüfung", TARIFF, _OWN, {"reason": ERASED}, staff_text=("reason",)),
    _reviews("policy_premium_adjustments", "contract", "Beitragsanpassungen", ADJUSTMENT, _OWN),
    Table("premium_adjustment_items", "contract", "Vorschau von Beitragsanpassungen", _DURING),
    Table("policy_premium_calculations", "contract", "Neuberechnungen des Beitrags", _in("change_id", "changes"),
          {"postal_code": ERASED, "birth_date": None}),
    _reviews("termination_requests", "contract", "Kündigungen und Widerrufe", TERMINATION, _DURING, {"reason": ERASED}, staff_text=("request_reason",)),
    Table("termination_proposals", "contract", "Kündigungsvorschläge", _DURING),
    Table("termination_proposal_decisions", "contract", "Entscheidungen zu Kündigungsvorschlägen",
          f"proposal_id IN (SELECT id FROM termination_proposals WHERE {_DURING})", {"reason": ERASED}, staff_text=("reason",)),
    Table("disclosure_cases", "contract", "Fälle zu falschen Angaben und Gefahrerhöhung", _OWN,
          {"stated": "{}", "actual": "{}", "evidence": ERASED, "deception": ERASED}, staff_text=("evidence", "deception")),
    Table("disclosure_hearings", "contract", "Anhörungen dazu", _DISCLOSED),
    Table("disclosure_answers", "contract", "Ihre Stellungnahmen dazu", _DISCLOSED, {"content": ERASED}),
    Table("disclosure_decisions", "contract", "Entscheidungen dazu", _DISCLOSED, {"reason": ERASED}, staff_text=("reason",)),
    Table("disclosure_results", "contract", "Ergebnisse dazu", _DISCLOSED),
    Table("risk_end_reports", "contract", "Meldungen zu Wegfall des Risikos und doppelter Versicherung", _OWN, {"facts": "{}"}),
    Table("cancellation_cures", "contract", "Beträge, deren Zahlung eine Kündigung unwirksam macht", _OWN),
    Table("cancellation_cure_results", "contract", "Ergebnis dieser Zahlungen",
          f"cure_id IN (SELECT id FROM cancellation_cures WHERE {_OWN})"),
    Table("withdrawal_instructions", "contract", "Schreiben mit Widerrufsbelehrung", _DOCUMENTS),
    Table("refund_orders", "contract", "Aufträge zur Auszahlung von Guthaben", _OWN),
    Table("refund_accounts", "contract", "Konten für Auszahlungen", _REFUNDS, {"account_holder": ERASED, "iban": ERASED},
          early="order_id IN (SELECT order_id FROM refund_results WHERE recorded_at < :cutoff_at)"),
    Table("refund_results", "contract", "Ergebnis der Auszahlungen", _REFUNDS),
    Table("invoices", "contract", "Rechnungen", _OWN),
    Table("invoice_installments", "contract", "Raten", _INVOICES),
    Table("invoice_segments", "contract", "Zeitabschnitte der Rechnungen", _INVOICES),
    Table("payments", "contract", "Zahlungen", _OWN, {"reference": ERASED, "reason": ERASED}, early="recorded_at < :cutoff_at", staff_text=("reference", "reason")),
    # Empfänger einer Schadenzahlung kann jemand anderes sein.
    Table("payment_orders", "contract", "Zahlungsaufträge", _ORDERS, {"recipient": ERASED, "iban": ERASED},
          withheld=lambda row: ("recipient", "iban") if row["kind"] in ("claim", "annuity", "expert") and row["customer_id"] is None else ()),
    Table("bank_entries", "contract", "Umsätze im Kontoauszug", f"id IN {_BANK_ENTRIES}",
          {"party_name": ERASED, "iban": ERASED, "purpose": ERASED, "end_to_end": ERASED, "content_key": ERASED}),
    Table("bank_assignments", "contract", "Zuordnung der Umsätze", _OWN, {"reason": ERASED}, staff_text=("reason",)),
    Table("payment_frequencies", "contract", "Zahlweise", _DURING, {"reason": ERASED}, staff_text=("reason",)),
    Table("sepa_mandates", "contract", "Lastschriftmandate", _OWN, {"account_holder": ERASED, "iban": ERASED},
          early="id IN (SELECT mandate_id FROM sepa_mandate_endings WHERE recorded_at < :cutoff_at)"),
    Table("sepa_mandate_endings", "contract", "Ende von Lastschriftmandaten",
          f"mandate_id IN (SELECT id FROM sepa_mandates WHERE {_OWN})", {"reason": ERASED}, early="recorded_at < :cutoff_at", staff_text=("reason",)),
    Table("dunning_cases", "contract", "Mahnverfahren", _OWN),
    Table("dunning_case_items", "contract", "Forderungen im Mahnverfahren", _CASES),
    Table("dunning_notices", "contract", "Mahnungen", _CASES),
    Table("dunning_closures", "contract", "Ende von Mahnverfahren", _CASES),
    Table("dunning_holds", "contract", "Mahnsperren", _DURING, {"reason": ERASED}, early="""(last_day < :cutoff
          OR id IN (SELECT hold_id FROM dunning_hold_releases WHERE recorded_at < :cutoff_at))""", staff_text=("reason",)),
    Table("dunning_hold_releases", "contract", "Aufgehobene Mahnsperren",
          f"hold_id IN (SELECT id FROM dunning_holds WHERE {_DURING})", {"reason": ERASED}, early="recorded_at < :cutoff_at", staff_text=("reason",)),
    Table("claims", "contract", "Schäden", f"id IN {_CLAIMS}"),
    Table("claim_statements", "contract", "Angaben zu Schäden", f"claim_id IN {_CLAIMS}",
          {"description": ERASED, "location": ERASED}),
    Table("claim_items", "contract", "Teilschäden", f"claim_id IN {_CLAIMS}", {"description": ERASED, "claimant": ERASED},
          withheld=lambda row: ("claimant",)),
    Table("claim_assignments", "contract", "Vertragszuordnung von Schäden", f"claim_id IN {_CLAIMS}", {"reason": ERASED},
          withheld=lambda row: ("reason",)),
    Table("claim_item_assessments", "contract", "Deckungsprüfung von Teilschäden",
          _CLAIM_ITEMS),
    Table("claim_item_findings", "contract", "Zuordnung von Teilschäden zu Leistungen",
          f"assessment_id IN (SELECT id FROM claim_item_assessments WHERE {_CLAIM_ITEMS})", {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("claim_item_coverages", "contract", "Leistungen je Deckungsprüfung", f"assessment_id IN (SELECT id FROM claim_item_assessments WHERE {_CLAIM_ITEMS})"),
    Table("claim_dialogues", "contract", "Schadendialoge", _CLAIM_ITEMS),
    Table("claim_dialogue_entries", "contract", "Fragen und Antworten im Schadendialog",
          f"dialogue_id IN (SELECT id FROM claim_dialogues WHERE {_CLAIM_ITEMS})", {"content": ERASED}),
    Table("claim_analysis_runs", "contract", "Auswertungen von Schadenangaben mit KI", f"claim_id IN {_CLAIMS}", {"input": ERASED, "input_sha256": ERASED_HASH},
          withheld=lambda row: ("input",)),
    Table("claim_analysis_results", "contract", "Ergebnisse von Auswertungen", f"run_id IN {_ANALYSES}", {"detail": ERASED}, withheld=lambda row: ("detail",)),
    Table("claim_analysis_findings", "contract", "Vorschläge der KI zu Schäden", f"run_id IN {_ANALYSES}", {"explanation": ERASED, "open_questions": ERASED},
          withheld=lambda row: ("explanation", "open_questions")),
    Table("claim_analysis_coverage_terms", "contract", "Bestimmungen, auf die sich Vorschläge der KI stützen", _ANALYSIS_FINDINGS, {"reasoning": ERASED},
          withheld=lambda row: ("reasoning",)),
    Table("claim_analysis_reviews", "contract", "Prüfung der Vorschläge durch eine Person", _ANALYSIS_FINDINGS, {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("claim_notes", "contract", "Interne Notizen zu Schäden", f"claim_id IN {_CLAIMS}", {"content": ERASED},
          withheld=lambda row: ("content",)),
    Table("claim_reviews", "contract", "Prüfungen von Schäden", f"claim_id IN {_CLAIMS}"),
    Table("claim_decisions", "contract", "Entscheidungen über Teilschäden",
          f"""assessment_id IN (SELECT s.id FROM claim_item_assessments s JOIN claim_items i ON i.id = s.item_id
          WHERE i.claim_id IN {_CLAIMS})""", {"reason": ERASED}),
    Table("claim_advance_requests", "contract", "Verlangen von Abschlägen", f"claim_id IN {_CLAIMS}"),
    Table("claim_advance_answers", "contract", "Antworten auf verlangte Abschläge",
          f"request_id IN (SELECT id FROM claim_advance_requests WHERE claim_id IN {_CLAIMS})", {"reason": ERASED}),
    Table("case_preparations", "contract", "Aufbereitungen vor einer Entscheidung", _PREPARED, {"facts": ERASED}, staff_text=("facts",)),
    Table("case_reasons", "contract", "Gewählte Begründungen", _REASONED, {"fields": ERASED, "text": ERASED, "missing": ERASED}, staff_text=("fields", "text", "missing")),
    Table("case_reason_reviews", "contract", "Prüfung von Freitexten für den Begründungskatalog", f"case_reason_id IN (SELECT id FROM case_reasons WHERE {_REASONED})", {"note": ERASED}, staff_text=("note",)),
    Table("claim_demands", "contract", "Bestätigte Forderungen zu Schäden", f"claim_id IN {_CLAIMS}", {"recipient_name": ERASED}, withheld=lambda row: ("recipient_name",)),
    Table("claim_demand_items", "contract", "Forderung und Rechnung je Teilschaden", f"demand_id IN (SELECT id FROM claim_demands WHERE claim_id IN {_CLAIMS})",
          {"invoice_number": ERASED, "issuer": ERASED, "invoice_key": ERASED_HASH}),
    Table("claim_rule_checks", "contract", "Ergebnisse der Regel für kleine Schäden", f"claim_id IN {_CLAIMS}", withheld=lambda row: ("reasons",)),
    # Ob und wie Betroffene von einer Auffälligkeit erfahren, klärt die Rolle legal im Einzelfall (Gutachten N10). Sie nennt auch Schäden Dritter.
    Table("claim_hints", "contract", "Auffälligkeiten zu Schäden", f"claim_id IN {_CLAIMS}", disclosed=False),
    Table("claim_hint_reviews", "contract", "Prüfung von Auffälligkeiten", f"hint_id IN (SELECT id FROM claim_hints WHERE claim_id IN {_CLAIMS})", {"reason": ERASED, "hearing": ERASED}, disclosed=False),
    # Der Kunde erfährt, was er selbst gemeldet hat. Was die App über einen Dritten festhält und fordert, betrifft den Dritten.
    Table("claim_third_parties", "contract", "Weitere Beteiligte an Schäden", f"claim_id IN {_CLAIMS}", {"name": ERASED, "street": ERASED, "postal_code": ERASED, "city": ERASED, "facts": ERASED},
          withheld=lambda row: () if row["channel"] == "customer" else ("name", "street", "postal_code", "city", "facts", "relation", "liable")),
    Table("recourse_checks", "contract", "Prüfungen auf einen Rückgriff", f"claim_id IN {_CLAIMS}", {"reasons": "[]"}, disclosed=False),
    Table("recourse_cases", "contract", "Rückgriffe bei Dritten", f"claim_id IN {_CLAIMS}", disclosed=False),
    Table("recourse_decisions", "contract", "Forderungen an Dritte", _RECOURSE, {"reason": ERASED, "letter": ERASED}, disclosed=False),
    Table("recourse_answers", "contract", "Antworten von Dritten", _RECOURSE, {"content": ERASED}, disclosed=False),
    Table("recourse_receipts", "contract", "Zahlungen von Dritten", _RECOURSE, {"reason": ERASED}, disclosed=False),
    Table("claim_reserves", "contract", "Reserven für Teilschäden",
          _CLAIM_ITEMS, withheld=lambda row: ("amount",)),
    Table("claim_payments", "contract", "Zahlungen zu Schäden", _CLAIM_ITEMS, {"recipient_name": ERASED},
          withheld=lambda row: ("recipient_name",)),
    Table("claim_payment_decisions", "contract", "Freigaben von Schadenzahlungen",
          f"payment_id IN (SELECT id FROM claim_payments WHERE {_CLAIM_ITEMS})", {"reason": ERASED}, withheld=lambda row: ("reason",)),
    # Renten stehen einer verletzten dritten Person zu. Der Kunde sieht Höhe und Dauer, nicht Namen, Konto und Begründung.
    Table("claim_large_losses", "contract", "Zustimmungen der Geschäftsleitung zu Großschäden", f"claim_id IN {_CLAIMS}"),
    Table("annuities", "contract", "Renten an Geschädigte", f"claim_id IN {_CLAIMS}", {"recipient_name": ERASED}, withheld=lambda row: ("recipient_name",)),
    Table("annuity_decisions", "contract", "Entscheidungen zu Renten", _ANNUITIES, {"iban": ERASED, "reason": ERASED}, withheld=lambda row: ("iban", "reason")),
    Table("annuity_reserves", "contract", "Rückstellungen zu Renten", _ANNUITIES, {"note": ERASED}, withheld=lambda row: ("note",)),
    Table("annuity_approvals", "contract", "Freigaben zu Renten", f"decision_id IN (SELECT id FROM annuity_decisions WHERE {_ANNUITIES})", {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("annuity_payments", "contract", "Raten von Renten", _ANNUITIES),
    Table("annuity_reviews", "contract", "Prüfungen von Renten", _ANNUITIES, {"reason": ERASED}, withheld=lambda row: ("reason", "alive_on")),
    Table("expert_commissions", "contract", "Aufträge an Sachverständige", f"claim_id IN {_CLAIMS}", {"content": "{}", "sha256": ERASED_HASH}, withheld=lambda row: ("content",)),
    Table("expert_results", "contract", "Ergebnisse von Gutachten", _COMMISSIONS, {"summary": ERASED}, withheld=lambda row: ("summary",)),
    Table("expert_invoices", "contract", "Rechnungen von Sachverständigen", _COMMISSIONS),
    Table("claim_repayments", "contract", "Rückzahlungen zu Schäden", _CLAIM_ITEMS),
    *_proceedings("contract", "_defence", f"claim_id IN {_CLAIMS}", "Klagen gegen den Kunden", ("claimant", "subject"), _defence_result),
    Table("proceeding_claim_items", "contract", "Teilschäden einer Klage gegen den Kunden",
          f"proceeding_id IN (SELECT id FROM proceedings WHERE claim_id IN {_CLAIMS})"),
    *_recoveries("", "recourse_id IS NULL", "Klagen des Versicherers"),
    *_recoveries("_recourse", "recourse_id IS NOT NULL", "Rückgriff bei Dritten", disclosed=False),
    *_mailbox("contract", "", _CONTRACT_CONVERSATIONS, f"(claim_id IN {_CLAIMS} OR conversation_id IN {_CONTRACT_CONVERSATIONS})",
              "zu Verträgen und Schäden"),
    *_disputes("contract", "", _OWN, "zu Verträgen und Schäden"),
    Table("documents", "contract", "Dokumente", _OWN,
          {"content": ERASED, "sha256": ERASED_HASH}, only="kind <> 'death'",
          early="recorded_at < :cutoff_at AND (invoice_id IS NOT NULL OR kind = 'dunning')"),
    Table("document_deliveries", "contract", "Versandaufträge", _DOCUMENTS),
    Table("document_delivery_attempts", "contract", "Zustellversuche", _DELIVERIES),
    Table("document_postal_attempts", "contract", "Zusätzlicher Versand per Post", f"attempt_id IN (SELECT id FROM document_delivery_attempts WHERE {_DELIVERIES})"),
    Table("document_proof_letters", "contract", "Briefe mit Zustellnachweis", _DOCUMENTS),
    Table("document_receipts", "contract", "Nachgewiesener Zugang von Schreiben", _DOCUMENTS),
    Table("document_delivery_decisions", "contract", "Klärung des Versands", _DELIVERIES, {"reason": ERASED},
          withheld=lambda row: ("reason",)),
    # Zum Zeitpunkt eines Wechsels kann die Begründung beide Personen nennen.
    Table("action_decision_closures", "contract", "Abschlüsse der Prüfliste", f"""decision_id IN (
        SELECT id FROM action_decisions WHERE event_id IN (SELECT id FROM domain_events WHERE {_DURING_OR_ENDING}))""",
          {"reason": ERASED}, withheld=lambda row: ("reason",)),
    Table("automation_samples", "contract", "Stichproben aus automatischen Entscheidungen", _SAMPLED),
    Table("automation_sample_results", "contract", "Prüfung von Stichproben", f"sample_id IN (SELECT id FROM automation_samples WHERE {_SAMPLED})",
          {"note": ERASED}, staff_text=("note",)),
    Table("rule_decisions", "contract", "Entscheidungen von Regeln zu Folgearbeiten", _SAMPLED, {"summary": ERASED, "inputs": "{}"}),
    Table("job_run_items", "contract", "Meldungen des Tageslaufs", f"outcome = 'failed' AND {_DURING}", {"detail": ERASED},
          disclosed=False),
)

# Tabellen ohne eigene Angaben zu einer Person und warum die Auskunft sie nicht einzeln nennt.
WITHOUT_PERSON = {
    "claim_hint_tallies": "Zählung geprüfter Auffälligkeiten je Tatsache, ohne Bezug zu Schaden oder Person",
    "claim_hint_switches": "Beschlüsse der Geschäftsleitung über die Tatsachen der Regel",
    "decision_reasons": "Vorlagen des Begründungskatalogs ohne Angaben zum Fall",
    "decision_reason_states": "Freigaben des Begründungskatalogs",
    "customer_time_intervals": "Aus den Kundenversionen abgeleitet",
    "policy_time_intervals": "Aus den Vertragsständen abgeleitet",
    "change_types": "Schlüssel und Bezeichnungen",
    "customer_assignments": "Kennungen, siehe Anträge",
    "identity_candidates": "Kennungen möglicher Bestandskunden, auch von Dritten",
    "domain_events": "Kennungen und Zeitpunkte",
    "event_outbox": "Kennungen und Zeitpunkte",
    "event_outbox_history": "Kennungen und Zeitpunkte",
    "action_decisions": "Regelergebnisse ohne Angaben zur Person",
    "job_runs": "Summen der Läufe",
    "bank_statements": "Auszüge des eigenen Kontos mit Saldo, Umsätze stehen einzeln",
    "bank_reconciliations": "Ergebnis des täglichen Vergleichs mit Kennungen",
    "bank_clearances": "Begründungen zu Abweichungen ohne Angaben zur Person",
    "sanctions_lists": "Stand und Umfang der veröffentlichten Liste",
    "sanctions_entries": "Einträge der veröffentlichten Liste, keine Angaben zu Kunden",
    "sanctions_refreshes": "Zeitpunkte der Abrufe",
    "premium_adjustment_approvals": "Zustimmungen ohne Angaben zur Person",
    "automation_owners": "Zuständige Mitarbeitende je Ablauf",
    "automation_switches": "Anhalten und Fortsetzen ohne Angaben zur Person",
    "automation_releases": "Freigaben von Regelversionen",
    "automation_reports": "Kennzahlen ohne Angaben zur Person",
    "supervisory_reports": "Summen und Anzahlen je Quartal ohne Angaben zur Person",
    "supervisory_report_decisions": "Freigaben und Rückgaben ohne Angaben zur Person",
    "governance_resolutions": "Beschlüsse und Besetzungen mit Mitarbeitenden, ohne Angaben zu Kunden",
    "governance_votes": "Stimmen der Geschäftsleitung",
    "governance_notices": "Anzeigen an Behörden zu Mitarbeitenden",
    "experts": "Zugelassene Stellen mit Nachweisen und Konto, Geschäftspartner und keine Kunden",
    "expert_endings": "Ende der Zulassung einer Stelle",
    "incidents": "Beschreibung eines Vorfalls, laut Hinweis im Formular ohne Namen",
    "incident_assessments": "Merkmale und Einstufung ohne Angaben zur Person",
    "incident_measures": "Maßnahmen ohne Angaben zur Person",
    "incident_submissions": "Meldungen an Behörden mit Zahlen statt Namen",
    "incident_notices": "Allgemeiner Text an alle Betroffenen, die Empfänger stehen einzeln",
    "incident_reminders": "Erinnerungen an Fristen",
    "incident_closures": "Ursache und Vorbeugung ohne Angaben zur Person",
    "backups": "Umfang und Ort der Sicherungen. Die Dateien enthalten Kundendaten und werden nach 14 Tagen gelöscht",
    "backup_tests": "Ergebnisse der Proben ohne Angaben zur Person",
    "backup_removals": "Löschung abgelaufener Sicherungen",
    "system_registers": "Verzeichnis der Systeme ohne Angaben zur Person",
    "service_providers": "Dienstleister mit beauftragten Mitarbeitenden, ohne Angaben zu Kunden",
    "privacy_documents": "Verzeichnis und Folgenabschätzung ohne Angaben zu Personen",
    "privacy_advice": "Rat des Datenschutzes ohne Angaben zu Kunden",
    "privacy_setup": "Merker für einen neu eingerichteten Bestand",
    "product_adoptions": "Bei der Einführung übernommene Produktversionen",
    "product_dossiers": "Unterlagen zu Produktversionen ohne Angaben zu Kunden",
    "product_opinions": "Stellungnahme zu einem Tarif ohne Angaben zu Kunden",
    "product_stops": "Angehaltener Verkauf einer Produktversion mit Grund",
    "product_metrics": "Kennzahlen je Produkt als Summen und Anteile",
    "worklist_deputies": "Vertretung je Art von Fall",
    "worklist_reminders": "Erinnerungen mit Kennung des Falls, ohne Angaben zur Person",
    "premium_adjustments": "Prozentsatz und Stichtag je Tarif",
    "premium_adjustment_decisions": "Freigaben ohne Angaben zur Person",
    "erasure_runs": "Läufe ohne Angaben zur Person",
    "erasure_run_decisions": "Freigaben ohne Angaben zur Person",
    "erasure_items": "Kennungen und Fristen",
    "erasure_results": "Ergebnisse ohne Angaben zur Person",
}


def _holder(snapshot, first):
    return json.loads(snapshot).get("customer_id") or first


def subject(db, members, policy_id=None):
    """Alle Datensätze der Person oder nur die zu einem ihrer Verträge."""
    members = tuple(members)
    policies = (policy_id,) if policy_id else tuple(holders.ever_held(db, members))
    versions, snapshots, changes, spans = [], [], [], []
    for policy in policies:
        first = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy,)).fetchone()[0]
        for table, found in (("policy_versions", versions), ("policy_snapshots", snapshots)):
            found += [row["id"] for row in db.execute(f"SELECT id, snapshot FROM {table} WHERE policy_id = ?", (policy,))
                      if _holder(row["snapshot"], first) in members]
        changes += [change for change, owner in holders.change_owners(db, policy).items() if owner in members]
        spans += [dict(span, policy_id=policy) for span in holders.owners_when_recorded(db, policy)
                  if span["customer_id"] in members]
    marks = ", ".join("?" for _ in members)
    applications = tuple(row[0] for row in db.execute(f"""
        SELECT a.id FROM applications a LEFT JOIN issued_policies p ON p.application_id = a.id
        WHERE a.customer_id IN ({marks}) AND (? IS NULL OR p.id = ?)
    """, (*members, policy_id, policy_id)))
    return Subject(members, policies, applications, tuple(versions), tuple(snapshots), tuple(changes), tuple(spans))


def _scrub(value):
    """Überschreibt personenbezogene Schlüssel auf jeder Ebene."""
    if isinstance(value, dict):
        return {key: _SNAPSHOT[key] if key in _SNAPSHOT and item is not None else _scrub(item) for key, item in value.items()}
    return [_scrub(item) for item in value] if isinstance(value, list) else value


def _where(table, early):
    return f"{table.link} AND {table.early}" if early else table.link


def _tables(scopes, early):
    return [table for table in TABLES if table.scope in scopes and table.personal and (table.early or not early)]


def _changes(table):
    """Bedingung: Mindestens eine Angabe ist noch nicht ersetzt."""
    return " OR ".join(f"{column} IS NOT NULL" if value is None else f"{column} <> :{column}"
                       for column, value in table.personal.items())


def _assignments(table):
    # Leere Angaben bleiben leer.
    return ", ".join(f"{column} = CASE WHEN {column} IS NULL THEN NULL ELSE :{column} END" for column in table.personal)


def _cutoff(day):
    """Stichtag für Kalendertage und sein Beginn für Zeitstempel."""
    return {"cutoff": day, "cutoff_at": day and day_start(day)}


def count_early(db, who, cutoff):
    """Noch nicht gelöschte Einträge eines laufenden Vertrags, deren eigene Frist abgelaufen ist."""
    return sum(db.execute(f"SELECT COUNT(*) FROM {table.name} WHERE {_where(table, True)} AND ({_changes(table)})",
                          {**who.params(), **_cutoff(cutoff), **table.personal}).fetchone()[0]
               for table in _tables(("contract",), True))


def erase(db, who, scopes, cutoff=None):
    """Überschreibt alle personenbezogenen Angaben. Liefert die Zahl der geänderten Zeilen."""
    total = 0
    for table in _tables(scopes, cutoff is not None):
        params = {**who.params(), **_cutoff(cutoff)}
        where = _where(table, cutoff is not None)
        if "snapshot" in table.personal:
            for row in db.execute(f"SELECT id, snapshot FROM {table.name} WHERE {where}", params).fetchall():
                content = json.dumps(dict(_scrub(json.loads(row["snapshot"])), erased=True), ensure_ascii=False, sort_keys=True)
                total += db.execute(f"UPDATE {table.name} SET snapshot = ? WHERE id = ? AND snapshot <> ?",
                                    (content, row["id"], content)).rowcount
            continue
        total += db.execute(f"UPDATE {table.name} SET {_assignments(table)} WHERE {where} AND ({_changes(table)})",
                            {**params, **table.personal}).rowcount
    return total


def erase_usernames(db, usernames):
    """Ersetzt Benutzernamen eines Kundenkontos als Erfasser. Buchungen erfasst nur der Versicherer."""
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if name != "payments" and "recorded_by" in {row[1] for row in db.execute(f'PRAGMA table_info("{name}")')}:
            db.executemany(f'UPDATE "{name}" SET recorded_by = ? WHERE recorded_by = ?',
                           [(ERASED_ACCOUNT, username) for username in usernames])


def _by_person(row, usernames):
    """Ohne Angabe des Erfassers gilt ein Text als von einer Person geschrieben."""
    author = row["recorded_by"] if "recorded_by" in row.keys() else None
    return author not in usernames and author not in AUTOMATED


def _public(table, row, who, usernames, held=None):
    """``held`` sammelt im Portal die Fundstellen, die vor der Herausgabe eine Person prüft."""
    hidden = table.withheld(row)
    result = {}
    for column in row.keys():
        value = row[column]
        if column in _TIME_COLUMNS or column.startswith("norm_") or column == "identity_key":
            continue
        if column == "recorded_by" and value not in usernames:
            continue
        internal = held is not None and value not in (None, "", ERASED, *identity.RULE_TEXTS) and (
            (column in hidden and column in FREE_TEXT or column in table.staff_text) and _by_person(row, usernames))
        if internal:
            held.append((table.section or table.name, table.label, column, str(row["id"] if "id" in row.keys() else row[0])))
        if column in _CUSTOMER_COLUMNS and value is not None and value not in who.customers:
            value = OTHER_PERSON
        elif internal:
            value = IN_REVIEW
        elif column in hidden and value is not None:
            value = SECURITY if column in SECURITY_COLUMNS else WITHHELD
        elif column == "iban":
            value = mask_iban(value)
        elif column in ("snapshot", "details") and value:
            value = json.loads(value)
        result[column] = value
    return result


def disclose(db, customer_id, usernames=(), held=None):
    """Alle gespeicherten Daten der Person nach Bestand, ohne Angaben zu anderen Personen."""
    who = subject(db, identity.members(db, customer_id))
    result = []
    for table in TABLES:
        if table.disclosed:
            rows = db.execute(f"SELECT {table.columns} FROM {table.name} WHERE {table.link} AND {table.only} ORDER BY rowid",
                              who.params()).fetchall()
            if rows:
                result.append({"name": table.section or table.name, "label": table.label,
                               "records": [_public(table, row, who, usernames, held) for row in rows]})
    return who, result
