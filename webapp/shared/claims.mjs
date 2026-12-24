/** Gemeinsame Bausteine für Schäden im Kundenportal und in der internen Steuerung. */
export const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const today = () => new Date().toLocaleDateString('sv-SE');

export async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

export const kindOptions = (kinds, selected) => kinds.map((kind) =>
  `<option value="${escapeHtml(kind.code)}"${kind.code === selected ? ' selected' : ''}>${escapeHtml(kind.label)}</option>`).join('');

/** `policyField` ist die Auswahl eigener Verträge im Portal oder ein Eingabefeld für die Policen-ID. */
export function reportForm(kinds, policyField) {
  return `<form class="application-form" data-claim="report">${policyField}
    <label>Schadentag <input name="occurred_on" type="date" max="${today()}" required></label>
    <label>Schadenart <select name="damage_kind" required>${kindOptions(kinds)}</select></label>
    <label>Was ist passiert? <textarea name="description" rows="5" maxlength="4000" required></textarea></label>
    <label>Ort (optional) <input name="location" maxlength="200"></label>
    <label>Wer wurde geschädigt? (optional) <input name="claimant" maxlength="200"></label>
    <label>Geschätzte Höhe in EUR (optional) <input name="estimated_amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?"></label>
    <button class="primary-button">Schaden melden</button></form>`;
}

export function reportBody(form) {
  const optional = ['location', 'claimant', 'estimated_amount'].map((name) => [name, (form.get(name) || '').trim()])
    .filter(([, value]) => value);
  const body = Object.fromEntries([...['policy_id', 'occurred_on', 'damage_kind', 'description'].map((name) => [name, form.get(name)]), ...optional]);
  if (body.estimated_amount) body.estimated_amount = body.estimated_amount.replace(',', '.');
  return body;
}

export const supplementForm = `<form class="application-form" data-claim="statements">
  <label>Angaben ergänzen <textarea name="description" rows="3" maxlength="4000" required></textarea></label>
  <button class="primary-button">Ergänzung speichern</button></form>`;

export const claimHeading = (claim) =>
  `${claim.number} · ${claim.damage_label} am ${claim.occurred_on} · ${claim.status_label}`;

export const coverageText = (claim) =>
  `${claim.outcome === 'insured' ? 'Versichert' : 'Nicht versichert'}: ${claim.decision_reason}`;

export function statementList(statements) {
  return `<ul>${statements.map((item) => `<li><strong>${item.kind === 'report' ? 'Meldung' : 'Ergänzung'} vom ${escapeHtml(item.recorded_at.slice(0, 10))}${
    item.channel === 'internal' ? ', vom Versicherer erfasst' : ''}</strong><br><span class="claim-text">${escapeHtml(item.description)}</span>${
    [['Ort', item.location], ['Geschädigt', item.claimant], ['Geschätzte Höhe', item.estimated_amount && item.estimated_amount + ' EUR']]
      .filter(([, value]) => value).map(([label, value]) => `<br>${label}: ${escapeHtml(value)}`).join('')}</li>`).join('')}</ul>`;
}

/** Sendet Formulare mit `data-claim` und zeigt Fehler an, ohne Eingaben zu verlieren. */
export function handleForms(root, status, submit) {
  root.addEventListener('submit', async (event) => {
    const form = event.target.closest('form[data-claim]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try { await submit(form.dataset.claim, new FormData(form), form); }
    catch (error) { status.textContent = error.message; window.scrollTo(0, 0); }
    finally { button.disabled = false; }
  });
}
