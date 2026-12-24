/** Grafische Darstellung der Datenbanken: Karte der Bereiche und Tabellendiagramm eines Bereichs. */
import { escapeHtml } from '../shared/claims.mjs';

const NODE = { width: 200, height: 64 }, COLUMN = 246, ROW = 150, LEFT = 26, TOP = 52;
// Spalte und Zeile je Bereich. Kunden und Verträge liegen innen, weil fast alle Bereiche auf sie verweisen.
const PLACES = { privacy: [0, 0], applications: [1, 0], policy_changes: [2, 0], customers: [1, 1], policies: [2, 1],
  dunning: [3, 0.5], claims: [0, 2], documents: [1, 2], billing: [2, 2], operations: [3, 2] };
const TABLE = { width: 220, height: 66, perRow: 4, columnGap: 28, rowGap: 46 };

const number = (value) => Number(value).toLocaleString('de-DE');
const amount = (value, one, many) => `${number(value)} ${value === 1 ? one : many}`;
const rowsOf = (tables) => tables.reduce((sum, table) => sum + table.count, 0);

/** Verweise zwischen Bereichen derselben Datenbank, je Paar zusammengefasst. */
export function areaLinks(tables) {
  const area = Object.fromEntries(tables.map((table) => [table.name, table.area]));
  const links = new Map();
  for (const table of tables) for (const target of new Set(table.references.map((r) => area[r.table]))) {
    if (!target || target === table.area) continue;
    const pair = [table.area, target].sort(), key = pair.join('|');
    links.set(key, { pair, count: (links.get(key)?.count || 0) + 1 });
  }
  return [...links.values()];
}

function areaNode(database, area, tables, x, y, selected) {
  const active = selected?.database === database.id && selected.area === area.id;
  const text = `${amount(tables.length, 'Tabelle', 'Tabellen')} · ${amount(rowsOf(tables), 'Zeile', 'Zeilen')}`;
  return `<g class="map-node${active ? ' selected' : ''}" role="button" tabindex="0" aria-pressed="${active}" data-area="${escapeHtml(area.id)}"
    data-database="${escapeHtml(database.id)}" aria-label="${escapeHtml(`${area.name}, ${text}`)}">
    <rect class="diagram-node" x="${x}" y="${y}" width="${NODE.width}" height="${NODE.height}" rx="12"/>
    <text class="map-title" x="${x + 14}" y="${y + 27}">${escapeHtml(area.name)}</text>
    <text class="diagram-fields" x="${x + 14}" y="${y + 47}">${escapeHtml(text)}</text></g>`;
}

/** Ein Rahmen je Datenbank. Bereiche ohne festen Platz folgen in zusätzlichen Zeilen. */
function databaseFrame(database, top, selected) {
  const fixed = database.areas.length > 4;
  const used = (area) => fixed && PLACES[area.id];
  const known = database.areas.filter(used);
  const firstFree = known.length ? Math.floor(Math.max(...known.map((area) => PLACES[area.id][1]))) + 1 : 0;
  let free = 0;
  const at = {};
  for (const area of database.areas) {
    const [column, row] = used(area) || [free % 4, firstFree + Math.floor(free / 4)];
    if (!used(area)) free += 1;
    at[area.id] = [LEFT + column * COLUMN, top + TOP + row * ROW];
  }
  const height = Math.max(...Object.values(at).map(([, y]) => y)) - top + NODE.height + 22;
  const center = (id) => [at[id][0] + NODE.width / 2, at[id][1] + NODE.height / 2];
  const lines = areaLinks(database.tables).map(({ pair, count }) => {
    const [[x1, y1], [x2, y2]] = pair.map(center);
    const active = selected?.database === database.id && pair.includes(selected.area);
    return `<path class="map-line${active ? ' active' : ''}" data-link="${escapeHtml(pair.join(' '))}" stroke-width="${Math.min(1.5 + count / 2, 5)}" d="M${x1} ${y1} L${x2} ${y2}"/>`;
  }).join('');
  const nodes = database.areas.map((area) =>
    areaNode(database, area, database.tables.filter((table) => table.area === area.id), ...at[area.id], selected)).join('');
  return { height, svg: `<rect class="map-frame" x="8" y="${top}" width="976" height="${height}" rx="14"/>
    <text class="map-database" x="${LEFT}" y="${top + 30}">${escapeHtml(`${database.name} · ${database.file}`)}</text>${lines}${nodes}` };
}

export function databaseMap(databases, closed = [], selected = null) {
  let top = 8, body = '';
  for (const database of databases.filter((item) => item.areas?.length)) {
    const frame = databaseFrame(database, top, selected);
    body += frame.svg;
    top += frame.height + 14;
  }
  const notes = [...databases.filter((item) => !item.areas?.length).map((item) => ({ ...item,
    reason: item.error || (item.available ? 'Enthält noch keine Tabellen.' : 'Ist noch nicht vorhanden.') })), ...closed];
  for (const item of notes) {
    body += `<rect class="map-frame closed" x="8" y="${top}" width="976" height="58" rx="14"/>
      <text class="map-database" x="${LEFT}" y="${top + 25}">${escapeHtml(`${item.name} · ${item.file}`)}</text>
      <text class="diagram-fields" x="${LEFT}" y="${top + 45}">${escapeHtml(item.reason)}</text>`;
    top += 72;
  }
  return `<svg class="data-diagram database-map" viewBox="0 0 992 ${top}" role="group" aria-label="Datenbanken und ihre Bereiche">${body}</svg>`;
}

/** Ebenen eines Bereichs: Eine Tabelle steht unter allen Tabellen, auf die sie verweist. */
export function tableLayers(tables) {
  const names = new Set(tables.map((table) => table.name)), depth = {}, open = new Set();
  const parents = Object.fromEntries(tables.map((table) => [table.name,
    [...new Set(table.references.map((r) => r.table))].filter((name) => names.has(name) && name !== table.name)]));
  const level = (name) => {
    if (name in depth) return depth[name];
    if (open.has(name)) return 0; // Kreisverweis: hier abbrechen
    open.add(name);
    const value = Math.max(-1, ...parents[name].map(level)) + 1;
    open.delete(name);
    return (depth[name] = value);
  };
  const layers = [];
  for (const table of tables) (layers[level(table.name)] ||= []).push(table.name);
  // Tabellen möglichst unter ihre Bezugstabellen stellen, damit sich weniger Linien kreuzen.
  const place = {};
  return { parents, layers: Array.from(layers, (layer = []) => {
    const wish = (name) => parents[name].reduce((sum, p) => sum + (place[p] ?? 0.5), 0) / (parents[name].length || 1);
    const sorted = layer.map((name, i) => [name, parents[name].length ? wish(name) : i]).sort((a, b) => a[1] - b[1]).map(([name]) => name);
    sorted.forEach((name, i) => { place[name] = ((i % TABLE.perRow) + 0.5) / Math.min(sorted.length, TABLE.perRow); });
    return sorted;
  }).filter((layer) => layer.length) };
}

/** Kürzt lange Listen auf die Breite eines Kastens. Die vollständige Liste steht im Titel des Knotens. */
export function shortList(names, limit = 32) {
  let shown = 1;
  while (shown < names.length && names.slice(0, shown + 1).join(', ').length <= limit) shown += 1;
  return names.slice(0, shown).join(', ') + (shown < names.length ? ` +${names.length - shown}` : '');
}

/** `areaOf` nennt den Bereich einer Tabelle, damit Verweise nach außen als Text erscheinen. */
export function tableDiagram(tables, areaOf, selected = '') {
  const { parents, layers } = tableLayers(tables);
  const rows = layers.flatMap((layer) => Array.from({ length: Math.ceil(layer.length / TABLE.perRow) },
    (_, i) => layer.slice(i * TABLE.perRow, (i + 1) * TABLE.perRow)));
  const pitch = TABLE.width + TABLE.columnGap, width = TABLE.perRow * pitch + 30, at = {}, rowOf = {};
  rows.forEach((row, r) => row.forEach((name, c) => {
    rowOf[name] = r;
    at[name] = [(width - row.length * pitch + TABLE.columnGap) / 2 + c * pitch, 16 + r * (TABLE.height + TABLE.rowGap)];
  }));
  const lines = Object.entries(parents).flatMap(([name, targets]) => targets.map((target) => {
    const x1 = at[target][0] + TABLE.width / 2, y1 = at[target][1] + TABLE.height, x2 = at[name][0] + TABLE.width / 2, y2 = at[name][1];
    const active = selected === name || selected === target;
    // Zwischenliegende Zeilen durchquert die Linie in der nächsten Lücke, nicht hinter einer fremden Tabelle.
    let path = `M${x1} ${y1}`, x = x1, y = y1;
    const curve = (toX, toY) => { path += ` C${x} ${y + 24} ${toX} ${toY - 24} ${toX} ${toY}`; x = toX; y = toY; };
    for (let r = rowOf[target] + 1; r < rowOf[name]; r += 1) {
      const wish = x + (x2 - x) / (rowOf[name] - r + 1), left = at[rows[r][0]][0] - TABLE.columnGap / 2;
      const gap = Array.from({ length: rows[r].length + 1 }, (_, i) => left + i * pitch)
        .reduce((best, value) => (Math.abs(value - wish) < Math.abs(best - wish) ? value : best));
      curve(gap, at[rows[r][0]][1]);
      y += TABLE.height;
      path += ` V${y}`;
    }
    curve(x2, y2);
    return `<path class="map-line${active ? ' active' : ''}" data-link="${escapeHtml(`${name} ${target}`)}" stroke-width="2" d="${path}"/>`;
  })).join('');
  const nodes = tables.map((table) => {
    const [x, y] = at[table.name], own = new Set(tables.map((item) => item.name));
    const outside = [...new Set(table.references.filter((r) => !own.has(r.table)).map((r) => areaOf(r.table)))].filter(Boolean);
    const rowsText = amount(table.count, 'Zeile', 'Zeilen');
    return `<g class="map-node${table.count ? '' : ' empty'}${selected === table.name ? ' selected' : ''}" role="button" tabindex="0"
      aria-pressed="${selected === table.name}" data-table="${escapeHtml(table.name)}" aria-label="${escapeHtml(`${table.name}, ${rowsText}`)}">
      <rect class="diagram-node" x="${x}" y="${y}" width="${TABLE.width}" height="${TABLE.height}" rx="10"/>
      <text class="map-table" x="${x + 10}" y="${y + 20}">${escapeHtml(table.name)}</text>
      <text class="diagram-fields" x="${x + 10}" y="${y + 38}">${escapeHtml(rowsText)}</text>
      ${outside.length ? `<text class="map-outside" x="${x + 10}" y="${y + 55}">→ ${escapeHtml(shortList(outside))}</text>
      <title>Verweist auf ${escapeHtml(outside.join(', '))}</title>` : ''}</g>`;
  }).join('');
  const height = 16 + rows.length * (TABLE.height + TABLE.rowGap) - TABLE.rowGap + 16;
  return `<svg class="data-diagram" viewBox="0 0 ${width} ${height}" role="group" aria-label="Tabellen und Beziehungen des Bereichs">${lines}${nodes}</svg>`;
}

/** Hebt beim Zeigen und Fokussieren die Verbindungen eines Knotens hervor und meldet die Auswahl. */
export function bindDiagram(root, onSelect) {
  const key = (node) => node?.dataset.table || node?.dataset.area;
  const nodeOf = (event) => event.target.closest?.('.map-node');
  const mark = (node) => {
    const svg = node?.closest('svg');
    for (const line of root.querySelectorAll('.map-line')) {
      line.classList.toggle('hover', !!svg?.contains(line) && line.dataset.link.split(' ').includes(key(node)));
    }
  };
  root.addEventListener('pointerover', (event) => mark(nodeOf(event)));
  root.addEventListener('pointerleave', () => mark(null));
  root.addEventListener('focusin', (event) => mark(nodeOf(event)));
  root.addEventListener('focusout', () => mark(null));
  root.addEventListener('click', (event) => { const node = nodeOf(event); if (node) onSelect(node.dataset); });
  root.addEventListener('keydown', (event) => {
    const node = nodeOf(event);
    if (!node || !['Enter', ' '].includes(event.key)) return;
    event.preventDefault();
    onSelect(node.dataset);
  });
}
