export function mountDemoTariff(panel, { publicChannel = false, product, version, onResult } = {}) {
  panel.innerHTML = '<div class="eyebrow">Fiktiver Tarif</div><h2>Beitrag berechnen</h2>' +
    '<p class="panel-copy">Beispiel für die Antragsstrecke. Alle Faktoren und Leistungen sind fiktiv.</p>' +
    '<form class="assessment-form"><div class="form-grid">' +
    '<label>Postleitzahl<input name="postal_code" pattern="[0-9]{5}" maxlength="5" required placeholder="10115"></label>' +
    '<label>Geburtsdatum<input name="birth_date" type="date" required></label>' +
    '<label>Familienstand<select name="family"><option>Single</option><option>Couple</option></select></label>' +
    '<label>Anzahl der Kinder<input name="children" type="number" min="0" max="10" step="1" value="0" required></label>' +
    '</div><p class="panel-copy">Bei Paaren verwendet die Demo das Alter der zuerst erfassten Person.</p>' +
    '<button class="primary-button" type="submit">Beitrag berechnen</button><p class="form-message" role="status"></p></form>';
  const form = panel.querySelector('form');
  const message = panel.querySelector('.form-message');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    message.textContent = 'Berechnung läuft …';
    try {
      const inputs = { postal_code: data.get('postal_code'), birth_date: data.get('birth_date'),
        family: data.get('family'), children: Number(data.get('children')) };
      const response = await fetch(publicChannel && product && version ? '/api/public/products/quote' :
        publicChannel ? '/api/public/products/demo/premium' : '/api/internal/products/demo/premium', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(publicChannel && product && version ? { product, version, inputs } : inputs),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      const amount = new Intl.NumberFormat('de-DE', { style: 'currency', currency: result.currency }).format(Number(result.premium));
      message.textContent = amount + ' pro Jahr · Tarif ' + result.version;
      onResult?.(inputs);
    } catch (error) {
      message.textContent = error.message || 'Berechnung fehlgeschlagen.';
    }
  });
}
