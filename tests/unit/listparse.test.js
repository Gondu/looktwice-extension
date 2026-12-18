import { test, eq, ok, makeList } from './harness.js';
import { parseList, decideUpdate } from '/extension/lib/listparse.js';
import { LIMITS, LIST_INFO } from '/extension/lib/config.js';

const NOW = Date.UTC(2026, 11, 17, 21, 0);
const opts = { ...LIMITS, titlePrefix: LIST_INFO.titlePrefix, now: NOW };
const parse = (text) => parseList(text, opts);

test('list: a well-formed list is accepted', () => {
  const r = parse(makeList({ extra: ['francescasonlinesale.com', 'www.francescasonlinesale.com'] }));
  ok(r.ok, JSON.stringify(r));
  eq(r.version, '2026.1217.2014.00');
  eq(r.modified, Date.UTC(2026, 11, 17, 20, 14));
  eq(r.domains.length, 3002);
  ok(new Set(r.domains).has('francescasonlinesale.com'));
  eq([...r.domains].sort(), r.domains, 'sorted');
});

test('list: CRLF line endings and duplicates are fine', () => {
  const r = parse(makeList({ extra: ['dup.example', 'dup.example'] }).replace(/\n/g, '\r\n'));
  ok(r.ok, JSON.stringify(r));
  eq(r.stats.duplicates, 1);
});

test('list: never-flag entries are dropped, not blocked', () => {
  const r = parse(makeList({ extra: ['myshopify.com', 'github.io', 'co.uk', 'francescas.com', 'google.com', 'fake.myshopify.com'] }));
  ok(r.ok);
  for (const d of ['myshopify.com', 'github.io', 'co.uk', 'francescas.com', 'google.com']) ok(!new Set(r.domains).has(d), d);
  ok(new Set(r.domains).has('fake.myshopify.com'), 'a single shop on a platform can still be listed');
  eq(r.stats.neverFlag, 5);
});

test('list: a few bad lines are dropped', () => {
  const bad = ['1.2.3.4', 'localhost', '*.wild.example', 'bad!name.example', 'ünicode.example'];
  const r = parse(makeList({ extra: bad }));
  ok(r.ok, JSON.stringify(r));
  eq(r.stats.invalid, 5);
  for (const d of bad) ok(!new Set(r.domains).has(d), d);
});

test('list: rejects the wrong file', () => {
  eq(parse('<!doctype html><html>Rate limit exceeded</html>').error, 'wrong-title');
  eq(parse(makeList({ title: 'Some Other List' })).error, 'wrong-title');
  eq(parse('').error, 'wrong-title');
  eq(parse(makeList().replace('# Title:', '# Note: x\n# Title:')).error, 'wrong-title', 'title must be the first line');
  eq(parseList(42, opts).error, 'not-text');
});

test('list: rejects bad headers', () => {
  eq(parse(makeList({ version: '1.0' })).error, 'bad-version');
  eq(parse(makeList({ version: '2026.1217.2014.00"},{' })).error, 'bad-version');
  eq(parse(makeList({ modified: 'yesterday' })).error, 'bad-date');
  eq(parse(makeList({ modified: '17 Dec 2027 20:14 UTC' })).error, 'date-in-future');
  for (const version of ['9999.9999.9999.99', '2027.0101.0000.00', '2026.1219.0000.00']) {
    eq(parse(makeList({ version })).error, 'date-in-future', `${version} would block every later list`);
  }
  eq(parse(makeList({ declared: 'many' })).error, 'bad-count');
});

test('list: rejects a cut-off download', () => {
  const r = parse(makeList({ count: 3000, declared: 9626 }));
  eq(r.error, 'count-mismatch');
});

test('list: rejects a file in another format', () => {
  const abp = Array.from({ length: 3000 }, (_, i) => `||fake-${i}.example^`);
  eq(parse(makeList({ entries: abp })).error, 'too-many-invalid');
  const hosts = Array.from({ length: 3000 }, (_, i) => `0.0.0.0 fake-${i}.example`);
  eq(parse(makeList({ entries: hosts })).error, 'too-many-invalid');
});

test('list: rejects too few or too many entries', () => {
  eq(parse(makeList({ count: 10 })).error, 'too-few');
  eq(parse(makeList({ count: 100001 })).error, 'too-many');
});

test('list: rejects anything over 5 MB', () => {
  eq(parse('x'.repeat(LIMITS.maxBytes + 1)).error, 'too-large');
});

test('list: a huge single line is cheap to reject', () => {
  const start = performance.now();
  const r = parse(makeList({ extra: ['a'.repeat(4 * 1024 * 1024)] }));
  const ms = performance.now() - start;
  ok(r.ok, JSON.stringify(r).slice(0, 200));
  eq(r.stats.invalid, 1);
  ok(ms < 1000, `took ${ms} ms`);
  return { ms: Math.round(ms) };
});

test('list: pathological label patterns do not slow parsing', () => {
  const evil = Array.from({ length: 5 }, (_, i) => `${'a-'.repeat(120)}${i}!.example`);
  const start = performance.now();
  const r = parse(makeList({ extra: evil }));
  ok(r.ok);
  ok(performance.now() - start < 500);
});

test('speed: parsing a 10,000-entry list', () => {
  const text = makeList({ count: 10000 });
  const start = performance.now();
  const r = parse(text);
  ok(r.ok);
  return { ms: Math.round(performance.now() - start) };
});

/** A list as decideUpdate sees it: sites number `from` up to `to`. */
function version(v, from, to) {
  const domains = Array.from({ length: to - from }, (_, i) => `fake-${from + i}.example`);
  return { version: v, domains, count: domains.length };
}

test('update policy: same or older version is not installed', () => {
  const parsed = version('2026.1217.2014.00', 0, 3000);
  eq(decideUpdate(parsed, version('2026.1217.2014.00', 0, 3000), null, NOW, LIMITS).action, 'same');
  eq(decideUpdate(parsed, version('2026.1218.0001.00', 0, 3000), null, NOW, LIMITS).action, 'same');
  eq(decideUpdate(parsed, null, null, NOW, LIMITS).action, 'install', 'first list');
  eq(decideUpdate(parsed, version('2026.1216.0000.00', 100, 3000), null, NOW, LIMITS).action, 'install');
});

test('update policy: a big change waits 48 hours', () => {
  const current = version('2026.1216.0000.00', 0, 10000);
  const small = version('2026.1217.0000.00', 0, 3000);
  const first = decideUpdate(small, current, null, NOW, LIMITS);
  eq(first.action, 'hold');
  eq(first.pendingBig, { firstSeenAt: NOW });
  eq(decideUpdate(small, current, first.pendingBig, NOW + 24 * 3600e3, LIMITS).action, 'hold');
  const later = decideUpdate(small, current, first.pendingBig, NOW + 48 * 3600e3, LIMITS);
  eq(later, { action: 'install', pendingBig: null });
  const normal = decideUpdate(version('2026.1217.0000.00', 500, 10500), current, first.pendingBig, NOW, LIMITS);
  eq(normal, { action: 'install', pendingBig: null }, 'a normal list clears the hold');
  eq(decideUpdate(current, current, first.pendingBig, NOW, LIMITS), { action: 'same', pendingBig: null }, 'so does the old one');
});

test('update policy: swapping the sites counts as a big change, even if the number stays the same', () => {
  const current = version('2026.1216.0000.00', 0, 10000);
  eq(decideUpdate(version('2026.1217.0000.00', 5000, 15000), current, null, NOW, LIMITS).action, 'hold', 'half replaced');
  eq(decideUpdate(version('2026.1217.0000.00', 0, 12500), current, null, NOW, LIMITS).action, 'hold', '25% added');
  eq(decideUpdate(version('2026.1217.0000.00', 1000, 11000), current, null, NOW, LIMITS).action, 'install', '10% replaced');
});
