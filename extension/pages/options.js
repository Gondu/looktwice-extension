import { t, localize, el, link, send, formatDate, formatNumber, relativeTime, listStatusText } from './ui.js';
import { PROJECT_URL } from '../lib/config.js';

async function render() {
  const res = await send({ type: 'settings:get' });
  if (!res) return;

  const rows = document.getElementById('exceptions');
  rows.replaceChildren();
  for (const { domain, addedAt } of res.exceptions) {
    const button = el('button', { cls: 'outline', text: t('blockAgain'), attrs: { 'aria-label': t('blockAgainLabel', domain) } });
    button.addEventListener('click', async () => {
      button.disabled = true;
      await send({ type: 'settings:remove', domain });
      render();
    });
    rows.append(el('li', {}, [
      el('div', {}, [el('div', { cls: 'domain', text: domain }), el('div', { cls: 'muted small', text: t('exceptionsAdded', formatDate(addedAt)) })]),
      button,
    ]));
  }
  rows.hidden = res.exceptions.length === 0;
  document.getElementById('exceptions-empty').hidden = res.exceptions.length > 0;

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
  await render();
}

main();
