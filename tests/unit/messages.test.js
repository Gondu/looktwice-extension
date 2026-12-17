import { test, eq, ok } from './harness.js';
import { checkMessage, senderKind } from '/extension/lib/messages.js';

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
  eq(checkMessage({ type: 'blocked:continue', token, url: 'x'.repeat(9000) }, 'blocked'), null, 'too long');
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
