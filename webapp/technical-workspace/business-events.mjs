/** Vorgangskatalog: Übersicht aller Vorgänge und Einzelansicht mit Pfaden, Voraussetzungen und Folgen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { eventHref, processHref } from '../navigation.mjs';
import { bindPaths, eventSteps, pathDiagram, pathTable } from './event-paths.mjs';

const CATEGORIES = [['application', 'Angebot, Antrag und Abschluss'], ['customer', 'Kunde und Datenschutz'], ['change', 'Änderung am Vertrag'],
  ['term', 'Laufzeit'], ['billing', 'Rechnung, Zahlung und Mahnung'], ['termination', 'Beendigung'], ['claim', 'Schaden'],
  ['operation', 'Dokumente und Prüflisten'], ['account', 'Konten und Anmeldung'], ['compliance', 'Recht und Aufsicht']];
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
      `<dt>${escapeHtml(state.label)} <code>${escapeHtml(`${subject.code}.${state.code}`)}</code></dt><dd>${escapeHtml(state.description)}</dd>`).join('')}</dl></details></section>`;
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
export function eventPage({ subjects, catalogs, general }, code) {
  const found = [...catalogs, { catalog: general }].map((entry) => ({ entry, event: entry.catalog.events.find((event) => event.code === code) })).filter((item) => item.event);
  if (!found.length) return null;
  const back = `<a class="back-link" href="${eventHref()}">← Vorgangskatalog</a>`;
  return `${back}<div class="page-heading"><div class="eyebrow">Vorgang <code>${escapeHtml(code)}</code></div><h1>${escapeHtml(found[0].event.label)}</h1></div>` +
    found.map(({ entry, event }) => `<section class="detail-panel"><div class="eyebrow">${escapeHtml(entry.line ? versionsText(entry) : GENERAL)}</div><h2>Ablauf</h2>
      <dl class="profile-properties"><dt>Auslöser</dt><dd>${escapeHtml(INITIATORS[event.initiator] || event.initiator)}</dd>
      <dt>Ausgelöst über</dt><dd>${event.triggers.length ? event.triggers.map(escapeHtml).join(', ') : 'Noch nicht auslösbar'}</dd>
      <dt>Wirksam</dt><dd>${escapeHtml(event.effective_rule)}</dd>
      <dt>Vorfrist</dt><dd>${event.notice_days === null ? 'Keine eigene Vorfrist im Katalog' : `${event.notice_days} Tage`}</dd>
      <dt>Voraussetzungen</dt><dd>${event.preconditions.length ? event.preconditions.map(escapeHtml).join('<br>') : 'Keine besonderen Voraussetzungen'}</dd>
      <dt>Ausführung</dt><dd>${event.state === 'planned' ? 'Noch nicht umgesetzt.' : EXECUTION[event.executed_by]}</dd>
      ${event.processes.length ? `<dt>Prozess</dt><dd>${event.processes.map((item) => `<a href="${escapeHtml(processHref(item.id))}">${escapeHtml(item.title)}</a>`).join(', ')}</dd>` : ''}
      <dt>Stand</dt><dd>${escapeHtml(STATES[event.state] || event.state)}</dd></dl>
      <h3 class="step-subtitle">Folgen in Reihenfolge</h3><ol class="responsibilities">${event.consequences.map((item) =>
        `<li>${escapeHtml(item.description)} ${item.code ? `<small><code>${escapeHtml(item.code)}</code>${
        item.after_end ? ' · auch nach Vertragsende' : ''}${item.without_contract ? ' · auch ohne Vertrag' : ''}</small>` : ''}</li>`).join('')}</ol></section>` +
      touched(subjects, [event]).map((subject) => subjectPanel(subject, [event])).join('')).join('');
}

export async function mountBusinessEvents(root, code, setTitle) {
  root.innerHTML = '<div class="notice">Vorgänge werden geladen …</div>';
  try {
    const data = await loadEvents();
    if (!root.isConnected) return;
    if (code) {
      root.innerHTML = eventPage(data, code) || `<div class="notice">Vorgang nicht gefunden. <a href="${eventHref()}">Zum Vorgangskatalog</a></div>`;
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
