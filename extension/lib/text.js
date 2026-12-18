// LookTwice's texts. Chrome normally supplies them, but after LookTwice is
// switched off and on it sometimes answers with nothing for a while. A warning
// must never lose its words, so then they come from a copy, data/texts.js.

import { TEXTS } from '../data/texts.js';

/** A text from the copy, with $1, $2... filled in, as chrome.i18n.getMessage does it. '' if there is none. */
export function ownText(key, subs) {
  const line = TEXTS().split('\n').find((l) => l.startsWith(`${key} `));
  return line ? line.slice(key.length + 1).replace(/\$(\d)/g, (_, n) => subs[n - 1] ?? '') : '';
}

export function text(key, ...subs) {
  const values = subs.map(String);
  return chrome.i18n.getMessage(key, values) || ownText(key, values) || key;
}
