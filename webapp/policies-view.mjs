import { contractConditions } from './shared/conditions.mjs';
import { reasonSelect } from './termination-reasons.mjs';
import { info } from './shared/info.mjs';
import { handleReasons } from './shared/case-preparation.mjs';
import { insurerForms, proposalList, submitInsurer } from './insurer-termination.mjs';
import { accountText, invoiceLabels, paymentForms, submitPayment, taxText } from './payments-view.mjs';
import { confirming } from './shared/second-factor.mjs';
import { deferralForm, deferralMessage, submitTerms, termsForms } from './payment-terms.mjs';
import { holderForms, submitHolder } from './holder-change.mjs';
import { documentButtons, downloadPdf } from './documents-view.mjs';
import { compareForm, loadComparison, submitTariff } from './tariff-change.mjs';
import { today } from './shared/dates.mjs';
import { creditSection, portalSection, submitWithdrawal } from './shared/withdrawal.mjs';
import { holderSection } from './shared/transfer.mjs';
import { adjustmentNotice, hearingNotice, ownCases, riskEndForms, riskEndMessage, riskEndRequest } from './shared/disclosure.mjs';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const statusLabels = { active: 'Aktiv', scheduled: 'Geplant', cancelled: 'Storniert', revoked: 'Widerrufen', ended: 'Beendet', transferred: 'Übertragen' };

async function requestLocal(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || 'Anfrage fehlgeschlagen.'), { confirmationRequired: result.confirmation_required });
  return result;
}

export function termText(policy) {
  if (policy.cancelled_to) return `${policy.cancelled_to}, gekündigt`;
  if (!policy.effective_until) return 'Offen';
  return policy.effective_until + (policy.renews ? ', verlängert sich ohne Kündigung' : '');
}

export function policySummary(policy) {
  return `${statusLabels[policy.status] || policy.status} · ${policy.quote?.version || 'Tarif unbekannt'} · ${policy.quote?.premium ?? '–'} EUR / Jahr`;
}

export function billingText(invoices, documents, account) {
  if (!invoices.length && !documents.length && !account?.payments.length) return 'Für diese Police liegen keine Rechnungen oder Dokumente vor.';
  const lines = account ? [accountText(account)] : invoices.map((i) => [i.number, invoiceLabels[i.kind] || i.kind, `${i.amount} ${i.currency}`, `fällig ${i.due_date}`, taxText(i)].filter(Boolean).join(' · '));
  return [...lines, '', ...documents.map((d) => d.content)].join('\n');
}

export function increaseNotice(right) {
  if (!right) return '';
  return `<p>Der Jahresbeitrag steigt zum ${escapeHtml(right.effective_at)} von ${escapeHtml(right.previous_premium)} auf ${escapeHtml(right.premium)} ${escapeHtml(right.currency)}.
    Eine Kündigung zu diesem Tag ist bis einschließlich ${escapeHtml(right.terminable_until)} möglich.</p>
    <details><summary>Wegen der Beitragserhöhung kündigen</summary>
      <form data-element="portal.policy.increase_termination_form" class="application-form" data-action="special-cancellation">
        <label><input type="checkbox" required> Der Vertrag soll zum ${escapeHtml(right.effective_at)} enden</label>
        <button class="primary-button">Sonderkündigung erfassen</button></form></details>`;
}

export function claimNotice(right) {
  if (!right) return '';
  return `<details><summary>Nach einem Schaden kündigen</summary>
      <p>Am ${escapeHtml(right.decided_on)} wurde über einen Schaden entschieden. Bis einschließlich ${escapeHtml(right.terminable_until)} ist deshalb eine Kündigung ohne die übliche Frist möglich.</p>
      <form data-element="portal.policy.claim_termination_form" class="application-form" data-action="claim-cancellation">
        <label>Vertrag endet am <input name="effective_at" type="date" min="${escapeHtml(right.earliest)}" max="${escapeHtml(right.latest)}" value="${escapeHtml(right.earliest)}" required></label>
        <p class="scope-note">Möglich vom ${escapeHtml(right.earliest)} bis zum ${escapeHtml(right.latest)}. Ab dem gewählten Tag besteht kein Versicherungsschutz mehr.</p>
        <button class="primary-button">Kündigung bestätigen</button></form></details>`;
}

export function withdrawalNotice(policy) {
  if (!policy.cancellation_withdrawable_until) return '';
  return `<details><summary>Kündigung zurücknehmen</summary>
      <p>Der Vertrag ist zum ${escapeHtml(policy.cancelled_to)} gekündigt. Bis einschließlich ${escapeHtml(policy.cancellation_withdrawable_until)} kann die Kündigung zurückgenommen werden. Der Vertrag läuft dann unverändert weiter.</p>
      <form data-element="portal.policy.termination_withdrawal_form" class="application-form" data-action="withdraw-cancellation"><button class="primary-button">Kündigung zurücknehmen</button></form></details>`;
}

export function mountPolicies(root, { customerOnly = false } = {}) {
  const inArea = (path) => path.replace('/api/', customerOnly ? '/api/customer/' : '/api/internal/');
  const request = confirming((path, body) => requestLocal(inArea(path), body)); // Nur der Kundenbereich verlangt den zweiten Faktor.
  root.innerHTML = `
    <div class="page-heading"><div class="eyebrow">Vertragsbestand · Lokale Demo</div>
      <h1>Policenverwaltung</h1><p>Verträge, Änderungen, Rechnungen und Dokumente.</p></div>
    <section class="detail-panel">
      <label ${customerOnly ? 'hidden' : ''}>Perspektive <select id="policy-perspective">${customerOnly ? '' : '<option value="insurer">Versicherer</option>'}
        <option value="customer">Kunde</option></select></label>
      <label id="policy-customer-label" hidden>Kunde <select id="policy-customer"></select></label>
      <label>Stand zum <input id="policy-date" type="date" value="${today()}" required></label>
      <p class="scope-note">Lokale Demo. Produktive Freigabeprozesse sind noch offen.</p>
    </section>
    <p id="policy-message" role="status" aria-live="polite"></p>
    <section class="detail-panel" id="termination-proposals" hidden></section>
    <section class="detail-panel"><h2>Policenübersicht</h2><div id="policy-list"></div></section>`;
  const perspective = root.querySelector('#policy-perspective');
  const customer = root.querySelector('#policy-customer');
  const date = root.querySelector('#policy-date');
  const list = root.querySelector('#policy-list');
  const message = root.querySelector('#policy-message');
  let customers = [], versions = [];
  /** Gezeigte Aufbereitungen je Vertrag, getrennt nach Vorschlagsliste und geöffnetem Vertrag. */
  const proposed = new Map(), preparations = new Map();

  const proposals = root.querySelector('#termination-proposals');

  async function loadProposals() {
    const internal = !customerOnly && perspective.value === 'insurer';
    const items = internal ? (await request('/api/termination-proposals')).proposals : [];
    proposed.clear();
    items.forEach((item) => proposed.set(item.policy_id, item.preparation));
    proposals.innerHTML = proposalList(items);
    proposals.hidden = !items.length;
  }

  async function refresh() {
    await loadProposals();
    root.querySelector('#policy-customer-label').hidden = customerOnly || perspective.value !== 'customer';
    const query = new URLSearchParams({ effective_at: date.value });
    if (perspective.value === 'customer') {
      if (!customer.value) { list.innerHTML = '<p>Bitte einen Kunden auswählen.</p>'; return; }
      query.set('customer_id', customer.value);
    }
    const { policies } = await request('/api/policies?' + query);
    list.innerHTML = policies.map((p) => {
      const c = customers.find((item) => item.id === p.customer_id);
      const product = versions.find((v) => v.product === p.quote?.product && v.version === p.quote?.version);
      const editable = ['active', 'scheduled'].includes(p.status);
      const addressFields = { street: 'Straße', house_number: 'Hausnummer', postal_code: 'Postleitzahl', city: 'Ort' };
      return `<article class="application-card" data-id="${escapeHtml(p.id)}">
        <h3>Police ${escapeHtml(p.id)}</h3>
        <p>Kunde: ${escapeHtml(p.customer_name || 'Nicht zugeordnet')}</p>
        <p>${escapeHtml(policySummary(p))}</p>
        <p>Beginn: ${escapeHtml(p.effective_at)} · Ende: ${escapeHtml(termText(p))}</p>
        ${p.transferred_at ? `<p>Versicherungsnehmer bis ${escapeHtml(p.transferred_at)} (ausschließlich)</p>` : ''}
        <p>Familienstand: ${escapeHtml(p.inputs?.family)} · Kinder: ${escapeHtml(p.inputs?.children)} · PLZ: ${escapeHtml(p.inputs?.postal_code)}</p>
        ${customerOnly ? hearingNotice(p) : ''}
        ${increaseNotice(p.special_termination)}
        ${claimNotice(p.claim_termination)}
        ${adjustmentNotice(p.disclosure_termination)}
        ${withdrawalNotice(p)}
        <button data-element="portal.policy.history" type="button" class="primary-button" data-history>Historie</button>
        <button data-element="portal.policy.changes" type="button" class="primary-button" data-changes>Änderungen und Preisentscheidungen</button>
        <button data-element="portal.policy.billing" type="button" class="primary-button" data-billing>Rechnungen und Dokumente</button>
        <details data-conditions data-element="portal.policy.conditions"><summary>Bedingungen</summary><div data-conditions-text></div></details>
        ${editable ? `
        <details><summary>Familienstand oder Kinderzahl ändern</summary>
          <form data-element="portal.policy.family_form" class="application-form" data-action="family">
            <label>Familienstand <select name="family"><option value="">Unverändert</option>
              <option value="Single">Single</option><option value="Couple">Paar</option></select></label>
            <label>Kinderzahl <input name="children" type="number" min="0" max="10"></label>
            <label>Wirksam ab <input name="effective_at" type="date" value="${escapeHtml(p.effective_at > today() ? p.effective_at : today())}" required></label>
            <label>Begründung <input name="reason" required maxlength="500"></label>
            <button class="primary-button">Änderung erfassen</button>
          </form></details>
        <details><summary>Tarif wechseln</summary>${info('account.tariff')}
          ${compareForm(p.effective_at > today() ? p.effective_at : today())}</details>
        <details><summary>Storno erfassen</summary>${info('policy.termination')}
          <form data-element="portal.policy.termination_form" class="application-form" data-action="cancel">
            <label>Wirksam ab <input name="effective_at" type="date"
              value="${escapeHtml(p.earliest_cancellation)}" required></label>
            <p class="scope-note">Kündigungsfrist ${escapeHtml(product?.termination_terms?.cancellation_notice_days)} Tage. Zulässig: ${escapeHtml(product?.cancellation_rule)}.</p>
            ${reasonSelect(product, 'cancellation')}
            <button class="primary-button">Storno prüfen und erfassen</button>
          </form></details>
        ${riskEndForms(today())}` : ''}
        ${editable && c ? `<details><summary>Umzug melden</summary>
          <form data-element="portal.policy.address_form" class="application-form" data-action="address" data-customer="${escapeHtml(c.id)}">
            <p>Die Anschrift wird für alle betroffenen Verträge dieses Kunden berücksichtigt.</p>
            ${Object.entries(addressFields).map(([field, label]) => `<label>${label}
              <input name="${field}" value="${escapeHtml(c[field])}" required maxlength="160"></label>`).join('')}
            <label>Wirksam ab <input name="effective_at" type="date" value="${today()}" required></label>
            <label>Begründung <input name="reason" required maxlength="500"></label>
            <button class="primary-button">Anschrift ändern</button>
          </form></details>` : ''}
        ${p.status === 'transferred' ? '' : '<details data-payment-terms><summary>Zahlweise und Bankverbindung</summary>' + info('account.frequency') + '<div data-terms-forms></div></details>'}
        ${customerOnly ? '<details data-disclosure><summary>Fragen zu Ihren Angaben</summary>' + info('policy.disclosure') + '<div data-disclosure-view></div></details>' : ''}
        ${customerOnly ? '<details data-credit><summary>Guthaben</summary>' + info('policy.credit') + '<div data-credit-forms></div></details>' : ''}
        ${customerOnly && p.status !== 'transferred' ? '<details><summary>Zahlungsaufschub</summary>' + info('policy.deferral') + deferralForm() + '</details>' : ''}
        ${customerOnly && p.status !== 'transferred' ? '<details data-element="portal.transfer.section" data-transfer><summary>Vertrag an eine andere Person übertragen</summary>' + info('policy.transfer') + '<div data-transfer-view></div></details>' : ''}
        ${customerOnly && p.status !== 'transferred' ? '<details data-withdrawals><summary>Vertrag widerrufen</summary>' + info('policy.withdrawal') + '<div data-withdrawal-forms></div></details>' : ''}
        ${customerOnly || perspective.value === 'customer' ? '' : `<details data-payments><summary>Zahlungen und Mahnsperre</summary>${info('policy.hold')}
          <div data-payment-forms></div></details>
        <details data-insurer><summary>Kündigung durch den Versicherer</summary>${info('policy.insurer_termination')}
          <div data-insurer-forms></div></details>
        <details data-holders><summary>Versicherungsnehmer wechseln</summary>${info('policy.holder')}
          <div data-holder-forms></div></details>`}
        <details><summary>Vertragsstand zu einem Datum</summary>${info('account.history')}
          <form data-element="portal.policy.state_form" class="application-form" data-action="view">
            <label>Wirksam am <input name="effective_at" type="date" value="${escapeHtml(date.value)}" required></label>
            <label>Kenntniszeitpunkt (optional) <input name="known_at" placeholder="2026-01-01T12:00:00Z"></label>
            <button class="primary-button">Stand anzeigen</button>
          </form></details>
        <div data-documents></div>
        <pre class="application-result"></pre></article>`;
    }).join('') || '<p>Keine Policen vorhanden.</p>';
  }

  async function showBilling(card) {
    const base = '/api/policies/' + card.dataset.id;
    const [{ documents }, { account }] = await Promise.all([request(base + '/documents'), request(base + '/account')]);
    const others = await Promise.all((account.parties || []).filter((p) => p.customer_id !== account.customer_id)
      .map(async (p) => [p.name, (await request(base + '/account?customer_id=' + encodeURIComponent(p.customer_id))).account]));
    const heading = others.length ? `Konto ${account.parties.find((p) => p.customer_id === account.customer_id).name}:\n` : '';
    card.querySelector('.application-result').textContent = heading + billingText(account.invoices, [], account)
      + others.map(([name, other]) => `\n\nKonto ${name}:\n${accountText(other)}`).join('')
      + documents.map((d) => '\n\n' + d.content).join('');
    card.querySelector('[data-documents]').innerHTML = documentButtons(documents);
  }

  async function loadPaymentForms(card, party = card.querySelector('[data-party]')?.value) {
    const query = party ? '?customer_id=' + encodeURIComponent(party) : '';
    const { account } = await request('/api/policies/' + card.dataset.id + '/account' + query);
    card.querySelector('[data-payment-forms]').innerHTML = paymentForms(account, today());
  }

  async function loadTermsForms(card) {
    const { account } = await request('/api/policies/' + card.dataset.id + '/account');
    card.querySelector('[data-terms-forms]').innerHTML = termsForms(account);
  }

  async function loadConditions(card) {
    const { conditions } = await request('/api/policies/' + card.dataset.id + '/conditions?' + new URLSearchParams({ effective_at: date.value }));
    card.querySelector('[data-conditions-text]').innerHTML = contractConditions(conditions);
  }

  async function loadWithdrawal(card) {
    const { withdrawal } = await request('/api/policies/' + card.dataset.id + '/withdrawal');
    card.querySelector('[data-withdrawal-forms]').innerHTML = portalSection(withdrawal);
  }

  async function loadCredit(card) {
    const { account } = await request('/api/policies/' + card.dataset.id + '/account');
    card.querySelector('[data-credit-forms]').innerHTML = creditSection(account);
  }

  async function loadDisclosure(card) {
    card.querySelector('[data-disclosure-view]').innerHTML = ownCases(await request('/api/policies/' + card.dataset.id + '/disclosure'));
  }

  async function loadHolderForms(card) {
    card.querySelector('[data-holder-forms]').innerHTML =
      holderForms(await request('/api/policies/' + card.dataset.id + '/holders'), customers);
  }

  async function loadTransfer(card, invitation) {
    const place = card.querySelector('[data-transfer-view]');
    place.innerHTML = holderSection(await request('/api/policies/' + card.dataset.id + '/transfer'), invitation);
  }

  async function loadInsurerForms(card) {
    const { options, preparation } = await request('/api/policies/' + card.dataset.id + '/insurer-cancellation');
    preparations.set(card.dataset.id, preparation);
    card.querySelector('[data-insurer-forms]').innerHTML = insurerForms(options, preparation);
  }

  handleReasons(proposals, (element) => proposed.get(element.closest('form').dataset.policy));
  handleReasons(list, (element) => preparations.get(element.closest('[data-id]').dataset.id));
  proposals.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      await submitInsurer(request, event.target.dataset.policy, event.target.dataset.insurerAction, new FormData(event.target));
      message.textContent = 'Entscheidung gespeichert.';
      await refresh();
    } catch (e) { message.textContent = e.message; }
  });

  // „toggle“ steigt nicht auf, deshalb in der Erfassungsphase.
  list.addEventListener('toggle', (event) => {
    if (!event.target.matches('[data-payments], [data-insurer], [data-payment-terms], [data-holders], [data-withdrawals], [data-credit], [data-conditions], [data-transfer], [data-disclosure]') || !event.target.open) return;
    const load = event.target.matches('[data-disclosure]') ? loadDisclosure : event.target.matches('[data-transfer]') ? loadTransfer : event.target.matches('[data-insurer]') ? loadInsurerForms : event.target.matches('[data-holders]') ? loadHolderForms
      : event.target.matches('[data-withdrawals]') ? loadWithdrawal : event.target.matches('[data-credit]') ? loadCredit : event.target.matches('[data-conditions]') ? loadConditions
      : event.target.matches('[data-payment-terms]') ? loadTermsForms : loadPaymentForms;
    load(event.target.closest('[data-id]')).catch((e) => { message.textContent = e.message; });
  }, true);
  root.addEventListener('change', (event) => {
    if (event.target.matches('[data-party]')) {
      loadPaymentForms(event.target.closest('[data-id]')).catch((e) => { message.textContent = e.message; });
      return;
    }
    if ([perspective, customer, date].includes(event.target)) refresh().catch((e) => { message.textContent = e.message; });
  });
  list.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-transfer-invite], [data-transfer-withdraw]');
    if (!button) return;
    const card = button.closest('[data-id]'), base = '/api/policies/' + card.dataset.id + '/transfer';
    button.disabled = true;
    try {
      const invitation = button.hasAttribute('data-transfer-invite') ? await request(base, {}) : null;
      if (!invitation) await request(base + '/withdraw', {});
      await loadTransfer(card, invitation);
    } catch (e) { card.querySelector('[data-transfer-message]').textContent = e.message; button.disabled = false; }
  });
  list.addEventListener('click', async (event) => {
    const button = event.target.closest('button');
    if (!button || !['history', 'changes', 'billing', 'pdf'].some((name) => button.hasAttribute('data-' + name))) return;
    const card = button.closest('[data-id]');
    try {
      const base = '/api/policies/' + card.dataset.id;
      const result = card.querySelector('.application-result');
      if (button.hasAttribute('data-pdf')) {
        button.disabled = true;
        try {
          await downloadPdf(inArea(`${base}/documents/${encodeURIComponent(button.dataset.pdf)}/pdf`));
          message.textContent = '';
        } finally { button.disabled = false; }
        return;
      }
      if (button.hasAttribute('data-billing')) {
        await showBilling(card);
        return;
      }
      card.querySelector('[data-documents]').replaceChildren();
      const data = await request(base + (button.hasAttribute('data-history') ? '/history' : '/changes'));
      result.textContent = JSON.stringify(data, null, 2);
    } catch (e) { message.textContent = e.message; }
  });
  list.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, card = form.closest('[data-id]'), f = new FormData(form);
    const id = card.dataset.id, effective_at = f.get('effective_at'), reason = f.get('reason');
    try {
      if (form.dataset.action === 'view') {
        const query = new URLSearchParams({ effective_at });
        if (f.get('known_at')) query.set('known_at', f.get('known_at'));
        const data = await request('/api/policies/' + id + '/at?' + query);
        card.querySelector('.application-result').textContent = JSON.stringify(data.policy, null, 2);
        return;
      }
      if (form.dataset.payment) {
        const button = form.querySelector('button');
        button.disabled = true; // Ein Doppelklick darf nicht zweimal buchen.
        let cure;
        try {
          ({ cure } = (await submitPayment(request, id, form.dataset.payment, f, card.querySelector('[data-party]')?.value)).payment || {});
        } finally { button.disabled = false; }
        if (cure?.outcome === 'reinstated') {
          await refresh();
          message.textContent = 'Zahlung gespeichert. Die Kündigung ist damit unwirksam, der Vertrag besteht fort.';
          return;
        }
        message.textContent = cure ? `Zahlung gespeichert. Der Vertrag konnte nicht fortgesetzt werden: ${cure.reason}` : 'Vorgang gespeichert.';
        await Promise.all([loadPaymentForms(card), showBilling(card), loadProposals()]);
        return;
      }
      if (form.dataset.withdrawal) {
        const button = form.querySelector('button');
        button.disabled = true;
        try {
          const { withdrawal } = await submitWithdrawal(request, id, form.dataset.withdrawal, f);
          if (withdrawal) await refresh();
          const current = list.querySelector(`[data-id="${CSS.escape(id)}"]`);
          const fromCredit = Boolean(form.closest('[data-credit]'));
          current.querySelector(fromCredit ? '[data-credit]' : '[data-withdrawals]').open = true;
          await (fromCredit ? loadCredit : loadWithdrawal)(current);
          if (withdrawal) current.querySelector('.application-result').textContent = withdrawal.confirmation;
          message.textContent = withdrawal ? 'Ihr Widerruf ist eingegangen. ' + withdrawal.reason : 'Konto gespeichert.';
        } finally { button.disabled = false; }
        return;
      }
      if (form.hasAttribute('data-deferral')) {
        const button = form.querySelector('button');
        button.disabled = true; // Ein Doppelklick darf nicht zwei Anliegen anlegen.
        try {
          const { deferral } = await request('/api/policies/' + id + '/payment-deferral', { until: f.get('until') });
          message.textContent = deferralMessage(deferral);
          await showBilling(card);
        } finally { button.disabled = false; }
        return;
      }
      if (form.dataset.disclosureAnswer) {
        const button = form.querySelector('button');
        button.disabled = true;
        try {
          await request('/api/disclosure-cases/' + form.dataset.disclosureAnswer + '/answers', { position: f.get('position'), content: f.get('content') });
          message.textContent = 'Ihre Stellungnahme ist eingegangen. Eine Person prüft sie und schreibt Ihnen.';
          card.querySelector('[data-hearing-notice]')?.remove();
          await loadDisclosure(card);
        } finally { button.disabled = false; }
        return;
      }
      if (form.dataset.action === 'risk-end') {
        const button = form.querySelector('button');
        button.disabled = true;
        try {
          const { report } = await request('/api/policies/' + id + '/risk-end', riskEndRequest(form.dataset.kind, f));
          await refresh();
          message.textContent = riskEndMessage(report);
        } finally { button.disabled = false; }
        return;
      }
      if (form.dataset.terms) {
        await submitTerms(request, id, form.dataset.terms, f);
        message.textContent = 'Vorgang gespeichert.';
        await Promise.all([loadTermsForms(card), showBilling(card)]);
        return;
      }
      if (form.dataset.tariff) {
        const options = card.querySelector('[data-tariff-options]');
        if (form.dataset.tariff === 'compare') {
          options.innerHTML = await loadComparison(request, id, effective_at);
          message.textContent = '';
          return;
        }
        const button = form.querySelector('button');
        button.disabled = true;
        try {
          await submitTariff(request, id, f);
        } catch (e) {
          options.innerHTML = await loadComparison(request, id, effective_at);
          throw e;
        }
        await refresh();
        message.textContent = 'Tarifwechsel gespeichert.';
        return;
      }
      if (form.hasAttribute('data-holder')) {
        await submitHolder(request, id, f);
        customers = (await request('/api/customers')).customers;
        await refresh();
        message.textContent = 'Wechsel gespeichert.';
        return;
      }
      if (form.dataset.insurerAction) {
        await submitInsurer(request, id, form.dataset.insurerAction, f);
        message.textContent = 'Kündigung gespeichert.';
        await refresh();
        return;
      }
      if (form.dataset.action === 'cancel') {
        await request('/api/policies/' + id + '/cancel', { effective_at, reason });
      } else if (form.dataset.action === 'special-cancellation') {
        await request('/api/policies/' + id + '/special-cancellation', {});
      } else if (form.dataset.action === 'claim-cancellation') {
        await request('/api/policies/' + id + '/claim-cancellation', { effective_at });
      } else if (form.dataset.action === 'disclosure-termination') {
        await request('/api/policies/' + id + '/disclosure-termination', {});
      } else if (form.dataset.action === 'withdraw-cancellation') {
        await request('/api/policies/' + id + '/withdraw-cancellation', {});
      } else if (form.dataset.action === 'family') {
        const changes = {};
        if (f.get('family')) changes.family = f.get('family');
        if (f.get('children') !== '') changes.children = Number(f.get('children'));
        if (!Object.keys(changes).length) throw new Error('Bitte eine Änderung angeben.');
        await request('/api/policies/' + id + '/changes', { changes, effective_at, reason });
      } else if (form.dataset.action === 'address') {
        const changes = Object.fromEntries([...form.querySelectorAll('input[name]')]
          .filter((input) => ['street', 'house_number', 'postal_code', 'city'].includes(input.name) && input.value !== input.defaultValue)
          .map((input) => [input.name, input.value]));
        if (!Object.keys(changes).length) throw new Error('Bitte eine Anschriftsänderung angeben.');
        await request('/api/customers/' + form.dataset.customer + '/changes', { changes, effective_at, reason });
        customers = (await request('/api/customers')).customers;
      }
      message.textContent = 'Vorgang gespeichert.';
      await refresh();
    } catch (e) { message.textContent = e.message; }
  });

  Promise.all([request('/api/customers'), request('/api/products/versions')]).then(([c, v]) => {
    customers = c.customers; versions = v.versions;
    customer.innerHTML = '<option value="">Bitte auswählen</option>' + customers.map((item) =>
      `<option value="${escapeHtml(item.id)}">${escapeHtml(item.first_name)} ${escapeHtml(item.last_name)}</option>`).join('');
    if (customerOnly && customers.length) customer.value = customers[0].id;
    return refresh();
  }).catch((e) => { message.textContent = e.message; });
}
