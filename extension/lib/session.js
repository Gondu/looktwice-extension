// What LookTwice remembers only until Chrome is closed (chrome.storage.session
// is kept in memory, never on disk): shops that got a caution, domain ages
// the user looked up, and tabs where a page tried to hide the caution.
// Changes run one after another, so two tabs can't overwrite each other.

const MAX = 300;
const KEYS = ['cautions', 'ages', 'hidden'];

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

async function read() {
  const stored = await chrome.storage.session.get(KEYS);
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
    await chrome.storage.session.set(data);
    return result;
  });
  queue = job.catch(() => {});
  return job;
}

/** {domain: {signs, at, incognito, quiet}} */
export const getCautions = async () => (await read()).cautions;

export const setCaution = (domain, info) => update(({ cautions }) => {
  cautions[domain] = { ...cautions[domain], ...info };
});

export const removeCaution = (domain) => update(({ cautions }) => { delete cautions[domain]; });

/** Registration time of a domain the user asked about, or 0. */
export const getAge = async (domain) => (await read()).ages[domain]?.registeredAt || 0;

export const setAge = (domain, registeredAt, incognito) => update(({ ages }) => { ages[domain] = { registeredAt, incognito }; });

/** The address a tab showed before LookTwice took over with the full page. */
export const getHidden = async (tabId) => (await read()).hidden[tabId] || null;

export const setHidden = (tabId, info) => update(({ hidden }) => { hidden[tabId] = info; });

export const removeHidden = (tabId) => update(({ hidden }) => { delete hidden[tabId]; });

/** Forgets everything from Incognito windows. Returns true if a caution was among it. */
export const forgetIncognito = () => update((data) => {
  let changed = false;
  for (const key of KEYS) {
    for (const [name, info] of Object.entries(data[key])) {
      if (!info.incognito) continue;
      delete data[key][name];
      if (key === 'cautions') changed = true;
    }
  }
  return changed;
});
