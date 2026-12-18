// LookTwice background service worker.
//
// What it does:
//  - downloads the public scam list once a day (the only automatic request),
//  - turns it into Chrome blocking rules that send listed sites to the
//    warning page before they load,
//  - scores shop pages from a summary that content/check.js sends, and shows
//    the amber caution on suspicious ones,
//  - remembers flagged sites and shows a reminder there,
//  - looks up a domain's age at its registry, only when the user clicks.
// It never sends the sites you visit anywhere on its own.

import { LIST_SOURCES, LIST_INFO, LIMITS, TIMING, AGE_LOOKUP, TEST_DOMAIN } from './lib/config.js';
import { hostnameOf, findListed, isValidDomain } from './lib/hostname.js';
import { isNeverFlag } from './lib/neverflag.js';
import { parseList, decideUpdate } from './lib/listparse.js';
import { buildRules, allowRules, reminderMatches, ALL_RULE_IDS, RULE_IDS } from './lib/rules.js';
import { checkMessage, senderKind } from './lib/messages.js';
import { splitHost } from './lib/address.js';
import { scorePage, addressSigns, isWellKnown } from './lib/score.js';
import { describeSigns, describeAge } from './lib/signs.js';
import { checkLinks } from './lib/links.js';
import { ageLookupUrl, registrationTime } from './lib/rdap.js';
import * as state from './lib/state.js';
import * as session from './lib/session.js';
import { text } from './lib/text.js';

// Incognito windows have a LookTwice worker of their own. It answers the pages
// there and writes nothing to disk. The normal worker does everything else:
// the list, the blocking rules (Chrome uses them in all windows) and notices.
const { INCOGNITO } = session;

const EXT_ORIGIN = self.location.origin;
const BLOCKED_PAGE = `${EXT_ORIGIN}/pages/blocked.html`;
const CAUTION_PAGE = `${EXT_ORIGIN}/pages/caution.html`;
const REMINDER_ID = 'looktwice-reminder';
const CAUTION_REMINDER_ID = 'looktwice-caution';
const REMINDER_FILES = ['content/card.js', 'content/reminder.js'];
const ALARM_DAILY = 'list-daily';
const ALARM_RETRY = 'list-retry';
const SITE_ACCESS = { origins: ['http://*/*', 'https://*/*'] };

// ---- startup -------------------------------------------------------------
// Listeners are registered synchronously so Chrome can wake the worker for them.
chrome.runtime.onInstalled.addListener(() => run(start()));
chrome.runtime.onStartup.addListener(() => run(start()));
chrome.alarms.onAlarm.addListener((alarm) => run(onAlarm(alarm)));
chrome.runtime.onMessage.addListener(onMessage);
chrome.tabs.onRemoved.addListener((tabId) => run(onTabClosed(tabId)));
chrome.storage.onChanged.addListener(onStorageChanged);
if (!INCOGNITO) {
  chrome.permissions.onRemoved.addListener(() => run(inTurn(checkAccess)));
  chrome.permissions.onAdded.addListener(() => run(inTurn(checkAccess)));
}

function run(promise) {
  promise.catch((err) => console.error('LookTwice:', err));
}

let turns = Promise.resolve();

/**
 * Runs jobs that change stored data or blocking rules one after another, so
 * two jobs can't undo each other's work. A job must not wait for inTurn itself.
 */
function inTurn(job) {
  const result = turns.then(job);
  turns = result.catch(() => {});
  return result;
}

async function lockStorage() {
  // Content scripts may not read or write LookTwice's storage.
  try {
    await chrome.storage.local.setAccessLevel({ accessLevel: 'TRUSTED_CONTEXTS' });
  } catch (err) {
    console.error('LookTwice: could not lock storage', err);
  }
}

let starting = null;

/** Once each time the worker starts. */
function start() {
  starting ??= INCOGNITO ? inTurn(syncPasses) : doStart();
  return starting;
}

async function doStart() {
  await lockStorage();
  await ensureAlarm();
  // Chrome forgets this flag when it closes and when LookTwice is updated or
  // switched off. Then everything is put back in place from what is stored.
  const { ready } = await chrome.storage.session.get('ready');
  const fresh = ready !== true || !(await state.getMeta()).token;
  if (fresh) {
    await inTurn(setUp);
    await sweepTabs();
    await chrome.storage.session.set({ ready: true });
  }
  const meta = await state.getMeta();
  const due = since(meta.lastSuccessAt) > TIMING.checkEveryMinutes * 60 * 1000;
  if (due && (fresh || since(meta.lastAttemptAt) > 5 * 60 * 1000)) await updateList();
}

/** Time since a stored moment. A moment in the future means the clock was changed: don't trust it. */
function since(time) {
  const ms = Date.now() - time;
  return ms < 0 ? Infinity : ms;
}

async function setUp() {
  const meta = await state.getMeta();
  meta.token ??= await tokenInRules() ?? state.newToken();
  if (!meta.installedAt) meta.installedAt = Date.now();
  if (!(await state.getList())) meta.lastSuccessAt = 0; // missing or damaged: download it now
  await state.setMeta(meta);
  await rebuildRules(meta.token);
  await syncReminders();
  await syncCautions();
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
  listedCache ??= new Set(await listedDomains());
  return listedCache;
}

/** The sites on the list. If the stored list is lost, Chrome's blocking rules still have them. */
async function listedDomains() {
  let domains = (await state.getList())?.domains;
  if (!domains) {
    const [rule] = await chrome.declarativeNetRequest.getDynamicRules({ ruleIds: [RULE_IDS.REDIRECT] });
    domains = (rule?.condition.requestDomains || []).filter((d) => d !== TEST_DOMAIN);
  }
  return domains.filter((d) => isValidDomain(d) && !isNeverFlag(d));
}

let updating = null;

/** Checks for a new list. Only one check runs at a time. */
function updateList() {
  updating ??= doUpdate().finally(() => { updating = null; });
  return updating;
}

async function doUpdate() {
  const now = Date.now();
  const before = await inTurn(async () => {
    const meta = await state.getMeta();
    meta.lastAttemptAt = now;
    await state.setMeta(meta);
    return { meta, hasList: Boolean(await state.getList()) };
  });
  const errors = [];
  for (let source = 0; source < LIST_SOURCES.length; source++) {
    // Planned before each download, so there is a next try even if Chrome
    // stops the worker halfway. Calling Chrome also keeps the worker awake.
    await planRetry(before.meta.failures);
    let res;
    try {
      const url = LIST_SOURCES[source];
      res = await download(url, before.hasList ? before.meta.etags[url] : null);
    } catch (err) {
      // Only an unreachable host moves on to the next copy.
      errors.push(`${source}:${err?.message || 'error'}`);
      continue;
    }
    const result = await inTurn(() => install(res, source, now));
    await chrome.alarms.clear(ALARM_RETRY);
    return result;
  }
  return inTurn(async () => {
    const meta = await state.getMeta();
    meta.failures += 1;
    meta.lastError = 'unreachable';
    return finish(meta, await state.getList(), { status: 'failed', errors });
  });
}

/** A new list is in place, possibly stored by LookTwice's other worker. */
function onStorageChanged(changes, area) {
  if (area !== 'local' || !changes.list) return;
  listedCache = null;
  run(sweepTabs()); // sites listed while they were open
}

async function planRetry(failures) {
  const delays = TIMING.retryMinutes;
  await chrome.alarms.create(ALARM_RETRY, { delayInMinutes: delays[Math.min(failures, delays.length - 1)] });
}

/** Checks an answer from a list host and, if it's a good new list, puts it to use. */
async function install(res, source, now) {
  const url = LIST_SOURCES[source];
  const [current, meta] = await Promise.all([state.getList(), state.getMeta()]);
  meta.token ??= await tokenInRules() ?? state.newToken();
  meta.lastSuccessAt = now;
  meta.failures = 0;
  meta.lastError = null;

  // A bad download is never replaced by another copy: keep the current list.
  const parsed = res.text === undefined ? null : parseList(res.text, { ...LIMITS, titlePrefix: LIST_INFO.titlePrefix, now });
  const error = res.invalid || (parsed && !parsed.ok && parsed.error);
  if (error) {
    meta.pendingBig = null; // a big change must be seen for 48 hours without a break
    meta.lastError = `rejected:${error}`;
    return finish(meta, current, { status: 'rejected', error, source });
  }
  const decision = parsed && decideUpdate(parsed, current, meta.pendingBig, now, LIMITS);
  meta.pendingBig = decision ? decision.pendingBig : null; // no new list: a big change is gone again
  if (decision?.action === 'hold') return finish(meta, current, { status: 'held', source });
  if (!decision || decision.action === 'same') {
    if (res.etag) meta.etags[url] = res.etag;
    await rebuildRules(meta.token); // in case Chrome lost them
    return finish(meta, current, { status: 'unchanged', source });
  }

  const list = { version: parsed.version, modified: parsed.modified, fetchedAt: now, source, domains: parsed.domains };
  await applyRules(list.domains, Object.keys(await state.getExceptions()), meta.token);
  await state.setList(list); // open tabs are checked in onStorageChanged
  meta.etags = res.etag ? { [url]: res.etag } : {};
  meta.lastChangeAt = now;
  const count = list.domains.length;
  return finish(meta, { ...list, count }, { status: 'updated', source, version: list.version, count });
}

async function finish(meta, list, result) {
  await state.setMeta(meta);
  await checkListNotices(meta, list);
  return result;
}

async function download(url, etag) {
  const headers = etag ? { 'If-None-Match': etag } : {};
  return request(url, headers, TIMING.fetchTimeoutMs, LIMITS.maxBytes, async (res, body) => {
    if (res.status === 304 && etag) return { notModified: true };
    if (res.status !== 200) throw new Error(`http-${res.status}`);
    const bytes = await body();
    if (!bytes) return { invalid: 'too-large' };
    let text;
    try {
      text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    } catch {
      return { invalid: 'bad-encoding' };
    }
    return { text, etag: state.sanitizeEtag(res.headers.get('etag')) };
  });
}

/** The only place LookTwice makes a request. body() gives the bytes, or null if over the cap. */
async function request(url, headers, timeoutMs, maxBytes, use) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      cache: 'no-store',
      credentials: 'omit', // no cookies: the request isn't tied to any account
      referrerPolicy: 'no-referrer',
      redirect: 'error',
      signal: controller.signal,
      headers,
    });
    return await use(res, async () => {
      // Count bytes as they arrive, after decompression, and stop at the cap.
      const reader = res.body.getReader();
      const chunks = [];
      let size = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > maxBytes) {
          await reader.cancel();
          return null;
        }
        chunks.push(value);
      }
      return new Uint8Array(await new Blob(chunks).arrayBuffer());
    });
  } finally {
    clearTimeout(timer);
  }
}

async function applyRules(domains, exceptions, token) {
  // One call: Chrome swaps all rules at once or keeps the old ones.
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: [...ALL_RULE_IDS],
    addRules: buildRules({ domains: [TEST_DOMAIN, ...domains], exceptions, blockedPageUrl: BLOCKED_PAGE, token }),
  });
}

async function rebuildRules(token) {
  const [domains, exceptions] = await Promise.all([listedDomains(), state.getExceptions()]);
  await applyRules(domains, Object.keys(exceptions), token);
}

/** The token in Chrome's blocking rule, or null. */
async function tokenInRules() {
  const [rule] = await chrome.declarativeNetRequest.getDynamicRules({ ruleIds: [RULE_IDS.REDIRECT] });
  return /\?t=([0-9a-f]{32})#/.exec(rule?.action.redirect?.regexSubstitution)?.[1] ?? null;
}

/** The token that marks a warning as LookTwice's own. If the stored one is lost, the blocking rule still has it. */
const warningToken = async () => (await state.getMeta()).token ?? tokenInRules();

/** Sends open tabs that show a listed site to the warning page. */
async function sweepTabs() {
  const listed = await getListed();
  if (listed.size === 0) return 0;
  const token = await warningToken();
  const tabs = await chrome.tabs.query({});
  let count = 0;
  for (const tab of tabs) {
    if (tab.discarded) continue; // the blocking rule catches it when it loads
    const url = tab.pendingUrl || tab.url;
    const host = hostnameOf(url);
    const entry = host && findListed(host, listed);
    if (!entry || await chosen(host, tab.id)) continue;
    try {
      await chrome.tabs.update(tab.id, { url: `${BLOCKED_PAGE}?t=${token}#${url}` });
      count++;
    } catch {
      // The tab closed meanwhile.
    }
  }
  return count;
}

// ---- sites the user chose to continue on ----------------------------------
/** Did the user choose to open this reported site: for good, or in this Incognito tab? */
async function chosen(host, tabId) {
  const [exceptions, passes] = await Promise.all([state.getExceptions(), session.getPasses()]);
  return findListed(host, new Set([...Object.keys(exceptions), ...(passes[tabId] || [])])) !== null;
}

/** Lets each Incognito tab open the sites the user chose there. Only Incognito uses session rules. */
async function syncPasses() {
  const [old, passes] = await Promise.all([chrome.declarativeNetRequest.getSessionRules(), session.getPasses()]);
  await chrome.declarativeNetRequest.updateSessionRules({
    removeRuleIds: old.map((rule) => rule.id),
    addRules: Object.entries(passes).flatMap(([tabId, domains], i) => allowRules(domains, 2 * i + 1, Number(tabId))),
  });
}

async function onTabClosed(tabId) {
  await session.removeTab(tabId);
  if (INCOGNITO) await inTurn(syncPasses);
}

const setException = (entry, on) => inTurn(async () => {
  const exceptions = await state.getExceptions();
  if (on) exceptions[entry] = { addedAt: Date.now() };
  else delete exceptions[entry];
  await state.setExceptions(exceptions);
  const domains = Object.keys(exceptions);
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: [RULE_IDS.ALLOW, RULE_IDS.ALLOW_FRAME],
    addRules: buildRules({ domains: [], exceptions: domains, blockedPageUrl: '', token: '' }),
  });
  await syncReminders(domains);
});

async function syncReminders(domains) {
  if (!domains) domains = Object.keys(await state.getExceptions());
  await syncScript(REMINDER_ID, domains, true);
}

/** Registers the reminder for exactly these sites. Other sites never load it. */
async function syncScript(id, domains, persist) {
  const existing = await chrome.scripting.getRegisteredContentScripts({ ids: [id] });
  if (domains.length === 0) {
    if (existing.length) await chrome.scripting.unregisterContentScripts({ ids: [id] });
    return;
  }
  const script = {
    id,
    js: REMINDER_FILES,
    matches: reminderMatches(domains),
    runAt: 'document_end',
    allFrames: false,
    persistAcrossSessions: persist,
  };
  if (existing.length) await chrome.scripting.updateContentScripts([script]);
  else await chrome.scripting.registerContentScripts([script]);
}

// ---- the amber caution ---------------------------------------------------------
async function syncCautions() {
  // Chrome would use the script in normal windows too. In Incognito, every page asks instead.
  if (INCOGNITO) return;
  await syncScript(CAUTION_REMINDER_ID, Object.keys(await session.getCautions()), false);
}

/** The shop an address belongs to ("example.co.uk"), or null. */
function shopOf(url) {
  const host = hostnameOf(url);
  const address = host && splitHost(host);
  return address && isValidDomain(address.domain) ? { host, domain: address.domain } : null;
}

/** The caution for the shop in this tab, or null. */
async function cautionFor(url) {
  const shop = shopOf(url);
  const cautions = shop ? await session.getCautions() : {};
  return shop && Object.hasOwn(cautions, shop.domain) ? { ...cautions[shop.domain], ...shop } : null;
}

async function markTab(tabId) {
  await chrome.action.setBadgeBackgroundColor({ tabId, color: '#b54708' });
  await chrome.action.setBadgeText({ tabId, text: '!' }); // Chrome clears it when the tab moves on
}

async function showCaution(tabId) {
  await markTab(tabId);
  await chrome.scripting.executeScript({ target: { tabId }, files: [...REMINDER_FILES, 'content/caution.js'] });
}

/** Which reminder a page gets: 'continued', 'caution' or null. */
async function reminderFor(sender) {
  const host = hostnameOf(sender.url);
  // The list may have dropped the site since the user chose to continue.
  if (host && findListed(host, await getListed()) && await chosen(host, sender.tab.id)) return 'continued';
  return await cautionFor(sender.url) ? 'caution' : null;
}

const trustedShops = async () => ({ ...(await state.getTrusted()), ...(await session.getTrusted()) });

/** Scores a shop page and shows the caution if it's suspicious. */
async function checkPage(features, sender) {
  const shop = shopOf(sender.url);
  if (!shop) return;
  const tabId = sender.tab.id;

  // Second list check: catches a listed page that a site served from its own
  // offline cache, which Chrome's blocking rules don't see.
  const listed = findListed(shop.host, await getListed());
  if (listed) {
    if (await chosen(shop.host, tabId)) return;
    await chrome.tabs.update(tabId, { url: `${BLOCKED_PAGE}?t=${await warningToken()}#${sender.url}` });
    return;
  }
  if (isWellKnown(shop.domain) || Object.hasOwn(await trustedShops(), shop.domain)) return;

  const known = (await session.getCautions())[shop.domain];
  const result = scorePage(shop.host, features, { registeredAt: await session.getAge(shop.domain) });
  if (known) {
    // Already flagged: the small reminder covers it, except where you'd pay. A shop
    // that moves you on at once can't use up the full caution: it has to be seen.
    if (features.payment || !known.seen) await showCaution(tabId);
    return;
  }
  if (!result.amber) return;
  await session.setCaution(shop.domain, { signs: result.signs, at: Date.now(), quiet: false });
  await inTurn(syncCautions);
  await showCaution(tabId);
}

/** Asks the domain's registry when it was registered. Only called after a click. */
async function lookUpAge(domain) {
  const known = await session.getAge(domain);
  if (known) return known;
  const url = ageLookupUrl(domain);
  if (!url) return 0;
  try {
    const text = await request(url, { Accept: 'application/rdap+json' }, AGE_LOOKUP.timeoutMs, AGE_LOOKUP.maxBytes, async (res, body) => {
      const bytes = res.status === 200 ? await body() : null;
      return bytes ? new TextDecoder().decode(bytes) : '';
    });
    const registeredAt = registrationTime(text, domain);
    if (registeredAt) await session.setAge(domain, registeredAt);
    return registeredAt;
  } catch {
    return 0; // offline, or the registry didn't answer
  }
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
  HANDLERS[clean.type](clean, sender).then(sendResponse, async (err) => {
    sendResponse({ ok: false });
    // The tab was closed or went to another page meanwhile: nothing is wrong.
    const tab = sender.tab && await chrome.tabs.get(sender.tab.id).catch(() => null);
    if (!sender.tab || (tab?.status === 'complete' && tab.url === sender.url)) console.error('LookTwice:', err);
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
  const token = await warningToken();
  if (!token || msg.token !== token) return { ok: false, reason: 'token' };
  const host = hostnameOf(msg.url);
  if (!host) return { ok: false, reason: 'url' };
  if (host === TEST_DOMAIN) return { ok: true, host, entry: host, test: true };
  const entry = findListed(host, await getListed());
  if (!entry) return { ok: false, reason: 'not-listed' };
  return { ok: true, host, entry, url: new URL(msg.url).href };
}

const HANDLERS = {
  async 'blocked:info'(msg) {
    const check = await checkBlocked(msg);
    if (!check.ok) return check;
    const list = await state.getList();
    return {
      ok: true,
      host: check.host,
      entry: check.entry,
      test: check.test === true,
      links: checkLinks(check.entry, text),
      reasons: describeSigns(addressSigns(check.host), text).lines,
      list: { name: LIST_INFO.name, homepage: LIST_INFO.homepage, modified: list ? list.modified : 0 },
    };
  },

  async 'blocked:continue'(msg, sender) {
    const check = await checkBlocked(msg);
    if (!check.ok) return check;
    if (check.test) return { ok: false, reason: 'test' };
    if (INCOGNITO) {
      await session.addPass(sender.tab.id, check.entry);
      await inTurn(syncPasses);
    } else {
      await setException(check.entry, true);
    }
    await chrome.tabs.update(sender.tab.id, { url: check.url });
    return { ok: true };
  },

  async leave(msg, sender) {
    await chrome.tabs.update(sender.tab.id, { url: 'chrome://newtab/' });
    return { ok: true };
  },

  async 'reminder:status'(msg, sender) {
    const kind = await reminderFor(sender);
    if (kind === 'caution') await markTab(sender.tab.id);
    return { show: kind !== null, kind };
  },

  async 'incognito:page'(msg, sender) {
    if (!INCOGNITO || !(await reminderFor(sender))) return { ok: false };
    await chrome.scripting.executeScript({ target: { tabId: sender.tab.id }, files: REMINDER_FILES });
    return { ok: true };
  },

  async 'page:features'(msg, sender) {
    await checkPage(msg.features, sender);
    return { ok: true };
  },

  async 'caution:info'(msg, sender) {
    const full = sender.url.startsWith(CAUTION_PAGE);
    const url = full ? await session.getHidden(sender.tab.id) : sender.url;
    const caution = url && await cautionFor(url);
    if (!caution) return { show: false };
    const { lead, lines } = describeSigns(caution.signs, text);
    const registeredAt = await session.getAge(caution.domain);
    return {
      show: true,
      host: caution.host,
      domain: caution.domain,
      quiet: caution.quiet === true,
      lead,
      signs: lines,
      age: registeredAt ? describeAge(registeredAt, text) : null,
      links: checkLinks(caution.domain, text),
    };
  },

  async 'caution:age'(msg, sender) {
    const caution = await cautionFor(sender.url);
    if (!caution) return { ok: false };
    const registeredAt = await lookUpAge(caution.domain);
    if (!registeredAt) return { ok: false, age: text('ageUnknown') };
    return { ok: true, age: describeAge(registeredAt, text) };
  },

  async 'caution:tampered'(msg, sender) {
    const caution = await cautionFor(sender.url);
    if (!caution || caution.quiet) return { ok: false };
    await session.setHidden(sender.tab.id, sender.url);
    await chrome.tabs.update(sender.tab.id, { url: CAUTION_PAGE });
    return { ok: true };
  },

  async 'caution:seen'(msg, sender) {
    const caution = await cautionFor(sender.url);
    if (!caution) return { ok: false };
    await session.setCaution(caution.domain, { seen: true });
    return { ok: true };
  },

  async 'caution:return'(msg, sender) {
    // The user saw the full page and wants to go on: don't take over again.
    const url = await session.getHidden(sender.tab.id);
    const shop = url && shopOf(url);
    if (!shop) return { ok: false };
    await session.setCaution(shop.domain, { quiet: true, seen: true });
    await session.removeHidden(sender.tab.id);
    await chrome.tabs.update(sender.tab.id, { url });
    return { ok: true };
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
        const caution = entry ? null : await cautionFor(msg.url);
        const shop = shopOf(msg.url);
        if (entry) {
          site = { state: await chosen(host, msg.tabId) ? 'continued' : 'listed', host, entry };
        } else if (caution) {
          site = { state: 'caution', host, ...describeSigns(caution.signs, text) };
        } else {
          const trusted = shop && Object.hasOwn(await trustedShops(), shop.domain);
          const { lines } = describeSigns(addressSigns(host), text);
          site = trusted ? { state: 'trusted', host } : lines.length ? { state: 'named', host, lines } : { state: 'clear', host };
        }
        const registeredAt = shop ? await session.getAge(shop.domain) : 0;
        site.age = registeredAt ? describeAge(registeredAt, text) : null;
        site.canCheckAge = Boolean(shop) && !entry;
      }
    }
    return { site, list: await listSummary() };
  },

  async 'popup:age'(msg) {
    const tab = await chrome.tabs.get(msg.tabId);
    const shop = shopOf(tab.url || '');
    if (!shop) return { ok: false, age: text('ageUnknown') };
    const registeredAt = await lookUpAge(shop.domain);
    if (!registeredAt) return { ok: false, age: text('ageUnknown') };
    // A new address can tip the score, so the page is checked once more.
    await chrome.tabs.sendMessage(tab.id, { type: 'recheck' }, { frameId: 0 }).catch(() => {});
    return { ok: true, age: describeAge(registeredAt, text) };
  },

  async 'settings:get'() {
    const rows = (sites, key) => Object.entries(sites)
      .map(([domain, info]) => ({ domain, addedAt: info[key] }))
      .sort((a, b) => a.domain.localeCompare(b.domain));
    return {
      exceptions: rows(await state.getExceptions(), 'addedAt'),
      cautions: rows(await session.getCautions(), 'at'),
      trusted: rows(await trustedShops(), 'addedAt'),
      list: await listSummary(),
    };
  },

  async 'settings:trust'(msg) {
    const cautions = await session.getCautions();
    if (!Object.hasOwn(cautions, msg.domain)) return { ok: false };
    await inTurn(async () => {
      if (INCOGNITO) await session.setTrusted(msg.domain, true);
      else await state.setTrusted({ ...(await state.getTrusted()), [msg.domain]: { addedAt: Date.now() } });
      await session.removeCaution(msg.domain);
      await syncCautions();
    });
    return { ok: true };
  },

  async 'settings:untrust'(msg) {
    await inTurn(async () => {
      const trusted = await state.getTrusted();
      delete trusted[msg.domain];
      await state.setTrusted(trusted);
      await session.setTrusted(msg.domain, false);
    });
    return { ok: true };
  },

  async 'settings:test'() {
    await chrome.tabs.create({ url: `http://${TEST_DOMAIN}/` });
    return { ok: true };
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

run(start()); // last, when everything above is in place
