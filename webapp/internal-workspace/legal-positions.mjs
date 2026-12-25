/** Aufsichtspositionen von BaFin, EIOPA, Datenschutzkonferenz und EDSA: Suche, Wortlaut, Erklärung der BaFin und eigene Einordnung. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { LANGUAGES, pagedList, pager, passageSections, runLines } from './legal-decisions.mjs';
import { dayOf } from '../shared/dates.mjs';

const API = '/api/internal/legal';
export const HINT = 'Positionen der Aufsicht sind kein Gesetz. Genannte Vorschriften sind automatisch erkannt. „Geltend“ heißt, dass keine Aufhebung bekannt ist.';
export const NOT_REVIEWED = '<span class="badge legal-unclear">Nicht juristisch geprüft</span>';

export const positionHref = (id) => '#/legal/aufsicht' + (id ? '/' + encodeURIComponent(id) : '');
const day = (value) => escapeHtml(dayOf(value || ''));
const external = (url, text) => (/^https:\/\//.test(url) ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(text)}</a>` : '');
const stateBadge = (item) => `<span class="badge legal-state-${escapeHtml(item.state)}">${escapeHtml(item.state_label)}</span>`;
const recheckLines = (item) => item.recheck.map((reason) => `<p><span class="badge legal-unclear">Erneut prüfen</span> ${escapeHtml(reason)}</p>`).join('');

export function positionCard(item) {
  const made = item.classification;
  return `<article class="legal-decision"><h3><a href="${positionHref(item.id)}">${escapeHtml(item.title)}</a></h3>
    <p>${stateBadge(item)} ${escapeHtml(`${item.source} · ${item.kind} vom ${item.published_on}`)}${item.state === 'future' ? ` · anzuwenden ab ${day(item.applicable_from)}` : ''}</p>${
    item.places ? `<p class="panel-copy">Genannt in ${escapeHtml(item.places.slice(0, 8).join(', '))}${item.places.length > 8 ? ' und weiteren Stellen' : ''}</p>` : ''}
    <p class="panel-copy">Eigene Einordnung: ${made ? `${escapeHtml(made.stance.label)}, ${made.released_at ? 'freigegeben' : 'Entwurf'}` : 'fehlt'}</p>${recheckLines(item)}</article>`;
}

export function positionList({ positions, total, page, size }, empty) {
  if (!total) return `<p>${escapeHtml(empty)}</p>`;
  return `<p class="panel-copy">${total === 1 ? '1 Dokument' : `${Number(total)} Dokumente`}</p>${positions.map(positionCard).join('')}${pager(total, page, size)}`;
}

export const citingPositionsSection = '<section class="detail-panel"><h2>Aufsicht zu dieser Vorschrift</h2><div data-citing-positions>Positionen werden geladen …</div></section>';

export function mountCitingPositions(root, act, key) {
  return pagedList(root.querySelector('[data-citing-positions]'), (page) => `${API}/acts/${act}/provisions/${key}/positions?page=${page}`,
    'Im Bestand nennt keine Position der Aufsicht diese Vorschrift.', positionList)(1);
}

export function positionOverview({ counts, runs }) {
  const sources = [...new Set(counts.map((item) => item.source))];
  return `<section class="detail-panel"><h2>Aufsicht</h2>${counts.length
    ? `${sources.map((source) => `<p>${escapeHtml(source)}: ${counts.filter((item) => item.source === source).map((item) => `${escapeHtml(item.kind)} ${Number(item.count)}`).join(' · ')}</p>`).join('')}
      <p><a href="${positionHref()}">Positionen durchsuchen und einordnen</a> · <a href="${positionHref('uebernahmen')}">Übernahme der EIOPA-Leitlinien durch die BaFin</a></p>`
    : '<p>Noch keine Positionen. Der Abruf startet auf dem Server mit <code>python3 -m backend.jobs.legal_positions</code>.</p>'}${runLines(runs)}</section>`;
}

const scopeText = (made, scopes) => Object.entries(made.scopes).map(([kind, codes]) =>
  `<dt>${escapeHtml(scopes[kind].label)}</dt><dd>${codes.map((code) => escapeHtml(scopes[kind].items[code] || code)).join(', ')}</dd>`).join('');

function classificationText(made, scopes) {
  return `<dl class="legal-facts"><dt>Übernahme</dt><dd>${escapeHtml(made.adoption.label)}</dd><dt>Verhältnis zum Recht</dt><dd>${escapeHtml(made.relation.label)}</dd>
    <dt>Haltung</dt><dd>${escapeHtml(made.stance.label)}</dd>${scopeText(made, scopes)}</dl>
    ${made.reasoning.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('')}
    <p class="panel-copy">Eingeordnet von ${escapeHtml(made.actor)} am ${day(made.recorded_at)}. ${made.released_at
      ? `Freigegeben von ${escapeHtml(made.released_by)} am ${day(made.released_at)}.` : 'Noch nicht freigegeben.'} ${NOT_REVIEWED}</p>`;
}

export function classificationSection({ position, choices, scopes, can_release: canRelease }) {
  const [made, ...earlier] = position.history;
  const options = (name) => Object.entries(choices[name]).map(([code, label]) => `<option value="${escapeHtml(code)}"${
    (made ? made[name].id : 'open') === code ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('');
  const boxes = Object.entries(scopes).map(([kind, { label, items }]) => `<fieldset><legend>${escapeHtml(label)}</legend>${Object.entries(items).map(([code, name]) =>
    `<label><input type="checkbox" name="${escapeHtml(kind)}" value="${escapeHtml(code)}"${made?.scopes[kind]?.includes(code) ? ' checked' : ''}> ${escapeHtml(name)}</label>`).join('')}</fieldset>`).join('');
  const current = made && made.version_id === position.version_id;
  return `<section class="detail-panel" data-classification><h2>Eigene Einordnung</h2>${recheckLines(position)}${made ? classificationText(made, scopes) : '<p>Noch nicht eingeordnet.</p>'}${
    made && !made.released_at && current ? (canRelease ? `<button class="primary-button" type="button" data-release="${Number(made.id)}">Einordnung freigeben</button>`
      : '<p class="panel-copy">Die Freigabe benötigt die Rolle legal.</p>') : ''}
    <details class="legal-classify"><summary>${made ? 'Neu einordnen' : 'Einordnen'}</summary><form class="application-form" data-classify>
      <label>Übernahme <select name="adoption">${options('adoption')}</select></label><label>Verhältnis zum Recht <select name="relation">${options('relation')}</select></label>
      <label>Haltung <select name="stance" required>${made ? '' : '<option value="">Bitte wählen</option>'}${options('stance')}</select></label>${boxes}
      <label>Begründung <textarea name="reasoning" rows="5" minlength="10" maxlength="5000" required></textarea></label>
      <button class="primary-button">Entwurf speichern</button></form></details><p role="status"></p>${
    earlier.length ? `<details><summary>Frühere Einordnungen (${earlier.length})</summary>${earlier.map((item) => `<article class="legal-decision">${classificationText(item, scopes)}</article>`).join('')}</details>` : ''}</section>`;
}

export function positionPage(data) {
  const { position: item } = data;
  const cited = item.citations.map((entry) => `<li>${entry.known ? `<a href="#/legal/${encodeURIComponent(entry.act)}/${encodeURIComponent(entry.key)}">${escapeHtml(entry.name)}</a>` : escapeHtml(entry.name)}${
    entry.unclear ? ` <span class="badge legal-unclear">Unklar</span> ${escapeHtml(entry.unclear)}` : entry.known ? '' : ' <span class="panel-copy">nicht im Bestand</span>'}</li>`).join('');
  const fact = (name, value) => (value ? `<dt>${name}</dt><dd>${value}</dd>` : '');
  const adoption = item.adoption ? `<section class="detail-panel"><h2>Erklärung der BaFin zur Übernahme</h2><p><strong lang="en">${escapeHtml(item.adoption.statement)}</strong></p>${
    item.adoption.note ? `<p>${escapeHtml(item.adoption.note)}</p>` : ''}<p class="panel-copy">Übernahmetabelle der BaFin, Stand ${day(item.adoption.table_date)}. ${external(item.adoption.url, 'Tabelle öffnen')}</p></section>` : '';
  const earlier = item.versions.slice(1);
  return `<a class="back-link" href="${positionHref()}">← Aufsicht</a><div class="page-heading"><div class="eyebrow">${escapeHtml(item.publisher)}</div><h1>${escapeHtml(item.title)}</h1>
    <p>${stateBadge(item)} <span class="badge" title="${escapeHtml(item.binding.meaning)}">${escapeHtml(item.binding.label)}</span> <span class="panel-copy">${escapeHtml(item.binding.meaning)}</span></p></div>
    <section class="detail-panel"><h2>Quelle</h2><dl class="legal-facts">${fact('Dokumentart', escapeHtml(item.kind))}${fact('Nummer', escapeHtml(item.reference))}${fact('Veröffentlicht', day(item.published_on))}${
      fact('Anzuwenden ab', day(item.applicable_from))}${fact('Sprache', escapeHtml(LANGUAGES[item.language] || item.language))}${fact('Gespeichert', day(item.recorded_at))}${
      fact('Quellenangabe', `© ${escapeHtml(item.publisher)}, ${external(item.source_url, item.source_url)}`)}${fact('Datei', external(item.document_url, 'PDF öffnen'))}</dl>${
      item.delisted ? `<p><span class="badge legal-unclear">Unklar</span> Die Quelle verlinkt das Dokument seit dem ${day(item.listed_at)} nicht mehr. Ob es noch gilt, ist zu prüfen.</p>` : ''}${
      earlier.length ? `<details><summary>Frühere Fassungen (${earlier.length})</summary><ul>${earlier.map((version) => `<li>${day(version.published_on)}, gespeichert am ${day(version.recorded_at)}: ${escapeHtml(version.title)}</li>`).join('')}</ul></details>` : ''}</section>
    ${adoption}${classificationSection(data)}${cited ? `<section class="detail-panel"><h2>Genannte Vorschriften</h2><ul class="legal-cited">${cited}</ul></section>` : ''}
    <h2 class="legal-wording">Wortlaut</h2>${item.summary ? `<section class="detail-panel legal-text"><h2>Beschreibung der Quelle</h2>${item.summary.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('')}</section>` : ''}${
    item.passages.length ? `${item.document_url ? '<p class="panel-copy">Aus der PDF gelesen. Tabellen, Fußnoten und Gliederung können abweichen, maßgeblich ist die Datei.</p>' : ''}${passageSections(item.passages, item.language)}`
      : '<section class="detail-panel"><p>Der Wortlaut ist nicht gespeichert. Er steht in der verlinkten Quelle.</p></section>'}<p class="scope-note">${HINT}</p>`;
}

export function adoptionsPage({ adoptions }) {
  const rows = adoptions.map((item) => `<tr><td>${escapeHtml(item.reference)}</td><td lang="en">${escapeHtml(item.title)}</td><td>${day(item.published_on)}</td><td>${day(item.applicable_from) || '–'}</td>
    <td lang="en">${escapeHtml(item.statement)}</td><td>${escapeHtml(item.note)}</td></tr>`);
  return `<a class="back-link" href="${positionHref()}">← Aufsicht</a><div class="page-heading"><h1>Übernahme der EIOPA-Leitlinien</h1><p>Erklärungen der BaFin, ob sie eine Leitlinie in ihre Verwaltungspraxis übernimmt.</p></div>
    <section class="detail-panel">${rows.length ? `<p class="panel-copy">Quelle: © Bundesanstalt für Finanzdienstleistungsaufsicht, Stand ${day(adoptions.map((item) => item.table_date).sort().at(-1))}. ${external(adoptions[0].source_url, 'Tabelle öffnen')}</p>
      <div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Übernahme der EIOPA-Leitlinien"><table><thead><tr>${['Nummer', 'Leitlinie', 'Veröffentlicht', 'Anzuwenden ab', 'Erklärung', 'Hinweis'].map((name) => `<th>${name}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`
      : '<p>Die Übernahmetabelle ist noch nicht abgerufen.</p>'}</section>`;
}

/** Eingaben des Formulars im Aufbau der Schnittstelle. */
export function classificationBody(form, versionId, kinds) {
  return { version_id: versionId, ...Object.fromEntries(['adoption', 'relation', 'stance', 'reasoning'].map((name) => [name, form.get(name)])),
    scopes: Object.fromEntries(kinds.map((kind) => [kind, form.getAll(kind)])) };
}

async function mountPosition(root, id, setTitle, message = '') {
  const data = await request(`${API}/positions/${encodeURIComponent(id)}`);
  if (!root.isConnected) return;
  root.innerHTML = positionPage(data);
  const { reference, title } = data.position;
  setTitle(reference || (title.length > 60 ? title.slice(0, title.lastIndexOf(' ', 60)) + ' …' : title));
  const section = root.querySelector('[data-classification]'), status = section.querySelector('[role="status"]');
  status.textContent = message;
  if (message) section.scrollIntoView();
  const send = async (path, body, done, button) => {
    button.disabled = true;
    try {
      await request(`${API}/positions/${encodeURIComponent(id)}/classifications${path}`, body);
      if (root.isConnected) await mountPosition(root, id, setTitle, done);
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  };
  section.querySelector('[data-classify]').addEventListener('submit', (event) => {
    event.preventDefault();
    send('', classificationBody(new FormData(event.target), data.position.version_id, Object.keys(data.scopes)), 'Entwurf gespeichert.', event.target.querySelector('button'));
  });
  section.querySelector('[data-release]')?.addEventListener('click', (event) => send(`/${event.target.dataset.release}/release`, {}, 'Einordnung freigegeben.', event.target));
}

export async function mountPositions(root, id, setTitle) {
  if (id === 'uebernahmen') {
    root.innerHTML = adoptionsPage(await request(`${API}/adoptions`));
    setTitle('Übernahme der EIOPA-Leitlinien');
    return;
  }
  if (id) { await mountPosition(root, id, setTitle); return; }
  const first = await request(`${API}/positions`);
  if (!root.isConnected) return;
  const select = (name, label) => `<label>${label} <select name="${name}"><option value="">Alle</option>${Object.entries(first.filters[name]).map(([code, text]) =>
    `<option value="${escapeHtml(code)}">${escapeHtml(text)}</option>`).join('')}</select></label>`;
  root.innerHTML = `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Aufsicht</h1><p>${HINT}</p><p><a href="${positionHref('uebernahmen')}">Übernahme der EIOPA-Leitlinien durch die BaFin</a></p></div>
    <section class="detail-panel"><form class="application-form"><label>Nummer oder Begriff <input type="search" name="q" maxlength="200"></label>${select('source', 'Quelle')}${select('kind', 'Dokumentart')}${
    select('state', 'Status')}${select('stance', 'Eigene Haltung')}<button class="primary-button">Suchen</button></form><div data-results aria-live="polite"></div></section>`;
  setTitle('Aufsicht');
  const list = root.querySelector('[data-results]'), empty = 'Keine Position gefunden.';
  list.innerHTML = positionList(first, empty);
  let filter = '';
  const load = pagedList(list, (page) => `${API}/positions?page=${page}${filter}`, empty, positionList);
  root.querySelector('form').addEventListener('submit', (event) => {
    event.preventDefault();
    filter = '&' + new URLSearchParams([...new FormData(event.target)].map(([name, value]) => [name, value.trim()]));
    load(1);
  });
}
