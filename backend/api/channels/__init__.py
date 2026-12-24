"""Ausdrücklich freigegebene Routen je Bereich. Was hier fehlt, ist nicht erreichbar.

Ein Eintrag besteht aus Methode, Pfadmuster und Name der Behandlung. ``{}`` steht für genau ein Segment.
"""
_POLICY_READ = (*(("GET", "policies/{}/" + part, "policy_" + part) for part in ("history", "intervals", "at", "changes", "invoices", "documents")),
                ("GET", "policies/{}/documents/{}/pdf", "policy_document_pdf"))
_POLICY_WRITE = (("POST", "policies/{}/cancel", "cancel"),
                 ("POST", "policies/{}/special-cancellation", "cancel_after_increase"),
                 ("POST", "policies/{}/changes", "change_policy"),
                 ("GET", "policies/{}/tariff", "policy_tariff"),
                 ("POST", "policies/{}/tariff", "change_tariff"))

_PAYMENT_TERMS = (("POST", "policies/{}/payment-frequency", "change_payment_frequency"),
                  ("POST", "policies/{}/mandate", "grant_mandate"),
                  ("POST", "policies/{}/mandate/revoke", "revoke_mandate"))

_PAYMENT_WRITE = (("POST", "policies/{}/payments", "record_payment"),
                  ("POST", "policies/{}/payouts", "record_payout"),
                  ("POST", "policies/{}/payments/{}/reverse", "reverse_payment"),
                  ("POST", "policies/{}/dunning-hold", "place_dunning_hold"),
                  ("POST", "policies/{}/dunning-hold/release", "release_dunning_hold"))

ROUTES = {
    "public": (
        ("GET", "health", "health"),
        ("GET", "product-catalog", "public_catalog"),
        ("POST", "products/quote", "quote"),
        ("POST", "products/demo/premium", "demo_premium"),
        ("POST", "applications", "public_application"),
        ("POST", "offers", "public_offer"),
        ("GET", "offers/{}", "public_offer_details"),
        ("POST", "offers/{}/application", "accept_public_offer"),
    ),
    "customer": (
        ("GET", "policies", "own_policies"), *_POLICY_READ, *_POLICY_WRITE, *_PAYMENT_TERMS,
        ("GET", "policies/{}/account", "policy_own_account"),
        ("POST", "policies/{}/withdraw-cancellation", "withdraw_own_cancellation"),
        ("GET", "customers", "own_customers"),
        ("POST", "customers/{}/changes", "change_own_customer"),
        ("GET", "claims", "own_claims"),
        ("POST", "claims", "report_claim"),
        ("GET", "claims/{}", "claim_details"),
        ("POST", "claims/{}/statements", "supplement_claim"),
        ("POST", "claims/{}/items", "add_claim_item"),
        ("GET", "products/versions", "product_versions"),
    ),
    "internal": (
        ("GET", "modules", "modules"),
        ("GET", "applications", "applications"),
        ("POST", "applications", "application"),
        ("GET", "offers", "offers"),
        ("POST", "offers", "offer"),
        ("POST", "offers/{}/application", "accept_offer"),
        ("POST", "applications/{}/issue", "issue"),
        ("POST", "applications/{}/revoke", "revoke"),
        ("POST", "applications/{}/customer", "assign"),
        ("GET", "applications/{}/identity", "identity"),
        ("POST", "applications/{}/identity", "resolve_identity"),
        ("GET", "applications/{}/decisions", "decisions"),
        ("GET", "applications/{}/calculations", "calculations"),
        ("GET", "applications/{}/terminations", "terminations"),
        ("GET", "policies", "policies"), *_POLICY_READ, *_POLICY_WRITE, *_PAYMENT_TERMS, *_PAYMENT_WRITE,
        ("GET", "policies/{}/account", "policy_account"),
        ("GET", "policies/{}/holders", "policy_holders"),
        ("POST", "policies/{}/holder", "change_holder"),
        ("POST", "policies/{}/withdraw-cancellation", "withdraw_cancellation"),
        ("GET", "premium-adjustments", "premium_adjustments"),
        ("POST", "premium-adjustments", "preview_adjustment"),
        ("GET", "premium-adjustments/{}", "adjustment_details"),
        ("POST", "premium-adjustments/{}/approve", "approve_adjustment"),
        ("POST", "premium-adjustments/{}/reject", "reject_adjustment"),
        ("GET", "claims", "claims"),
        ("POST", "claims", "report_claim"),
        ("GET", "claims/{}", "claim_details"),
        ("POST", "claims/{}/statements", "supplement_claim"),
        ("POST", "claims/{}/items", "add_claim_item"),
        ("POST", "claims/{}/notes", "add_claim_note"),
        ("POST", "claims/{}/assignment", "assign_claim"),
        ("POST", "claims/{}/review", "start_claim_review"),
        ("POST", "claims/{}/decisions", "decide_claim"),
        ("POST", "claims/{}/payments", "propose_claim_payment"),
        ("POST", "claims/{}/payments/{}/approve", "approve_claim_payment"),
        ("POST", "claims/{}/payments/{}/reject", "reject_claim_payment"),
        ("POST", "claims/{}/repayments", "record_claim_repayment"),
        ("GET", "event-reviews", "event_reviews"),
        ("POST", "event-reviews/{}/close", "close_event_review"),
        ("GET", "deliveries", "deliveries"),
        ("POST", "deliveries/{}/retry", "retry_delivery"),
        ("POST", "deliveries/{}/close", "close_delivery"),
        ("GET", "termination-proposals", "termination_proposals"),
        ("GET", "policies/{}/insurer-cancellation", "insurer_cancellation_options"),
        ("POST", "policies/{}/insurer-cancellation", "insurer_cancel"),
        ("POST", "policies/{}/termination-proposal/reject", "reject_termination_proposal"),
        ("GET", "customers", "customers"),
        ("GET", "customers/merges", "merges"),
        ("POST", "customers/merges", "merge"),
        ("POST", "customers/merges/{}/reverse", "reverse_merge"),
        ("GET", "customers/{}/versions", "customer_versions"),
        ("POST", "customers/{}/changes", "change_customer"),
        ("POST", "customers/{}/birth-date", "correct_birth_date"),
        ("GET", "customers/{}/death", "death_reports"),
        ("POST", "customers/{}/death", "report_death"),
        ("POST", "customers/{}/death/retract", "retract_death"),
        ("GET", "customers/{}/privacy", "privacy_overview"),
        ("POST", "customers/{}/privacy/disclosure", "disclose_customer"),
        ("POST", "customers/{}/privacy/erasure", "request_erasure"),
        ("POST", "customers/{}/privacy/measures", "place_privacy_measure"),
        ("POST", "customers/{}/privacy/measures/lift", "lift_privacy_measure"),
        ("GET", "products/versions", "product_versions"),
        ("GET", "product-catalog", "full_catalog"),
        ("POST", "products/demo/premium", "demo_premium"),
        ("GET", "law-compliance-reporting/rules", "compliance_rules"),
        ("POST", "law-compliance-reporting/assessments", "assess"),
        ("GET", "legal/acts", "legal_acts"),
        ("GET", "legal/acts/{}", "legal_act"),
        ("GET", "legal/acts/{}/provisions/{}", "legal_provision"),
        ("GET", "legal/acts/{}/provisions/{}/decisions", "legal_citing_decisions"),
        ("GET", "legal/decisions", "legal_decisions"),
        ("GET", "legal/decisions/{}", "legal_decision"),
    ),
    "admin": (
        ("GET", "accounts", "accounts"),
        ("POST", "accounts", "create_account"),
        ("POST", "accounts/roles", "change_account_roles"),
        ("POST", "accounts/disable", "disable_account"),
        ("POST", "accounts/enable", "enable_account"),
        ("POST", "accounts/password", "reset_account_password"),
        ("GET", "accounts/history", "accounts_history"),
        ("GET", "customers", "customer_choices"),
        ("GET", "erasure-runs", "erasure_runs"),
        ("POST", "erasure-runs", "preview_erasure"),
        ("POST", "erasure-runs/{}/approve", "approve_erasure"),
        ("POST", "erasure-runs/{}/reject", "reject_erasure"),
    ),
    "technical": (
        ("GET", "health", "health"),
        ("GET", "modules", "modules"),
        ("GET", "processes", "processes"),
        ("GET", "business-events", "business_events"),
        ("GET", "database-specifications", "specifications"),
        ("GET", "automation/history", "automation_history"),
        ("GET", "database", "databases"),
        ("GET", "database/{}/tables", "tables"),
        ("GET", "database/{}/tables/{}", "records"),
        ("GET", "product-catalog", "full_catalog"),
        ("GET", "product-catalog/{}/{}/{}", "product_details"),
    ),
}


def match(method, path):
    """Liefert Bereich, Behandlung und Pfadwerte oder ``None``."""
    parts = path.strip("/").split("/")
    if len(parts) < 3 or parts[0] != "api" or parts[1] not in ROUTES:
        return None
    area, resource = parts[1], parts[2:]
    for route_method, pattern, name in ROUTES[area]:
        wanted = pattern.replace("{}", "*").split("/")
        if route_method == method and len(wanted) == len(resource) and all(
                w == r or (w == "*" and r) for w, r in zip(wanted, resource)):
            return area, name, [r for w, r in zip(wanted, resource) if w == "*"]
    return None
