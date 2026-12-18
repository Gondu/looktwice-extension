import { test, eq, ok } from './harness.js';
import { buildRules, allowRules, reminderMatches, RULE_IDS } from '/extension/lib/rules.js';

const page = 'chrome-extension://afpenomnkglpemhdnbikjnklpeolcekl/pages/blocked.html';
const token = '0123456789abcdef0123456789abcdef';

test('rules: listed sites redirect and listed frames are blocked', () => {
  const rules = buildRules({ domains: ['a.example', 'b.example'], exceptions: [], blockedPageUrl: page, token });
  eq(rules.length, 2);
  const [redirect, frame] = rules;
  eq(redirect.id, RULE_IDS.REDIRECT);
  eq(redirect.action, { type: 'redirect', redirect: { regexSubstitution: `${page}?t=${token}#\\0` } });
  eq(redirect.condition.resourceTypes, ['main_frame']);
  eq(redirect.condition.requestDomains, ['a.example', 'b.example']);
  eq(frame.action.type, 'block');
  eq(frame.condition.resourceTypes, ['sub_frame']);
});

test('rules: exceptions get a higher-priority allow rule', () => {
  const rules = buildRules({ domains: ['a.example'], exceptions: ['a.example'], blockedPageUrl: page, token });
  const allow = rules.find((r) => r.id === RULE_IDS.ALLOW);
  ok(allow);
  ok(allow.priority > rules[0].priority);
  eq(allow.condition, { requestDomains: ['a.example'], resourceTypes: ['main_frame'] });
  eq(rules.find((r) => r.id === RULE_IDS.ALLOW_FRAME).condition,
    { requestDomains: ['a.example'], initiatorDomains: ['a.example'], resourceTypes: ['sub_frame'] }, 'frames only inside the site itself');
});

test('rules: a choice in an Incognito tab counts for that tab only', () => {
  const rules = allowRules(['a.example'], 7, 42);
  eq(rules.map((r) => r.id), [7, 8]);
  for (const rule of rules) eq(rule.condition.tabIds, [42]);
});

test('rules: nothing to block means no rules', () => {
  eq(buildRules({ domains: [], exceptions: [], blockedPageUrl: page, token }), []);
});

test('rules: reminder patterns cover the domain and its subdomains', () => {
  eq(reminderMatches(['a.example']), ['*://a.example/*', '*://*.a.example/*']);
});
