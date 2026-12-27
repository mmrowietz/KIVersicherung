/** Einwilligung in die Sofortbearbeitung durch KI: Hinweistext, Einstellung im Portal, Wahl je Schaden und interne Ansicht. */
import { escapeHtml, request } from './claims.mjs';
import { dayOf } from './dates.mjs';
import { infoButton } from './info.mjs';

const OWN = '/api/customer/instant-decision';
const TITLE = 'Sofortbearbeitung durch KI';

/** Die wesentlichen Angaben stehen sichtbar, das „i“ enthält nur Einzelheiten. */
const noticeText = (notice) => `<div class="consent-notice" data-element="portal.info.instant_decision">${notice.summary.map((line) => `<p>${escapeHtml(line)}</p>`).join('')}</div>`;
const details = (notice) => infoButton(TITLE, notice.details);
const outdatedNote = (state) => state.outdated ? '<p>Der Hinweistext hat sich geändert. Ihre frühere Einwilligung gilt deshalb nicht mehr.</p>' : '';

export function ownSetting(consent) {
  const { granted, notice } = consent;
  return `${noticeText(notice)}${outdatedNote(consent)}
    <div class="setting-row"><label class="setting-switch"><input type="checkbox" role="switch" data-element="portal.profile.instant_decision" data-instant${granted ? ' checked' : ''}> Künftige Schäden sofort durch eine KI entscheiden lassen</label>${details(notice)}</div>
    <p class="scope-note">${granted ? `Eingeschaltet seit ${escapeHtml(dayOf(consent.since))}. Schalten Sie aus, endet die Einwilligung auch für alle gemeldeten Schäden.` : 'Ausgeschaltet. Bei einer Meldung können Sie auch nur für diesen einen Schaden einwilligen.'}</p>`;
}

/** Auswahl im Meldeformular. Sie ist nie vorbelegt. Mit eingeschalteter Einstellung lässt sich der Schaden ausnehmen. */
export function reportChoice(consent) {
  if (!consent) return '';
  if (consent.granted) return `<fieldset class="consent-choice"><legend>${TITLE}</legend><p>Sie haben unter „Meine Daten“ eingewilligt. Das gilt auch für diesen Schaden. Zurzeit entscheidet noch eine Person.</p>
    <div class="setting-row"><label><input type="checkbox" name="instant_exclude" data-element="portal.claim.instant_exclude"> Über diesen Schaden soll nur eine Person entscheiden</label>${details(consent.notice)}</div></fieldset>`;
  return `<fieldset class="consent-choice"><legend>${TITLE} (freiwillig)</legend>${noticeText(consent.notice)}
    <input type="hidden" name="notice_version" value="${escapeHtml(consent.notice.version)}">
    <div class="setting-row"><label><input type="checkbox" name="instant_decision" data-element="portal.claim.instant_decision"> Ich willige ein, dass eine KI ohne eine Person über diesen Schaden entscheidet</label>${details(consent.notice)}</div></fieldset>`;
}

/** Ohne Auswahlfeld im Formular bleibt die Meldung unverändert. */
export function reportChoiceBody(form) {
  if (form.get('instant_exclude')) return { instant_decision: false };
  if (form.get('instant_decision')) return { instant_decision: true, notice_version: form.get('notice_version') };
  return form.get('notice_version') ? { instant_decision: false } : {};
}

/** Stand und Wahl an einem gemeldeten Schaden. Der Widerruf bleibt immer möglich. */
export function claimChoice(claim, consent) {
  const state = claim.instant_decision;
  if (!state || !consent || !(state.granted || state.available)) return '';
  if (state.granted) return `<form data-element="portal.claim.instant_withdrawal_form" class="application-form" data-claim="instant-decision/withdraw"><p>Sie haben am ${escapeHtml(dayOf(state.since))} in die ${TITLE} eingewilligt. Zurzeit entscheidet noch eine Person.</p>
    <button class="filter">Einwilligung zurücknehmen</button></form>`;
  return `<details><summary>${TITLE} (freiwillig)</summary>${noticeText(consent.notice)}${outdatedNote(state)}${details(consent.notice)}
    <form data-element="portal.claim.instant_consent_form" class="application-form" data-claim="instant-decision/grant"><button class="filter">Für diesen Schaden einwilligen</button></form></details>`;
}

export const claimChoiceBody = (action, consent) => action.endsWith('/grant') ? { granted: true, notice_version: consent.notice.version } : { granted: false };

export const loadConsent = async () => (await request(OWN)).consent;

export function mountInstantDecision(root) {
  root.innerHTML = '<div data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  let consent;
  const show = (loaded) => { consent = loaded; place.innerHTML = ownSetting(consent); };
  place.addEventListener('change', async (event) => {
    const box = event.target.closest('[data-instant]');
    if (!box) return;
    box.disabled = true;
    try {
      show((await request(OWN, box.checked ? { granted: true, notice_version: consent.notice.version } : { granted: false })).consent);
      status.textContent = consent.granted ? 'Einwilligung gespeichert.' : 'Einwilligung zurückgenommen.';
    } catch (error) { show(consent); status.textContent = error.message; }
    place.querySelector('[data-instant]').focus();
  });
  loadConsent().then(show).catch((error) => { status.textContent = error.message; });
}

/** Interne Ansicht eines Schadens. */
export const claimConsentText = (state) => state?.granted ? `Der Kunde hat am ${dayOf(state.since)} in die ${TITLE} eingewilligt. Sie ist noch nicht in Betrieb, bitte entscheiden Sie wie bisher.` : '';

export function staffConsent({ granted, claims, changes }) {
  return `<p>${granted ? 'Der Kunde hat allgemein eingewilligt.' : 'Keine allgemeine Einwilligung.'} Schäden mit Einwilligung: ${Number(claims)}.</p>
    ${changes.length ? `<h4>Änderungen</h4><ul>${changes.map((item) => `<li>${escapeHtml([dayOf(item.recorded_at), item.granted ? 'eingewilligt' : 'zurückgenommen', item.claim_number ?? 'allgemein',
    item.channel === 'portal' ? 'vom Kunden im Portal' : `erfasst von ${item.recorded_by}: ${item.reason}`].join(' · '))}</li>`).join('')}</ul>` : ''}
    <p>Einwilligen kann nur der Kunde selbst im Portal.</p>
    ${granted || claims ? '<form class="application-form" data-consent-withdrawal><label>Begründung <input name="reason" required maxlength="200" placeholder="etwa: Anruf des Kunden"></label><button class="primary-button">Widerruf erfassen</button></form>' : ''}`;
}
