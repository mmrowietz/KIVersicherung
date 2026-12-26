/** Marktprodukte: Versicherer und Tarife suchen, Seiten abrufen, Angaben aus Vorschlägen erfassen. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf, today } from '../shared/dates.mjs';
import { marketBody, marketCell } from './market.mjs';
import { confirmBody, confirmForm, linkPanel, suggestionList } from './market-suggestions.mjs';

const BASE = '/api/internal/market';
export const PAGE_STATES = { registered: 'Noch nicht abgerufen', to_check: 'Neuer Inhalt, bitte prüfen', checked: 'Geprüft' };
export const OUTCOMES = { new: 'Neuer Inhalt gespeichert.', unchanged: 'Der Inhalt ist unverändert.', failed: 'Die Seite war nicht erreichbar oder nicht lesbar.',
  blocked: 'Die Quelle hat den Abruf abgewiesen. Weitere Abrufe brauchen eine neue Prüfung.' };
const options = (values, chosen, empty) => (empty ? `<option value="">${escapeHtml(empty)}</option>` : '') + Object.entries(values).map(([key, label]) =>
  `<option value="${escapeHtml(key)}"${key === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('');
const field = (label, input) => `<label>${label} ${input}</label>`;
const line = (label, name, attributes = 'required') => field(label, `<input name="${name}" ${attributes}>`);
const euro = (amount) => `${Number(amount).toLocaleString('de-DE', { minimumFractionDigits: Number.isInteger(Number(amount)) ? 0 : 2, maximumFractionDigits: 2 })} EUR`;
const external = (url, label) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`;

/** Leere Filter stehen nicht in der Adresse. */
export const query = (values) => new URLSearchParams(Object.entries(values).filter(([, value]) => value)).toString();

export function pager(list, { page, pages, total }) {
  const button = (target, label, disabled) => `<button type="button" data-list="${list}" data-page="${target}"${disabled ? ' disabled' : ''}>${label}</button>`;
  return `<div class="db-pagination">${button(page - 1, 'Zurück', page <= 1)}<span>Seite ${Number(page)} von ${Number(pages)}, ${Number(total)} Einträge</span>${button(page + 1, 'Weiter', page >= pages)}</div>`;
}

export function insurerList(state) {
  const { import: last } = state;
  const status = last ? `Stand ${dayOf(last.recorded_at)}: ${last.entries} Einträge, ${last.added} neu, ${last.changed} geändert, ${last.ended} entfallen. Quelle: ${external(last.url, last.source)}` : 'Noch kein Verzeichnis übernommen.';
  return `<p>${status}</p>${state.insurers.length ? `<div class="db-scroll" tabindex="0" role="region" aria-label="Versicherer"><table><thead><tr><th scope="col">Versicherer</th><th scope="col">Zugang</th><th scope="col">Website</th><th scope="col">Tarife</th><th scope="col">Erfassen</th></tr></thead><tbody>${
    state.insurers.map((item) => `<tr><th scope="row">${escapeHtml(item.name)}${item.commercial_name && item.commercial_name !== item.name ? `<br>${escapeHtml(item.commercial_name)}` : ''}</th>
      <td>${escapeHtml(item.access_label)}, ${escapeHtml(item.home_country)}</td><td>${item.website ? external(item.website, item.website.replace(/^https:\/\//, '')) : 'Nicht genannt'}</td><td>${Number(item.products)}</td>
      <td><button type="button" class="filter" data-insurer="${escapeHtml(item.entry)}" data-name="${escapeHtml(item.name)}" aria-label="Tarif von ${escapeHtml(item.name)} eintragen">Tarif eintragen</button></td></tr>`).join('')}</tbody></table></div>${pager('insurers', state)}` : last ? '<p>Kein Versicherer passt zur Suche.</p>' : ''}`;
}

/** Fundstellen je Anbieter. Ohne Treffer hilft nur die Suche in einer Suchmaschine oder eine Anfrage beim Anbieter. */
export function providerList(state, found) {
  if (!state.read_on) return '<p>Noch keine Anbieter übernommen. Bitte die mitgelieferten Angaben übernehmen unter <a href="#/market">Marktvergleich</a>.</p>';
  const counts = Object.entries(found).map(([key, label]) => `${escapeHtml(label)}: ${Number(state.counts[key])}`).join(', ');
  const place = (item) => `<li>${external(item.url, item.label)}${item.documents ? `, ${item.documents === 1 ? '1 Dokument' : `${Number(item.documents)} Dokumente`}` : ''}${item.opened ? '' : ' (aus Websuche, nicht geöffnet)'}</li>`;
  const list = (title, places) => places.length ? `<p>${title}</p><ul>${places.map(place).join('')}</ul>` : '';
  const none = (item) => `Keine Seite gefunden.${item.site ? ` ${external(`https://duckduckgo.com/?q=${encodeURIComponent(`site:${item.site.replace(/^www\./, '')} Versicherungsbedingungen`)}`, 'Websuche öffnen')}` : ''}`;
  return `<p>Stand ${escapeHtml(state.read_on.split('-').reverse().join('.'))}. ${counts}</p>${state.providers.length ? `<div class="db-scroll" tabindex="0" role="region" aria-label="Anbieter"><table><thead><tr><th scope="col">Anbieter</th><th scope="col">Gemeldete Sparten</th><th scope="col">Fundstellen der Leistungen</th><th scope="col">Erfassen</th></tr></thead><tbody>${
    state.providers.map((item) => `<tr><th scope="row">${escapeHtml(item.name)}<br>${item.website ? external(item.website, item.site) : 'Keine Website genannt'}</th><td>${escapeHtml(item.lines.join(', ') || 'Nicht gemeldet')}</td>
      <td>${item.places.length ? `<details><summary>${item.places.length} ${item.places.length === 1 ? 'Seite' : 'Seiten'}</summary>${list('Bedingungen und Informationsblätter der Website', item.places.filter((entry) => entry.kind === 'documents'))}${list('Produktseiten', item.places.filter((entry) => entry.kind === 'product'))}</details>` : none(item)}</td>
      <td><button type="button" class="filter" data-insurer="" data-name="${escapeHtml(item.name)}" aria-label="Tarif von ${escapeHtml(item.name)} eintragen">Tarif eintragen</button></td></tr>`).join('')}</tbody></table></div>${pager('providers', state)}` : '<p>Kein Anbieter passt zur Suche.</p>'}`;
}

export function productList(state) {
  return state.products.length ? `<div class="db-scroll" tabindex="0" role="region" aria-label="Tarife"><table><thead><tr><th scope="col">Tarif</th><th scope="col">Sparte</th><th scope="col">Versicherte Leistungen</th><th scope="col">Stand</th></tr></thead><tbody>${
    state.products.map((item) => `<tr><th scope="row"><a href="#/market-products/${Number(item.id)}">${escapeHtml(item.provider)}, ${escapeHtml(item.name)}</a></th><td>${escapeHtml(item.line_label)}</td><td>${Number(item.insured)}</td>
      <td>${item.to_check ? '<strong>Neuer Inhalt, bitte prüfen</strong>' : 'Nichts offen'}</td></tr>`).join('')}</tbody></table></div>${pager('catalogue', state)}` : '<p>Kein Tarif passt zur Suche.</p>';
}

export function explorerView(info) {
  const topics = Object.fromEntries(info.topics.map((topic) => [topic.key, topic.label]));
  return `<section class="detail-panel" data-tariff-suggestions></section><section class="detail-panel"><h2>Tarife und Leistungen</h2><p class="scope-note">Ein amtliches Verzeichnis aller Tarife gibt es nicht. Die Liste enthält die hier eingetragenen Tarife.</p>
      <form class="application-form" data-search="catalogue">${line('Anbieter, Tarif oder Leistung', 'q', 'type="search" maxlength="100"')}${field('Sparte', `<select name="line">${options(info.options.lines, '', 'Alle')}</select>`)}
      ${field('Versicherter Fall (Privathaftpflicht)', `<select name="benefit">${options(topics, '', 'Alle')}</select>`)}<label><input type="checkbox" name="to_check" value="1"> Nur mit ungeprüftem Inhalt</label><button class="primary-button">Suchen</button></form>
      <div data-result="catalogue" aria-live="polite"></div>
      <details data-new-product><summary>Tarif eintragen</summary><form class="application-form" data-claim="products">${line('Anbieter', 'provider', 'maxlength="300" required')}<input type="hidden" name="insurer">${line('Tarif', 'name', 'maxlength="120" required')}
      ${field('Sparte', `<select name="line" required>${options(info.options.lines, 'privathaftpflicht')}</select>`)}<button class="primary-button">Tarif speichern</button></form></details></section>
    <section class="detail-panel"><h2>Anbieter und Fundstellen</h2><p class="scope-note">Websites aus den Mitgliederlisten von GDV und PKV-Verband. Die Fundstellen gelten für die ganze Website, auch wenn sich mehrere Anbieter eine teilen.</p>
      <form class="application-form" data-search="providers">${line('Anbieter oder Website', 'q', 'type="search" maxlength="100"')}${field('Sparte', `<select name="line">${options(info.options.lines, '', 'Alle')}</select>`)}
      ${field('Fundstelle', `<select name="found">${options(info.options.found, '', 'Alle')}</select>`)}<button class="primary-button">Suchen</button></form><div data-result="providers" aria-live="polite"></div></section>
    <section class="detail-panel"><h2>Versicherer im amtlichen Register</h2><p class="scope-note">Aus dem amtlichen Register der EIOPA. Ein Versicherer kann mehrfach stehen, wenn er mehrere Zugangswege hat. Sparten nennt das Register nicht.</p>
      <form class="application-form" data-search="insurers">${line('Name', 'q', 'type="search" maxlength="100"')}${field('Zugang', `<select name="access">${options(info.options.access, '', 'Alle')}</select>`)}<button class="primary-button">Suchen</button></form>
      <div data-result="insurers" aria-live="polite"></div><div data-register></div></section>`;
}

export const registerForm = (register) => register.fetchable ? '<form data-claim="register/fetches"><button class="filter">Verzeichnis jetzt abrufen</button></form>'
  : `<p>${register.source ? 'Die Quelle ist nicht für Abrufe freigegeben. Darüber entscheidet die Rolle „legal“ unter' : 'Die Quelle ist noch nicht eingetragen. Bitte die mitgelieferten Angaben übernehmen unter'} <a href="#/market">Marktvergleich</a>.</p>`;

export function pageCard(page) {
  const last = page.last_fetch;
  return `<article class="application-card" data-page-id="${Number(page.id)}"><h3>${escapeHtml(page.kind_label)}</h3><p>${external(page.url, page.url)}<br><strong>${escapeHtml(PAGE_STATES[page.state])}</strong>${
    last ? `<br>Letzter Abruf am ${escapeHtml(dayOf(last.started_at))}. ${escapeHtml(OUTCOMES[last.outcome] || 'Ohne Ergebnis.')}` : ''}</p>
    ${page.fetchable ? `<form data-claim="pages/${Number(page.id)}/fetches"><button class="primary-button">Jetzt abrufen</button></form>` : '<p>Die Quelle ist nicht für Abrufe freigegeben. Angaben lassen sich von Hand erfassen.</p>'}
    ${page.snapshot_id ? `<button type="button" class="filter" data-content="${Number(page.id)}">Textstellen anzeigen</button>` : ''}${
    page.state === 'to_check' ? `<form data-claim="pages/${Number(page.id)}/checks"><input type="hidden" name="snapshot_id" value="${Number(page.snapshot_id)}"><button class="filter">Inhalt als geprüft bestätigen</button></form>` : ''}<div data-suggestions aria-live="polite"></div></article>`;
}

/** Vorschläge füllen nur das Formular. Gespeichert wird erst durch eine Person. */
export function suggestionView(found, product, topics) {
  if (!found.readable) return '<p>Der gespeicherte Inhalt lässt sich nicht als Text lesen.</p>';
  const passages = product.compared ? topics.filter((topic) => found.passages[topic.key]).map((topic) => `<h4>${escapeHtml(topic.label)}</h4><ul>${found.passages[topic.key].map((item) => `<li>${escapeHtml(item.text)} ${
    (item.amounts.length ? item.amounts : ['']).map((amount) => `<button type="button" class="filter" data-use="${escapeHtml(topic.key)}" data-amount="${escapeHtml(amount)}" data-url="${escapeHtml(found.url)}">${amount ? `Mit Grenze ${euro(amount)} übernehmen` : 'In das Formular übernehmen'}</button>`).join(' ')}</li>`).join('')}</ul>`).join('') : '';
  const documents = found.documents.map((item) => `<li>${external(item.url, item.label)} <button type="button" class="filter" data-document="${escapeHtml(item.url)}" data-kind="${escapeHtml(item.kind)}">Als Seite vormerken</button></li>`).join('');
  return `<p class="scope-note">Nach festen Regeln gefunden. Bitte immer am Original prüfen.</p>${passages || '<p>Keine passenden Textstellen gefunden.</p>'}${documents ? `<h4>Dokumente beim Anbieter</h4><ul>${documents}</ul>` : ''}`;
}

export function productView(product, info) {
  const sources = info.sources.filter((item) => item.kind !== 'register'), topics = Object.fromEntries(info.topics.map((topic) => [topic.key, topic.label]));
  const choice = sources.map((item) => `<option value="${Number(item.id)}" data-url="${escapeHtml(item.url)}">${escapeHtml(item.name)}</option>`).join('');
  const known = new Map(product.values.map((value) => [value.topic, value]));
  const rows = product.compared ? info.topics.map((topic) => [topic.label, known.get(topic.key)]) : product.values.map((value) => [value.label, value]);
  return `<p><a href="#/market-products">Zur Suche</a></p><section class="detail-panel"><h2>${escapeHtml(product.provider)}, ${escapeHtml(product.name)}</h2><p>${escapeHtml(product.line_label)}</p>${product.compared ? linkPanel(product) : ''}
      ${rows.length ? `<div class="db-scroll" tabindex="0" role="region" aria-label="Leistungen"><table><thead><tr><th scope="col">Leistung</th><th scope="col">Angabe</th></tr></thead><tbody>${
    rows.map(([label, value]) => `<tr><th scope="row">${escapeHtml(label)}</th><td>${marketCell(value, info.states)}</td></tr>`).join('')}</tbody></table></div>` : '<p>Noch keine Leistung erfasst.</p>'}
      <details><summary>Verlauf (${product.history.length})</summary><ul>${product.history.map((value) => `<li>${escapeHtml(dayOf(value.recorded_at))}, ${escapeHtml(value.label)}: ${escapeHtml(value.state_label)}${value.limit ? `, bis ${euro(value.limit)}` : ''} (${escapeHtml(value.recorded_by)})</li>`).join('')}</ul></details></section>
    ${confirmForm(product, info.topics, info.states)}<section class="detail-panel"><h2>Seiten des Anbieters</h2>${product.pages.map(pageCard).join('') || '<p>Noch keine Seite eingetragen.</p>'}
      ${choice ? `<details data-new-page><summary>Seite eintragen</summary><form class="application-form" data-claim="products/${Number(product.id)}/pages">${field('Quelle', `<select name="source_id" required>${choice}</select>`)}
      ${field('Art', `<select name="kind" required>${options(info.options.page_kinds)}</select>`)}${line('Adresse', 'url', `type="url" maxlength="500" value="${escapeHtml(sources[0].url)}" required`)}<button class="primary-button">Seite speichern</button></form></details>` : '<p>Bitte zuerst unter <a href="#/market">Marktvergleich</a> eine Quelle eintragen.</p>'}</section>
    ${choice ? `<section class="detail-panel" data-capture><h2>Leistung erfassen</h2><form class="application-form" data-claim="products/${Number(product.id)}/values">
      ${product.compared ? field('Fall', `<select name="topic" required>${options(topics)}</select>`) : line('Leistung in eigenen Worten', 'topic', 'maxlength="80" required')}${field('Angabe', `<select name="state" required>${options(info.states)}</select>`)}
      ${line('Grenze in EUR (optional)', 'limit', 'inputmode="decimal" maxlength="15"')}${line('Selbstbeteiligung in EUR (optional)', 'deductible', 'inputmode="decimal" maxlength="15"')}
      ${field('Quelle', `<select name="source_id" required>${choice}</select>`)}${line('Genaue Seite', 'url', `type="url" maxlength="500" value="${escapeHtml(sources[0].url)}" required`)}${line('Fundstelle, etwa Tabelle und Zeile', 'location', 'maxlength="200" required')}
      ${line('Stand laut Quelle (optional)', 'edition', 'maxlength="60"')}${line('Gelesen am', 'read_on', `type="date" max="${today()}" value="${today()}" required`)}${line('Anmerkung in eigenen Worten (optional)', 'note', 'maxlength="300"')}
      <button class="primary-button">Leistung speichern</button></form></section>` : ''}`;
}

function frame(root) {
  root.innerHTML = '<div class="page-heading"><h1>Marktprodukte</h1><p>Versicherer, Tarife und Leistungen am deutschen Markt.</p><p><a href="#/market-landscape">Privathaftpflicht im Überblick</a></p></div><p role="status" class="form-status"></p><div data-content></div>';
  return [root.querySelector('[role="status"]'), root.querySelector('[data-content]')];
}

const outcomeText = ({ outcome, counts }) => (OUTCOMES[outcome] || 'Gespeichert.') + (counts ? ` ${counts.entries} Einträge, ${counts.added} neu, ${counts.changed} geändert, ${counts.ended} entfallen.` : '');

async function mountSearch(root, status, content) {
  const filters = { catalogue: {}, providers: {}, insurers: {} };
  let info;
  const views = { catalogue: productList, providers: (found) => providerList(found, info.options.found), insurers: insurerList };
  const load = async (list, page = 1) => {
    const found = await request(`${BASE}/${list}?${query({ ...filters[list], page: String(page) })}`);
    content.querySelector(`[data-result="${list}"]`).innerHTML = views[list](found);
    if (list === 'insurers') content.querySelector('[data-register]').innerHTML = registerForm(found.register);
  };
  const loadSuggestions = async () => { content.querySelector('[data-tariff-suggestions]').innerHTML = suggestionList(await request(`${BASE}/suggestions`)); };
  const show = (list, page) => load(list, page).catch((error) => { status.textContent = error.message; });
  root.addEventListener('submit', (event) => {
    const list = event.target.dataset.search;
    if (!list) return;
    event.preventDefault();
    filters[list] = Object.fromEntries(new FormData(event.target));
    show(list);
  });
  root.addEventListener('click', (event) => {
    const page = event.target.closest('[data-page]'), insurer = event.target.closest('[data-insurer]');
    if (page) show(page.dataset.list, Number(page.dataset.page));
    if (!insurer) return;
    const details = content.querySelector('[data-new-product]'), form = details.querySelector('form');
    details.open = true;
    form.elements.provider.value = insurer.dataset.name;
    form.elements.insurer.value = insurer.dataset.insurer;
    form.elements.name.focus();
  });
  root.addEventListener('input', (event) => { // Ein anderer Name gehört nicht mehr zum gewählten Versicherer
    if (event.target.name === 'provider') event.target.form.elements.insurer.value = '';
  });
  handleForms(root, status, async (action, form) => {
    const result = await request(`${BASE}/${action}`, marketBody(form));
    if (result.product_id) { location.hash = `#/market-products/${result.product_id}`; return; }
    if (action.startsWith('suggestions/')) { status.textContent = 'Vorschlag abgelehnt.'; await loadSuggestions(); return; }
    if (action === 'products') { location.hash = `#/market-products/${result.id}`; return; }
    status.textContent = outcomeText(result);
    await load('insurers');
  });
  info = await request(BASE);
  content.innerHTML = explorerView(info);
  await Promise.all([loadSuggestions(), ...Object.keys(filters).map((list) => load(list))]);
}

async function mountProduct(root, status, content, id) {
  let info, product;
  const load = async () => {
    [info, { product }] = await Promise.all([request(BASE), request(`${BASE}/products/${id}`)]);
    content.innerHTML = productView(product, info);
  };
  const choose = (form, url) => { // Quelle der Adresse wählen, sonst bleibt die bisherige
    const same = (value) => { try { return new URL(value).hostname === new URL(url).hostname; } catch { return false; } };
    const found = [...form.elements.source_id.options].find((option) => same(option.dataset.url));
    if (found) form.elements.source_id.value = found.value;
    form.elements.url.value = url;
  };
  root.addEventListener('change', (event) => {
    if (event.target.name === 'source_id') event.target.form.elements.url.value = event.target.selectedOptions[0].dataset.url;
  });
  root.addEventListener('click', async (event) => {
    const shown = event.target.closest('[data-content]'), used = event.target.closest('[data-use]'), found = event.target.closest('[data-document]');
    if (shown?.matches('button')) {
      try { shown.closest('article').querySelector('[data-suggestions]').innerHTML = suggestionView(await request(`${BASE}/pages/${Number(shown.dataset.content)}/content`), product, info.topics); }
      catch (error) { status.textContent = error.message; }
    } else if (used) {
      const form = content.querySelector('[data-capture] form');
      choose(form, used.dataset.url);
      form.elements.topic.value = used.dataset.use;
      form.elements.state.value = 'insured';
      form.elements.limit.value = used.dataset.amount.replace('.', ',');
      form.elements.location.focus();
    } else if (found) {
      const details = content.querySelector('[data-new-page]'), form = details.querySelector('form');
      details.open = true;
      choose(form, found.dataset.document);
      form.elements.kind.value = found.dataset.kind;
      form.querySelector('button').focus();
    }
  });
  handleForms(root, status, async (action, form) => {
    const body = action.endsWith('/checks') ? { snapshot_id: Number(form.get('snapshot_id')) } : action.endsWith('/value-sets') ? confirmBody(form) : marketBody(form);
    const result = await request(`${BASE}/${action}`, body);
    await load();
    status.textContent = action.endsWith('/fetches') ? outcomeText(result) : 'Gespeichert.';
  });
  await load();
}

export async function mountMarketProducts(root, id) {
  const [status, content] = frame(root);
  try { await (id ? mountProduct(root, status, content, id) : mountSearch(root, status, content)); } catch (error) { status.textContent = error.message; }
}
