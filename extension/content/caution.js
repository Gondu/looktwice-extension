// The full amber caution. LookTwice's background worker loads it only on a
// shop that scored as suspicious. What it says comes from that worker, never
// from the page. It has no button that turns warnings off, and if the page
// keeps hiding or covering it, LookTwice takes over with a full page.
(() => {
  'use strict';
  const lt = globalThis[Symbol.for('looktwice')];
  if (!lt?.card) return;
  if (lt.openCaution) {
    lt.openCaution();
    return;
  }
  const { t, el } = lt;
  const send = (type) => chrome.runtime.sendMessage({ type }).catch(() => null);

  const CSS = `
    .card { width: min(360px, calc(100vw - 24px)); padding: 14px; }
    .label { font-size: 13px; }
    h2 { font-size: 17px; line-height: 1.3; font-weight: 650; }
    .lead { margin-top: 6px; overflow-wrap: anywhere; }
    .actions { margin-top: 12px; align-items: center; }
    .leave { background: var(--text); color: var(--back); font-weight: 600; padding: 8px 14px; border-radius: 8px; }
    details { margin-top: 12px; border-top: 1px solid var(--line); padding-top: 10px; }
    summary { font-weight: 600; border-radius: 6px; }
    ul { margin: 8px 0 0 18px; overflow-wrap: anywhere; }
    li { margin-top: 4px; }
    .links { list-style: none; margin-left: 0; display: flex; flex-wrap: wrap; gap: 2px 14px; }
    a { color: var(--link); }
    .soft { color: var(--soft); font-size: 13px; margin-top: 8px; }
    .age { margin-top: 10px; }
    .outline { border: 1px solid var(--line); padding: 5px 10px; border-radius: 8px; }`;

  let card = null;
  let visible = false;
  let opening = false;

  // ---- watching for a page that hides or covers the caution ------------------
  let timer = 0;
  let strikes = 0;
  let hiddenSince = 0;
  const observer = new IntersectionObserver((entries) => {
    const entry = entries[entries.length - 1];
    visible = entry.isIntersecting && entry.isVisible;
  }, { trackVisibility: true, delay: 200, threshold: [0, 0.5, 1] });

  function watch() {
    hiddenSince = 0;
    clearInterval(timer);
    timer = setInterval(() => {
      const gone = !card.host.isConnected || !card.host.matches(':popover-open');
      if (visible && !gone) {
        hiddenSince = 0;
        return;
      }
      if (document.visibilityState === 'hidden') {
        hiddenSince = 0;
        return;
      }
      hiddenSince ||= performance.now();
      if (!gone && performance.now() - hiddenSince < 1500) return;
      hiddenSince = 0;
      if (++strikes >= 3) {
        clearInterval(timer);
        send('caution:tampered');
        return;
      }
      raise();
    }, 400);
  }

  function raise() {
    observer.disconnect();
    visible = false;
    card.show();
    observer.observe(card.host);
  }

  function close() {
    clearInterval(timer);
    observer.disconnect();
    card?.remove();
    card = null;
    lt.full = false;
  }

  // ---- content -----------------------------------------------------------------
  const link = ([href, text]) => el('li', {}, [el('a', { text, attrs: { href, target: '_blank', rel: 'noopener noreferrer' } })]);

  function build(info) {
    const age = el('div', { cls: 'age' }, [info.age
      ? el('p', { text: info.age })
      : el('button', { cls: 'outline', text: t('checkAge'), act: 'age' })]);
    if (!info.age) age.append(el('p', { cls: 'soft', text: t('checkAgeNote') }));
    return lt.card({
      cls: 'amber',
      role: 'alert',
      css: CSS,
      content: [
        el('div', { cls: 'row' }, [
          el('div', { cls: 'grow' }, [el('p', { cls: 'label', text: t('cautionLabel') }), el('h2', { text: t('cautionTitle') })]),
          el('button', { cls: 'close', text: '×', act: 'close', attrs: { 'aria-label': t('cautionHide') } }),
        ]),
        el('p', { cls: 'lead', text: info.lead }),
        el('div', { cls: 'row actions' }, [el('button', { cls: 'leave', text: t('leave'), act: 'leave' })]),
        el('details', {}, [
          el('summary', { text: t('whySummary') }),
          el('ul', {}, info.signs.map((text) => el('li', { text }))),
          age,
          el('p', { cls: 'soft', text: t('checkIntro') }),
          el('ul', { cls: 'links' }, info.links.map(link)),
          el('p', { cls: 'soft', text: t('shareNote') }),
          el('p', { cls: 'soft', text: t('cautionStop') }),
        ]),
      ],
      actions: {
        leave: () => send('leave'),
        close: () => {
          if (visible) close();
        },
        age: async () => {
          if (!visible) return;
          age.replaceChildren(el('p', { text: t('checking') }));
          const res = await send('caution:age');
          age.replaceChildren(el('p', { text: res?.age || t('ageUnknown') }));
        },
      },
    });
  }

  async function open() {
    if (card || opening) return;
    opening = true;
    const info = await send('caution:info');
    opening = false;
    if (!info?.show) return;
    lt.full = true;
    lt.remind?.();
    card = build(info);
    raise();
    if (!info.quiet) watch();
  }

  lt.openCaution = open;
  open();
})();
