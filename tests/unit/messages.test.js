import { test, eq, ok } from './harness.js';
import { checkMessage, senderKind } from '/extension/lib/messages.js';
import { LIMITS } from '/extension/lib/config.js';

const ID = 'afpenomnkglpemhdnbikjnklpeolcekl';
const ORIGIN = `chrome-extension://${ID}`;
const tab = { id: 1 };
const token = '0123456789abcdef0123456789abcdef';

test('messages: sender kinds come from Chrome-reported sender data', () => {
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/blocked.html?t=x#http://a.example/`, tab, frameId: 0 }, ID, ORIGIN), 'blocked');
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/options.html`, tab, frameId: 0 }, ID, ORIGIN), 'options');
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/popup.html` }, ID, ORIGIN), 'popup');
  eq(senderKind({ id: ID, url: 'https://shop.example/a', tab, frameId: 0 }, ID, ORIGIN), 'content');
});

test('messages: untrusted senders are refused', () => {
  eq(senderKind({ id: 'otherextensionidotherextensionid', url: `${ORIGIN}/pages/blocked.html`, tab, frameId: 0 }, ID, ORIGIN), null, 'other extension');
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/blocked.html`, tab, frameId: 3 }, ID, ORIGIN), null, 'warning page in a frame');
  eq(senderKind({ id: ID, url: 'https://shop.example/a', tab, frameId: 2 }, ID, ORIGIN), null, 'content script in a frame');
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/unknown.html`, tab, frameId: 0 }, ID, ORIGIN), null);
  eq(senderKind({ id: ID, url: 'file:///x', tab, frameId: 0 }, ID, ORIGIN), null);
  eq(senderKind({ id: ID, tab, frameId: 0 }, ID, ORIGIN), null, 'no url');
  eq(senderKind(null, ID, ORIGIN), null);
});

test('messages: only exact shapes from the right sender pass', () => {
  ok(checkMessage({ type: 'blocked:info', token, url: 'http://a.example/' }, 'blocked'));
  eq(checkMessage({ type: 'blocked:info', token, url: 'http://a.example/' }, 'content'), null, 'wrong sender');
  eq(checkMessage({ type: 'blocked:continue', token: 'nope', url: 'http://a.example/' }, 'blocked'), null, 'bad token');
  eq(checkMessage({ type: 'blocked:continue', token, url: 'http://a.example/', extra: 1 }, 'blocked'), null, 'extra key');
  eq(checkMessage({ type: 'blocked:continue', token }, 'blocked'), null, 'missing key');
  eq(checkMessage({ type: 'blocked:continue', token, url: 'x'.repeat(LIMITS.maxUrlLength + 1) }, 'blocked'), null, 'too long');
  eq(checkMessage({ type: 'settings:remove', domain: 'not a domain' }, 'options'), null);
  ok(checkMessage({ type: 'settings:remove', domain: 'a.example' }, 'options'));
  eq(checkMessage({ type: 'settings:remove', domain: 'a.example' }, 'content'), null);
  eq(checkMessage({ type: 'leave' }, 'popup'), null);
  ok(checkMessage({ type: 'leave' }, 'content'));
  eq(checkMessage({ type: 'unknown' }, 'blocked'), null);
  eq(checkMessage({ type: 'constructor' }, 'blocked'), null, 'prototype keys are not message types');
  eq(checkMessage({ type: '__proto__' }, 'blocked'), null);
  eq(checkMessage(['leave'], 'content'), null);
  eq(checkMessage('leave', 'content'), null);
  eq(checkMessage(null, 'content'), null);
});

test('messages: page summaries must have exactly the expected shape', () => {
  const features = { payment: false, cut: false, claims: ['Shop'], discounts: 3, deep: 1, closing: false, risky: false, safe: false, deadSocial: 0, phone: true, street: true, company: true, webmail: false };
  const send = (changes, from = 'content') => checkMessage({ type: 'page:features', features: { ...features, ...changes } }, from);
  ok(send({}));
  eq(send({}, 'popup'), null, 'wrong sender');
  eq(send({ deep: 1.5 }), null);
  eq(send({ deep: -1 }), null);
  eq(send({ phone: 'yes' }), null);
  eq(send({ claims: Array(11).fill('x') }), null, 'too many names');
  eq(send({ claims: ['x'.repeat(101)] }), null, 'name too long');
  eq(send({ url: 'http://a.example/' }), null, 'extra key');
  eq(checkMessage({ type: 'page:features', features: null }, 'content'), null);
});

test('messages: warnings can only be turned off from the settings page', () => {
  ok(checkMessage({ type: 'settings:trust', domain: 'a.example' }, 'options'));
  for (const from of ['content', 'caution', 'popup', 'blocked', 'notice']) eq(checkMessage({ type: 'settings:trust', domain: 'a.example' }, from), null, from);
  eq(checkMessage({ type: 'caution:return' }, 'content'), null);
  ok(checkMessage({ type: 'caution:seen' }, 'content'));
  eq(checkMessage({ type: 'caution:seen' }, 'popup'), null);
  eq(checkMessage({ type: 'popup:age', tabId: 1 }, 'content'), null);
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/caution.html`, tab, frameId: 0 }, ID, ORIGIN), 'caution');
  eq(senderKind({ id: ID, url: `${ORIGIN}/pages/caution.html`, tab, frameId: 2 }, ID, ORIGIN), null);
});
