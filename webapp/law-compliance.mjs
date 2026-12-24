function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
}

const resultLabels = { documented: 'Nachweis angegeben', missing: 'Nachweis fehlt', unknown: 'Ungeklärt' };

export async function mountAssessment(container) {
  container.innerHTML = '<div class="notice">Prüfkatalog wird geladen …</div>';
  try {
    const response = await fetch('/api/internal/law-compliance-reporting/rules');
    if (!response.ok) throw new Error('Prüfkatalog konnte nicht geladen werden.');
    const { rules } = await response.json();
    if (!container.isConnected) return;
    container.innerHTML = '<h2>Prozessprüfung</h2>' +
      '<p class="panel-copy">Beispielprüfung des Dokumentationsstands. Die Angaben ersetzen keine rechtliche Prüfung.</p>' +
      '<form class="assessment-form"><div class="form-grid">' +
      '<label>Prozessname<input name="process" required maxlength="200" placeholder="z. B. Schadenbearbeitung"></label>' +
      '<label>Rechtsraum<input name="jurisdiction" required maxlength="200" placeholder="z. B. Deutschland"></label>' +
      '<label>Vorgesehene Aufsicht<input name="authority" maxlength="200" placeholder="Optional"></label></div>' +
      '<h3>Prüfpunkte</h3>' + rules.map((rule) =>
        '<fieldset><legend>' + escapeHtml(rule.label) + '</legend><p>' + escapeHtml(rule.prompt) + '</p>' +
        '<div class="form-grid"><label>Angabe<select name="' + escapeHtml(rule.id) + '-status">' +
        '<option value="unknown">Ungeklärt</option><option value="yes">Ja</option><option value="no">Nein</option></select></label>' +
        '<label>Nachweisreferenz<input name="' + escapeHtml(rule.id) + '-reference" maxlength="300" placeholder="Dokument oder Fundstelle"></label></div></fieldset>'
      ).join('') + '<button class="primary-button" type="submit">Berichtsentwurf erstellen</button>' +
      '<p class="form-message" role="status"></p></form><div class="assessment-result"></div>';

    const form = container.querySelector('form');
    const message = container.querySelector('.form-message');
    const result = container.querySelector('.assessment-result');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const data = new FormData(form);
      const answers = Object.fromEntries(rules.map((rule) => [rule.id, {
        status: data.get(rule.id + '-status'),
        reference: data.get(rule.id + '-reference'),
      }]));
      message.textContent = 'Bericht wird erstellt …';
      result.replaceChildren();
      try {
        const response = await fetch('/api/internal/law-compliance-reporting/assessments', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ process: data.get('process'), jurisdiction: data.get('jurisdiction'), authority: data.get('authority'), answers }),
        });
        const report = await response.json();
        if (!response.ok) throw new Error(report.error || 'Bericht konnte nicht erstellt werden.');
        result.innerHTML = '<h3>Vorläufiger Bericht</h3><p>Fachliche Prüfung erforderlich.</p><ul>' +
          report.findings.map((finding) => '<li>' + escapeHtml(finding.label) + ' · ' +
            escapeHtml(resultLabels[finding.result] || finding.result) + '</li>').join('') +
          '</ul><button class="primary-button" type="button">Bericht als JSON herunterladen</button>';
        result.querySelector('button').addEventListener('click', () => {
          const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
          const url = URL.createObjectURL(blob);
          const link = document.createElement('a');
          link.href = url;
          link.download = 'prozessbericht-entwurf.json';
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        });
        message.textContent = 'Berichtsentwurf erstellt.';
      } catch (error) {
        message.textContent = error.message || 'Bericht konnte nicht erstellt werden.';
      }
    });
  } catch (error) {
    if (container.isConnected) container.innerHTML = '<p class="notice">' + escapeHtml(error.message) + '</p>';
  }
}
