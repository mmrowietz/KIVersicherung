/** Antragsstrecke: Angaben, Beitrag, Person, Unterlagen, Ergebnis. Alle Schritte teilen sich die Angaben.
 *  Sie bleiben im Speicher der Seite. Ein gespeichertes Angebot steigt bei der Person ein. */
import { frequencyLabels, frequencySelect } from '../payment-terms.mjs';
import { customerQuestion, isCustomer } from '../shared/application-confirmation.mjs';
import { showDocuments } from '../shared/application-documents.mjs';
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText, today } from '../shared/dates.mjs';
import { customerInputs, customerOf, riskInputs } from '../shared/offers.mjs';
import { progress } from './progress.mjs';

export const STEPS = ['Angaben', 'Beitrag', 'Person', 'Unterlagen', 'Ergebnis'];
const [RISK, PREMIUM, PERSON, DOCUMENTS, RESULT] = STEPS.keys();
const OFFERS = '/api/public/offers', APPLICATIONS = '/api/public/applications';
const families = { Single: 'Single', Couple: 'Paar' };

export const offerLink = (reference) => `#/angebot/${reference}`;

export function money(amount, currency) {
  return new Intl.NumberFormat('de-DE', { style: 'currency', currency }).format(Number(amount));
}

const field = (label, input, hint = '') => `<label>${label} ${input}${hint && `<span class="field-hint">${hint}</span>`}</label>`;

export function riskForm(terms = {}) {
  const inputs = terms.inputs ?? {};
  return `<h2>Ihre Angaben</h2><p class="panel-copy">Diese Angaben bestimmen Ihren Beitrag.</p>
    <form class="application-form flow-form" data-element="public.application.risk_form" data-form="risk">
      ${field('Postleitzahl', `<input name="postal_code" pattern="[0-9]{5}" maxlength="5" inputmode="numeric" autocomplete="postal-code" value="${escapeHtml(inputs.postal_code)}" required>`, 'Fünf Ziffern')}
      ${field('Geburtsdatum', `<input name="birth_date" type="date" autocomplete="bday" max="${today()}" value="${escapeHtml(inputs.birth_date)}" required>`)}
      ${field('Familienstand', `<select name="family">${Object.entries(families).map(([value, label]) => `<option value="${value}"${inputs.family === value ? ' selected' : ''}>${label}</option>`).join('')}</select>`)}
      ${field('Anzahl der Kinder', `<input name="children" type="number" min="0" max="10" step="1" inputmode="numeric" value="${escapeHtml(inputs.children ?? 0)}" required>`)}
      ${field('Versicherungsbeginn', `<input name="effective_at" type="date" min="${today()}" value="${escapeHtml(terms.effective_at)}" required>`, 'Maßgeblich ist das Alter an diesem Tag.')}
      ${frequencySelect(terms.payment_frequency)}
      <div class="flow-actions"><button class="primary-button">Beitrag berechnen</button></div></form>`;
}

const facts = (rows) => `<dl class="flow-facts">${rows.map(([label, value]) => `<div><dt>${label}</dt><dd>${escapeHtml(value)}</dd></div>`).join('')}</dl>`;

/** Angaben, zu denen der Beitrag gehört. Ein öffentliches Angebot nennt das Alter statt des Geburtsdatums. */
export function termFacts(terms) {
  const inputs = terms.inputs ?? terms;
  return facts([['Beginn', dayText(terms.effective_at)], ['Zahlweise', frequencyLabels[terms.payment_frequency] ?? terms.payment_frequency],
    ['Postleitzahl', inputs.postal_code], inputs.birth_date ? ['Geburtsdatum', dayText(inputs.birth_date)] : ['Alter', `${inputs.age} Jahre`],
    ['Haushalt', `${families[inputs.family] ?? inputs.family}, ${Number(inputs.children) === 1 ? '1 Kind' : `${inputs.children || 'keine'} Kinder`}`]]);
}

const premiumText = (quote) => `<p class="premium" data-element="public.application.premium"><strong>${escapeHtml(money(quote.premium, quote.currency))}</strong> im Jahr</p>`;

export function savedOffer(offer) {
  return `<p>Ihr Angebot ist gespeichert und gilt bis einschließlich ${escapeHtml(dayText(offer.valid_until))}.</p>
    <p><a data-element="public.offer.link" href="${escapeHtml(offerLink(offer.reference))}">Link zu Ihrem Angebot</a>. Bewahren Sie ihn auf. Wer ihn kennt, kann das Angebot sehen und annehmen.</p>`;
}

export function premiumStep({ quote, terms, offer, offers }) {
  return `<h2>Ihr Beitrag</h2>${premiumText(quote)}${termFacts(terms)}
    <div class="flow-actions"><button type="button" class="primary-button" data-element="public.application.continue" data-go="${PERSON}">Weiter zum Antrag</button>
      ${offers && !offer ? '<button type="button" class="secondary-button" data-element="public.offer.save" data-save>Als Angebot speichern</button>' : ''}
      <button type="button" class="secondary-button" data-element="public.application.edit_risk" data-go="${RISK}">Angaben ändern</button></div>
    <div data-offer>${offer ? savedOffer(offer) : offers ? `<p class="scope-note">Ein Angebot gilt ${Number(offers) === 1 ? '1 Tag' : `${Number(offers)} Tage`}, längstens bis zum Versicherungsbeginn.</p>` : ''}</div>`;
}

export function personStep({ terms, customer = {}, fromLink }) {
  return `<h2>Ihre Person</h2><p class="panel-copy">Für den Antrag fehlen noch Ihr Name und Ihre Anschrift. Die Postleitzahl ${escapeHtml((terms.inputs ?? terms).postal_code)} übernehmen wir aus Ihren Angaben.</p>
    <form class="application-form flow-form" data-element="public.application.person_form" data-form="person">${customerInputs(customer)}${customerQuestion(customer.existing)}
      <div class="flow-actions"><button class="primary-button">Weiter zu den Unterlagen</button>
        ${fromLink ? '' : `<button type="button" class="secondary-button" data-element="public.application.back_to_premium" data-go="${PREMIUM}">Zurück</button>`}</div></form>`;
}

export function resultStep(answer) {
  return `<h2>Ihr Antrag ist eingegangen</h2>${facts([['Antragsnummer', answer.reference]])}<p>${escapeHtml(answer.message)}</p>
    <p>Bitte notieren Sie die Antragsnummer. Sie brauchen sie für Rückfragen, die Bestätigung und den Widerruf.</p>`;
}

/** `offer` ist ein offenes Angebot, das über seinen Link geöffnet wurde. `offers` ist die Gültigkeit neuer Angebote in Tagen. */
export function mountApplication(root, { product, version, offer = null, offers = null }) {
  const fromLink = Boolean(offer);
  const state = { terms: offer ?? {}, quote: offer, offer, offers, customer: {}, fromLink };
  root.innerHTML = '<div data-progress></div><section class="detail-panel flow-panel"><div data-step></div><p class="flow-error" role="alert"></p></section>';
  const place = root.querySelector('[data-step]'), error = root.querySelector('[role="alert"]');
  const terms = () => ({ product, version, ...state.terms });
  const views = { [RISK]: () => riskForm(state.terms), [PREMIUM]: () => premiumStep(state), [PERSON]: () => personStep(state) };

  function show(step, { focus = true, html } = {}) {
    root.querySelector('[data-progress]').innerHTML = progress(STEPS, step);
    if (html !== undefined || views[step]) place.innerHTML = html ?? views[step]();
    error.textContent = '';
    const heading = place.querySelector('h2');
    heading?.setAttribute('tabindex', '-1');
    if (focus) { heading?.focus(); root.scrollIntoView({ block: 'start' }); }
  }

  const actions = {
    async risk(form) {
      const next = { inputs: riskInputs(form), effective_at: form.get('effective_at'), payment_frequency: form.get('payment_frequency') };
      const quote = await request('/api/public/products/quote', { product, version, inputs: next.inputs, effective_at: next.effective_at });
      if (!place.isConnected) return;
      Object.assign(state, { terms: next, quote, offer: null }); // Ein vorher gespeichertes Angebot gilt nur für seine Angaben.
      show(PREMIUM);
    },
    async person(form) {
      state.customer = { ...customerOf(form), existing: form.get('existing_customer') };
      const base = state.offer ? `${OFFERS}/${state.offer.reference}` : APPLICATIONS;
      const documents = document.createElement('div');
      await showDocuments(documents, `${base}/information`, state.offer ? {} : terms(), {
        submit: async (consents) => {
          const answer = await request(state.offer ? `${base}/application` : base, state.offer
            ? { customer: customerOf(form), existing_customer: isCustomer(form), consents }
            : { ...terms(), customer: { ...customerOf(form), postal_code: state.terms.inputs.postal_code }, existing_customer: isCustomer(form), consents });
          if (place.isConnected) show(RESULT, { html: resultStep(answer) });
        },
        onBack: () => show(PERSON),
        onError: (failure) => { error.textContent = failure.message; } });
      if (!place.isConnected) return;
      show(DOCUMENTS, { html: '', focus: false });
      place.replaceChildren(documents);
      const heading = documents.querySelector('h2');
      heading.setAttribute('tabindex', '-1');
      heading.focus();
      root.scrollIntoView({ block: 'start' });
    },
  };

  async function run(button, action) {
    error.textContent = '';
    button.disabled = true;
    try { await action(); } catch (failure) { error.textContent = failure.message; }
    button.disabled = false;
  }

  place.addEventListener('submit', (event) => {
    const action = actions[event.target.dataset.form];
    if (!action) return; // Die Unterlagen behandeln ihr Formular selbst.
    event.preventDefault();
    run(event.target.querySelector('button'), () => action(new FormData(event.target)));
  });
  place.addEventListener('click', (event) => {
    const go = event.target.closest('[data-go]'), save = event.target.closest('[data-save]');
    if (go) {
      const form = place.querySelector('[data-form="person"]'); // Zurück behält, was schon eingegeben ist.
      if (form) { const data = new FormData(form); state.customer = { ...customerOf(data), existing: data.get('existing_customer') }; }
      show(Number(go.dataset.go));
    }
    if (save) run(save, async () => {
      state.offer = await request(OFFERS, terms());
      if (!place.isConnected) return;
      show(PREMIUM, { focus: false });
      const link = place.querySelector('[data-offer] a');
      link.focus();
    });
  });
  show(offer ? PERSON : RISK, { focus: false });
}
