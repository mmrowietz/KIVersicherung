/** Rechtsdatenbank: Übersicht, Rechtsakt und Vorschrift mit allen gespeicherten Fassungen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { citingPositionsSection, mountCitingPositions, mountPositions, positionOverview } from './legal-positions.mjs';
import { citingSection, decisionOverview, mountCiting, mountDecisions } from './legal-decisions.mjs';
import { interpretationOverview, interpretationSection, mountInterpretations, mountProvisionInterpretations } from './legal-interpretations.mjs';
import { mountReviews, reviewOverview } from './legal-reviews.mjs';
import { mountOpinions, opinionOverview } from './legal-opinions.mjs';
import { agentOverview, mountAgent } from './legal-agent.mjs';
import { mountPaths, pathOverview } from './legal-ai-paths.mjs';
import { mountReleases, releaseOverview } from './legal-ai-releases.mjs';
import { mountTestCases, testCaseOverview } from './legal-test-cases.mjs';
import { mountUpdates, updateOverview } from './legal-updates.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/legal/acts';
const STATES = { current: 'Geltend', future: 'Künftig', past: 'Früher', replaced: 'Berichtigt' };
const HINT = 'Konsolidierte Texte der Anbieter. Maßgeblich sind Bundesgesetzblatt und Amtsblatt der EU. Die Einordnung ist nicht juristisch geprüft.';

const day = (value) => escapeHtml(dayOf(value));
const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;
const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${escapeHtml(label)}"><table><thead><tr>${
  head.map((title) => `<th>${title}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;

export function legalHref(act, key) {
  return '#/legal' + [act, key].filter(Boolean).map((part) => '/' + encodeURIComponent(part)).join('');
}

/** Bei deutschen Gesetzen ist nur der Tag des ersten Abrufs bekannt, bei der EU das Datum der Fassung. */
export function validity(version) {
  return (version.valid_from_basis === 'observed' ? 'erfasst am ' : version.state === 'future' ? 'ab ' : 'Fassung vom ') + day(version.valid_from);
}

const badge = (binding) => `<span class="badge" title="${escapeHtml(binding.meaning)}">${escapeHtml(binding.label)}</span>`;
const failure = (item) => (item ? `<br><strong>Abruf gescheitert am ${day(item.recorded_at)}</strong>` : '');

export function overviewPage({ acts, sources, decisions, positions, updates, interpretations, reviews, opinions, agent }) {
  const row = (act) => `<tr><td><a href="${legalHref(act.id)}">${escapeHtml(act.abbreviation)}</a><br>${escapeHtml(act.name)}</td>
    <td>${badge(act.binding)}</td><td>${act.current ? validity(act.current) : 'Noch nicht abgerufen'}${
      act.future ? `<br>${plural(act.future, 'künftige Fassung', 'künftige Fassungen')}` : ''}</td>
    <td>${act.succeeded_at ? day(act.succeeded_at) : '–'}${failure(act.failure)}</td></tr>`;
  const group = (code, title) => `<section class="detail-panel"><h2>${title}</h2>${table(title, ['Rechtsakt', 'Verbindlichkeit', 'Stand', 'Zuletzt geprüft'],
    acts.filter((act) => act.jurisdiction === code).map(row))}</section>`;
  const empty = acts.some((act) => act.current) ? '' : `<p class="panel-copy">Der Bestand ist leer. Der Abruf startet auf dem Server mit
    <code>python3 -m backend.jobs.legal_daily</code>.</p>`;
  return `<div class="page-heading"><h1>Rechtsdatenbank</h1><p>${HINT}</p></div>${empty}${updates ? updateOverview(updates) : ''}${group('DE', 'Deutsches Recht')}${group('EU', 'Recht der Europäischen Union')}${decisions ? decisionOverview(decisions) : ''}${positions ? positionOverview(positions) : ''}${interpretations ? interpretationOverview(interpretations) : ''}${reviews ? reviewOverview(reviews) : ''}${opinions ? opinionOverview(opinions) : ''}${agent ? agentOverview(agent) + releaseOverview() + pathOverview() + testCaseOverview() : ''}
    <section class="detail-panel"><h2>Quellen</h2>${sources.map((source) => `<h3>${escapeHtml(source.name)}</h3><p>${escapeHtml(source.coverage)}. ${
      escapeHtml(source.terms)}</p><p class="panel-copy">Lücken: ${escapeHtml(source.gaps)}</p>`).join('')}</section>`;
}

function changesText(changes) {
  if (!changes) return 'Erste gespeicherte Fassung';
  const parts = [[changes.added, 'neu'], [changes.changed, 'geändert'], [changes.removed, 'entfallen']].filter(([count]) => count);
  return parts.map(([count, text]) => `${Number(count)} ${text}`).join(', ') || 'Nur Titel oder Stand geändert';
}

const heading = (act, title, text) => `<div class="page-heading"><div class="eyebrow">${escapeHtml(act.jurisdiction === 'EU' ? 'Europäische Union' : 'Deutschland')}</div>
  <h1>${title}</h1><p>${text}</p><p>${badge(act.binding)} <span class="panel-copy">${escapeHtml(act.binding.meaning)}</span></p>
  ${act.note ? `<p>${escapeHtml(act.note)}</p>` : ''}<p><a href="${escapeHtml(act.url)}" target="_blank" rel="noopener noreferrer">Beim Anbieter öffnen</a></p></div>`;

export function provisionList(act, query = '') {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = act.provisions.filter((item) => words.every((word) => `${item.label} ${item.title}`.toLowerCase().includes(word)));
  return `<p class="panel-copy">${plural(found.length, 'Vorschrift', 'Vorschriften')}</p><ul class="legal-provisions">${found.map((item) =>
    `<li><a href="${legalHref(act.id, item.key)}"><strong>${escapeHtml(item.label)}</strong> ${escapeHtml(item.title)}</a></li>`).join('')}</ul>`;
}

export function actPage(act) {
  const shown = act.versions.find((item) => item.id === act.version?.id);
  const rows = act.versions.map((item) => `<tr><td>${item.state === 'replaced' || item === shown ? validity(item)
    : `<a href="${legalHref(act.id)}/stand/${day(item.valid_from)}">${validity(item)}</a>`}</td><td>${STATES[item.state]}</td><td>${changesText(item.changes)}</td>
    <td>${Number(item.provisions)}</td><td>${day(item.recorded_at)}</td></tr>`);
  return `<a class="back-link" href="${legalHref()}">← Rechtsdatenbank</a>${heading(act, escapeHtml(act.abbreviation), escapeHtml(act.version?.title || act.name))}
    <section class="detail-panel"><h2>Fassungen</h2>${rows.length ? table('Fassungen', ['Gültigkeit', 'Status', 'Geänderte Vorschriften', 'Vorschriften', 'Gespeichert'], rows)
      : '<p>Der Rechtsakt ist noch nicht abgerufen.</p>'}${act.failure ? `<p>${failure(act.failure).slice(4)}: ${escapeHtml(act.failure.detail)}</p>` : ''}</section>
    ${shown ? `<section class="detail-panel"><h2>Vorschriften, ${validity(shown)}</h2>${shown.status ? `<p class="panel-copy">${escapeHtml(shown.status)}</p>` : ''}
      <label class="legal-search">Nummer oder Titel suchen <input type="search" data-query></label><div data-provisions>${provisionList(act)}</div></section>`
      : rows.length ? '<p class="notice">Für diesen Tag ist keine Fassung gespeichert.</p>' : ''}`;
}

/** Hebt Absätze hervor, die in der nächstälteren Fassung nicht wortgleich stehen. */
export function wordingText(text, before) {
  const known = before && new Set(before.split('\n'));
  return text.split('\n').map((line) => `<p>${known && !known.has(line) ? `<mark>${escapeHtml(line)}</mark>` : escapeHtml(line)}</p>`).join('');
}

export function provisionPage(item) {
  const [newest] = item.wordings, named = item.wordings.find((wording) => wording.id) || newest;
  const wording = (entry, index) => {
    const before = item.wordings[index + 1];
    const states = [...new Set(entry.versions.map((version) => version.state))];
    const title = states.includes('current') ? STATES.current : STATES[states[0]];
    const body = !entry.id ? '<p>In dieser Fassung nicht enthalten.</p>'
      : `${entry.title !== named.title ? `<p><strong>${escapeHtml(entry.title)}</strong></p>` : ''}${entry.text ? wordingText(entry.text, before?.text) : '<p>Ohne Text, zum Beispiel weggefallen.</p>'}${
        entry.note ? `<h3>Hinweise der Quelle</h3>${wordingText(entry.note)}` : ''}`;
    return `<section class="detail-panel legal-text"><h2>${title}</h2><p class="panel-copy">${entry.versions.map(validity).join(' · ')}${
      before?.id && entry.id ? ' · Geänderte Absätze sind markiert.' : ''}</p>${body}</section>`;
  };
  return `<a class="back-link" href="${legalHref(item.id)}">← ${escapeHtml(item.abbreviation)}</a>${
    heading(item, escapeHtml(`${named.label} ${item.abbreviation}`), escapeHtml(named.title))}${item.wordings.map(wording).join('')}${interpretationSection}${citingSection}${citingPositionsSection}<p class="scope-note">${HINT}</p>`;
}

export async function mountLegal(root, { act, key, on, decisions, positions, updates, interpretations, reviews, opinions, agent, aiPaths, aiReleases, testCases, id }, setTitle) {
  root.innerHTML = '<div class="notice">Rechtsquellen werden geladen …</div>';
  try {
    if (updates) { await mountUpdates(root, setTitle); return; }
    if (agent) { await mountAgent(root, id, setTitle); return; }
    if (aiPaths) { await mountPaths(root, setTitle); return; }
    if (aiReleases) { await mountReleases(root, setTitle); return; }
    if (testCases) { await mountTestCases(root, setTitle); return; }
    if (opinions) { await mountOpinions(root, id, setTitle); return; }
    if (reviews) { await mountReviews(root, id, setTitle); return; }
    if (interpretations) { await mountInterpretations(root, setTitle); return; }
    if (positions) { await mountPositions(root, id, setTitle); return; }
    if (decisions) { await mountDecisions(root, id, setTitle); return; }
    const path = [BASE, act, key && `provisions/${key}`].filter(Boolean).join('/') + (on ? `?on=${on}` : '');
    const data = await request(path);
    if (!root.isConnected) return;
    root.innerHTML = key ? provisionPage(data.provision) : act ? actPage(data.act) : overviewPage(data);
    if (act) setTitle(root.querySelector('h1').textContent);
    if (key) { mountProvisionInterpretations(root, act, key); mountCiting(root, act, key); mountCitingPositions(root, act, key); }
    root.querySelector('[data-query]')?.addEventListener('input', (event) => {
      root.querySelector('[data-provisions]').innerHTML = provisionList(data.act, event.target.value);
    });
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)} <a href="${legalHref()}">Zur Rechtsdatenbank</a></div>`;
  }
}
