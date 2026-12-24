/** Pfade der Vorgänge von Startzuständen zu Endzuständen, als Grafik und als Tabelle. */
import { escapeHtml } from '../shared/claims.mjs';
import { eventHref } from '../navigation.mjs';

const WIDTH = 910, STATE = { width: 192, height: 46 }, STEP = { x: 273, width: 364, height: 40 }, TOP = 34, GAP = 7;
const UNCHANGED = { code: '', label: 'Zustand bleibt' };

/** Übergänge der Vorgänge an einem Gegenstand. Pfade eines Vorgangs mit gleichem Ziel stehen in einem Schritt. */
export function eventSteps(events, subject) {
  const steps = new Map();
  for (const event of events) {
    const own = event.paths.filter((path) => path.subject === subject);
    for (const path of own) {
      const stays = path.unchanged && own.filter((other) => other.step === path.step).length > 1;
      const to = stays ? UNCHANGED.code : path.to, key = `${event.code}/${to}`;
      if (!steps.has(key)) steps.set(key, { event, from: [], to, conditions: new Set() });
      steps.get(key).from.push(path.from);
      steps.get(key).conditions.add(path.condition);
    }
  }
  return [...steps.values()].map(({ conditions, ...step }) =>
    ({ ...step, condition: conditions.size > 1 ? 'Bedingung je Startzustand, siehe Tabelle' : [...conditions][0] }));
}

const shorten = (text, limit) => (text.length > limit ? `${text.slice(0, limit - 1).trimEnd()}…` : text);

function column(states, x, height, side) {
  const pitch = height / states.length;
  return Object.fromEntries(states.map((state, i) => [state.code,
    { state, side, x, y: TOP + pitch * i + (pitch - STATE.height) / 2 }]));
}

function stateNode({ state, side, x, y }) {
  return `<g class="path-state${state.code ? '' : ' same'}" data-state="${side}:${escapeHtml(state.code)}">
    <rect class="diagram-node" x="${x}" y="${y}" width="${STATE.width}" height="${STATE.height}" rx="24"/>
    <text class="map-title" x="${x + STATE.width / 2}" y="${y + (state.code ? 21 : 29)}">${escapeHtml(state.label)}</text>
    ${state.code ? `<text class="diagram-fields" x="${x + STATE.width / 2}" y="${y + 38}">${escapeHtml(state.code)}</text>` : ''}
    <title>${escapeHtml(state.description || 'Der Startzustand gilt weiter.')}</title></g>`;
}

/** Links Startzustände, in der Mitte Vorgänge, rechts Endzustände. */
export function pathDiagram(subject, steps) {
  const order = [...subject.states.map((state) => state.code), UNCHANGED.code];
  const rank = (step) => order.indexOf(step.to) * 100 + step.from.reduce((sum, code) => sum + order.indexOf(code), 0) / step.from.length;
  const sorted = [...steps].sort((a, b) => rank(a) - rank(b));
  const starts = subject.states.filter((state) => steps.some((step) => step.from.includes(state.code)));
  const ends = [...subject.states, UNCHANGED].filter((state) => steps.some((step) => step.to === state.code));
  const height = Math.max(sorted.length * (STEP.height + GAP), Math.max(starts.length, ends.length) * (STATE.height + GAP));
  const left = column(starts, 6, height, 'from'), right = column(ends, WIDTH - STATE.width - 6, height, 'to');
  const pitch = height / sorted.length, marker = `path-arrow-${subject.code}`;
  const lines = [], nodes = [];
  sorted.forEach((step, i) => {
    const y = TOP + pitch * i + pitch / 2, end = right[step.to], endY = end.y + STATE.height / 2;
    const middle = STEP.x + STEP.width;
    const line = (states, d, arrow) => lines.push(`<path class="path-line" data-step="${i}" data-states="${escapeHtml(states)}" d="${d}"${
      arrow ? ` marker-end="url(#${marker})"` : ''}/>`);
    for (const code of step.from) {
      const start = left[code], startX = start.x + STATE.width, startY = start.y + STATE.height / 2;
      line(`from:${code}`, `M${startX} ${startY} C${startX + 45} ${startY} ${STEP.x - 45} ${y} ${STEP.x} ${y}`);
    }
    line(`to:${step.to}`, `M${middle} ${y} C${middle + 42} ${y} ${end.x - 48} ${endY} ${end.x - 2} ${endY}`, true);
    const label = (code) => (code ? subject.states.find((state) => state.code === code).label : UNCHANGED.label);
    const text = `${step.event.label}: ${step.from.map(label).join(', ')} → ${label(step.to)}${step.condition ? `. ${step.condition}` : ''}${step.event.state === 'planned' ? ' (geplant)' : ''}`;
    nodes.push(`<a href="${escapeHtml(eventHref(step.event.code))}" class="path-step${step.event.state === 'planned' ? ' planned' : ''}" data-step="${i}" aria-label="${escapeHtml(text)}">
      <rect class="diagram-node" x="${STEP.x}" y="${y - STEP.height / 2}" width="${STEP.width}" height="${STEP.height}" rx="9"/>
      <text class="map-table" x="${STEP.x + 12}" y="${y + (step.condition ? -3 : 4)}">${escapeHtml(step.event.label)}</text>
      ${step.condition ? `<text class="path-condition" x="${STEP.x + 12}" y="${y + 13}">${escapeHtml(shorten(step.condition, 62))}</text>` : ''}
      <title>${escapeHtml(text)}</title></a>`);
  });
  const heading = (x, text) => `<text class="map-database" x="${x}" y="20">${text}</text>`;
  return `<svg class="data-diagram path-diagram" viewBox="0 0 ${WIDTH} ${height + TOP + 8}" role="group" aria-label="${
    escapeHtml(`${subject.label}: Pfade von Startzuständen zu Endzuständen`)}">
    <defs><marker id="${marker}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 10 5 0 10z"/></marker></defs>
    ${heading(20, 'Startzustand')}${heading(STEP.x + 12, 'Vorgang')}${heading(WIDTH - STATE.width + 8, 'Endzustand')}
    ${lines.join('')}${[...Object.values(left), ...Object.values(right)].map(stateNode).join('')}${nodes.join('')}</svg>`;
}

export function pathTable(subject, events) {
  const label = (code) => escapeHtml(subject.states.find((state) => state.code === code).label);
  const rows = events.flatMap((event) => event.paths.filter((path) => path.subject === subject.code).map((path) =>
    `<tr><td>${label(path.from)}</td><td><a href="${escapeHtml(eventHref(event.code))}">${escapeHtml(event.label)}</a>${event.state === 'planned' ? ' <small>(geplant)</small>' : ''}</td>
    <td>${label(path.to)}${path.unchanged ? ' <small>(bleibt)</small>' : ''}</td><td>${escapeHtml(path.condition || '–')}</td>
    <td><code>${escapeHtml(path.key).replaceAll('&gt;', '<wbr>&gt;')}</code></td></tr>`));
  return `<div class="db-scroll path-table" tabindex="0" role="region" aria-label="${escapeHtml(`Pfade für ${subject.label}`)}"><table>
    <thead><tr><th>Startzustand</th><th>Vorgang</th><th>Endzustand</th><th>Bedingung</th><th>Schlüssel</th></tr></thead>
    <tbody>${rows.join('')}</tbody></table></div>`;
}

/** Hebt beim Zeigen und Fokussieren alle Linien eines Vorgangs oder Zustands hervor. */
export function bindPaths(root) {
  const mark = (event) => {
    const node = event?.target.closest?.('.path-step, .path-state'), svg = node?.closest('svg');
    const steps = new Set(!node ? [] : node.dataset.step ? [node.dataset.step]
      : [...svg.querySelectorAll('.path-line')].filter((line) => line.dataset.states === node.dataset.state).map((line) => line.dataset.step));
    for (const line of root.querySelectorAll('.path-line')) {
      const active = svg?.contains(line) && steps.has(line.dataset.step)
        && (!node.dataset.state || line.dataset.states === node.dataset.state || !line.dataset.states.startsWith(node.dataset.state.split(':')[0]));
      line.classList.toggle('hover', !!active);
    }
  };
  root.addEventListener('pointerover', mark);
  root.addEventListener('pointerleave', () => mark(null));
  root.addEventListener('focusin', mark);
  root.addEventListener('focusout', () => mark(null));
}
