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

## Rules the code follows

The tests check each rule; `python3 tests/run.py` runs them.

| Rule | How it's enforced |
|---|---|
| Fewest permissions: `declarativeNetRequestWithHostAccess`, `storage`, `alarms`, `scripting`, plus access to http and https sites | Static check fails on any change |
| No remote code, `eval`, inline scripts or code from a CDN. Downloaded files are data only | Content Security Policy in the manifest, plus a static check of the code |
| Page text, titles and addresses are never inserted as HTML; text is set with `textContent` only | Static check bans HTML-writing APIs. Chrome's Trusted Types blocks `innerHTML` on LookTwice's pages (tested) |
| Web pages and other extensions can't message LookTwice | `externally_connectable` is empty (tested) |
| Every internal message is checked: who sent it (as reported by Chrome) and its exact shape | `extension/lib/messages.js`, unit tests, forged-message tests |
| Web pages can't read LookTwice's storage | `storage.local.setAccessLevel('TRUSTED_CONTEXTS')` (tested from a page) |
| The warning page can't be opened, framed or faked by a website | It's reachable only through a per-session random address. It refuses to show inside a frame, and needs a random token LookTwice made (tested) |
| A bad list can't break LookTwice | The list is validated: size, format, version, count, a never-block set, and big changes held for 48 hours. On failure the last good list is kept (tested) |
| Only the scam-list hosts and the official domain registries can be contacted, and a registry only after a click | `connect-src` in the manifest (checked against the code's own lists), plus a network test |
| Every request goes through one function: no cookies, no referrer, no redirects, a size limit and a time limit | Static check allows one `fetch` in the whole extension; tested with huge, hanging, redirecting and broken answers |
| A web page can't press, read, hide or turn off the amber caution without LookTwice noticing | Closed shadow root, real clicks only, and a full-page warning if it's removed or covered (tested against pages that try) |
| Warnings can only be turned off on LookTwice's settings page | Message rules, tested from a page script's position |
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
