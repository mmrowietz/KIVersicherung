/** Pfade der Vorgänge von Startzuständen zu Endzuständen, als Grafik und als Tabelle. */
import { escapeHtml } from '../shared/claims.mjs';
import { eventHref, stateHref } from '../navigation.mjs';

const WIDTH = 950, STATE = { width: 192, height: 46 }, STEP = { x: 242, width: 200, line: 16 }, LANE = { x: 478, width: 232, line: 14 }, TOP = 34, GAP = 12;
const UNCHANGED = { code: '', label: 'Zustand bleibt' };

/** Je Vorgang ein Schritt an einem Gegenstand. Seine Ausgänge unterscheiden sich in Bedingung oder Endzustand. */
export function eventSteps(events, subject) {
  return events.map((event) => {
    const own = event.paths.filter((path) => path.subject === subject), outcomes = new Map();
    for (const path of own) {
      const stays = path.unchanged && own.filter((other) => other.step === path.step).length > 1;
      const to = stays ? UNCHANGED.code : path.to, key = `${to}/${path.condition}`;
      if (!outcomes.has(key)) outcomes.set(key, { from: [], to, condition: path.condition });
      outcomes.get(key).from.push(path.from);
    }
    return { event, from: [...new Set(own.map((path) => path.from))], outcomes: [...outcomes.values()] };
  }).filter((step) => step.outcomes.length);
}

/** Text am Verbinder. Ohne Bedingung nennt er die Startzustände, falls der Ausgang nicht für alle gilt. */
export function outcomeLabel(step, outcome, label) {
  if (outcome.condition) return outcome.condition;
  return outcome.from.length < step.from.length ? `Aus ${outcome.from.map((code) => `„${label(code)}“`).join(', ')}` : '';
}

export function wrap(text, limit) {
  const lines = [];
  for (const word of text.split(' ').filter(Boolean)) {
    if (lines.length && `${lines.at(-1)} ${word}`.length <= limit) lines[lines.length - 1] += ` ${word}`;
    else lines.push(word);
  }
  return lines;
}

const textLines = (lines, x, y, pitch) => lines.map((line, i) => `<tspan x="${x}" y="${y + i * pitch}">${escapeHtml(line)}</tspan>`).join('');

function column(states, x, height, side) {
  const pitch = height / states.length;
  return Object.fromEntries(states.map((state, i) => [state.code,
    { state, side, x, y: TOP + pitch * i + (pitch - STATE.height) / 2 }]));
}

/** Zustände führen zu ihrer eigenen Seite. ``Zustand bleibt`` ist kein eigener Zustand. */
function stateNode({ state, side, x, y }, subject) {
  const [open, close] = state.code ? [`a href="${escapeHtml(stateHref(subject.code, state.code))}" aria-label="${escapeHtml(`${side === 'from' ? 'Startzustand' : 'Endzustand'} ${state.label}`)}"`, 'a'] : ['g', 'g'];
  return `<${open} class="path-state${state.code ? '' : ' same'}" data-state="${side}:${escapeHtml(state.code)}">
    <rect class="diagram-node" x="${x}" y="${y}" width="${STATE.width}" height="${STATE.height}" rx="24"/>
    <text class="map-title" x="${x + STATE.width / 2}" y="${y + (state.code ? 21 : 29)}">${escapeHtml(state.label)}</text>
    ${state.code ? `<text class="diagram-fields" x="${x + STATE.width / 2}" y="${y + 38}">${escapeHtml(state.code)}</text>` : ''}
    <title>${escapeHtml(state.description || 'Der Startzustand gilt weiter.')}</title></${close}>`;
}

/** ``id`` unterscheidet mehrere Grafiken eines Gegenstands auf einer Seite.
 *  Links Startzustände, in der Mitte je Vorgang eine Kachel, rechts Endzustände. Die Ausgänge stehen an den Verbindern. */
export function pathDiagram(subject, steps, id = '') {
  const order = [...subject.states.map((state) => state.code), UNCHANGED.code];
  const label = (code) => (code ? subject.states.find((state) => state.code === code).label : UNCHANGED.label);
  const mean = (codes) => codes.reduce((sum, code) => sum + order.indexOf(code), 0) / codes.length;
  const rank = (step) => mean(step.outcomes.map((outcome) => outcome.to)) * 100 + mean(step.from);
  const rows = [...steps].sort((a, b) => rank(a) - rank(b)).map((step) => {
    const title = wrap(step.event.label, 25);
    const outcomes = [...step.outcomes].sort((a, b) => order.indexOf(a.to) - order.indexOf(b.to)).map((outcome) => {
      const text = outcomeLabel(step, outcome, label), lines = wrap(text, 38);
      return { ...outcome, text, lines, height: lines.length * LANE.line + 14 };
    });
    const tile = title.length * STEP.line + 16, lanes = outcomes.reduce((sum, outcome) => sum + outcome.height, 0);
    return { ...step, title, outcomes, tile, lanes, height: Math.max(tile, lanes) + GAP };
  });
  const starts = subject.states.filter((state) => steps.some((step) => step.from.includes(state.code)));
  const ends = [...subject.states, UNCHANGED].filter((state) => steps.some((step) => step.outcomes.some((outcome) => outcome.to === state.code)));
  const content = rows.reduce((sum, row) => sum + row.height, 0);
  const height = Math.max(content, Math.max(starts.length, ends.length) * (STATE.height + 7)), slack = (height - content) / rows.length;
  const left = column(starts, 6, height, 'from'), right = column(ends, WIDTH - STATE.width - 6, height, 'to');
  const marker = `path-arrow-${subject.code}${id && `-${id}`}`, lines = [], nodes = [];
  let top = TOP;
  rows.forEach((step, i) => {
    const y = top + (step.height + slack) / 2, edge = STEP.x + STEP.width, laneEnd = LANE.x + LANE.width;
    top += step.height + slack;
    for (const code of step.from) {
      const start = left[code], startX = start.x + STATE.width, startY = start.y + STATE.height / 2;
      lines.push(`<path class="path-line" data-step="${i}" data-from="${escapeHtml(code)}" d="M${startX} ${startY} C${startX + 26} ${startY} ${STEP.x - 26} ${y} ${STEP.x} ${y}"/>`);
    }
    let lane = y - step.lanes / 2;
    step.outcomes.forEach((outcome, j) => {
      // Der Text steht über seiner Linie, ohne Text läuft sie in der Mitte.
      const lineY = lane + (outcome.lines.length ? outcome.height - 7 : outcome.height / 2), end = right[outcome.to], endY = end.y + STATE.height / 2;
      const ids = `data-step="${i}" data-outcome="${j}" data-from="${escapeHtml(outcome.from.join(' '))}" data-to="${escapeHtml(outcome.to)}"`;
      lines.push(`<path class="path-line" ${ids} d="M${edge} ${y} C${edge + 20} ${y} ${LANE.x - 20} ${lineY} ${LANE.x} ${lineY} H${laneEnd} C${laneEnd + 24} ${lineY} ${end.x - 26} ${endY} ${end.x - 2} ${endY}" marker-end="url(#${marker})"/>`);
      if (outcome.lines.length) {
        nodes.push(`<text class="path-outcome" ${ids}>${textLines(outcome.lines, LANE.x + 4, lineY - 6 - (outcome.lines.length - 1) * LANE.line, LANE.line)}</text>`);
      }
      lane += outcome.height;
    });
    const planned = step.event.state === 'planned';
    const text = `${step.event.label}${planned ? ' (geplant)' : ''}: ${step.outcomes.map((outcome) =>
      `${outcome.from.map(label).join(', ')} → ${label(outcome.to)}${outcome.condition ? ` (${outcome.condition})` : ''}`).join('; ')}`;
    nodes.push(`<a href="${escapeHtml(eventHref(step.event.code))}" class="path-step${planned ? ' planned' : ''}" data-step="${i}" aria-label="${escapeHtml(text)}">
      <rect class="diagram-node" x="${STEP.x}" y="${y - step.tile / 2}" width="${STEP.width}" height="${step.tile}" rx="9"/>
      <text class="map-table">${textLines(step.title, STEP.x + 12, y - (step.title.length - 1) * STEP.line / 2 + 4.5, STEP.line)}</text>
      <title>${escapeHtml(text)}</title></a>`);
  });
  const heading = (x, text) => `<text class="map-database" x="${x}" y="20">${text}</text>`;
  return `<svg class="data-diagram path-diagram" viewBox="0 0 ${WIDTH} ${height + TOP + 8}" role="group" aria-label="${
    escapeHtml(`${subject.label}: Pfade von Startzuständen zu Endzuständen`)}">
    <defs><marker id="${marker}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 10 5 0 10z"/></marker></defs>
    ${heading(20, 'Startzustand')}${heading(STEP.x + 12, 'Vorgang')}${heading(LANE.x + 4, 'Ausgang')}${heading(WIDTH - STATE.width + 8, 'Endzustand')}
    ${lines.join('')}${[...Object.values(left), ...Object.values(right)].map((node) => stateNode(node, subject)).join('')}${nodes.join('')}</svg>`;
}

export function pathTable(subject, events) {
  const label = (code) => `<a href="${escapeHtml(stateHref(subject.code, code))}">${escapeHtml(subject.states.find((state) => state.code === code).label)}</a>`;
  const rows = events.flatMap((event) => event.paths.filter((path) => path.subject === subject.code).map((path) =>
    `<tr><td>${label(path.from)}</td><td><a href="${escapeHtml(eventHref(event.code))}">${escapeHtml(event.label)}</a>${event.state === 'planned' ? ' <small>(geplant)</small>' : ''}</td>
    <td>${label(path.to)}${path.unchanged ? ' <small>(bleibt)</small>' : ''}</td><td>${escapeHtml(path.condition || '–')}</td>
    <td><code>${escapeHtml(path.key).replaceAll('&gt;', '<wbr>&gt;')}</code></td></tr>`));
  return `<div class="db-scroll path-table" tabindex="0" role="region" aria-label="${escapeHtml(`Pfade für ${subject.label}`)}"><table>
    <thead><tr><th>Startzustand</th><th>Vorgang</th><th>Endzustand</th><th>Bedingung</th><th>Schlüssel</th></tr></thead>
    <tbody>${rows.join('')}</tbody></table></div>`;
}

/** Gehört eine Linie zum gewählten Vorgang, Ausgang oder Zustand? Linien ohne ``to`` führen vom Startzustand zum Vorgang. */
export function lineActive(line, picked, lines) {
  const froms = (item) => item.from.split(' '), leaves = line.to !== undefined;
  if (picked.outcome !== undefined) {
    return line.step === picked.step && (leaves ? line.outcome === picked.outcome : froms(picked).includes(line.from));
  }
  if (picked.step !== undefined) return line.step === picked.step;
  const [side, code] = [picked.state.slice(0, picked.state.indexOf(':')), picked.state.slice(picked.state.indexOf(':') + 1)];
  if (side === 'from') return froms(line).includes(code);
  return leaves ? line.to === code
    : lines.some((other) => other.step === line.step && other.to === code && froms(other).includes(line.from));
}

/** Hebt beim Zeigen und Fokussieren alle Linien eines Vorgangs, Ausgangs oder Zustands hervor. */
export function bindPaths(root) {
  const mark = (event) => {
    const node = event?.target.closest?.('.path-step, .path-outcome, .path-state'), svg = node?.closest('svg');
    const lines = svg ? [...svg.querySelectorAll('.path-line')].map((line) => line.dataset) : [];
    for (const line of root.querySelectorAll('.path-line')) {
      line.classList.toggle('hover', !!svg?.contains(line) && lineActive(line.dataset, node.dataset, lines));
    }
  };
  root.addEventListener('pointerover', mark);
  root.addEventListener('pointerleave', () => mark(null));
  root.addEventListener('focusin', mark);
  root.addEventListener('focusout', () => mark(null));
}
