// A tiny test harness that runs in Chrome. No dependencies.
const tests = [];

export function test(name, fn) {
  tests.push({ name, fn });
}

function show(v) {
  return JSON.stringify(v, (k, x) => (x instanceof Set ? [...x] : x));
}

export function eq(actual, expected, label = '') {
  if (show(actual) !== show(expected)) {
    throw new Error(`${label} expected ${show(expected)}, got ${show(actual)}`);
  }
}

export function ok(value, label = 'expected a true value') {
  if (!value) throw new Error(label);
}

export async function runAll() {
  const results = [];
  for (const { name, fn } of tests) {
    const start = performance.now();
    try {
      const info = await fn();
      results.push({ name, ok: true, ms: performance.now() - start, info: info ?? null });
    } catch (err) {
      results.push({ name, ok: false, ms: performance.now() - start, error: String(err && err.stack || err) });
    }
  }
  return results;
}

/** Builds a list file in HaGeZi's format. */
export function makeList({ count = 3000, version = '2026.1217.2014.00', modified = '17 Dec 2026 20:14 UTC',
  title = "HaGeZi's Fake - blocks scams, traps, and fake sites!", entries = null, declared = null, extra = [] } = {}) {
  const lines = entries ?? Array.from({ length: count }, (_, i) => `fake-shop-${i}.example`);
  const all = [...lines, ...extra];
  return [
    `# Title: ${title}`,
    '# Description: test list',
    '# Expires: 8 hours',
    `# Last modified: ${modified}`,
    `# Version: ${version}`,
    '# Syntax: Domains (without subdomains)',
    `# Number of entries: ${declared ?? all.length}`,
    '#',
    ...all,
    '',
  ].join('\n');
}
