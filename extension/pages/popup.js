import { t, localize, send, listStatusText } from './ui.js';

const STATES = {
  clear: ['popupClear', 'popupClearDetail', false],
  listed: ['popupListed', 'popupListedDetail', true],
  continued: ['popupListed', 'popupContinuedDetail', true],
  blocked: ['popupListed', 'popupBlockedDetail', true],
  unsupported: ['popupUnsupported', 'popupUnsupportedDetail', false],
};

async function main() {
  localize();
  document.getElementById('settings').addEventListener('click', () => chrome.runtime.openOptionsPage());
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const res = await send({ type: 'popup:status', url: (tab && (tab.pendingUrl || tab.url)) || '' });
  if (!res) return;
  const [title, detail, red] = STATES[res.site.state] || STATES.unsupported;
  document.getElementById('site').classList.toggle('red', red);
  document.getElementById('state').textContent = t(title);
  document.getElementById('host').textContent = res.site.host || '';
  document.getElementById('detail').textContent = t(detail);
  document.getElementById('list').textContent = listStatusText(res.list);
}

main();
