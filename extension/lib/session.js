// What LookTwice remembers only until Chrome is closed, never on disk: shops
// that got a caution, domain ages the user looked up, and tabs where a page
// tried to hide the caution.
//
// Incognito windows have their own LookTwice worker (manifest: "split").
// Chrome shares chrome.storage between that worker and the normal one, so
// what belongs to Incognito goes into a database instead. Chrome keeps it in
// memory and erases it with the last Incognito window.
//
// Changes run one after another, so two tabs can't overwrite each other.

export const INCOGNITO = chrome.extension.inIncognitoContext;

const MAX = 300;
const KEYS = ['cautions', 'ages', 'hidden', 'trusted', 'passes'];

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

function database(mode, use) {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open('incognito', 1);
    opening.onupgradeneeded = () => opening.result.createObjectStore('data');
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const job = db.transaction('data', mode);
      const request = use(job.objectStore('data'));
      job.oncomplete = () => resolve(request.result);
      job.onabort = () => reject(job.error);
      db.close(); // once the job is done
    };
  });
}

const memory = INCOGNITO ? {
  get: async () => (await database('readonly', (data) => data.get('all'))) || {},
  set: (all) => database('readwrite', (data) => data.put(all, 'all')),
} : chrome.storage.session;

async function read() {
  const stored = await memory.get(KEYS);
  return Object.fromEntries(KEYS.map((key) => [key, isObj(stored[key]) ? stored[key] : {}]));
}

let queue = Promise.resolve();

/** Runs change(data) on the current data and saves the result. */
function update(change) {
  const job = queue.then(async () => {
    const data = await read();
    const result = change(data);
    for (const key of KEYS) {
      const names = Object.keys(data[key]);
      for (const name of names.slice(0, Math.max(0, names.length - MAX))) delete data[key][name]; // oldest first
    }
    await memory.set(data);
    return result;
  });
  queue = job.catch(() => {});
  return job;
}

/** {domain: {signs, at, quiet, seen}}. seen: the full caution was up long enough to read, or closed. */
export const getCautions = async () => (await read()).cautions;

export const setCaution = (domain, info) => update(({ cautions }) => {
  cautions[domain] = { ...cautions[domain], ...info };
});

export const removeCaution = (domain) => update(({ cautions }) => { delete cautions[domain]; });

/** Registration time of a domain the user asked about, or 0. */
export const getAge = async (domain) => (await read()).ages[domain]?.registeredAt || 0;

export const setAge = (domain, registeredAt) => update(({ ages }) => { ages[domain] = { registeredAt }; });

/** The address a tab showed before LookTwice took over with the full page. */
export const getHidden = async (tabId) => (await read()).hidden[tabId]?.url || null;

export const setHidden = (tabId, url) => update(({ hidden }) => {
  // A page can make its address huge, so that it no longer fits in memory.
  hidden[tabId] = { url: url.length <= 8192 ? url : `${new URL(url).origin}/` };
});

export const removeHidden = (tabId) => update(({ hidden }) => { delete hidden[tabId]; });

// ---- Incognito only: choices that end with it --------------------------------
/** {domain: {addedAt}} for shops the user turned caution warnings off for. */
export const getTrusted = async () => (await read()).trusted;

export const setTrusted = (domain, on) => update(({ trusted }) => {
  if (on) trusted[domain] = { addedAt: Date.now() };
  else delete trusted[domain];
});

/** {tabId: [domains]} for reported sites the user chose to open in that tab. */
export const getPasses = async () => (await read()).passes;

export const addPass = (tabId, domain) => update(({ passes }) => {
  passes[tabId] = [...new Set([...(passes[tabId] || []), domain])];
});

/** Forgets a closed tab. */
export const removeTab = (tabId) => update(({ hidden, passes }) => {
  delete hidden[tabId];
  delete passes[tabId];
});
