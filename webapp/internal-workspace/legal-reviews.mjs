/** Prüfaufträge: Prozesse und Entwürfe anhand von Vorschriften und Interpretationen prüfen, Befunde freigeben. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf, today } from '../shared/dates.mjs';
import { agentPanel, authorText, orderAgent } from './legal-agent.mjs';
import { headnoteList, reasonLines, stateBadge } from './legal-interpretations.mjs';
import { NOT_REVIEWED } from './legal-positions.mjs';

const API = '/api/internal/legal';
const PAGE = '#/legal/pruefungen';
const OPEN = ['proposed', 'released', 'recheck'];
const day = (value) => escapeHtml(dayOf(value));
const lines = (text) => text.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('');
const provisionHref = (item) => `#/legal/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}`;
const planned = (subject) => (subject.state === 'planned' ? '<span class="badge legal-state-draft">Geplant</span>' : '<span class="badge">Umgesetzt</span>');
const option = (value, label, chosen) => `<option value="${escapeHtml(value)}"${String(value) === String(chosen ?? '') ? ' selected' : ''}>${escapeHtml(label)}</option>`;

export function reviewOverview({ reviews }) {
  return `<section class="detail-panel"><h2>Prüfaufträge</h2><p>${Number(reviews) === 1 ? '1 Auftrag' : `${Number(reviews)} Aufträge`} zu bestehenden und angedachten Prozessen</p><p><a href="${PAGE}">Prüfaufträge ansehen</a></p></section>`;
}

const outdatedLine = (item) => (item.outdated ? `<p><span class="badge legal-unclear">Veraltet</span> ${escapeHtml(item.outdated)}</p>` : '');

function countText(counts) {
  const parts = [['recheck', 'erneut zu prüfen'], ['proposed', 'offen'], ['released', 'freigegeben']].filter(([code]) => counts[code]);
  return parts.map(([code, text]) => `${Number(counts[code])} ${text}`).join(' · ') || 'Noch kein Befund';
}

export function subjectOptions({ subjects, kinds }, chosen = '') {
  return Object.entries(kinds).map(([kind, label]) => {
    const items = subjects.filter((item) => item.kind === kind);
    return items.length ? `<optgroup label="${escapeHtml(label)}">${items.map((item) =>
      option(`${kind}|${item.code}`, item.title + (item.state === 'planned' ? ' – geplant' : ''), chosen)).join('')}</optgroup>` : '';
  }).join('');
}

const draftForm = (fields, item = {}) => `<form class="application-form" data-draft="${item.id ? Number(item.id) : ''}"><label>Titel <input name="title" minlength="3" maxlength="200" required value="${escapeHtml(item.title || '')}"></label>${
  Object.entries(fields).map(([name, label]) => `<label>${escapeHtml(label)} <textarea name="${escapeHtml(name)}" rows="3" maxlength="5000"${['purpose', 'flow'].includes(name) ? ' minlength="10" required' : ''}>${escapeHtml(item[name] || '')}</textarea></label>`).join('')}
  <button class="primary-button">${item.id ? 'Neue Fassung speichern' : 'Entwurf speichern'}</button></form>`;

/** Stand der Rechtsprüfung je Beendigung oder Automatisierung. Der Knopf legt fehlende und veraltete Aufträge an. */
function orderPanel(items, { title, text, region, column, path }) {
  const missing = items.filter((item) => item.orderable).length;
  return items.length ? `<section class="detail-panel"><h2>${title}</h2><p class="panel-copy">${text}</p>
    <div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${region}"><table><thead><tr><th>${column}</th><th>Vorschriften</th><th>Stand</th></tr></thead><tbody>${items.map((item) => `<tr><td>${escapeHtml(item.title)}</td><td>${escapeHtml(item.legal_basis)}</td><td>${
      item.review_id ? `<a href="${PAGE}/${Number(item.review_id)}">${escapeHtml(item.state_label)}</a>` : escapeHtml(item.state_label)}</td></tr>`).join('')}</tbody></table></div>
    ${missing ? `<button class="primary-button" type="button" data-orders="${path}">${missing === 1 ? 'Einen Prüfauftrag' : `${missing} Prüfaufträge`} anlegen</button>` : ''}</section>` : '';
}

export const terminationPanel = (items = []) => orderPanel(items, { title: 'Beendigungen', region: 'Rechtsprüfung der Beendigungen', column: 'Vorgang', path: 'termination-reviews',
  text: 'Jeder Vorgang, der einen Vertrag beendet oder eine Beendigung aufhebt, mit seinen Vorschriften.' });
export const automationPanel = (items = []) => orderPanel(items, { title: 'Automatisierungen', region: 'Rechtsprüfung der Automatisierungen', column: 'Aufgabe', path: 'automation-reviews',
  text: 'Jede vorgeschlagene Automatisierung aus der <a href="/technik#/staff-tasks">Mitarbeiterbeteiligung</a>. Befunde gibt die Rolle „legal“ frei.' });

export function reviewsPage(data) {
  const cards = data.reviews.map((item) => `<article class="legal-decision"><h3><a href="${PAGE}/${Number(item.id)}">${escapeHtml(item.subject.title)}</a></h3>
    <p>${planned(item.subject)} <span class="panel-copy">${escapeHtml(item.subject.kind_label)} · Prüfzeitpunkt ${day(item.on_date)}</span></p>${lines(item.question)}<p class="panel-copy">${escapeHtml(countText(item.counts))}</p>${outdatedLine(item)}</article>`).join('');
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Prüfaufträge</h1><p>Bestehende und angedachte Prozesse anhand gespeicherter Vorschriften prüfen.</p></div>
    ${terminationPanel(data.terminations)}${automationPanel(data.automations)}<section class="detail-panel"><h2>Aufträge</h2>${cards || '<p>Noch kein Prüfauftrag.</p>'}</section>
    <section class="detail-panel"><h2>Neuer Prüfauftrag</h2><form class="application-form" data-create>
      <label class="legal-wide">Prüfgegenstand <select name="subject" required><option value="">Bitte wählen</option>${subjectOptions(data)}</select></label>
      <label class="legal-wide">Vorschriften <input name="provisions" maxlength="1000" required placeholder="§ 28 VVG; Art. 22 DSGVO"></label><label>Prüfzeitpunkt <input type="date" name="on_date" min="${today()}" value="${today()}" required></label>
      <label>Prüffrage <textarea name="question" rows="3" minlength="10" maxlength="5000" required></textarea></label><button class="primary-button">Prüfauftrag anlegen</button></form></section>
    <section class="detail-panel"><h2>Angedachte Prozesse</h2><p class="panel-copy">Für Ideen, die noch nicht im Vorgangskatalog stehen. Bitte keine Kundendaten eintragen.</p>${data.drafts.map((item) =>
      `<details><summary>${escapeHtml(item.title)}, Stand ${day(item.recorded_at)}</summary>${draftForm(data.draft_fields, item)}</details>`).join('')}
      <details class="legal-classify"><summary>Prozess beschreiben</summary>${draftForm(data.draft_fields)}</details></section><p role="status"></p>`;
}

export function findingCard(item, canDecide) {
  const open = OPEN.includes(item.state.id);
  const decided = item.decisions.map((entry) => `${entry.outcome === 'released' ? 'Freigegeben' : 'Zurückgewiesen'} von ${escapeHtml(entry.actor)} am ${day(entry.recorded_at)}${entry.reason ? `: ${escapeHtml(entry.reason)}` : ''}`).join('. ');
  const quotes = item.provisions.map((entry) => `<li><a href="${provisionHref(entry)}">${escapeHtml(entry.name)}</a><blockquote class="legal-quote">${lines(entry.quote)}</blockquote></li>`).join('');
  const cited = item.interpretations.map((entry) => `<li>${stateBadge(entry.state)} <a href="${provisionHref(entry)}">${escapeHtml(entry.name)}</a>: ${escapeHtml(entry.statement)}</li>`).join('');
  const release = open && item.state.id !== 'released' && !item.broken
    ? `<button class="primary-button" type="button" data-release="${Number(item.id)}">${item.state.id === 'recheck' ? 'Unverändert bestätigen' : 'Freigeben'}</button>` : '';
  const actions = !open ? '' : canDecide ? `${release}<details><summary>Zurückweisen</summary><form class="application-form" data-reject="${Number(item.id)}"><label>Begründung <textarea name="reason" rows="2" minlength="10" maxlength="2000" required></textarea></label>
    <button class="secondary-button">Zurückweisen</button></form></details>` : '<p class="panel-copy">Freigabe und Zurückweisung benötigen die Rolle legal.</p>';
  return `<article class="legal-decision"><p><span class="badge legal-result-${escapeHtml(item.result.id)}">${escapeHtml(item.result.label)}</span> ${stateBadge(item.state)} ${open ? NOT_REVIEWED : ''}${
    item.reservation ? ' <span class="badge legal-unclear">Unter Vorbehalt</span>' : ''}</p><p class="panel-copy">${escapeHtml(item.point_text || 'Ganzer Prüfgegenstand')}</p>${lines(item.statement)}${
    item.reservation ? '<p class="panel-copy">Der Befund stützt sich auf eine nicht freigegebene Interpretation.</p>' : ''}${reasonLines(item)}
    <details${['proposed', 'recheck'].includes(item.state.id) ? ' open' : ''}><summary>Begründung und Grundlagen</summary>${lines(item.reasoning)}${quotes || cited ? `<ul class="legal-cited">${quotes}${cited}</ul>` : ''}</details>${
    item.uncertainty ? `<p><strong>Offene Frage:</strong> ${escapeHtml(item.uncertainty)}</p>` : ''}${item.to_clarify ? `<p><strong>Zu klären:</strong> ${escapeHtml(item.to_clarify)}</p>` : ''}
    <p class="panel-copy">Vorgeschlagen von ${authorText(item)} am ${day(item.recorded_at)}.${decided ? ` ${decided}.` : ''}</p>${actions}</article>`;
}

function findingThread(thread, canDecide, revisable) {
  const shown = thread.versions.filter((item) => OPEN.includes(item.state.id)), rest = thread.versions.filter((item) => !shown.includes(item));
  const visible = shown.length ? shown : rest.splice(0, 1);
  return `<div class="legal-thread">${visible.map((item) => findingCard(item, canDecide)).join('')}${revisable ? `<button class="secondary-button" type="button" data-revise="${Number(thread.versions[0].id)}">Überarbeiten</button>` : ''}${
    rest.length ? `<details><summary>Frühere Fassungen (${rest.length})</summary>${rest.map((item) => findingCard(item, false)).join('')}</details>` : ''}</div>`;
}

export function quoteFields(provisions, item = {}) {
  return `<fieldset class="legal-evidence" data-quote><legend>Zitat aus einer Vorschrift</legend><label>Vorschrift <select name="provision">${provisions.map((entry) =>
    option(`${entry.act}|${entry.key}`, entry.name, item.act && `${item.act}|${item.key}`)).join('')}</select></label>
    <label>Wörtliches Zitat <textarea name="quote" rows="3" minlength="10" maxlength="3000" required>${escapeHtml(item.quote || '')}</textarea></label><button class="secondary-button" type="button" data-remove>Zitat entfernen</button></fieldset>`;
}

export function reviewPage(data) {
  const { review, provisions, results, findings, can_decide: canDecide } = data, { subject } = review;
  const usable = !review.outdated && !provisions.some((item) => item.changed);
  const interpretations = provisions.flatMap((item) => item.interpretations.filter((entry) => ['proposed', 'released'].includes(entry.state.id)).map((entry) => ({ ...entry, name: item.name })));
  const form = `<details class="legal-classify" data-editor><summary>Befund vorschlagen</summary><form data-propose><p class="panel-copy">Zitate müssen wörtlich im gespeicherten Text der Vorschrift stehen. „Erfüllt“ und „Abweichung“ brauchen mindestens eines.</p>
    <p class="panel-copy" data-replaces></p><div class="application-form"><label class="legal-wide">Prüfpunkt <select name="point"><option value="">Ganzer Prüfgegenstand</option>${subject.points.map((item) => option(item.id, `${item.label}: ${item.text.slice(0, 90)}`)).join('')}</select></label>
    <label>Ergebnis <select name="result" required><option value="">Bitte wählen</option>${Object.entries(results).map(([code, label]) => option(code, label)).join('')}</select></label>
    <label>Befund <textarea name="statement" rows="3" minlength="10" maxlength="5000" required></textarea></label><label>Begründung <textarea name="reasoning" rows="3" minlength="10" maxlength="5000" required></textarea></label>
    <label>Offene Frage <textarea name="uncertainty" rows="2" maxlength="5000"></textarea></label><label>${subject.state === 'planned' ? 'Vor der Umsetzung zu klären' : 'Zu klären'} <textarea name="to_clarify" rows="2" maxlength="5000"></textarea></label>${
      interpretations.length ? `<fieldset><legend>Gestützt auf Interpretationen</legend>${interpretations.map((item) => `<label><input type="checkbox" name="interpretation" value="${Number(item.id)}"> ${escapeHtml(`${item.name}: ${item.statement.slice(0, 160)}`)} ${stateBadge(item.state)}</label>`).join('')}</fieldset>` : ''}</div>
    <div data-quotes></div><button class="secondary-button" type="button" data-add>Weiteres Zitat</button> <button class="primary-button">Befund speichern</button></form></details>`;
  return `<a class="back-link" href="${PAGE}">← Prüfaufträge</a><div class="page-heading"><div class="eyebrow">${escapeHtml(subject.kind_label)}</div><h1>${escapeHtml(subject.title)}</h1>${lines(review.question)}
    <p>${planned(subject)} <span class="panel-copy">Prüfzeitpunkt ${day(review.on_date)}, angelegt von ${escapeHtml(review.actor)} am ${day(review.recorded_at)}</span></p>${outdatedLine(review)}</div>
    <section class="detail-panel" data-findings><h2>Befunde</h2>${findings.map((thread) => findingThread(thread, canDecide, usable)).join('') || '<p>Noch kein Befund.</p>'}${
      usable ? form : '<p class="panel-copy">Neue Befunde brauchen einen neuen Prüfauftrag, weil sich eine Grundlage geändert hat.</p>'}<button class="secondary-button" type="button" data-renew>Neuen Auftrag mit diesen Angaben anlegen</button><p role="status"></p></section>
    ${data.agent && usable ? `<section class="detail-panel" data-agent>${agentPanel(data.agent, 'Alle Prüfpunkte prüfen lassen')}</section>` : ''}
    <section class="detail-panel"><h2>Prüfgegenstand</h2><p class="panel-copy">Stand bei Anlage des Auftrags.</p><dl class="legal-points">${subject.points.map((item) => `<dt>${escapeHtml(item.label)}</dt><dd>${escapeHtml(item.text)}</dd>`).join('')}</dl></section>
    ${provisions.map((item) => `<section class="detail-panel legal-text"><h2><a href="${provisionHref(item)}">${escapeHtml(item.name)}</a> ${escapeHtml(item.title)}</h2>${
      item.changed ? '<p><span class="badge legal-unclear">Geändert</span> Inzwischen gilt ein anderer Wortlaut.</p>' : ''}<details><summary>Wortlaut</summary>${lines(item.text)}</details><details><summary>Interpretationen (${item.interpretations.length})</summary>${
      item.interpretations.map((entry) => `<div class="legal-decision"><p>${stateBadge(entry.state)}</p>${lines(entry.statement)}</div>`).join('') || '<p>Keine.</p>'}</details><details><summary>Leitsätze (${item.headnotes.length})</summary>${
      headnoteList({ items: item.headnotes, total: item.headnotes.length, page: 1, size: 10 }, false)}</details></section>`).join('')}`;
}

/** Eingaben des Formulars im Aufbau der Schnittstelle. */
export function findingBody(form, quotes, replaces) {
  return { ...Object.fromEntries(['point', 'result', 'statement', 'reasoning', 'uncertainty', 'to_clarify'].map((name) => [name, form.get(name)])),
    provisions: quotes.map(({ provision, quote }) => ({ act: provision.split('|')[0], key: provision.split('|')[1], quote })), interpretations: form.getAll('interpretation').map(Number), replaces };
}

/** Sendet und zeigt Fehler an. Liefert die Antwort oder ``null``. */
async function send(status, button, path, body) {
  button.disabled = true;
  try { return await request(path, body); } catch (error) { status.textContent = error.message; return null; } finally { button.disabled = false; }
}

async function mountList(root, setTitle, message = '') {
  const data = await request(`${API}/reviews`);
  if (!root.isConnected) return;
  root.innerHTML = reviewsPage(data);
  setTitle('Prüfaufträge');
  const status = root.querySelector(':scope > [role="status"]');
  status.textContent = message;
  root.querySelectorAll('[data-orders]').forEach((order) => order.addEventListener('click', async ({ target }) => {
    const made = await send(status, target, `${API}/${order.dataset.orders}`, {});
    if (made) await mountList(root, setTitle, made.created.length === 1 ? 'Ein Prüfauftrag angelegt.' : `${made.created.length} Prüfaufträge angelegt.`);
    root.querySelector(':scope > [role="status"]').scrollIntoView({ block: 'nearest' });
  }));
  root.querySelectorAll('form').forEach((form) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form)), button = form.querySelector('button');
    if (form.matches('[data-create]')) {
      const { subject, ...rest } = values, split = subject.indexOf('|');
      const made = await send(status, button, `${API}/reviews`, { ...rest, kind: subject.slice(0, split), code: subject.slice(split + 1) });
      if (made) location.hash = `${PAGE}/${made.id}`;
    } else if (await send(status, button, `${API}/drafts`, { ...values, replaces: Number(form.dataset.draft) || null })) await mountList(root, setTitle, 'Entwurf gespeichert.');
    status.scrollIntoView({ block: 'nearest' });
  }));
}

async function mountReview(root, id, setTitle, message = '') {
  const data = await request(`${API}/reviews/${id}`);
  if (!root.isConnected) return;
  root.innerHTML = reviewPage(data);
  setTitle(data.review.subject.title);
  const section = root.querySelector('[data-findings]'), status = section.querySelector('[role="status"]');
  const form = section.querySelector('[data-propose]'), list = form?.querySelector('[data-quotes]');
  const versions = data.findings.flatMap((thread) => thread.versions);
  const add = (item) => list.insertAdjacentHTML('beforeend', quoteFields(data.provisions, item));
  const agent = root.querySelector('[data-agent]');
  if (agent) orderAgent(agent, `${API}/reviews/${id}/agent`, () => mountReview(root, id, setTitle));
  let replaces = null;
  status.textContent = message;
  if (form) add();
  const act = async (button, path, body, done) => { if (await send(status, button, path, body)) await mountReview(root, id, setTitle, done); };
  section.addEventListener('click', async ({ target }) => {
    const { release, revise } = target.dataset;
    if (release) await act(target, `${API}/findings/${release}/release`, { reasons: versions.find((item) => item.id === Number(release)).reasons }, 'Freigabe gespeichert.');
    if (target.matches('[data-add]')) add();
    if (target.matches('[data-remove]')) target.closest('[data-quote]').remove();
    if (target.matches('[data-renew]')) {
      const { subject, question, on_date: onDate } = data.review;
      const made = await send(status, target, `${API}/reviews`, { kind: subject.kind, code: subject.code, question, on_date: onDate < today() ? today() : onDate, provisions: data.provisions.map((item) => item.name).join('; ') });
      if (made) location.hash = `${PAGE}/${made.id}`;
    }
    if (!revise) return;
    const item = versions.find((entry) => entry.id === Number(revise));
    replaces = item.id;
    ['point', 'statement', 'reasoning', 'uncertainty', 'to_clarify'].forEach((name) => { form.elements[name].value = item[name]; });
    form.elements.result.value = item.result.id;
    form.querySelectorAll('[name="interpretation"]').forEach((box) => { box.checked = item.interpretations.some((entry) => entry.id === Number(box.value)); });
    form.querySelector('[data-replaces]').textContent = 'Der Vorschlag wird eine neue Fassung des vorhandenen Befunds.';
    list.innerHTML = '';
    item.provisions.forEach(add);
    section.querySelector('[data-editor]').open = true;
    form.scrollIntoView();
  });
  section.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { target } = event, button = target.querySelector('button:not([type="button"])');
    if (target.dataset.reject) { await act(button, `${API}/findings/${target.dataset.reject}/reject`, { reason: new FormData(target).get('reason') }, 'Zurückweisung gespeichert.'); return; }
    const quotes = [...list.children].map((row) => ({ provision: row.querySelector('[name="provision"]').value, quote: row.querySelector('[name="quote"]').value }));
    await act(button, `${API}/reviews/${id}/findings`, findingBody(new FormData(form), quotes, replaces), 'Befund gespeichert.');
  });
}

export const mountReviews = (root, id, setTitle) => (id ? mountReview(root, id, setTitle) : mountList(root, setTitle));
