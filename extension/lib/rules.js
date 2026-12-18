// Builds the blocking rules. Pure: no Chrome APIs.

export const RULE_IDS = Object.freeze({ REDIRECT: 1, BLOCK_FRAME: 2, ALLOW: 3, ALLOW_FRAME: 4 });
export const ALL_RULE_IDS = Object.freeze([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);

/**
 * Listed sites open the warning page instead of loading; listed sites inside
 * frames are blocked. Sites the user chose to continue on are allowed.
 * The original address goes after "#", so it never leaves the device.
 */
export function buildRules({ domains, exceptions, blockedPageUrl, token }) {
  const rules = [];
  if (domains.length > 0) {
    rules.push({
      id: RULE_IDS.REDIRECT,
      priority: 1,
      action: { type: 'redirect', redirect: { regexSubstitution: `${blockedPageUrl}?t=${token}#\\0` } },
      condition: { regexFilter: '^.+$', requestDomains: domains, resourceTypes: ['main_frame'] },
    });
    rules.push({
      id: RULE_IDS.BLOCK_FRAME,
      priority: 1,
      action: { type: 'block' },
      condition: { requestDomains: domains, resourceTypes: ['sub_frame'] },
    });
  }
  if (exceptions.length > 0) rules.push(...allowRules(exceptions, RULE_IDS.ALLOW));
  return rules;
}

/**
 * Two rules, `id` and `id + 1`, that let these sites open: everywhere, or only
 * in one tab. Their frames load only inside these sites themselves. Otherwise
 * any page could find out which sites the user chose by embedding them.
 */
export function allowRules(domains, id, tabId) {
  const tab = tabId === undefined ? {} : { tabIds: [tabId] };
  return [
    { id, priority: 2, action: { type: 'allow' }, condition: { requestDomains: domains, resourceTypes: ['main_frame'], ...tab } },
    { id: id + 1, priority: 2, action: { type: 'allow' }, condition: { requestDomains: domains, initiatorDomains: domains, resourceTypes: ['sub_frame'], ...tab } },
  ];
}

/** Match patterns for the reminder script on the given domains. */
export function reminderMatches(domains) {
  return domains.flatMap((d) => [`*://${d}/*`, `*://*.${d}/*`]);
}
