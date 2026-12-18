import { test, eq, ok } from './harness.js';
import { scorePage, addressSigns, isWellKnown, AMBER, SIGNS } from '/extension/lib/score.js';
import { splitHost } from '/extension/lib/address.js';
import { describeSigns, describeAge } from '/extension/lib/signs.js';
import { BRANDLIKE_SITES, HIGHER_BAR_SITES } from '/extension/data/popular.js';

const DAY = 86400000;
const now = Date.UTC(2026, 11, 17);
/** An ordinary shop page with contact details and no sale, plus changes. */
const page = (changes = {}) => ({
  payment: false, cut: false, claims: ['Some Shop'], discounts: 0, deep: 0, closing: false, risky: false, safe: false,
  deadSocial: 0, phone: true, street: true, company: true, webmail: false, ...changes,
});
const ids = (r) => r.signs.map((s) => s.id);
const score = (host, changes, age) => scorePage(host, page(changes), { now, registeredAt: age === undefined ? 0 : now - age * DAY });

test('score: the fake Francesca\'s closing sale is amber', () => {
  const r = score('francescasonlinesale.com', { claims: ["Francesca's", "Francesca's Online Sale"], closing: true, phone: false, street: false });
  eq(ids(r), ['brandAddress', 'claimsBrand', 'closingSale', 'missingSome']);
  eq([r.amber, r.points], [true, 8]);
  eq([r.signs[0].brand, r.signs[0].site], ["Francesca's", 'francescas.com']);
});

test('score: no single sign is worth enough, and only deception can carry a caution', () => {
  for (const [id, [points]] of Object.entries(SIGNS)) ok(points < AMBER.points, id);
});

test('score: a shop on a popular platform is checked like any other', () => {
  for (const platform of ['gumroad.com', 'booth.pm', 'tumblr.com', 'myshopify.com', 'blogspot.com', 'github.io']) {
    ok(!isWellKnown(splitHost(`some-shop.${platform}`).domain), platform);
    const fake = score(`francescas-sale.${platform}`, { claims: ["Francesca's"], deep: 10, discounts: 10, phone: false, street: false, company: false });
    ok(fake.amber, platform);
  }
  const honest = score('anna-knits.gumroad.com', { claims: ['Anna Knits', 'Gumroad'], phone: false, street: false, company: false, deadSocial: 2 });
  eq([honest.amber, ids(honest)], [false, ['missingAll', 'deadSocial']], 'naming the platform is not a sign');
});

test('score: the red page can say which brand a listed address borrows', () => {
  eq(describeSigns(addressSigns('francescasonlinesale.com'), (key, ...subs) => [key, ...subs].join('|')).lines, ["signBrandAddress|Francesca's|francescas.com"]);
  eq(addressSigns('some-scam.example'), []);
  eq(addressSigns('cheap-things.shop'), [], 'a cheap ending is no reason to mention');
});

test('score: the same page on francescas.com is never amber', () => {
  eq(score('francescas.com', { claims: ["Francesca's"], closing: true, deep: 20, discounts: 20, phone: false, street: false, company: false }).amber, false);
  eq(score('www.francescas.com', { claims: ["Francesca's"], closing: true }).points, 0);
});

test('score: an address alone never causes a caution', () => {
  for (const host of ['francescasonlinesale.com', 'skechers-sale.shop', 'ralph-lauren-outlet.store']) {
    const r = score(host);
    ok(r.points >= 3 && !r.amber, `${host}: ${JSON.stringify(r)}`);
  }
});

test('score: an address with a brand\'s name needs only a mention of the brand, among any other words', () => {
  const host = 'francescasglobalstore.com';
  for (const name of ["francesca's\u00ae Official Site", "Francesca\u2019s Boutique", "Women's Dresses & Tops - Francesca's", 'Welcome to FRANCESCAS']) {
    const r = score(host, { claims: [name] });
    eq([ids(r), r.amber], [['brandAddress', 'claimsBrand'], true], name);
  }
  for (const name of ['Francescasville Crafts', 'Home', "Anna's Boutique"]) eq(score(host, { claims: [name] }).amber, false, name);
  eq(ids(score('some-boutique.com', { claims: ["Francesca's Official Site"] })), [], 'a mention alone, on an address of its own');
});

test('score: brand names inside other words do not count', () => {
  for (const host of ['singapore.com', 'coachella-tickets.com', 'toyotaofboston.com', 'normal-shop.test']) eq(ids(score(host)), [], host);
});

test('score: everyday-word brands need the page to claim the brand too', () => {
  eq(ids(score('gap-outlet-sale.com')), []);
  const r = score('gap-outlet-sale.com', { claims: ['Gap'], deep: 12, discounts: 12 });
  eq(ids(r), ['commonBrandAddress', 'claimsBrand', 'deepDiscounts']);
  eq(r.amber, true);
});

test('score: an honest shop whose name contains an everyday-word brand stays quiet', () => {
  const bare = { phone: false, street: false, company: false, deadSocial: 2 };
  for (const [host, name] of [['winter-coach.com', 'Winter Coach'], ['coachandstone.com', 'Coach & Stone'], ['thecoach.com', 'The Coach'],
    ['cacoach.com', 'CA Coach'], ['evans-best-gifts.com', 'Evans Best Gifts'], ['wilsonmarket.com', "Wilson's Market"]]) {
    const r = score(host, { ...bare, claims: [name] });
    eq([ids(r).filter((id) => /[bB]rand/.test(id)), r.amber], [[], false], host);
  }
});

test('score: copies of everyday-word brands are still noticed', () => {
  const sale = { deep: 12, discounts: 12 };
  for (const [brand, host, name] of [['Coach', 'coach-outlet.com', 'Coach Outlet'], ['Coach', 'coachoutletonline.com', 'COACHOUTLET'],
    ['Coach', 'coachuk.com', 'Coach UK'], ['Coach', 'coachsale.shop', 'Coach Official Store'], ['Stanley', 'stanley-sale.com', 'Stanley Store']]) {
    const r = score(host, { ...sale, claims: [name] });
    eq([r.signs[0].brand?.split(' ')[0], r.amber], [brand, true], host);
  }
});

test('score: the caution names the maker, not one of its products', () => {
  for (const [host, name] of [['mizuno-outlet.com', 'Mizuno'], ['coop-food-sale.com', 'Co-op Food']]) {
    eq(score(host, { claims: [name] }).signs[0].brand, name, host);
  }
});

test('score: a one-letter typo counts only if the page claims the brand', () => {
  eq(ids(score('frrancescas.com')), []);
  eq(score('frrancescas.com', { claims: ["Francesca's"] }).amber, true);
  eq(ids(score('francesca5.com')), ['lookalike'], 'swapped characters count alone');
});

test('score: a no-name fake shop is amber on payment and discounts', () => {
  const r = score('trendy-closet.com', { risky: true, deep: 14, discounts: 15 });
  eq([ids(r), r.amber], [['riskyPayment', 'deepDiscounts'], true]);
  eq(score('trendy-closet.com', { risky: true, safe: true, deep: 14, discounts: 15 }).amber, false, 'cards accepted too');
});

test('score: an honest small shop in a big sale stays quiet', () => {
  eq(score('marias-knits.com', { deep: 10, discounts: 10 }).amber, false);
  eq(score('marias-knits.shop', { deep: 10, discounts: 10, phone: false, street: false }).amber, false, 'cheap ending, two details missing');
  eq(score('marias-knits.com', { closing: true, phone: false, street: false, company: false }).amber, false, 'really closing down');
  eq(ids(score('marias-knits.com', { deep: 9, discounts: 30 })), [], 'a clearance section in a bigger shop');
});

test('score: details are not judged on a page too long to read', () => {
  eq(ids(score('marias-knits.com', { cut: true, phone: false, street: false, company: false })), []);
});

test('score: domain age only supports other signs', () => {
  const sale = { deep: 10, discounts: 10, phone: false, street: false };
  eq(score('marias-knits.com', sale).amber, false);
  eq(score('marias-knits.com', sale, 12).amber, true, '12 days old');
  eq(score('marias-knits.com', sale, 100).amber, true, '100 days old');
  eq(score('marias-knits.com', sale, 400).amber, false, '400 days old');
  eq(score('marias-knits.com', { phone: false, street: false, company: false, deadSocial: 3 }, 5).amber, false, 'no sign of deception');
});

test('score: a brand\'s other country sites and namesakes are not called copies', () => {
  eq(ids(score('francescas.de', { claims: ["Francesca's"], closing: true })), ['closingSale']);
  eq(score('francescas.shop', { claims: ["Francesca's"], closing: true }).amber, true, 'but a cheap ending is');
});

test('score: popular sites and official brand sites are skipped', () => {
  for (const host of ['nordstrom.com', 'coachoutlet.com', 'amazon.com']) ok(isWellKnown(host), host);
  ok(!isWellKnown('francescasonlinesale.com'));
  const popular = BRANDLIKE_SITES().split('\n').find((d) => d.endsWith('.com'));
  ok(!ids(score(popular)).some((id) => /brand|lookalike/i.test(id)), popular);
});

test('score: a popular site that looks like a brand needs more than its name', () => {
  // Scam ads made the fake Francesca's one of Chrome's top million sites.
  ok(new Set(HIGHER_BAR_SITES().split('\n')).has('francescasonlinesale.com'));
  ok(!new Set(BRANDLIKE_SITES().split('\n')).has('francescasonlinesale.com'));
  const named = { claims: ["Francesca's"] };
  eq(score('francescasonlinesale.com', named).points, 5);
  eq(score('francescasonlinesale.com', named).amber, false, 'the name alone');
  eq(score('francescasonlinesale.com', { ...named, closing: true }).amber, false, 'a sale, with contact details');
  eq(score('francescasonlinesale.com', { ...named, closing: true, phone: false, street: false }).amber, true, 'a sale without contact details');
  eq(score('francescas-sale.com', named).amber, true, 'an unknown site needs only the usual 5 points');
});

test('score: speed of scoring one page', () => {
  score('warm-up.com');
  const start = performance.now();
  for (let i = 0; i < 100; i++) score(`francescas-sale-${i}.com`, { claims: ["Francesca's Online Sale", 'a'.repeat(100)] });
  const ms = (performance.now() - start) / 100;
  ok(ms < 5, `${ms} ms`);
  return { ms_per_page: Number(ms.toFixed(3)) };
});

test('signs: sentences are built once per brand', () => {
  const t = (key, ...subs) => [key, ...subs].join('|');
  const r = score('francescasonlinesale.com', { claims: ["Francesca's"], closing: true, phone: false, street: false, company: false, webmail: true });
  const { lead, lines } = describeSigns(r.signs, t);
  eq(lead, "cautionLeadBrand|Francesca's|francescas.com");
  eq(lines, ["signBrandAddress|Francesca's|francescas.com", 'signClosingSale', 'signMissing|detailPhone, detailStreet, or detailCompany', 'signWebmail']);
  eq(describeAge(now - 12 * DAY, t, now), 'ageResult|Dec 4, 2026|12 days ago'.replace('Dec 4', new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric' }).format(now - 12 * DAY)));
});
