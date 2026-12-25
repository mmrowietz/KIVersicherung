import { loadProductCatalog } from '../shared/product-catalog-view.mjs';
import { escapeHtml } from '../shared/claims.mjs';

// Regeln der Produktversion neben der gesetzlichen Grenze. Verstöße kommen nicht vor: Solche Versionen lädt der Server nicht.
export function legalMinimumTable(minimum) {
  const rows = minimum.checks.map((item) => `<tr><td>${escapeHtml(item.label)}</td><td>${escapeHtml(item.actual)}</td>
    <td>${escapeHtml(item.required)}</td><td>${escapeHtml(item.provision)}</td></tr>`).join('');
  return `<p>Regelstand ${escapeHtml(minimum.version)} vom ${escapeHtml(minimum.as_of)}. Nicht juristisch geprüft.</p>
    <div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Gesetzliche Mindestanforderungen"><table>
      <thead><tr><th>Regel</th><th>Dieses Produkt</th><th>Gesetz</th><th>Vorschrift</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${minimum.open.map((item) => `<p>Offen: ${escapeHtml(item.label)} (${escapeHtml(item.provision)}). ${escapeHtml(item.note)}</p>`).join('')}`;
}

export async function mountProductCatalog(root, selection = []) {
  const lines = await loadProductCatalog(root, selection, true);
  const panel = root.querySelector('#product-details');
  if (!lines || !panel) return;
  try {
    const response = await fetch('/api/technical/product-catalog/' + selection.map(encodeURIComponent).join('/'));
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Produktdetails konnten nicht geladen werden.');
    const product = data.product;
    panel.replaceChildren();
    const legal = document.createElement('details');
    legal.open = true;
    legal.innerHTML = `<summary>Gesetzliche Mindestanforderungen</summary>${legalMinimumTable(product.legal_minimum)}`;
    panel.append(legal);
    for (const [title, value] of [
      ['Beitragsmodell', product.premium_model], ['Annahmeregeln', product.acceptance_rules],
      ['Änderungsregeln', product.change_pricing_rules], ['Fristen', product.termination_terms],
      ['Beendigungsgründe', product.termination_reasons], ['Vorgänge und Folgen', product.business_events],
      ['Zahlweisen', product.payment_plan_rules], ['Verlängerung', product.renewal_rules], ['Tarifwechsel', product.tariff_change_rules],
      ['Beitragsanpassung', product.adjustment_rules], ['Schadenarten', product.claim_rules], ['Schadenreserven', product.reserve_rules],
      ['Versicherungsteuer', product.tax_rules],
    ]) {
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = title;
      const pre = document.createElement('pre');
      pre.textContent = JSON.stringify(value, null, 2);
      details.append(summary, pre);
      panel.append(details);
    }
  } catch (error) { panel.textContent = error.message; }
}
