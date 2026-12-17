import { t, localize, el, link, send } from './ui.js';

// Refuse to show inside a frame, so no other page can embed or cover it.
if (window.top !== window) {
  document.documentElement.textContent = '';
} else {
  main();
}

function checkLinks(domain) {
  const d = encodeURIComponent(domain);
  return [
    [`https://transparencyreport.google.com/safe-browsing/search?url=${d}`, t('checkSafeBrowsing')],
    [`https://www.virustotal.com/gui/domain/${d}`, t('checkVirusTotal')],
    [`https://www.scamadviser.com/check-website/${d}`, t('checkScamAdviser')],
    ['https://www.bbb.org/scamtracker/lookupscam', t('checkBbb')],
  ];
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
  document.getElementById('why-entry').textContent = t('whyEntry', info.entry);
  const checks = document.getElementById('checks');
  for (const [href, label] of checkLinks(info.entry)) checks.append(el('li', {}, [link(href, label)]));

  const actions = document.getElementById('actions');
  const confirm = document.getElementById('confirm');
  const error = document.getElementById('error');
  document.getElementById('confirm-text').textContent = t('continueConfirm', info.entry);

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
  document.getElementById('continue-yes').addEventListener('click', async (event) => {
    event.currentTarget.disabled = true;
    const res = await send({ type: 'blocked:continue', ...request });
    if (!res || !res.ok) {
      error.textContent = t('continueFailed');
      error.hidden = false;
      event.currentTarget.disabled = false;
    }
  });

  document.getElementById('main').hidden = false;
  document.getElementById('leave').focus();
}
