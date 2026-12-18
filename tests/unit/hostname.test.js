import { test, eq, ok } from './harness.js';
import { isValidDomain, hostnameOf, findListed } from '/extension/lib/hostname.js';
import { LIMITS } from '/extension/lib/config.js';

test('hostname: valid domains', () => {
  for (const d of ['example.com', 'a.b.example.co.uk', 'xn--bcher-kva.example', 'shop.xn--p1ai', '1-2.example.org', 'my_shop.example.com', '-a-.example.com']) {
    ok(isValidDomain(d), d);
  }
});

test('hostname: rejected domains', () => {
  const bad = ['', 'com', 'localhost', '1.2.3.4', 'example.123', 'Example.com', '*.example.com', 'a!b.example.com',
    'a..com', '.example.com', 'example.com.', 'exa mple.com', 'exämple.com', 'example.com:8080', 'a'.repeat(64) + '.com',
    `${'a.'.repeat(130)}com`, '||example.com^', '0.0.0.0 example.com', 'example.com/path', 'example.c'];
  for (const d of bad) ok(!isValidDomain(d), `should reject ${JSON.stringify(d)}`);
  ok(!isValidDomain(null) && !isValidDomain(42) && !isValidDomain({}));
});

test('hostname: hostnameOf normalizes what the browser would visit', () => {
  eq(hostnameOf('http://FrancescasOnlineSale.com/a?b#c'), 'francescasonlinesale.com');
  eq(hostnameOf('https://francescasonlinesale.com./'), 'francescasonlinesale.com', 'trailing dot');
  eq(hostnameOf('https://francescas.com@evil.example/'), 'evil.example', 'user info is not the host');
  eq(hostnameOf('https://bücher.example/'), 'xn--bcher-kva.example', 'IDN becomes punycode');
  eq(hostnameOf('https://shop.example.com:8443/x'), 'shop.example.com');
  for (const odd of ['my_shop', '-shop-', 'a!b', 'a..b', 'x'.repeat(100)]) {
    eq(hostnameOf(`https://${odd}.example.com/`), `${odd}.example.com`, 'odd subdomains are checked too');
    eq(findListed(hostnameOf(`https://${odd}.example.com/`), new Set(['example.com'])), 'example.com');
  }
  eq(hostnameOf(`https://example.com/#${'a'.repeat(1000000)}`), 'example.com', 'very long addresses too');
  eq(hostnameOf(`https://example.com/#${'a'.repeat(LIMITS.maxUrlLength)}`), null, 'longer than Chrome allows');
  for (const u of [`https://${'a.'.repeat(130)}com/`, 'javascript:alert(1)', 'data:text/html,x', 'file:///etc/passwd', 'chrome://settings', 'http://127.0.0.1/',
    'http://[::1]/', 'not a url', '', 'ftp://example.com/']) {
    eq(hostnameOf(u), null, u);
  }
});

test('hostname: findListed matches the domain and its subdomains only', () => {
  const listed = new Set(['example.com', 'shop.platform.example']);
  eq(findListed('example.com', listed), 'example.com');
  eq(findListed('www.example.com', listed), 'example.com');
  eq(findListed('a.b.c.example.com', listed), 'example.com');
  eq(findListed('notexample.com', listed), null);
  eq(findListed('example.com.evil.example', listed), null);
  eq(findListed('platform.example', listed), null, 'parent of a listed subdomain is not listed');
  eq(findListed('x.shop.platform.example', listed), 'shop.platform.example');
});

test('speed: Layer 1 lookup on a 10,000-entry list', () => {
  const listed = new Set(Array.from({ length: 10000 }, (_, i) => `fake-shop-${i}.example`));
  const hosts = Array.from({ length: 100000 }, (_, i) => `www.shop-${i}.store.example.com`);
  const start = performance.now();
  let hits = 0;
  for (const h of hosts) if (findListed(h, listed)) hits++;
  const perLookupMs = (performance.now() - start) / hosts.length;
  eq(hits, 0);
  ok(perLookupMs < 5, `lookup took ${perLookupMs} ms`);
  return { perLookupMs: Number(perLookupMs.toFixed(5)) };
});
