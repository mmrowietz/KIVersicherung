import { mountDemoTariff } from '../demo-tariff.mjs';

export function renderPublic(root, page) {
  if (page === 'produkte') {
    root.innerHTML = '<div class="page-heading"><div class="eyebrow">Versicherungsprodukte</div><h1>Privathaftpflicht</h1>' +
      '<p>Fiktives Produkt für Einzelpersonen, Paare und deren Kinder.</p></div>' +
      '<section class="detail-panel" id="tariff"></section><a class="primary-button" href="#/antrag">Antrag stellen</a>';
    mountDemoTariff(root.querySelector('#tariff'), { publicChannel: true });
    return;
  }
  if (page === 'antrag') {
    root.innerHTML = `<div class="page-heading"><div class="eyebrow">Privathaftpflicht</div><h1>Neuen Antrag stellen</h1>
      <p>Die lokale Demo speichert einen Antrag zur fachlichen Prüfung.</p></div>
      <section class="detail-panel"><form class="application-form" id="public-application">
        ${[['first_name','Vorname'],['last_name','Nachname'],['street','Straße'],['house_number','Hausnummer'],
          ['postal_code','Postleitzahl'],['city','Ort'],['email','E-Mail']].map(([key,label]) =>
          `<label>${label}<input name="${key}" required maxlength="160" ${key === 'email' ? 'type="email"' : ''}></label>`).join('')}
        <label>Alter<input name="age" type="number" min="18" max="100" required></label>
        <label>Familienstand<select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
        <label>Kinder<input name="children" type="number" min="0" max="10" value="0" required></label>
        <label>Versicherungsbeginn<input name="effective_at" type="date" required></label>
        <button class="primary-button">Antrag einreichen</button>
      </form><p role="status" id="public-result"></p></section>`;
    const form = root.querySelector('form'), result = root.querySelector('#public-result');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const f = new FormData(form);
      const customer = Object.fromEntries(['first_name','last_name','street','house_number','postal_code','city','email'].map(k => [k, f.get(k)]));
      try {
        const response = await fetch('/api/public/applications', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ customer, effective_at: f.get('effective_at'), inputs: { postal_code: customer.postal_code,
            age: Number(f.get('age')), family: f.get('family'), children: Number(f.get('children')) } }) });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error);
        result.textContent = 'Antrag gespeichert · ' + data.id + ' · ' + data.status;
      } catch (error) { result.textContent = error.message; }
    });
    return;
  }
  if (page === 'start') {
    root.innerHTML = '<section class="intro-banner"><div><div class="banner-label">KI Versicherung</div>' +
      '<h1>Versicherung für Ihren Alltag</h1><p>Entdecken Sie unsere beispielhafte Privathaftpflicht und berechnen Sie Ihren Beitrag.</p>' +
      '<a class="primary-button" href="#/produkte">Produkt entdecken</a></div></section>' +
      '<section class="detail-panel"><h2>Privathaftpflicht</h2><p>Schutz für Einzelpersonen, Paare und deren Kinder.</p>' +
      '<a class="back-link" href="#/antrag">Neuen Antrag stellen →</a></section>';
    return;
  }
  root.innerHTML = '<p>Seite nicht gefunden.</p><a href="/">Zur Startseite</a>';
}
