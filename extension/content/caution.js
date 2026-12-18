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
  const { t, el, send } = lt;

  const CSS = `
    .card { width: 360px; padding: 14px; }
    .label { font-size: 13px; }
    h2 { font-size: 17px; line-height: 1.3; font-weight: 650; }
    .lead { margin-top: 6px; overflow-wrap: anywhere; }
    .actions { margin-top: 12px; align-items: center; }
    .solid { font-weight: 600; padding: 8px 14px; border-radius: 8px; }
    details { margin-top: 12px; padding-top: 10px; }
    summary { font-weight: 600; border-radius: 6px; padding: 3px 0; }
    ul { margin: 8px 0 0 18px; overflow-wrap: anywhere; }
    li { margin-top: 4px; }
    .links { list-style: none; margin-left: 0; display: flex; flex-wrap: wrap; gap: 0 14px; }
    .links a { display: inline-block; padding: 3px 0; }
    .soft { font-size: 13px; margin-top: 8px; }
    .age { margin-top: 10px; }
    .outline { padding: 5px 10px; border-radius: 8px; }`;

  let card = null;
  let visible = false;
  let opening = false;
  let shown = 0; // how often it was found usable; enough times counts as seen

  // ---- watching for a page that hides or covers the caution ------------------
  const TICK = 400;
  let timer = 0;
  let strikes = 0;
  let hidden = 0; // goes up while the caution can't be used, slowly down while it can
  let calm = 0;
  const observer = new IntersectionObserver((entries) => {
    const entry = entries[entries.length - 1];
    visible = entry.isIntersecting && entry.isVisible;
  }, { trackVisibility: true, delay: 200, threshold: [0, 0.5, 1] });

  /** Really visible, about its normal size, and the thing a click in its middle would hit. */
  function usable() {
    if (!visible) return false;
    const { left, top, width, height } = card.host.getBoundingClientRect();
    if (width < Math.min(200, innerWidth / 2) || height < 60) return false;
    return Document.prototype.elementFromPoint.call(document, left + width / 2, top + height / 2) === card.host;
  }

  function takeOver() {
    clearInterval(timer);
    send('caution:tampered');
  }

  function watch() {
    clearInterval(timer);
    timer = setInterval(() => {
      if (document.visibilityState === 'hidden') return;
      if (!lt.listening()) { // the page wiped our listeners: the buttons are dead
        takeOver();
        return;
      }
      const gone = !card.host.isConnected || !card.host.matches(':popover-open');
      if (!gone && usable()) {
        hidden = Math.max(0, hidden - 0.5);
        if (++calm >= 25) strikes = 0; // 10 quiet seconds
        if (++shown === 5) send('caution:seen'); // 2 seconds
        return;
      }
      calm = 0;
      hidden++;
      if (!gone && hidden < 4) return;
      hidden = 0;
      if (++strikes >= 3) takeOver();
      else raise();
    }, TICK);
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
        el('div', { cls: 'row actions' }, [el('button', { cls: 'solid', text: t('leave'), act: 'leave' })]),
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
        leave: lt.leave,
        close: () => {
          if (!visible) return;
          send('caution:seen');
          close();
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
