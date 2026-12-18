import { t, localize, el, link, send } from './ui.js';

// Shown when a shop kept hiding or covering the caution on its own page.
// Everything here comes from the background worker, nothing from the address.
async function main() {
  localize();
  const info = await send({ type: 'caution:info' });
  if (!info?.show) {
    send({ type: 'leave' });
    return;
  }
  document.getElementById('lead').textContent = info.lead;
  document.getElementById('hidden-note').textContent = t('cautionHidden', info.host);
  document.getElementById('signs').append(...info.signs.map((text) => el('li', { text })));
  document.getElementById('checks').append(...info.links.map(([href, label]) => el('li', {}, [link(href, label)])));
  document.getElementById('leave').addEventListener('click', () => send({ type: 'leave' }));
  document.getElementById('return').addEventListener('click', () => send({ type: 'caution:return' }));
  document.getElementById('main').hidden = false;
  document.getElementById('leave').focus();
}

main();
