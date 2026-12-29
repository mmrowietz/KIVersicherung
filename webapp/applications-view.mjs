import { reasonSelect } from './termination-reasons.mjs';
import { mountOffers } from './internal-workspace/offers.mjs';
import { frequencyLabels, frequencySelect } from './payment-terms.mjs';
import { today } from './shared/dates.mjs';
import { applicationState, customerQuestion, isCustomer, letterList, submissionText } from './shared/application-confirmation.mjs';
import { withdrawalList } from './shared/withdrawal.mjs';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

function customerFields(withPostal = false) {
  return `
    <label>Vorname <input name="first_name" required maxlength="160"></label>
    <label>Nachname <input name="last_name" required maxlength="160"></label>
    <label>Straße <input name="street" required maxlength="160"></label>
    <label>Hausnummer <input name="house_number" required maxlength="160"></label>
    ${withPostal ? '<label>Postleitzahl <input name="postal_code" pattern="[0-9]{5}" maxlength="5" required></label>' : ''}
    <label>Ort <input name="city" required maxlength="160"></label>
    <label>E-Mail <input name="email" type="email" required maxlength="160"></label>`;
}

function customerData(form) {
  return Object.fromEntries(['first_name', 'last_name', 'street', 'house_number', 'postal_code', 'city', 'email']
    .map((key) => [key, form.get(key)]));
}

async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

const matchLabels = { exact: 'Volltreffer', historical: 'früherer Stand', conflict: 'Geburtsdatum weicht ab', partial: 'teilweise gleich' };

export function mountApplications(root) {
  root.innerHTML = `
    <div class="page-heading"><div class="eyebrow">Lokale Demo · Privathaftpflicht</div>
      <h1>Neuanträge und Verträge</h1>
      <p>Antrag erfassen. Regeln entscheiden sofort und erstellen den Vertrag. Es entsteht kein rechtsverbindlicher Versicherungsschutz.</p>
    </div>
    <section class="detail-panel"><h2>Neuen Antrag erfassen</h2>
      <form id="application-form" class="application-form">
        ${customerFields()}
        <label>Postleitzahl <input name="postal_code" pattern="[0-9]{5}" maxlength="5" value="10115" required></label>
        <label>Geburtsdatum der ersten Person <input name="birth_date" type="date" required></label>
        <label>Familienstand <select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
        <label>Kinder <input name="children" type="number" min="0" max="10" value="0" required></label>
        <label>Gewünschter Versicherungsbeginn <input name="effective_at" type="date" value="${today()}" min="${today()}" required></label>
        <label>Vertragsende, exklusiv (optional) <input name="effective_until" type="date"
          aria-describedby="term-note"></label>
        <p id="term-note" class="scope-note">Ein befristeter Vertrag verlängert sich danach um jeweils ein Jahr, sofern er nicht gekündigt wird. Annahmeregeln und Beitrag werden vorher erneut geprüft.</p>
        ${frequencySelect()}
        ${customerQuestion()}
        <button type="submit" class="primary-button">Antrag erfassen und Beitrag speichern</button>
      </form>
    </section>
    <section class="detail-panel" id="offers-view"></section>
    <section class="detail-panel"><h2>Widerrufserklärungen</h2><div id="withdrawal-list"></div></section>
    <p id="application-message" role="status" aria-live="polite"></p>
    <section class="detail-panel"><h2>Erfasste Anträge und Policen</h2><div id="application-list"></div></section>`;
  const message = root.querySelector('#application-message');
  const list = root.querySelector('#application-list');
  const showError = (error) => { message.textContent = error.message; };
  async function refresh() {
    const { applications } = await request('/api/internal/applications');
    const { versions } = await request('/api/internal/products/versions');
    root.querySelector('#withdrawal-list').innerHTML = withdrawalList(await request('/api/internal/withdrawals'));
    list.innerHTML = applications.length ? applications.map((a) => `
      <article class="application-card">
        <h3>${a.policy_id ? 'Police' : 'Antrag'} · ${escapeHtml(a.policy_id || a.id)}</h3>
        <p>Erfasst: ${escapeHtml(a.recorded_at)} · Beginn: ${escapeHtml(a.effective_at)} · Ende: ${escapeHtml(a.effective_until ?? 'offen')}</p>
        <p>${escapeHtml(a.inputs.postal_code)} · Alter ${escapeHtml(a.inputs.age)} · ${escapeHtml(a.inputs.family)} · Kinder ${escapeHtml(a.inputs.children)}</p>
        <p>Tarif ${escapeHtml(a.quote.version)} · ${escapeHtml(a.quote.premium)} EUR / Jahr · Zahlweise ${escapeHtml(frequencyLabels[a.payment_frequency] ?? a.payment_frequency)}</p>
        ${versions.filter((v) => v.product === a.quote.product && v.version === a.quote.version).map((v) => `
          <p>Produktfristen · Widerruf ${escapeHtml(v.termination_terms.application_withdrawal_days)} Tage ab Zugang von Versicherungsschein und Belehrung ·
          Stornovorfrist ${escapeHtml(v.termination_terms.cancellation_notice_days)} Tage, ${escapeHtml(v.cancellation_rule)} ·
          Rückdatierung bis ${escapeHtml(v.termination_terms.cancellation_backdating_days)} Tage</p>`).join('')}
        <p>Kunde: ${a.customer ? escapeHtml(a.customer.first_name + ' ' + a.customer.last_name) : 'Noch nicht zugeordnet'}</p>
        <p>Status: ${escapeHtml(applicationState(a.status))} · ${escapeHtml(a.reason ?? '')}</p>
        <button type="button" class="primary-button" data-decisions="${escapeHtml(a.id)}">Prüfhistorie anzeigen</button>
        <button type="button" class="primary-button" data-calculations="${escapeHtml(a.id)}">Berechnungen anzeigen</button>
        <button type="button" class="primary-button" data-terminations="${escapeHtml(a.id)}">Fristprüfungen anzeigen</button>
        <button type="button" class="primary-button" data-letters="${escapeHtml(a.id)}">Schreiben anzeigen</button>
        <pre class="application-decisions"></pre><div class="application-letters"></div>
        ${a.possible_duplicate ? '<p class="scope-note">Möglicherweise doppelter Kunde: Bei der Neuanlage gab es ähnliche Kunden.</p>' : ''}
        ${['submitted', 'accepted', 'issued', 'identity_review', 'start_confirmation'].includes(a.status) ? `
          <details><summary>Widerruf erfassen</summary>
            <form data-revoke="${escapeHtml(a.id)}" class="application-form">
              ${reasonSelect(versions.find((v) => v.product === a.quote.product && v.version === a.quote.version), 'withdrawal')}
              <button class="primary-button">Widerruf prüfen und erfassen</button>
            </form>
          </details>` : ''}
        ${a.status === 'identity_review' ? `
          <button type="button" class="primary-button" data-identity="${escapeHtml(a.id)}">Identität prüfen</button>
          <div class="identity-review"></div>
        ` : ['revoked', 'expired'].includes(a.status) ? '' : a.status === 'submitted' ? `
          <p class="scope-note">Der automatische Abschluss ist angehalten.</p>
          <button type="button" class="primary-button" data-issue="${escapeHtml(a.id)}">Antrag prüfen und abschließen</button>` : !a.customer_id ? `
          <form data-assign="${escapeHtml(a.id)}" class="application-form">
            ${customerFields(true)}
            <button type="submit" class="primary-button">Altkunden zuordnen</button>
          </form>
        ` : a.policy_id ? `
          <form data-policy="${escapeHtml(a.policy_id)}" class="application-form">
            <label>Storno wirksam ab <input name="effective_at" type="date" value="${today(
              versions.find((v) => v.product === a.quote.product && v.version === a.quote.version)?.termination_terms.cancellation_notice_days ?? 0
            )}" required></label>
            ${reasonSelect(versions.find((v) => v.product === a.quote.product && v.version === a.quote.version), 'cancellation')}
            <button type="submit" class="primary-button">Storno erfassen / korrigieren</button>
          </form>
          <details><summary>Familienstand oder Kinderzahl ändern</summary>
            <form data-endorsement="${escapeHtml(a.policy_id)}" class="application-form">
              <label>Familienstand <select name="family"><option value="">Unverändert</option>
                <option value="Single">Single</option><option value="Couple">Paar</option></select></label>
              <label>Kinderzahl (optional) <input name="children" type="number" min="0" max="10"></label>
              <label>Wirksam ab <input name="effective_at" type="date" value="${today()}" required></label>
              <label>Begründung <input name="reason" required maxlength="500"></label>
              <button class="primary-button">Vertragsänderung speichern</button>
            </form>
          </details>
          <button type="button" class="primary-button" data-changes="${escapeHtml(a.policy_id)}">Änderungen und Preisentscheidungen</button>
          <form data-view="${escapeHtml(a.policy_id)}" class="application-form">
            <label>Wirksamkeitsdatum <input name="effective_at" type="date" value="${today()}" required></label>
            <label>Kenntniszeitpunkt (ISO mit Zeitzone, optional) <input name="known_at" placeholder="2026-01-01T12:00:00Z"></label>
            <button type="submit" class="primary-button">Vertragsstand anzeigen</button>
          </form>
          <button type="button" class="primary-button" data-history="${escapeHtml(a.policy_id)}">Historie anzeigen</button>
          <button type="button" class="primary-button" data-intervals="${escapeHtml(a.policy_id)}">Gültigkeitsintervalle anzeigen</button>
          <button type="button" class="primary-button" data-withdraw="${escapeHtml(a.policy_id)}">Stornoänderung zurücknehmen</button>
          <div class="application-intervals"></div>
          <pre class="application-result"></pre>
        ` : a.status !== 'accepted' ? '' : `<button type="button" class="primary-button" data-issue="${escapeHtml(a.id)}">Police erstellen</button>`}
      </article>`).join('') : '<p>Noch keine Anträge erfasst.</p>';
  }
  root.querySelector('#application-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    try {
      await request('/api/internal/applications', { inputs: { postal_code: f.get('postal_code'), birth_date: f.get('birth_date'),
        family: f.get('family'), children: Number(f.get('children')) }, customer: customerData(f),
        effective_at: f.get('effective_at'), effective_until: f.get('effective_until') || null,
        payment_frequency: f.get('payment_frequency'), existing_customer: isCustomer(f),
      })
        .then((result) => { message.textContent = submissionText(result); });
      await refresh();
    } catch (error) { showError(error); }
  });
  list.addEventListener('click', async (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    try {
      if (button.dataset.issue) {
        message.textContent = submissionText(await request('/api/internal/applications/' + button.dataset.issue + '/issue', {}));
        await refresh();
      } else if (button.dataset.identity) {
        const data = await request('/api/internal/applications/' + button.dataset.identity + '/identity');
        button.closest('article').querySelector('.identity-review').innerHTML = `
          <p>Erfasst: ${Object.values(data.submitted).filter(Boolean).map(escapeHtml).join(' · ')}</p>
          <form data-resolve="${escapeHtml(button.dataset.identity)}" class="application-form">
            <label>Interne Kundenzuordnung <select name="candidate_index" required>
              <option value="">Bitte auswählen</option>
              ${data.candidates.map((c) => `<option value="${escapeHtml(c.candidate_index)}">${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)} · ${escapeHtml(c.street)} ${escapeHtml(c.house_number)} · ${escapeHtml(c.email)} · geb. ${escapeHtml(c.birth_date || 'unbekannt')} · ${escapeHtml(matchLabels[c.match_kind] || c.match_kind)}</option>`).join('')}
              <option value="new">Eigenständigen Kunden anlegen</option>
            </select></label>
            <button class="primary-button">Entscheidung speichern</button>
          </form>`;
      } else if (button.dataset.letters) {
        const data = await request('/api/internal/applications/' + button.dataset.letters + '/letters');
        button.closest('article').querySelector('.application-letters').innerHTML = letterList(data.letters);
      } else if (button.dataset.decisions) {
        const data = await request('/api/internal/applications/' + button.dataset.decisions + '/decisions');
        button.closest('article').querySelector('.application-decisions').textContent = JSON.stringify(data.decisions, null, 2);
      } else if (button.dataset.calculations) {
        const data = await request('/api/internal/applications/' + button.dataset.calculations + '/calculations');
        button.closest('article').querySelector('.application-decisions').textContent = JSON.stringify(data.calculations, null, 2);
      } else if (button.dataset.terminations) {
        const data = await request('/api/internal/applications/' + button.dataset.terminations + '/terminations');
        button.closest('article').querySelector('.application-decisions').textContent = JSON.stringify(data.terminations, null, 2);
      } else if (button.dataset.history) {
        const data = await request('/api/internal/policies/' + button.dataset.history + '/history');
        button.closest('article').querySelector('.application-result').textContent = JSON.stringify(data.versions, null, 2);
      } else if (button.dataset.changes) {
        const data = await request('/api/internal/policies/' + button.dataset.changes + '/changes');
        button.closest('article').querySelector('.application-result').textContent = JSON.stringify(data, null, 2);
      } else if (button.dataset.intervals) {
        const { intervals } = await request('/api/internal/policies/' + button.dataset.intervals + '/intervals');
        button.closest('article').querySelector('.application-intervals').innerHTML = `
          <p>Bis-Daten sind exklusiv. Offene Enden erscheinen als ∞.</p>
          <table><thead><tr><th>Stand</th><th>Entstanden durch</th><th>Technisch von (UTC)</th><th>Technisch bis (UTC)</th>
          <th>Fachlich von</th><th>Fachlich bis</th></tr></thead><tbody>
          ${intervals.map((i) => `<tr><td>${escapeHtml(i.snapshot.status)}</td><td>${escapeHtml(i.change_label)}</td>
          <td>${escapeHtml(i.technical_valid_from)}</td><td>${escapeHtml(i.technical_valid_to ?? '∞')}</td>
          <td>${escapeHtml(i.business_valid_from)}</td><td>${escapeHtml(i.business_valid_to ?? '∞')}</td></tr>`).join('')}
          </tbody></table>`;
      } else if (button.dataset.withdraw) {
        await request('/api/internal/policies/' + button.dataset.withdraw + '/withdraw-cancellation', {});
        message.textContent = 'Stornoänderung zurückgenommen.';
        await refresh();
      }
    } catch (error) { showError(error); }
  });
  list.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target;
    const f = new FormData(form);
    try {
      if (form.dataset.revoke) {
        const result = await request('/api/internal/applications/' + form.dataset.revoke + '/revoke', { reason: f.get('reason') });
        message.textContent = result.reason;
        await refresh();
      } else if (form.dataset.resolve) {
        const result = await request('/api/internal/applications/' + form.dataset.resolve + '/identity', {
          candidate_index: f.get('candidate_index') === 'new' ? null : Number(f.get('candidate_index')),
          create_new: f.get('candidate_index') === 'new'
        });
        message.textContent = submissionText(result);
        await refresh();
      } else if (form.dataset.assign) {
        await request('/api/internal/applications/' + form.dataset.assign + '/customer', {
          customer: customerData(f)
        });
        message.textContent = 'Kunde zugeordnet.';
        await refresh();
      } else if (form.dataset.policy) {
        await request('/api/internal/policies/' + form.dataset.policy + '/cancel', { effective_at: f.get('effective_at'), reason: f.get('reason') });
        message.textContent = 'Stornostand gespeichert.';
        await refresh();
      } else if (form.dataset.endorsement) {
        const changes = {};
        if (f.get('family')) changes.family = f.get('family');
        if (f.get('children') !== '') changes.children = Number(f.get('children'));
        if (!Object.keys(changes).length) throw new Error('Bitte eine Änderung angeben.');
        await request('/api/internal/policies/' + form.dataset.endorsement + '/changes', {
          changes, effective_at: f.get('effective_at'), reason: f.get('reason')
        });
        message.textContent = 'Vertragsänderung gespeichert.';
        await refresh();
      } else if (form.dataset.view) {
        const query = new URLSearchParams({ effective_at: f.get('effective_at') });
        if (f.get('known_at')) query.set('known_at', f.get('known_at'));
        const data = await request('/api/internal/policies/' + form.dataset.view + '/at?' + query);
        form.closest('article').querySelector('.application-result').textContent =
          data.policy ? JSON.stringify(data.policy, null, 2) : 'Zu diesem Zeitpunkt kein wirksamer Vertragsstand.';
      }
    } catch (error) { showError(error); }
  });
  refresh().catch(showError);
  mountOffers(root.querySelector('#offers-view'), refresh);
}
