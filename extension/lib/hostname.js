// Hostname checks. Pure functions: no Chrome APIs, so they are unit tested.

import { LIMITS } from './config.js';

// Underscores and hyphens at the edges aren't allowed in new domain names, but
// they work in subdomains ("my_shop.example.com").
const LABEL = /^[a-z0-9_-]+$/;
const TLD = /^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$/;

/**
 * True for a lowercase ASCII (punycode) domain name with at least two
 * labels and a real top-level domain. Rejects IP addresses, single labels,
 * wildcards, ports, spaces and anything non-ASCII.
 */
export function isValidDomain(name) {
  if (typeof name !== 'string' || name.length < 3 || name.length > 253) return false;
  const labels = name.split('.');
  if (labels.length < 2) return false;
  for (const label of labels) {
    if (label.length < 1 || label.length > 63 || !LABEL.test(label)) return false;
  }
  return TLD.test(labels[labels.length - 1]);
}

/**
 * Hostname of an http(s) URL, lowercase and without a trailing dot; otherwise
 * null. A subdomain may hold anything Chrome accepts, such as "a!b", so a site
 * can't use an odd one to go unchecked.
 */
export function hostnameOf(url) {
  if (typeof url !== 'string' || url.length > LIMITS.maxUrlLength) return null;
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
  let host = parsed.hostname;
  if (host.endsWith('.')) host = host.slice(0, -1);
  const dot = host.lastIndexOf('.');
  return dot > 0 && host.length <= 253 && TLD.test(host.slice(dot + 1)) ? host : null;
}

/**
 * The list entry that covers `host` (the host itself or one of its parent
 * domains), or null. "shop.example.com" is covered by "example.com", but
 * "notexample.com" is not.
 */
export function findListed(host, listed) {
  if (typeof host !== 'string') return null;
  let candidate = host;
  for (;;) {
    if (listed.has(candidate)) return candidate;
    const dot = candidate.indexOf('.');
    if (dot < 0) return null;
    candidate = candidate.slice(dot + 1);
  }
}
