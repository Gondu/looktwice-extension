import { t, localize, link, send } from './ui.js';
import { PROJECT_URL } from '../lib/config.js';

const REASONS = ['list-old', 'list-unreachable', 'access-lost'];

function main() {
  localize();
  const reason = new URLSearchParams(location.search).get('reason');
  if (!REASONS.includes(reason)) return;
  const key = reason.replace(/-/g, '_');
  document.getElementById('heading').textContent = t(`notice_${key}_heading`);
  document.getElementById('text').textContent = t(`notice_${key}_text`);
  document.getElementById('project').append(link(PROJECT_URL, t('noticeProject')));
  if (reason === 'access-lost') {
    const button = document.getElementById('extensions');
    button.hidden = false;
    button.addEventListener('click', () => send({ type: 'notice:open-extensions' }));
  }
}

main();
