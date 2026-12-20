export async function mountProductRules(root) {
  root.innerHTML = '<h2>Annahmeregeln der Produktversionen</h2><p role="status">Wird geladen …</p>';
  const content = root.querySelector('[role="status"]');
  try {
    const response = await fetch('/api/products/versions');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Produktregeln konnten nicht geladen werden.');
    content.replaceChildren();
    for (const product of data.versions) {
      const rules = product.acceptance_rules;
      const title = document.createElement('h3');
      title.textContent = product.name + ' · ' + product.version + ' · ' + rules.version +
        (product.new_business ? ' · Neuanträge' : ' · Altbestand');
      const summary = document.createElement('p');
      summary.textContent = 'Sparte: ' + rules.line_id + ' · Höchstens ' + rules.max_active_contracts + ' aktive Verträge';
      const list = document.createElement('ol');
      for (const rule of rules.rules) {
        const item = document.createElement('li');
        item.textContent = [rule.id, rule.field, rule.operator, rule.value, rule.outcome, rule.reason].join(' · ');
        list.append(item);
      }
      const fallback = document.createElement('p');
      fallback.textContent = 'Standardentscheidung: ' + rules.default_outcome + ' · ' + rules.default_reason;
      content.append(title, summary, list, fallback);
    }
  } catch (error) { content.textContent = error.message; }
}
