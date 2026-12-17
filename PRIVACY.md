# Privacy policy

Last updated: 17 December 2026 (version 0.1.0)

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

Everyone gets the same file, so the request says nothing about which sites you
visit. Like any download, the host can see your IP address, the time, and that
the request came from Chrome. LookTwice sends no cookies, no referrer and no
identifier with it.

If the list hasn't changed, the request carries a short tag that marks which
version LookTwice already has, and nothing is downloaded. Everyone with that
version sends the same tag.

**Only when you click:** the warning page has links to Google Safe Browsing,
VirusTotal, ScamAdviser and BBB Scam Tracker. Opening one shares the site's
name with that service. The page says so next to the links.

**Nothing else.** No analytics, telemetry, error reports, accounts or unique
IDs. LookTwice never sends the addresses you visit, page content, or hashes of
them.

## What LookTwice stores on your computer

All of it is kept in Chrome's storage for LookTwice. Web pages can't read it.

- **The scam list:** about 10,000 domain names, with its version and date.
- **The list's download status:** when it was last checked, whether that
  worked, the version tag from each host, and which notices were shown.
- **Sites you chose to open anyway:** the domain and the date you chose it.
  Remove them in LookTwice's settings.
- **A random number:** LookTwice's warning page uses it to make sure a warning
  came from LookTwice. It never leaves your computer.

LookTwice doesn't store your browsing history.

## How this is enforced

- The extension's security policy (in `extension/manifest.json`) lets it
  connect only to the four list hosts above. Chrome blocks any other address.
- An automated test (`python3 tests/run.py`, "privacy") records every request
  LookTwice makes in a full test run. It fails if any goes to an unexpected
  address.
- Another test checks the list request's headers. It fails if the request
  carries cookies, a referrer or an origin.

## Chrome itself

This policy covers LookTwice only. Chrome has its own features that contact
Google, such as Safe Browsing. LookTwice doesn't change them.

## Changes

Any change to what LookTwice sends or stores will be listed in
[CHANGELOG.md](CHANGELOG.md) and in this file.
