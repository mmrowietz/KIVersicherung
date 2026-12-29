/** Gemeinsame Bausteine für Schäden im Kundenportal und in der internen Steuerung. */
import { dayOf, today } from './dates.mjs';
export const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || 'Anfrage fehlgeschlagen.'), { confirmationRequired: result.confirmation_required });
  return result;
}

export const kindOptions = (kinds, selected) => kinds.map((kind) =>
  `<option value="${escapeHtml(kind.code)}"${kind.code === selected ? ' selected' : ''}>${escapeHtml(kind.label)}</option>`).join('');

const itemFields = (kinds) => `<label>Schadenart <select name="damage_kind" required>${kindOptions(kinds)}</select></label>
    <label>Was wurde beschädigt oder wer verletzt? <input name="item_description" maxlength="1000" required></label>
    <label>Geschädigte Person (optional) <input name="claimant" maxlength="200"></label>
    <label>Geschätzte Höhe in EUR (optional) <input name="estimated_amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?"></label>`;

export const itemFieldset = (kinds, removable) => `<fieldset data-item><legend>Teilschaden</legend>${itemFields(kinds)}
    ${removable ? '<button data-element="portal.claim.remove_item" type="button" class="filter" data-remove-item>Entfernen</button>' : ''}</fieldset>`;

/** `extra` ergänzt im Portal die Einwilligung. `policyField` ist die Auswahl eigener Verträge im Portal oder ein Eingabefeld für die Policen-ID. */
export function reportForm(kinds, policyField, extra = '') {
  return `<form data-element="portal.claim.report_form" class="application-form" data-claim="report">${policyField}
    <label>Schadentag <input name="occurred_on" type="date" max="${today()}" required></label>
    <label>Ort (optional) <input name="location" maxlength="200"></label>
    <label>Was ist passiert? <textarea name="description" rows="4" maxlength="4000" required></textarea></label>
    <div data-items>${itemFieldset(kinds, false)}</div>
    <button data-element="portal.claim.add_item" type="button" class="filter" data-add-item>Weiteren Teilschaden hinzufügen</button>${extra}
    <button type="submit" class="primary-button">Schaden melden</button></form>`;
}

export const itemForm = (kinds) => `<details><summary>Weiteren Teilschaden melden</summary>
  <form data-element="portal.claim.item_form" class="application-form" data-claim="items">${itemFields(kinds)}<button class="primary-button">Teilschaden speichern</button></form></details>`;

/** Angaben je Teilschaden. Ein Formular liefert je Feld so viele Werte, wie es Teilschäden enthält. */
export function itemBodies(form) {
  const values = (name) => form.getAll(name).map((value) => value.trim());
  const [descriptions, claimants, amounts] = ['item_description', 'claimant', 'estimated_amount'].map(values);
  return values('damage_kind').map((kind, index) => ({ damage_kind: kind, description: descriptions[index],
    ...(claimants[index] && { claimant: claimants[index] }),
    ...(amounts[index] && { estimated_amount: amounts[index].replace(',', '.') }) }));
}

export function reportBody(form) {
  const location = (form.get('location') || '').trim();
  return { ...Object.fromEntries(['policy_id', 'occurred_on', 'description'].map((name) => [name, form.get(name)])),
    ...(location && { location }), items: itemBodies(form) };
}

export const supplementForm = `<form data-element="portal.claim.supplement_form" class="application-form" data-claim="statements">
  <label>Angaben ergänzen <textarea name="description" rows="3" maxlength="4000" required></textarea></label>
  <button class="primary-button">Ergänzung speichern</button></form>`;

export const claimHeading = (claim) =>
  `${claim.number} · Schaden vom ${claim.occurred_on} · ${claim.status_label}`;

const outcomes = { insured: 'Versichert', partly_insured: 'Teilweise versichert', not_insured: 'Nicht versichert' };
export const outcomeText = (claim) =>
  `${outcomes[claim.outcome]}, ${claim.items.length === 1 ? '1 Teilschaden' : claim.items.length + ' Teilschäden'}`;
export const coverageText = (item) => `${outcomes[item.outcome]}: ${item.decision_reason}`;

export const decisionText = (entry) =>
  `${entry.label}${entry.amount ? `, ${entry.amount} ${entry.currency}` : ''}: ${entry.reason}`;

/** Beträge kommen als Text mit zwei Nachkommastellen. */
export const isPositive = (amount) => Number(amount) > 0;

function moneyText(item) {
  const currency = item.decision?.currency || item.currency || 'EUR';
  return [['Gezahlt', item.paid], ['Rückforderung', item.reclaim], ['Auf Rückforderung verzichtet', item.waived]].filter(([, amount]) => isPositive(amount))
    .map(([label, amount]) => `<br>${escapeHtml(`${label}: ${amount} ${currency}`)}`).join('');
}

/** `extra` ergänzt je Teilschaden interne Angaben als HTML. */
export function itemList(items, extra = () => '') {
  return `<ol>${items.map((item) => `<li value="${Number(item.position)}"><strong>${escapeHtml(item.damage_label)}</strong>: <span class="claim-text">${escapeHtml(item.description)}</span>${
    [['Geschädigt', item.claimant], ['Geschätzte Höhe', item.estimated_amount && item.estimated_amount + ' EUR']]
      .filter(([, value]) => value).map(([label, value]) => `<br>${label}: ${escapeHtml(value)}`).join('')}
    <br>${escapeHtml(coverageText(item))}${
    item.decision ? `<br><strong>Entscheidung vom ${escapeHtml(dayOf(item.decision.recorded_at))}</strong>: <span class="claim-text">${escapeHtml(decisionText(item.decision))}</span>` : ''}${
    item.advance ? `<br>${escapeHtml(`Abschlag vom ${dayOf(item.advance.recorded_at)}: ${item.advance.amount} ${item.advance.currency}. Die Entscheidung folgt.`)}` : ''}${moneyText(item)}${extra(item)}</li>`).join('')}</ol>`;
}

export function statementList(statements) {
  return `<ul>${statements.map((item) => `<li><strong>${item.kind === 'report' ? 'Meldung' : 'Ergänzung'} vom ${escapeHtml(dayOf(item.recorded_at))}${
    item.channel === 'internal' ? ', vom Versicherer erfasst' : ''}</strong><br><span class="claim-text">${escapeHtml(item.description)}</span>${
    item.location ? `<br>Ort: ${escapeHtml(item.location)}` : ''}</li>`).join('')}</ul>`;
}

/** Teilschäden im Meldeformular hinzufügen und entfernen. */
export function handleItems(root, kinds) {
  root.addEventListener('click', (event) => {
    if (event.target.closest('[data-add-item]')) {
      event.target.closest('form').querySelector('[data-items]').insertAdjacentHTML('beforeend', itemFieldset(kinds(), true));
    }
    event.target.closest('[data-remove-item]')?.closest('[data-item]').remove();
  });
}

/** Sendet Formulare mit `data-claim` und zeigt Fehler an, ohne Eingaben zu verlieren. */
export function handleForms(root, status, submit) {
  root.addEventListener('submit', async (event) => {
    const form = event.target.closest('form[data-claim]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('[type="submit"], button:not([type])');
    button.disabled = true;
    try { await submit(form.dataset.claim, new FormData(form), form); }
    catch (error) { status.textContent = error.message; window.scrollTo(0, 0); }
    finally { button.disabled = false; }
  });
}
