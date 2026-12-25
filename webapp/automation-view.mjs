import { dayOf } from './shared/dates.mjs';
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

export async function renderAutomation(container) {
  container.innerHTML = '<div class="page-heading"><div class="eyebrow">Prozesssteuerung</div><h1>Automatisierung</h1>' +
    '<p>Ereignisse und Entscheidungen über Folgeaktionen.</p></div><section class="detail-panel" id="automation-history">Historie wird geladen …</section>';
  const panel = container.querySelector('#automation-history');
  try {
    const response = await fetch('/api/technical/automation/history');
    if (!response.ok) throw new Error();
    const { events } = await response.json();
    if (!panel.isConnected) return;
    const outcomes = { ready: 'Zur Vorbereitung freigegeben', review: 'Fachprüfung erforderlich', completed: 'Erledigt' };
    panel.innerHTML = '<h2>Entscheidungshistorie</h2><p class="panel-copy">Die letzten 100 Ereignisse. Offene Prüfungen bearbeitet die interne Steuerung in der Prüfliste.</p>' +
      (events.length ? '<div class="automation-list">' + events.map((event) =>
        '<article><strong>' + escapeHtml(event.kind) + '</strong><span>Vertrag ' + escapeHtml(event.policy_id) +
        ' · ' + escapeHtml(event.origin) + '</span><span>' + escapeHtml(event.closed_at ? 'Fachprüfung abgeschlossen am ' + dayOf(event.closed_at) : outcomes[event.outcome] || 'Auswertung ausstehend') +
        '</span><small>' + escapeHtml(event.reason || event.occurred_at) + ' · ' + escapeHtml(event.ruleset || '–') + '</small></article>'
      ).join('') + '</div>' : '<p class="panel-copy">Noch keine Vertragsereignisse gespeichert.</p>');
  } catch {
    if (panel.isConnected) panel.textContent = 'Die Historie konnte nicht geladen werden.';
  }
}
