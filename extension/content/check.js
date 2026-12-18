// Runs on every page, so it stays small. It looks for signs of a shop and
// stops there on every other page. On a shop it sends LookTwice's own
// background worker a short summary (counts, yes/no answers and the name the
// shop gives itself). Nothing leaves this computer.
//
// The page is assumed to be hostile. Elements named after DOM methods
// (<img name="querySelectorAll">) can shadow them on `document`, so methods
// are always taken from the prototypes.
(() => {
  'use strict';
  const KEY = Symbol.for('looktwice');
  if (window.top !== window || globalThis[KEY]) return;

  const getter = (proto, name) => {
    const { get } = Object.getOwnPropertyDescriptor(proto, name);
    return (node) => get.call(node);
  };
  const doc = Document.prototype;
  const textOf = getter(Node.prototype, 'textContent');
  const parentOf = getter(Node.prototype, 'parentElement');
  const readyState = getter(doc, 'readyState');
  const all = (selector, max = 400) => Array.prototype.slice.call(doc.querySelectorAll.call(document, selector), 0, max);
  const attr = (el, name) => Element.prototype.getAttribute.call(el, name) || '';

  // Shared with LookTwice's other page scripts. Pages can't see it.
  const lt = { all, make: (tag) => doc.createElement.call(document, tag), onClick: null, full: false, runs: 0, ms: 0 };
  Object.defineProperty(globalThis, KEY, { value: lt });
  // Registered before any page script runs, so a page can't swallow clicks
  // on LookTwice's buttons. A page that rewrites itself with document.open()
  // wipes every listener; lt.listening() notices that.
  addEventListener('click', (event) => lt.onClick?.(event), true);
  const ping = `looktwice-${crypto.getRandomValues(new Uint32Array(4)).join('-')}`; // works on http pages too
  let heard = false;
  addEventListener(ping, () => { heard = true; }, true);
  lt.listening = () => {
    heard = false;
    dispatchEvent(new Event(ping));
    return heard;
  };

  // Every pattern has a limit on how far it looks, so no text can make it slow.
  const MAX_TEXT = 150000;
  const MAX_NODES = 50000;
  const PRICE = /(?:[$€£¥₹]|\b(?:USD|EUR|GBP|CAD|AUD)\b)\s?\d[\d.,]{0,14}|(?<![\d.,])\d[\d.,]{0,14}\s?(?:[€£]|\b(?:USD|EUR|GBP|CAD|AUD|kr|zł)\b)/g;
  const CART = /\b(?:add to (?:cart|bag|basket)|buy now|check ?out|cart|basket|warenkorb|panier|carrello|carrito)\b/i;
  const PAY_PATH = /(?:^|\/)(?:checkouts?|payments?|pay|billing|kasse)(?:[/.]|$)/i;
  const CLOSING = /\b(?:store|shop|we(?:'|’)?(?: a)?re) (?:is )?closing\b|\bclosing[- ](?:down|sale|forever)\b|\beverything must go\b|\bgoing out of business\b|\bliquidation sale\b/i;
  const RISKY = /\b(?:pay(?:ments?|able|ing)?|accept(?:ed|ing|s)?|check ?out)\b[^.]{0,80}\b(?:bitcoin|btc|usdt|crypto(?:currency|currencies)?|ethereum|zelle|cash ?app|western union|moneygram|(?:wire|bank) transfer)\b|\bpay(?:ments?)? (?:with|by|via|using)[^.\n]{0,30}\bgift cards?\b/i;
  const SAFE = /visa|master ?card|\bamex\b|american[ -]?express|paypal|apple[ _-]?pay|google[ _-]?pay|shop[ _-]?pay|klarna|afterpay|clearpay|affirm|credit card|debit card|card number|kreditkarte|carte bancaire/i;
  const PHONE = /(?:phone|tel|call|text|mobile|hotline|whatsapp|customer (?:service|care))[^\d+]{0,30}[+(]?\d[\d\s().-]{6,24}\d|\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b|\+\d{1,3}[\s.(-]{0,2}\d[\d\s().-]{6,24}\d/i;
  const STREET = /\b\d{1,6}[a-z]?,? (?:[\w.'’-]{1,30} ){1,4}(?:street|st|avenue|ave|road|rd|boulevard|blvd|drive|dr|lane|ln|way|parkway|pkwy|highway|hwy|court|ct|square|suite|floor)\b|\b[A-Z]{2},? \d{5}(?:-\d{4})?\b|\b[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\b|(?:stra(?:ß|ss)e|str\.|rue|via|calle|plaza|laan|straat)[^\n]{0,40}\d|\bp\.? ?o\.? box \d/i;
  const COMPANY = /\b(?:inc|llc|ltd|limited|gmbh|corp|corporation|pty|plc|b\.?v|s\.?r\.?l|s\.?a\.?s|aps|oy)\b\.?/i;
  const HOLDER = /(?:©|\(c\)|\bcopyright\b)[\s©]{0,10}(?:\d{4}(?:\s{0,3}[-–]\s{0,3}\d{4})?)?[\s,]{0,10}([^\n|.,©]{2,60})/i;
  const WEBMAIL = /(?<![\w.+-])[\w.+-]{1,64}@(?:gmail|outlook|hotmail|yahoo|qq|163|126|proton|protonmail|aol|gmx|mail)\.(?:com|me|net|de|ru)\b/i;
  const SOCIAL = /facebook|instagram|tiktok|pinterest|twitter|youtube/i;
  const NOT_TEXT = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'TEXTAREA']);

  function pageText() {
    const body = all('body', 1)[0];
    if (!body) return { text: '', cut: false };
    const walker = doc.createTreeWalker.call(document, body, NodeFilter.SHOW_TEXT);
    const parts = [];
    let size = 0;
    let nodes = 0;
    while (size < MAX_TEXT && nodes < MAX_NODES && walker.nextNode()) {
      nodes++;
      const value = walker.currentNode.nodeValue;
      if (NOT_TEXT.has(walker.currentNode.parentNode.nodeName)) continue;
      if (value.length < 2 && !/[$€£¥₹©]/.test(value)) continue;
      parts.push(value);
      size += value.length;
    }
    let cut = size >= MAX_TEXT || nodes >= MAX_NODES;
    if (cut) {
      // Too long to read to the end: the footer holds the shop's details.
      const footer = all('footer').pop();
      if (footer) {
        parts.push(textOf(footer).slice(0, 20000));
        cut = false;
      }
    }
    return { text: parts.join('\n').slice(0, MAX_TEXT + 20000), cut };
  }

  function amount(text) {
    const [, whole, cents] = /^(.*?)(?:[.,](\d{1,2}))?$/.exec(text.replace(/[^\d.,]/g, '').replace(/[.,]+$/, ''));
    return Number(`${whole.replace(/[.,]/g, '')}.${cents || 0}`);
  }

  /** Crossed-out prices next to a lower one, and how many are 60% off or more. */
  function discounts() {
    const seen = new Set();
    const texts = new Map(); // products share their outer boxes: read each box once
    const read = (box) => {
      if (!texts.has(box)) {
        const text = textOf(box);
        texts.set(box, text.length > 400 ? null : text);
      }
      return texts.get(box);
    };
    let count = 0;
    let deep = 0;
    for (const el of all('s, del, strike, [class*="compare" i], [class*="was-" i], [class*="old-price" i], [class*="price-old" i], [class*="original" i]')) {
      const text = textOf(el);
      const found = text.length < 60 && text.match(PRICE);
      if (!found) continue;
      const before = amount(found[0]);
      for (let box = parentOf(el), up = 0; box && up < 4; box = parentOf(box), up++) {
        const around = read(box);
        if (around === null || seen.has(box)) break;
        // The highest lower price, so "4 payments of $5" isn't taken for the sale price.
        const now = Math.max(0, ...(around.match(PRICE) || []).map(amount).filter((n) => n < before));
        if (!now) continue;
        seen.add(box);
        count++;
        if (now <= before * 0.4) deep++;
        break;
      }
    }
    return { count, deep };
  }

  /** What the shop calls itself: its site name, title, logo and copyright line. */
  function claims(text) {
    const names = all('meta[property="og:site_name"], meta[name="application-name"]', 3).map((el) => attr(el, 'content'));
    const title = (all('head > title', 1).map(textOf)[0] || '').slice(0, 300);
    const parts = title.split(/\s+[|–—·:-]\s+|\s*\|\s*/);
    names.push(parts[0], parts[parts.length - 1], title);
    for (const el of all('header img[alt], a[href="/"] img[alt], img[class*="logo" i][alt]', 3)) names.push(attr(el, 'alt').slice(0, 300).replace(/\blogo\b/i, ''));
    const holder = HOLDER.exec(text);
    if (holder) names.push(holder[1].replace(/\ball rights.*/i, '').replace(COMPANY, ''));
    return [...new Set(names.map((n) => n.slice(0, 300).trim().slice(0, 100)).filter(Boolean))].slice(0, 10);
  }

  function deadSocialLinks() {
    let dead = 0;
    for (const el of all('a', 2000).slice(-400)) {
      const href = attr(el, 'href').slice(0, 500).trim();
      const label = `${href} ${attr(el, 'aria-label')} ${attr(el, 'title')} ${attr(el, 'class')} ${textOf(el).slice(0, 40)}`;
      if (SOCIAL.test(label) && /^(?:|#.*|\/|javascript:.*|(?:https?:)?\/\/(?:[\w-]+\.)?\w+\.com\/?)$/i.test(href)) dead++;
    }
    return dead;
  }

  function paysSafely(text) {
    if (SAFE.test(text)) return true;
    return all('img, svg, use, [class*="payment" i]').some((el) => SAFE.test(
      ['alt', 'src', 'class', 'aria-label', 'href', 'id'].map((name) => attr(el, name).slice(0, 300)).join(' ')));
  }

  /** The summary for a shop or payment page; null for any other page. */
  function features() {
    const payment = PAY_PATH.test(location.pathname)
      || all('input[autocomplete^="cc-" i], input[name*="cardnumber" i], input[id*="card-number" i]', 1).length > 0;
    const { text, cut } = pageText();
    const prices = (text.match(PRICE) || []).length;
    if (!payment && !(prices >= 8 || (prices >= 2 && CART.test(text)))) return null;

    const off = discounts();
    const data = all('script[type="application/ld+json"]', 10).map((el) => textOf(el).slice(0, 20000)).join('\n');
    const risky = RISKY.test(text);
    return {
      payment,
      cut,
      claims: claims(text),
      discounts: off.count,
      deep: off.deep,
      closing: CLOSING.test(text),
      risky,
      safe: risky && paysSafely(text),
      deadSocial: deadSocialLinks(),
      phone: PHONE.test(text) || all('a[href^="tel:" i]', 1).length > 0 || /"telephone"\s*:\s*"[^"]/.test(data),
      street: STREET.test(text) || /"streetAddress"\s*:\s*"[^"]/.test(data),
      company: HOLDER.test(text) || COMPANY.test(text),
      webmail: WEBMAIL.test(text) || all('a[href^="mailto:" i]', 5).some((el) => WEBMAIL.test(attr(el, 'href'))),
    };
  }

  let last = '';
  function check(force) {
    const start = performance.now();
    let found = null;
    try {
      found = features();
    } finally {
      lt.runs++;
      lt.ms += performance.now() - start;
    }
    const summary = found && `${location.pathname}${JSON.stringify(found)}`;
    if (!found || (summary === last && !force)) return;
    last = summary;
    chrome.runtime.sendMessage({ type: 'page:features', features: found }).catch(() => {});
  }

  const whenIdle = (fn) => requestIdleCallback(() => fn(), { timeout: 2000 });
  function start() {
    // Incognito windows have no list of flagged sites to load the reminder on, so each page asks.
    if (chrome.extension.inIncognitoContext) whenIdle(() => chrome.runtime.sendMessage({ type: 'incognito:page' }).catch(() => {}));
    whenIdle(check);
    setTimeout(() => whenIdle(check), 3000); // shops often fill in products late
  }

  function ready() {
    if (readyState(document) === 'loading') addEventListener('DOMContentLoaded', start, { once: true });
    else start();
  }
  if (document.prerendering === true) addEventListener('prerenderingchange', ready, { once: true, capture: true });
  else ready();

  // Sites that change pages without reloading. A page can't keep it busy: after
  // 20 quick checks there is one every 10 seconds, until the page calms down.
  const SLOW = 10000;
  let timer = 0;
  let left = 20;
  let counted = performance.now();
  self.navigation?.addEventListener('currententrychange', () => {
    if (timer) return;
    const now = performance.now();
    left = Math.min(20, left + (now - counted) / SLOW);
    counted = now;
    const wait = left >= 1 ? 1000 : SLOW;
    left = Math.max(0, left - 1);
    timer = setTimeout(() => {
      timer = 0;
      whenIdle(check);
    }, wait);
  });

  // Only LookTwice can send this: the user asked for the domain's age.
  chrome.runtime.onMessage.addListener((message, sender) => {
    if (sender.id === chrome.runtime.id && message?.type === 'recheck') check(true);
  });
})();
