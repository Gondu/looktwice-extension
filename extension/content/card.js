// The small card that the reminder and the caution share. Loaded only on
// flagged sites. The card sits in a closed shadow root, so the page can't
// read it or press its buttons. The host is a plain <div>: a page could
// register a custom element name and reach into its shadow root.
(() => {
  'use strict';
  const lt = globalThis[Symbol.for('looktwice')];
  if (!lt || lt.card) return;

  const CSS = `
    :host { all: initial !important; position: fixed !important; inset: 12px 12px auto auto !important;
      z-index: 2147483647 !important; display: block !important; max-height: calc(100vh - 24px) !important;
      overflow: auto !important; border-radius: 10px !important;
      box-shadow: 0 4px 18px rgba(0,0,0,.22), 0 0 0 1px rgba(0,0,0,.06) !important; }
    * { box-sizing: border-box; }
    .card { --accent: #b42318; --back: #ffffff; --text: #1b1d21; --soft: #5b616b; --line: #e3e5e8; --link: #1a56c4;
      width: max-content; max-width: min(380px, calc(100vw - 24px)); padding: 10px 10px 10px 14px;
      border-left: 4px solid var(--accent); background: var(--back); color: var(--text);
      font: 14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; text-align: left; }
    .amber { --accent: #b54708; }
    .row { display: flex; align-items: flex-start; gap: 10px; }
    .grow { flex: 1; }
    p, h2, ul { margin: 0; padding: 0; }
    b, .label { color: var(--accent); font-weight: 600; }
    button, summary { font: inherit; cursor: pointer; }
    button { border: 0; background: transparent; color: inherit; border-radius: 6px; padding: 0 4px; }
    .text { text-decoration: underline; white-space: nowrap; }
    .close { font-size: 18px; line-height: 1; padding: 2px 6px; color: var(--soft); }
    :focus-visible { outline: 3px solid #2f6fdd; outline-offset: 1px; }
    @media (prefers-color-scheme: dark) {
      .card { --accent: #f97066; --back: #202227; --text: #eceef1; --soft: #a3a9b3; --line: #383c44; --link: #8ab4f8; }
      .amber { --accent: #fdb022; }
    }
    @media print { :host { display: none !important; } }`;

  const cards = new Set();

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
    sheet.replaceSync(CSS + css);
    root.adoptedStyleSheets = [sheet];
    const box = lt.el('div', { cls: `card ${cls}`, attrs: { role } }, content);
    root.append(box);
    const card = {
      host,
      root,
      box,
      actions,
      /** Puts the card in the browser's top layer, above everything the page draws. */
      show() {
        const page = lt.all(':root', 1)[0];
        if (!host.isConnected) page.append(host);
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
