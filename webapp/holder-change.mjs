/** Wechsel des Versicherungsnehmers, nur im internen Bereich. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const personFields = { first_name: 'Vorname', last_name: 'Nachname', street: 'Straße', house_number: 'Hausnummer',
  postal_code: 'Postleitzahl', city: 'Ort', email: 'E-Mail' };

/** Auswahl eines bestehenden Kunden oder Erfassung einer neuen Person samt Tarifmerkmalen. */
export function personInputs(customers) {
  return `
      <label>Neuer Versicherungsnehmer <select name="customer_id"><option value="">Neue Person erfassen</option>
        ${customers.map((c) =>
    `<option value="${escapeHtml(c.id)}">${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)}, ${escapeHtml(c.city)}</option>`).join('')}</select></label>
      <label>Geburtsdatum (falls noch nicht bekannt) <input name="birth_date" type="date"></label>
      <fieldset data-person><legend>Nur für eine neue Person</legend>
        ${Object.entries(personFields).map(([name, label]) => `<label>${label} <input name="${name}" maxlength="160"></label>`).join('')}
        <label><input name="create_new" type="checkbox"> Ähnliche Kunden geprüft, trotzdem neu anlegen</label></fieldset>
      <label>Familienstand <select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
      <label>Kinderzahl <input name="children" type="number" min="0" max="10" value="0" required></label>`;
}

export function personBody(form) {
  const body = { family: form.get('family'), children: Number(form.get('children')), birth_date: form.get('birth_date') || null };
  if (form.get('customer_id')) return { ...body, customer_id: form.get('customer_id') };
  return { ...body, customer: Object.fromEntries(Object.keys(personFields).map((name) => [name, form.get(name)])),
    create_new: form.get('create_new') === 'on' };
}

export function holderForms({ holders, requests }, customers) {
  const current = holders[holders.length - 1];
  const rejected = requests.filter((r) => r.outcome === 'rejected');
  return `
    <p>Versicherungsnehmer im Zeitverlauf:</p>
    <ul>${holders.map((h) => `<li>${escapeHtml(h.name)} · ab ${escapeHtml(h.from)}${h.to ? ` bis ${escapeHtml(h.to)} (ausschließlich)` : ''}</li>`).join('')}</ul>
    ${rejected.length ? `<p>Abgelehnte Wechsel:</p><ul>${rejected.map((r) =>
    `<li>${escapeHtml(r.effective_at)} · ${escapeHtml(r.decision_reason)}</li>`).join('')}</ul>` : ''}
    <form class="application-form" data-holder>
      <p>Der Beitrag wird mit den Merkmalen des neuen Kunden berechnet. Offene Beträge bleiben beim bisherigen Kunden.</p>
      ${personInputs(customers.filter((c) => c.id !== current.customer_id && !c.date_of_death))}
      <label>Wirksam ab <input name="effective_at" type="date" required></label>
      <label>Begründung <input name="reason" required maxlength="200"></label>
      <button class="primary-button">Wechsel prüfen und erfassen</button></form>`;
}

export function submitHolder(request, policyId, form) {
  return request('/api/policies/' + policyId + '/holder',
    { ...personBody(form), effective_at: form.get('effective_at'), reason: form.get('reason') });
}
