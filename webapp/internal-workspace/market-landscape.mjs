/** Privathaftpflicht im Überblick: Anbieter, ihre Tarife und ob Produktinformationen und Leistungen bekannt sind. Liest den Marktkatalog. */
import { escapeHtml, request } from '../shared/claims.mjs';

const BASE = '/api/internal/market';
const STATES = { insured: 'Versichert', not_insured: 'Nicht versichert', unknown: 'Nicht bekannt' };
const INFO_ORDER = ['documents', 'product', 'none'];
const BENEFIT_ORDER = ['complete', 'partial', 'none'];
const external = (url, label) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`;

const NEXT = { missing: '#/market', registered: '#/market', blocked: '#/market', waiting: '#/market', suggestion: '#/market-products' };

/** Wo die Erfassung je Anbieter steht. Ein Verweis führt dorthin, wo jemand etwas tun kann. */
export function stageText(stage, labels) {
  const label = escapeHtml(labels[stage] || 'Unbekannt');
  return NEXT[stage] ? `<a href="${NEXT[stage]}">${label}</a>` : label;
}

function stagePanel(view) {
  const rows = Object.entries(view.stage_labels).filter(([key]) => view.counts.stages[key]).map(([key]) => `<tr><th scope="row">${stageText(key, view.stage_labels)}</th><td>${Number(view.counts.stages[key])}</td></tr>`).join('');
  return `<section class="detail-panel"><h2>Stand der Erfassung</h2><p class="scope-note">Zeigt je Anbieter den nächsten offenen Schritt von der Quelle bis zum Tarif.</p>${rows ? `<div class="db-scroll" tabindex="0" role="region" aria-label="Stand der Erfassung"><table class="legal-table"><thead><tr><th scope="col">Stand</th><th scope="col">Teilnehmer</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<p>Keine Teilnehmer.</p>'}</section>`;
}

/** Ein Balken mit Anteilen. Jede Strecke trägt ihre Zahl als Text, die Legende nennt die Bedeutung. */
export function bar(title, order, counts, labels, total) {
  const parts = order.filter((key) => counts[key] > 0).map((key) => `<span class="landscape-part landscape-part--${key}" style="flex:${Number(counts[key])} 0 0" title="${escapeHtml(labels[key])}: ${Number(counts[key])}">${Number(counts[key])}</span>`).join('');
  const legend = order.map((key) => `<li><span class="landscape-key landscape-part--${key}"></span>${escapeHtml(labels[key])}: <strong>${Number(counts[key])}</strong></li>`).join('');
  return `<section class="detail-panel"><h2>${escapeHtml(title)}</h2><p class="scope-note">Von ${Number(total)} Teilnehmern.</p>
    <div class="landscape-bar" role="img" aria-label="${escapeHtml(title)}: ${order.map((key) => `${labels[key]} ${Number(counts[key])}`).join(', ')}">${parts}</div>
    <ul class="landscape-legend">${legend}</ul></section>`;
}

const productText = (item, labels, topics) => `${escapeHtml(item.name)}: ${escapeHtml(labels.benefits[item.benefits])}, ${Number(item.recorded)} von ${topics} Themen erfasst`;

function participantRow(item, labels, topics) {
  const places = item.places.length ? `<details><summary>${item.places.length} ${item.places.length === 1 ? 'Fundstelle' : 'Fundstellen'}</summary><ul>${item.places.map((place) =>
    `<li>${external(place.url, place.title)}${place.documents ? `, ${Number(place.documents)} ${place.documents === 1 ? 'Dokument' : 'Dokumente'}` : ''}</li>`).join('')}</ul></details>` : 'Keine Fundstelle';
  const products = item.products.length ? `<ul>${item.products.map((product) => `<li>${productText(product, labels, topics)}</li>`).join('')}</ul>` : 'Kein Tarif erfasst';
  const website = item.website ? external(item.website, item.website.replace(/^https:\/\//, '')) : 'Keine Website genannt';
  return `<tr data-info="${escapeHtml(item.info)}" data-benefits="${escapeHtml(item.benefits)}" data-products="${item.products.length ? 'yes' : 'no'}" data-stage="${escapeHtml(item.stage)}">
    <th scope="row">${escapeHtml(item.name)}${item.declared ? '' : '<br><small>Nicht im Verzeichnis, nur über den Tarif eingetragen</small>'}</th>
    <td>${website}</td><td>${escapeHtml(labels.info[item.info])}${places}</td><td>${products}</td><td>${escapeHtml(labels.benefits[item.benefits])}</td><td>${stageText(item.stage, labels.stages)}</td></tr>`;
}

function matrix(view) {
  const products = view.participants.flatMap((item) => item.products.map((product) => ({ ...product, provider: item.name })));
  if (!products.length) return '<p>Noch kein Tarif erfasst.</p>';
  const head = products.map((product) => `<th scope="col">${escapeHtml(product.provider)}<br>${escapeHtml(product.name)}</th>`).join('');
  const body = view.topics.map((topic) => `<tr><th scope="row">${escapeHtml(topic.label)}</th>${products.map((product) =>
    `<td>${escapeHtml(STATES[product.states[topic.key]] || 'Keine Angabe')}</td>`).join('')}</tr>`).join('');
  return `<div class="db-scroll" tabindex="0" role="region" aria-label="Leistungen der erfassten Tarife"><table class="legal-table"><thead><tr><th scope="col">Versicherter Fall</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export function landscapeView(view) {
  const labels = { info: view.info, benefits: view.benefit_labels, stages: view.stage_labels };
  const rank = (item) => [item.products.length ? 0 : 1, INFO_ORDER.indexOf(item.info), item.name];
  const rows = [...view.participants].sort((a, b) => {
    const [x, y] = [rank(a), rank(b)];
    return x[0] - y[0] || x[1] - y[1] || String(x[2]).localeCompare(String(y[2]), 'de');
  });
  const date = view.read_on ? `Stand ${view.read_on.split('-').reverse().join('.')}` : 'Noch kein Verzeichnis übernommen';
  return `<p class="scope-note">${escapeHtml(date)}. Teilnehmer sind Anbieter, die Privathaftpflicht im Verzeichnis des GDV angeben, und Anbieter mit einem eingetragenen Tarif. Ein Tarif ist bekannt, wenn seine Leistungen eingetragen sind. Ein amtliches Verzeichnis aller Tarife gibt es nicht.</p>
    <div class="landscape-summary"><span>${Number(view.total)} Teilnehmer</span><span>${Number(view.declared)} mit Privathaftpflicht im Verzeichnis</span><span>${Number(view.participants.reduce((sum, item) => sum + item.products.length, 0))} erfasste Tarife</span></div>
    ${bar('Produktinformationen', INFO_ORDER, view.counts.info, labels.info, view.total)}
    ${bar('Leistungen der Tarife', BENEFIT_ORDER, view.counts.benefits, labels.benefits, view.total)}
    ${stagePanel(view)}
    <section class="detail-panel"><h2>Teilnehmer</h2>
      <form class="application-form"><label>Zeige <select name="filter" data-landscape-filter><option value="">Alle</option><option value="products">Mit erfasstem Tarif</option><option value="unknown">Ohne bekannte Produktinformationen</option>${Object.entries(view.stage_labels).filter(([key]) => view.counts.stages[key]).map(([key, label]) => `<option value="stage:${escapeHtml(key)}">Stand: ${escapeHtml(label)}</option>`).join('')}</select></label></form>
      <div class="db-scroll" tabindex="0" role="region" aria-label="Teilnehmer" data-participants><table><thead><tr><th scope="col">Anbieter</th><th scope="col">Website</th><th scope="col">Produktinformationen</th><th scope="col">Erfasste Tarife</th><th scope="col">Leistungen</th><th scope="col">Stand der Erfassung</th></tr></thead>
      <tbody>${rows.map((item) => participantRow(item, labels, view.topics.length)).join('')}</tbody></table></div></section>
    <section class="detail-panel"><h2>Leistungen der erfassten Tarife</h2><p class="scope-note">Die Angaben stammen aus den Quellen der Tarife. Nicht bekannt heißt: noch nicht erfasst oder nicht eindeutig.</p>${matrix(view)}</section>`;
}

export function applyFilter(root, value) {
  for (const row of root.querySelectorAll('[data-participants] tbody tr')) {
    const visible = value === 'products' ? row.dataset.products === 'yes' : value === 'unknown' ? row.dataset.info === 'none' : value.startsWith('stage:') ? row.dataset.stage === value.slice(6) : true;
    row.hidden = !visible;
  }
}

export async function mountLandscape(root) {
  root.innerHTML = '<div class="page-heading"><h1>Privathaftpflicht im Überblick</h1><p>Anbieter, ihre Tarife und was über sie bekannt ist.</p></div><p><a href="#/market-products">Zurück zu Marktprodukte</a></p><p role="status" class="form-status"></p><div data-content></div>';
  const status = root.querySelector('[role="status"]');
  const content = root.querySelector('[data-content]');
  try {
    content.innerHTML = landscapeView(await request(`${BASE}/landscape`));
    content.querySelector('[data-landscape-filter]').addEventListener('change', (event) => applyFilter(content, event.target.value));
  } catch (error) {
    status.textContent = error.message;
  }
}
