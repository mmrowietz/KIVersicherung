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

export function mountDatabaseExplorer(root) {
  root.innerHTML = `
    <div class="page-heading"><div class="eyebrow">Lokale Datenhaltung</div>
      <h1>Datenbank-Explorer</h1><p>Tabellen, Beziehungen und gespeicherte Datensätze ansehen. Der Zugriff ist lesend.</p>
    </div>
    <section class="detail-panel"><label class="db-label">Datenbank <select id="db-select"></select></label>
      <div id="db-tables" class="db-tables"></div></section>
    <section class="detail-panel" id="db-content" hidden></section>
    <p id="db-message" role="status" aria-live="polite"></p>`;
  const select = root.querySelector('#db-select');
  const tables = root.querySelector('#db-tables');
  const content = root.querySelector('#db-content');
  const message = root.querySelector('#db-message');
  const state = { database: '', table: '', page: 1, query: '', tables: [], generation: 0 };
  const error = (e) => { message.textContent = e.message; };
  const base = () => '/api/technical/database/' + encodeURIComponent(state.database) + '/tables';

  async function loadTables() {
    const generation = ++state.generation;
    state.database = select.value;
    state.table = '';
    content.hidden = true;
    tables.innerHTML = '';
    message.textContent = '';
    if (!state.database) return;
    try {
      const data = await get(base());
      if (generation !== state.generation) return;
      state.tables = data.tables;
      tables.innerHTML = data.tables.length ? data.tables.map((t, i) =>
        `<button type="button" class="db-table-button" data-index="${i}">${escapeHtml(t.name)} <small>${t.count} Zeilen</small></button>`
      ).join('') : '<p>Keine Tabellen vorhanden.</p>';
    } catch (e) { if (generation === state.generation) error(e); }
  }

  async function loadRows() {
    const generation = ++state.generation;
    const table = state.tables.find((t) => t.name === state.table);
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

  select.addEventListener('change', loadTables);
  tables.addEventListener('click', (event) => {
    const button = event.target.closest('[data-index]');
    if (!button) return;
    state.table = state.tables[Number(button.dataset.index)].name;
    state.page = 1;
    state.query = '';
    loadRows();
  });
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
  get('/api/technical/database').then(({ databases }) => {
    select.innerHTML = '<option value="">Datenbank auswählen</option>' + databases.map((db) =>
      `<option value="${escapeHtml(db.available ? db.id : '')}" ${db.available ? '' : 'disabled'}>${escapeHtml(db.name)}${db.available ? '' : ' · noch nicht vorhanden'}</option>`
    ).join('');
    const first = databases.find((db) => db.available);
    if (first) { select.value = first.id; loadTables(); }
    else message.textContent = 'Noch keine lokale Datenbank vorhanden.';
  }).catch(error);
}
