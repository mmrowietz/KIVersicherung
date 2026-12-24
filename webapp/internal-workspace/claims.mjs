/** Schäden in der internen Steuerung: erfassen, Vertragszuordnung prüfen und Notizen führen. */
import { claimHeading, coverageText, escapeHtml, handleForms, handleItems, itemBodies, itemForm, itemList, kindOptions, outcomeText, reportBody, reportForm, request, statementList, supplementForm, today } from '../shared/claims.mjs';

const BASE = '/api/internal/claims';
const policyField = '<label>Policen-ID <input name="policy_id" required autocomplete="off"></label>';

export function claimRows(claims, total) {
  if (!claims.length) return '<p>Kein Schaden gefunden.</p>';
  return claims.map((claim) => `<article class="application-card"><h3>${escapeHtml(claimHeading(claim))}</h3>
    <p>${escapeHtml(`Police ${claim.policy_id} · ${outcomeText(claim)}`)}</p>
    <button type="button" class="filter" data-open="${escapeHtml(claim.id)}">Schaden öffnen</button></article>`).join('')
    + (total > claims.length ? `<p>${total - claims.length} weitere Schäden. Bitte die Suche eingrenzen.</p>` : '');
}

function assignmentText(item) {
  return [`${item.recorded_at.slice(0, 10)} von ${item.recorded_by}`, `Police ${item.policy_id}`, `Schadentag ${item.occurred_on}`,
    item.reason && `Begründung: ${item.reason}`].filter(Boolean).join(' · ');
}

const assessmentText = (item) => `Nr. ${item.position}, ${item.damage_label}, Tarif ${item.product_version}: ${coverageText(item)}`;

function internalItem(item) {
  return (item.coverage_limit ? `<br>${escapeHtml(`Leistungsgrenze ${item.coverage_limit} ${item.currency}, Tarif ${item.product_version}`)}` : '')
    + (item.changed ? `<div class="notice">${escapeHtml(`Der Vertragsstand weicht inzwischen ab. Heute gilt: ${coverageText(item.changed)} Tarif ${item.changed.product_version}.`)}
      Bitte die Zuordnung prüfen und mit Begründung neu speichern.</div>` : '');
}

export function claimView(claim, kinds) {
  const list = (items, empty) => items.length ? `<ul>${items.join('')}</ul>` : `<p>${empty}</p>`;
  return `<button type="button" class="filter" data-close>Zur Liste</button>
    <h2>${escapeHtml(claimHeading(claim))}</h2>
    <p>${escapeHtml(`Kunde: ${claim.customer_name} · Police ${claim.policy_id} · ${claim.channel === 'customer' ? 'im Portal gemeldet' : 'intern erfasst'}`)}</p>
    <p>${escapeHtml(outcomeText(claim))}</p>
    <h3>Teilschäden</h3>${itemList(claim.items, internalItem)}${itemForm(kinds)}
    <h3>Angaben des Kunden</h3>${statementList(claim.statements)}${supplementForm}
    <h3>Vertragszuordnung</h3>${list(claim.assignments.map((item) => `<li>${escapeHtml(assignmentText(item))}<ul>${
    item.items.map((entry) => `<li>${escapeHtml(assessmentText(entry))}</li>`).join('')}</ul></li>`))}
    <form class="application-form" data-claim="assignment">
      <label>Vertrag <select name="policy_id" required>${claim.policies.map((id) =>
    `<option${id === claim.policy_id ? ' selected' : ''}>${escapeHtml(id)}</option>`).join('')}</select></label>
      <label>Schadentag <input name="occurred_on" type="date" max="${today()}" value="${escapeHtml(claim.occurred_on)}" required></label>
      ${claim.items.map((item) => `<label>Schadenart Nr. ${Number(item.position)} <select name="kind-${Number(item.position)}" required>${
    kindOptions(kinds, item.damage_kind)}</select></label>`).join('')}
      <label>Begründung <input name="reason" maxlength="200" required></label>
      <button class="primary-button">Zuordnung speichern</button></form>
    <h3>Interne Notizen</h3><p>Für Kunden nicht sichtbar.</p>${list(claim.notes.map((item) =>
    `<li>${escapeHtml(`${item.recorded_at.slice(0, 10)} von ${item.recorded_by}: `)}<span class="claim-text">${escapeHtml(item.content)}</span></li>`), 'Noch keine Notiz.')}
    <form class="application-form" data-claim="notes"><label>Notiz <textarea name="text" rows="3" maxlength="4000" required></textarea></label>
      <button class="primary-button">Notiz speichern</button></form>`;
}

export function claimBody(action, form) {
  if (action === 'report') return reportBody(form);
  if (action === 'items') return itemBodies(form)[0];
  const values = Object.fromEntries(form);
  if (action !== 'assignment') return values;
  const entries = Object.entries(values);
  return { ...Object.fromEntries(entries.filter(([name]) => !name.startsWith('kind-'))),
    damage_kinds: Object.fromEntries(entries.filter(([name]) => name.startsWith('kind-')).map(([name, value]) => [name.slice(5), value])) };
}

const messages = { items: 'Teilschaden gespeichert.', statements: 'Ergänzung gespeichert.', notes: 'Notiz gespeichert.', assignment: 'Zuordnung gespeichert.' };

export async function mountClaims(root) {
  root.innerHTML = `<div class="page-heading"><h1>Schäden</h1><p>Meldungen erfassen und dem Vertrag am Schadentag zuordnen.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-claim-view hidden></section>
    <div data-overview><section class="detail-panel"><h2>Gemeldete Schäden</h2>
      <form class="application-form" data-claim="search"><label>Schadennummer oder Policen-ID <input name="search" maxlength="200"></label>
        <button class="filter">Suchen</button></form><div data-list></div></section>
      <section class="detail-panel"><h2>Schaden erfassen</h2><p>Der Schaden gehört dem Versicherungsnehmer am Schadentag.</p><div data-report></div></section></div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-claim-view]'), overview = find('[data-overview]');
  let kinds = [], current = null, search = '';

  async function load() {
    const result = await request(BASE + (search ? '?search=' + encodeURIComponent(search) : ''));
    kinds = result.damage_kinds;
    find('[data-list]').innerHTML = claimRows(result.claims, result.total);
  }
  function show(claim) {
    current = claim;
    view.hidden = !claim;
    overview.hidden = Boolean(claim);
    view.innerHTML = claim ? claimView(claim, kinds) : '';
    window.scrollTo(0, 0);
  }

  root.addEventListener('click', async (event) => {
    const open = event.target.closest('[data-open]');
    if (!open && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (open) show((await request(`${BASE}/${open.dataset.open}`)).claim);
      else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; }
  });
  handleItems(root, () => kinds);
  handleForms(root, status, async (action, form, element) => {
    if (action === 'search') { search = form.get('search').trim(); status.textContent = ''; await load(); return; }
    const { claim } = await request(action === 'report' ? BASE : `${BASE}/${current.id}/${action}`,
      claimBody(action, form));
    if (action === 'report') { element.reset(); element.querySelectorAll('[data-item]:not(:first-child)').forEach((item) => item.remove()); }
    show(claim);
    status.textContent = messages[action] || `Schaden ${claim.number} erfasst.`;
  });
  try {
    await load();
    find('[data-report]').innerHTML = reportForm(kinds, policyField);
  } catch (error) { status.textContent = error.message; }
}
