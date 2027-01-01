/** Online gemeldete Todesfälle: Angaben und Urkunde prüfen, den Todesfall erfassen oder die Meldung abschließen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/death-reports';
const CONTACT = { first_name: 'Vorname', last_name: 'Nachname', street: 'Straße', house_number: 'Hausnummer', postal_code: 'Postleitzahl', city: 'Ort' };

const address = (person) => `${person.first_name} ${person.last_name}, ${person.street} ${person.house_number}, ${person.postal_code} ${person.city}`;

function confirmForm(item) {
  return `<form class="application-form" data-confirm="${escapeHtml(item.customer.customer_id)}">
    <p>Laufende Verträge enden mit Ablauf des Todestags. Soll jemand einen Vertrag fortführen, erfassen Sie den Todesfall in der Kundenverwaltung.</p>
    <label>Todestag <input name="date_of_death" type="date" value="${escapeHtml(item.date_of_death)}" required></label>
    <label>Angabe zur Meldung <input name="evidence" value="${item.file ? 'Online-Meldung, Sterbeurkunde geprüft' : ''}" placeholder="Welcher Nachweis liegt vor?" required maxlength="200"></label>
    <fieldset><legend>Ansprechpartner</legend>${Object.entries(CONTACT).map(([name, label]) =>
    `<label>${label} <input name="contact_${name}" value="${escapeHtml(item.contact[name])}" required maxlength="160"></label>`).join('')}</fieldset>
    <button class="primary-button">Todesfall erfassen</button></form>`;
}

export function reportCard(item) {
  const file = item.file ? `<p><a href="${BASE}/${encodeURIComponent(item.id)}/certificate">Sterbeurkunde öffnen (${escapeHtml(item.file.file_name)})</a></p>`
    : '<p>Keine Sterbeurkunde hochgeladen.</p>';
  const match = item.customer ? `<p>Passender Kunde: ${escapeHtml(address(item.customer))}, geboren am ${escapeHtml(item.customer.birth_date || 'unbekannt')}${
    item.protected ? ' · Mahnungen ruhen' : ''}</p>` : '<p>Zu den Angaben passt kein Vertrag. Bitte in der Kundenverwaltung suchen.</p>';
  const head = `<h3>${escapeHtml(item.last_name)} · Vertrag ${escapeHtml(item.contract_number)}</h3>
    <p>Gemeldet am ${escapeHtml(dayOf(item.recorded_at))} · geboren am ${escapeHtml(item.birth_date)} · Todestag ${escapeHtml(item.date_of_death)}</p>
    <p>Meldende Person (${escapeHtml(item.relation)}): ${escapeHtml(address(item.contact))}</p>${match}${file}`;
  if (item.result) return `<article class="application-card">${head}<p>${escapeHtml(item.result.label)} am ${escapeHtml(dayOf(item.result.recorded_at))}: ${
    escapeHtml(item.result.reason)}</p></article>`;
  return `<article class="application-card">${head}${item.customer ? confirmForm(item) : ''}
    <form class="application-form" data-dismiss="${escapeHtml(item.id)}"><label>Begründung <input name="reason" required maxlength="200"></label>
      <button class="primary-button">Ohne Folgen abschließen</button></form></article>`;
}

export function reportList({ open, done, total }) {
  const hidden = total - open.length;
  return `<section class="detail-panel"><h2>Offen</h2>${open.map(reportCard).join('') || '<p>Keine Meldung wartet auf eine Prüfung.</p>'}${
    hidden > 0 ? `<p>${hidden} weitere Meldungen werden nicht angezeigt.</p>` : ''}</section>
    ${done.length ? `<section class="detail-panel"><h2>Zuletzt erledigt</h2>${done.map(reportCard).join('')}</section>` : ''}`;
}

export async function mountDeathReports(root) {
  root.innerHTML = `<div class="page-heading"><h1>Sterbemeldungen</h1>
    <p>Online gemeldete Todesfälle. Vergleichen Sie Urkunde und Kundendaten. Bis zur Entscheidung ruhen nur Mahnungen und Lastschriften.</p></div>
    <p role="status" aria-live="polite"></p><div data-list></div>`;
  const status = root.querySelector('[role="status"]'), list = root.querySelector('[data-list]');
  const load = async () => { list.innerHTML = reportList(await request(BASE)); };
  list.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, button = form.querySelector('button'), data = new FormData(form);
    button.disabled = true;
    try {
      if (form.dataset.dismiss) await request(`${BASE}/${encodeURIComponent(form.dataset.dismiss)}/dismiss`, { reason: data.get('reason') });
      else await request(`/api/internal/customers/${encodeURIComponent(form.dataset.confirm)}/death`, { date_of_death: data.get('date_of_death'),
        evidence: data.get('evidence'), contact: Object.fromEntries(Object.keys(CONTACT).map((name) => [name, data.get('contact_' + name)])) });
      await load();
      status.textContent = form.dataset.dismiss ? 'Meldung abgeschlossen.' : 'Todesfall erfasst.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
