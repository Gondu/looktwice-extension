# Security

## Reporting a problem

Please use GitHub's private reporting:
[Report a vulnerability](https://github.com/Gondu/looktwice-extension/security/advisories/new).
Don't open a public issue for a security problem.

LookTwice is a personal project with no paid support. Reports are read and
fixed on a best-effort basis.

## What LookTwice promises, and what it doesn't

LookTwice is built to be hard to abuse, not "unhackable". Nothing is. The
risks it defends against, and the ones it can't, are in
[THREAT_MODEL.md](THREAT_MODEL.md).

## Permissions

Chrome's warning for these permissions, word for word: **"Read and change all
your data on all websites"**. That one sentence covers all five rows. Chrome
doesn't show it when you load an extension yourself, so read it here.

| Permission | Why | What could go wrong |
|---|---|---|
| All `http` and `https` sites | To stop listed sites and show LookTwice's own page instead, and to look for warning signs on shops | This is the biggest risk. If someone replaced LookTwice's code with their own, it could read and change every page, your bank's included. That's why nothing can update the code but you |
| `declarativeNetRequestWithHostAccess` | Lets Chrome itself stop listed sites, without LookTwice seeing your requests | A bad list could block honest sites. [The limits](THREAT_MODEL.md#a-poisoned-or-broken-scam-list) |
| `scripting` | Shows the caution and the reminder, only on flagged sites | Covered by the first row |
| `storage` | Keeps the list, its status and your choices | Someone who uses your computer can see which sites you chose to open |
| `alarms` | Starts the daily list check | Nothing known |

One file is visible to websites: `pages/blocked.html`, the red warning. Chrome
can only send a blocked page there if it is. Its address is random and changes
every session, so a site can't look for it.

A design without access to all sites was considered. Chrome would then show only
its plain "blocked" error, with no reasons, and there would be no automatic
amber caution.

## Rules the code follows

The tests check each rule; `python3 tests/run.py` runs them.

| Rule | How it's enforced |
|---|---|
| Fewest permissions: `declarativeNetRequestWithHostAccess`, `storage`, `alarms`, `scripting`, plus access to http and https sites | Static check fails on any change |
| No remote code, `eval`, inline scripts or code from a CDN. Downloaded files are data only | Content Security Policy in the manifest, plus a static check of the code |
| Page text, titles and addresses are never inserted as HTML; text is set with `textContent` only | Static check bans HTML-writing APIs. Chrome's Trusted Types blocks `innerHTML` on LookTwice's pages (tested) |
| Web pages and other extensions can't message LookTwice | `externally_connectable` names only LookTwice itself (tested with a second extension) |
| Every internal message is checked: who sent it (as reported by Chrome) and its exact shape | `extension/lib/messages.js`, unit tests, forged-message tests |
| Web pages can't read LookTwice's storage | `storage.local.setAccessLevel('TRUSTED_CONTEXTS')` (tested from a page) |
| The warning page can't be opened, framed or faked by a website | It's reachable only through a per-session random address. It refuses to show inside a frame, and needs a random token LookTwice made (tested) |
| A bad list can't break LookTwice | The list is validated: size, format, version, date, count, a never-block set, and big changes held for 48 hours. On failure the last good list is kept (tested) |
| Only the scam-list hosts and the official domain registries can be contacted, and a registry only after a click | `connect-src` in the manifest (checked against the code's own lists), plus a network test |
| Every request goes through one function: no cookies, no referrer, no redirects, a size limit and a time limit | Static check allows one `fetch` in the whole extension; tested with huge, hanging, redirecting and broken answers |
| A web page can't press, read, hide or turn off the amber caution without LookTwice noticing | Closed shadow root, real clicks only, and a full-page warning if it's removed or covered (tested against pages that try) |
| Warnings can only be turned off on LookTwice's settings page | Message rules, tested from a page script's position |
| Nothing from Incognito windows reaches the disk or your normal windows | A separate LookTwice worker for Incognito, with a memory-only store (tested by searching Chrome's files) |
| LookTwice never calls a site "safe" or "verified", and never calls an amber site a scam | Static check of every text |
| No runtime or development dependencies | Nothing to install. The tests use only Python's standard library and Chrome |

## Keys and secrets

- **There is no signing key.** LookTwice is loaded from your own copy, not
  from a store. The scam list isn't signed by LookTwice: it's checked on your
  computer instead.
- **The `key` field in `manifest.json` is a public key.** It only fixes the
  extension's ID, so the ID is the same on every install and can't identify
  you. Its private key was deleted right after it was made and never stored
  anywhere, so it can't leak. If LookTwice is ever published to the Chrome Web
  Store, the store signs the package and this field is removed.
- **The repository holds no secrets.** A static check fails on private keys or
  key files. GitHub secret scanning and push protection are on.

## Updating safely

LookTwice never updates its own code. To update, pull the code, read the
changes, then run `sh scripts/install.sh`. The installer copies the extension
to a separate locked folder; `sh scripts/install.sh verify` shows whether any
installed file changed since.
