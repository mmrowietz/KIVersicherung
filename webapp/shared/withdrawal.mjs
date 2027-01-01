/** Bausteine für den Widerruf auf der öffentlichen Seite, im Kundenportal und in der internen Übersicht. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const FIELDS = { first_name: 'Vorname', last_name: 'Nachname', contract_number: 'Vertrags- oder Antragsnummer', email: 'E-Mail für die Bestätigung' };
const money = (refund) => `${refund.amount} ${refund.currency}`;

const inputs = (values, names) => names.map((name) => `<label>${FIELDS[name]}<input name="${name}" value="${escapeHtml(values[name])}"
  ${name === 'email' ? 'type="email" autocomplete="email"' : 'maxlength="160"'} required></label>`).join('');

export function declarationForm(values = {}) {
  return `<form data-element="public.withdrawal.form" class="application-form" data-step="enter">${inputs(values, Object.keys(FIELDS))}
    <button class="primary-button">Weiter zur Bestätigung</button></form>
    <p class="scope-note">Die Nummer steht auf Ihrem Versicherungsschein oder in der Eingangsbestätigung Ihres Antrags. Einen Grund müssen Sie nicht nennen.</p>`;
}

export function confirmForm(values) {
  return `<p>Sie erklären den Widerruf mit diesen Angaben:</p>
    <dl>${Object.entries(FIELDS).map(([name, label]) => `<dt>${label}</dt><dd>${escapeHtml(values[name])}</dd>`).join('')}</dl>
    <form data-element="public.withdrawal.confirm_form" class="application-form" data-step="confirm"><button class="primary-button">Widerruf bestätigen</button>
      <button data-element="public.withdrawal.edit" type="button" class="primary-button" data-back>Angaben ändern</button></form>`;
}

/** Die Bestätigung ist sofort speicherbar, die Demo versendet keine E-Mail. */
export function receipt(answer, { supplement = true, values = {} } = {}) {
  return `<h2>Ihr Widerruf ist eingegangen</h2><p>${escapeHtml(answer.message)}</p>
    <pre class="application-result">${escapeHtml(answer.confirmation)}</pre>
    <p><a data-element="public.withdrawal.save_receipt" class="primary-button" download="widerruf-${escapeHtml(answer.reference)}.txt"
      href="data:text/plain;charset=utf-8,${encodeURIComponent(answer.confirmation)}">Bestätigung speichern</a></p>
    <p class="scope-note">In dieser Demo wird keine E-Mail versendet. Bitte speichern Sie die Bestätigung.</p>
    ${supplement ? `<details><summary>Name oder Nummer berichtigen</summary><form data-element="public.withdrawal.supplement_form" class="application-form" data-step="supplement">
      <p>Bitte berichtigen Sie nur den Namen oder nur die Nummer.</p>${inputs(values, ['first_name', 'last_name', 'contract_number'])}
      <button class="primary-button">Angaben berichtigen</button></form></details>` : ''}`;
}

export function refundText(refund) {
  if (!refund) return '';
  if (refund.state === 'paid') return `Auszahlung: Guthaben am ${refund.finished_on} ausgezahlt (Auftrag über ${money(refund)}).`;
  if (refund.state === 'settled') return 'Auszahlung: nicht nötig, es bestand kein Guthaben mehr.';
  if (refund.account) {
    const when = refund.waits_until ? `ab dem ${refund.waits_until}, weil das Konto neu ist,` : `bis zum ${refund.due_date}`;
    return `Auszahlung: ${money(refund)} ${when} auf das Konto ${refund.account.iban} von ${refund.account.account_holder}.`;
  }
  return `Auszahlung: ${money(refund)}. Es fehlt ein Konto für die Auszahlung.`;
}

const isOpen = (refund) => ['account_missing', 'ordered'].includes(refund?.state);

const accountForm = (refund) => `<form data-element="portal.withdrawal.account_form" class="application-form" data-withdrawal="account" autocomplete="off">
  <p>Die Auszahlung ist in dieser Demo simuliert. Bitte nur Beispiel-IBANs verwenden.</p>
  <label>Kontoinhaber <input name="account_holder" required maxlength="200"></label>
  <label>IBAN <input name="iban" required maxlength="42" spellcheck="false"></label>
  <button class="primary-button">${refund.account ? 'Anderes Konto nennen' : 'Konto nennen'}</button></form>`;

/** Guthaben eines Vertrags mit Stand der Auszahlung. */
export function creditSection({ credit, currency, refund }) {
  const open = isOpen(refund), amount = `${credit} ${currency}`;
  const none = Number(credit) > 0 ? `Ihr Guthaben beträgt ${amount}. Wir verrechnen es mit dem nächsten Beitrag oder zahlen es nach 30 Tagen ohne Bewegung aus.` : 'Zurzeit besteht kein Guthaben.';
  return `${refund ? `<p>${escapeHtml(refundText(refund))}</p>` : ''}${open ? accountForm(refund) : `<p>${escapeHtml(none)}</p>`}`;
}

/** Widerruf und Erstattung eines eigenen Vertrags. */
export function portalSection(view) {
  const { refund } = view;
  if (!view.withdrawn_at) {
    return view.possible ? `<p>${view.deadline ? `Ein Widerruf ist bis zum ${escapeHtml(view.deadline)} möglich.` : 'Ein Widerruf ist derzeit ohne Enddatum möglich.'}
      ${view.early_start_agreed ? 'Hat der Schutz schon begonnen, besteht er bis zum Ende des heutigen Tages. Den Beitrag bis dahin behalten wir, weil Sie dem frühen Beginn zugestimmt haben.'
    : 'Der Vertrag entfällt dann. Ist ein Schaden gemeldet, besteht der Schutz bis zum Ende des heutigen Tages.'}</p>
      <form data-element="portal.withdrawal.form" class="application-form" data-withdrawal="declare"><button class="primary-button">Widerruf bestätigen</button></form>`
      : `<p>${view.deadline ? `Die Widerrufsfrist endete am ${escapeHtml(view.deadline)}.` : 'Ein Widerruf ist für diesen Vertrag nicht möglich.'}</p>`;
  }
  return `<p>Der Vertrag ist widerrufen.${view.covered_until ? ` Versicherungsschutz bestand bis zum ${escapeHtml(view.covered_until)} (ausschließlich).` : ''}</p>
    ${refund ? `<p>${escapeHtml(refundText(refund))}</p>` : '<p>Es ist nichts zu erstatten.</p>'}
    ${isOpen(refund) ? accountForm(refund) : ''}`;
}

export function submitWithdrawal(request, policyId, action, form) {
  const base = '/api/policies/' + policyId;
  if (action === 'declare') return request(base + '/withdrawal', {});
  return request(base + '/refund-account', { account_holder: form.get('account_holder'), iban: form.get('iban') });
}

const channels = { public: 'Website', portal: 'Kundenportal' };

export function withdrawalList({ total, withdrawals }) {
  if (!total) return '<p>Noch keine Widerrufserklärungen eingegangen.</p>';
  return `<p>${total} eingegangen${total > withdrawals.length ? `, die neuesten ${withdrawals.length} sind aufgeführt` : ''}. Die Entscheidung folgt den Regeln des Tarifs.</p>
    <ul>${withdrawals.map((w) => `<li>${escapeHtml(w.recorded_at.slice(0, 16).replace('T', ' '))} UTC · ${channels[w.channel] || escapeHtml(w.channel)} ·
      ${escapeHtml(w.first_name)} ${escapeHtml(w.last_name)} · ${escapeHtml(w.contract_number)} · <strong>${escapeHtml(w.outcome_label)}</strong>
      ${w.reason ? '· ' + escapeHtml(w.reason) : ''}${w.supplements ? ' · Angaben berichtigt' : ''}</li>`).join('')}</ul>`;
}
