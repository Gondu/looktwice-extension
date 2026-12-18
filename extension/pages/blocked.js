import { t, localize, el, link, send, formatDate } from './ui.js';

// Refuse to show inside a frame, so no other page can embed or cover it.
if (window.top !== window) {
  document.documentElement.textContent = '';
} else {
  main();
}

async function main() {
  localize();
  const token = new URLSearchParams(location.search).get('t') || '';
  const url = location.hash.slice(1);
  const request = { token, url };
  const info = await send({ type: 'blocked:info', ...request });

  const leave = () => send({ type: 'leave' });
  if (!info || !info.ok) {
    document.getElementById('invalid').hidden = false;
    document.getElementById('leave-invalid').addEventListener('click', leave);
    document.getElementById('leave-invalid').focus();
    return;
  }

  document.getElementById('lead').textContent = t('blockedLead', info.host);
  document.getElementById('why-list').append(
    t('whyList', info.list.name), ' ', link(info.list.homepage, t('aboutList')),
  );
  document.getElementById('why-entry').textContent = info.list.modified
    ? `${t('whyEntry', info.entry)} · ${t('whyUpdated', formatDate(info.list.modified))}` : t('whyEntry', info.entry);
  document.getElementById('why-address').textContent = info.reasons.join(' ');
  const checks = document.getElementById('checks');
  for (const [href, label] of info.links) checks.append(el('li', {}, [link(href, label)]));

  // LookTwice's own test address: there is no site behind it to open or check.
  document.getElementById('test-note').hidden = !info.test;
  document.getElementById('continue').hidden = info.test;
  document.getElementById('why').hidden = info.test;

  const actions = document.getElementById('actions');
  const confirm = document.getElementById('confirm');
  const error = document.getElementById('error');
  document.getElementById('confirm-text').textContent = t(
    chrome.extension.inIncognitoContext ? 'continueConfirmIncognito' : 'continueConfirm', info.entry);

  document.getElementById('leave').addEventListener('click', leave);
  document.getElementById('continue').addEventListener('click', () => {
    actions.hidden = true;
    confirm.hidden = false;
    document.getElementById('continue-yes').focus();
  });
  document.getElementById('continue-cancel').addEventListener('click', () => {
    confirm.hidden = true;
    actions.hidden = false;
    document.getElementById('leave').focus();
  });
  const yes = document.getElementById('continue-yes');
  yes.addEventListener('click', async () => {
    yes.disabled = true;
    const res = await send({ type: 'blocked:continue', ...request });
    if (!res || !res.ok) {
      error.textContent = t('continueFailed');
      error.hidden = false;
      yes.disabled = false;
    }
  });

  document.getElementById('main').hidden = false;
  document.getElementById('leave').focus();
}
