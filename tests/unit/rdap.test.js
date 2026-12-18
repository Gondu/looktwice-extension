import { test, eq, ok } from './harness.js';
import { ageLookupUrl, registrationTime } from '/extension/lib/rdap.js';

const now = Date.UTC(2026, 11, 17);
const answer = (changes = {}) => JSON.stringify({
  ldhName: 'SHOP.COM', events: [{ eventAction: 'expiration', eventDate: '2027-12-05T00:00:00Z' }, { eventAction: 'registration', eventDate: '2026-12-05T10:00:00Z' }], ...changes,
});

test('domain age: the right registry is asked', () => {
  eq(ageLookupUrl('shop.com'), 'https://rdap.verisign.com/com/v1/domain/shop.com');
  ok(ageLookupUrl('shop.co.uk').endsWith('/domain/shop.co.uk'));
  eq(ageLookupUrl('shop.test'), null, 'no registry for .test');
});

test('domain age: only a believable answer for this domain counts', () => {
  eq(registrationTime(answer(), 'shop.com', now), Date.UTC(2026, 11, 5, 10));
  eq(registrationTime(answer({ ldhName: 'other.com' }), 'shop.com', now), 0, 'another domain');
  eq(registrationTime(answer({ events: [{ eventAction: 'registration', eventDate: '2090-01-01' }] }), 'shop.com', now), 0, 'in the future');
  eq(registrationTime(answer({ events: [{ eventAction: 'registration', eventDate: 'soon' }] }), 'shop.com', now), 0);
  for (const bad of ['', '<html>', 'null', '[]', '{"ldhName":5}', '{"ldhName":"shop.com","events":{}}', '{"ldhName":"shop.com","events":[null]}']) eq(registrationTime(bad, 'shop.com', now), 0, bad);
});
