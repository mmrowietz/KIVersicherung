"""Geltende Regelversion je automatischem Ablauf. Ändert sie sich, wartet der Ablauf auf eine Freigabe, siehe docs/aufsicht-automatik.md."""


def current():
    # Erst beim Aufruf geladen, weil auch die Migration des Vertragsbestands diese Angaben braucht.
    from ..automation import rules as event_rules
    from ..database import access_store, adjustment_store, conclusion_store, conversation_store, dispute_store, experiment_store, mail_store, proceeding_store, renewal_store, termination_store, withdrawal_store
    from ..modules.billing import dunning, refunds
    from ..modules.billing import service as billing
    from ..modules.disputes import recoveries
    from ..modules.documents import deliveries
    from ..modules.law_compliance_reporting.legal import agent, opinions, updates
    from ..modules.market import page_text, register_file, tariff_rules
    from ..modules.oversight import register, sampling
    from ..modules.worklist.register import VERSION as worklist

    return {
        register.CONCLUSION: conclusion_store.RULES.version, register.INVITATIONS: access_store.RULES.version, register.RENEWALS: renewal_store.RULESET,
        register.ADJUSTMENTS: adjustment_store.RULESET, register.INVOICES: billing.FOLLOW_UP_RULESET, register.DUNNING: dunning.RULES.version,
        register.PROPOSALS: termination_store.PROPOSAL_RULESET, register.WITHDRAWALS: withdrawal_store.MATCH_RULESET, register.REFUNDS: refunds.RULESET,
        register.EVENTS: event_rules.RULESET, register.DELIVERY: deliveries.RULESET, register.MAIL: mail_store.RULES.version,
        register.MAILBOX: conversation_store.RULES.version,
        register.DISPUTES: f"{dispute_store.RULES.version}, {proceeding_store.RULES.version}, {recoveries.RULES.version}",
        register.EXPERIMENTS: experiment_store.RULES.version, register.OVERSIGHT: sampling.RULES.version,
        register.WORKLIST: worklist,
        register.LEGAL: updates.RULESET, register.OPINIONS: opinions.RULESET, register.AGENT: agent.RULESET,
        register.MARKET: f"{register_file.VERSION}, {page_text.VERSION}, {tariff_rules.VERSION}",
    }
