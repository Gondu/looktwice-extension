// Domain-age lookups with RDAP, the registries' own public lookup service.
// Pure functions: background.js makes the request, and only after a click.

import { RDAP_SERVERS } from '../data/rdap.js';

/** The registry's lookup address for a domain, or null if its ending has none. */
export function ageLookupUrl(domain) {
  const ending = domain.slice(domain.lastIndexOf('.') + 1);
  for (const line of RDAP_SERVERS().split('\n')) {
    const [server, ...endings] = line.split(' ');
    if (endings.includes(ending)) return `${server}domain/${domain}`;
  }
  return null;
}

/** The registration time in an RDAP answer for this domain, or 0. */
export function registrationTime(text, domain, now = Date.now()) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    return 0;
  }
  if (typeof data?.ldhName !== 'string' || data.ldhName.toLowerCase().replace(/\.$/, '') !== domain) return 0;
  if (!Array.isArray(data.events)) return 0;
  const event = data.events.find((e) => e?.eventAction === 'registration' && typeof e.eventDate === 'string');
  const time = event ? Date.parse(event.eventDate) : NaN;
  return time > Date.UTC(1985, 0, 1) && time <= now + 24 * 60 * 60 * 1000 ? time : 0;
}
