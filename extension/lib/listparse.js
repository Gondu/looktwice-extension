// Parses and validates a downloaded list. Pure: no Chrome APIs.
// The downloaded file is data only. Nothing in it is ever run or inserted
// into a page; at most it adds or removes domains from the block rule.

import { isValidDomain } from './hostname.js';
import { isNeverFlag } from './neverflag.js';

const MONTHS = { Jan: 0, Feb: 1, Mar: 2, Apr: 3, May: 4, Jun: 5, Jul: 6, Aug: 7, Sep: 8, Oct: 9, Nov: 10, Dec: 11 };
const VERSION = /^\d{4}\.\d{4}\.\d{4}\.\d{2}$/;
const MODIFIED = /^(\d{1,2}) ([A-Z][a-z]{2}) (\d{4}) (\d{2}):(\d{2}) UTC$/;
const PRINTABLE = /^[\x21-\x7e]+$/;
const HEADER_KEYS = { 'Title': 'title', 'Version': 'version', 'Last modified': 'modified', 'Number of entries': 'count' };

function fail(error, detail) {
  return { ok: false, error, detail: detail ?? null };
}

function parseModified(text) {
  const m = MODIFIED.exec(text);
  if (!m || !(m[2] in MONTHS)) return null;
  const ms = Date.UTC(+m[3], MONTHS[m[2]], +m[1], +m[4], +m[5]);
  return Number.isFinite(ms) ? ms : null;
}

/** The moment a version such as "2026.1217.2014.00" was made. */
function versionTime(version) {
  const [, year, month, day, hour, minute] = /^(\d{4})\.(\d\d)(\d\d)\.(\d\d)(\d\d)/.exec(version).map(Number);
  return Date.UTC(year, month - 1, day, hour, minute);
}

/**
 * @param {string} text the downloaded file
 * @param {{titlePrefix: string, minEntries: number, maxEntries: number, maxBytes: number, now: number}} opts
 */
export function parseList(text, opts) {
  if (typeof text !== 'string') return fail('not-text');
  if (text.length > opts.maxBytes) return fail('too-large');

  const header = {};
  const domains = new Set();
  let entries = 0;
  let invalid = 0;
  let neverFlag = 0;
  let firstLine = null;

  let start = 0;
  while (start <= text.length) {
    let end = text.indexOf('\n', start);
    if (end < 0) end = text.length;
    let line = text.slice(start, end);
    start = end + 1;
    if (line.endsWith('\r')) line = line.slice(0, -1);
    if (line === '') continue;
    if (firstLine === null) firstLine = line;

    if (line.charCodeAt(0) === 35 /* # */) {
      if (line.length > 300) continue;
      const colon = line.indexOf(':');
      if (colon < 0) continue;
      const key = HEADER_KEYS[line.slice(1, colon).trim()];
      if (key && !(key in header)) header[key] = line.slice(colon + 1).trim();
      continue;
    }

    entries++;
    // Length is checked before any pattern runs, so a huge line costs nothing.
    if (line.length > 253 || !PRINTABLE.test(line)) {
      invalid++;
      continue;
    }
    const domain = line.toLowerCase();
    if (!isValidDomain(domain)) {
      invalid++;
      continue;
    }
    if (isNeverFlag(domain)) {
      neverFlag++;
      continue;
    }
    domains.add(domain);
  }

  if (!firstLine || !firstLine.startsWith('# Title: ') || !header.title?.startsWith(opts.titlePrefix)) {
    return fail('wrong-title');
  }
  if (!VERSION.test(header.version ?? '')) return fail('bad-version');
  const modified = parseModified(header.modified ?? '');
  if (modified === null) return fail('bad-date');
  // A version from the future would make every later list look old.
  const tomorrow = opts.now + 24 * 60 * 60 * 1000;
  if (modified > tomorrow || versionTime(header.version) > tomorrow) return fail('date-in-future');

  const declared = /^\d{1,7}$/.test(header.count ?? '') ? Number(header.count) : NaN;
  if (!Number.isFinite(declared)) return fail('bad-count');
  // A cut-off download has fewer lines than its header promises.
  if (Math.abs(entries - declared) > Math.max(5, declared * 0.01)) {
    return fail('count-mismatch', { declared, entries });
  }
  if (invalid > Math.max(5, entries * 0.01)) return fail('too-many-invalid', { invalid, entries });
  if (domains.size < opts.minEntries) return fail('too-few', { count: domains.size });
  if (domains.size > opts.maxEntries) return fail('too-many', { count: domains.size });

  return {
    ok: true,
    version: header.version,
    modified,
    domains: [...domains].sort(),
    stats: { entries, invalid, neverFlag, duplicates: entries - invalid - neverFlag - domains.size },
  };
}

/**
 * Decides what to do with a valid download.
 * Returns {action: 'install' | 'same' | 'hold', pendingBig}.
 */
export function decideUpdate(parsed, current, pendingBig, now, limits) {
  if (current && parsed.version <= current.version) return { action: 'same', pendingBig: null };
  if (current && current.count > 0) {
    const old = new Set(current.domains);
    const kept = parsed.domains.filter((d) => old.has(d)).length;
    const changed = Math.max(parsed.domains.length, current.count) - kept; // added or removed, whichever is more
    if (changed / current.count > limits.bigChangeRatio) {
      if (!pendingBig) return { action: 'hold', pendingBig: { firstSeenAt: now } };
      if (now - pendingBig.firstSeenAt < limits.bigChangeConfirmMs) return { action: 'hold', pendingBig };
      return { action: 'install', pendingBig: null };
    }
  }
  return { action: 'install', pendingBig: null };
}
