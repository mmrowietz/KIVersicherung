/** Bindet Elementschlüssel an Varianten und meldet Anzeige und Bedienung. Ohne laufendes Experiment gilt der Standard und nichts wird gesendet. */
import { request } from './claims.mjs';

export const STANDARD = 'standard';
/** Darstellbare Varianten, gleich mit backend/modules/experiments/elements.py. */
export const VARIANTS = { 'portal.mailbox.new_form': [STANDARD, 'first'], 'portal.dispute.file_button': [STANDARD, 'button'] };

/** Kennung eines Seitenbesuchs. Sie liegt nur im Arbeitsspeicher und endet mit dem Neuladen. */
const visit = () => [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, '0')).join('');

/** Bei Fehlern, unbekannten Schlüsseln und unbekannten Varianten zeigt das Portal den Standard. */
export function chosen(variants, key) {
  if (!Object.hasOwn(VARIANTS, key)) {
    console.warn(`Kein Element mit Varianten: ${key}`);
    return { variant: STANDARD, measured: false };
  }
  const variant = variants?.[key];
  return VARIANTS[key].includes(variant) ? { variant, measured: true } : { variant: STANDARD, measured: false };
}

/** Liefert die Variante einer Stelle und eine Funktion zum Melden. Jede Seite fragt neu, damit eine Abschaltung sofort wirkt. */
export async function experience(key, send = request) {
  let variants = {};
  try { ({ variants } = await send('/api/customer/experiments')); } catch { /* Der Standard gilt. */ }
  const { variant, measured } = chosen(variants, key), sent = new Set(), current = visit();
  return { variant, report(kind) {
    if (!measured || sent.has(kind)) return;
    sent.add(kind);
    // Eine Messung darf die Bedienung nie stören.
    Promise.resolve(send('/api/customer/experience-events', { visit: current, events: [{ element: key, variant, kind }] })).catch(() => {});
  } };
}

/** Meldet Beginn und Abbruch einer Eingabe. Inhalte werden nicht gelesen. `settled` gibt an, ob das Formular abgeschickt wurde. */
export function watchForm(form, measured) {
  let begun = false, settled = false;
  form.addEventListener('input', () => { begun = true; measured.report('start'); });
  return { submitted() { settled = true; measured.report('submit'); }, left() { if (begun && !settled) measured.report('abort'); } };
}

const OWN = '/api/customer/experiments';

export const measurementText = ({ objected, running }) => `<p>${objected
  ? 'Sie haben widersprochen. Wir messen bei Ihnen nichts, bisherige Daten sind gelöscht.'
  : `Um das Portal zu verbessern, vergleichen wir manchmal zwei Darstellungen einer Stelle. Wir speichern dann, dass Sie die Stelle gesehen oder benutzt haben, unter einer Kennung statt Ihrem Namen. Eingaben und Gerätedaten speichern wir nicht. Ihre Rechte und Fristen bleiben immer gleich. ${
    running ? 'Zurzeit läuft ein Vergleich.' : 'Zurzeit läuft kein Vergleich.'}`}</p>
  <button data-element="portal.profile.measurement" type="button" class="filter" data-objected="${!objected}">${objected ? 'Widerspruch zurücknehmen' : 'Messung widersprechen'}</button>`;

export function mountMeasurement(root) {
  root.innerHTML = '<div data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  const show = ({ participation }) => { place.innerHTML = measurementText({ ...participation, running: participation.running.length }); };
  place.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-objected]');
    if (!button) return;
    button.disabled = true;
    try {
      show(await request(`${OWN}/objection`, { objected: button.dataset.objected === 'true' }));
      status.textContent = 'Einstellung gespeichert.';
      place.querySelector('button').focus();
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  request(`${OWN}/participation`).then(show).catch((error) => { status.textContent = error.message; });
}
