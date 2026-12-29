/** Zahlweise und Lastschriftmandat eines Vertrags. Die IBAN kommt von der API nur maskiert zurück. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const frequencyLabels = { yearly: 'jährlich', quarterly: 'vierteljährlich', monthly: 'monatlich' };

const label = (option) => (frequencyLabels[option.frequency] || option.frequency)
  + (Number(option.surcharge_percent) ? ` (${option.surcharge_percent} % Zuschlag)` : '');

export function frequencySelect(selected) {
  return `<label>Zahlweise <select name="payment_frequency">${Object.entries(frequencyLabels)
    .map(([value, text]) => `<option value="${value}"${value === selected ? ' selected' : ''}>${text}</option>`).join('')}</select></label>`;
}

export function termsForms({ payment_terms: terms, mandate }) {
  const { active, ended } = mandate;
  const next = terms.next && `Ab ${terms.next.effective_at}: ${frequencyLabels[terms.next.frequency]}`;
  return `
    <p>Zahlweise: ${escapeHtml(frequencyLabels[terms.frequency])}${next ? ` · ${escapeHtml(next)}` : ''}</p>
    ${terms.next ? `<form data-element="portal.policy.frequency_form" class="application-form" data-terms="frequency">
      <label>Neue Zahlweise ab ${escapeHtml(terms.next.effective_at)} <select name="frequency">
        ${terms.options.filter((o) => o.frequency !== terms.next.frequency)
    .map((o) => `<option value="${escapeHtml(o.frequency)}">${escapeHtml(label(o))}</option>`).join('')}</select></label>
      <label>Begründung (optional) <input name="reason" maxlength="200"></label>
      <button class="primary-button">Zahlweise ändern</button></form>` : ''}
    <p>${active ? `Mandat ${escapeHtml(active.reference)} · ${escapeHtml(active.account_holder)} · ${escapeHtml(active.iban)} · erteilt ${escapeHtml(active.effective_at)}`
    : 'Kein Lastschriftmandat erteilt.'}</p>
    ${ended.length ? `<ul>${ended.map((m) => `<li>${escapeHtml(m.reference)} · ${escapeHtml(m.iban)} · ${{ revoked: 'widerrufen', holder_change: 'durch Wechsel beendet', death: 'ruht wegen Todesfallmeldung seit' }[m.ended_kind] || 'ersetzt'} ${escapeHtml(m.ended_at)}</li>`).join('')}</ul>` : ''}
    <form data-element="portal.policy.mandate_form" class="application-form" data-terms="mandate" autocomplete="off">
      <p>In dieser Demo wird nichts eingezogen. Bitte nur Beispiel-IBANs verwenden.</p>
      <label>Kontoinhaber <input name="account_holder" required maxlength="200"></label>
      <label>IBAN <input name="iban" required maxlength="42" spellcheck="false"></label>
      <button class="primary-button">${active ? 'Bankverbindung ändern' : 'Mandat erteilen'}</button></form>
    ${active ? `<form data-element="portal.policy.mandate_revoke_form" class="application-form" data-terms="revoke">
      <label>Begründung (optional) <input name="reason" maxlength="200"></label>
      <button class="primary-button">Mandat widerrufen</button></form>` : ''}`;
}

export function submitTerms(request, policyId, action, form) {
  const base = '/api/policies/' + policyId, reason = form.get('reason') || null;
  if (action === 'frequency') return request(base + '/payment-frequency', { frequency: form.get('frequency'), reason });
  if (action === 'revoke') return request(base + '/mandate/revoke', { reason });
  return request(base + '/mandate', { account_holder: form.get('account_holder'), iban: form.get('iban') });
}

/** Bitte um Zahlungsaufschub: Eine Regel sagt kurze Aufschübe zu, alles andere entscheidet eine Person. */
export function deferralForm() {
  return `<form data-element="portal.policy.deferral_form" class="application-form" data-deferral>
    <label>Ich möchte erst bis zu diesem Tag zahlen müssen <input name="until" type="date" required></label>
    <button class="primary-button">Aufschub erbitten</button></form>`;
}

export const deferralMessage = (deferral) => deferral.granted
  ? `Zugesagt: Wir mahnen bis ${deferral.until} nicht. Die Beiträge bleiben geschuldet.`
  : 'Darüber entscheidet eine Person. Ihre Bitte liegt als Anliegen im Postfach, die Antwort kommt dort an.';
