/** Hergang, Verantwortung und Forderung bestätigen. Freiwillig, danach prüft eine feste Regel kleine Sachschäden. */
import { escapeHtml } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const options = (known, selected) => `<option value="">Bitte wählen</option>${Object.entries(known).map(([code, label]) =>
  `<option value="${escapeHtml(code)}"${code === selected ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('')}`;

const usable = (claim) => (claim.attachments ?? []).filter((file) => file.sender === 'customer' && file.state !== 'blocked');

/** Zuletzt gespeicherte Angaben, auch nach der Entscheidung noch sichtbar. */
function savedText({ current, outdated, available }, files) {
  if (!current) return '';
  const names = Object.fromEntries(files.map((file) => [file.id, file.file_name]));
  return `<p>Angaben vom ${escapeHtml(dayOf(current.recorded_at))}:</p><ul>${current.items.map((item) => `<li>${escapeHtml(
    `Nr. ${item.position}: ${item.amount} ${item.currency}, Rechnung ${item.invoice_number} von ${item.issuer}${names[item.attachment_id] ? `, Beleg ${names[item.attachment_id]}` : ''}`)}</li>`).join('')}</ul>
    ${outdated && available ? '<div class="notice">Danach sind neue Angaben zum Schaden hinzugekommen. Bitte bestätigen Sie Ihre Forderung noch einmal.</div>' : ''}`;
}

function itemFields(item, files, known, assessments) {
  const saved = known?.items.find((entry) => entry.position === item.position);
  return `<fieldset data-item><legend>Nr. ${Number(item.position)}, ${escapeHtml(item.damage_label)}: ${escapeHtml(item.description)}</legend>
    <input type="hidden" name="position" value="${Number(item.position)}"><input type="hidden" name="assessment_id" value="${Number(assessments[item.position])}">
    <label>Geforderter Betrag in EUR <input name="amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?" value="${escapeHtml(saved?.amount)}" required></label>
    <label>Rechnungsnummer <input name="invoice_number" maxlength="200" value="${escapeHtml(saved?.invoice_number)}" required></label>
    <label>Aussteller der Rechnung <input name="issuer" maxlength="200" value="${escapeHtml(saved?.issuer)}" required></label>
    <label>Beleg <select name="attachment_id" required><option value="">Bitte wählen</option>${files.map((file) =>
    `<option value="${escapeHtml(file.id)}"${file.id === saved?.attachment_id ? ' selected' : ''}>${escapeHtml(file.file_name)}</option>`).join('')}</select></label></fieldset>`;
}

export function demandSection(claim) {
  const { demand } = claim;
  if (!demand || !(demand.available || demand.current)) return '';
  const files = usable(claim), { current } = demand, saved = savedText(demand, files);
  if (!demand.available) return `<section><h4>Ihre Forderung</h4>${saved}</section>`;
  const notice = `<div data-element="portal.claim.demand_notice">${demand.notice.lines.map((line) => `<p>${escapeHtml(line)}</p>`).join('')}</div>`;
  const names = [...new Set(claim.items.map((item) => item.claimant).filter(Boolean))];
  const form = files.length ? `<form data-element="portal.claim.demand_form" class="application-form" data-claim="demand">
    <input type="hidden" name="notice_version" value="${escapeHtml(demand.notice.version)}">
    ${claim.items.map((item) => itemFields(item, files, current, demand.assessments)).join('')}
    <label>Wer soll das Geld erhalten? <select name="recipient" required>${options({ claimant: 'Die geschädigte Person', customer: 'Ich, denn ich habe den Schaden schon bezahlt' }, current?.recipient)}</select></label>
    <label>Name der geschädigten Person <input name="recipient_name" maxlength="200" value="${escapeHtml(current?.recipient_name ?? (names.length === 1 ? names[0] : ''))}"></label>
    <label>Sind Sie für den Schaden verantwortlich? <select name="liability" required>${options(demand.liability, current?.liability)}</select></label>
    <label>War ein Kind beteiligt? <select name="child" required>${options(demand.child, current?.child)}</select></label>
    <label class="check"><input type="checkbox" name="course_confirmed" required> Meine Angaben zum Hergang und meine Antworten sind richtig und vollständig</label>
    <button class="primary-button">Forderung bestätigen</button></form>`
    : '<p>Laden Sie zuerst unten die Rechnung als Datei hoch. Danach können Sie hier Ihre Forderung bestätigen.</p>';
  return `${current ? `<h4>Ihre Forderung</h4>${saved}` : ''}<details${current && !demand.outdated ? '' : ' open'}><summary>${current ? 'Angaben zur Forderung ändern' : 'Forderung bestätigen'} (freiwillig)</summary>${notice}${form}</details>`;
}

export function demandBody(form) {
  const all = (name) => form.getAll(name).map((value) => value.trim());
  const [assessments, amounts, numbers, issuers, files] = ['assessment_id', 'amount', 'invoice_number', 'issuer', 'attachment_id'].map(all);
  const recipient = form.get('recipient');
  return { items: all('position').map((position, index) => ({ position: Number(position), assessment_id: Number(assessments[index]), amount: amounts[index].replace(',', '.'),
    invoice_number: numbers[index], issuer: issuers[index], attachment_id: files[index] })), recipient, ...(recipient === 'claimant' && { recipient_name: (form.get('recipient_name') ?? '').trim() }),
  course_confirmed: form.get('course_confirmed') !== null, liability: form.get('liability'), child: form.get('child'), notice_version: form.get('notice_version') };
}
