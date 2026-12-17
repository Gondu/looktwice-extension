// Reminder shown on every page of a reported site the user chose to
// continue on. Injected only on those sites (registered by the background
// worker), never on other sites. It reads nothing from the page and sends
// nothing anywhere: it only asks LookTwice whether to show itself.
(() => {
  'use strict';
  if (window.top !== window) return;

  const t = (key) => chrome.i18n.getMessage(key);
  const CSS = `
    :host { all: initial !important; position: fixed !important; top: 12px !important; right: 12px !important;
      z-index: 2147483647 !important; display: block !important; }
    .card { box-sizing: border-box; max-width: 380px; display: flex; align-items: flex-start; gap: 10px;
      padding: 10px 10px 10px 14px; border-radius: 10px; border-left: 4px solid #b42318;
      background: #ffffff; color: #1b1d21; box-shadow: 0 4px 18px rgba(0,0,0,.18), 0 0 0 1px rgba(0,0,0,.06);
      font: 14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; text-align: left; }
    p { margin: 0; flex: 1; }
    b { color: #b42318; font-weight: 600; }
    button { font: inherit; cursor: pointer; border: 0; background: transparent; color: inherit; border-radius: 6px; }
    .leave { text-decoration: underline; padding: 0 4px; white-space: nowrap; }
    .close { font-size: 18px; line-height: 1; padding: 2px 6px; color: #5b616b; }
    button:focus-visible { outline: 3px solid #2f6fdd; outline-offset: 1px; }
    @media (prefers-color-scheme: dark) {
      .card { background: #202227; color: #eceef1; box-shadow: 0 4px 18px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.08); border-left-color: #f97066; }
      b { color: #f97066; }
      .close { color: #a3a9b3; }
    }`;

  let host = null;
  let hidden = false;
  let wanted = false;

  function build() {
    const el = document.createElement('looktwice-reminder');
    const root = el.attachShadow({ mode: 'closed' });
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(CSS);
    root.adoptedStyleSheets = [sheet];

    const card = document.createElement('div');
    card.className = 'card';
    card.setAttribute('role', 'status');
    const text = document.createElement('p');
    const label = document.createElement('b');
    const full = t('reminderContinued');
    const split = full.indexOf(':');
    label.textContent = split > 0 ? full.slice(0, split + 1) : '';
    text.append(label, split > 0 ? full.slice(split + 1) : full);

    const leave = document.createElement('button');
    leave.className = 'leave';
    leave.textContent = t('leave');
    leave.addEventListener('click', () => {
      chrome.runtime.sendMessage({ type: 'leave' }).catch(() => {});
    });

    const close = document.createElement('button');
    close.className = 'close';
    close.textContent = '×';
    close.setAttribute('aria-label', t('reminderHide'));
    close.addEventListener('click', () => {
      hidden = true;
      el.remove();
    });

    card.append(text, leave, close);
    root.append(card);
    return el;
  }

  function show() {
    if (!wanted || hidden) return;
    if (!host) host = build();
    if (!host.isConnected) document.documentElement.append(host);
  }

  async function check() {
    let res = null;
    try {
      res = await chrome.runtime.sendMessage({ type: 'reminder:status' });
    } catch {
      return;
    }
    wanted = Boolean(res && res.show === true);
    if (wanted) show();
    else if (host) host.remove();
  }

  check();
  // Back/forward cache: the page comes back without reloading.
  addEventListener('pageshow', (event) => {
    if (event.persisted) check();
  });
  // Sites that change pages without reloading: show again on each new page.
  if (self.navigation) {
    navigation.addEventListener('currententrychange', () => {
      hidden = false;
      show();
    });
  }
})();
