// Decides whether a shop page gets the amber caution. Pure functions: the
// address comes from Chrome, the page's features from content/check.js.
//
// Amber needs all three:
//   - 5 points or more (8 for a fairly popular site, see HIGHER_BAR_SITES),
//   - at least one sign of deception (not just a missing detail),
//   - signs from at least two groups. Everything read from the web address
//     is one group, so an address alone never causes a warning.

import { BRANDS } from '../data/brands.js';
import { TOP_SITES, BRANDLIKE_SITES, HIGHER_BAR_SITES } from '../data/popular.js';
import { splitHost, brandInAddress, lookalike, segment, fold, CHEAP_TLDS } from './address.js';

export const AMBER = Object.freeze({ points: 5, popularPoints: 8, groups: 2 });
const DAY = 24 * 60 * 60 * 1000;

// sign id -> [points, group, is it a sign of deception?], and why that many.
// 3 is for what an honest shop has hardly any reason to do, 2 for what some
// honest shops do, 1 for what many do. So no sign reaches 5 alone, and a sign
// that isn't deception can only back up another one.
export const SIGNS = Object.freeze({
  // Honest shops rarely sell under someone else's brand plus "sale" or "outlet".
  brandAddress: [3, 'address', true],
  // Weaker when the brand is also a word or a name: "coach", "gap", "philip".
  commonBrandAddress: [2, 'address', true],
  // One letter away from a brand's address is seldom a coincidence.
  lookalike: [3, 'address', true],
  // Cheap endings such as .shop are popular with scam shops, and with honest new ones.
  cheapEnding: [1, 'address', false],
  // A page calling itself by a brand's name may also be a reseller or a fan.
  claimsBrand: [2, 'identity', true],
  // Crypto, wire transfer or gift cards only: the money can't be called back.
  riskyPayment: [3, 'payment', true],
  // 60% off nearly everything is typical of fakes, but real clearances exist.
  deepDiscounts: [2, 'offer', true],
  // So do real closing sales.
  closingSale: [2, 'offer', true],
  // Contact details may simply be on another page.
  missingSome: [1, 'business', false],
  // Nothing at all to reach the shop by is less usual.
  missingAll: [2, 'business', false],
  // Copied templates leave social media links empty, but so do careless shops.
  deadSocial: [1, 'social', false],
  // Fake shops often live only days or weeks, but every honest shop was new once.
  ageMonth: [3, 'age', false],
  ageHalfYear: [2, 'age', false],
});

// Next to a brand that is an everyday word, only these count: "Coach Outlet" uses
// Coach's name, but "Winter Coach" or "Coach & Stone" is simply a name.
const STORE_WORDS = new Set(('sale sales outlet outlets store stores shop shops shopping online official '
  + 'clearance closing closeout closedown discount discounts deals').split(' '));
const COUNTRY_AT_END = /(?:usa|us|uk|au|ca|nz|eu|de|fr)$/;

let brandTable = null;
let popular = null;

function brands() {
  if (!brandTable) {
    const byToken = new Map();
    const officialSites = new Set();
    const byLabel = new Map();
    const rows = BRANDS().split('\n').map((line) => {
      const [name, sites, tokens, common] = line.split('\t').map((part, i) => (i === 0 ? part : part.split(' ').filter(Boolean)));
      return { name, sites, tokens, common: new Set(common) };
    });
    for (const row of rows) {
      for (const token of row.tokens) {
        if (!byToken.has(token)) byToken.set(token, []);
        byToken.get(token).push(row);
      }
      for (const site of row.sites) {
        officialSites.add(site);
        const label = site.slice(0, site.indexOf('.'));
        if (label.length >= 4 && !row.common.has(label)) byLabel.set(label, row);
      }
    }
    brandTable = { byToken, officialSites, byLabel, labels: [...byLabel.keys()] };
  }
  return brandTable;
}

function popularSites() {
  if (!popular) {
    const [top, brandlike, higherBar] = [TOP_SITES, BRANDLIKE_SITES, HIGHER_BAR_SITES].map((sites) => new Set(sites().split('\n')));
    popular = { top, brandlike, higherBar };
  }
  return popular;
}

/** Sites that never get a caution: very popular ones and brands' own sites. */
export function isWellKnown(domain) {
  return popularSites().top.has(domain) || brands().officialSites.has(domain);
}

/** True if every brand with this name has an everyday word for a name. */
const isCommon = (token, byToken) => byToken.get(token).every((row) => row.common.has(token));

/** Is this name the brand itself, or the brand plus store words or a country? */
function namesExactly(name, token, byToken) {
  return [name, name.replace(COUNTRY_AT_END, '')].some((n) => {
    if (n === token) return true;
    const split = segment(n, byToken, STORE_WORDS);
    return split?.brands.length === 1 && split.brands[0] === token;
  });
}

/** Brand tokens the page presents as its own name ("Francesca's Online Sale"). */
function claimedTokens(claims, byToken) {
  const found = new Set();
  for (const claim of claims) {
    const name = fold(claim);
    if (name.length < 3 || name.length > 80) continue;
    const split = byToken.has(name) ? { brands: [name] } : segment(name, byToken);
    for (const token of split?.brands || []) {
      if (!isCommon(token, byToken) || namesExactly(name, token, byToken)) found.add(token);
    }
  }
  return found;
}

/**
 * Does the page name this brand among any other words ("Francesca's Official
 * Site")? Too weak on its own, so it counts only once the address uses the name.
 */
function mentions(claims, { tokens, common }) {
  return claims.some((claim) => {
    const words = claim.replace(/['\u2019`\u00b4]/g, '').split(/[^\p{L}\p{N}\p{M}]+/u).map(fold).filter(Boolean);
    return words.some((_, i) => [1, 2, 3, 4].some((n) => {
      const name = words.slice(i, i + n).join('');
      return tokens.includes(name) && !common.has(name);
    }));
  });
}

/** What the address alone says about a brand: one sign, or none. */
export function addressSigns(host) {
  return scorePage(host, { claims: [], cut: true }).signs.filter(({ id }) => id === 'brandAddress' || id === 'lookalike');
}

/**
 * Scores a page. `features` is the checked message from the page script and
 * `registeredAt` the domain's registration time, if the user asked for it.
 * Returns {amber, points, signs}; each sign has an id and what to show.
 */
export function scorePage(host, features, { registeredAt = 0, now = Date.now() } = {}) {
  const none = { amber: false, points: 0, signs: [] };
  const address = splitHost(host);
  if (!address || isWellKnown(address.domain)) return none;

  const { byToken, byLabel, labels } = brands();
  const signs = [];
  const add = (id, info = {}) => signs.push({ id, ...info });
  const about = (row) => ({ brand: row.name, site: row.sites[0] });

  // The address and who the page says it is.
  if (!popularSites().brandlike.has(address.domain)) {
    const claimed = claimedTokens(features.claims, byToken);
    const claims = (row) => row.tokens.some((token) => claimed.has(token));
    const own = address.labels[address.labels.length - 1];
    const ending = address.suffix.slice(address.suffix.lastIndexOf('.') + 1);

    let named = null;
    for (const token of brandInAddress(address, byToken)) {
      const row = byToken.get(token).find(claims) || byToken.get(token)[0];
      const common = isCommon(token, byToken);
      if (common && !claims(row)) continue;
      if (!named || (named.common && !common)) named = { row, common };
    }
    if (named) {
      add(named.common ? 'commonBrandAddress' : 'brandAddress', about(named.row));
    } else {
      const copy = lookalike(own, labels).map((hit) => ({ ...hit, row: byLabel.get(hit.name) })).find((hit) => hit.sure || claims(hit.row));
      if (copy) {
        named = copy;
        add('lookalike', about(copy.row));
      }
    }
    // A brand's name on "brand.de" or "brand.net" is usually the brand's own
    // site or a namesake, so there the claim alone says nothing.
    const namesake = claimed.has(fold(own)) && !CHEAP_TLDS.has(ending);
    // "My shop | Gumroad" at myshop.gumroad.com names its platform, not itself.
    const claim = named && (claims(named.row) || mentions(features.claims, named.row)) ? named.row
      : [...claimed].filter((token) => !isCommon(token, byToken)).map((token) => byToken.get(token)[0])
        .find((row) => !row.sites.includes(address.suffix));
    if (claim && !namesake) add('claimsBrand', about(claim));
    if (CHEAP_TLDS.has(ending)) add('cheapEnding', { ending });
  }

  // What the page offers.
  if (features.risky && !features.safe) add('riskyPayment');
  if (features.deep >= 8 && features.deep >= 0.7 * features.discounts) add('deepDiscounts', { count: features.deep });
  else if (features.closing) add('closingSale');

  // Who is behind it. Skipped when the page was too long to read to the end.
  if (!features.cut) {
    const missing = ['phone', 'street', 'company'].filter((key) => !features[key]);
    if (features.webmail) missing.push('webmail');
    if (missing.length >= 3) add('missingAll', { missing });
    else if (missing.length === 2) add('missingSome', { missing });
  }
  if (features.deadSocial >= 2) add('deadSocial');

  if (registeredAt > 0) {
    const days = Math.max(0, Math.floor((now - registeredAt) / DAY));
    if (days < 30) add('ageMonth', { days });
    else if (days < 180) add('ageHalfYear', { days });
  }

  const points = signs.reduce((sum, s) => sum + SIGNS[s.id][0], 0);
  const groups = new Set(signs.map((s) => SIGNS[s.id][1])).size;
  const deception = signs.some((s) => SIGNS[s.id][2]);
  const needed = popularSites().higherBar.has(address.domain) ? AMBER.popularPoints : AMBER.points;
  return { amber: points >= needed && groups >= AMBER.groups && deception, points, signs };
}
