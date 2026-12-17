// LookTwice background service worker.
//
// What it does:
//  - downloads the public scam list once a day (the only automatic request),
//  - turns it into Chrome blocking rules that send listed sites to the
//    warning page before they load,
//  - remembers sites the user chose to continue on and shows a reminder there.
// It never sends the sites you visit anywhere.

import { LIST_SOURCES, LIST_INFO, LIMITS, TIMING } from './lib/config.js';
import { hostnameOf, findListed, isValidDomain } from './lib/hostname.js';
import { isNeverFlag } from './lib/neverflag.js';
import { parseList, decideUpdate } from './lib/listparse.js';
import { buildRules, reminderMatches, ALL_RULE_IDS, RULE_IDS } from './lib/rules.js';
import { checkMessage, senderKind } from './lib/messages.js';
import * as state from './lib/state.js';

const EXT_ORIGIN = self.location.origin;
const BLOCKED_PAGE = `${EXT_ORIGIN}/pages/blocked.html`;
const REMINDER_ID = 'looktwice-reminder';
const ALARM_DAILY = 'list-daily';
const ALARM_RETRY = 'list-retry';
const SITE_ACCESS = { origins: ['http://*/*', 'https://*/*'] };

// ---- startup -------------------------------------------------------------
// Listeners are registered synchronously so Chrome can wake the worker for them.
chrome.runtime.onInstalled.addListener((details) => run(onInstalled(details)));
chrome.runtime.onStartup.addListener(() => run(onStartup()));
chrome.alarms.onAlarm.addListener((alarm) => run(onAlarm(alarm)));
chrome.runtime.onMessage.addListener(onMessage);
chrome.permissions.onRemoved.addListener(() => run(checkAccess()));
chrome.permissions.onAdded.addListener(() => run(checkAccess()));
run(onWake());

function run(promise) {
  promise.catch((err) => console.error('LookTwice:', err));
}

async function lockStorage() {
  // Content scripts may not read or write LookTwice's storage.
  try {
    await chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });
  } catch (err) {
    console.error('LookTwice: could not lock storage', err);
  }
}

async function onWake() {
  await lockStorage();
  await ensureAlarm();
  const meta = await state.getMeta();
  const now = Date.now();
  const due = now - meta.lastSuccessAt > TIMING.checkEveryMinutes * 60 * 1000;
  const notJustTried = now - meta.lastAttemptAt > 5 * 60 * 1000;
  if (meta.installedAt && due && notJustTried) await updateList();
}

async function onInstalled() {
  await lockStorage();
  const meta = await state.getMeta();
  if (!meta.token) meta.token = state.newToken();
  if (!meta.installedAt) meta.installedAt = Date.now();
  await state.setMeta(meta);
  await rebuildRules();
  await syncReminders();
  await ensureAlarm();
  await checkAccess();
  await updateList();
}

async function onStartup() {
  await lockStorage();
  await rebuildRules();
  await syncReminders();
  await sweepTabs();
  await checkAccess();
}

async function onAlarm(alarm) {
  if (alarm.name === ALARM_DAILY || alarm.name === ALARM_RETRY) await updateList();
}

async function ensureAlarm() {
  const existing = await chrome.alarms.get(ALARM_DAILY);
  if (!existing) {
    await chrome.alarms.create(ALARM_DAILY, {
      delayInMinutes: TIMING.checkEveryMinutes,
      periodInMinutes: TIMING.checkEveryMinutes,
    });
  }
}

// ---- the list --------------------------------------------------------------
let listedCache = null;

async function getListed() {
  if (!listedCache) {
    const list = await state.getList();
    listedCache = new Set(list ? list.domains.filter((d) => isValidDomain(d) && !isNeverFlag(d)) : []);
  }
  return listedCache;
}

let updating = null;

/** Checks for a new list. Only one check runs at a time. */
function updateList() {
  if (!updating) updating = doUpdate().finally(() => { updating = null; });
  return updating;
}

async function doUpdate() {
  const now = Date.now();
  const current = await state.getList();
  const meta = await state.getMeta();
  meta.lastAttemptAt = now;
  const errors = [];

  for (let i = 0; i < LIST_SOURCES.length; i++) {
    const url = LIST_SOURCES[i];
    let res;
    try {
      res = await download(url, current ? meta.etags[url] : null);
    } catch (err) {
      // Only an unreachable host moves on to the next copy.
      errors.push(`${i}:${err?.message || 'error'}`);
      continue;
    }
    meta.lastSuccessAt = now;
    meta.failures = 0;
    meta.lastError = null;
    await chrome.alarms.clear(ALARM_RETRY);

    if (res.notModified) return finish(meta, current, { status: 'unchanged', source: i });
    if (res.invalid) {
      // A bad download is never replaced by another copy: keep the current list.
      meta.lastError = `rejected:${res.invalid}`;
      return finish(meta, current, { status: 'rejected', error: res.invalid, source: i });
    }
    const parsed = parseList(res.text, { ...LIMITS, titlePrefix: LIST_INFO.titlePrefix, now });
    if (!parsed.ok) {
      meta.lastError = `rejected:${parsed.error}`;
      return finish(meta, current, { status: 'rejected', error: parsed.error, source: i });
    }
    const decision = decideUpdate(parsed, current, meta.pendingBig, now, LIMITS);
    meta.pendingBig = decision.pendingBig;
    if (decision.action === 'hold') return finish(meta, current, { status: 'held', source: i });
    if (decision.action === 'same') {
      if (res.etag) meta.etags[url] = res.etag;
      return finish(meta, current, { status: 'unchanged', source: i });
    }

    const list = { version: parsed.version, modified: parsed.modified, fetchedAt: now, source: i, domains: parsed.domains };
    const exceptions = await state.getExceptions();
    await applyRules(list.domains, Object.keys(exceptions), meta.token);
    await state.setList(list);
    listedCache = null;
    meta.etags = res.etag ? { [url]: res.etag } : {};
    meta.lastChangeAt = now;
    const result = { status: 'updated', source: i, version: list.version, count: list.domains.length };
    await finish(meta, { ...list, count: list.domains.length }, result);
    if (!current) await sweepTabs(); // first list: check tabs that opened before it
    return result;
  }

  meta.failures += 1;
  meta.lastError = 'unreachable';
  const delays = TIMING.retryMinutes;
  await chrome.alarms.create(ALARM_RETRY, { delayInMinutes: delays[Math.min(meta.failures, delays.length) - 1] });
  return finish(meta, current, { status: 'failed', errors });
}

async function finish(meta, list, result) {
  await state.setMeta(meta);
  await checkListNotices(meta, list);
  return result;
}

async function download(url, etag) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMING.fetchTimeoutMs);
  try {
    const headers = etag ? { 'If-None-Match': etag } : {};
    const res = await fetch(url, {
      cache: 'no-store',
      credentials: 'omit', // no cookies: the request isn't tied to any account
      referrerPolicy: 'no-referrer',
      redirect: 'error',
      signal: controller.signal,
      headers,
    });
    if (res.status === 304 && etag) return { notModified: true };
    if (res.status !== 200) throw new Error(`http-${res.status}`);
    // Count bytes as they arrive, after decompression, and stop at the cap.
    const reader = res.body.getReader();
    const chunks = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > LIMITS.maxBytes) {
        await reader.cancel();
        return { invalid: 'too-large' };
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const c of chunks) {
      bytes.set(c, offset);
      offset += c.byteLength;
    }
    let text;
    try {
      text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    } catch {
      return { invalid: 'bad-encoding' };
    }
    return { text, etag: state.sanitizeEtag(res.headers.get('etag')) };
  } finally {
    clearTimeout(timer);
  }
}

async function applyRules(domains, exceptions, token) {
  // One call: Chrome swaps all rules at once or keeps the old ones.
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: [...ALL_RULE_IDS],
    addRules: buildRules({ domains, exceptions, blockedPageUrl: BLOCKED_PAGE, token }),
  });
}

async function rebuildRules() {
  const [list, exceptions, meta] = await Promise.all([state.getList(), state.getExceptions(), state.getMeta()]);
  if (!meta.token) return;
  const listed = list ? list.domains.filter((d) => isValidDomain(d) && !isNeverFlag(d)) : [];
  await applyRules(listed, Object.keys(exceptions), meta.token);
}

/** Sends open tabs that show a listed site to the warning page. */
async function sweepTabs() {
  const listed = await getListed();
  if (listed.size === 0) return 0;
  const [exceptions, meta] = await Promise.all([state.getExceptions(), state.getMeta()]);
  const tabs = await chrome.tabs.query({});
  let count = 0;
  for (const tab of tabs) {
    if (tab.discarded) continue; // the blocking rule catches it when it loads
    const url = tab.pendingUrl || tab.url;
    const host = hostnameOf(url);
    const entry = host && findListed(host, listed);
    if (!entry || exceptions[entry]) continue;
    try {
      await chrome.tabs.update(tab.id, { url: `${BLOCKED_PAGE}?t=${meta.token}#${url}` });
      count++;
    } catch {
      // The tab closed meanwhile.
    }
  }
  return count;
}

// ---- sites the user chose to continue on ----------------------------------
async function setException(entry, on) {
  const exceptions = await state.getExceptions();
  if (on) exceptions[entry] = { addedAt: Date.now() };
  else delete exceptions[entry];
  await state.setExceptions(exceptions);
  const domains = Object.keys(exceptions);
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: [RULE_IDS.ALLOW],
    addRules: buildRules({ domains: [], exceptions: domains, blockedPageUrl: '', token: '' }),
  });
  await syncReminders(domains);
}

async function syncReminders(domains) {
  if (!domains) domains = Object.keys(await state.getExceptions());
  const existing = await chrome.scripting.getRegisteredContentScripts({ ids: [REMINDER_ID] });
  if (domains.length === 0) {
    if (existing.length) await chrome.scripting.unregisterContentScripts({ ids: [REMINDER_ID] });
    return;
  }
  const script = {
    id: REMINDER_ID,
    js: ['content/reminder.js'],
    matches: reminderMatches(domains),
    runAt: 'document_end',
    allFrames: false,
    persistAcrossSessions: true,
  };
  if (existing.length) await chrome.scripting.updateContentScripts([script]);
  else await chrome.scripting.registerContentScripts([script]);
}

// ---- notices -----------------------------------------------------------------
function openNotice(reason) {
  return chrome.tabs.create({ url: chrome.runtime.getURL(`pages/notice.html?reason=${reason}`), active: false });
}

async function checkListNotices(meta, list) {
  const now = Date.now();
  let changed = false;
  if (list && now - list.modified > TIMING.deadAfterMs && meta.notices.listOldFor !== list.version) {
    meta.notices.listOldFor = list.version;
    changed = true;
    await openNotice('list-old');
  }
  const lastContact = meta.lastSuccessAt || meta.installedAt;
  if (lastContact && now - lastContact > TIMING.deadAfterMs && now - meta.notices.unreachableAt > TIMING.deadAfterMs) {
    meta.notices.unreachableAt = now;
    changed = true;
    await openNotice('list-unreachable');
  }
  if (changed) await state.setMeta(meta);
}

async function checkAccess() {
  const ok = await chrome.permissions.contains(SITE_ACCESS);
  const meta = await state.getMeta();
  await chrome.action.setBadgeText({ text: ok ? '' : '!' });
  if (ok) {
    if (meta.notices.accessAt) {
      meta.notices.accessAt = 0;
      await state.setMeta(meta);
    }
    return;
  }
  await chrome.action.setBadgeBackgroundColor({ color: '#b42318' });
  if (!meta.notices.accessAt) {
    meta.notices.accessAt = Date.now();
    await state.setMeta(meta);
    await openNotice('access-lost');
  }
}

// ---- messages ----------------------------------------------------------------
function onMessage(msg, sender, sendResponse) {
  const kind = senderKind(sender, chrome.runtime.id, EXT_ORIGIN);
  const clean = kind && checkMessage(msg, kind);
  if (!clean) return false; // ignored without a reply
  HANDLERS[clean.type](clean, sender).then(sendResponse, (err) => {
    console.error('LookTwice:', err);
    sendResponse({ ok: false });
  });
  return true;
}

async function listSummary() {
  const [list, meta] = await Promise.all([state.getList(), state.getMeta()]);
  const now = Date.now();
  let status = 'missing';
  if (list) {
    const age = now - list.modified;
    status = age > TIMING.deadAfterMs ? 'old' : age > TIMING.staleAfterMs ? 'stale' : 'ok';
  }
  return {
    status,
    count: list ? list.count : 0,
    version: list ? list.version : null,
    modified: list ? list.modified : 0,
    source: list ? list.source : null,
    lastSuccessAt: meta.lastSuccessAt,
    lastChangeAt: meta.lastChangeAt,
    failures: meta.failures,
    lastError: meta.lastError,
    name: LIST_INFO.name,
    homepage: LIST_INFO.homepage,
  };
}

/** Checks a warning-page request: token from our rule, a listed http(s) site. */
async function checkBlocked(msg) {
  const meta = await state.getMeta();
  if (!meta.token || msg.token !== meta.token) return { ok: false, reason: 'token' };
  const host = hostnameOf(msg.url);
  if (!host) return { ok: false, reason: 'url' };
  const entry = findListed(host, await getListed());
  if (!entry) return { ok: false, reason: 'not-listed' };
  return { ok: true, host, entry, url: new URL(msg.url).href };
}

const HANDLERS = {
  async 'blocked:info'(msg) {
    const check = await checkBlocked(msg);
    if (!check.ok) return check;
    return { ok: true, host: check.host, entry: check.entry, list: { name: LIST_INFO.name, homepage: LIST_INFO.homepage } };
  },

  async 'blocked:continue'(msg, sender) {
    const check = await checkBlocked(msg);
    if (!check.ok) return check;
    await setException(check.entry, true);
    await chrome.tabs.update(sender.tab.id, { url: check.url });
    return { ok: true };
  },

  async leave(msg, sender) {
    await chrome.tabs.update(sender.tab.id, { url: 'chrome://newtab/' });
    return { ok: true };
  },

  async 'reminder:status'(msg, sender) {
    const host = hostnameOf(sender.url);
    const exceptions = await state.getExceptions();
    const entry = host && findListed(host, new Set(Object.keys(exceptions)));
    return { show: Boolean(entry), kind: 'continued' };
  },

  async 'popup:status'(msg) {
    let site;
    if (msg.url.startsWith(BLOCKED_PAGE)) {
      const hash = msg.url.indexOf('#');
      site = { state: 'blocked', host: hash >= 0 ? hostnameOf(msg.url.slice(hash + 1)) : null };
    } else {
      const host = hostnameOf(msg.url);
      if (!host) {
        site = { state: 'unsupported' };
      } else {
        const entry = findListed(host, await getListed());
        const exceptions = await state.getExceptions();
        site = !entry ? { state: 'clear', host } : { state: exceptions[entry] ? 'continued' : 'listed', host, entry };
      }
    }
    return { site, list: await listSummary() };
  },

  async 'settings:get'() {
    const exceptions = await state.getExceptions();
    return {
      exceptions: Object.entries(exceptions)
        .map(([domain, info]) => ({ domain, addedAt: info.addedAt }))
        .sort((a, b) => a.domain.localeCompare(b.domain)),
      list: await listSummary(),
    };
  },

  async 'settings:remove'(msg) {
    await setException(msg.domain, false);
    return { ok: true };
  },

  async 'settings:check'() {
    const result = await updateList();
    return { ok: true, status: result.status };
  },

  async 'notice:open-extensions'() {
    await chrome.tabs.create({ url: `chrome://extensions/?id=${chrome.runtime.id}` });
    return { ok: true };
  },
};
