// Löschläufe für die Rolle admin. Fristen und Zulässigkeit prüft das Backend bei der Ausführung erneut.
import { request, escapeHtml } from './accounts-view.mjs';
import { dayOf } from '../shared/dates.mjs';

const kinds = { calculations: 'Berechnungen und abgelaufene Angebote', security: 'Sitzungen und Anmeldeversuche', backup: 'Sicherung',
  contract: 'Vertrag', billing: 'Alte Rechnungs- und Zahlungstexte', application: 'Antrag ohne Vertrag', customer: 'Kundendaten und Konto' };

function itemText(item) {
  const subject = [item.file_name, item.policy_id && 'Police ' + item.policy_id, item.application_id && 'Antrag ' + item.application_id,
    item.customer_id && 'Kunde ' + item.customer_id].filter(Boolean).join(', ');
  const due = item.erasable_from ? 'löschbar seit ' + item.erasable_from : 'älter als ' + item.trigger_at;
  const result = item.outcome === 'erased' ? 'gelöscht' : item.outcome === 'skipped' ? 'übersprungen: ' + item.reason : '';
  return '<li>' + escapeHtml([kinds[item.kind] + (item.expected ? ' (' + item.expected + ')' : ''), subject, due, result]
    .filter(Boolean).join(' · ')) + '</li>';
}

export function runCard(run, latest) {
  const open = run.items.filter((item) => !item.outcome).length;
  const approved = run.decision?.outcome === 'approved';
  const state = !run.decision ? (latest ? 'Vorschau, noch nicht freigegeben' : 'Vorschau, durch eine neuere ersetzt') :
    approved ? (open ? 'freigegeben, ' + open + ' Einträge offen' : 'abgeschlossen') : 'verworfen: ' + run.decision.reason;
  const canRun = run.items.length && (approved ? open : !run.decision && latest);
  return '<article class="application-card" data-run="' + run.id + '"><h3>Löschlauf ' + run.id + '</h3><p>' +
    escapeHtml([dayOf(run.recorded_at), 'erstellt von ' + run.recorded_by,
      run.decision && 'entschieden von ' + run.decision.recorded_by, state].filter(Boolean).join(' · ')) + '</p>' +
    (run.items.length ? '<ul>' + run.items.map(itemText).join('') + '</ul>' : '<p>Nichts ist fällig.</p>') +
    (canRun ? '<form class="application-form" data-erasure="approve"><label><input type="checkbox" name="confirm" required> ' +
      'Die Löschung lässt sich nicht rückgängig machen</label><button class="primary-button">' +
      (approved ? 'Offene Einträge löschen' : 'Freigeben und löschen') + '</button></form>' : '') +
    (!run.decision && latest ? '<form class="application-form" data-erasure="reject"><label>Begründung ' +
      '<input name="reason" required maxlength="200"></label><button class="filter">Vorschau verwerfen</button></form>' : '') + '</article>';
}

export async function mountErasure(root, message = '') {
  try {
    const { runs } = await request('erasure-runs');
    root.innerHTML = '<div class="page-heading"><h1>Löschläufe</h1><p>Nach Ablauf der Aufbewahrungsfristen. ' +
      'Eine Regel führt den Lauf einmal im Monat mit Sicherung und Obergrenze aus. Eine Vorschau von Hand löscht nichts, erst die Freigabe.</p></div><p role="status"></p>' +
      '<section class="detail-panel"><form class="application-form" data-erasure="preview">' +
      '<button class="primary-button">Vorschau erstellen</button></form></section>' +
      '<section class="detail-panel"><h2>Läufe</h2>' + (runs.map((run, n) => runCard(run, n === 0)).join('') ||
      '<p>Noch kein Löschlauf.</p>') + '</section>';
    root.querySelector('[role="status"]').textContent = message;
    root.querySelectorAll('form[data-erasure]').forEach((form) => form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const action = form.dataset.erasure, data = new FormData(form);
      form.querySelector('button').disabled = true;
      try {
        let text = 'Vorschau erstellt. Es wurde nichts gelöscht.';
        if (action === 'preview') await request('erasure-runs', {});
        else {
          const path = 'erasure-runs/' + form.closest('[data-run]').dataset.run + '/' + action;
          const result = await request(path, action === 'approve' ? { confirm: data.has('confirm') } : { reason: data.get('reason') });
          text = action === 'reject' ? 'Vorschau verworfen.' :
            `${result.erased} gelöscht, ${result.skipped} übersprungen, ${result.failed} fehlgeschlagen.`;
        }
        await mountErasure(root, text);
      } catch (error) {
        root.querySelector('[role="status"]').textContent = error.message;
        form.querySelector('button').disabled = false;
      }
      window.scrollTo(0, 0);
    }));
  } catch (error) {
    root.innerHTML = '<div class="notice"></div>';
    root.firstChild.textContent = error.message;
  }
}
