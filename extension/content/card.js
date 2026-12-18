// The small card that the reminder and the caution share. Loaded only on
// flagged sites. The card sits in a closed shadow root, so the page can't
// read it or press its buttons. The host is a plain <div>: a page could
// register a custom element name and reach into its shadow root.
(() => {
  'use strict';
  const lt = globalThis[Symbol.for('looktwice')];
  if (!lt || lt.card) return;

  // No CSS variables and no web fonts by name: a page can redefine both for
  // the whole document (@property, @font-face), shadow roots included.
  const CSS = `
    :host { all: initial !important; position: fixed !important; inset: 12px 12px auto auto !important;
      z-index: 2147483647 !important; display: block !important; max-height: calc(100vh - 24px) !important;
      max-width: min(380px, calc(100% - 24px)) !important; /* of the space beside the scrollbar, unlike vw */
      overflow: auto !important; border-radius: 10px !important;
      box-shadow: 0 4px 18px rgba(0,0,0,.22), 0 0 0 1px rgba(0,0,0,.06) !important; }
    * { box-sizing: border-box; }
    .card { width: max-content; max-width: 100%; padding: 10px 10px 10px 14px;
      border-left: 4px solid; font: 14px/1.45 system-ui, sans-serif; text-align: left; }
    .row { display: flex; align-items: flex-start; gap: 10px; }
    .grow { flex: 1; }
    p, h2, ul { margin: 0; padding: 0; }
    b, .label { font-weight: 600; }
    button, summary { font: inherit; cursor: pointer; }
    /* The clear border shows up in high-contrast mode. Nothing to press is under 24 pixels. */
    button { border: 1px solid transparent; background: transparent; color: inherit; border-radius: 6px; padding: 1px 4px; }
    .text { text-decoration: underline; white-space: nowrap; }
    .close { font-size: 18px; line-height: 1; padding: 3px; min-width: 26px; }
    :focus-visible { outline: 3px solid #2f6fdd; outline-offset: 1px; }
    @media (forced-colors: active) { .card { border-style: solid; border-width: 2px 2px 2px 4px; } }
    @media print { :host { display: none !important; } }`;
  // Colors are written out in full, once for light and once for dark.
  const paint = (red, amber, back, text, soft, line, link) => `
    .card { border-color: ${red}; background: ${back}; color: ${text}; }
    b, .label { color: ${red}; }
    .amber { border-color: ${amber}; }
    .amber b, .amber .label { color: ${amber}; }
    .close, .soft { color: ${soft}; }
    .solid { background: ${text}; color: ${back}; }
    .outline { border: 1px solid ${line}; }
    details { border-top: 1px solid ${line}; }
    a { color: ${link}; }`;
  const COLORS = `${paint('#b42318', '#b54708', '#ffffff', '#1b1d21', '#5b616b', '#e3e5e8', '#1a56c4')}
    @media (prefers-color-scheme: dark) { ${paint('#f97066', '#fdb022', '#202227', '#eceef1', '#a3a9b3', '#383c44', '#8ab4f8')} }`;

  const cards = new Set();

  /** Asks the background worker. Null if it can't answer, e.g. after LookTwice was updated. */
  lt.send = async (type) => {
    try {
      return await chrome.runtime.sendMessage({ type });
    } catch {
      return null;
    }
  };
  lt.leave = async () => {
    if (!(await lt.send('leave'))?.ok) location.replace('about:blank');
  };

  lt.t = (key, ...subs) => chrome.i18n.getMessage(key, subs.map(String));
  lt.el = (tag, { cls, text, act, attrs } = {}, children = []) => {
    const node = lt.make(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    if (act) node.setAttribute('data-act', act);
    if (attrs) for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    node.append(...children);
    return node;
  };

  /** Creates a card. `actions` maps data-act names to what a real click does. */
  lt.card = ({ cls, role, css = '', content, actions }) => {
    const host = lt.make('div');
    const root = host.attachShadow({ mode: 'closed' });
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(CSS + css + COLORS);
    root.adoptedStyleSheets = [sheet];
    // The page around it can be in any language and reading direction.
    const box = lt.el('div', { cls: `card ${cls}`, attrs: { role, lang: 'en', dir: 'ltr' } }, content);
    root.append(box);
    const card = {
      host,
      root,
      box,
      actions,
      /** Puts the card in the browser's top layer, above everything the page draws. */
      show() {
        // While a page's dialog is open, everything outside it ignores clicks.
        const place = lt.all('dialog:modal').pop() || lt.all(':root', 1)[0];
        // First, so it's the first thing the Tab key reaches.
        if (!host.isConnected || host.parentNode !== place) place.prepend(host);
        host.popover = 'manual';
        if (host.matches(':popover-open')) host.hidePopover();
        host.showPopover();
        cards.add(card);
      },
      remove() {
        cards.delete(card);
        host.remove();
      },
    };
    return card;
  };

  lt.onClick = (event) => {
    if (!event.isTrusted) return;
    for (const card of cards) {
      if (event.target !== card.host) continue;
      event.stopImmediatePropagation(); // the page doesn't need to know
      const hit = event.detail === 0 ? card.root.activeElement : card.root.elementFromPoint(event.clientX, event.clientY);
      const act = hit?.closest('[data-act]')?.getAttribute('data-act');
      if (act && Object.hasOwn(card.actions, act)) card.actions[act]();
    }
  };
})();
