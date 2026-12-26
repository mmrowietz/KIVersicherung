import { conditionsView } from './conditions.mjs';
import { findProductLevel, productPath } from './product-navigation.mjs';

export const escapeText = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

/** Beträge sind Dezimalwerte als Text. Andere Angaben bleiben, wie sie sind. */
const amount = value => /^\d+(\.\d+)?$/.test(value) ? Number(value).toLocaleString('de-DE') + ' EUR' : value;

function tile(title, text, selection) {
  return '<a class="tile core" href="' + productPath(selection) + '"><h2>' + escapeText(title) +
    '</h2><p>' + escapeText(text) + '</p></a>';
}

export function productCatalogView(lines, selection = [], technical = false) {
  const { line, product, version, found } = findProductLevel(lines, selection);
  if (!found) return '<p>Produktansicht nicht gefunden.</p><a href="#/produkte">Zum Katalog</a>';
  const crumbs = ['<a href="#/produkte">Sparten</a>'];
  if (line) crumbs.push('<a href="' + productPath([line.id]) + '">' + escapeText(line.name) + '</a>');
  if (product) crumbs.push('<a href="' + productPath([line.id, product.id]) + '">' + escapeText(product.name) + '</a>');
  if (version) crumbs.push(escapeText(version.version));
  let title = 'Versicherungssparten', cards = '';
  if (!line) {
    cards = lines.map(l => tile(l.name, l.products.length + (l.products.length === 1 ? ' Produkt' : ' Produkte'), [l.id])).join('');
  } else if (!product) {
    title = line.name;
    cards = line.products.map(p => tile(p.name, p.versions.length + ' Versionen', [line.id, p.id])).join('');
  } else if (!version) {
    title = product.name;
    cards = product.versions.map(v => tile(v.version, 'Gültig ab ' + v.valid_from +
      (v.new_business ? ' · Neuanträge' : ' · Altbestand'), [line.id, product.id, v.version])).join('');
  } else {
    title = product.name + ' · ' + version.version;
    cards = '<section class="detail-panel benefits"><h2>Leistungsinhalte</h2>' + version.contents.map(c =>
      '<h3>' + escapeText(c.title) + '</h3><p>' + escapeText(c.description) +
      '</p><p class="scope-note">' + escapeText([c.limit && 'Bis ' + amount(c.limit) + ' je Schaden', c.deductible && 'Selbstbeteiligung ' + amount(c.deductible)].filter(Boolean).join(' · ')) + '</p>').join('') +
      '<p>Gültig ab ' + escapeText(version.valid_from) + ' · Ende ' + escapeText(version.valid_until || 'offen') + '</p>' + (version.offer_valid_days ?
        '<p>Ein Angebot gilt ' + Number(version.offer_valid_days) + (Number(version.offer_valid_days) === 1 ? ' Tag' : ' Tage') + ', längstens bis zum Versicherungsbeginn.</p>' : '') + '</section>' +
      (version.conditions ? '<section class="detail-panel"><h2>Bedingungen</h2><details><summary>Bedingungen lesen</summary>' + conditionsView(version.conditions) + '</details></section>' : '');
    if (!technical && version.new_business && product.id === 'phv-demo') {
      cards += '<a class="primary-button" data-element="public.product.apply" href="' + productPath(selection, true) + '">Beitrag berechnen und Antrag stellen</a>';
    }
    if (technical) cards += '<section class="detail-panel" id="product-details"><p>Details werden geladen …</p></section>';
  }
  return '<nav class="product-crumbs" aria-label="Produktnavigation">' + crumbs.join(' / ') + '</nav>' +
    '<div class="page-heading"><div class="eyebrow">' + (technical ? 'Technischer Produktkatalog' : 'Versicherungsprodukte') +
    '</div><h1>' + escapeText(title) + '</h1></div><div class="' +
    (version ? 'product-detail' : 'tile-grid') + '">' + (cards || '<p>Keine Einträge vorhanden.</p>') + '</div>';
}

export async function loadProductCatalog(root, selection, technical) {
  const panel = document.createElement('div');
  root.replaceChildren(panel);
  panel.innerHTML = '<p role="status">Produktkatalog wird geladen …</p>';
  try {
    const response = await fetch(technical ? '/api/technical/product-catalog' : '/api/public/product-catalog');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Produktkatalog konnte nicht geladen werden.');
    panel.innerHTML = productCatalogView(data.lines, selection, technical);
    return panel.isConnected ? data.lines : null;
  } catch (error) {
    panel.textContent = error.message;
    return null;
  }
}
