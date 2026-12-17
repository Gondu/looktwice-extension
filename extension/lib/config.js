// Every address LookTwice may contact on its own. The manifest's
// connect-src allows exactly these hosts, and tests/static_checks.py fails
// if the two lists ever differ.
export const LIST_SOURCES = Object.freeze([
  'https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/fake-onlydomains.txt',
  'https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/wildcard/fake-onlydomains.txt',
  'https://codeberg.org/hagezi/mirror2/raw/branch/main/dns-blocklists/wildcard/fake-onlydomains.txt',
  'https://gitlab.com/hagezi/mirror/-/raw/main/dns-blocklists/wildcard/fake-onlydomains.txt',
]);

export const LIST_INFO = Object.freeze({
  name: "HaGeZi's Fake",
  homepage: 'https://github.com/hagezi/dns-blocklists',
  // The first header line must start with this, or the download is rejected.
  titlePrefix: "HaGeZi's Fake",
});

export const LIMITS = Object.freeze({
  maxBytes: 5 * 1024 * 1024, // the real file is about 170 KB
  minEntries: 2000,
  maxEntries: 100000,
  // A change bigger than this is only accepted after it has been seen
  // for 48 hours, so one bad upstream day can't wipe the list.
  bigChangeRatio: 0.4,
  bigChangeConfirmMs: 48 * 60 * 60 * 1000,
  maxUrlLength: 8192,
});

export const TIMING = Object.freeze({
  checkEveryMinutes: 24 * 60,
  fetchTimeoutMs: 30 * 1000,
  retryMinutes: Object.freeze([5, 30, 120, 360]),
  staleAfterMs: 7 * 24 * 60 * 60 * 1000,
  deadAfterMs: 30 * 24 * 60 * 60 * 1000,
});

export const PROJECT_URL = 'https://github.com/Gondu/looktwice-extension';
