import { moduleHref, processHref } from './navigation.mjs';
import { eventCards, loadEvents, processEvents } from './technical-workspace/business-events.mjs';

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

export function processLayers(steps) {
  const remaining = new Map(steps.map((step) => [step.id, step]));
  if (remaining.size !== steps.length) throw new Error('Doppelte Schritt-ID');
  const placed = new Set();
  const layers = [];
  while (remaining.size) {
    const ready = [...remaining.values()].filter((step) => step.depends_on.every((id) => placed.has(id)));
    if (!ready.length) throw new Error('Ungültige Prozessabhängigkeiten');
    layers.push(ready);
    for (const step of ready) {
      placed.add(step.id);
      remaining.delete(step.id);
    }
  }
  return layers;
}

function moduleLinks(ids, modules) {
  return ids.map((id) => {
    const module = modules.find((item) => item.id === id);
    return module ? '<a href="/technik' + moduleHref(id) + '">' + escapeHtml(module.name) + '</a>' : '';
  }).join('');
}

export function databaseStepView(spec, datasets) {
  if (!spec) return '<p class="panel-copy">Keine Datenbankspezifikation vorhanden.</p>';
  const states = { implemented: 'Umgesetzt', partial: 'Teilweise umgesetzt', planned: 'Geplant' };
  const operations = { read: 'Lesen', append: 'Ergänzen', revise: 'Ändern', project: 'Projektion aktualisieren' };
  const transactions = { read_only: 'Lesend', atomic: 'Gemeinsame Transaktion', separate: 'Separater Vorgang', planned: 'Geplant' };
  const rows = spec.accesses.map((access) => {
    const data = datasets.find((item) => item.id === access.data);
    return '<li>' + escapeHtml(operations[access.operation] || access.operation) + ' · ' +
      escapeHtml(data?.description || access.data) + ' <small>' +
      escapeHtml(data?.tables?.join(', ') || (data?.history === 'code' ? 'Programmkatalog' : 'Geplant')) + '</small></li>';
  }).join('');
  return '<h3 class="step-subtitle">Datenbankverhalten</h3><p class="panel-copy">' +
    escapeHtml(states[spec.state] || spec.state) + ' · ' + escapeHtml(transactions[spec.transaction] || spec.transaction) +
    '</p><p class="panel-copy">' + escapeHtml(spec.scope) + '</p><ul class="responsibilities">' + rows +
    '</ul>' + (spec.rules.length ? '<h3 class="step-subtitle">Bedingungen</h3><ul class="responsibilities">' +
      spec.rules.map((rule) => '<li>' + escapeHtml(rule) + '</li>').join('') + '</ul>' : '') +
    (spec.events.length ? '<p class="panel-copy">Ereignisse · ' + spec.events.map(escapeHtml).join(', ') + '</p>' : '');
}

function catalogView(processes) {
  return '<div class="page-heading"><div class="eyebrow">Zusammenarbeit</div><h1>Prozesswege</h1>' +
    '<p>Wähle einen Ablauf aus, um Schritte und beteiligte Fachmodule anzusehen.</p></div>' +
    '<div class="process-cards">' + processes.map((process) =>
      '<a class="process-card" href="' + processHref(process.id) + '"><span class="eyebrow">Prozess</span>' +
      '<h2>' + escapeHtml(process.title) + '</h2><p>' + escapeHtml(process.description) + '</p>' +
      '<small>' + process.steps.length + ' Schritte · Ablauf ansehen →</small></a>'
    ).join('') + '</div><section id="process-events" class="process-events"></section>';
}

/** Vorgänge stehen unter den Prozessen. Ohne sie bleibt die Prozessübersicht nutzbar. */
async function showEvents(container, view) {
  const section = container.querySelector('#process-events');
  try {
    section.innerHTML = view(await loadEvents());
  } catch (error) {
    section.innerHTML = '<div class="notice">' + escapeHtml(error.message) + '</div>';
  }
}

function drawConnections(canvas, steps) {
  const svg = canvas.querySelector('.process-connections');
  const bounds = canvas.getBoundingClientRect();
  const nodes = new Map([...canvas.querySelectorAll('[data-step]')].map((node) => [node.dataset.step, node.getBoundingClientRect()]));
  svg.setAttribute('viewBox', '0 0 ' + bounds.width + ' ' + bounds.height);
  const paths = steps.flatMap((step) => step.depends_on.map((id) => {
    const from = nodes.get(id);
    const to = nodes.get(step.id);
    if (!from || !to) return '';
    const x1 = from.left + from.width / 2 - bounds.left;
    const y1 = from.bottom - bounds.top;
    const x2 = to.left + to.width / 2 - bounds.left;
    const y2 = to.top - bounds.top;
    const middle = (y1 + y2) / 2;
    return '<path d="M' + x1 + ' ' + y1 + ' C' + x1 + ' ' + middle + ' ' + x2 + ' ' + middle + ' ' + x2 + ' ' + y2 + '" marker-end="url(#process-arrow)"/>';
  })).join('');
  svg.innerHTML = '<defs><marker id="process-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">' +
    '<path d="M0 0 10 5 0 10z" fill="#648572"/></marker></defs>' + paths;
}

function detailView(container, process, modules, databaseSpecs) {
  const layers = processLayers(process.steps);
  container.innerHTML = '<a class="back-link" href="#/processes">← Alle Prozesse</a>' +
    '<div class="page-heading"><div class="eyebrow">Prozessübersicht</div><h1>' + escapeHtml(process.title) + '</h1>' +
    '<p>' + escapeHtml(process.description) + '</p></div>' +
    '<section class="detail-panel"><h2>Ablauf</h2><p class="panel-copy">Wähle einen Schritt. Pfeile zeigen seine Voraussetzungen.</p>' +
    '<div class="process-scroll"><div class="process-canvas"><svg class="process-connections" aria-hidden="true"></svg>' +
    layers.map((layer) => '<div class="process-column">' + layer.map((step) =>
      '<button class="process-node" data-step="' + escapeHtml(step.id) + '" aria-pressed="false">' +
      '<small>Schritt ' + (process.steps.indexOf(step) + 1) + '</small><strong>' + escapeHtml(step.title) + '</strong></button>'
    ).join('') + '</div>').join('') + '</div></div></section><section class="detail-panel" id="step-details"></section><section id="process-events"></section>';

  const canvas = container.querySelector('.process-canvas');
  const buttons = [...canvas.querySelectorAll('[data-step]')];
  const details = container.querySelector('#step-details');
  function selectStep(id) {
    const step = process.steps.find((item) => item.id === id);
    if (!step) return;
    buttons.forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.step === id)));
    const prerequisites = step.depends_on.map((dependency) => process.steps.find((item) => item.id === dependency)?.title).filter(Boolean);
    const dbStep = databaseSpecs?.workflows.find((item) => item.id === process.id)?.steps.find((item) => item.id === id);
    details.innerHTML = '<div class="eyebrow">Ausgewählter Schritt</div><h2>' + escapeHtml(step.title) + '</h2>' +
      '<p class="panel-copy">' + escapeHtml(step.description) + '</p><h3 class="step-subtitle">Voraussetzungen</h3>' +
      '<p class="panel-copy">' + (prerequisites.length ? prerequisites.map(escapeHtml).join(' · ') : 'Keine vorherigen Schritte') + '</p>' +
      '<h3 class="step-subtitle">Beteiligte Fachmodule</h3><div class="process-module-links">' + moduleLinks(step.modules, modules) + '</div>' +
      databaseStepView(dbStep, databaseSpecs?.datasets || []);
  }
  buttons.forEach((button) => button.addEventListener('click', () => selectStep(button.dataset.step)));
  selectStep(layers[0][0].id);
  const redraw = () => {
    if (canvas.isConnected) drawConnections(canvas, process.steps);
  };
  requestAnimationFrame(redraw);
  if (typeof ResizeObserver !== 'undefined') {
    const observer = new ResizeObserver(() => {
      if (!canvas.isConnected) observer.disconnect();
      else redraw();
    });
    observer.observe(canvas);
  }
}

export async function renderProcesses(container, route, modules, setTitle) {
  container.innerHTML = '<div class="notice">Prozesse werden geladen …</div>';
  try {
    const response = await fetch('/api/technical/processes');
    if (!response.ok) throw new Error('Prozesse konnten nicht geladen werden.');
    const { processes } = await response.json();
    if (!container.isConnected) return;
    if (route.page === 'processes') {
      container.innerHTML = catalogView(processes);
      await showEvents(container, eventCards);
    } else {
      const process = processes.find((item) => item.id === route.id);
      if (!process) {
        container.innerHTML = '<div class="notice">Prozess nicht gefunden. <a href="#/processes">Alle Prozesse</a></div>';
        return;
      }
      let databaseSpecs = null;
      try {
        const specs = await fetch('/api/technical/database-specifications');
        if (specs.ok) databaseSpecs = await specs.json();
      } catch { /* Prozessansicht bleibt auch ohne Spezifikation verfügbar. */ }
      if (!container.isConnected) return;
      setTitle(process.title);
      detailView(container, process, modules, databaseSpecs);
      await showEvents(container, (data) => processEvents(data, process.id));
    }
  } catch {
    if (container.isConnected) container.innerHTML = '<div class="notice">Prozesse konnten nicht geladen werden. <a href="#/processes">Zur Prozessübersicht</a></div>';
  }
}
