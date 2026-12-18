import { t, localize, el, send, listStatusText } from './ui.js';

// state -> [title, detail, color]
const STATES = {
  clear: ['popupClear', 'popupClearDetail', ''],
  named: ['popupNamed', 'popupNamedDetail', ''],
  trusted: ['popupTrusted', 'popupTrustedDetail', ''],
  caution: ['cautionTitle', '', 'amber'],
  listed: ['popupListed', 'popupListedDetail', 'red'],
  continued: ['popupListed', 'popupContinuedDetail', 'red'],
  blocked: ['popupListed', 'popupBlockedDetail', 'red'],
  unsupported: ['popupUnsupported', 'popupUnsupportedDetail', ''],
};

async function render(tab) {
  const res = await send({ type: 'popup:status', url: tab?.pendingUrl || tab?.url || '', tabId: tab?.id ?? -1 });
  if (!res) return;
  const { site } = res;
  const [title, detail, color] = STATES[site.state] || STATES.unsupported;
  document.getElementById('site').className = `site ${color}`;
  document.getElementById('state').textContent = t(title);
  document.getElementById('host').textContent = site.host || '';
  document.getElementById('detail').textContent = detail ? t(detail) : '';
  document.getElementById('detail').hidden = !detail;
  const signs = document.getElementById('signs');
  signs.replaceChildren(...(site.lines || []).map((text) => el('li', { text })));
  signs.hidden = !site.lines;
  document.getElementById('age').hidden = !site.canCheckAge;
  document.getElementById('check-age').hidden = Boolean(site.age);
  document.getElementById('age-text').textContent = site.age || t('checkAgeNote');
  document.getElementById('list').textContent = listStatusText(res.list);
}

async function main() {
  localize();
  document.getElementById('settings').addEventListener('click', () => chrome.runtime.openOptionsPage());
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const button = document.getElementById('check-age');
  button.addEventListener('click', async () => {
    button.disabled = true;
    const note = document.getElementById('age-text');
    note.textContent = t('checking');
    const res = await send({ type: 'popup:age', tabId: tab.id });
    button.disabled = false;
    await render(tab);
    if (!res?.ok) note.textContent = res?.age || t('ageUnknown');
  });
  await render(tab);
}

main();
