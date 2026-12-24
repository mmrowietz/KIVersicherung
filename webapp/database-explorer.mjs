import { bindDiagram, databaseMap, tableDiagram } from './technical-workspace/database-map.mjs';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

async function get(path) {
  const response = await fetch(path);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Daten konnten nicht geladen werden.');
  return data;
}

function cell(value) {
  if (value === null) return '<span class="db-null">NULL</span>';
  let parsed = value;
  if (typeof value === 'string') {
    try { parsed = JSON.parse(value); } catch { /* einfacher Text */ }
  }
  if (parsed !== null && typeof parsed === 'object') {
    return `<details><summary>Strukturierte Daten</summary><pre>${escapeHtml(JSON.stringify(parsed, null, 2))}</pre></details>`;
  }
  return escapeHtml(value);
}

const tableButton = (table) => `<button type="button" class="db-table-button${table.count ? '' : ' empty'}" data-database="${escapeHtml(table.database)}"
  data-table="${escapeHtml(table.name)}">${escapeHtml(table.name)} <small>${table.count} ${table.count === 1 ? 'Zeile' : 'Zeilen'}</small></button>`;

/** Tabellen nach Datenbestand. `filter` enthält Suchtext und die Einschränkung auf Tabellen mit Daten. */
export function tableGroups(database, area, { query = '', filled = false } = {}) {
  const wanted = query.trim().toLowerCase();
  return area.datasets.map((dataset) => {
    const tables = database.tables.filter((table) => table.area === area.id && table.dataset === dataset.id && (!filled || table.count)
      && (!wanted || `${table.name} ${area.name} ${dataset.description}`.toLowerCase().includes(wanted)));
    return tables.length ? `<div class="db-group"><h4>${escapeHtml(dataset.description)}</h4>
      <div class="db-tables">${tables.map((table) => tableButton({ ...table, database: database.id })).join('')}</div></div>` : '';
  }).join('');
}

export function mountDatabaseExplorer(root) {
  root.innerHTML = `
    <div class="page-heading"><div class="eyebrow">Lokale Datenhaltung</div>
      <h1>Datenbank-Explorer</h1><p>Bereiche, Tabellen und gespeicherte Datensätze ansehen. Der Zugriff ist lesend.</p>
    </div>
    <section class="detail-panel"><h2>Datenbanken im Überblick</h2>
      <p class="panel-copy">Wähle einen Bereich, um seine Tabellen zu sehen. Linien sind Fremdschlüssel, dickere Linien stehen für mehr verweisende Tabellen.</p>
      <div class="diagram-scroll" id="db-map"></div></section>
    <section class="detail-panel" id="db-area">
      <form class="db-search" role="search"><label class="db-label">Tabelle in allen Bereichen suchen <input name="table" maxlength="100" placeholder="Name oder Inhalt"></label>
        <label class="db-check"><input type="checkbox" name="filled"> Nur Tabellen mit Daten auflisten</label></form>
      <div id="db-tables"></div></section>
    <section class="detail-panel" id="db-content" tabindex="-1" hidden></section>
    <p id="db-message" role="status" aria-live="polite"></p>`;
  const map = root.querySelector('#db-map');
  const search = root.querySelector('#db-area form');
  const tables = root.querySelector('#db-tables');
  const content = root.querySelector('#db-content');
  const message = root.querySelector('#db-message');
  const state = { databases: [], closed: [], database: '', area: '', table: '', page: 1, query: '', generation: 0 };
  const error = (e) => { message.textContent = e.message; };
  const current = () => state.databases.find((db) => db.id === state.database);
  const base = () => '/api/technical/database/' + encodeURIComponent(state.database) + '/tables';

  function drawMap() {
    map.innerHTML = databaseMap(state.databases, state.closed, state);
  }

  function drawTables() {
    const filter = { query: search.elements.table.value, filled: search.elements.filled.checked };
    const none = '<p>Keine passenden Tabellen.</p>';
    if (filter.query.trim()) {
      tables.innerHTML = state.databases.flatMap((db) => (db.areas || []).map((area) => {
        const found = tableGroups(db, area, filter);
        return found && `<h3>${escapeHtml(area.name)} · ${escapeHtml(db.file)}</h3>${found}`;
      })).join('') || none;
      return;
    }
    const database = current(), area = database?.areas.find((item) => item.id === state.area);
    if (!area) { tables.innerHTML = '<p>Noch kein Bereich gewählt.</p>'; return; }
    const own = database.tables.filter((table) => table.area === area.id);
    const areaOf = (name) => database.areas.find((item) => item.id === database.tables.find((table) => table.name === name)?.area)?.name;
    tables.innerHTML = `<h2>${escapeHtml(area.name)}</h2><p class="panel-copy">${escapeHtml(area.description)}</p>
      <div class="diagram-scroll">${tableDiagram(own, areaOf, state.table)}</div>
      <p class="panel-copy">Eine Tabelle steht unter den Tabellen, auf die sie verweist. „→“ nennt Verweise in andere Bereiche. Leere Tabellen sind gestrichelt.</p>
      <h3>Tabellen nach Inhalt</h3>${tableGroups(database, area, filter) || none}`;
  }

  function openTable(database, name) {
    const table = state.databases.find((db) => db.id === database)?.tables.find((item) => item.name === name);
    if (!table) return;
    Object.assign(state, { database, area: table.area, table: name, page: 1, query: '' });
    drawMap();
    drawTables();
    loadRows().then(() => {
      content.focus({ preventScroll: true });
      content.scrollIntoView({ block: 'start' });
    });
  }

  async function loadRows() {
    const generation = ++state.generation;
    const table = current()?.tables.find((t) => t.name === state.table);
    if (!table) return;
    content.hidden = false;
    message.textContent = '';
    const query = new URLSearchParams({ page: String(state.page), size: '25', q: state.query });
    try {
      const data = await get(base() + '/' + encodeURIComponent(table.name) + '?' + query);
      if (generation !== state.generation) return;
      content.innerHTML = `<h2>${escapeHtml(table.name)}</h2>
        <details class="db-schema"><summary>Tabellenstruktur</summary>
          <div class="db-scroll"><table><thead><tr><th>Spalte</th><th>Typ</th><th>Primärschlüssel</th><th>Null erlaubt</th></tr></thead>
          <tbody>${table.columns.map((c) => `<tr><td>${escapeHtml(c.name)}</td><td>${escapeHtml(c.type)}</td>
          <td>${c.primary_key || '–'}</td><td>${c.nullable ? 'Ja' : 'Nein'}</td></tr>`).join('')}</tbody></table></div>
          <p>Fremdschlüssel</p><ul>${table.references.map((r) =>
            `<li>${escapeHtml(r.column)} → ${escapeHtml(r.table)}.${escapeHtml(r.target)}</li>`
          ).join('') || '<li>Keine</li>'}</ul>
        </details>
        <form class="db-search"><label class="db-label">Datensätze filtern
          <input name="q" maxlength="200" value="${escapeHtml(state.query)}" placeholder="Suchtext"></label>
          <button class="primary-button">Suchen</button></form>
        <div class="db-scroll"><table><thead><tr>${data.columns.map((c) => `<th>${escapeHtml(c)}</th>`).join('')}</tr></thead>
          <tbody>${data.rows.map((row) => '<tr>' + data.columns.map((c) => '<td>' + cell(row[c]) + '</td>').join('') + '</tr>').join('')}</tbody></table></div>
        <div class="db-pagination"><button data-step="-1" ${state.page <= 1 ? 'disabled' : ''}>Zurück</button>
          <span>Seite ${state.page} · ${data.total} Treffer</span>
          <button data-step="1" ${state.page * data.size >= data.total ? 'disabled' : ''}>Weiter</button></div>`;
    } catch (e) { if (generation === state.generation) error(e); }
  }

  bindDiagram(map, ({ database, area }) => {
    Object.assign(state, { database, area, table: '', generation: state.generation + 1 });
    search.elements.table.value = '';
    content.hidden = true;
    drawMap();
    drawTables();
    map.querySelector('.map-node.selected')?.focus({ preventScroll: true });
  });
  bindDiagram(tables, ({ table }) => openTable(state.database, table));
  tables.addEventListener('click', (event) => {
    const button = event.target.closest('.db-table-button');
    if (button) openTable(button.dataset.database, button.dataset.table);
  });
  search.addEventListener('submit', (event) => event.preventDefault());
  search.addEventListener('input', drawTables);
  content.addEventListener('submit', (event) => {
    if (!event.target.matches('.db-search')) return;
    event.preventDefault();
    state.query = new FormData(event.target).get('q');
    state.page = 1;
    loadRows();
  });
  content.addEventListener('click', (event) => {
    const button = event.target.closest('[data-step]');
    if (!button || button.disabled) return;
    state.page += Number(button.dataset.step);
    loadRows();
  });
  get('/api/technical/database').then(async ({ databases, closed }) => {
    state.closed = closed;
    state.databases = await Promise.all(databases.map(async (db) => {
      if (!db.available) return db;
      try { return { ...db, ...await get('/api/technical/database/' + encodeURIComponent(db.id) + '/tables') }; }
      catch (e) { return { ...db, error: e.message }; }
    }));
    const first = state.databases.find((db) => db.areas?.length);
    if (first) Object.assign(state, { database: first.id, area: first.areas[0].id });
    else message.textContent = 'Noch keine lokale Datenbank vorhanden.';
    drawMap();
    drawTables();
  }).catch(error);
}
