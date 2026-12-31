/** Zugang zu KI-Modellen: Anwendungen mit ihrem Modell, Schalter, Monatsbudget, Wege und Messungen. Zugangsdaten nimmt die Seite nie entgegen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText, momentOf } from '../shared/dates.mjs';
import { crossTestSection } from '../shared/cross-tests.mjs';
import { benchmarkSection, dollars, measurementSection } from '../shared/model-measurements.mjs';

const API = '/api/technical';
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

const NONE = '';
const choiceId = (item) => JSON.stringify([item.path, item.model]);

/** Ein gesperrtes Modell liefert das Formular als ``null``. Das darf die Zuordnung nicht still beenden. */
export function chosenModel(value) {
  if (value === null) throw new Error('Das ausgewählte Modell ist gesperrt. Bitte ein anderes oder „Kein Modell“ wählen.');
  const [path, model] = value ? JSON.parse(value) : ['', ''];
  return { path, model };
}

function applicationForm(item) {
  if (item.measuring) return `<article class="application-card"><h3>${escapeHtml(item.name)}</h3><p>${escapeHtml(item.state)}</p><p class="panel-copy">Daten: ${escapeHtml(item.data_class)}</p></article>`;
  const current = item.assigned ? choiceId(item.assigned) : NONE;
  const options = item.choices.map((choice) => { const blocked = choice.obstacles.length > 0, id = choiceId(choice);
    return `<option value="${escapeHtml(id)}"${id === current ? ' selected' : ''}${blocked ? ' disabled' : ''}>${escapeHtml(`${choice.model} (${choice.path_name})${blocked ? ', gesperrt' : ''}`)}</option>`; }).join('');
  const locked = item.choices.filter((choice) => choice.obstacles.length);
  return `<article class="application-card"><h3>${escapeHtml(item.name)} <span class="badge">${item.ready ? 'Bereit' : 'Ruht'}</span></h3>
    <p>${item.assigned ? `Modell: ${escapeHtml(item.assigned.model)} (${escapeHtml(item.assigned.path_name)})` : 'Kein Modell zugeordnet'}</p>${item.ready || !item.assigned ? '' : `<p>${escapeHtml(item.state)}</p>`}
    <p class="panel-copy">Daten: ${escapeHtml(item.data_class)}</p>
    <form class="application-form" data-assign="${escapeHtml(item.id)}"><label>Modell <select name="choice"><option value="">Kein Modell</option>${options}</select></label>${reason}<button class="primary-button">Zuordnen</button></form>
    ${locked.length ? `<details><summary>Gesperrte Modelle (${locked.length})</summary>${table(`Gesperrte Modelle für ${item.name}`, ['Modell', 'Weg', 'Gründe'], locked.map((choice) =>
      [escapeHtml(choice.model), escapeHtml(choice.path_name), choice.obstacles.map(escapeHtml).join('<br>')]))}</details>` : ''}</article>`;
}

export function applicationSection({ applications, assignment_changes: changes, names }) {
  return `<section class="detail-panel"><h2>Anwendungen</h2><p class="panel-copy">Eine Anwendung arbeitet nur mit dem Modell, das ihr zugeordnet ist. Wählbar sind Modelle, die gemessen und von der zuständigen Rolle freigegeben sind.</p>${applications.map(applicationForm).join('')}
    ${history('Letzte Zuordnungen', ['Geändert', 'Von', 'Anwendung', 'Modell', 'Begründung'], changes.map((item) => [escapeHtml(momentOf(item.recorded_at)), escapeHtml(item.actor),
      escapeHtml(names[item.application] ?? item.application), item.model ? `${escapeHtml(item.model)}<br><span class="panel-copy">${escapeHtml(names[item.path] ?? item.path)}</span>` : 'Kein Modell', escapeHtml(item.reason)]))}</section>`;
}

export function costSection({ costs, names }) {
  return `<section class="detail-panel"><h2>Nutzung in diesem Monat</h2>${costs.length ? table('Nutzung je Anwendung und Weg', ['Anwendung', 'Weg', 'Anfragen', 'Kosten'], costs.map((item) =>
    [escapeHtml(names[item.application] ?? item.application), escapeHtml(names[item.path] ?? item.path), Number(item.calls).toLocaleString('de-DE'), item.cost_usd === null ? 'Eigener Betrieb' : dollars(item.cost_usd)]))
    : '<p>In diesem Monat ging noch keine Anfrage hinaus.</p>'}</section>`;
}

export function pathSection({ paths, providers, checked, paths_checked: seen, own }) {
  const price = (value) => Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2 });
  const outside = (path) => { const item = providers.find((provider) => provider.id === path.id);
    const ready = item.has_key && item.installed ? 'Eingerichtet' : [!item.has_key && `Zugang fehlt (<code>${escapeHtml(item.access)}</code>)`, !item.installed && 'Paket fehlt (<code>requirements-ai.txt</code>)'].filter(Boolean).join('<br>');
    return [`${escapeHtml(path.name)}<br><span class="panel-copy">${escapeHtml(item.address)}</span>`, ready, `${escapeHtml(path.state.label)}${path.state.id === 'released' ? ` bis ${escapeHtml(dayText(path.review.valid_until))}` : ''}`,
      `${escapeHtml(path.region)}<br><span class="panel-copy">Aufbewahrung: ${escapeHtml(path.retention)}</span>`, item.models.map((model) => `${escapeHtml(model.name)}: ${model.prices.map(price).join(' / ')}`).join('<br>'),
      path.notes.map(escapeHtml).join('<br>')]; };
  const server = own.problem || (own.model ? `Eingestellt: ${own.model} (${own.place})` : 'Kein Modellserver eingestellt.');
  return `<section class="detail-panel"><h2>Wege</h2><h3>Eigener Modellserver</h3><p>${escapeHtml(server)}</p><h3>Externe Anbieter</h3>
    <p class="panel-copy">Schlüssel stehen nur in der Umgebung des Servers. Preise in US-Dollar je Million Tokens für Anfrage und Antwort, geprüft am ${escapeHtml(dayText(checked))}. Region, Aufbewahrung und Hinweise geprüft am ${escapeHtml(dayText(seen))}.
      Interne Angaben gibt die Rolle legal in der Rechtsdatenbank unter <a href="/intern#/legal/ki-wege">KI-Wege</a> frei.</p>
    ${table('Externe Anbieter', ['Weg', 'Zugang', 'Interne Angaben', 'Region', 'Modelle und Preise', 'Offene Fragen und Einschränkungen'], paths.filter((path) => path.place === 'external').map(outside))}</section>`;
}

export const modelsPage = (data) => `<div class="page-heading"><h1>KI-Modelle</h1><p>Welche Anwendung nutzt welches Modell, und was kostet es?</p></div>
  <p role="status" aria-live="polite" data-message></p>${switchSection(data)}${applicationSection(data)}${budgetSection(data)}${costSection(data)}${pathSection(data)}${measurementSection(data.measurements)}${benchmarkSection(data.benchmarks, data.names)}${data.cross ? crossTestSection(data.cross) : ''}`;

/** Zugang und Läufe stammen aus zwei Schnittstellen. */
const load = async () => { const [data, cross] = await Promise.all([request(`${API}/ai-models`), request(`${API}/cross-tests`)]); return { ...data, cross }; };

function show(root, data, message = '') {
  root.innerHTML = modelsPage(data);
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  const send = (form, path, values, done) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try { await request(`${API}/${path}`, values(new FormData(form))); show(root, await load(), done); } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  });
  root.querySelectorAll('[data-switch]').forEach((form) => {
    const enabled = form.dataset.enable === 'true';
    send(form, 'ai-switches', (values) => ({ switch: form.dataset.switch, enabled, reason: values.get('reason') }), enabled ? 'Eingeschaltet.' : 'Ausgeschaltet.');
  });
  root.querySelectorAll('[data-assign]').forEach((form) => send(form, 'ai-assignments', (values) => {
    return { application: form.dataset.assign, ...chosenModel(values.get('choice')), reason: values.get('reason') };
  }, 'Zuordnung gespeichert.'));
  root.querySelectorAll('[data-measurement]').forEach((form) => send(form, 'ai-measurements', (values) => ({
    application: values.get('application'), ...chosenModel(values.get('choice') || null), max_cost: Number(values.get('max_cost')),
  }), 'Messung gestartet. Die Seite neu laden zeigt den Fortschritt.'));
  root.querySelectorAll('[data-cross-test]').forEach((form) => send(form, 'cross-tests', (values) => ({
    area: values.get('area'), models: values.getAll('model').map((value) => JSON.parse(value)), max_cost: Number(values.get('max_cost')),
  }), 'Lauf gestartet. Die Seite neu laden zeigt den Fortschritt.'));
  root.querySelectorAll('[data-resume-run]').forEach((button) => button.addEventListener('click', async () => {
    button.disabled = true;
    try { await request(`${API}/cross-tests/${button.dataset.resumeRun}/resume`, {}); show(root, await load(), 'Lauf fortgesetzt.'); } catch (error) { status.textContent = error.message; button.disabled = false; }
  }));
  root.querySelectorAll('[data-budget]').forEach((form) => send(form, 'ai-budget', (values) => ({ limit: Number(values.get('limit')), reason: values.get('reason') }), 'Grenze gespeichert.'));
}

export async function mountAiModels(root) {
  root.innerHTML = '<div class="notice">KI-Modelle werden geladen …</div>';
  try {
    const data = await load();
    if (root.isConnected) show(root, data);
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
