/** Weitere Beteiligte zu einem Schaden nennen. Freiwillig, ob jemand mithaftet, prüft der Versicherer. */
import { escapeHtml } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const options = (known) => `<option value="">Bitte wählen</option>${Object.entries(known).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('')}`;
const field = (label, name, required = false) => `<label>${label} <input name="${name}" maxlength="200"${required ? ' required' : ''}></label>`;

export function partySection(claim) {
  const data = claim.third_parties;
  if (!data) return '';
  const known = data.parties.map((party) => `<li><strong>${escapeHtml(party.name)}</strong>, ${escapeHtml(`${party.kind_label}, gemeldet am ${dayOf(party.recorded_at)}`)}<br><span class="claim-text">${escapeHtml(party.facts)}</span></li>`);
  return `${known.length ? `<h4>Weitere Beteiligte</h4><ul>${known.join('')}</ul>` : ''}<details><summary>Weiteren Beteiligten nennen (freiwillig)</summary>
    <p>War noch jemand am Schaden beteiligt? Dann prüfen wir, ob diese Person oder ihr Versicherer einen Teil bezahlen muss. Dafür kann sie ein Schreiben von uns erhalten. Ihr eigener Anspruch wird dadurch nicht kleiner.</p>
    <p>Wer mit Ihnen zusammenlebt oder mitversichert ist, muss uns nichts zahlen. Bitte nennen Sie nur, was Sie selbst gesehen haben, und keine Angaben zur Gesundheit.</p>
    <form data-element="portal.claim.party_form" class="application-form" data-claim="parties">
      <label>Wer war beteiligt? <select name="kind" required>${options(data.kinds)}</select></label>${field('Name', 'name', true)}
      <label>Beziehung zu Ihnen <select name="relation" required>${options(data.relations)}</select></label>
      ${field('Straße und Hausnummer (optional)', 'street')}${field('Postleitzahl (optional)', 'postal_code')}${field('Ort (optional)', 'city')}
      <label>Was hat die Person oder Firma getan? <textarea name="facts" rows="3" maxlength="1000" required></textarea></label>
      <button class="primary-button">Beteiligten speichern</button></form></details>`;
}

const ADDRESS = ['street', 'postal_code', 'city'];
export const partyBody = (form) => Object.fromEntries(['kind', 'name', 'relation', 'facts', ...ADDRESS].map((name) => {
  const value = (form.get(name) ?? '').trim();
  return [name, ADDRESS.includes(name) ? value || null : value];
}));
