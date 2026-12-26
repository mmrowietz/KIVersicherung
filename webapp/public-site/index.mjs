import { frequencySelect } from '../payment-terms.mjs';
import { mountDemoTariff } from '../demo-tariff.mjs';
import { mountSaveOffer, renderOffer } from './offers.mjs';
import { customerQuestion, isCustomer, mountConfirmation } from '../shared/application-confirmation.mjs';
import { showDocuments } from '../shared/application-documents.mjs';
import { request } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { mountAccess } from '../shared/portal-access.mjs';
import { renderWithdrawal } from './withdrawal.mjs';
import { loadProductCatalog, escapeText } from '../shared/product-catalog-view.mjs';
import { findProductLevel } from '../shared/product-navigation.mjs';

export async function renderPublic(root, page, selection = []) {
  if (page === 'produkte') {
    const lines = await loadProductCatalog(root, selection, false);
    const tariff = root.querySelector('#tariff');
    if (lines && tariff) {
      const [, product, version] = selection;
      const offers = findProductLevel(lines, selection).version?.offer_valid_days;
      const saving = document.createElement('div');
      mountDemoTariff(tariff, { publicChannel: true, product, version,
        onResult: (inputs) => { if (offers) mountSaveOffer(saving, { product, version, inputs }); } });
      tariff.append(saving);
    }
    return;
  }
  if (page === 'nachweis') {
    root.innerHTML = `<div class="page-heading"><h1>Antrag bestätigen</h1>
      <p>Haben Sie einen Code per Post erhalten? Bestätigen Sie hier Ihren Antrag. Mit Kundenkonto geht das auch im <a href="/kundenportal#/profile">Kundenportal</a>.</p></div>
      <section class="detail-panel" id="confirmation"></section>`;
    mountConfirmation(root.querySelector('#confirmation'), { base: '/api/public/applications', withCode: true });
    return;
  }
  if (page === 'widerruf') { renderWithdrawal(root); return; }
  if (page === 'zugang') { mountAccess(root); return; }
  if (page === 'angebot') return renderOffer(root, selection[0]);
  if (page === 'antrag') {
    if (selection.length !== 3) {
      const lines = await loadProductCatalog(root, [], false);
      if (lines) root.insertAdjacentHTML('afterbegin', '<p>Bitte wählen Sie Sparte, Produkt und Version für Ihren Antrag.</p>');
      return;
    }
    const loading = document.createElement('p');
    loading.textContent = 'Produkt wird geladen …';
    root.replaceChildren(loading);
    let chosen;
    try {
      const response = await fetch('/api/public/product-catalog');
      const data = await response.json();
      if (!loading.isConnected) return;
      if (!response.ok) throw new Error(data.error);
      chosen = findProductLevel(data.lines, selection);
      if (!chosen.found || !chosen.version?.new_business || chosen.product.id !== 'phv-demo')
        throw new Error('Für diese Produktversion ist kein Antragsformular verfügbar.');
    } catch (error) { if (loading.isConnected) root.textContent = error.message; return; }
    root.innerHTML = `<div class="page-heading"><div class="eyebrow">${escapeText(chosen.product.name)} · ${escapeText(chosen.version.version)}</div><h1>Neuen Antrag stellen</h1>
      <p>Regeln prüfen Ihren Antrag sofort. Es entsteht nur ein fiktiver Demovertrag.</p></div>
      <section class="detail-panel"><form class="application-form" id="public-application">
        ${[['first_name','Vorname'],['last_name','Nachname'],['street','Straße'],['house_number','Hausnummer'],
          ['postal_code','Postleitzahl'],['city','Ort'],['email','E-Mail']].map(([key,label]) =>
          `<label>${label}<input name="${key}" required maxlength="160" ${key === 'email' ? 'type="email"' : ''}></label>`).join('')}
        <label>Geburtsdatum<input name="birth_date" type="date" required></label>
        <label>Familienstand<select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
        <label>Kinder<input name="children" type="number" min="0" max="10" value="0" required></label>
        <label>Versicherungsbeginn<input name="effective_at" type="date" min="${today()}" required></label>
        ${frequencySelect()}
        ${customerQuestion()}
        <button class="primary-button">Weiter zu den Unterlagen</button>
      </form><div id="public-documents"></div><p role="status" id="public-result"></p></section>`;
    const form = root.querySelector('form'), result = root.querySelector('#public-result'), place = root.querySelector('#public-documents');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const f = new FormData(form), button = form.querySelector('button');
      const customer = Object.fromEntries(['first_name','last_name','street','house_number','postal_code','city','email'].map(k => [k, f.get(k)]));
      const terms = { product: selection[1], version: selection[2], effective_at: f.get('effective_at'), payment_frequency: f.get('payment_frequency'),
        inputs: { postal_code: customer.postal_code, birth_date: f.get('birth_date'), family: f.get('family'), children: Number(f.get('children')) } };
      button.disabled = true;
      result.textContent = '';
      try {
        await showDocuments(place, '/api/public/applications/information', terms, {
          submit: async (consents) => {
            const data = await request('/api/public/applications', { ...terms, customer, existing_customer: isCustomer(f), consents });
            result.textContent = `Antragsnummer: ${data.reference}. ${data.message}`;
            form.remove();
          },
          onBack: () => { form.hidden = false; result.textContent = ''; },
          onError: (error) => { result.textContent = error.message; } });
        form.hidden = true;
      } catch (error) { result.textContent = error.message; }
      button.disabled = false;
    });
    return;
  }
  if (page === 'start') {
    root.innerHTML = '<section class="intro-banner"><div><div class="banner-label">KI Versicherung</div>' +
      '<h1>Versicherung für Ihren Alltag</h1><p>Entdecken Sie unsere Versicherungsprodukte und berechnen Sie Ihren Beitrag.</p>' +
      '<a class="primary-button" href="#/produkte">Produkte entdecken</a></div></section>';
    return;
  }
  root.innerHTML = '<p>Seite nicht gefunden.</p><a href="/">Zur Startseite</a>';
}
