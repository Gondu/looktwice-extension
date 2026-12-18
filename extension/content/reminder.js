// The small reminder on every page of a flagged site: one the user chose to
// continue on, or one that got a caution since Chrome was opened. Never
// loaded on other sites. It reads nothing from the page.
(() => {
  'use strict';
  const lt = globalThis[Symbol.for('looktwice')];
  if (!lt?.card || lt.remind) return;

  let card = null;
  let kind = null;
  let hidden = false;

  function build() {
    const [name, message] = lt.t(kind === 'caution' ? 'reminderCaution' : 'reminderContinued').split(/(?<=^[^:]*:)/);
    return lt.card({
      cls: `row ${kind === 'caution' ? 'amber' : ''}`,
      role: 'status',
      content: [
        lt.el('p', { cls: 'grow' }, [lt.el('b', { text: name }), message]),
        lt.el('button', { cls: 'text', text: lt.t('leave'), act: 'leave' }),
        lt.el('button', { cls: 'close', text: '×', act: 'close', attrs: { 'aria-label': lt.t('reminderHide') } }),
      ],
      actions: {
        leave: () => chrome.runtime.sendMessage({ type: 'leave' }).catch(() => {}),
        close: () => {
          hidden = true;
          card.remove();
        },
      },
    });
  }

  function update() {
    // The full caution takes its place while it's open.
    if (!kind || hidden || lt.full) {
      card?.remove();
      return;
    }
    if (!card) card = build();
    if (!card.host.isConnected) card.show();
  }

  async function ask() {
    const res = await chrome.runtime.sendMessage({ type: 'reminder:status' }).catch(() => null);
    kind = res?.show === true ? res.kind : null;
    update();
  }

  lt.remind = update;
  ask();
  // Back/forward cache: the page comes back without reloading.
  addEventListener('pageshow', (event) => {
    if (event.persisted) ask();
  });
  // Sites that change pages without reloading: show again on each new page.
  self.navigation?.addEventListener('currententrychange', () => {
    hidden = false;
    update();
  });
})();
