/** Zahlungsstand eines Vertrags und interne Erfassung von Buchungen. */
import { refundText } from './shared/withdrawal.mjs';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const invoiceLabels = { premium: 'Rechnung', adjustment: 'Nachbelastung', credit: 'Gutschrift', goodwill: 'Verzicht' };
const statusLabels = { open: 'offen', partial: 'teilweise bezahlt', overdue: 'überfällig', settled: 'ausgeglichen', credit: 'Guthaben' };
const paymentLabels = { receipt: 'Zahlungseingang', payout: 'Auszahlung', chargeback: 'Rücklastschrift', correction: 'Korrektur' };

const isZero = (amount) => Number(amount) === 0;
const positive = (amount) => amount.replace(/^-/, '');

function dueLine(invoice, name, amount, currency) {
  const rest = isZero(invoice.open) || invoice.status === 'open' ? '' : ` ${positive(invoice.open)} ${currency}`;
  const label = { partial: 'teilweise bezahlt, offen', overdue: 'überfällig, offen', credit: 'davon noch Guthaben' }[invoice.status]
    || statusLabels[invoice.status] || invoice.status;
  return `${name} · ${amount} ${currency} · fällig ${invoice.due_date} · ${label}${rest}`;
}

/** Frühere Rechnungen weisen keine Steuer aus. */
export function taxText(invoice) {
  return invoice.tax_rate ? `enthält ${invoice.tax_amount} ${invoice.currency} Versicherungsteuer (${invoice.tax_rate} %)` : '';
}

function invoiceLines(invoice) {
  const name = `${invoice.number} · ${invoiceLabels[invoice.kind] || invoice.kind}`;
  return [dueLine(invoice, name, invoice.amount, invoice.currency), ...(taxText(invoice) ? ['  ' + taxText(invoice)] : []), ...(invoice.installments || []).map((part) =>
    '  ' + dueLine(part, `${part.position}. Rate`, part.amount, invoice.currency))];
}

function paymentLine(payment, account) {
  const invoice = account.invoices.find((i) => i.id === payment.invoice_id);
  const reclaim = payment.kind === 'payout' && Number(payment.open) > 0
    ? `zurückzufordern ${payment.open} ${payment.currency}` : '';
  return [payment.effective_at, paymentLabels[payment.kind] || payment.kind, `${payment.amount} ${payment.currency}`,
    invoice && `für ${invoice.number}`, payment.reversed && 'zurückgebucht', reclaim, payment.reference, payment.reason]
    .filter(Boolean).join(' · ');
}

/** Zahlung, die eine Kündigung wegen Zahlungsverzugs unwirksam macht. */
export function cureLines(cure) {
  if (!cure) return [];
  const amount = `${cure.amount} ${cure.currency}`;
  if (cure.status === 'reinstated') return ['', `Kündigung wegen Zahlungsverzugs: durch Zahlung von ${amount} unwirksam. Der Vertrag besteht fort.`];
  if (cure.status === 'blocked') return ['', `Kündigung wegen Zahlungsverzugs: ${amount} sind rechtzeitig gezahlt. Die Fortführung wird geprüft.${cure.reason ? ' ' + cure.reason : ''}`];
  if (cure.status === 'expired') return ['', `Kündigung wegen Zahlungsverzugs: Die Zahlungsfrist endete am ${cure.deadline}.`];
  return ['', `Kündigung wegen Zahlungsverzugs: Bei Zahlung von ${amount} ${cure.deadline ? `bis ${cure.deadline}` : 'innerhalb eines Monats nach Zugang des Schreibens'} wird sie unwirksam. Bisher gezahlt: ${cure.paid} ${cure.currency}.`];
}

const caseLabels = { running: 'läuft', completed: 'letzte Frist abgelaufen', ended: 'beendet' };

function dunningLines(dunning) {
  if (!dunning) return [];
  const cases = dunning.cases.flatMap((item) => item.notices.map((notice, index) =>
    `${notice.effective_at} · ${notice.stage}. Mahnung · ${notice.amount} ${notice.currency} · zahlbar bis ${notice.deadline}`
    + (index === item.notices.length - 1 ? ` · ${item.disputed ? 'ruht wegen eines Einspruchs oder Verfahrens' : (item.needs_proof && 'läuft, Zugang noch nicht nachgewiesen') || caseLabels[item.status] || item.status}` : '')
    + (notice.receipt ? ` · zugegangen am ${notice.receipt.received_on} (${notice.receipt.source_label})` : '')));
  const hold = dunning.hold && (['death', 'death_report', 'bank'].includes(dunning.hold.kind) ? `Mahnungen ruhen seit ${dunning.hold.effective_at} · ${dunning.hold.reason}`
    : `Mahnsperre ${dunning.hold.last_day ? 'bis ' + dunning.hold.last_day : 'ohne Enddatum'} · ${dunning.hold.reason}`);
  return cases.length || hold ? ['', 'Mahnungen:', ...cases, ...(hold ? [hold] : [])] : [];
}

const proceedingStates = { running: 'läuft', decided: 'Entscheidung liegt vor', effective: 'das Ergebnis wird umgesetzt', ended: 'beendet' };

/** Mahnbescheide und Klagen des Versicherers, sobald sie eingereicht sind. */
function recoveryLines(recoveries = []) {
  return recoveries.length ? ['', 'Gerichtliche Verfahren:', ...recoveries.map((item) => [`${item.kind_label}, ${item.body}`, item.reference && `Aktenzeichen ${item.reference}`,
    `eingereicht ${item.received_on}`, `über ${item.claimed_amount} EUR ohne Zinsen und Kosten`, proceedingStates[item.state],
    item.outcome_label && `Ergebnis vom ${item.decided_on}: ${item.outcome_label}${item.amount ? `, ${item.amount} EUR` : ''}`].filter(Boolean).join(' · '))] : [];
}

export function accountText(account) {
  const { currency } = account;
  const balance = Number(account.credit) > 0 ? `Guthaben: ${account.credit} ${currency}` : `Offen: ${account.balance} ${currency}`;
  return [
    ...account.invoices.flatMap(invoiceLines), '',
    'Zahlungen:', ...(account.payments.length ? account.payments.map((p) => paymentLine(p, account)) : ['keine']), '',
    `Berechnet: ${account.billed} ${currency} · Bezahlt: ${account.paid} ${currency} · ${balance}`,
    ...(isZero(account.overdue) ? [] : [`Davon überfällig: ${account.overdue} ${currency}`]),
    ...dunningLines(account.dunning), ...cureLines(account.cure), ...recoveryLines(account.recoveries),
    ...(account.refund ? ['', refundText(account.refund)] : [])
  ].join('\n');
}

/** Deutsche Eingaben wie „1.234,50“ in die Schreibweise der API übertragen. Mehrdeutiges bleibt zur Prüfung stehen. */
export function amountInput(value) {
  const text = String(value ?? '').trim();
  if (!text.includes(',')) return text;
  return /^(\d+|\d{1,3}(\.\d{3})+),\d{1,2}$/.test(text) ? text.replaceAll('.', '').replace(',', '.') : text;
}

export function paymentForms(account, today) {
  const day = `<label>Buchungsdatum <input name="effective_at" type="date" value="${escapeHtml(today)}" required></label>`;
  const amount = (value = '') => `<label>Betrag in ${escapeHtml(account.currency)}
    <input name="amount" inputmode="decimal" value="${escapeHtml(value)}" required></label>`;
  const reason = '<label>Begründung <input name="reason" required maxlength="200"></label>';
  const invoices = account.invoices.filter((i) => Number(i.open) > 0);
  const bookings = account.payments.filter((p) => !p.reversed && !p.related_payment_id);
  const parties = account.parties || [];
  return `
    ${parties.length > 1 ? `<label>Konto <select data-party>${parties.map((p) =>
    `<option value="${escapeHtml(p.customer_id)}"${p.customer_id === account.customer_id ? ' selected' : ''}>${escapeHtml(p.name)}</option>`).join('')}</select></label>` : ''}
    <form class="application-form" data-payment="receipt"><h4>Zahlungseingang</h4>
      ${amount()}${day}
      <label>Rechnung <select name="invoice_id"><option value="">Älteste fällige zuerst</option>
        ${invoices.map((i) => `<option value="${escapeHtml(i.id)}">${escapeHtml(i.number)} · offen ${escapeHtml(i.open)}</option>`).join('')}</select></label>
      <label>Verwendungszweck (optional) <input name="reference" maxlength="200"></label>
      <button class="primary-button">Zahlung erfassen</button></form>
    ${Number(account.credit) > 0 ? `<form class="application-form" data-payment="payout"><h4>Guthaben auszahlen</h4>
      ${amount(account.credit)}${day}${reason}
      <button class="primary-button">Auszahlung erfassen</button></form>` : ''}
    ${bookings.length ? `<form class="application-form" data-payment="reverse"><h4>Buchung zurückbuchen</h4>
      <label>Buchung <select name="payment_id" required>
        ${bookings.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(paymentLine(p, account))}</option>`).join('')}</select></label>
      <label>Art <select name="kind"><option value="correction">Korrektur</option>
        <option value="chargeback">Rücklastschrift</option></select></label>
      ${day}${reason}
      <button class="primary-button">Gegenbuchung erfassen</button></form>` : ''}
    ${['death', 'death_report'].includes(account.dunning?.hold?.kind) ? '<p>Mahnungen ruhen wegen einer Todesfallmeldung.</p>' : account.dunning?.hold ? `<form class="application-form" data-payment="release"><h4>Mahnsperre aufheben</h4>
      ${reason}<button class="primary-button">Mahnsperre aufheben</button></form>`
    : `<form class="application-form" data-payment="hold"><h4>Mahnsperre setzen</h4>
      <label>Letzter Tag (optional) <input name="last_day" type="date" min="${escapeHtml(today)}"></label>
      ${reason}<button class="primary-button">Mahnsperre setzen</button></form>`}`;
}

export function submitPayment(request, policyId, action, form, customerId) {
  const base = '/api/policies/' + policyId;
  const effective_at = form.get('effective_at'), reason = form.get('reason');
  if (action === 'hold') return request(base + '/dunning-hold', { reason, last_day: form.get('last_day') || null });
  if (action === 'release') return request(base + '/dunning-hold/release', { reason });
  if (action === 'reverse') {
    return request(`${base}/payments/${form.get('payment_id')}/reverse`, { kind: form.get('kind'), effective_at, reason });
  }
  const account = customerId ? { customer_id: customerId } : {};
  const amount = amountInput(form.get('amount'));
  if (action === 'payout') return request(base + '/payouts', { amount, effective_at, reason, ...account });
  return request(base + '/payments', { amount, effective_at, invoice_id: form.get('invoice_id') || null, reference: form.get('reference') || null, ...account });
}
