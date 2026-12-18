import { t, localize, el, link, send, formatDate, formatNumber, relativeTime, listStatusText } from './ui.js';
import { PROJECT_URL } from '../lib/config.js';

/** One row per site, with a button that sends `type` for that site. */
function fill(id, sites, type, [added, action, label]) {
  const rows = document.getElementById(id);
  rows.replaceChildren(...sites.map(({ domain, addedAt }) => {
    const button = el('button', { cls: 'outline', text: t(action), attrs: { 'aria-label': t(label, domain) } });
    button.addEventListener('click', async () => {
      button.disabled = true;
      await send({ type, domain });
      render();
    });
    return el('li', {}, [
      el('div', {}, [el('div', { cls: 'domain', text: domain }), el('div', { cls: 'muted small', text: t(added, formatDate(addedAt)) })]),
      button,
    ]);
  }));
  rows.hidden = sites.length === 0;
}

async function render() {
  const res = await send({ type: 'settings:get' });
  if (!res) return;

  fill('exceptions', res.exceptions, 'settings:remove', ['exceptionsAdded', 'blockAgain', 'blockAgainLabel']);
  document.getElementById('exceptions-empty').hidden = res.exceptions.length > 0;
  fill('cautions', res.cautions, 'settings:trust', ['cautionsAdded', 'stopWarnings', 'stopWarningsLabel']);
  document.getElementById('cautions-section').hidden = res.cautions.length === 0;
  fill('trusted', res.trusted, 'settings:untrust', ['trustedAdded', 'warnAgain', 'warnAgainLabel']);
  document.getElementById('trusted-section').hidden = res.trusted.length === 0;

  const list = res.list;
  const source = document.getElementById('list-source');
  source.replaceChildren(link(list.homepage, list.name));
  document.getElementById('list-count').textContent = list.count ? formatNumber(list.count) : '–';
  document.getElementById('list-updated').textContent = list.modified ? `${formatDate(list.modified)} (${relativeTime(list.modified)})` : '–';
  document.getElementById('list-checked').textContent = list.lastSuccessAt ? relativeTime(list.lastSuccessAt) : t('never');
  // The facts above already say it all when the list is fine; only explain problems.
  document.getElementById('list-status').textContent = list.status === 'ok' ? '' : listStatusText(list);
}

async function main() {
  localize();
  document.getElementById('privacy-link').append(link(`${PROJECT_URL}/blob/main/PRIVACY.md`, t('privacyLink')));
  document.getElementById('test').addEventListener('click', () => send({ type: 'settings:test' }));
  const check = document.getElementById('check');
  const result = document.getElementById('check-result');
  check.addEventListener('click', async () => {
    check.disabled = true;
    result.textContent = t('checking');
    const res = await send({ type: 'settings:check' });
    result.textContent = res && res.ok ? t(`check_${res.status}`) : t('check_failed');
    check.disabled = false;
    render();
  });
  try {
    await render();
  } finally {
    // Shown only now, so nothing moves under the pointer while it loads.
    document.getElementById('main').hidden = false;
  }
}

main();
