const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export async function mountCustomers(root) {
  root.innerHTML = '<h2>Gespeicherte Kunden</h2><p>Kunden werden bei der Antragserfassung zugeordnet.</p><div role="status">Wird geladen …</div>';
  const list = root.querySelector('[role="status"]');
  try {
    const response = await fetch('/api/customers');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Kunden konnten nicht geladen werden.');
    list.innerHTML = data.customers.length ? data.customers.map((c) => `
      <article class="application-card"><h3>${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)}</h3>
      <p>${escapeHtml(c.street)} ${escapeHtml(c.house_number)}, ${escapeHtml(c.postal_code)} ${escapeHtml(c.city)}</p>
      <p>${escapeHtml(c.email)} · Kunden-ID ${escapeHtml(c.id)}</p>
      <p>Policen: ${c.policy_ids.map(escapeHtml).join(', ') || 'Keine'}</p></article>`).join('')
      : '<p>Noch keine Kunden erfasst.</p>';
  } catch (error) { list.textContent = error.message; }
}
