/** Eigene Daten: Auskunft, Löschung, Einschränkung, Geburtsdatum und zweiter Datensatz. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf, dayText } from '../shared/dates.mjs';
import { upload } from '../shared/mailbox.mjs';
import { confirming } from '../shared/second-factor.mjs';

const secure = confirming(request), secureUpload = confirming(upload);
const MAILBOX = 'Darüber entscheidet eine Person. Ihr Anliegen liegt im Postfach, die Antwort kommt dort an.';
const KINDS = { disclosure: 'Auskunft', erasure: 'Löschung', restriction: 'Einschränkung' };
const OUTCOMES = { provided: 'erteilt', partly: 'erteilt, einzelne Texte in Prüfung', restricted: 'angenommen', referred: 'bei einer Person' };

export function privacySection({ immediate, grounds, requests }) {
  const locked = immediate ? '<strong>Ihr Zugang zum Portal endet damit sofort.</strong> Laden Sie vorher herunter, was Sie noch brauchen. Die Bestätigung erhalten Sie direkt hier.'
    : 'Bei Ihnen läuft noch ein Vertrag oder ein Vorgang ist offen. Deshalb entscheidet eine Person. Ihr Zugang bleibt offen.';
  return `<p>Die Auskunft enthält alle Daten, die wir über Sie gespeichert haben, und sagt, wofür wir sie nutzen.</p>
    <button data-element="portal.privacy.disclosure" type="button" class="primary-button" data-disclosure>Auskunft abrufen</button><div class="stack" data-result></div>
    <details><summary>Daten löschen lassen</summary><p>Wir löschen, sobald keine gesetzliche Aufbewahrungsfrist mehr läuft. Bis dahin nutzen wir Ihre Daten nicht weiter. ${locked}</p>
      <form data-element="portal.privacy.erasure_form" class="application-form" data-request="erasure"><label>Begründung (optional) <input name="reason" maxlength="200"></label>
        ${immediate ? '<label class="check"><input type="checkbox" required> <span>Mein Zugang zum Portal soll enden.</span></label>' : ''}<button class="primary-button">Löschung verlangen</button></form></details>
    <details><summary>Nutzung meiner Daten einschränken</summary><p>Wir speichern Ihre Daten dann nur noch. ${locked}</p>
      <form data-element="portal.privacy.restriction_form" class="application-form" data-request="restriction">
        <label>Grund <select name="ground" required><option value="">Bitte wählen</option>${grounds.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('')}</select></label>
        <label>Erläuterung (optional) <input name="reason" maxlength="200"></label>
        ${immediate ? '<label class="check"><input type="checkbox" required> <span>Mein Zugang zum Portal soll enden.</span></label>' : ''}<button class="primary-button">Einschränkung verlangen</button></form></details>
    ${requests.length ? `<h3>Bisherige Anliegen</h3><ul>${requests.map((item) => `<li>${escapeHtml(dayOf(item.recorded_at))} · ${KINDS[item.kind]} · ${OUTCOMES[item.outcome]}</li>`).join('')}</ul>` : ''}`;
}

const sections = ({ information }) => information.sections.map((item) => `<h4>${escapeHtml(item.title)}</h4>${item.text.map((text) => `<p>${escapeHtml(text)}</p>`).join('')}`).join('');

export function disclosureResult({ disclosure }) {
  const waiting = disclosure.in_review;
  return `<p>Ihre Auskunft ist fertig.</p>${waiting.length ? `<p>Einzelne Texte unserer Mitarbeitenden fehlen noch, weil sie andere Personen nennen können: ${waiting.map((item) =>
    `${escapeHtml(item.label)} (${Number(item.texts)})`).join(', ')}. Eine Person prüft sie, die Antwort kommt in Ihr Postfach.</p>` : ''}
    <p><button data-element="portal.privacy.read" type="button" class="primary-button" data-save="html">Zum Lesen speichern</button>
      <button data-element="portal.privacy.data" type="button" class="filter" data-save="json">Als Datei für andere Programme speichern</button></p>
    <details><summary>Wofür wir Ihre Daten nutzen und welche Rechte Sie haben</summary>${sections(disclosure)}</details>`;
}

const value = (item) => item === null || item === undefined || item === '' ? '' : typeof item === 'object' ? JSON.stringify(item) : String(item);

/** Lesbare Fassung der Auskunft als eigenständige Seite ohne Skripte und ohne Verbindung nach außen. */
export function disclosureDocument(disclosure) {
  const records = (list) => list.map((record) => `<table>${Object.entries(record).filter(([, item]) => value(item)).map(([key, item]) =>
    `<tr><th>${escapeHtml(key)}</th><td>${escapeHtml(value(item))}</td></tr>`).join('')}</table>`).join('');
  return `<!doctype html><html lang="de"><meta charset="utf-8"><title>Auskunft über Ihre Daten</title>
    <style>body{font:16px/1.5 sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;margin:0 0 1rem;width:100%}th,td{border:1px solid #bbb;padding:.3rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{width:14rem}</style>
    <h1>Auskunft über Ihre Daten</h1><p>Stand ${escapeHtml(dayOf(disclosure.created_at))}. ${disclosure.notes.map(escapeHtml).join(' ')}</p>
    ${sections(disclosure).replaceAll('h4>', 'h2>')}<h2>Kopie Ihrer Daten</h2>
    ${disclosure.tables.map((table) => `<h3>${escapeHtml(table.label)}</h3>${records(table.records)}`).join('')}
    <h3>Konten und Anmeldungen</h3>${records(disclosure.accounts)}<h3>Messung der Bedienung</h3>${records([disclosure.experiments])}</html>`;
}

function save(name, content, type) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([content], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** Meldet Fehler im Statusfeld und sperrt den Knopf, solange die Anfrage läuft. */
async function run(button, status, action) {
  button.disabled = true;
  status.textContent = '';
  try { await action(); } catch (error) { status.textContent = error.message; }
  button.disabled = false;
}

export function mountPrivacy(root) {
  root.innerHTML = '<div class="stack" data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  let disclosure;
  const load = async () => { place.innerHTML = privacySection(await request('/api/customer/privacy')); };
  place.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (button?.hasAttribute('data-disclosure')) run(button, status, async () => {
      const answer = await secure('/api/customer/privacy/disclosure', {});
      if (answer.outcome === 'referred') { status.textContent = MAILBOX; return; }
      ({ disclosure } = answer);
      place.querySelector('[data-result]').innerHTML = disclosureResult(answer);
    });
    if (button?.dataset.save === 'html') save('meine-daten.html', disclosureDocument(disclosure), 'text/html');
    if (button?.dataset.save === 'json') save('meine-daten.json', JSON.stringify(disclosure, null, 2), 'application/json');
  });
  place.addEventListener('submit', (event) => {
    event.preventDefault();
    const form = event.target, data = new FormData(form), reason = data.get('reason').trim();
    run(form.querySelector('button'), status, async () => {
      const answer = await secure('/api/customer/privacy/' + form.dataset.request, { ...(reason && { reason }), ...(data.get('ground') && { ground: data.get('ground') }) });
      if (answer.outcome === 'referred') { await load(); status.textContent = MAILBOX; return; }
      place.innerHTML = `<p>Angenommen. Ihr Zugang ist jetzt gesperrt. Bitte speichern oder drucken Sie diese Bestätigung.</p><pre>${escapeHtml(answer.letter.content)}</pre>
        <button data-element="portal.privacy.letter" type="button" class="primary-button" data-letter>Bestätigung speichern</button>`;
      place.querySelector('[data-letter]').addEventListener('click', () => save('bestaetigung.txt', answer.letter.content, 'text/plain'));
    });
  });
  load().catch((error) => { status.textContent = error.message; });
}

const euro = (amount) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(Number(amount));

/** Was die Berichtigung auslöst. Der Text folgt dem Weg, den der Server nennt. */
export function birthDatePreview({ way, birth_date: birthDate, contracts }) {
  const button = (text) => `<button class="primary-button">${text}</button>`;
  const form = (content) => `<form data-element="portal.profile.birth_date_confirm" class="application-form" data-correct>${content}</form>`;
  const day = escapeHtml(dayText(birthDate));
  if (way === 'person') return `<p>Den ${day} prüft eine Person, bevor wir ihn übernehmen.</p>${form(button('Zur Prüfung geben'))}`;
  if (way === 'data_only') return `<p>Wir speichern den ${day} sofort. Mit diesem Alter wäre Ihr Vertrag so nicht möglich gewesen. Was das bedeutet, entscheidet eine Person. Bis dahin bleibt der Vertrag unverändert.</p>${form(button('Geburtsdatum berichtigen'))}`;
  if (way === 'immediate') return `<p>Der ${day} ändert Ihre Beiträge nicht.</p>${form(button('Geburtsdatum berichtigen'))}`;
  return `<p>Mit dem ${day} ändern sich Ihre Beiträge, rückwirkend ab Beginn:</p><ul>${contracts.map((item) => {
    const difference = Number(item.difference);
    return `<li>Vertrag ${escapeHtml(item.policy_id)}: ${euro(item.premium_before)} bisher, ${euro(item.premium_after)} neu. ${difference > 0 ? `Sie zahlen für bereits berechnete Zeiten ${euro(difference)} nach.`
      : difference < 0 ? `Wir schreiben Ihnen ${euro(-difference)} gut.` : ''}</li>`;
  }).join('')}</ul>
    ${form(`<label>Nachweis, etwa ein Foto des Ausweises (PDF, JPEG oder PNG, höchstens 5 MB) <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png" required></label>
      <p class="scope-note">Nötig sind nur Name und Geburtsdatum. Decken Sie alles andere ab. Bitte in dieser Demo keine echten Ausweise hochladen.</p>
      <label class="check"><input type="checkbox" required> <span>Ich stimme den neuen Beiträgen zu.</span></label>${button('Nachweis senden und berichtigen')}`)}`;
}

export function mountBirthDate(root, current, changed = () => {}) {
  root.innerHTML = `<p>Gespeichert: ${current ? escapeHtml(dayText(current)) : 'nicht erfasst'}.</p>
    <details><summary>Geburtsdatum berichtigen</summary><form data-element="portal.profile.birth_date_form" class="application-form" data-preview>
      <label>Richtiges Geburtsdatum <input name="birth_date" type="date" required></label><button class="primary-button">Folgen anzeigen</button></form><div class="stack" data-place></div></details>
    <p role="status" aria-live="polite"></p>`;
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  let preview, proof;
  root.addEventListener('input', (event) => { if (event.target.name === 'birth_date') place.innerHTML = ''; });
  const show = async (birthDate) => {
    ({ preview } = await secure('/api/customer/birth-date/preview', { birth_date: birthDate }));
    place.innerHTML = birthDatePreview(preview);
  };
  root.addEventListener('submit', (event) => {
    event.preventDefault();
    const form = event.target;
    run(form.querySelector('button'), status, async () => {
      if (form.hasAttribute('data-preview')) { proof = null; await show(form.elements.birth_date.value); return; }
      const body = { birth_date: preview.birth_date };
      if (preview.way === 'proof') {
        proof = await secureUpload('/api/customer/birth-date/proof', form.elements.file.files[0]);
        if (proof.state === 'blocked') throw new Error(`Die Datei wurde nicht angenommen. ${proof.reason}`);
        Object.assign(body, { evidence: proof.id, agreement: preview.agreement });
      }
      try {
        const answer = await secure('/api/customer/birth-date', body);
        place.innerHTML = '';
        // Nach einer Berichtigung entsteht der Bereich neu, die Meldung gehört in sein Statusfeld.
        const answerField = answer.outcome === 'referred' ? status : await changed() ?? status;
        answerField.textContent = { corrected: 'Ihr Geburtsdatum ist berichtigt.', data_only: `Ihr Geburtsdatum ist berichtigt. Zum Vertrag: ${MAILBOX}` }[answer.outcome] ?? MAILBOX;
      } catch (error) {
        await show(preview.birth_date); // Vielleicht haben sich die Beträge geändert.
        throw error;
      }
    });
  });
  return status;
}

export function duplicateOffer({ offer, sent }) {
  if (!offer) return '';
  return `<p>Vermutlich führen wir Sie doppelt. Mit einem Code, den wir an Ihre Anschrift senden, können Sie beide Datensätze zusammenführen. Ohne Code ändert sich nichts.</p>
    ${sent ? '<p>Ein Code ist unterwegs. Geben Sie Nummer und Code aus dem Schreiben unten ein.</p>'
    : '<button data-element="portal.profile.duplicate_code" type="button" class="primary-button" data-duplicate>Code per Post anfordern</button>'}`;
}

export async function mountDuplicate(root) {
  root.innerHTML = '<div class="stack" data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  const load = async () => { place.innerHTML = duplicateOffer((await request('/api/customer/duplicate')).duplicate); };
  place.addEventListener('click', (event) => {
    const button = event.target.closest('[data-duplicate]');
    if (button) run(button, status, async () => {
      const { outcome } = await request('/api/customer/duplicate/code', {});
      await load();
      if (outcome === 'referred') status.textContent = MAILBOX;
    });
  });
  await load().catch(() => {}); // Das Angebot ist nur eine Hilfe, sein Fehlen stört die Seite nicht.
}
