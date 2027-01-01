/** Vertrag übernehmen im Portal: eigene Übernahmen ansehen und zurückziehen, eine Einladung annehmen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { mountInvitee } from '../shared/transfer.mjs';

const BASE = '/api/customer/transfers';

export function incomingList({ transfers }) {
  return transfers.length ? `<ul>${transfers.map((item) => `<li>Police ${escapeHtml(item.contract_number)} · ${escapeHtml(item.state_label)}${
    item.takes_effect ? ` · wirksam ab ${escapeHtml(item.takes_effect)}` : ''}${['consented', 'referred', 'rejected'].includes(item.state)
    ? ` <button data-element="portal.transfer.revoke" type="button" class="filter" data-revoke="${escapeHtml(item.reference)}">Zurücktreten</button>` : ''}</li>`).join('')}</ul>` : '';
}

export async function mountOwnTransfers(root) {
  root.innerHTML = '<div data-list></div><div data-invitee></div><p role="status" data-list-message></p>';
  const list = root.querySelector('[data-list]'), message = root.querySelector('[data-list-message]');
  mountInvitee(root.querySelector('[data-invitee]'), { base: BASE, withPerson: false });
  list.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-revoke]');
    if (!button) return;
    button.disabled = true;
    try { list.innerHTML = incomingList(await request(`${BASE}/${encodeURIComponent(button.dataset.revoke)}/withdraw`, {})); }
    catch (error) { message.textContent = error.message; button.disabled = false; }
  });
  try { list.innerHTML = incomingList(await request(BASE)); } catch (error) { message.textContent = error.message; }
}
