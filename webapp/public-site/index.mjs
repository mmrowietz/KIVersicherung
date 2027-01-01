import { escapeHtml, request } from '../shared/claims.mjs';
import { mountAccess } from '../shared/portal-access.mjs';
import { loadProductCatalog } from '../shared/product-catalog-view.mjs';
import { findProductLevel, productPath } from '../shared/product-navigation.mjs';
import { mountApplication } from './application.mjs';
import { renderDeathReport } from './death-report.mjs';
import { WITH_FORM, entryPage, homePage, openProducts, renderConfirmation } from './entry.mjs';
import { renderOffer } from './offers.mjs';
import { mountInvitee } from '../shared/transfer.mjs';
import { renderWithdrawal } from './withdrawal.mjs';

/** Lädt den Katalog und zeichnet nur, wenn der Kunde die Seite nicht schon verlassen hat. */
async function withCatalog(root, draw) {
  const waiting = document.createElement('p');
  waiting.textContent = 'Produkte werden geladen …';
  root.replaceChildren(waiting);
  try {
    const { lines } = await request('/api/public/product-catalog');
    if (waiting.isConnected) draw(lines);
  } catch (error) { if (waiting.isConnected) waiting.textContent = error.message; }
}

function renderApplication(root, selection, lines) {
  const { found, product, version } = findProductLevel(lines, selection);
  if (!found || !version?.new_business || !WITH_FORM.includes(product.id))
    throw new Error('Für diese Produktversion ist kein Antragsformular verfügbar.');
  root.innerHTML = `<a class="back-link" data-element="public.application.back_to_choice" href="#/antrag">← Zur Auswahl</a>
    <div class="page-heading"><p class="eyebrow">${escapeHtml(product.name)} · Tarif ${escapeHtml(version.version)}</p><h1>Neuen Antrag stellen</h1>
      <p>Regeln prüfen Ihren Antrag sofort. Es entsteht nur ein fiktiver Demovertrag. <a data-element="public.application.contents" href="${productPath(selection)}">Leistungen ansehen</a></p></div><div data-application></div>`;
  mountApplication(root.querySelector('[data-application]'), { product: product.id, version: version.version, offers: version.offer_valid_days });
}

export async function renderPublic(root, page, selection = []) {
  if (page === 'start') root.innerHTML = homePage();
  else if (page === 'produkte') await loadProductCatalog(root, selection, false);
  else if (page === 'antrag') {
    await withCatalog(root, (lines) => {
      if (selection.length === 3) renderApplication(root, selection, lines);
      else root.innerHTML = entryPage(openProducts(lines));
    });
  }
  else if (page === 'nachweis') renderConfirmation(root);
  else if (page === 'angebot') await renderOffer(root, selection[0]);
  else if (page === 'widerruf') renderWithdrawal(root);
  else if (page === 'todesfall') renderDeathReport(root);
  else if (page === 'uebernahme') {
    root.innerHTML = `<div class="page-heading"><h1>Vertrag übernehmen</h1>
      <p>Jemand hat Sie eingeladen, einen Vertrag zu übernehmen. Sie brauchen die Vertragsnummer und den Code.</p></div>
      <section class="detail-panel" data-invitee></section>`;
    mountInvitee(root.querySelector('[data-invitee]'), { base: '/api/public/transfers', withPerson: true });
  }
  else if (page === 'zugang') mountAccess(root);
  else root.innerHTML = '<div class="page-heading"><h1>Seite nicht gefunden</h1></div><p><a href="/">Zur Startseite</a></p>';
}
