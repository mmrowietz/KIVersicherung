/** Interpretationen einer Vorschrift: Leitsätze der Gerichte, eigene Aussagen mit Belegen, Freigabe und Übersicht. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { decisionHref, pager } from './legal-decisions.mjs';
import { agentPanel, authorText, orderAgent } from './legal-agent.mjs';
import { NOT_REVIEWED, positionHref } from './legal-positions.mjs';

const API = '/api/internal/legal';
const PAGE = '#/legal/interpretationen';
const OPEN = ['proposed', 'released', 'recheck'];
const day = (value) => escapeHtml(dayOf(value));
const lines = (text) => text.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('');
export const stateBadge = (state) => `<span class="badge legal-interpretation-${escapeHtml(state.id)}">${escapeHtml(state.label)}</span>`;
const sourceHref = (item) => (item.source === 'position' ? positionHref(item.id) : decisionHref(item.id));
export const reasonLines = (item) => item.reasons.map((reason) => `<p><span class="badge legal-unclear">Prüfen</span> ${escapeHtml(reason)}</p>`).join('');

export function evidenceItem(item) {
  return `<li><strong>${escapeHtml(item.direction.label)}</strong>: <a href="${sourceHref(item)}">${escapeHtml(item.name)}</a>${item.place_label ? `, ${escapeHtml(item.place_label)}` : ''}${
    item.quote === null ? '<p>Der Wortlaut ist mit dem Rückruf der Quelle gelöscht.</p>' : `<blockquote class="legal-quote" lang="${escapeHtml(item.language)}">${lines(item.quote)}</blockquote>`}${
    item.cites ? '' : '<p class="panel-copy">Die Quelle nennt diese Vorschrift nicht erkennbar.</p>'}</li>`;
}

export function versionCard(item, canDecide) {
  const open = OPEN.includes(item.state.id), known = item.state.id === 'released';
  const decided = item.decisions.map((entry) => `${entry.outcome === 'released' ? 'Freigegeben' : 'Abgelehnt'} von ${escapeHtml(entry.actor)} am ${day(entry.recorded_at)}${
    entry.reason ? `: ${escapeHtml(entry.reason)}` : ''}`).join('. ');
  const release = open && !known && !item.broken
    ? `<button class="primary-button" type="button" data-release="${Number(item.id)}">${item.state.id === 'recheck' ? 'Unverändert bestätigen' : 'Freigeben'}</button>` : '';
  const reject = `<details><summary>Ablehnen</summary><form class="application-form" data-reject="${Number(item.id)}"><label>Begründung <textarea name="reason" rows="2" minlength="10" maxlength="2000" required></textarea></label>
    <button class="secondary-button">Ablehnen</button></form></details>`;
  return `<article class="legal-decision"><p>${stateBadge(item.state)} ${open ? NOT_REVIEWED : ''}</p>${lines(item.statement)}${reasonLines(item)}
    <details${item.state.id === 'proposed' || item.state.id === 'recheck' ? ' open' : ''}><summary>Begründung und Belege (${item.evidence.length})</summary>${lines(item.reasoning)}<ul class="legal-cited">${item.evidence.map(evidenceItem).join('')}</ul></details>
    <p class="panel-copy">Vorgeschlagen von ${authorText(item)} am ${day(item.recorded_at)}.${decided ? ` ${decided}.` : ''}</p>${
    open ? (canDecide ? `${release}${reject}` : '<p class="panel-copy">Freigabe und Ablehnung benötigen die Rolle legal.</p>') : ''}</article>`;
}

export function threadCard(thread, canDecide) {
  const shown = thread.versions.filter((item) => OPEN.includes(item.state.id)), rest = thread.versions.filter((item) => !shown.includes(item));
  const visible = shown.length ? shown : rest.splice(0, 1);
  return `<div class="legal-thread">${visible.map((item) => versionCard(item, canDecide)).join('')}<button class="secondary-button" type="button" data-revise="${Number(thread.versions[0].id)}">Überarbeiten</button>${
    rest.length ? `<details><summary>Frühere Fassungen (${rest.length})</summary>${rest.map((item) => versionCard(item, false)).join('')}</details>` : ''}</div>`;
}

export function headnoteList({ items, total, page, size }, usable = true) {
  if (!total) return '<p>Kein gespeicherter Leitsatz nennt diese Vorschrift.</p>';
  return `<p class="panel-copy">${total === 1 ? '1 Leitsatz' : `${Number(total)} Leitsätze`}. Wortlaut der Gerichte, beim Gerichtshof der EU der Tenor.</p>${items.map((item, index) =>
    `<article class="legal-decision"><h3><a href="${decisionHref(item.id)}">${escapeHtml(`${item.court} ${item.kind} vom ${item.decided_on} · ${item.file_numbers}`)}</a></h3>
      <div lang="${escapeHtml(item.language)}">${lines(item.text)}</div>${usable ? `<button class="secondary-button" type="button" data-cite="${index}">Als Beleg übernehmen</button>` : ''}</article>`).join('')}${pager(total, page, size)}`;
}

export function evidenceFields(directions, item = {}) {
  const option = (value, label, chosen) => `<option value="${escapeHtml(value)}"${value === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`;
  return `<fieldset class="legal-evidence" data-evidence><legend>Beleg</legend>
    <label>Quelle <select name="source">${option('decision', 'Entscheidung', item.source)}${option('position', 'Aufsichtsposition', item.source)}</select></label>
    <label>Aktenzeichen, ECLI oder Nummer <input name="id" maxlength="200" required value="${escapeHtml(item.id || '')}"></label>
    <label>Randnummer oder Abschnitt <input name="place" maxlength="200" value="${escapeHtml(item.place || '')}"></label>
    <label>Richtung <select name="direction">${Object.entries(directions).map(([code, label]) => option(code, label, item.direction)).join('')}</select></label>
    <label>Wörtliches Zitat <textarea name="quote" rows="4" minlength="20" maxlength="3000" required>${escapeHtml(item.quote || '')}</textarea></label>
    <button class="secondary-button" type="button" data-remove>Beleg entfernen</button></fieldset>`;
}

export const interpretationSection = `<section class="detail-panel" data-interpretations><h2>Interpretationen</h2><div data-threads>Interpretationen werden geladen …</div>
  <details class="legal-classify" data-editor><summary>Interpretation vorschlagen</summary><form data-propose>
    <p class="panel-copy">Jedes Zitat wird mit der gespeicherten Quelle verglichen und muss dort wörtlich stehen.</p><p class="panel-copy" data-replaces></p>
    <div class="application-form"><label>Aussage <textarea name="statement" rows="3" minlength="10" maxlength="5000" required></textarea></label>
    <label>Begründung <textarea name="reasoning" rows="3" minlength="10" maxlength="5000" required></textarea></label></div>
    <div data-evidence-list></div><button class="secondary-button" type="button" data-add>Weiterer Beleg</button> <button class="primary-button">Vorschlag speichern</button></form></details>
  <p role="status"></p></section><section class="detail-panel" data-agent></section><section class="detail-panel"><h2>Leitsätze der Gerichte</h2><div data-headnotes aria-live="polite">Leitsätze werden geladen …</div></section>`;

/** Eingaben des Formulars im Aufbau der Schnittstelle. */
export function proposalBody(form, rows, replaces) {
  return { statement: form.get('statement'), reasoning: form.get('reasoning'), replaces,
    evidence: rows.map((row) => Object.fromEntries(['source', 'id', 'place', 'quote', 'direction'].map((name) => [name, row(name)]))) };
}

export async function mountProvisionInterpretations(root, act, key) {
  const address = `${API}/acts/${act}/provisions/${key}/interpretations`;
  const section = root.querySelector('[data-interpretations]'), notes = root.querySelector('[data-headnotes]'), status = section.querySelector('[role="status"]');
  const form = section.querySelector('[data-propose]'), list = form.querySelector('[data-evidence-list]'), editor = section.querySelector('[data-editor]');
  let data, replaces = null;
  const add = (item) => list.insertAdjacentHTML('beforeend', evidenceFields(data.directions, item));
  const reset = () => { form.reset(); list.innerHTML = ''; replaces = null; form.querySelector('[data-replaces]').textContent = ''; add(); };
  const load = async (page = 1) => {
    data = await request(`${address}?page=${page}`);
    if (!section.isConnected) return;
    section.querySelector('[data-threads]').innerHTML = data.interpretations.map((thread) => threadCard(thread, data.can_decide)).join('') || '<p>Zu dieser Vorschrift ist keine eigene Aussage gespeichert.</p>';
    notes.innerHTML = headnoteList(data.headnotes);
    root.querySelector('[data-agent]').innerHTML = agentPanel(data.agent, 'Aus Entscheidungen Aussagen vorschlagen lassen');
  };
  const run = async (action, button) => {
    if (button) button.disabled = true;
    try { await action(); } catch (error) { status.textContent = error.message; } finally { if (button) button.disabled = false; }
  };
  const send = (path, body, done, button) => run(async () => { await request(path, body); await load(); status.textContent = done; }, button);
  const find = (id) => data.interpretations.flatMap((thread) => thread.versions).find((item) => item.id === Number(id));
  const open = () => { editor.open = true; editor.scrollIntoView(); };
  orderAgent(root.querySelector('[data-agent]'), `${API}/acts/${act}/provisions/${key}/agent`, () => load());
  notes.addEventListener('click', (event) => {
    const { page, cite } = event.target.dataset;
    if (page) run(() => load(Number(page)), event.target);
    if (cite === undefined) return;
    const item = data.headnotes.items[cite], rows = [...list.children];
    if (rows.length === 1 && !rows[0].querySelector('[name="quote"]').value) rows[0].remove();
    add({ source: 'decision', id: item.id, place: item.place, quote: item.text });
    open();
  });
  section.addEventListener('click', (event) => {
    const { release, revise } = event.target.dataset;
    if (release) send(`${API}/interpretations/${release}/release`, { reasons: find(release).reasons }, 'Freigabe gespeichert.', event.target);
    if (event.target.matches('[data-add]')) add();
    if (event.target.matches('[data-remove]') && list.children.length > 1) event.target.closest('[data-evidence]').remove();
    if (!revise) return;
    const item = find(revise);
    reset();
    replaces = item.id;
    form.querySelector('[data-replaces]').textContent = 'Der Vorschlag wird eine neue Fassung der vorhandenen Interpretation.';
    form.elements.statement.value = item.statement;
    form.elements.reasoning.value = item.reasoning;
    list.innerHTML = '';
    item.evidence.forEach((entry) => add({ ...entry, direction: entry.direction.id }));
    open();
  });
  section.addEventListener('submit', (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button:not([type="button"])'), { reject } = event.target.dataset;
    if (reject) { send(`${API}/interpretations/${reject}/reject`, { reason: new FormData(event.target).get('reason') }, 'Ablehnung gespeichert.', button); return; }
    const rows = [...list.children].map((row) => (name) => row.querySelector(`[name="${name}"]`).value);
    run(async () => {
      await request(address, proposalBody(new FormData(form), rows, replaces));
      reset();
      editor.open = false;
      await load();
      status.textContent = 'Vorschlag gespeichert.';
    }, button);
  });
  try { await load(); if (section.isConnected) add(); } catch (error) {
    if (section.isConnected) section.querySelector('[data-threads]').textContent = notes.textContent = error.message;
  }
}

export function interpretationOverview(counts) {
  return `<section class="detail-panel"><h2>Interpretationen</h2><p>${Number(counts.released)} freigegeben · ${Number(counts.proposed)} vorgeschlagen · ${Number(counts.recheck)} erneut zu prüfen</p>
    <p><a href="${PAGE}">Interpretationen ansehen</a></p></section>`;
}

export function interpretationsPage({ interpretations, counts, states }, state = '') {
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Interpretationen</h1><p>Eigene Aussagen zu Vorschriften mit geprüften Belegen. Vorschläge entstehen an der Vorschrift.</p></div>
    <section class="detail-panel"><label class="legal-search">Zustand <select data-state><option value="">Offene</option>${Object.entries(states).map(([code, label]) =>
      `<option value="${escapeHtml(code)}"${code === state ? ' selected' : ''}>${escapeHtml(label)} (${Number(counts[code])})</option>`).join('')}</select></label>${interpretations.map((item) =>
      `<article class="legal-decision"><h3><a href="#/legal/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}">${escapeHtml(item.name)}</a></h3><p>${stateBadge(item.state)} ${NOT_REVIEWED}</p>${
        lines(item.statement)}${reasonLines(item)}</article>`).join('') || '<p>Keine Interpretationen in diesem Zustand.</p>'}</section>`;
}

export async function mountInterpretations(root, setTitle, state = '') {
  const data = await request(`${API}/interpretations${state ? `?state=${encodeURIComponent(state)}` : ''}`);
  if (!root.isConnected) return;
  root.innerHTML = interpretationsPage(data, state);
  setTitle('Interpretationen');
  root.querySelector('[data-state]').addEventListener('change', (event) => mountInterpretations(root, setTitle, event.target.value));
}
