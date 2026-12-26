/** Gemeinsame Darstellung von Angeboten im öffentlichen Auftritt und intern. */
import { frequencyLabels } from '../payment-terms.mjs';
import { escapeHtml } from './claims.mjs';

const families = { Single: 'Single', Couple: 'Paar' };

export const customerInputs = (values = {}) => [['first_name', 'Vorname', 'given-name'], ['last_name', 'Nachname', 'family-name'], ['street', 'Straße', 'off'],
  ['house_number', 'Hausnummer', 'off'], ['city', 'Ort', 'address-level2'], ['email', 'E-Mail', 'email']].map(([key, label, fill]) =>
  `<label>${label} <input name="${key}" value="${escapeHtml(values[key])}" required maxlength="160" autocomplete="${fill}"${key === 'email' ? ' type="email"' : ''}></label>`).join('');

export const customerOf = (form) => Object.fromEntries(['first_name', 'last_name', 'street', 'house_number', 'city', 'email']
  .map((key) => [key, form.get(key)]));

/** `terms` enthält Beitrag, Beginn und Tarifangaben eines Angebots. */
export function offerText(terms) {
  return [`${terms.premium} ${terms.currency} / Jahr`, `Zahlweise ${frequencyLabels[terms.payment_frequency] || terms.payment_frequency}`,
    `Beginn ${terms.effective_at}`, terms.effective_until && `Ende ${terms.effective_until}`, `PLZ ${terms.postal_code}`,
    `Alter ${terms.age}`, families[terms.family] || terms.family, `Kinder ${terms.children}`, `Tarif ${terms.version}`]
    .filter(Boolean).join(' · ');
}

export const internalTerms = (offer) => ({ ...offer.inputs, ...offer.quote, payment_frequency: offer.payment_frequency,
  effective_at: offer.effective_at, effective_until: offer.effective_until });

export const riskInputs = (form) => ({ postal_code: form.get('postal_code'), birth_date: form.get('birth_date'),
  family: form.get('family'), children: Number(form.get('children')) });

export { escapeHtml };
