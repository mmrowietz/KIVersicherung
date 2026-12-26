/** Startseite und Einstieg in die Antragsstrecke: neuer Antrag oder Bestätigung mit Code. */
import { mountConfirmation } from '../shared/application-confirmation.mjs';
import { escapeHtml } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { productPath } from '../shared/product-navigation.mjs';
import { progress } from './progress.mjs';

/** Produkte mit einem öffentlichen Antragsformular */
export const WITH_FORM = ['phv-demo'];

/** Je Produkt die neueste Version, die heute im Neugeschäft ist. */
export function openProducts(lines, day = today()) {
  return lines.flatMap((line) => line.products.filter((product) => WITH_FORM.includes(product.id)).flatMap((product) => {
    const [version] = product.versions.filter((item) => item.new_business && item.valid_from <= day && (!item.valid_until || item.valid_until >= day))
      .sort((a, b) => b.valid_from.localeCompare(a.valid_from) || b.version.localeCompare(a.version, 'de', { numeric: true }));
    return version ? [{ name: product.name, href: productPath([line.id, product.id, version.version], true) }] : [];
  }));
}

const art = (paths) => `<svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;

/** `products` ist auf der Startseite leer. Dort führt die erste Karte zur Produktwahl der Strecke. */
export function choices(products = [], place = 'home') {
  const start = products.length ? products.map((product) => `<a class="primary-button" data-element="public.application.start" href="${escapeHtml(product.href)}">${
    products.length > 1 ? escapeHtml(product.name) : 'Beitrag berechnen'}</a>`).join('')
    : place === 'home' ? '<a class="primary-button" data-element="public.home.new_application" href="#/antrag">Neuen Antrag stellen</a>'
      : '<p>Zurzeit ist kein Neuantrag möglich.</p>';
  return `<div class="choice-grid">
    <section class="choice">${art('<path d="M6 3h8l5 5v13H6zM14 3v6h5M12.5 12v6M9.5 15h6"/>')}<h2>Neuen Antrag stellen</h2>
      <p>Berechnen Sie Ihren Beitrag. Danach speichern Sie ein Angebot oder stellen gleich den Antrag. Ihre Angaben geben Sie nur einmal ein.</p>
      <div class="choice-action">${start}</div></section>
    <section class="choice">${art('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>')}<h2>Antrag bestätigen</h2>
      <p>Haben Sie einen Code per Post erhalten? Halten Sie den Code und Ihre Antragsnummer bereit.</p>
      <div class="choice-action"><a class="secondary-button" data-element="${place === 'home' ? 'public.home.confirm' : 'public.application.confirm'}" href="#/nachweis">Antrag bestätigen</a></div></section></div>`;
}

export function homePage() {
  return `<section class="hero"><div><p class="banner-label">KI Versicherung</p><h1>Versicherung für Ihren Alltag</h1>
      <p>Berechnen Sie Ihren Beitrag und stellen Sie Ihren Antrag online. Regeln prüfen ihn sofort.</p>
      <a class="hero-button" data-element="public.home.products" href="#/produkte">Produkte ansehen</a></div>
      <svg class="hero-art" viewBox="0 0 240 200" aria-hidden="true"><path class="hero-shield" d="M120 14 196 42v54c0 44-32 74-76 92-44-18-76-48-76-92V42z"/>
        <path class="hero-house" d="M82 104 120 70l38 34v42H82z"/><path class="hero-door" d="M110 146v-24h20v24"/></svg></section>
    <h2 class="section-heading">Was möchten Sie tun?</h2>${choices()}
    <h2 class="section-heading">So läuft Ihr Antrag</h2>
    <ol class="flow-steps"><li><strong>Angaben</strong><span>Postleitzahl, Geburtsdatum, Haushalt und Beginn</span></li>
      <li><strong>Beitrag</strong><span>Beitrag sehen, Angebot speichern oder weitergehen</span></li>
      <li><strong>Unterlagen</strong><span>Alle Unterlagen lesen, bevor Sie absenden</span></li>
      <li><strong>Ergebnis</strong><span>Sie erhalten es per Post</span></li></ol>`;
}

export function entryPage(products) {
  return `<div class="page-heading"><h1>Antrag</h1><p>Wählen Sie, wie Sie beginnen möchten.</p></div>${choices(products, 'entry')}`;
}

export const missingCode = `<details class="help"><summary data-element="public.confirmation.help">Sie haben keinen Code?</summary>
  <p>Nicht jeder Antrag braucht eine Bestätigung. Ist eine nötig, schreiben wir Ihnen per Post und nennen darin die Frist.</p>
  <ul><li>Soll Ihr Vertrag später beginnen als beantragt, endet der Antrag ohne Ihre Bestätigung. Es besteht dann kein Versicherungsschutz.</li>
    <li>Ging es um die Frage, ob Sie schon Kunde sind, entscheiden wir nach Ablauf der Frist ohne Ihre Bestätigung. Das Ergebnis senden wir Ihnen per Post.</li>
    <li>Mit Kundenkonto brauchen Sie keinen Code. Ordnen Sie den Antrag im <a href="/kundenportal#/profile">Kundenportal</a> unter „Meine Daten“ zu.</li></ul></details>`;

const STEPS = ['Antragsnummer und Code', 'Beginn und Beitrag', 'Ergebnis'];

export function renderConfirmation(root) {
  root.innerHTML = `<a class="back-link" data-element="public.confirmation.back" href="#/antrag">← Zur Auswahl</a><div class="page-heading"><h1>Antrag bestätigen</h1>
    <p>Geben Sie Ihre Antragsnummer und den Code aus unserem Schreiben ein.</p></div>
    <div data-progress>${progress(STEPS, 0)}</div><section class="detail-panel" id="confirmation"></section>${missingCode}`;
  mountConfirmation(root.querySelector('#confirmation'), { base: '/api/public/applications', withCode: true,
    onStep: (step) => { root.querySelector('[data-progress]').innerHTML = progress(STEPS, step); } });
}
