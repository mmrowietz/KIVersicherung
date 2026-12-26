/** Schritt vor dem Absenden eines Antrags: Unterlagen lesen, Erhalt bestätigen und einem frühen Beginn zustimmen. */
import { escapeHtml, request } from './claims.mjs';

export function documentsStep(documents) {
  return `<h2>Unterlagen und Zustimmungen</h2>
    <p>Bitte lesen und speichern Sie die Unterlagen, bevor Sie den Antrag absenden.
      Beginn ${escapeHtml(documents.effective_at)}, Beitrag ${escapeHtml(documents.premium)} ${escapeHtml(documents.currency)} im Jahr.</p>
    <pre data-element="public.application.documents" class="application-result" tabindex="0">${escapeHtml(documents.content)}</pre>
    <p><a data-element="public.application.save_documents" class="filter" download="unterlagen-${escapeHtml(documents.reference)}.txt"
      href="data:text/plain;charset=utf-8,${encodeURIComponent(documents.content)}">Unterlagen speichern</a></p>
    <form data-element="public.application.consent_form" class="application-form" data-step="consent">
      <label class="check"><input type="checkbox" name="received" required> Ich habe Produktinformationsblatt, Bedingungen, Vertragsinformationen und Widerrufsbelehrung erhalten.</label>
      ${documents.early_start ? `<label class="check"><input type="checkbox" name="early_start" required> Ich stimme ausdrücklich zu, dass der Versicherungsschutz
        vor dem Ende der Widerrufsfrist beginnt. Widerrufe ich, behält der Versicherer den Beitrag bis zum Tag meines Widerrufs.</label>
        <p class="scope-note">Möchten Sie nicht zustimmen, wählen Sie einen Beginn nach dem ${escapeHtml(documents.withdrawal_until)}.</p>` : ''}
      <button class="primary-button">Antrag absenden</button>
      <button data-element="public.application.back_to_person" type="button" class="filter" data-back>Zurück zu den Angaben</button></form>`;
}

export const consentsOf = (documents, form) => ({ information: documents.reference, received: form.get('received') === 'on',
  early_start: form.get('early_start') === 'on' });

/** Ersetzt das Formular durch die Unterlagen. `submit(consents)` sendet den Antrag, `onBack` zeigt wieder das Formular. */
export async function showDocuments(place, url, body, { submit, onBack, onError }) {
  const documents = await request(url, body);
  place.innerHTML = documentsStep(documents);
  place.querySelector('[data-back]').addEventListener('click', () => { place.innerHTML = ''; onBack(); });
  const form = place.querySelector('form'), button = form.querySelector('button');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    button.disabled = true; // Ein zweiter Klick soll keinen zweiten Antrag stellen.
    try {
      await submit(consentsOf(documents, new FormData(form)));
      place.innerHTML = '';
    } catch (error) { onError(error); button.disabled = false; }
  });
}
