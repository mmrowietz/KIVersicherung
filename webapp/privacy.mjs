/** Auskunft, Löschersuchen und Sperren zu einem Kunden, nur im internen Bereich. */
import { dayOf } from './shared/dates.mjs';
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const measureNames = { restriction: 'Verarbeitung eingeschränkt', hold: 'Löschsperre' };
const requestNames = { disclosure: 'Auskunft', erasure: 'Löschersuchen' };
const outcomes = { provided: 'erteilt', rejected: 'abgelehnt, Vertrag läuft', restricted: 'angenommen, bis zur Löschung eingeschränkt',
  partly: 'erteilt, einzelne Texte in Prüfung', referred: 'im Portal gestellt, liegt als Anliegen im Postfach' };
const unitNames = { contract: 'Vertrag', application: 'Antrag', customer: 'Kundendaten' };

function deadlineText(unit) {
  const name = [unitNames[unit.kind], unit.policy_id || unit.application_id].filter(Boolean).join(' ');
  const state = unit.erased ? 'gelöscht' : [unit.erasable_from && 'löschbar ab ' + unit.erasable_from, unit.blocked].filter(Boolean).join(' · ');
  return `<li>${escapeHtml(name)}: ${escapeHtml(state)}</li>`;
}

const reason = '<label>Begründung <input name="reason" required maxlength="200"></label>';
const form = (action, kind, text, button) => `<form class="application-form" data-privacy="${action}"${kind ? ` data-kind="${kind}"` : ''}>
  ${text ? `<p>${text}</p>` : ''}${reason}<button class="primary-button">${button}</button></form>`;

export function privacyForms({ measures, requests, deadlines, running, ruleset }) {
  const active = new Set(measures.filter((m) => !m.lifted_at).map((m) => m.kind));
  const history = [
    ...measures.map((m) => [m.recorded_at, `${measureNames[m.kind]}: ${m.reason}` +
      (m.lifted_at ? ` · aufgehoben am ${dayOf(m.lifted_at)}: ${m.lift_reason}` : ''), m.recorded_by]),
    ...requests.map((r) => [r.recorded_at, `${requestNames[r.kind]} ${outcomes[r.outcome] || r.outcome}: ${r.reason}`, r.recorded_by]),
  ].sort((a, b) => a[0].localeCompare(b[0]));
  return `<p>Aufbewahrung nach ${escapeHtml(ruleset)}:</p><ul>${deadlines.map(deadlineText).join('')}</ul>
    ${history.length ? `<ul>${history.map(([at, text, by]) => `<li>${escapeHtml(dayOf(at))} · ${escapeHtml(text)} · ${escapeHtml(by)}</li>`).join('')}</ul>` : ''}
    ${form('disclosure', '', 'Die Datei enthält alle gespeicherten Daten. Freitexte vor der Herausgabe auf Angaben zu Dritten prüfen.', 'Auskunft herunterladen')}
    ${form('erasure', '', running.length ? 'Es läuft noch ein Vertrag. Das Ersuchen wird gespeichert und abgelehnt.' :
    'Bis zum Ende der Fristen wird die Verarbeitung eingeschränkt. Danach löscht ein freigegebener Löschlauf.', 'Löschersuchen erfassen')}
    ${active.has('restriction') ? form('measures/lift', 'restriction', '', 'Einschränkung aufheben') :
    running.length ? '' : form('measures', 'restriction', '', 'Verarbeitung einschränken')}
    ${active.has('hold') ? form('measures/lift', 'hold', '', 'Löschsperre aufheben') :
    form('measures', 'hold', 'Eine Löschsperre verhindert jede Löschung, etwa bei einem Streitfall.', 'Löschsperre setzen')}`;
}

export function privacyBody(element) {
  const body = { reason: new FormData(element).get('reason') };
  if (element.dataset.kind) body.kind = element.dataset.kind;
  return body;
}

export function downloadDisclosure(disclosure) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(disclosure, null, 2)], { type: 'application/json' }));
  link.download = 'auskunft-' + disclosure.customer_id + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
