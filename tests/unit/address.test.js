import { test, eq, ok } from './harness.js';
import { splitHost, brandInAddress, lookalike, unicodeLabel } from '/extension/lib/address.js';

// The same cases tools/build_data.py checks in Python.
const vectors = await (await fetch('/tests/unit/vectors.json')).json();

test('address: registrable domains follow the Public Suffix List', () => {
  for (const { host, want } of vectors.registrable) eq(splitHost(host)?.domain ?? null, want, host);
});

test('address: brand and look-alike matching agrees with the data builder', () => {
  const tokens = new Set(vectors.tokens);
  for (const c of vectors.address) {
    const address = splitHost(c.host);
    eq(brandInAddress(address, tokens).sort(), [...c.brands].sort(), `brands in ${c.host}`);
    eq(lookalike(address.labels.at(-1), vectors.officials).map((h) => h.name).sort(), [...c.lookalike].sort(), `look-alike of ${c.host}`);
  }
  return { cases: vectors.address.length };
});

test('address: a typo is marked unsure, swapped characters are sure', () => {
  eq(lookalike('frrancescas', ['francescas']), [{ name: 'francescas', sure: false }]);
  eq(lookalike('francesca5', ['francescas']), [{ name: 'francescas', sure: true }]);
});

test('address: odd punycode never throws', () => {
  eq(unicodeLabel('xn--frncescas-11a'), 'fráncescas');
  eq(unicodeLabel('xn--80ak6aa92e'), 'аррӏе');
  for (const bad of ['xn--', 'xn---', 'xn--\u00e9', 'xn--99999999999', 'xn--a-b-c-zzzzzzzzzzzzzzzzzzzz']) ok(typeof unicodeLabel(bad) === 'string', bad);
});
