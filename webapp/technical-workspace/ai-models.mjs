/** Zugang zu KI-Modellen: Schalter, Monatsbudget, Anbieter und eigener Modellserver. Zugangsdaten nimmt die Seite nie entgegen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText, momentOf } from '../shared/dates.mjs';

const API = '/api/technical';
const dollars = (value) => `${Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${escapeHtml(label)}"><table><thead><tr>${
  head.map((name) => `<th>${escapeHtml(name)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const reason = '<label>Begründung <input name="reason" maxlength="500" required></label>';
const history = (label, head, rows) => rows.length ? `<details><summary>Letzte Änderungen</summary>${table(label, head, rows)}</details>` : '';

export function switchSection({ switches, switch_changes: changes }) {
  const names = Object.fromEntries(switches.map((item) => [item.id, item.name]));
  return `<section class="detail-panel"><h2>Schalter</h2>${switches.map((item) => `<form class="application-form" data-switch="${escapeHtml(item.id)}" data-enable="${!item.enabled}">
    <h3>${escapeHtml(item.name)} <span class="badge">${item.enabled ? 'An' : 'Aus'}</span></h3><p class="panel-copy">${escapeHtml(item.text)}</p>${reason}
    <button class="${item.enabled ? 'filter' : 'primary-button'}">${item.enabled ? 'Ausschalten' : 'Einschalten'}</button></form>`).join('')}
    ${history('Letzte Änderungen der Schalter', ['Geändert', 'Von', 'Schalter', 'Neu', 'Begründung'], changes.map((item) =>
      [escapeHtml(momentOf(item.recorded_at)), escapeHtml(item.actor), escapeHtml(names[item.switch] ?? item.switch), item.enabled ? 'An' : 'Aus', escapeHtml(item.reason)]))}</section>`;
}

export function budgetSection({ limit, spent, limit_changes: changes, highest_limit: highest, can_set_budget: allowed }) {
  return `<section class="detail-panel"><h2>Monatsbudget für externe Anbieter</h2><p>${dollars(spent)} von ${dollars(limit)} in diesem Monat verbraucht oder vorgemerkt.</p>
    <progress class="status-progress" max="${Number(limit) || 1}" value="${Number(limit) ? Math.min(Number(spent), Number(limit)) : 1}" aria-label="Verbrauch des Monatsbudgets"></progress>
    <p class="panel-copy">Vor jeder Anfrage muss auch ihr höchstmöglicher Preis noch hineinpassen, sonst geht sie nicht hinaus. Der Monat richtet sich nach UTC. Die Beträge sind aus Listenpreisen berechnet, maßgeblich ist die Rechnung des Anbieters.</p>
    ${allowed ? `<form class="application-form" data-budget><label>Neue Grenze in US-Dollar <input type="number" name="limit" min="0" max="${Number(highest)}" step="0.01" value="${Number(limit)}" required></label>${reason}
      <button class="primary-button">Grenze speichern</button></form>` : '<p class="panel-copy">Die Grenze ändert nur die Geschäftsleitung.</p>'}
    ${history('Letzte Änderungen des Budgets', ['Geändert', 'Von', 'Grenze', 'Begründung'], changes.map((item) =>
      [escapeHtml(momentOf(item.recorded_at)), escapeHtml(item.actor), dollars(item.month_limit_usd), escapeHtml(item.reason)]))}</section>`;
}

export function providerSection({ providers, checked }) {
  const ready = (item) => item.has_key && item.installed ? 'Eingerichtet' : [!item.has_key && `Zugang fehlt (<code>${escapeHtml(item.access)}</code>)`, !item.installed && 'Paket fehlt (<code>requirements-ai.txt</code>)'].filter(Boolean).join('<br>');
  const price = (value) => Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2 });
  return `<section class="detail-panel"><h2>Externe Anbieter</h2><p class="panel-copy">Schlüssel stehen nur in der Umgebung des Servers. Preise in US-Dollar je Million Tokens für Anfrage und Antwort, geprüft am ${escapeHtml(dayText(checked))}.</p>
    ${table('Externe Anbieter', ['Anbieter', 'Zustand', 'Modelle und Preise'], providers.map((item) => [`${escapeHtml(item.name)}<br><span class="panel-copy">${escapeHtml(item.address)}</span>`, ready(item),
      item.models.map((model) => `${escapeHtml(model.name)}: ${model.prices.map(price).join(' / ')}`).join('<br>')]))}</section>`;
}

export function ownSection({ own }) {
  const text = own.problem || (own.model ? `Eingestellt: ${own.model} (${own.place})` : 'Kein Modellserver eingestellt.');
  return `<section class="detail-panel"><h2>Eigener Modellserver</h2><p>${escapeHtml(text)}</p></section>`;
}

export const modelsPage = (data) => `<div class="page-heading"><h1>KI-Modelle</h1><p>Welche Modelle darf die Anwendung nutzen, und was kosten sie?</p></div>
  <p role="status" aria-live="polite" data-message></p>${switchSection(data)}${budgetSection(data)}${providerSection(data)}${ownSection(data)}`;

function show(root, data, message = '') {
  root.innerHTML = modelsPage(data);
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  const send = (form, path, values, done) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try { show(root, await request(`${API}/${path}`, values(new FormData(form))), done); } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  });
  root.querySelectorAll('[data-switch]').forEach((form) => {
    const enabled = form.dataset.enable === 'true';
    send(form, 'ai-switches', (values) => ({ switch: form.dataset.switch, enabled, reason: values.get('reason') }), enabled ? 'Eingeschaltet.' : 'Ausgeschaltet.');
  });
  root.querySelectorAll('[data-budget]').forEach((form) => send(form, 'ai-budget', (values) => ({ limit: Number(values.get('limit')), reason: values.get('reason') }), 'Grenze gespeichert.'));
}

export async function mountAiModels(root) {
  root.innerHTML = '<div class="notice">KI-Modelle werden geladen …</div>';
  try {
    const data = await request(`${API}/ai-models`);
    if (root.isConnected) show(root, data);
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
