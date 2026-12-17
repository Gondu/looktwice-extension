// Every internal message is checked twice: who sent it (decided by Chrome,
// so a web page can't fake it) and its exact shape. Anything else is
// ignored. Web pages and other extensions can't send messages at all
// (see externally_connectable in the manifest).

import { isValidDomain } from './hostname.js';
import { LIMITS } from './config.js';

const TOKEN = /^[0-9a-f]{32}$/;

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const isUrl = (v) => typeof v === 'string' && v.length > 0 && v.length <= LIMITS.maxUrlLength;

function hasExactKeys(msg, keys) {
  const own = Object.keys(msg);
  return own.length === keys.length && keys.every((k) => Object.prototype.hasOwnProperty.call(msg, k));
}

// type -> [allowed senders, field checks]
const SCHEMAS = {
  'blocked:info': [['blocked'], { token: (v) => typeof v === 'string' && TOKEN.test(v), url: isUrl }],
  'blocked:continue': [['blocked'], { token: (v) => typeof v === 'string' && TOKEN.test(v), url: isUrl }],
  'leave': [['blocked', 'content'], {}],
  'reminder:status': [['content'], {}],
  'popup:status': [['popup'], { url: (v) => typeof v === 'string' && v.length <= LIMITS.maxUrlLength }],
  'settings:get': [['options'], {}],
  'settings:remove': [['options'], { domain: isValidDomain }],
  'settings:check': [['options'], {}],
  'notice:open-extensions': [['notice'], {}],
};

/** Returns the message if it is well formed and allowed from this sender, otherwise null. */
export function checkMessage(msg, senderKind) {
  if (!isObj(msg) || typeof msg.type !== 'string' || !Object.hasOwn(SCHEMAS, msg.type)) return null;
  const schema = SCHEMAS[msg.type];
  const [senders, fields] = schema;
  if (!senders.includes(senderKind)) return null;
  if (!hasExactKeys(msg, ['type', ...Object.keys(fields)])) return null;
  for (const [key, check] of Object.entries(fields)) {
    if (!check(msg[key])) return null;
  }
  return msg;
}

/**
 * Which part of LookTwice sent a message, from what Chrome reports about the
 * sender. `extOrigin` is chrome-extension://<this extension's id>.
 */
export function senderKind(sender, extId, extOrigin) {
  if (!sender || sender.id !== extId || typeof sender.url !== 'string') return null;
  let url;
  try {
    url = new URL(sender.url);
  } catch {
    return null;
  }
  const topFrame = Boolean(sender.tab) && sender.frameId === 0;
  if (url.origin === extOrigin) {
    switch (url.pathname) {
      case '/pages/blocked.html': return topFrame ? 'blocked' : null;
      case '/pages/options.html': return topFrame ? 'options' : null;
      case '/pages/notice.html': return topFrame ? 'notice' : null;
      case '/pages/popup.html': return !sender.tab || topFrame ? 'popup' : null;
      default: return null;
    }
  }
  if ((url.protocol === 'http:' || url.protocol === 'https:') && topFrame) return 'content';
  return null;
}
