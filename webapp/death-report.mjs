/** Todesfallmeldung zu einem Kunden, nur im internen Bereich. */
import { personBody, personFields, personInputs } from './holder-change.mjs';
import { dayOf } from './shared/dates.mjs';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const contactFields = Object.entries(personFields).filter(([name]) => name !== 'email');
const outcomes = { ended: 'endet zum', transferred: 'fortgeführt ab', closed: 'war bereits beendet, Mahnungen ruhen' };

function reportText(report) {
  const { contact } = report;
  return `<li>Todestag ${escapeHtml(report.date_of_death)} · ${escapeHtml(report.evidence)} · erfasst von ${escapeHtml(report.recorded_by)} am ${escapeHtml(dayOf(report.recorded_at))}
    <br>Ansprechpartner: ${escapeHtml(contact.first_name)} ${escapeHtml(contact.last_name)}, ${escapeHtml(contact.street)} ${escapeHtml(contact.house_number)}, ${escapeHtml(contact.postal_code)} ${escapeHtml(contact.city)}
    ${report.contracts.map((c) => `<br>Police ${escapeHtml(c.policy_id)}: ${outcomes[c.outcome] || escapeHtml(c.outcome)}${c.outcome === 'closed' ? '' : ' ' + escapeHtml(c.effective_at)}`).join('')}
    ${report.retraction ? `<br>Zurückgenommen am ${escapeHtml(dayOf(report.retraction.recorded_at))}: ${escapeHtml(report.retraction.reason)}` : ''}</li>`;
}

export function deathForms({ reports, running }, customers, today) {
  const history = reports.length ? `<ul>${reports.map(reportText).join('')}</ul>` : '';
  if (reports.some((r) => !r.retraction)) {
    return `${history}<form class="application-form" data-death-retract>
      <p>Die Rücknahme stellt Verträge, Beiträge und Zugang wieder her. Eine Fortführung wird aufgehoben.</p>
      <label>Begründung <input name="reason" required maxlength="200"></label>
      <button class="primary-button">Meldung zurücknehmen</button></form>`;
  }
  return `${history}<form class="application-form" data-death>
      <p>Laufende Verträge enden mit Ablauf des Todestags. Mahnungen ruhen, der Portalzugang wird gesperrt.</p>
      <label>Todestag <input name="date_of_death" type="date" max="${escapeHtml(today)}" required></label>
      <label>Angabe zur Meldung <input name="evidence" required maxlength="200" placeholder="z. B. Sterbeurkunde vorgelegt"></label>
      <fieldset><legend>Ansprechpartner</legend>
        ${contactFields.map(([name, label]) => `<label>${label} <input name="contact_${name}" maxlength="160" required></label>`).join('')}</fieldset>
      ${running.length ? `<label>Fortführung <select name="continuation"><option value="">Alle Verträge enden</option>
        ${running.map((id) => `<option value="${escapeHtml(id)}">Police ${escapeHtml(id)} ab heute mit anderer Person</option>`).join('')}</select></label>
      <fieldset data-continuation hidden disabled><legend>Person, die den Vertrag fortführt</legend>${personInputs(customers)}</fieldset>` : ''}
      <button class="primary-button">Todesfall erfassen</button></form>`;
}

export function deathBody(form) {
  const body = { date_of_death: form.get('date_of_death'), evidence: form.get('evidence'),
    contact: Object.fromEntries(contactFields.map(([name]) => [name, form.get('contact_' + name)])) };
  if (form.get('continuation')) body.continuation = { policy_id: form.get('continuation'), ...personBody(form) };
  return body;
}
