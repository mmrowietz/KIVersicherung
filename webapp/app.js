const icons = {
  people: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3"/><path d="M3.5 19v-1.5a5.5 5.5 0 0 1 11 0V19zM16 5.5a3 3 0 0 1 0 5.8M17 14a4 4 0 0 1 3.5 4v1"/></svg>',
  layers: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5 9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/></svg>',
  sparkles: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z"/></svg>',
  file: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l5 5v13H6zM14 3v6h5M9 13h7M9 17h7"/></svg>',
  shield: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 20 6v5c0 5-3.4 8.3-8 10-4.6-1.7-8-5-8-10V6zM9 12l2 2 4-4"/></svg>',
  coins: '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="10" cy="6" rx="6" ry="3"/><path d="M4 6v5c0 1.7 2.7 3 6 3M16 6v4M4 11v5c0 1.7 2.7 3 6 3h1M16 13c-2.2 0-4 1.1-4 2.5s1.8 2.5 4 2.5 4 1.1 4 2.5-1.8 2.5-4 2.5M16 11v2M16 20v2"/></svg>',
  folder: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h7l2 2h9v11H3zM3 9h18"/></svg>',
  lock: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/></svg>',
  chart: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V4M4 20h17M8 16l4-5 3 2 5-7"/></svg>',
};

const state = { modules: [], filter: 'all', query: '', listView: false };
const grid = document.querySelector('#module-grid');
const dialog = document.querySelector('#module-dialog');
const dialogContent = document.querySelector('#dialog-content');
const toast = document.querySelector('#toast');
let toastTimer;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

function renderSidebar() {
  document.querySelector('#sidebar-module-list').innerHTML = state.modules.slice(0, 6).map((module) =>
    `<a class="sidebar-link" href="#module-heading" data-open-module="${escapeHtml(module.id)}"><span class="side-icon">${icons[module.icon] || icons.layers}</span>${escapeHtml(module.short)}</a>`
  ).join('');
  document.querySelector('#nav-count').textContent = state.modules.length;
}

function getVisibleModules() {
  return state.modules.filter((module) => {
    const categoryMatches = state.filter === 'all' || module.category === state.filter;
    const query = state.query.trim().toLocaleLowerCase('de');
    const text = `${module.name} ${module.description} ${module.responsibilities.join(' ')} ${module.connectsTo.join(' ')}`.toLocaleLowerCase('de');
    return categoryMatches && (!query || text.includes(query));
  });
}

function renderGrid() {
  const modules = getVisibleModules();
  document.querySelector('#results-label').textContent = `${modules.length} ${modules.length === 1 ? 'Modul' : 'Module'}`;
  grid.classList.toggle('list-view', state.listView);
  if (!modules.length) {
    grid.innerHTML = '<div class="empty-state"><span>⌕</span><strong>Kein Modul gefunden</strong><p>Ändere den Suchbegriff oder setze den Filter zurück.</p></div>';
    return;
  }
  grid.innerHTML = modules.map((module, index) => `
    <button class="module-card ${module.category}" type="button" data-open-module="${escapeHtml(module.id)}" style="--card-index:${index}">
      <span class="card-top"><span class="module-icon ${escapeHtml(module.icon)}">${icons[module.icon] || icons.layers}</span><span class="category-badge ${module.category}"><i></i>${escapeHtml(module.categoryLabel)}</span></span>
      <span class="card-title">${escapeHtml(module.name)}</span>
      <span class="card-description">${escapeHtml(module.description)}</span>
      <span class="card-bottom"><span class="connection-label"><span class="connection-glyph">⤳</span> ${module.connectsTo.length} Verbindungen</span><span class="card-arrow">↗</span></span>
    </button>`).join('');
}

function showModule(moduleId) {
  const module = state.modules.find((item) => item.id === moduleId);
  if (!module) return;
  dialogContent.innerHTML = `
    <div class="dialog-icon ${escapeHtml(module.icon)}">${icons[module.icon] || icons.layers}</div>
    <span class="category-badge ${module.category}"><i></i>${escapeHtml(module.categoryLabel)}</span>
    <h2>${escapeHtml(module.name)}</h2><p class="dialog-description">${escapeHtml(module.description)}</p>
    <h3>Aufgaben des Moduls</h3><ul>${module.responsibilities.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
    <h3>Verknüpft mit</h3><div class="dialog-connections">${module.connectsTo.map((item) => `<span>${escapeHtml(item)}</span>`).join('')}</div>`;
  dialog.showModal();
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('visible'), 2300);
}

async function loadModules() {
  try {
    const response = await fetch('/api/modules');
    if (!response.ok) throw new Error('API nicht erreichbar');
    const data = await response.json();
    state.modules = data.modules;
    const counts = state.modules.reduce((result, module) => {
      result[module.category] = (result[module.category] || 0) + 1;
      return result;
    }, {});
    document.querySelector('#stat-modules').textContent = state.modules.length;
    document.querySelector('#stat-core').textContent = counts.core || 0;
    document.querySelector('#count-all').textContent = state.modules.length;
    document.querySelector('#count-core').textContent = counts.core || 0;
    document.querySelector('#count-support').textContent = counts.support || 0;
    document.querySelector('#count-optional').textContent = counts.optional || 0;
    renderSidebar();
    renderGrid();
  } catch (error) {
    grid.innerHTML = '<div class="empty-state error-state"><span>!</span><strong>Module konnten nicht geladen werden</strong><p>Bitte starte die Webapp über <code>python3 -m backend</code>.</p></div>';
  }
}

document.querySelectorAll('.filter-chip').forEach((button) => {
  button.addEventListener('click', () => {
    document.querySelector('.filter-chip.selected')?.classList.remove('selected');
    button.classList.add('selected');
    state.filter = button.dataset.filter;
    renderGrid();
  });
});

document.querySelector('#module-search').addEventListener('input', (event) => {
  state.query = event.target.value;
  renderGrid();
});

document.querySelector('#view-toggle').addEventListener('click', () => {
  state.listView = !state.listView;
  renderGrid();
  showToast(state.listView ? 'Listenansicht aktiviert' : 'Rasteransicht aktiviert');
});

document.addEventListener('click', (event) => {
  const target = event.target.closest('[data-open-module]');
  if (target) {
    event.preventDefault();
    showModule(target.dataset.openModule);
  }
});

document.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    document.querySelector('#module-search').focus();
  }
});

document.querySelector('.footer-link').addEventListener('click', () => {
  document.querySelector('#processes').scrollIntoView({ behavior: 'smooth' });
});

loadModules();
