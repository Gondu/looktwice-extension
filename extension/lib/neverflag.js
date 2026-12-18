// Domains LookTwice never blocks, even if a downloaded list names them.
// A list entry also covers every subdomain, so one bad entry such as
// "myshopify.com" would block every Shopify shop. This set removes those
// entries before any rule is built. It holds shared hosting platforms
// (where only individual subdomains can be scams), very popular sites,
// the list's own download hosts, the official sites of brands that fake
// shops copy (francescas.com among them), and multi-part public suffixes.
// Individual subdomains such as "fake.myshopify.com" can still be blocked.

import { isWellKnown } from './score.js';

const PLATFORMS = [
  'myshopify.com', 'shopify.com', 'shop.app', 'wixsite.com', 'wix.com', 'wixstudio.com',
  'editorx.io', 'square.site', 'squareup.com', 'squarespace.com', 'netlify.app', 'netlify.com',
  'vercel.app', 'vercel.com', 'pages.dev', 'workers.dev', 'github.io', 'githubusercontent.com',
  'gitlab.io', 'blogspot.com', 'blogger.com', 'web.app', 'firebaseapp.com', 'appspot.com',
  'webflow.io', 'carrd.co', 'framer.website', 'framer.app', 'framer.ai', 'weebly.com',
  'weeblysite.com', 'bigcartel.com', 'company.site', 'ecwid.com', 'godaddysites.com',
  'mystrikingly.com', 'strikingly.com', 'wordpress.com', 'wpcomstaging.com', 'tumblr.com',
  'substack.com', 'medium.com', 'notion.site', 'notion.so', 'glitch.me', 'herokuapp.com',
  'onrender.com', 'fly.dev', 'azurewebsites.net', 'azureedge.net', 'cloudfront.net',
  'amazonaws.com', 'b-cdn.net', 'base44.app', 'lovable.app', 'replit.app', 'repl.co',
  'jimdosite.com', 'jimdo.com', 'site123.me', 'webnode.page', 'webador.com',
  'hostingersite.com', 'myportfolio.com', 'sellfy.store', 'gumroad.com', 'linktr.ee',
  'canva.site', 'my.canva.site', 'durable.co', 'odoo.com', 'myspreadshop.com',
  'teespring.com', 'creator-spring.com', 'storenvy.com', 'tictail.com', 'mozello.com',
  'shopbase.com', 'onshopbase.com', 'shoplazza.com', 'myshoplaza.com', 'shopline.com',
  'myshopline.com', 'bigcommerce.com', 'mybigcommerce.com', 'wcomhost.com',
  'googleusercontent.com', 'translate.goog', 'ngrok-free.app', 'ngrok.io', 'trycloudflare.com',
  'r2.dev', 'surge.sh', 'neocities.org', 'w3spaces.com', 'webstarts.com',
];

const POPULAR = [
  'google.com', 'youtube.com', 'gmail.com', 'facebook.com', 'instagram.com', 'whatsapp.com',
  'messenger.com', 'threads.net', 'x.com', 'twitter.com', 'tiktok.com', 'snapchat.com',
  'pinterest.com', 'reddit.com', 'linkedin.com', 'wikipedia.org', 'wikimedia.org',
  'amazon.com', 'amazon.co.uk', 'amazon.de', 'amazon.fr', 'amazon.it', 'amazon.es',
  'amazon.ca', 'amazon.com.au', 'amazon.co.jp', 'ebay.com', 'ebay.co.uk', 'ebay.de',
  'etsy.com', 'walmart.com', 'target.com', 'bestbuy.com', 'costco.com', 'homedepot.com',
  'lowes.com', 'ikea.com', 'aliexpress.com', 'alibaba.com', 'temu.com', 'shein.com',
  'zalando.com', 'asos.com', 'macys.com', 'nordstrom.com', 'kohls.com', 'wayfair.com',
  'apple.com', 'icloud.com', 'microsoft.com', 'live.com', 'outlook.com', 'office.com',
  'bing.com', 'yahoo.com', 'duckduckgo.com', 'netflix.com', 'spotify.com', 'zoom.us',
  'dropbox.com', 'adobe.com', 'paypal.com', 'stripe.com', 'klarna.com', 'afterpay.com',
  'chase.com', 'bankofamerica.com', 'wellsfargo.com', 'americanexpress.com', 'visa.com',
  'mastercard.com', 'cloudflare.com', 'github.com', 'gitlab.com', 'codeberg.org',
  'jsdelivr.net', 'mozilla.org', 'chatgpt.com', 'openai.com', 'anthropic.com', 'claude.ai',
  'gov.uk', 'usa.gov', 'irs.gov', 'ftc.gov', 'europa.eu', 'bbb.org', 'scamadviser.com',
  'virustotal.com', 'usps.com', 'ups.com', 'fedex.com', 'dhl.com',
  // Official sites of brands that fake shops copy are in data/brands.js.
  'francescas.com',
];

// Multi-part public suffixes. An entry equal to one of these would block a
// whole country's or registry's sites.
const SUFFIXES = [
  'co.uk', 'org.uk', 'me.uk', 'ltd.uk', 'plc.uk', 'ac.uk', 'net.uk', 'com.au', 'net.au',
  'org.au', 'co.nz', 'net.nz', 'org.nz', 'co.jp', 'ne.jp', 'or.jp', 'com.br', 'net.br',
  'com.mx', 'com.ar', 'com.cn', 'com.hk', 'com.sg', 'com.tw', 'co.in', 'net.in', 'org.in',
  'co.kr', 'co.za', 'com.tr', 'com.ua', 'com.pl', 'co.il', 'com.my', 'com.ph', 'com.vn',
  'com.co', 'com.pe', 'com.ng', 'com.eg', 'com.sa', 'com.pk', 'co.id', 'co.th', 'com.es',
  'com.pt', 'com.gr', 'co.at', 'or.at', 'com.ve', 'com.ec', 'com.uy', 'com.do', 'com.gt',
  'eu.org', 'us.com', 'uk.com', 'eu.com', 'de.com', 'cn.com', 'za.com', 'us.org',
];

const NEVER_FLAG = new Set([...PLATFORMS, ...POPULAR, ...SUFFIXES]);

export function isNeverFlag(domain) {
  return NEVER_FLAG.has(domain) || isWellKnown(domain);
}

export const NEVER_FLAG_SIZE = NEVER_FLAG.size;
