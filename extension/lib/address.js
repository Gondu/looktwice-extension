// What a web address says about a shop: its registrable domain, and whether
// it borrows or imitates a brand's name. Pure functions, no Chrome APIs.
// tools/matching.py is the Python twin used to build the data files;
// tests/unit/vectors.json holds cases both must pass.

import { PSL_RULES } from '../data/psl.js';

// Words that copycat shops add to a brand name. A brand plus only these
// words (or digits) is suspicious; a brand plus any other word is not, so
// "coachella" and "toyotaofboston" don't match.
export const BAIT_WORDS = new Set((
  'sale sales outlet outlets store stores shop shops shopping online official clearance closing '
  + 'closeout closedown discount discounts deal deals cheap factory wholesale mall market us usa uk '
  + 'au ca nz eu de fr black friday blackfriday cyber monday promo promos offer offers buy best new '
  + 'the my get and hot mega big flash final liquidation bargain bargains off save savings special '
  + 'event season seasonal summer winter spring fall holiday xmas christmas gift gifts global world '
  + 'intl direct club vip').split(' '));

// Cheap domain endings that scam shops favour. A supporting sign only.
export const CHEAP_TLDS = new Set((
  'shop store sale online outlet deals discount shopping boutique top xyz site vip club icu buzz cfd '
  + 'sbs bond click cyou lol live fun space website today best pw monster rest').split(' '));

const DIGIT_SWAPS = { 0: 'o', 1: 'l', 3: 'e', 4: 'a', 5: 's', 7: 't', 8: 'b' };
const PAIR_SWAPS = [['rn', 'm'], ['vv', 'w'], ['cl', 'd']];
// Cyrillic, Greek and other letters that look like Latin ones.
const CONFUSABLES = {
  'а': 'a', 'в': 'b', 'е': 'e', 'ё': 'e', 'к': 'k', 'м': 'm', 'н': 'h', 'о': 'o', 'р': 'p',
  'с': 'c', 'т': 't', 'у': 'y', 'х': 'x', 'ѕ': 's', 'і': 'i', 'ї': 'i', 'ј': 'j', 'ԁ': 'd',
  'ɡ': 'g', 'ո': 'n', 'ս': 'u', 'α': 'a', 'β': 'b', 'ε': 'e', 'ι': 'i', 'κ': 'k', 'ν': 'v',
  'ο': 'o', 'ρ': 'p', 'τ': 't', 'υ': 'u', 'χ': 'x', 'ı': 'i', 'ł': 'l', 'ø': 'o', 'đ': 'd',
};
const MAX_PIECE = 40;

// ---- registrable domain ----------------------------------------------------
let psl = null;

function rules() {
  if (!psl) {
    psl = { plain: new Set(OPEN_PLATFORMS), wild: new Set(), except: new Set() };
    for (const rule of PSL_RULES().split('\n')) {
      if (rule.startsWith('!')) psl.except.add(rule.slice(1));
      else if (rule.startsWith('*.')) psl.wild.add(rule.slice(2));
      else psl.plain.add(rule);
    }
  }
  return psl;
}

// Popular sites where anyone can open a page or a shop at a subdomain, missing
// from the Public Suffix List. Each subdomain counts as a site of its own, so a
// fake shop there doesn't share the platform's good name.
const OPEN_PLATFORMS = [
  'booth.pm', 'fc2.com', 'gumroad.com', 'itch.io',
  'medium.com', 'payhip.com', 'substack.com', 'tumblr.com', 'wikidot.com',
];

/**
 * Splits a hostname at its public suffix: "shop.example.co.uk" gives
 * {labels: ['shop', 'example'], suffix: 'co.uk', domain: 'example.co.uk'}.
 * Null if the host is itself a public suffix.
 */
export function splitHost(host) {
  const { plain, wild, except } = rules();
  const labels = host.split('.');
  const n = labels.length;
  let size = 1;
  for (let i = 0; i < n; i++) {
    const name = labels.slice(i).join('.');
    if (except.has(name)) {
      size = n - i - 1;
      break;
    }
    if (n - i > size && (plain.has(name) || (i + 1 < n && wild.has(labels.slice(i + 1).join('.'))))) size = n - i;
  }
  if (size >= n) return null;
  return { labels: labels.slice(0, n - size), suffix: labels.slice(n - size).join('.'), domain: labels.slice(n - size - 1).join('.') };
}

// ---- names -----------------------------------------------------------------
/** Lowercase ASCII letters and digits only: accents and look-alike letters folded. */
export function fold(text) {
  let out = '';
  for (let ch of text.toLowerCase().normalize('NFKD')) {
    if (Object.hasOwn(CONFUSABLES, ch)) ch = CONFUSABLES[ch];
    if ((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9')) out += ch;
  }
  return out;
}

function skeleton(label) {
  let s = label.replace(/[0134578]/g, (d) => DIGIT_SWAPS[d]);
  for (const [a, b] of PAIR_SWAPS) s = s.replaceAll(a, b);
  return s;
}

/** Decodes an xn-- label to the letters it stands for (RFC 3492). */
export function unicodeLabel(label) {
  if (!label.startsWith('xn--')) return label;
  const input = label.slice(4);
  const cut = input.lastIndexOf('-');
  const out = cut > 0 ? [...input.slice(0, cut)] : [];
  let [n, i, bias] = [128, 0, 72];
  for (let pos = cut > 0 ? cut + 1 : 0; pos < input.length;) {
    const start = i;
    for (let w = 1, k = 36; ; k += 36) {
      if (pos >= input.length) return label;
      const c = input.charCodeAt(pos++);
      const digit = c >= 97 && c <= 122 ? c - 97 : c >= 48 && c <= 57 ? c - 22 : -1;
      if (digit < 0) return label;
      i += digit * w;
      const limit = k <= bias ? 1 : k >= bias + 26 ? 26 : k - bias;
      if (digit < limit) break;
      w *= 36 - limit;
      if (i > 0x7fffffff || w > 0x7fffffff) return label;
    }
    const size = out.length + 1;
    let delta = start === 0 ? Math.floor((i - start) / 700) : Math.floor((i - start) / 2);
    delta += Math.floor(delta / size);
    let k = 0;
    for (; delta > 455; k += 36) delta = Math.floor(delta / 35);
    bias = k + Math.floor((36 * delta) / (delta + 38));
    n += Math.floor(i / size);
    i %= size;
    if (n > 0x10ffff) return label;
    out.splice(i++, 0, String.fromCodePoint(n));
  }
  return out.join('');
}

const isDigit = (c) => c >= '0' && c <= '9';
const coverage = (r) => r.brands.reduce((sum, b) => sum + b.length, 0);

/**
 * Splits a name completely into brand tokens, bait words and digits.
 * Returns {brands, baits}, or null if anything is left over or no brand is
 * in it. Prefers the split that covers the most letters with brands.
 */
export function segment(name, tokens, words = BAIT_WORDS) {
  const n = name.length;
  const best = new Array(n + 1).fill(null);
  best[n] = { brands: [], baits: 0 };
  for (let i = n - 1; i >= 0; i--) {
    let found = null;
    if (isDigit(name[i])) {
      let j = i;
      while (j < n && isDigit(name[j])) j++;
      found = best[j];
    }
    for (let j = Math.min(n, i + MAX_PIECE); j > i; j--) {
      const rest = best[j];
      if (!rest) continue;
      const piece = name.slice(i, j);
      let option;
      if (tokens.has(piece)) option = { brands: [piece, ...rest.brands], baits: rest.baits };
      else if (words.has(piece)) option = { brands: rest.brands, baits: rest.baits + 1 };
      else continue;
      const gain = found ? coverage(option) - coverage(found) : 1;
      if (gain > 0 || (gain === 0 && option.baits > found.baits)) found = option;
    }
    best[i] = found;
  }
  return best[0] && best[0].brands.length ? best[0] : null;
}

/**
 * Brand tokens that appear in the address together with nothing but bait
 * words. A brand on its own counts only on a cheap ending ("francescas.shop").
 */
export function brandInAddress({ labels, suffix }, tokens) {
  const cheap = CHEAP_TLDS.has(suffix.slice(suffix.lastIndexOf('.') + 1));
  const found = new Set();
  labels.forEach((raw, i) => {
    const main = i === labels.length - 1;
    if (!main && raw === 'www') return;
    const split = segment(fold(unicodeLabel(raw)), tokens);
    if (split && (split.baits > 0 || (main && cheap))) split.brands.forEach((b) => found.add(b));
  });
  return [...found];
}

/** True if a and b differ by one letter added, dropped, changed or swapped with its neighbour. */
function oneTypo(a, b) {
  if (a === b || Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  if (a.length === b.length) {
    if (a.slice(i + 1) === b.slice(i + 1)) return true;
    return a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2);
  }
  return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}

/**
 * Official names that this label imitates. `sure` is true for swapped
 * characters or foreign letters (francesca5, fráncescas). A single typo is
 * not sure: ordinary sites are as often one letter away from a brand.
 */
export function lookalike(label, officials) {
  const raw = unicodeLabel(label);
  const folded = fold(raw);
  if (!folded) return [];
  const bones = skeleton(folded);
  const found = [];
  for (const name of officials) {
    if (Math.abs(name.length - folded.length) > 3) continue;
    if (folded === name) {
      if (raw !== name) found.push({ name, sure: true });
    } else if (skeleton(name) === bones) {
      found.push({ name, sure: true });
    } else if (name.length >= 6 && oneTypo(folded, name)) {
      found.push({ name, sure: false });
    }
  }
  return found;
}
