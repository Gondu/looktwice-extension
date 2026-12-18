# Privacy policy

Last updated: 18 December 2026 (version 1.0.1)

LookTwice checks websites on your computer. It doesn't collect, send or sell
anything about you or your browsing.

## What LookTwice sends, and when

**Once a day, automatically:** it asks for a new copy of the public scam list
from this address:

`https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/fake-onlydomains.txt`

If that host can't be reached, it tries these copies of the same file, in this
order:

- `https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/wildcard/fake-onlydomains.txt`
- `https://codeberg.org/hagezi/mirror2/raw/branch/main/dns-blocklists/wildcard/fake-onlydomains.txt`
- `https://gitlab.com/hagezi/mirror/-/raw/main/dns-blocklists/wildcard/fake-onlydomains.txt`

If none of them answers, for example because you're offline, it tries again after
5 minutes, 30 minutes, 2 hours and then every 6 hours until one does. The
**Check now** button in the settings asks right away.

Everyone gets the same file, so the request says nothing about which sites you
visit. Like any download, the host can see your IP address, the time, and that
the request came from Chrome. LookTwice sends no cookies, no referrer and no
identifier with it.

If the list hasn't changed, the request carries a short tag that marks which
version LookTwice already has, and nothing is downloaded. Everyone with that
version sends the same tag.

**Only when you click "Check domain age":** LookTwice asks the registry that
manages that web address when it was registered. For `example.com` that's
Verisign. The registry sees the domain name (not the page) and your IP address.
No cookies, referrer or identifier are sent. The button is in the amber caution
and in the toolbar popup.

**Only when you click a link:** the warnings have links to Google Safe Browsing,
VirusTotal, ScamAdviser and BBB Scam Tracker. Opening one shares the site's
name with that service. The text next to the links says so.

**Nothing else.** No analytics, telemetry, error reports, accounts or unique
IDs. LookTwice never sends the addresses you visit, page content, or hashes of
them on its own.

## What LookTwice reads on web pages

A small script looks at each page after it has loaded, on your computer. If the
page isn't a shop or a payment page, it stops there. On those, it passes a
short summary to LookTwice's own background process: the shop's name for
itself, how many prices are marked down, and yes/no answers such as "shows a
phone number". It never reads form fields, such as your name, password or card
number. The summary is used once to work out the score and isn't kept.

## What LookTwice stores on your computer

All of it is kept in Chrome's storage for LookTwice. Web pages can't read it.

- **The scam list:** about 10,000 domain names, with its version and date.
- **The list's download status:** when it was last checked, whether that
  worked, the version tag from each host, and which notices were shown.
- **Sites you chose to open anyway:** the domain and the date you chose it.
  Remove them in LookTwice's settings.
- **Shops you trust:** the domain and date of shops you turned caution warnings
  off for. Remove them in LookTwice's settings.
- **A random number:** LookTwice's warning page uses it to make sure a warning
  came from LookTwice. It never leaves your computer.

Kept in memory only, and gone when you close Chrome:

- **Shops that got a caution:** the domain, the reasons, and the time. This is
  what makes the reminder appear on the shop's other pages.
- **Domain ages you looked up**, so the registry is asked only once.
- **The address of a page that hid the caution**, so you can go back to it.
- **A marker that LookTwice has finished starting up.**

LookTwice doesn't store your browsing history.

## Incognito windows

LookTwice works in Incognito windows only if you allow it in Chrome. Then nothing
that happens there is saved to disk, and your normal windows don't get to know it:

- Flagged shops, and shops you trust in the settings there, are kept in memory,
  apart from your normal windows. They're forgotten when you close the last
  Incognito window.
- **Continue anyway** counts only for that tab.
- Sites you chose to open or trust in normal windows also count in Incognito.

## How this is enforced

- The extension's security policy (in `extension/manifest.json`) lets it
  connect only to the four list hosts above and to the official domain
  registries. Chrome blocks any other address. The registries are in
  `extension/data/rdap.js`.
- An automated test (`python3 tests/run.py`, "privacy") records every request
  LookTwice makes in a full test run. It fails if any goes to an unexpected
  address, or if a registry is asked without a click.
- The same test looks through everything stored on disk. It fails if a visited
  shop is in it. Another test does the same for Incognito windows.
- Another test checks the list request's headers. It fails if the request
  carries cookies, a referrer or an origin.

## Chrome itself

This policy covers LookTwice only. Chrome has its own features that contact
Google, such as Safe Browsing. LookTwice doesn't change them.

## Changes

Any change to what LookTwice sends or stores will be listed in
[CHANGELOG.md](CHANGELOG.md) and in this file.
