// Small helpers shared by LookTwice's pages. Text is only ever set with
// textContent: nothing from a web page, a URL or the list is parsed as HTML.

export function t(key, ...subs) {
  return chrome.i18n.getMessage(key, subs.map(String)) || key;
}

/** Fills every element with data-i18n="key" with that message as text. */
export function localize(root = document) {
  for (const el of root.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll('[data-i18n-title]')) el.title = t(el.dataset.i18nTitle);
  const titleKey = document.documentElement.dataset.titleKey;
  if (titleKey) document.title = t(titleKey);
}

/** Creates an element with optional class, text and attributes. */
export function el(tag, { cls, text, attrs } = {}, children = []) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  if (attrs) for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  for (const c of children) node.append(c);
  return node;
}

/** An external link that opens only on click, in a new tab, without a referrer. */
export function link(href, text) {
  return el('a', { text, attrs: { href, target: '_blank', rel: 'noopener noreferrer' } });
}

export function relativeTime(ms, now = Date.now()) {
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
  const diff = ms - now;
  const abs = Math.abs(diff);
  const units = [['day', 86400000], ['hour', 3600000], ['minute', 60000]];
  for (const [unit, size] of units) {
    if (abs >= size) return rtf.format(Math.round(diff / size), unit);
  }
  return rtf.format(0, 'minute');
}

export function formatDate(ms) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(ms);
}

export function formatNumber(n) {
  return new Intl.NumberFormat().format(n);
}

export function send(message) {
  return chrome.runtime.sendMessage(message).catch(() => null);
}

/** Text describing the scam list's state, for the popup and settings. */
export function listStatusText(list) {
  if (list.status === 'missing') return list.failures > 0 ? t('listFailing') : t('listMissing');
  if (list.status === 'ok') return t('listOk', formatNumber(list.count), relativeTime(list.modified));
  return t('listStale', relativeTime(list.modified));
}
