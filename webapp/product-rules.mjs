import { productPath } from './shared/product-navigation.mjs';

export async function mountProductRules(root) {
  root.innerHTML = '<h2>Produktregeln</h2><p role="status">Wird geladen …</p>';
  const content = root.querySelector('[role="status"]');
  try {
    const [catalogResponse, rulesResponse] = await Promise.all([
      fetch('/api/internal/product-catalog'), fetch('/api/internal/products/versions')
    ]);
    const catalog = await catalogResponse.json(), data = await rulesResponse.json();
    if (!catalogResponse.ok || !rulesResponse.ok) throw new Error('Produktregeln konnten nicht geladen werden.');
    content.replaceChildren();
    for (const line of catalog.lines) {
      const lineSection = document.createElement('section');
      const heading = document.createElement('h3');
      heading.textContent = line.name;
      lineSection.append(heading);
      for (const product of line.products) {
        const name = document.createElement('h4');
        name.textContent = product.name;
        lineSection.append(name);
        for (const version of product.versions) {
          const rules = data.versions.find(v => v.product === product.id && v.version === version.version)?.acceptance_rules;
          const details = document.createElement('details');
          const summary = document.createElement('summary');
          summary.textContent = version.version + (version.new_business ? ' · Neuanträge' : ' · Altbestand');
          details.append(summary);
          if (rules) {
            const limit = document.createElement('p');
            limit.textContent = 'Höchstens ' + rules.max_active_contracts + ' aktive Verträge';
            const list = document.createElement('ol');
            for (const rule of rules.rules) {
              const item = document.createElement('li');
              item.textContent = [rule.field, rule.operator, rule.value, rule.outcome, rule.reason].join(' · ');
              list.append(item);
            }
            const fallback = document.createElement('p');
            fallback.textContent = 'Standardentscheidung: ' + rules.default_outcome + ' · ' + rules.default_reason;
            details.append(limit, list, fallback);
          }
          const link = document.createElement('a');
          link.href = '/technik' + productPath([line.id, product.id, version.version]);
          link.textContent = 'Produktversion im technischen Katalog öffnen';
          details.append(link);
          lineSection.append(details);
        }
      }
      content.append(lineSection);
    }
  } catch (error) { content.textContent = error.message; }
}
