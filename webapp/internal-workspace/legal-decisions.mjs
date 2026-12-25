/** Entscheidungen der Rechtsdatenbank: Suche, einzelne Entscheidung und Liste an einer Vorschrift. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const API = '/api/internal/legal';
export const HINT = 'Zitate sind automatisch erkannt und nicht juristisch geprüft. Der Bestand ist eine Auswahl. Ob eine Entscheidung rechtskräftig oder überholt ist, prüft die Rechtsdatenbank nicht.';

export const decisionHref = (id) => '#/legal/entscheidungen' + (id ? '/' + encodeURIComponent(id) : '');
const provisionHref = (item) => `#/legal/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}`;
const day = (value) => escapeHtml(dayOf(value));
const short = (text, length = 420) => (text.length > length ? text.slice(0, text.lastIndexOf(' ', length)) + ' …' : text);
const label = (item) => [item.court, item.kind, 'vom', item.decided_on.slice(0, 10), '·', item.file_numbers].filter(Boolean).join(' ');

function places(item) {
  const shown = item.places.slice(0, 8), more = item.places.length - shown.length;
  return [item.given ? 'Als Norm der Entscheidung angegeben' : '', shown.length ? `Zitiert in ${shown.join(', ')}${more > 0 ? ` und ${more} weiteren Stellen` : ''}` : '']
    .filter(Boolean).join(' · ');
}

export function decisionCard(item) {
  const text = item.lead || item.title;
  return `<article class="legal-decision"><h3><a href="${decisionHref(item.id)}">${escapeHtml(label(item))}</a></h3>${
    text ? `<p>${escapeHtml(short(text))}</p>` : ''}${item.places ? `<p class="panel-copy">${escapeHtml(places(item))}</p>` : ''}${
    (item.unclear || []).map((reason) => `<p><span class="badge legal-unclear">Unklar</span> ${escapeHtml(reason)}</p>`).join('')}</article>`;
}

export function decisionList({ decisions, total, page, size }, empty) {
  if (!total) return `<p>${escapeHtml(empty)}</p>`;
  return `<p class="panel-copy">${total === 1 ? '1 Entscheidung' : `${Number(total)} Entscheidungen`}</p>${decisions.map(decisionCard).join('')}${pager(total, page, size)}`;
}

export function pager(total, page, size) {
  const last = Math.max(1, Math.ceil(total / size));
  return last > 1
    ? `<div class="db-pagination"><button type="button" data-page="${page - 1}"${page <= 1 ? ' disabled' : ''}>Zurück</button><span>Seite ${Number(page)} von ${last}</span>
      <button type="button" data-page="${page + 1}"${page >= last ? ' disabled' : ''}>Weiter</button></div>` : '';
}

/** Füllt ``list`` und blättert. ``address`` liefert die Adresse zu einer Seite, ``render`` die Darstellung. */
export function pagedList(list, address, empty, render = decisionList) {
  let latest = 0;
  const load = async (page) => {
    const current = ++latest;
    try {
      const data = await request(address(page));
      if (current === latest && list.isConnected) list.innerHTML = render(data, empty);
    } catch (error) {
      if (current === latest && list.isConnected) list.innerHTML = `<p>${escapeHtml(error.message)}</p>`;
    }
  };
  list.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-page]');
    if (!button) return;
    await load(Number(button.dataset.page));
    list.closest('section').scrollIntoView();
  });
  return load;
}

export const citingSection = '<section class="detail-panel"><h2>Entscheidungen zu dieser Vorschrift</h2><div data-citing>Entscheidungen werden geladen …</div></section>';

export function mountCiting(root, act, key) {
  const list = root.querySelector('[data-citing]');
  return pagedList(list, (page) => `${API}/acts/${act}/provisions/${key}/decisions?page=${page}`, 'Im Bestand nennt keine Entscheidung diese Vorschrift.')(1);
}

/** Wortlaut in Abschnitten mit Randnummern, in der Sprache der Quelle. */
export function passageSections(passages, language = 'de') {
  const sections = [];
  for (const passage of passages) {
    if (sections.at(-1)?.name !== passage.section) sections.push({ name: passage.section, passages: [] });
    sections.at(-1).passages.push(passage);
  }
  return sections.map(({ name, passages: items }) => `<section class="detail-panel legal-text" lang="${escapeHtml(language)}">${name ? `<h2>${escapeHtml(name)}</h2>` : ''}${items.map((passage) =>
    `<div class="legal-passage"${passage.number ? ` id="rn-${escapeHtml(passage.number)}"` : ''}><span class="legal-number">${escapeHtml(passage.number)}</span><div>${
      passage.text.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('')}</div></div>`).join('')}</section>`).join('');
}

export const LANGUAGES = { de: 'Deutsch', en: 'Englisch', fr: 'Französisch' };

const RESULTS = { complete: 'vollständig', partial: 'mit Fehlern', failed: 'gescheitert' };

export const runLines = (runs) => runs.filter((run) => run.last).map((run) => `<p class="panel-copy">${escapeHtml(run.source)}: Abruf am ${day(run.last.recorded_at)} ${
  RESULTS[run.last.result]}${run.last.result === 'complete' ? '' : `. ${escapeHtml(run.last.detail)}`}</p>`).join('');

/** Oberlandes- und Landgerichte erscheinen zusammengefasst, alle anderen einzeln. */
function courtCounts(courts) {
  const groups = new Map();
  for (const { court, count } of courts) {
    const kind = court.startsWith('OLG ') ? 'Oberlandesgerichte' : court.startsWith('LG ') ? 'Landgerichte' : court;
    const found = groups.get(kind) ?? { count: 0, courts: 0 };
    groups.set(kind, { count: found.count + Number(count), courts: found.courts + 1 });
  }
  return [...groups].sort((a, b) => b[1].count - a[1].count).map(([kind, found]) => `${kind}${kind.endsWith('gerichte') ? ` (${found.courts})` : ''}: ${found.count}`);
}

export function decisionOverview({ courts, runs }) {
  const total = courts.reduce((sum, court) => sum + court.count, 0);
  return `<section class="detail-panel"><h2>Rechtsprechung</h2>${total
    ? `<p>${courtCounts(courts).map(escapeHtml).join(' · ')}</p><p><a href="${decisionHref()}">Entscheidungen durchsuchen</a></p>`
    : '<p>Noch keine Entscheidungen. Der Abruf startet auf dem Server mit <code>python3 -m backend.jobs.legal_decisions</code>.</p>'}${runLines(runs)}</section>`;
}

export function decisionPage(item) {
  const cited = item.citations.map((entry) => {
    const text = `${entry.name}${entry.given ? ' (Norm der Entscheidung)' : ''}`;
    return `<li>${entry.known ? `<a href="${provisionHref(entry)}">${escapeHtml(text)}</a>` : escapeHtml(text)}${
      entry.unclear ? ` <span class="badge legal-unclear">Unklar</span> ${escapeHtml(entry.unclear)}` : entry.known ? '' : ' <span class="panel-copy">nicht im Bestand</span>'}</li>`;
  }).join('');
  const text = `${item.language && item.language !== 'de' ? `<p class="notice">Es gibt keinen deutschen Text. Gezeigt wird die Fassung auf ${LANGUAGES[item.language]}. Verbindlich ist die Verfahrenssprache.</p>` : ''}${
    passageSections(item.passages.filter((passage) => passage.section !== 'Titelzeile'), item.language)}`;
  const missing = item.withdrawn_at ? `<section class="detail-panel"><p>Die Quelle hat diese Entscheidung zurückgezogen. Der Text wurde am ${day(item.withdrawn_at)} gelöscht.</p></section>`
    : '<section class="detail-panel"><p>Der Anbieter hat zu dieser Entscheidung keinen Text auf Deutsch, Englisch oder Französisch.</p></section>';
  return `<a class="back-link" href="${decisionHref()}">← Entscheidungen</a><div class="page-heading"><div class="eyebrow">${escapeHtml([item.court, item.panel].filter(Boolean).join(', '))}</div>
    <h1>${escapeHtml(item.file_numbers)}</h1><p>${escapeHtml(`${item.kind} vom ${item.decided_on}`)}${item.ecli ? ` · ${escapeHtml(item.ecli)}` : ''}</p>${
    item.title ? `<p>${escapeHtml(item.title)}</p>` : ''}<p><a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">Beim Anbieter öffnen</a></p></div>
    ${cited && !item.withdrawn_at ? `<section class="detail-panel"><h2>Genannte Vorschriften</h2><ul class="legal-cited">${cited}</ul></section>` : ''}${item.passages.length ? text : missing}<p class="scope-note">${HINT}</p>`;
}

export async function mountDecisions(root, id, setTitle) {
  if (id) {
    const { decision } = await request(`${API}/decisions/${encodeURIComponent(id)}`);
    if (!root.isConnected) return;
    root.innerHTML = decisionPage(decision);
    setTitle(`${decision.court} ${decision.file_numbers}`);
    return;
  }
  const { decisions: { courts } } = await request(`${API}/acts`);
  if (!root.isConnected) return;
  root.innerHTML = `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Entscheidungen</h1><p>${HINT}</p></div>
    <section class="detail-panel"><form class="application-form"><label>Aktenzeichen, ECLI oder Begriff im Leitsatz <input type="search" name="q" maxlength="200"></label>
      <label>Gericht <select name="court"><option value="">Alle</option>${courts.map(({ court }) => `<option>${escapeHtml(court)}</option>`).join('')}</select></label>
      <button class="primary-button">Suchen</button></form><div data-results aria-live="polite">Entscheidungen werden geladen …</div></section>`;
  setTitle('Entscheidungen');
  const form = root.querySelector('form');
  let filter = '';
  const load = pagedList(root.querySelector('[data-results]'), (page) => `${API}/decisions?page=${page}${filter}`, 'Keine Entscheidung gefunden.');
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const data = new FormData(form);
    filter = `&q=${encodeURIComponent(data.get('q').trim())}&court=${encodeURIComponent(data.get('court'))}`;
    load(1);
  });
  await load(1);
}
