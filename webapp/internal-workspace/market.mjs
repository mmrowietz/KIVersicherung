/** Marktvergleich: eigener Tarif neben Tarifen anderer Anbieter, dazu Quellenregister und Erfassung. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf, today } from '../shared/dates.mjs';

const BASE = '/api/internal/market';
const money = (amount) => `${Number(amount).toLocaleString('de-DE', { maximumFractionDigits: 2 })} EUR`;
const options = (values) => Object.entries(values).map(([key, label]) => `<option value="${escapeHtml(key)}">${escapeHtml(label)}</option>`).join('');
const field = (label, input) => `<label>${label} ${input}</label>`;
const line = (label, name, attributes = 'required') => field(label, `<input name="${name}" ${attributes}>`);

const FETCHED = { new: 'Neuer Inhalt gespeichert. Erkannte Tarife stehen unter Marktprodukte.', unchanged: 'Der Inhalt ist unverändert.', failed: 'Die Seite war nicht erreichbar.', blocked: 'Die Quelle hat den Abruf abgewiesen. Sie braucht eine neue Prüfung.' };

const amounts = (value) => [value.limit && `bis ${money(value.limit)}`, value.deductible && `Selbstbeteiligung ${money(value.deductible)}`].filter(Boolean).map((text) => `<br>${escapeHtml(text)}`).join('');

/** Ohne Angabe gilt „Nicht bekannt“, nie „Nicht versichert“. */
export function marketCell(value, states) {
  if (!value) return `<span class="market-unknown">${escapeHtml(states.unknown)}</span><br>Nicht erfasst`;
  const read = [`Gelesen am ${dayOf(value.read_on)}`, value.edition].filter(Boolean).join(' · ');
  return `<strong class="market-${escapeHtml(value.state)}">${escapeHtml(states[value.state])}</strong>${amounts(value)}${value.note ? `<br>${escapeHtml(value.note)}` : ''}
    <details><summary>Quelle</summary><a href="${escapeHtml(value.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(value.source)}</a><br>${escapeHtml(value.location)}<br>${escapeHtml(read)}</details>`;
}

const ownCell = (value, states) => `<strong class="market-${escapeHtml(value.state)}">${escapeHtml(states[value.state])}</strong>${amounts(value)}${
  value.coverages.length ? `<br>${escapeHtml(value.coverages.join(', '))}` : ''}`;

export function comparisonTable({ topics, own, products, states }) {
  return `<div class="db-scroll market-table" tabindex="0" role="region" aria-label="Leistungsvergleich"><table><thead><tr><th scope="col">Fall</th>${
    own.map((item) => `<th scope="col">Eigener Tarif<br>${escapeHtml(item.version)}</th>`).join('')}${
    products.map((item) => `<th scope="col">${escapeHtml(item.provider)}<br>${escapeHtml(item.name)}</th>`).join('')}</tr></thead><tbody>${
    topics.map((topic) => `<tr><th scope="row">${escapeHtml(topic.label)}</th>${own.map((item) => `<td>${ownCell(item.values[topic.key], states)}</td>`).join('')}${
      products.map((item) => `<td>${marketCell(item.values[topic.key], states)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function reviewForm(source, choices, limits) {
  return `<details><summary>Quelle prüfen</summary><form class="application-form" data-claim="sources/${Number(source.id)}/reviews">
    ${field('robots.txt', `<select name="robots" required>${options(choices.robots)}</select>`)}${field('Nutzungsbedingungen', `<select name="terms" required>${options(choices.terms)}</select>`)}
    ${line('Adresse der Nutzungsbedingungen (optional)', 'terms_url', 'type="url" maxlength="500"')}${field('Entscheidung', `<select name="decision" required>${options(choices.decisions)}</select>`)}
    ${line('Abrufe je Tag, nur bei Freigabe', 'max_per_day', `type="number" min="1" max="${Number(limits.max_per_day)}"`)}${line('Sekunden zwischen Abrufen, nur bei Freigabe', 'min_interval', `type="number" min="${Number(limits.min_interval)}" max="86400"`)}
    ${line('Begründung', 'reason', 'maxlength="1000" required')}<button class="primary-button">Prüfung speichern</button></form></details>`;
}

export function sourceCard(source, { options: choices, limits, can_review: canReview }) {
  const { review } = source;
  return `<article class="application-card"><h3>${escapeHtml(`Nr. ${source.id}, ${source.name}`)}</h3>
    <p><a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.url)}</a><br>${escapeHtml(source.kind_label)}</p>
    <p><strong>${escapeHtml(source.blocked ? 'Abgewiesen, neue Prüfung nötig' : review ? review.decision_label : 'Noch nicht geprüft')}</strong>${review ? `<br>${escapeHtml(review.reason)}<br>${escapeHtml(
    `robots.txt: ${review.robots}. Nutzungsbedingungen: ${review.terms}.`)}<br>${escapeHtml(`Geprüft am ${dayOf(review.recorded_at)} von ${review.recorded_by}`)}` : ''}${
    review?.max_per_day ? `<br>Höchstens ${Number(review.max_per_day)} Abrufe je Tag, Abstand ${Number(review.min_interval)} Sekunden` : ''}<br>Abrufe bisher: ${Number(source.fetches)}</p>${review?.decision === 'approved' && !source.blocked && source.kind !== 'register' ? `<form data-claim="sources/${Number(source.id)}/fetches"><button class="filter">Produktseite jetzt abrufen</button></form>` : ''}${canReview ? reviewForm(source, choices, limits) : ''}</article>`;
}

function captureForms(state) {
  const pages = state.sources.filter((item) => item.kind !== 'register'); // Das Verzeichnis nennt keine Leistungen
  const sources = pages.map((item) => `<option value="${Number(item.id)}" data-url="${escapeHtml(item.url)}">${escapeHtml(item.name)}</option>`).join('');
  return `<details><summary>Quelle eintragen</summary><form class="application-form" data-claim="sources">${line('Bezeichnung', 'name', 'maxlength="120" required')}
      ${field('Art', `<select name="kind" required>${options(state.options.kinds)}</select>`)}${line('Adresse', 'url', 'type="url" maxlength="500" placeholder="https://" required')}<button class="primary-button">Quelle speichern</button></form></details>
    <details><summary>Tarif eintragen</summary><form class="application-form" data-claim="products">${line('Anbieter', 'provider', 'maxlength="120" required')}${line('Tarif', 'name', 'maxlength="120" required')}
      <button class="primary-button">Tarif speichern</button></form></details>
    ${state.products.length && sources ? `<details><summary>Angabe erfassen</summary><form class="application-form" data-claim="values">
      ${field('Tarif', `<select name="product" required>${state.products.map((item) => `<option value="${Number(item.id)}">${escapeHtml(`${item.provider}, ${item.name}`)}</option>`).join('')}</select>`)}
      ${field('Fall', `<select name="topic" required>${options(Object.fromEntries(state.topics.map((topic) => [topic.key, topic.label])))}</select>`)}${field('Angabe', `<select name="state" required>${options(state.states)}</select>`)}
      ${line('Grenze in EUR (optional)', 'limit', 'inputmode="decimal" maxlength="15"')}${line('Selbstbeteiligung in EUR (optional)', 'deductible', 'inputmode="decimal" maxlength="15"')}
      ${field('Quelle', `<select name="source_id" required>${sources}</select>`)}${line('Genaue Seite', 'url', `type="url" maxlength="500" value="${escapeHtml(pages[0].url)}" required`)}${line('Fundstelle, etwa Tabelle und Zeile', 'location', 'maxlength="200" required')}
      ${line('Stand laut Quelle (optional)', 'edition', 'maxlength="60"')}${line('Gelesen am', 'read_on', `type="date" max="${today()}" value="${today()}" required`)}${line('Anmerkung in eigenen Worten (optional)', 'note', 'maxlength="300"')}
      <button class="primary-button">Angabe speichern</button></form></details>` : ''}`;
}

/** Leere optionale Felder entfallen, Nummern werden Zahlen. */
export function marketBody(form) {
  const numbers = new Set(['source_id', 'product_id', 'max_per_day', 'min_interval']);
  return Object.fromEntries([...form].filter(([name, value]) => name !== 'product' && value.trim() !== '').map(([name, value]) =>
    [name, numbers.has(name) ? Number(value) : ['limit', 'deductible'].includes(name) ? value.trim().replace(',', '.') : value.trim()]));
}

/** Offene Prüfungen stehen vorn, denn ohne Entscheidung geschieht nichts. */
export function sourceGroups(state) {
  const kind = (source) => !source.review || source.blocked ? 'open' : source.review.decision === 'approved' ? 'approved' : 'closed';
  return Object.entries({ open: 'Prüfung offen', approved: 'Freigegeben', closed: 'Nur von Hand oder abgelehnt' }).map(([key, label]) => {
    const found = state.sources.filter((source) => kind(source) === key);
    return found.length ? `<details${key === 'approved' || found.length < 6 ? ' open' : ''}><summary>${label} (${found.length})</summary>${found.map((source) => sourceCard(source, state)).join('')}</details>` : '';
  }).join('') || '<p>Noch keine Quelle eingetragen.</p>';
}

export function marketView(state) {
  return `<section class="detail-panel"><h2>Leistungen im Vergleich</h2>
      <p class="scope-note">Angaben anderer Anbieter stammen von Hand aus öffentlichen Seiten und ersetzen keine Prüfung der Bedingungen. „Nicht bekannt“ bedeutet nicht „nicht versichert“. Der eigene Tarif ist fiktiv und antwortet mit seiner Deckungsregel.</p>
      ${state.products.length ? comparisonTable(state) : '<p>Noch keine Tarife anderer Anbieter erfasst.</p>'}
      <form class="application-form" data-claim="captures"><button class="filter">Mitgelieferte Angaben übernehmen</button></form></section>
    <section class="detail-panel"><h2>Erfassen</h2>${captureForms(state)}</section>
    <section class="detail-panel"><h2>Quellen (${state.sources.length})</h2><p class="scope-note">Abrufe sind nur bei freigegebenen Quellen möglich. Sie starten hier, unter <a href="#/market-products">Marktprodukte</a> oder regelmäßig im Server. Über eine Quelle entscheidet die Rolle „legal“, jede einzeln.</p>
      <form data-claim="place-sources"><button class="filter">Quellen aus den Fundstellen der Privathaftpflicht eintragen</button></form>
      ${sourceGroups(state)}</section>`;
}

export async function mountMarket(root) {
  root.innerHTML = '<div class="page-heading"><h1>Marktvergleich</h1><p>Leistungen der Privathaftpflicht in Deutschland.</p></div><p role="status" class="form-status"></p><div data-content></div>';
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = marketView(await request(BASE)); };
  root.addEventListener('change', (event) => {
    if (event.target.name === 'source_id') event.target.form.elements.url.value = event.target.selectedOptions[0].dataset.url;
  });
  handleForms(root, status, async (action, form) => {
    const path = action === 'values' ? `products/${Number(form.get('product'))}/values` : action;
    const result = await request(`${BASE}/${path}`, marketBody(form));
    await load();
    status.textContent = action.endsWith('/fetches') ? `${FETCHED[result.outcome] || 'Abruf beendet.'} ${result.url}` : action === 'place-sources' ? result.added ? `${result.added} Quellen eingetragen. Jede braucht eine eigene Prüfung.` : 'Alle Websites mit Produktseite sind schon eingetragen.'
      : action === 'captures' ? result.added ? `${result.added} Einträge übernommen.` : 'Alle mitgelieferten Angaben sind schon gespeichert.' : 'Gespeichert.';
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
