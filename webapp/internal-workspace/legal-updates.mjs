/** Laufende Aktualisierung der Rechtsquellen: Stand je Abruf, Ausfälle und Liste gespeicherter Änderungen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { decisionHref, pagedList, pager } from './legal-decisions.mjs';
import { positionHref } from './legal-positions.mjs';
import { dayOf, momentOf } from '../shared/dates.mjs';

const API = '/api/internal/legal';
const HREF = '#/legal/aktualisierung';
const day = (value) => escapeHtml(dayOf(value || ''));
const badge = (state) => `<span class="badge legal-feed-${escapeHtml(state.code)}">${escapeHtml(state.label)}</span>`;
const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${label}"><table><thead><tr>${
  head.map((title) => `<th>${title}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;

/** Kurzfassung für die Startseite der Rechtsdatenbank. */
export function updateOverview(feeds) {
  const wrong = feeds.filter((feed) => feed.state.code !== 'ok');
  return `<section class="detail-panel"><h2>Aktualisierung</h2><p>${wrong.length ? `${feeds.length - wrong.length} von ${feeds.length} Abrufen sind aktuell.` : 'Alle Abrufe sind aktuell.'}</p>
    ${wrong.map((feed) => `<p>${badge(feed.state)} ${escapeHtml(feed.label)}</p>`).join('')}<p><a href="${HREF}">Änderungen, Ausfälle und Lücken ansehen</a></p></section>`;
}

function result({ last, state }) {
  if (!last) return '–';
  const counts = `${Number(last.added)} neu, ${Number(last.changed)} geändert${last.withdrawn ? `, ${Number(last.withdrawn)} zurückgezogen` : ''}`;
  const open = last.open_documents ? `<br><strong>${last.open_documents === 1 ? '1 Dokument offen' : `${Number(last.open_documents)} von ${Number(last.found)} Dokumenten offen`}</strong>` : '';
  const detail = last.detail && state.code !== 'ok' ? `<details><summary>Meldung</summary><p>${escapeHtml(last.detail)}</p></details>` : '';
  return `${last.result === 'failed' ? 'Gescheitert' : counts}${open}${detail}`;
}

export function statusSection({ feeds, automatic }) {
  const rows = feeds.map((feed) => `<tr><td>${escapeHtml(feed.label)}<br><span class="panel-copy">${escapeHtml(feed.provider)}</span></td><td>${badge(feed.state)}${feed.activity ? `<br><span class="badge">${feed.activity === 'running' ? 'Läuft gerade' : 'Wartet'}</span>` : ''}</td>
    <td>${feed.last ? day(feed.last.recorded_at) : '–'}</td><td>${feed.completed_at ? day(feed.completed_at) : '–'}</td><td>${result(feed)}</td></tr>`);
  return `<section class="detail-panel"><h2>Stand der Abrufe</h2><p class="panel-copy">${automatic ? 'Der Server gleicht jede Quelle einmal täglich ab, solange er läuft. Eine gestörte Quelle hält die anderen nicht auf.'
    : 'Der automatische Abruf ist abgeschaltet.'}</p>
    ${table('Stand der Abrufe', ['Abruf', 'Zustand', 'Letzter Lauf', 'Zuletzt vollständig', 'Ergebnis'], rows)}</section>`;
}

/** Abrufe je Minute je Quelle, nur für die Rolle legal. */
export function rateSection({ feeds, can_start: allowed, rate_changes: changes = [] }) {
  if (!allowed) return '';
  const rows = feeds.map((feed) => `<tr><td>${escapeHtml(feed.label)}</td><td><input type="number" name="${escapeHtml(feed.id)}" min="1" max="${Number(feed.rate.max)}" step="1" required
    value="${Number(feed.rate.per_minute)}" aria-label="Abrufe je Minute: ${escapeHtml(feed.label)}"></td><td>${Number(feed.rate.default)}</td><td>${Number(feed.rate.max)}</td></tr>`);
  const history = changes.length ? `<details><summary>Letzte Änderungen</summary>${table('Letzte Änderungen der Abfrageraten', ['Geändert', 'Von', 'Quelle', 'Abrufe je Minute'], changes.map((item) =>
    `<tr><td>${escapeHtml(momentOf(item.recorded_at))}</td><td>${escapeHtml(item.actor)}</td><td>${escapeHtml(item.label)}</td><td>${Number(item.per_minute)}</td></tr>`))}</details>` : '';
  return `<section class="detail-panel"><h2>Abfragerate</h2><p class="panel-copy">Höchstzahl der Abrufe je Minute und Quelle. Eine Änderung gilt ab dem nächsten Lauf, ein laufender Abruf behält seinen Wert.</p>
    <form class="application-form" data-rates>${table('Abfragerate je Quelle', ['Quelle', 'Abrufe je Minute', 'Standard', 'Höchstens'], rows)}
    <button class="primary-button">Raten speichern</button></form>${history}</section>`;
}

/** Nur die geänderten Werte der Felder. */
export const changedRates = (inputs) => Object.fromEntries([...inputs].filter((input) => input.value !== input.defaultValue).map((input) => [input.name, Number(input.value)]));

/** Auswahl und Start, nur für die Rolle legal. */
export function startSection({ feeds, can_start: allowed }) {
  if (!allowed) return '';
  const open = feeds.filter((feed) => feed.ran_today && feed.last?.open_documents);
  return `<section class="detail-panel"><h2>Abruf starten</h2><p class="panel-copy">Der Abruf läuft im Hintergrund und kann mehrere Minuten dauern. Je Anbieter läuft höchstens einer. Er holt neue und geänderte Texte der angebundenen Quellen.</p>
    <form class="application-form" data-start><fieldset><legend>Quellen</legend>${feeds.map((feed) => `<label><input type="checkbox" name="feeds" value="${escapeHtml(feed.id)}"${feed.activity ? ' disabled' : ''}> ${escapeHtml(feed.label)}</label>`).join('')}</fieldset>
    ${open.map((feed) => `<p class="panel-copy">${escapeHtml(feed.label)}: Der heutige Lauf ließ ${Number(feed.last.open_documents)} Dokumente offen. Begrenzt der Anbieter die Abrufe, bringt ein weiterer Start am selben Tag kaum mehr.</p>`).join('')}
    <button class="primary-button">Abruf starten</button></form></section>`;
}

export function orderSection(orders = []) {
  if (!orders.length) return '';
  const cell = (feed) => `${escapeHtml(feed.label)}: ${escapeHtml(feed.state.label)}${feed.result && feed.result !== 'failed' ? `, ${Number(feed.added)} neu, ${Number(feed.changed)} geändert${
    feed.open_documents ? `, ${Number(feed.open_documents)} offen` : ''}` : ''}`;
  return `<section class="detail-panel"><h2>Von Hand gestartet</h2>${table('Von Hand gestartete Abrufe', ['Gestartet', 'Von', 'Ergebnis'], orders.map((order) =>
    `<tr><td>${escapeHtml(momentOf(order.recorded_at))}</td><td>${escapeHtml(order.actor)}</td><td>${order.feeds.map(cell).join('<br>')}</td></tr>`))}
    <button type="button" class="filter" data-reload>Stand aktualisieren</button></section>`;
}

export function outageSection({ feeds }) {
  const affected = feeds.filter((feed) => feed.outages.length);
  return `<section class="detail-panel"><h2>Ausfälle</h2>${affected.length ? affected.map((feed) => `<h3>${escapeHtml(feed.label)}</h3><ul>${feed.outages.map((gap) =>
    `<li>${gap.until ? `Vom ${day(gap.since)} bis ${day(gap.until)} kein erfolgreicher Lauf` : `Seit ${day(gap.since)} kein erfolgreicher Lauf`}</li>`).join('')}</ul>
    <p class="panel-copy">${escapeHtml(feed.catch_up)}</p>`).join('') : '<p>Keine Unterbrechung von mehr als einem Tag bekannt.</p>'}</section>`;
}

const link = (item) => ({ act: `#/legal/${encodeURIComponent(item.id)}`, decision: decisionHref(item.id), position: positionHref(item.id), adoption: positionHref('uebernahmen') })[item.type];

export function changeList({ changes, total, page, size }) {
  if (!changes.length) return '<p>Keine Änderungen für diese Auswahl.</p>';
  const rows = changes.map((item) => `<tr><td>${day(item.recorded_at)}</td><td><span class="badge legal-change-${escapeHtml(item.change.code)}">${escapeHtml(item.change.label)}</span></td>
    <td><a href="${link(item)}">${escapeHtml(item.name)}</a><br><span class="panel-copy">${escapeHtml(item.source)} · ${escapeHtml(item.kind)}</span></td><td>${day(item.dated)}</td></tr>`);
  return `<p class="panel-copy">${total === 1 ? '1 Änderung' : `${Number(total)} Änderungen`}</p>${table('Änderungen', ['Gespeichert', 'Art', 'Dokument', 'Datum des Dokuments'], rows)}${pager(total, page, size)}`;
}

export function daySection(days) {
  if (!days.length) return '';
  const rows = days.map((item) => `<tr><td><button type="button" class="filter" data-day="${day(item.day)}">${day(item.day)}</button></td><td>${Number(item.new)}</td><td>${Number(item.changed)}</td><td>${Number(item.withdrawn)}</td></tr>`);
  return table('Änderungen je Tag', ['Tag', 'Neu', 'Geändert', 'Zurückgezogen'], rows);
}

const select = (name, label, options) => `<label>${label} <select name="${name}"><option value="">Alle</option>${Object.entries(options).map(([value, text]) =>
  `<option value="${escapeHtml(value)}">${escapeHtml(text)}</option>`).join('')}</select></label>`;

export function updatesPage(data, filters) {
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Aktualisierung</h1>
    <p>Neue und geänderte Rechtsquellen, dazu Ausfälle und Lücken der Abrufe.</p></div><p role="status" aria-live="polite" data-message></p>${statusSection(data)}${startSection(data)}${rateSection(data)}${orderSection(data.orders)}${outageSection(data)}
    <section class="detail-panel"><h2>Änderungen</h2><p class="panel-copy">Auch der erste Abruf einer Quelle zählt als neu. Als geändert gilt auch ein nachgeladener oder besser zerlegter Wortlaut.</p>
      ${daySection(data.days)}<form class="application-form" data-changes>${select('source', 'Quelle', filters.source)}${select('change', 'Art', filters.change)}
      <label>Tag <input type="date" name="day"></label><button class="primary-button" type="submit">Anzeigen</button></form><div data-list aria-live="polite"></div></section>`;
}

export async function mountUpdates(root, setTitle, message = '') {
  const [data, { filters }] = await Promise.all([request(`${API}/updates`), request(`${API}/changes`)]);
  if (!root.isConnected) return;
  root.innerHTML = updatesPage(data, filters);
  setTitle('Aktualisierung');
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  root.querySelector('[data-reload]')?.addEventListener('click', async () => {
    try { await mountUpdates(root, setTitle, 'Stand aktualisiert.'); } catch (error) { status.textContent = error.message; }
  });
  root.querySelector('[data-start]')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button'), feeds = new FormData(event.target).getAll('feeds');
    button.disabled = true;
    try {
      if (!feeds.length) throw new Error('Bitte mindestens eine Quelle wählen.');
      await request(`${API}/updates`, { feeds });
      await mountUpdates(root, setTitle, 'Abruf gestartet.');
    } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  });
  root.querySelector('[data-rates]')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button'), rates = changedRates(event.target.querySelectorAll('input'));
    button.disabled = true;
    try {
      if (!Object.keys(rates).length) throw new Error('Es ist nichts geändert.');
      await request(`${API}/fetch-rates`, { rates });
      await mountUpdates(root, setTitle, 'Abfrageraten gespeichert.');
    } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  });
  const form = root.querySelector('[data-changes]');
  const show = pagedList(root.querySelector('[data-list]'), (page) => `${API}/changes?${new URLSearchParams({ ...Object.fromEntries(new FormData(form)), page })}`,
    'Die Änderungen konnten nicht geladen werden.', changeList);
  form.addEventListener('submit', (event) => { event.preventDefault(); show(1); });
  root.querySelectorAll('[data-day]').forEach((button) => button.addEventListener('click', () => {
    form.elements.day.value = button.dataset.day;
    show(1).then(() => form.scrollIntoView({ block: 'nearest' }));
  }));
  show(1);
}
