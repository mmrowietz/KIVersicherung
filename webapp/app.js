import { moduleHref, findModule, filterModules } from './navigation.mjs';
import { mountAssessment } from './law-compliance.mjs';
import { architectureView } from './architecture-view.mjs';
import { renderProcesses } from './process-view.mjs';
import { mountProductRules } from './product-rules.mjs';
import { mountDemoTariff } from './demo-tariff.mjs';
import { mountCustomers } from './customers-view.mjs';
import { mountDatabaseExplorer } from './database-explorer.mjs';
import { mountApplications } from './applications-view.mjs';
import { renderAutomation } from './automation-view.mjs';
import { mountPolicies } from './policies-view.mjs';
import { AREAS, areaLocation } from './shared/areas.mjs';
import { pageKey, watchPage } from './shared/info.mjs';
import { internalLinks } from './internal-workspace/navigation.mjs';
import { mountReasonCatalog } from './internal-workspace/reason-catalog.mjs';
import { mountOversight } from './internal-workspace/oversight.mjs';
import { mountReports } from './internal-workspace/reports.mjs';
import { mountGovernance } from './internal-workspace/governance.mjs';
import { mountIncidents } from './internal-workspace/incidents.mjs';
import { mountItOperations } from './internal-workspace/it-operations.mjs';
import { mountDataProtection } from './internal-workspace/data-protection.mjs';
import { mountDisclosureCases } from './internal-workspace/disclosure-cases.mjs';
import { mountInjuries } from './internal-workspace/injuries.mjs';
import { mountRecourse } from './internal-workspace/recourse.mjs';
import { mountProductApproval } from './internal-workspace/product-approval.mjs';
import { caseBanner, mountWorklist } from './internal-workspace/worklist.mjs';
import { mountEventReviews } from './internal-workspace/event-reviews.mjs';
import { mountDeathReports } from './internal-workspace/death-reports.mjs';
import { mountTransfers } from './internal-workspace/transfers.mjs';
import { mountDeliveries } from './internal-workspace/deliveries.mjs';
import { mountPremiumAdjustments } from './internal-workspace/premium-adjustments.mjs';
import { mountExperiments } from './internal-workspace/experiments.mjs';
import { mountProductDevelopment } from './internal-workspace/product-development.mjs';
import { mountMarket } from './internal-workspace/market.mjs';
import { mountMarketProducts } from './internal-workspace/market-explorer.mjs';
import { mountLandscape } from './internal-workspace/market-landscape.mjs';
import { mountLegal } from './internal-workspace/legal.mjs';
import { mountMailbox } from './internal-workspace/mailbox.mjs';
import { mountDisputes } from './internal-workspace/disputes.mjs';
import { mountBank } from './internal-workspace/bank.mjs';
import { mountRecoveries } from './internal-workspace/recoveries.mjs';
import { mountAiModels } from './technical-workspace/ai-models.mjs';
import { mountProjectStatus } from './technical-workspace/project-status.mjs';
import { mountStaffTasks } from './technical-workspace/staff-tasks.mjs';
import { mountClaims } from './internal-workspace/claims.mjs';
import { technicalLinks } from './technical-workspace/index.mjs';
import { moduleProfileView } from './technical-workspace/module-profile.mjs';
import { mountBusinessEvents } from './technical-workspace/business-events.mjs';
import { mountProductCatalog } from './technical-workspace/product-catalog.mjs';
import { renderPublic } from './public-site/index.mjs';
import { menuEntry, publicLinks, publicTitle } from './public-site/navigation.mjs';
import { customerLinks } from './customer-portal/navigation.mjs';
import { renderCustomerPortal } from './customer-portal/index.mjs';
import { showUnread } from './customer-portal/mailbox.mjs';
import { currentUser, hasRole, isStaff, logout, renderLogin, renderPasswordChange, renderSecondFactor } from './shared/auth.mjs';
import { mountAccounts } from './admin/accounts-view.mjs';
import { mountErasure } from './admin/erasure-view.mjs';

const paths = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  flow: '<rect x="3" y="3" width="7" height="6" rx="1.5"/><rect x="14" y="15" width="7" height="6" rx="1.5"/><path d="M6.5 9v5a4 4 0 0 0 4 4H14M10 6h5a3 3 0 0 1 3 3v6"/>',
  people: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2zM16 5a3 3 0 0 1 0 6M17 14a5 5 0 0 1 4 5v1"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  sparkles: '<path d="m12 3 2 6 6 2-6 2-2 6-2-6-6-2 6-2zM19 16l1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/>',
  file: '<path d="M6 3h8l5 5v13H6zM14 3v6h5M9 13h7M9 17h7"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>',
  shield: '<path d="m12 3 8 3v5c0 5-3 8-8 10-5-2-8-5-8-10V6zM9 12l2 2 4-5"/>',
  scale: '<path d="M12 4v16M8 20h8M5 7h14M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z"/>',
  coins: '<ellipse cx="9" cy="6" rx="6" ry="3"/><path d="M3 6v5c0 2 3 3 6 3M15 6v4M3 11v5c0 2 3 3 6 3"/><circle cx="17" cy="16" r="4"/>',
  folder: '<path d="M3 6h7l2 2h9v12H3zM3 11h18"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
  chart: '<path d="M4 20V4M4 20h17M8 16l4-5 3 2 5-7"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
};

function icon(name) {
  return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (paths[name] || paths.layers) + '</svg>';
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

const content = document.querySelector('#content');
const sidebar = document.querySelector('#sidebar');
const menuButton = document.querySelector('#menu-button');
const scrim = document.querySelector('#scrim');
const state = { modules: [], category: 'all', query: '', user: null };
document.querySelectorAll('[data-icon]').forEach((element) => { element.innerHTML = icon(element.dataset.icon); });
document.querySelector('.skip-link').addEventListener('click', (event) => {
  event.preventDefault();
  content.focus();
});

function closeMenu() {
  sidebar.classList.remove('open');
  menuButton.setAttribute('aria-expanded', 'false');
  scrim.hidden = true;
}

menuButton.addEventListener('click', () => {
  const open = !sidebar.classList.contains('open');
  sidebar.classList.toggle('open', open);
  menuButton.setAttribute('aria-expanded', String(open));
  scrim.hidden = !open;
});
scrim.addEventListener('click', closeMenu);
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeMenu();
});

function renderNavigation(route) {
  const area = route.area;
  document.body.dataset.area = area;
  const links = area === 'internal' ? internalLinks : area === 'technical' ? technicalLinks :
    area === 'admin' ? [['accounts', 'Konten', 'lock'], ['erasure', 'Löschläufe', 'shield']] :
    area === 'customer' ? customerLinks : publicLinks;
  document.querySelector('#area-heading').textContent = AREAS[area]?.title || 'Bereich';
  document.querySelector('#area-navigation').innerHTML = links.map(([id, title, symbol]) =>
    '<a class="nav-link"' + (area === 'customer' ? ' data-element="portal.nav.' + id + '"' : '') + ' data-route="' + id + '" href="#/' + id + '"><span class="nav-icon">' +
    icon(symbol) + '</span>' + escapeHtml(title) + '</a>').join('');
  document.querySelector('#public-navigation').innerHTML = area === 'public' ? links.map(([id, title]) =>
    '<a data-element="public.nav.' + id + '" href="#/' + id + '"' + (menuEntry(route.page) === id ? ' aria-current="page"' : '') + '>' + escapeHtml(title) + '</a>').join('') : '';
  document.querySelector('#area-switch-links').innerHTML = Object.entries(AREAS).map(([key, item]) =>
    '<a href="' + item.path + '"' + (key === area ? ' aria-current="true"' : '') + '>' + escapeHtml(item.title) + '</a>').join('');
  document.querySelector('.brand').href = AREAS[area]?.path || '/';
  document.querySelector('#module-heading').hidden = area !== 'technical';
  document.querySelector('#module-nav').hidden = area !== 'technical';
  document.querySelector('#nav-count').textContent = state.modules.length;
  document.querySelector('#module-nav').innerHTML = area === 'technical' ? state.modules.map((module) =>
    '<a class="nav-link" href="' + moduleHref(module.id) + '"' +
    (route.page === 'module' && route.id === module.id ? ' aria-current="page"' : '') + '>' +
    '<span class="nav-icon">' + icon(module.icon) + '</span>' + escapeHtml(module.short) + '</a>'
  ).join('') : '';
  document.querySelectorAll('[data-route]').forEach((link) => {
    if (link.dataset.route === route.page || (route.page === 'product-catalog' && link.dataset.route === 'produkte') ||
      (route.page === 'work' && link.dataset.route === 'work-' + route.id) ||
      (link.dataset.route === 'processes' && route.page === 'process') ||
      (link.dataset.route === 'processes/vorgaenge' && ['events', 'event', 'event-state'].includes(route.page))) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
}

function networkArt() {
  return '<svg class="network-art" viewBox="0 0 360 180" aria-hidden="true">' +
    '<g class="network-lines"><path d="M45 95 125 43 190 90 272 35 325 92 254 145 190 90 115 148 45 95M125 43l-10 105M272 35l-18 110M190 90l135 2"/></g>' +
    '<g class="network-node"><circle cx="45" cy="95" r="7"/><circle cx="125" cy="43" r="9"/><circle cx="272" cy="35" r="7"/><circle cx="325" cy="92" r="9"/><circle cx="254" cy="145" r="7"/><circle cx="115" cy="148" r="7"/></g>' +
    '<circle class="network-center" cx="190" cy="90" r="24"/><path class="network-check" d="m179 90 8 8 15-17"/></svg>';
}

function card(module) {
  return '<a class="tile ' + escapeHtml(module.category) + '" href="' + moduleHref(module.id) + '">' +
    '<div class="tile-top"><span class="tile-icon">' + icon(module.icon) + '</span>' +
    '<span class="badge">' + escapeHtml(module.categoryLabel) + '</span></div>' +
    '<h3>' + escapeHtml(module.name) + '</h3><p>' + escapeHtml(module.description) + '</p>' +
    '<div class="tile-footer"><span>Modul öffnen</span>' + icon('arrow') + '</div></a>';
}

function renderTiles() {
  const visible = filterModules(state.modules, state.category, state.query);
  document.querySelector('#tile-grid').innerHTML = visible.length
    ? visible.map(card).join('')
    : '<div class="notice">Keine Module gefunden. Bitte ändere die Suche oder den Filter.</div>';
  document.querySelector('#result-count').textContent = visible.length + (visible.length === 1 ? ' Modul' : ' Module');
}

function moduleOverview() {
  content.innerHTML = '<section class="intro-banner"><div><div class="banner-label">Virtuelle Versicherung</div>' +
    '<h1>Modulkatalog</h1><p>Funktionen und Verbindungen der Fachmodule.</p></div>' +
    networkArt() + '</section>' +
    '<section class="module-section"><div class="section-title"><div><div class="eyebrow">Modulübersicht</div>' +
    '<h2>Fachmodule</h2></div><span class="result-count" id="result-count"></span></div>' +
    '<div class="toolbar"><div class="filters" aria-label="Module filtern">' +
    [['all','Alle'], ['core','Kernprozesse'], ['support','Querschnitt'], ['optional','Optional']].map(([value,label]) =>
      '<button class="filter ' + (state.category === value ? 'selected' : '') + '" data-category="' + value + '" aria-pressed="' + (state.category === value) + '">' + label + '</button>'
    ).join('') + '</div><label class="search">' + icon('search') +
    '<input id="search" type="search" placeholder="Module suchen" aria-label="Module suchen" value="' + escapeHtml(state.query) + '"></label></div>' +
    '<div id="tile-grid" class="tile-grid"></div></section>';
  renderTiles();
  document.querySelector('#search').addEventListener('input', (event) => {
    state.query = event.target.value;
    renderTiles();
  });
  content.querySelectorAll('[data-category]').forEach((button) => button.addEventListener('click', () => {
    state.category = button.dataset.category;
    content.querySelectorAll('[data-category]').forEach((item) => {
      item.classList.toggle('selected', item === button);
      item.setAttribute('aria-pressed', String(item === button));
    });
    renderTiles();
  }));
}

function modulePage(module) {
  const related = module.connectsTo.flatMap((name) =>
    name === 'Alle Module' ? state.modules.filter((item) => item.id !== module.id)
      : state.modules.filter((item) => item.name === name)
  );
  content.innerHTML = '<a class="back-link" href="#/modules">← Zum Modulkatalog</a>' +
    '<section class="detail-header ' + escapeHtml(module.category) + '"><span class="tile-icon">' + icon(module.icon) +
    '</span><div><span class="badge">' + escapeHtml(module.categoryLabel) + '</span><h1>' + escapeHtml(module.name) +
    '</h1><p>' + escapeHtml(module.description) + '</p></div></section>' +
    '<section class="detail-panel"><div class="eyebrow">Modulbeschreibung</div><h2>Funktionsbeschreibung</h2><ul class="responsibilities">' +
    (module.functions || module.responsibilities).map((item) => '<li>' + escapeHtml(item) + '</li>').join('') + '</ul></section>' +
    moduleProfileView(module) +
    '<section class="detail-panel"><div class="eyebrow">Zusammenarbeit</div><h2>Verbundene Module</h2><div class="related-list">' +
    related.map((item) => '<a href="' + moduleHref(item.id) + '"><span class="related-icon">' + icon(item.icon) +
      '</span>' + escapeHtml(item.name) + icon('arrow') + '</a>').join('') + '</div></section>' +
    '<p class="scope-note">Die Beschreibung umfasst den vorgesehenen Funktionsumfang des Moduls.</p>';
  if (['customers', 'products', 'law-compliance-reporting'].includes(module.id)) {
    content.insertAdjacentHTML('beforeend', '<a class="architecture-shortcut" href="/intern#/work-' +
      module.id + '">Fachliche Bearbeitung öffnen ' + icon('arrow') + '</a>');
  }
}

function internalOverview() {
  const links = [
    ['#/applications', 'Neuanträge', 'Anträge erfassen und prüfen.', 'flow'],
    ['#/policies', 'Policenverwaltung', 'Verträge verwalten und ändern.', 'file'],
    ['#/claims', 'Schäden', 'Schäden erfassen und Verträgen zuordnen.', 'shield'],
    ['#/disputes', 'Einsprüche', 'Einsprüche und Beschwerden aufnehmen und fristgerecht bearbeiten.', 'scale'],
    ['#/bank', 'Zahlungsverkehr', 'Kontoauszüge zuordnen, Zahlungen prüfen und Unklares klären.', 'coins'],
    ['#/recoveries', 'Forderungen', 'Offene Beiträge, Rückforderungen und Rückgriffe gerichtlich geltend machen.', 'coins'],
    ['#/mailbox', 'Postfach', 'Nachrichten der Kunden nach Frist beantworten.', 'mail'],
    ['#/premium-adjustments', 'Beitragsanpassung', 'Beiträge im Bestand ändern und freigeben.', 'chart'],
    ['#/deliveries', 'Versand', 'Zustellung der Dokumente verfolgen und klären.', 'file'],
    ['#/death-reports', 'Sterbemeldungen', 'Online gemeldete Todesfälle prüfen.', 'file'],
    ['#/transfers', 'Übertragungen', 'Vertragsübertragungen, die eine Person brauchen.', 'flow'],
    ['#/event-reviews', 'Prüfliste', 'Unklare Vertragsereignisse prüfen und abschließen.', 'flow'],
    ['#/decision-reasons', 'Begründungen', 'Begründungen für Entscheidungen pflegen und freigeben.', 'file'],
    ['#/worklist', 'Arbeitskorb', 'Alle Fälle, die eine Person brauchen, nach Frist.', 'flow'],
    ['#/oversight', 'Automatische Abläufe', 'Abläufe anhalten, Regeln freigeben und Stichproben prüfen.', 'flow'],
    ['#/reports', 'Quartalsberichte', 'Kennzahlen des Bestands prüfen, freigeben und herunterladen.', 'chart'],
    ['#/governance', 'Leitung und Beschlüsse', 'Schlüsselfunktionen besetzen und wesentliche Entscheidungen beschließen.', 'people'],
    ['#/incidents', 'Vorfälle', 'Störungen und Datenpannen einstufen und fristgerecht melden.', 'shield'],
    ['#/it-operations', 'IT-Betrieb', 'Sicherungen, Systeme, Dienstleister und Notfallplan.', 'layers'],
    ['#/data-protection', 'Datenschutz-Nachweise', 'Verzeichnis, Löschplan und Folgenabschätzung.', 'shield'],
    ['#/injuries', 'Große Schäden', 'Personenschäden, Renten, Großschäden und Sachverständige.', 'shield'],
    ['#/recourse', 'Rückgriff', 'Geld von Dritten zurückholen und Fehlalarme der Auffälligkeiten messen.', 'coins'],
    ['#/disclosure-cases', 'Falsche Angaben und Gefahrerhöhung', 'Kunden anhören, Verschulden bewerten und Schreiben unterschreiben.', 'shield'],
    ['#/product-approval', 'Produktfreigabe', 'Tarife prüfen, freigeben und den Verkauf anhalten.', 'coins'],
    ['#/work-customers', 'Kundenverwaltung', 'Kundendaten und Historien bearbeiten.', 'people'],
    ['#/work-products', 'Produktverwaltung', 'Tarif und Produktregeln einsehen.', 'coins'],
    ['#/market-products', 'Marktprodukte', 'Versicherer, Tarife und Leistungen am Markt erkunden.', 'layers'],
    ['#/market', 'Marktvergleich', 'Leistungen eigener und fremder Tarife vergleichen.', 'chart'],
    ['#/product-development', 'Produktentwicklung', 'Leistungsideen an erzeugten Schäden prüfen und Preise je Leistung schätzen.', 'chart'],
    ['#/experiments', 'Experimente', 'Darstellungen im Kundenportal vergleichen.', 'chart'],
    ['#/work-law-compliance-reporting', 'Compliance', 'Fachliche Prüfungen durchführen.', 'shield'],
    ['#/legal', 'Rechtsdatenbank', 'Gesetze, Urteile und Positionen der Aufsicht lesen und einordnen.', 'file'],
    ['/technik#/modules', 'Modulkatalog', 'Technische Funktionsbeschreibungen öffnen.', 'layers'],
  ];
  content.innerHTML = '<section class="intro-banner"><div><div class="banner-label">Interne Steuerung</div>' +
    '<h1>Versicherungsübersicht</h1><p>Operative Arbeitsbereiche der Versicherung.</p></div>' + networkArt() +
    '</section><section class="module-section"><h2>Arbeitsbereiche</h2><div class="tile-grid">' +
    links.map(([href, title, description, symbol]) => '<a class="tile core" href="' + href +
      '"><span class="tile-icon">' + icon(symbol) + '</span><h3>' + title + '</h3><p>' + description + '</p></a>').join('') +
    '</div></section>';
}

function workPage(id) {
  const module = findModule(state.modules, id);
  if (!module) { content.innerHTML = '<p>Arbeitsbereich nicht gefunden.</p>'; return; }
  content.innerHTML = '<a class="back-link" href="#/overview">← Zur Übersicht</a><div class="page-heading"><h1>' +
    escapeHtml(module.name) + '</h1></div><section class="detail-panel" id="work-panel"></section>';
  const panel = content.querySelector('#work-panel');
  if (id === 'customers') mountCustomers(panel);
  if (id === 'law-compliance-reporting') mountAssessment(panel);
  if (id === 'products') {
    mountDemoTariff(panel);
    const rules = document.createElement('section');
    rules.className = 'detail-panel';
    panel.after(rules);
    mountProductRules(rules);
  }
}

/** Ohne Zugang steht nur die Anmeldung auf der Seite, dort passt kein Hinweis zur Seite. */
function currentPageKey() {
  const route = areaLocation(location.pathname, location.hash);
  return hasRole(state.user, route.area) && (route.area === 'public' || !state.user?.must_change_password && !state.user?.second_factor) ? pageKey(route) : null;
}
watchPage(content, currentPageKey);

function renderRoute() {
  const route = areaLocation(location.pathname, location.hash);
  if (route.redirect) { location.replace(route.redirect); return; }
  const module = ['module', 'work'].includes(route.page) ? findModule(state.modules, route.id) : null;
  renderNavigation(route);
  closeMenu();
  renderAccount();
  if (!hasRole(state.user, route.area)) {
    document.querySelector('#current-page').textContent = 'Anmelden';
    renderLogin(content, state.user, start, state.expired);
    return;
  }
  if (route.area !== 'public' && state.user?.second_factor) {
    document.querySelector('#current-page').textContent = 'Zweiter Faktor';
    renderSecondFactor(content, state.user.second_factor, start, () => { state.user = null; state.expired = true; renderRoute(); });
    return;
  }
  if (route.area !== 'public' && state.user?.must_change_password) {
    document.querySelector('#current-page').textContent = 'Passwort ändern';
    renderPasswordChange(content, true, start);
    return;
  }
  if (route.area === 'admin' && route.page !== 'not-found') {
    const [title, mount] = route.page === 'erasure' ? ['Löschläufe', mountErasure] : ['Kontenverwaltung', mountAccounts];
    document.querySelector('#current-page').textContent = title;
    document.title = title + ' | KIVersicherung';
    content.innerHTML = '<div id="admin-view"></div>';
    mount(content.querySelector('#admin-view'));
    window.scrollTo(0, 0);
    return;
  }
  if (route.area === 'public' || route.area === 'customer') {
    const title = route.area === 'public' ? publicTitle(route.page) : 'Kundenportal';
    document.querySelector('#current-page').textContent = title;
    document.title = title + ' | KI Versicherung';
    if (route.area === 'public') renderPublic(content, route.page, route.selection);
    else {
      // Je Aufruf ein neues Element: Ereignisse der vorigen Seite würden Formulare sonst mehrfach senden.
      content.innerHTML = '<div id="portal-view"></div>';
      renderCustomerPortal(content.querySelector('#portal-view'), route.page);
      showUnread();
    }
    window.scrollTo(0, 0);
    return;
  }
  const title = route.page === 'overview' ? 'Übersicht' : route.page === 'worklist' ? 'Arbeitskorb' : route.page === 'mailbox' ? 'Postfach' : route.page === 'disputes' ? 'Einsprüche' : route.page === 'recoveries' ? 'Forderungen' : route.page === 'bank' ? 'Zahlungsverkehr' : route.page === 'project-status' ? 'Projektstand' : route.page === 'ai-models' ? 'KI-Modelle' : route.page === 'staff-tasks' ? 'Mitarbeiterbeteiligung' : route.page === 'modules' ? 'Modulkatalog' : route.page === 'product-catalog' ? 'Sparten und Produkte' : ['processes', 'process'].includes(route.page) ? 'Prozesswege' : ['events', 'event', 'event-state'].includes(route.page) ? 'Vorgangskatalog' : route.page === 'architecture' ? 'Datenarchitektur' : route.page === 'automation' ? 'Automatisierung' : route.page === 'applications' ? 'Neuanträge' : route.page === 'policies' ? 'Policenverwaltung' : route.page === 'premium-adjustments' ? 'Beitragsanpassung' : route.page === 'claims' ? 'Schäden' : route.page === 'legal' ? 'Rechtsdatenbank' : route.page === 'market' ? 'Marktvergleich' : route.page === 'market-landscape' ? 'Privathaftpflicht im Überblick' : route.page === 'market-products' ? 'Marktprodukte' : route.page === 'product-development' ? 'Produktentwicklung' : route.page === 'experiments' ? 'Experimente' : route.page === 'deliveries' ? 'Versand' : route.page === 'event-reviews' ? 'Prüfliste' : route.page === 'death-reports' ? 'Sterbemeldungen' : route.page === 'governance' ? 'Leitung und Beschlüsse' : route.page === 'incidents' ? 'Vorfälle' : route.page === 'it-operations' ? 'IT-Betrieb' : route.page === 'data-protection' ? 'Datenschutz-Nachweise' : route.page === 'injuries' ? 'Große Schäden' : route.page === 'recourse' ? 'Rückgriff' : route.page === 'disclosure-cases' ? 'Falsche Angaben und Gefahrerhöhung' : route.page === 'product-approval' ? 'Produktfreigabe' : route.page === 'transfers' ? 'Übertragungen' : route.page === 'decision-reasons' ? 'Begründungen' : route.page === 'oversight' ? 'Automatische Abläufe' : route.page === 'reports' ? 'Quartalsberichte' : route.page === 'database' ? 'Datenbank-Explorer' : module?.name || 'Seite nicht gefunden';
  document.querySelector('#current-page').textContent = title;
  document.title = title + ' | KIVersicherung';
  if (route.page === 'overview') internalOverview();
  else if (route.page === 'modules') moduleOverview();
  else if (route.page === 'product-catalog') mountProductCatalog(content, route.selection);
  else if (route.page === 'work') workPage(route.id);
  else if (['processes', 'process'].includes(route.page)) {
    content.innerHTML = '<div class="process-workspace"></div>';
    renderProcesses(content.querySelector('.process-workspace'), route, state.modules, (name) => {
      document.querySelector('#current-page').textContent = name;
      document.title = name + ' | KIVersicherung';
    });
  }
  else if (['events', 'event', 'event-state'].includes(route.page)) {
    content.innerHTML = '<div id="events-view"></div>';
    mountBusinessEvents(content.querySelector('#events-view'), route, (name) => {
      document.querySelector('#current-page').textContent = name;
      document.title = name + ' | KIVersicherung';
    });
  }
  else if (route.page === 'architecture') content.innerHTML = architectureView();
  else if (route.page === 'database') {
    content.innerHTML = '<div id="database-view"></div>';
    mountDatabaseExplorer(content.querySelector('#database-view'));
  }
  else if (route.page === 'applications') {
    content.innerHTML = '<div id="applications-view"></div>';
    mountApplications(content.querySelector('#applications-view'));
  }
  else if (route.page === 'policies') {
    content.innerHTML = '<div id="policies-view"></div>';
    mountPolicies(content.querySelector('#policies-view'));
  }
  else if (route.page === 'premium-adjustments') {
    content.innerHTML = '<div id="adjustments-view"></div>';
    mountPremiumAdjustments(content.querySelector('#adjustments-view'), state.user.username);
  }
  else if (route.page === 'decision-reasons') {
    content.innerHTML = '<div id="decision-reasons-view"></div>';
    mountReasonCatalog(content.querySelector('#decision-reasons-view'));
  }
  else if (route.page === 'worklist') {
    content.innerHTML = '<div id="worklist-view"></div>';
    mountWorklist(content.querySelector('#worklist-view'));
  }
  else if (route.page === 'oversight') {
    content.innerHTML = '<div id="oversight-view"></div>';
    mountOversight(content.querySelector('#oversight-view'));
  }
  else if (route.page === 'reports') {
    content.innerHTML = '<div id="reports-view"></div>';
    mountReports(content.querySelector('#reports-view'), route.id);
  }
  else if (route.page === 'governance') {
    content.innerHTML = '<div id="governance-view"></div>';
    mountGovernance(content.querySelector('#governance-view'), state.user.username);
  }
  else if (route.page === 'incidents') {
    content.innerHTML = '<div id="incidents-view"></div>';
    mountIncidents(content.querySelector('#incidents-view'), route.id);
  }
  else if (route.page === 'it-operations') {
    content.innerHTML = '<div id="it-operations-view"></div>';
    mountItOperations(content.querySelector('#it-operations-view'));
  }
  else if (route.page === 'data-protection') {
    content.innerHTML = '<div id="data-protection-view"></div>';
    mountDataProtection(content.querySelector('#data-protection-view'));
  }
  else if (route.page === 'injuries') {
    content.innerHTML = '<div id="injuries-view"></div>';
    mountInjuries(content.querySelector('#injuries-view'), route.id);
  }
  else if (route.page === 'recourse') {
    content.innerHTML = '<div id="recourse-view"></div>';
    mountRecourse(content.querySelector('#recourse-view'), route.id);
  }
  else if (route.page === 'disclosure-cases') {
    content.innerHTML = '<div id="disclosure-cases-view"></div>';
    mountDisclosureCases(content.querySelector('#disclosure-cases-view'), route.id);
  }
  else if (route.page === 'product-approval') {
    content.innerHTML = '<div id="product-approval-view"></div>';
    mountProductApproval(content.querySelector('#product-approval-view'), state.user.username);
  }
  else if (route.page === 'death-reports') {
    content.innerHTML = '<div id="death-reports-view"></div>';
    mountDeathReports(content.querySelector('#death-reports-view'));
  }
  else if (route.page === 'transfers') {
    content.innerHTML = '<div id="transfers-view"></div>';
    mountTransfers(content.querySelector('#transfers-view'));
  }
  else if (route.page === 'event-reviews') {
    content.innerHTML = '<div id="event-reviews-view"></div>';
    mountEventReviews(content.querySelector('#event-reviews-view'));
  }
  else if (route.page === 'ai-models') {
    content.innerHTML = '<div id="ai-models-view"></div>';
    mountAiModels(content.querySelector('#ai-models-view'));
  }
  else if (route.page === 'project-status') {
    content.innerHTML = '<div id="project-status-view"></div>';
    mountProjectStatus(content.querySelector('#project-status-view'));
  }
  else if (route.page === 'staff-tasks') {
    content.innerHTML = '<div id="staff-view"></div>';
    mountStaffTasks(content.querySelector('#staff-view'), route.id, (name) => {
      document.querySelector('#current-page').textContent = name;
      document.title = name + ' | KIVersicherung';
    });
  }
  else if (route.page === 'deliveries') {
    content.innerHTML = '<div id="deliveries-view"></div>';
    mountDeliveries(content.querySelector('#deliveries-view'));
  }
  else if (route.page === 'experiments') {
    content.innerHTML = '<div id="experiments-view"></div>';
    mountExperiments(content.querySelector('#experiments-view'));
  }
  else if (route.page === 'market-landscape') {
    content.innerHTML = '<div id="landscape-view"></div>';
    mountLandscape(content.querySelector('#landscape-view'));
  }
  else if (route.page === 'market-products') {
    content.innerHTML = '<div id="market-products-view"></div>';
    mountMarketProducts(content.querySelector('#market-products-view'), route.id);
  }
  else if (route.page === 'product-development') {
    content.innerHTML = '<div id="development-view"></div>';
    mountProductDevelopment(content.querySelector('#development-view'));
  }
  else if (route.page === 'market') {
    content.innerHTML = '<div id="market-view"></div>';
    mountMarket(content.querySelector('#market-view'));
  }
  else if (route.page === 'legal') {
    content.innerHTML = '<div id="legal-view"></div>';
    mountLegal(content.querySelector('#legal-view'), route, (name) => {
      document.querySelector('#current-page').textContent = name;
      document.title = name + ' | KIVersicherung';
    });
  }
  else if (route.page === 'disputes') {
    content.innerHTML = '<div id="disputes-view"></div>';
    mountDisputes(content.querySelector('#disputes-view'), route.id);
  }
  else if (route.page === 'bank') {
    content.innerHTML = '<div id="bank-view"></div>';
    mountBank(content.querySelector('#bank-view'));
  }
  else if (route.page === 'recoveries') {
    content.innerHTML = '<div id="recoveries-view"></div>';
    mountRecoveries(content.querySelector('#recoveries-view'), route.id);
  }
  else if (route.page === 'mailbox') {
    content.innerHTML = '<div id="mailbox-view"></div>';
    mountMailbox(content.querySelector('#mailbox-view'), route.id);
  }
  else if (route.page === 'claims') {
    content.innerHTML = '<div id="claims-view"></div>';
    mountClaims(content.querySelector('#claims-view'), route.id);
  }
  else if (route.page === 'automation') {
    content.innerHTML = '<div id="automation-view"></div>';
    renderAutomation(content.querySelector('#automation-view'));
  }
  else if (module) modulePage(module);
  else content.innerHTML = '<div class="notice"><h1>Seite nicht gefunden</h1><a href="#/overview">Zur Übersicht</a></div>';
  if (route.area === 'internal' && route.page !== 'worklist') caseBanner(content, location.hash);
  window.scrollTo(0, 0);
}

function renderAccount() {
  const button = document.querySelector('#logout');
  button.hidden = !state.user;
  button.textContent = state.user ? `${state.user.username}${state.user.roles?.includes('audit') ? ' (nur lesen)' : ''} abmelden` : '';
  document.querySelector('#change-password').hidden = !state.user;
}

document.querySelector('#change-password').addEventListener('click', () => {
  closeMenu();
  document.querySelector('#current-page').textContent = 'Passwort ändern';
  if (state.user?.second_factor) { renderRoute(); return; }
  renderPasswordChange(content, Boolean(state.user?.must_change_password), () => start(), isStaff(state.user));
});

document.querySelector('#logout').addEventListener('click', async () => {
  await logout();
  location.reload();
});

async function start() {
  try {
    state.user = await currentUser();
    if (state.user) state.expired = false;
    const area = areaLocation(location.pathname, location.hash).area;
    if (['internal', 'technical'].includes(area) && hasRole(state.user, area) && !state.user.must_change_password && !state.user.second_factor) {
      const response = await fetch('/api/' + area + '/modules');
      if (!response.ok) throw new Error('API nicht erreichbar');
      state.modules = (await response.json()).modules;
    }
    renderRoute();
  } catch {
    content.innerHTML = '<div class="notice"><h1>Die Anwendung ist nicht erreichbar</h1><p>Bitte starte den lokalen Server mit <code>python3 -m backend</code>.</p><button id="retry">Erneut versuchen</button></div>';
    document.querySelector('#retry').addEventListener('click', start);
  }
}

window.addEventListener('hashchange', renderRoute);
start();
