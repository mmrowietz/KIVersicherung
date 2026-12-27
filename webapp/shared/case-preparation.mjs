/** Aufbereitung eines Falls vor der Entscheidung und Wahl der Begründung aus dem Katalog. Freitext erscheint erst, wenn keine Begründung passt. */
import { escapeHtml } from './claims.mjs';
import { info } from './info.mjs';

const FREE = 'free';
const favours = { customer: 'Zugunsten des Kunden', insurer: 'Zulasten des Kunden', neutral: 'Ohne Entscheidung in der Sache' };
const marks = (text) => [...text.matchAll(/\{([a-z_]+)\}/g)].map((found) => found[1]);
const targetOf = (preparation, key) => preparation?.targets.find((target) => target.key === String(key));
const optionValue = (item) => `${item.code}@${item.version}`;

function factList(facts) {
  return facts.length ? `<dl class="case-facts">${facts.map((fact) => `<div><dt>${escapeHtml(fact.label)}</dt><dd>${escapeHtml(fact.value)}</dd></div>`).join('')}</dl>` : '';
}

const questionList = (questions) => questions.length ? `<div class="notice"><strong>Noch zu klären</strong><ul>${questions.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul></div>` : '';

/** Tatsachen, Fristen und offene Punkte. Steht vor jeder Entscheidung, auch wenn noch niemand prüft. */
export function caseSummary(preparation) {
  if (!preparation) return '';
  return `<section class="case-preparation"><h4>Aufbereitung</h4>${info('case.preparation')}
    ${factList([...preparation.facts, ...preparation.deadlines.map((item) => ({ label: item.label, value: `ab ${item.day}` }))])}${questionList(preparation.questions)}</section>`;
}

/** Eine Begründung passt nur, wenn der Fall alle Angaben liefert, die sie selbst einsetzt. */
export function availableReasons(preparation, key, event, outcome) {
  const target = targetOf(preparation, key);
  if (!target) return [];
  return preparation.reasons.filter((item) => item.event_code === event && item.outcome === outcome && marks(item.text).every((name) => {
    const field = item.fields.find((entry) => entry.name === name);
    return field ? field.source === 'person' || Object.keys(target.choices[name] ?? {}).length : target.values[name];
  }));
}

/** Wortlaut mit den Angaben des Falls. Was die Person noch einträgt, steht in eckigen Klammern. */
export const wording = (reason, target) => reason.text.replace(/\{([a-z_]+)\}/g, (_, name) =>
  target.values[name] ?? `[${reason.fields.find((field) => field.name === name)?.label ?? name}]`);

/** Felder zur gewählten Begründung. `value` ist leer, `free` oder Kennung und Fassung. */
export function reasonDetails(preparation, key, value) {
  const name = `reason.${key}`, target = targetOf(preparation, key);
  if (value === FREE) {
    return `<label>Begründung für den Kunden <textarea name="${escapeHtml(name)}.text" rows="3" maxlength="1000" required></textarea></label>
      <label>Was fehlt im Katalog? <input name="${escapeHtml(name)}.missing" maxlength="300" required></label>
      <p>Diese Angabe geht an die Katalogpflege. Der Kunde sieht sie nicht.</p>`;
  }
  const reason = preparation.reasons.find((item) => optionValue(item) === value);
  if (!reason || !target) return '';
  return `<p class="reason-wording">${escapeHtml(wording(reason, target))}</p>
    ${reason.condition ? `<p>${escapeHtml(`Voraussetzung: ${reason.condition}`)}</p>` : ''}${reason.provisions ? `<p>${escapeHtml(`Grundlage: ${reason.provisions}`)}</p>` : ''}
    ${reason.fields.map((field) => {
    const label = escapeHtml(field.label), input = escapeHtml(`${name}.field.${field.name}`);
    if (field.source === 'choice') return `<label>${label} <select name="${input}" required><option value="">Bitte wählen</option>${
      Object.entries(target.choices[field.name] ?? {}).map(([code, text]) => `<option value="${escapeHtml(code)}">${escapeHtml(text)}</option>`).join('')}</select></label>`;
    if (field.kind === 'date') return `<label>${label} <input type="date" name="${input}" required></label>`;
    if (field.kind === 'percent') return `<label>${label} <input type="number" min="1" max="99" name="${input}" required></label>`;
    return `<label>${label} <input name="${input}" maxlength="300" required></label>`;
  }).join('')}`;
}

export function reasonOptions(preparation, key, event, outcome) {
  if (!outcome) return '<option value="">Zuerst die Entscheidung wählen</option>';
  return `<option value="">Bitte wählen</option>${availableReasons(preparation, key, event, outcome).map((item) =>
    `<option value="${escapeHtml(optionValue(item))}">${escapeHtml(item.title)}</option>`).join('')}<option value="${FREE}">Keine Begründung passt</option>`;
}

/** Vorschläge und Auswahl. Ohne `outcome` folgt die Auswahl dem Feld `outcome` oder `ground` im selben Abschnitt. */
export function reasonPicker(preparation, key, event, { outcome = '', outcomes = null, required = false } = {}) {
  const target = targetOf(preparation, key);
  if (!target) return '';
  const shown = target.suggestions.filter((item) => item.event_code === event && (!outcome || item.outcome === outcome) && (!outcomes || outcomes.includes(item.outcome)));
  return `<div class="reason-picker" data-reason-picker data-key="${escapeHtml(key)}" data-event="${escapeHtml(event)}" data-outcome="${escapeHtml(outcome)}">
    ${factList(target.facts)}${questionList(target.questions)}
    ${shown.length ? `<p><strong>Vorschläge aus dem Katalog</strong>, keiner ist vorausgewählt</p><ul class="reason-suggestions">${shown.map((item) => `<li>
      <button type="button" class="filter" data-suggestion="${escapeHtml(optionValue(item))}" data-for="${escapeHtml(item.outcome)}">${escapeHtml(item.title)}</button>
      <span>${escapeHtml(`${favours[item.favour]}. ${item.why}`)}</span></li>`).join('')}</ul>` : ''}
    <label>Begründung aus dem Katalog <select name="${escapeHtml(`reason.${key}`)}" data-reason${required ? ' required' : ''}>${reasonOptions(preparation, key, event, outcome)}</select></label>
    <div data-reason-details></div></div>`;
}

export const fingerprintField = (preparation) => `<input type="hidden" name="preparation" value="${escapeHtml(preparation?.fingerprint)}">`;

/** Gewählte Begründung aus den Formularwerten, `null` ohne Wahl. */
export function readReason(form, key) {
  const name = `reason.${key}`, value = form.get(name);
  if (!value) return null;
  if (value === FREE) return { code: null, text: (form.get(`${name}.text`) ?? '').trim(), missing: (form.get(`${name}.missing`) ?? '').trim() };
  const at = value.lastIndexOf('@'), prefix = `${name}.field.`;
  return { code: value.slice(0, at), version: Number(value.slice(at + 1)),
    fields: Object.fromEntries([...form.entries()].filter(([entry]) => entry.startsWith(prefix)).map(([entry, text]) => [entry.slice(prefix.length), text.trim()])) };
}

/** Herkunft einer gespeicherten Begründung, für den internen Verlauf. */
export function basisText(basis) {
  if (!basis) return '';
  return basis.code ? `Katalog: ${basis.title}, Fassung ${basis.version}${basis.suggested ? ', war vorgeschlagen' : ''}` : 'Freitext, keine Begründung passte';
}

/** Hält Auswahl und Felder aktuell. `lookup` liefert die Aufbereitung zu einem Element. */
export function handleReasons(root, lookup) {
  const outcomeField = (picker) => picker.closest('[data-item], form').querySelector('select[name="outcome"], select[name="ground"]');
  const outcomeOf = (picker) => picker.dataset.outcome || outcomeField(picker)?.value || '';
  function fill(picker, value = '') {
    const { key, event } = picker.dataset, select = picker.querySelector('[data-reason]'), preparation = lookup(picker);
    select.innerHTML = reasonOptions(preparation, key, event, outcomeOf(picker));
    select.value = value;
    picker.querySelector('[data-reason-details]').innerHTML = reasonDetails(preparation, key, select.value);
  }
  root.addEventListener('change', (event) => {
    if (event.target.matches('[data-reason]')) {
      const picker = event.target.closest('[data-reason-picker]');
      picker.querySelector('[data-reason-details]').innerHTML = reasonDetails(lookup(picker), picker.dataset.key, event.target.value);
    } else if (event.target.matches('select[name="outcome"], select[name="ground"]')) {
      const picker = event.target.closest('[data-item], form')?.querySelector('[data-reason-picker]');
      if (picker) fill(picker);
    }
  });
  root.addEventListener('click', (event) => {
    const button = event.target.closest('[data-suggestion]');
    if (!button) return;
    const picker = button.closest('[data-reason-picker]'), field = outcomeField(picker);
    if (!picker.dataset.outcome && field) field.value = button.dataset.for;
    fill(picker, button.dataset.suggestion);
  });
}
