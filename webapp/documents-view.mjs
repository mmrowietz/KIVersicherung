/** Abruf der Dokumente einer Police als PDF. */
import { dayOf } from './shared/dates.mjs';
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

/** Dokumente aus der Zeit vor dem Versand haben keinen Stand. */
export function deliveryText(delivery) {
  if (!delivery) return '';
  return delivery.delivered_on ? `zugestellt am ${delivery.delivered_on} (${delivery.channel_label})` : delivery.state_label;
}

export function documentButtons(documents) {
  return documents.length ? `<h4>Dokumente als PDF</h4>${documents.map((d) => `<button data-element="portal.policy.document" type="button" class="filter"
    data-pdf="${escapeHtml(d.id)}">${escapeHtml([dayOf(d.recorded_at), d.title, deliveryText(d.delivery)].filter(Boolean).join(' · '))}</button>`).join(' ')}` : '';
}

export function fileName(disposition) {
  return /filename="([\w.-]+)"/.exec(disposition || '')?.[1] || 'dokument.pdf';
}

/** Lädt über fetch, damit eine Fehlermeldung des Servers lesbar bleibt. */
export async function loadPdf(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || 'Das PDF konnte nicht geladen werden.');
  return { blob: await response.blob(), name: fileName(response.headers.get('Content-Disposition')) };
}

export async function downloadPdf(url) {
  const { blob, name } = await loadPdf(url);
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
