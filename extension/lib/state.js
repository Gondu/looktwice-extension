// Everything LookTwice stores: the scam list, its download status, the
// sites the user chose to continue on, and which notices were shown.
// No browsing history. Every read is re-validated, because stored data is
// treated as untrusted too.

import { isValidDomain } from './hostname.js';
import { LIMITS } from './config.js';

const VERSION = /^\d{4}\.\d{4}\.\d{4}\.\d{2}$/;
const TOKEN = /^[0-9a-f]{32}$/;
const ETAG = /^[\x21-\x7e]{1,200}$/;
const MAX_EXCEPTIONS = 1000;

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const num = (v) => (Number.isFinite(v) && v >= 0 ? v : 0);

export function newToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export async function getList() {
  const { list } = await chrome.storage.local.get('list');
  if (!isObj(list) || !VERSION.test(list.version) || !Array.isArray(list.domains)) return null;
  if (list.domains.length > LIMITS.maxEntries) return null;
  return {
    version: list.version,
    modified: num(list.modified),
    fetchedAt: num(list.fetchedAt),
    source: Number.isInteger(list.source) ? list.source : 0,
    count: list.domains.length,
    domains: list.domains,
  };
}

export async function setList(list) {
  await chrome.storage.local.set({ list });
}

function defaultMeta() {
  return {
    token: null,
    installedAt: 0,
    etags: {},
    lastAttemptAt: 0,
    lastSuccessAt: 0,
    lastChangeAt: 0,
    lastError: null,
    failures: 0,
    pendingBig: null,
    notices: { listOldFor: null, unreachableAt: 0, accessAt: 0 },
  };
}

export async function getMeta() {
  const { meta } = await chrome.storage.local.get('meta');
  const out = defaultMeta();
  if (!isObj(meta)) return out;
  if (TOKEN.test(meta.token)) out.token = meta.token;
  for (const k of ['installedAt', 'lastAttemptAt', 'lastSuccessAt', 'lastChangeAt', 'failures']) out[k] = num(meta[k]);
  if (typeof meta.lastError === 'string' && meta.lastError.length < 200) out.lastError = meta.lastError;
  if (isObj(meta.etags)) {
    for (const [url, tag] of Object.entries(meta.etags)) {
      if (typeof tag === 'string' && ETAG.test(tag) && url.startsWith('https://')) out.etags[url] = tag;
    }
  }
  if (isObj(meta.pendingBig) && num(meta.pendingBig.firstSeenAt) > 0) {
    out.pendingBig = { firstSeenAt: meta.pendingBig.firstSeenAt };
  }
  if (isObj(meta.notices)) {
    if (VERSION.test(meta.notices.listOldFor)) out.notices.listOldFor = meta.notices.listOldFor;
    out.notices.unreachableAt = num(meta.notices.unreachableAt);
    out.notices.accessAt = num(meta.notices.accessAt);
  }
  return out;
}

export async function setMeta(meta) {
  await chrome.storage.local.set({ meta });
}

/** {domain: {addedAt}} for sites the user chose to continue on. */
export async function getExceptions() {
  const { exceptions } = await chrome.storage.local.get('exceptions');
  const out = {};
  if (!isObj(exceptions)) return out;
  let n = 0;
  for (const [domain, info] of Object.entries(exceptions)) {
    if (n >= MAX_EXCEPTIONS) break;
    if (!isValidDomain(domain) || !isObj(info)) continue;
    out[domain] = { addedAt: num(info.addedAt) };
    n++;
  }
  return out;
}

export async function setExceptions(exceptions) {
  if (Object.keys(exceptions).length > MAX_EXCEPTIONS) throw new Error('too-many-exceptions');
  await chrome.storage.local.set({ exceptions });
}

export function sanitizeEtag(value) {
  return typeof value === 'string' && ETAG.test(value) ? value : null;
}
