/** Vorgangskatalog: Übersicht aller Vorgänge und Einzelansicht mit Pfaden, Voraussetzungen und Folgen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { eventHref, processHref, stateHref } from '../navigation.mjs';
import { loadOpinions, ratingText } from '../shared/opinions.mjs';
import { bindPaths, eventSteps, pathDiagram, pathTable } from './event-paths.mjs';

const CATEGORIES = [['application', 'Angebot, Antrag und Abschluss'], ['customer', 'Kunde und Datenschutz'], ['change', 'Änderung am Vertrag'],
  ['term', 'Laufzeit'], ['billing', 'Rechnung, Zahlung und Mahnung'], ['termination', 'Beendigung'], ['claim', 'Schaden'],
  ['operation', 'Dokumente und Prüflisten'], ['account', 'Konten und Anmeldung'], ['experiment', 'Experimente'], ['market', 'Marktkatalog'], ['development', 'Produktentwicklung'], ['compliance', 'Recht und Aufsicht']];
const INITIATORS = { customer: 'Kunde', insurer: 'Versicherer', third_party: 'Dritte', user: 'Inhaber des Kontos' };
const EXECUTION = { catalog: 'Der Katalog steuert die Folgen.', process: 'Der Ablauf führt die Folgen selbst aus, der Katalog beschreibt sie.' };
const STATES = { implemented: 'Umgesetzt', planned: 'Geplant' };

export const loadEvents = () => request('/api/technical/business-events');

const touched = (subjects, events) => subjects.filter((subject) => events.some((e) => e.paths.some((p) => p.subject === subject.code)));
const versionsText = (entry) => `${entry.line}, ${entry.product} (${entry.versions.join(', ')})`;
const GENERAL = 'Alle Sparten und Produkte';
/** Vorgänge eines Produkts samt den übergreifenden, in der Reihenfolge der Bereiche. */
const eventsOf = (entry, general) => CATEGORIES.flatMap(([code]) => [...entry.catalog.events, ...general.events].filter((event) => event.category === code));
const unique = (events) => [...new Map(events.map((event) => [event.code, event])).values()];

function cards(subjects, events) {
  return `<div class="process-cards event-cards">${events.map((event) =>
    `<a class="process-card" href="${escapeHtml(eventHref(event.code))}"><h4>${escapeHtml(event.label)}${
      event.state === 'planned' ? ' <span class="event-planned">Geplant</span>' : ''}</h4>
    <p>${escapeHtml(touched(subjects, [event]).map((subject) => subject.label).join(', '))}</p>
    <small>${event.paths.length} ${event.paths.length === 1 ? 'Pfad' : 'Pfade'} →</small></a>`).join('')}</div>`;
}

/** Kacheln je Bereich. Sie stehen auch auf der Seite der Prozesse. */
export function eventCards({ subjects, catalogs, general }) {
  const events = unique(catalogs.flatMap((entry) => eventsOf(entry, general)));
  return `<div class="page-heading"><div class="eyebrow">Vorgangskatalog</div><h2>Vorgänge</h2>
    <p>${events.length} Vorgänge. Jeder führt von einem Startzustand zu einem Endzustand. <a href="${eventHref()}">Alle Pfade ansehen</a></p></div>` +
    CATEGORIES.map(([category, title]) => {
      const own = events.filter((event) => event.category === category);
      return own.length ? `<h3 class="step-subtitle">${title}</h3>${cards(subjects, own)}` : '';
    }).join('');
}

/** Vorgänge eines grafischen Prozesses, in dessen Reihenfolge. */
export function processEvents({ subjects, catalogs, general, processes }, id) {
  const events = new Map(catalogs.flatMap((entry) => [...entry.catalog.events, ...general.events]).map((event) => [event.code, event]));
  const own = (processes[id] || []).map((code) => events.get(code)).filter(Boolean);
  return own.length ? `<section class="detail-panel"><h2>Vorgänge in diesem Prozess</h2>${cards(subjects, own)}</section>` : '';
}

function subjectPanel(subject, events) {
  return `<section class="detail-panel" id="gegenstand-${escapeHtml(subject.code)}"><div class="eyebrow">Gegenstand</div><h2>${escapeHtml(subject.label)}</h2>
    <div class="process-scroll" tabindex="0" role="region" aria-label="${escapeHtml(`Grafik für ${subject.label}`)}">${
      pathDiagram(subject, eventSteps(events, subject.code))}</div>
    ${subject.note ? `<p class="panel-copy">${escapeHtml(subject.note)}</p>` : ''}
    <h3 class="step-subtitle">Pfade</h3>${pathTable(subject, events)}
    <details><summary>Bedeutung der Zustände</summary><dl class="profile-properties">${subject.states.map((state) =>
      `<dt><a href="${escapeHtml(stateHref(subject.code, state.code))}">${escapeHtml(state.label)}</a> <code>${escapeHtml(`${subject.code}.${state.code}`)}</code></dt><dd>${escapeHtml(state.description)}</dd>`).join('')}</dl></details></section>`;
}

export function catalogPage({ subjects, catalogs, general }, selected = 0) {
  const entry = catalogs[selected], events = eventsOf(entry, general), shown = touched(subjects, events);
  const choice = catalogs.length > 1 ? `<label class="db-label">Produktversion <select id="event-catalog">${catalogs.map((item, i) =>
    `<option value="${i}"${i === selected ? ' selected' : ''}>${escapeHtml(versionsText(item))}</option>`).join('')}</select></label>`
    : `<p class="panel-copy">Vorgänge am Vertrag und am Schaden gelten für ${escapeHtml(versionsText(entry))}.</p>`;
  return `<a class="back-link" href="#/processes">← Alle Prozesse</a><div class="page-heading"><div class="eyebrow">${escapeHtml(entry.catalog.version)} · ${escapeHtml(general.version)}</div>
    <h1>Vorgangskatalog</h1><p>${events.length} Vorgänge mit ihren Pfaden von Startzuständen zu Endzuständen.
    Ein Vorgang kann mehrere Gegenstände betreffen, etwa Vertrag und Lastschriftmandat.
    ${general.events.length} davon laufen in allen Sparten gleich ab.</p></div>${choice}
    <nav class="process-module-links" aria-label="Gegenstände">${shown.map((subject) =>
      `<button type="button" class="path-jump" data-jump="gegenstand-${escapeHtml(subject.code)}">${escapeHtml(subject.label)}</button>`).join('')}</nav>
    ${shown.map((subject) => subjectPanel(subject, events)).join('')}`;
}

/** Fristen und Folgen können je Produktversion abweichen, dann steht der Vorgang einmal je Katalog. */
export function eventPage({ subjects, catalogs, general }, code, opinions = null) {
  const found = [...catalogs, { catalog: general }].map((entry) => ({ entry, event: entry.catalog.events.find((event) => event.code === code) })).filter((item) => item.event);
  if (!found.length) return null;
  const back = `<a class="back-link" href="${eventHref()}">← Vorgangskatalog</a>`;
  return `${back}<div class="page-heading"><div class="eyebrow">Vorgang <code>${escapeHtml(code)}</code></div><h1>${escapeHtml(found[0].event.label)}</h1></div>` +
    found.map(({ entry, event }) => `<section class="detail-panel"><div class="eyebrow">${escapeHtml(entry.line ? versionsText(entry) : GENERAL)}</div><h2>Ablauf</h2>
      <dl class="profile-properties"><dt>Auslöser</dt><dd>${escapeHtml(INITIATORS[event.initiator] || event.initiator)}</dd>
      <dt>Ausgelöst über</dt><dd>${event.triggers.length ? event.triggers.map(escapeHtml).join(', ') : 'Noch nicht auslösbar'}</dd>
      <dt>Mitarbeitende</dt><dd>${event.staff ? `${escapeHtml(event.staff.role)}: ${escapeHtml(event.staff.description)} <a href="#/staff-tasks/${encodeURIComponent(event.staff.task)}">${escapeHtml(event.staff.title)}</a>` : 'Nicht beteiligt'}</dd>
      <dt>Beteiligung laut Gutachten</dt><dd>${ratingText(opinions, code)}</dd>
      <dt>Wirksam</dt><dd>${escapeHtml(event.effective_rule)}</dd>
      <dt>Vorfrist</dt><dd>${event.notice_days === null ? 'Keine eigene Vorfrist im Katalog' : `${event.notice_days} Tage${
        event.notice_months ? `, mindestens ${event.notice_months} ${event.notice_months === 1 ? 'Monat' : 'Monate'}` : ''}${event.delivery_days ? `, ab dem angenommenen Zugang nach ${event.delivery_days} Tagen` : ''}`}</dd>
      ${event.legal_basis ? `<dt>Vorschriften</dt><dd>${escapeHtml(event.legal_basis)}</dd>` : ''}
      <dt>Voraussetzungen</dt><dd>${event.preconditions.length ? event.preconditions.map(escapeHtml).join('<br>') : 'Keine besonderen Voraussetzungen'}</dd>
      <dt>Ausführung</dt><dd>${event.state === 'planned' ? 'Noch nicht umgesetzt.' : EXECUTION[event.executed_by]}</dd>
      ${event.processes.length ? `<dt>Prozess</dt><dd>${event.processes.map((item) => `<a href="${escapeHtml(processHref(item.id))}">${escapeHtml(item.title)}</a>`).join(', ')}</dd>` : ''}
      <dt>Stand</dt><dd>${escapeHtml(STATES[event.state] || event.state)}</dd></dl>
      <h3 class="step-subtitle">Folgen in Reihenfolge</h3><ol class="responsibilities">${event.consequences.map((item) =>
        `<li>${escapeHtml(item.description)} ${item.code ? `<small><code>${escapeHtml(item.code)}</code>${
        item.after_end ? ' · auch nach Vertragsende' : ''}${item.without_contract ? ' · auch ohne Vertrag' : ''}</small>` : ''}</li>`).join('')}</ol></section>` +
      touched(subjects, [event]).map((subject) => subjectPanel(subject, [event])).join('')).join('');
}

/** Pfade eines Zustands nach Richtung. Pfade, die ihn nicht verlassen, stehen für sich. */
const DIRECTIONS = [
  ['in', 'So entsteht der Zustand', 'Führt hierher', (path, code) => path.to === code && path.from !== code],
  ['out', 'So geht es weiter', 'Führt weiter', (path, code) => path.from === code && path.to !== code],
  ['stay', 'Vorgänge ohne Zustandswechsel', 'Zustand bleibt', (path, code) => path.from === code && path.to === code]];
const EMPTY = { in: 'Kein Vorgang führt in diesen Zustand.', out: 'Kein Vorgang führt aus diesem Zustand heraus.' };

function directed(events, subject, state, matches) {
  return events.map((event) => ({ ...event, paths: event.paths.filter((path) => path.subject === subject.code && matches(path, state.code)) }))
    .filter((event) => event.paths.length);
}

/** Alle Prozesse, deren Vorgänge den Zustand berühren. Vorgänge ohne grafischen Prozess stehen mit ihren Auslösern am Ende. */
function stateProcesses(sections) {
  const groups = new Map(), other = { title: 'Ohne eigene Prozessansicht', directions: [] };
  for (const { text, events } of sections) {
    for (const event of events) {
      for (const process of event.processes.length ? event.processes : [null]) {
        if (process && !groups.has(process.id)) groups.set(process.id, { ...process, directions: [] });
        const { directions } = process ? groups.get(process.id) : other;
        let direction = directions.find((item) => item.text === text);
        if (!direction) directions.push(direction = { text, events: [] });
        direction.events.push(event);
      }
    }
  }
  const all = [...groups.values(), ...(other.directions.length ? [other] : [])];
  return `<section class="detail-panel"><h2>Verbundene Prozesse</h2>${all.length ? `<div class="db-scroll path-table" tabindex="0" role="region" aria-label="Verbundene Prozesse"><table>
    <thead><tr><th>Prozess</th><th>Richtung</th><th>Vorgänge</th></tr></thead><tbody>${all.flatMap((group) => group.directions.map((direction) =>
      `<tr><td>${group.id ? `<a href="${escapeHtml(processHref(group.id))}">${escapeHtml(group.title)}</a>` : group.title}</td><td>${direction.text}</td>
      <td>${direction.events.map((event) => `<a href="${escapeHtml(eventHref(event.code))}">${escapeHtml(event.label)}</a>${
        group.id || !event.triggers.length ? '' : ` <small>(${event.triggers.map(escapeHtml).join(', ')})</small>`}`).join('<br>')}</td></tr>`)).join('')}</tbody></table></div>`
    : '<p class="panel-copy">Kein Vorgang berührt diesen Zustand.</p>'}</section>`;
}

/** Ein Zustand mit allen Vorgängen und Prozessen, die zu ihm hin oder von ihm weg führen. ``id`` ist ``gegenstand.zustand``. */
export function statePage({ subjects, catalogs, general }, id) {
  const [subjectCode, stateCode] = id.split('.');
  const subject = subjects.find((item) => item.code === subjectCode), state = subject?.states.find((item) => item.code === stateCode);
  if (!state) return null;
  // Produktversionen mit gleichen Pfaden an diesem Zustand stehen zusammen.
  const variants = new Map();
  for (const entry of catalogs) {
    const sections = DIRECTIONS.map(([key, title, text, matches]) => ({ key, title, text, events: directed(eventsOf(entry, general), subject, state, matches) }));
    const same = JSON.stringify(sections.map((section) => section.events.map((event) => [event.code, event.paths])));
    if (!variants.has(same)) variants.set(same, { sections, names: [] });
    variants.get(same).names.push(versionsText(entry));
  }
  return `<a class="back-link" href="${eventHref()}">← Vorgangskatalog</a><div class="page-heading"><div class="eyebrow">Zustand <code>${escapeHtml(id)}</code></div>
    <h1>${escapeHtml(`${subject.label}: ${state.label}`)}</h1><p>${escapeHtml(state.description)}</p></div>
    <nav class="process-module-links" aria-label="${escapeHtml(`Zustände von ${subject.label}`)}">${subject.states.map((item) =>
      `<a href="${escapeHtml(stateHref(subject.code, item.code))}"${item === state ? ' aria-current="page"' : ''}>${escapeHtml(item.label)}</a>`).join('')}</nav>
    ${subject.note ? `<p class="panel-copy">${escapeHtml(subject.note)}</p>` : ''}` +
    [...variants.values()].map(({ sections, names }) => (variants.size > 1 ? `<h2>${names.map(escapeHtml).join('<br>')}</h2>` : '') +
      sections.map(({ key, title, events }) => (events.length || EMPTY[key] ? `<section class="detail-panel"><h2>${title}</h2>${events.length
        ? `<div class="process-scroll" tabindex="0" role="region" aria-label="${escapeHtml(`Grafik: ${title}`)}">${pathDiagram(subject, eventSteps(events, subject.code), key)}</div>`
        : `<p class="panel-copy">${EMPTY[key]}</p>`}</section>` : '')).join('') + stateProcesses(sections)).join('');
}

export async function mountBusinessEvents(root, { page, id }, setTitle) {
  root.innerHTML = '<div class="notice">Vorgänge werden geladen …</div>';
  try {
    const [data, opinions] = await Promise.all([loadEvents(), id && page !== 'event-state' ? loadOpinions() : null]);
    if (!root.isConnected) return;
    if (id) {
      const [view, name] = page === 'event-state' ? [statePage, 'Zustand'] : [eventPage, 'Vorgang'];
      root.innerHTML = view(data, id, opinions) || `<div class="notice">${name} nicht gefunden. <a href="${eventHref()}">Zum Vorgangskatalog</a></div>`;
      const title = root.querySelector('h1');
      if (title) setTitle(title.textContent);
    } else {
      root.innerHTML = catalogPage(data);
      root.addEventListener('change', (event) => {
        if (event.target.id === 'event-catalog') root.innerHTML = catalogPage(data, Number(event.target.value));
      });
      root.addEventListener('click', (event) => {
        const jump = event.target.closest('[data-jump]');
        if (jump) root.querySelector(`#${jump.dataset.jump}`).scrollIntoView({ behavior: 'smooth' });
      });
    }
    bindPaths(root);
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
