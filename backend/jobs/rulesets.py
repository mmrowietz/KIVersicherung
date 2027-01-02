"""Geltende Regelversion je automatischem Ablauf. Ändert sie sich, wartet der Ablauf auf eine Freigabe, siehe docs/betrieb/aufsicht-automatik.md."""


def current():
    # Erst beim Aufruf geladen, weil auch die Migration des Vertragsbestands diese Angaben braucht.
    from ..automation import rules as event_rules
    from ..database import access_store, adjustment_store, bank_store, conclusion_store, conversation_store, dispute_store, experiment_store, mail_store, proceeding_store, renewal_store, sanctions_store, termination_store, withdrawal_store
    from ..modules.billing import dunning, refunds
    from ..modules.billing import service as billing
    from ..modules.claims import analysis, small_claims
    from ..modules.customers import death_intake, triage
    from ..modules.disputes import letters, recoveries
    from ..modules.documents import deliveries
    from ..modules.policies import transfers
    from ..modules.law_compliance_reporting.legal import agent, opinions, updates
    from ..modules.law_compliance_reporting.reports import figures as reports
    from ..modules.market import page_text, register_file, tariff_rules
    from ..modules.oversight import register, sampling
    from ..modules.worklist.register import VERSION as worklist
    from ..modules.experiments import register as experiment_register
    from ..modules.analytics import as_if
    from ..modules.access import personnel
    from ..modules.followups import rules as followups
    from ..modules.incidents import rules as incidents
    from ..modules.it_operations import rules as it_operations
    from ..modules.disclosure import rules as disclosure
    from ..modules.claims import recourse
    from ..modules.injuries import annuities
    from ..modules.product_approval import rules as product_approval
    from ..modules.customers import self_service
    from ..modules.customers.privacy import retention

    return {
        register.CONCLUSION: conclusion_store.RULES.version, register.INVITATIONS: access_store.RULES.version, register.RENEWALS: renewal_store.RULESET,
        register.ADJUSTMENTS: adjustment_store.RULESET, register.INVOICES: billing.FOLLOW_UP_RULESET, register.DUNNING: dunning.RULES.version,
        register.PROPOSALS: termination_store.PROPOSAL_RULESET, register.WITHDRAWALS: withdrawal_store.MATCH_RULESET, register.REFUNDS: refunds.RULESET,
        register.BANK: bank_store.RULESET, register.SANCTIONS: sanctions_store.RULESET,
        register.EVENTS: event_rules.RULESET, register.DELIVERY: deliveries.RULESET, register.MAIL: mail_store.RULES.version,
        register.MAILBOX: conversation_store.RULES.version,
        register.DISPUTES: f"{dispute_store.RULES.version}, {proceeding_store.RULES.version}, {recoveries.RULES.version}",
        register.EXPERIMENTS: experiment_store.RULES.version, register.OVERSIGHT: sampling.RULES.version,
        register.WORKLIST: worklist, register.QUARTERLY_REPORTS: reports.RULESET,
        register.LEGAL: updates.RULESET, register.OPINIONS: opinions.RULESET, register.AGENT: agent.RULESET, register.CLAIM_ANALYSIS: analysis.RULESET, register.SMALL_CLAIMS: small_claims.RULES.version,
        register.MESSAGE_TRIAGE: triage.AI_RULESET, register.MESSAGE_ANSWERS: triage.ANSWER_RULESET, register.LETTER_READING: letters.AI_RULESET,
        register.MARKET: f"{register_file.VERSION}, {page_text.VERSION}, {tariff_rules.VERSION}",
        register.DEFERRALS: followups.DEFERRALS.version, register.DISPUTE_REMEDIES: followups.REMEDIES,
        register.JUDGMENT_PAYMENTS: followups.JUDGMENTS, register.RECOVERY_PROPOSALS: followups.RECOVERY_PROPOSALS.version,
        register.DELIVERY_RETRIES: followups.RETRIES.version, register.REVIEW_CLOSURE: followups.REVIEWS,
        register.ERASURE: f"{followups.ERASURE.version}, {retention.RULES.version}",
        register.EXPERIMENT_STARTS: experiment_register.START_RULES.version, register.TARIFF_ADOPTION: tariff_rules.ADOPTION.version,
        register.STAFF_ACCOUNTS: personnel.RULES.version, register.PRODUCT_IDEAS: as_if.RECALCULATION,
        register.OWN_REQUESTS: self_service.REQUESTS.version, register.BIRTH_DATES: self_service.BIRTH_DATES.version, register.DUPLICATES: self_service.DUPLICATES.version,
        register.DEATH_PROTECTION: death_intake.RULES.version, register.TRANSFERS: transfers.RULES.version,
        register.INCIDENTS: incidents.VERSION, register.IT_OPERATIONS: it_operations.VERSION, register.PRODUCT_MONITORING: product_approval.VERSION, register.DISCLOSURES: disclosure.VERSION, register.ANNUITIES: annuities.RULES.version, register.RECOURSE: recourse.RULES.version,
    }
