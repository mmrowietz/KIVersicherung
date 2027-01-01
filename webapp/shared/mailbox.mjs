/** Gemeinsame Bausteine für Postfach und Dateianhänge im Kundenportal und in der internen Steuerung. */
import { escapeHtml } from './claims.mjs';
import { momentOf } from './dates.mjs';

export { momentOf };

export const MAX_FILE_BYTES = 5_000_000;

export function sizeText(bytes) {
  return bytes < 100_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1).replace('.', ',')} MB`;
}

/** `area` ist der Bereich der API. Nur geprüfte Dateien erhalten einen Link, und immer als Download. */
export function fileText(file, area) {
  const name = `${escapeHtml(file.file_name)} (${sizeText(file.size)})`;
  if (file.state === 'released') return `<a href="/api/${area}/attachments/${encodeURIComponent(file.id)}" download>${name}</a>`;
  return `${name}: ${escapeHtml(file.state === 'blocked' ? `${file.state_label}. ${file.reason}` : file.state_label)}`;
}

export const uploadForm = `<form data-element="portal.file.upload_form" class="application-form" data-claim="attachments">
  <label>Datei senden <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png" required></label>
  <button class="filter">Datei hochladen</button><p class="scope-note">PDF, JPEG oder PNG, höchstens 5 MB. Jede Datei wird vor dem Öffnen geprüft.</p></form>`;

export function fileSection(files, area) {
  return `<h4>Dateien</h4>${files.length ? `<ul>${files.map((file) => `<li>${fileText(file, area)}<br>${escapeHtml(
    [momentOf(file.recorded_at), area === 'internal' && (file.sender === 'customer' ? 'vom Kunden' : `intern von ${file.recorded_by}, für den Kunden nicht sichtbar`)]
      .filter(Boolean).join(', '))}</li>`).join('')}</ul>`
    : '<p>Keine Datei.</p>'}${uploadForm}`;
}

/** Sendet eine Datei und liefert die ganze Antwort. */
export async function sendFile(path, file) {
  if (!file?.size) throw new Error('Bitte eine Datei auswählen, die nicht leer ist.');
  if (file.size > MAX_FILE_BYTES) throw new Error('Die Datei ist zu groß. Erlaubt sind höchstens 5 MB.');
  const response = await fetch(path, { method: 'POST', body: file,
    headers: { 'Content-Type': 'application/octet-stream', 'X-File-Name': encodeURIComponent(file.name) } });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || 'Die Datei konnte nicht gesendet werden.'), { confirmationRequired: result.confirmation_required });
  return result;
}

export const upload = async (path, file) => (await sendFile(path, file)).attachment;

export const uploadMessage = (file) => file.state === 'released' ? 'Datei gespeichert.'
  : file.state === 'blocked' ? `Die Datei wurde nicht angenommen. ${file.reason}` : 'Datei gespeichert. Sie wird noch geprüft.';

export const topicOptions = (topics) => topics.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('');

export const messageFields = `<label>Betreff <input name="subject" maxlength="120" required></label>
  <label>Nachricht <textarea name="content" rows="4" maxlength="4000" required></textarea></label>`;

/** Verlauf in zeitlicher Reihenfolge. `author` benennt den Absender, `extra` beschreibt interne Einträge. */
export function entryList(entries, area, author, extra = () => null) {
  return `<ol class="mailbox-entries">${entries.map((entry) => {
    const internal = extra(entry);
    const body = internal ?? (entry.file ? fileText(entry.file, area) : `<span class="claim-text">${escapeHtml(entry.content)}</span>`);
    return `<li class="${internal !== null ? 'internal' : entry.sender === 'customer' ? 'customer' : 'insurer'}"><strong>${
      escapeHtml(author(entry))}</strong>, ${escapeHtml(momentOf(entry.recorded_at))}<br>${body}</li>`;
  }).join('')}</ol>`;
}
