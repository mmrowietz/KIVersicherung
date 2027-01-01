/** Vertragsübertragung: Einladung durch den Versicherungsnehmer und Übernahme durch die neue Person, öffentlich oder im Portal. */
import { escapeHtml, request } from './claims.mjs';

const PERSON = { first_name: 'Vorname', last_name: 'Nachname', street: 'Straße', house_number: 'Hausnummer', postal_code: 'Postleitzahl', city: 'Ort', email: 'E-Mail' };

export function holderSection(view, invitation) {
  const history = view.transfers.map((item) => `<li>${escapeHtml(item.state_label)}${item.takes_effect ? ` · wirksam ab ${escapeHtml(item.takes_effect)}` : ''}</li>`).join('');
  const code = invitation ? `<p class="notice">Geben Sie der neuen Person diese Angaben. Der Code wird nur jetzt angezeigt.<br>
    Vertragsnummer: <strong>${escapeHtml(invitation.contract_number)}</strong><br>Code: <strong>${escapeHtml(invitation.code)}</strong><br>
    Gültig bis ${escapeHtml(invitation.valid_until)}.</p>` : '';
  const action = view.pending || view.transfers.some((item) => item.state === 'rejected')
    ? '<button data-element="portal.transfer.withdraw" type="button" class="filter" data-transfer-withdraw>Übertragung zurückziehen</button>' : '';
  const invite = view.pending ? '' : view.takes_effect_from
    ? `<p>Offene Beträge aus Ihrer Zeit bleiben von Ihnen zu zahlen (Stand heute: ${escapeHtml(view.open)} ${escapeHtml(view.currency)}).
      Der Wechsel ist frühestens am ${escapeHtml(view.takes_effect_from)} möglich.</p>
      <button data-element="portal.transfer.invite" type="button" class="primary-button" data-transfer-invite>Einladung erstellen</button>`
    : `<p>${escapeHtml(view.reason)}</p>`;
  return `${code}${history ? `<ul>${history}</ul>` : ''}${invite}${action}<p role="status" data-transfer-message></p>`;
}

export function codeForm() {
  return `<form data-element="public.transfer.code_form" class="application-form" data-step="code">
    <label>Vertragsnummer<input name="contract_number" maxlength="160" required></label>
    <label>Code<input name="code" maxlength="40" required autocapitalize="characters" spellcheck="false"></label>
    <button class="primary-button">Weiter</button></form>`;
}

export function offerStep(found, withPerson) {
  const head = `<h3>${escapeHtml(found.product)} · Tarif ${escapeHtml(found.version)}</h3><p>${escapeHtml(found.state_label)}${
    found.takes_effect ? ` · wirksam ab ${escapeHtml(found.takes_effect)}` : ''}</p>`;
  const reason = found.reason ? `<p class="notice">${escapeHtml(found.reason)}</p>` : '';
  const withdraw = ['consented', 'referred', 'rejected'].includes(found.state)
    ? '<button data-element="public.transfer.withdraw" type="button" class="filter" data-withdraw>Zurücktreten</button>' : '';
  const review = found.state === 'rejected'
    ? '<button data-element="public.transfer.review" type="button" class="filter" data-review>Von einer Person prüfen lassen</button>' : '';
  const form = ['invited', 'rejected'].includes(found.state) ? `<form data-element="public.transfer.data_form" class="application-form" data-step="data">
    ${withPerson ? `${Object.entries(PERSON).map(([name, label]) => `<label>${label}<input name="${name}" maxlength="160"
      ${name === 'email' ? 'type="email"' : ''} required></label>`).join('')}
      <label>Geburtsdatum<input name="birth_date" type="date" required></label>` : ''}
    <label>Familienstand<select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
    <label>Kinderzahl<input name="children" type="number" min="0" max="10" value="0" required></label>
    <button class="primary-button">Beitrag und Unterlagen anzeigen</button></form>` : '';
  return head + reason + form + review + withdraw;
}

export function consentStep(shown) {
  return `<h3>Unterlagen und Zustimmung</h3>
    <p>Jahresbeitrag ${escapeHtml(shown.premium)} ${escapeHtml(shown.currency)}, wirksam ab ${escapeHtml(shown.takes_effect)}. ${escapeHtml(shown.open_items)}</p>
    <pre data-element="public.transfer.documents" class="application-result" tabindex="0">${escapeHtml(shown.information.content)}</pre>
    <p><a data-element="public.transfer.save_documents" class="filter" download="unterlagen-${escapeHtml(shown.information.reference)}.txt"
      href="data:text/plain;charset=utf-8,${encodeURIComponent(shown.information.content)}">Unterlagen speichern</a></p>
    <form data-element="public.transfer.consent_form" class="application-form" data-step="consent">
      <label class="check"><input type="checkbox" name="accepted" required> Ich habe die Unterlagen erhalten und übernehme den Vertrag.
        Bis zum ${escapeHtml(shown.withdrawal_until)} kann ich zurücktreten.</label>
      <button class="primary-button">Zustimmen</button></form>`;
}

export function inviteeBody(form, withPerson) {
  const body = { family: form.get('family'), children: Number(form.get('children')) };
  if (withPerson) body.person = { ...Object.fromEntries(Object.keys(PERSON).map((name) => [name, form.get(name).trim()])), birth_date: form.get('birth_date') };
  return body;
}

/** Führt die neue Person von Code über Unterlagen zur Zustimmung. `base` ist die Schnittstelle des Bereichs. */
export function mountInvitee(root, { base, withPerson }) {
  root.innerHTML = '<div data-step-view></div><p role="status" data-message></p>';
  const view = root.querySelector('[data-step-view]'), message = root.querySelector('[data-message]');
  let credentials = null, body = null, shown = null;
  const show = (html, text = '') => { view.innerHTML = html; message.textContent = text; };
  const look = async () => show(offerStep(await request(`${base}/look`, credentials), withPerson));
  const done = (answer) => show(`<p>${escapeHtml(answer.message)}</p>`);
  show(codeForm());
  const guard = async (button, action) => {
    button.disabled = true; // Ein zweiter Klick soll nichts doppelt speichern.
    try { await action(); } catch (error) { message.textContent = error.message; button.disabled = false; }
  };
  root.addEventListener('submit', (event) => {
    event.preventDefault();
    const form = new FormData(event.target), step = event.target.dataset.step;
    guard(event.target.querySelector('button'), async () => {
      if (step === 'code') {
        credentials = { contract_number: form.get('contract_number').trim(), code: form.get('code').trim() };
        await look();
      } else if (step === 'data') {
        body = inviteeBody(form, withPerson);
        shown = await request(`${base}/preview`, { ...credentials, ...body });
        if (shown.status === 'rejected') await look(); else show(consentStep(shown));
      } else done(await request(`${base}/consent`, { ...credentials, ...body, information: shown.information.reference, accepted: true }));
    });
  });
  root.addEventListener('click', (event) => {
    const review = event.target.closest('[data-review]'), withdraw = event.target.closest('[data-withdraw]');
    if (review) guard(review, async () => done(await request(`${base}/review`, credentials)));
    else if (withdraw && base.startsWith('/api/public')) guard(withdraw, async () => done(await request(`${base}/withdraw`, credentials)));
  });
}
