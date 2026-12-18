# Every rule, with its evidence

LookTwice was built to a list of rules, set before any code was written. This
page goes through them one by one for version 1.0.1, as checked on 18 December
2026 on a Mac with Chrome 159.

Names `in this style` with spaces are tests. `python3 tests/run.py` runs all of
them, and a static check fails if a test named here doesn't exist. GitHub runs
the same tests on Linux for every pull request.

## Not met, or only partly

| Rule | What's true instead |
|---|---|
| The page check covers shops, **login pages** and payment pages | Login pages aren't checked. The brand list holds shop brands, so it would miss most copies of banks and email services. Adding those brands could flag honest shops that show a PayPal logo, and that hasn't been measured. Chrome's Safe Browsing is there for such pages |
| A missing **returns policy** counts as a sign | It doesn't. Phone number, street address, company name and a free email account do |
| The page check takes under **20 ms** with the processor slowed down four times | The typical check does: 1 ms on a small page, 4 ms on a long article, 14 ms on a shop with 400 products. The slowest single check of that shop took 21 to 29 ms. It runs after the page has loaded |
| **No measurable delay** to page loading | Measurable, but too small to notice: about 1.5 ms on a small page, 6 to 7 ms with the processor slowed down four times. On bigger pages it disappears in the noise. Zero isn't realistic for an extension that looks at pages |
| Websites **can't detect** LookTwice, "as far as Chrome allows" | A flagged site can notice that something was added to its page. Any site can notice that an address on the public list is blocked. See the [threat model](../THREAT_MODEL.md#a-malicious-website) |
| Works with **screen readers** | Names, roles, order, contrast and keyboard use are tested. No person has tried it with a screen reader yet |
| Catches copycat shops | Careless ones, yes. A careful copy on an address without the brand's name gets no amber caution: 0% in a simulation. [The numbers](FALSE_ALARMS.md#what-it-still-catches) |

## Dropped on purpose

These were in the first plan and were taken out before or during the work.

| Rule | Why |
|---|---|
| Sign the scam list, and keep the signing key safe | Signing needs someone to publish a signed list every day. LookTwice must run without upkeep, so it downloads HaGeZi's list directly and checks its format, size, version, date and how much it changed. [What that leaves open](../THREAT_MODEL.md#a-poisoned-or-broken-scam-list) |
| An "I already paid" section and a way to report false alarms | Left out to keep the warnings small |
| Chrome Web Store | LookTwice is installed from this repository only. Nothing was published there |

## Privacy

| Rule | Evidence |
|---|---|
| No analytics, tracking, accounts, unique IDs or error reports | `code: no unsafe patterns or unexpected addresses`: there is one place in the code that can send a request, and a fixed set of addresses. Chrome blocks every other address, because of the security policy in `manifest.json` |
| Never send visited sites, page content or hashes of them automatically | `privacy: in the whole run, LookTwice contacted only the scam-list addresses` and `privacy: no contact except the list and clicked age lookups; no visited site on disk` |
| The only automatic request is the list, the same file for everyone | The same two tests. The request carries no cookies, referrer or origin: `first install: downloads the list, and a listed site already open is sent to the warning` |
| Say that the host sees your IP address | In [PRIVACY.md](../PRIVACY.md) and in LookTwice's settings |
| No browsing history; store only settings, list and choices | `after install: list stored, never-flag entries dropped, rules and daily check set, nothing else stored`. Incognito: `Incognito: everything is forgotten with the last window, and nothing reaches the disk` |
| Domain age only after a click | `domain age: the registry is asked only after a click, once, without cookies` |
| A policy in plain language that matches the code | [PRIVACY.md](../PRIVACY.md), compared line by line with the code for this version |
| A test that fails on any unexpected address | The two privacy tests above, on every pull request |

## Security

| Rule | Evidence |
|---|---|
| Fewest permissions, with Chrome's exact warning | Table in [SECURITY.md](../SECURITY.md#permissions). `manifest: permissions, CSP, messaging` fails on any change |
| No remote code, `eval`, inline scripts or CDN code; strict security policy | `code: no unsafe patterns or unexpected addresses` and `manifest: permissions, CSP, messaging` |
| Never insert page content as HTML | `security: Chrome enforces Trusted Types on the warning page`, `attack: HTML or javascript: in the blocked address is never run` |
| No messages from websites or other extensions; check every internal one | `security: scripts in web pages can neither read LookTwice storage nor message LookTwice`, `attack: forged or misdirected messages change nothing`, `messages: only exact shapes from the right sender pass` |
| The red warning is LookTwice's own page; expose as little as possible | `attack: a web page cannot open or frame LookTwice pages`. One file is exposed, and [SECURITY.md](../SECURITY.md#permissions) says why |
| A site can't fake, hide or click the warnings, as far as Chrome allows | `attack: a page that deletes the caution gets the full-page warning`, `attack: a page that covers the caution gets the full-page warning`, `attack: pages cannot press, read or disable the buttons`, `attack: even a hijacked page script cannot turn warnings off or start lookups`, and six tests named "overlay" |
| A site can't learn your choices | `privacy: other sites cannot find out which sites you chose to open` |
| Check format, size and version of the list; refuse older ones; keep the last good one | `bad lists: rejected or held, the current list is kept, and no other copy is tried`, `list: rejects anything over 5 MB`, `update policy: same or older version is not installed`, `update policy: a big change waits 48 hours` |
| No dependencies | None to run, test or build it. GitHub's checkout step is pinned to one exact version |
| A threat model that covers the five named attackers | [THREAT_MODEL.md](../THREAT_MODEL.md): hostile site, poisoned list, stolen account, compromised dependency, honest site flagged |
| Don't claim to be unhackable; list what remains | The "What's left" column there |

## Detection

| Rule | Evidence |
|---|---|
| One bad shop must not flag its whole platform | `list: never-flag entries are dropped, not blocked`, `address: registrable domains follow the Public Suffix List` |
| One weak sign never triggers a caution | `score: no single sign is worth enough, and only deception can carry a caution`, `score: an address alone never causes a caution` |
| Weights in one file, with a reason for each | [`extension/lib/score.js`](../extension/lib/score.js) |
| Skip well-known sites, but don't trust shared platforms | `score: popular sites and official brand sites are skipped`, `score: a shop on a popular platform is checked like any other` |
| Works offline with the last list | `offline: all stored data lost and no internet: still protected, and recovers by itself`, `reliability: an unreachable host falls back to the next copy; with all down, blocking still works and a retry is set` |

## What you see

| Rule | Evidence |
|---|---|
| A verdict in one sentence, specific reasons, the list's name, date and link | `red page: reasons and check links are behind "Why", links open only on click, focus starts on Leave`, `amber: an unlisted copy of francescas.com shows the caution, kept in memory only` |
| Links to check a site yourself that really work, opened only by a click, with a note that they share the address | All four were opened by hand with `example.com` on 18 December 2026. BBB has no address for a single site, so that link opens its search page |
| "Leave this site" first; continuing is remembered and can be undone | `continue anyway: asks to confirm, opens the site, remembers the choice, shows a reminder`, `settings: "Block again" undoes the choice and the site is blocked again` |
| A reminder on every page of a flagged site | `reminder: on every page of that site, also with a strict page CSP, and on no other site`, `every page: small reminder on later pages, full caution again at checkout`, `amber: a shop that moves you on at once cannot use up the full caution` |
| Never "safe" or "verified"; never call an amber site a scam | `wording: never "safe", and amber never says "scam"` |
| Keyboard, dark mode, reduced motion, no sounds | `keyboard: the red warning works without a mouse`, `keyboard: the caution is the first thing Tab reaches, and Enter leaves the site`, and contrast checks in light and dark. Nothing moves and nothing makes a sound |
| All text in locale files | `text: every text key exists and is used` |

## Speed and size

Measured three times on an otherwise idle Mac with an M2 chip (`python3 tests/speed.py`).

| Target | Measured |
|---|---|
| List check under 5 ms | 0.0014 ms in LookTwice's own code. The blocking itself is done by Chrome |
| Page check under 20 ms at a four times slower processor | 1, 4 and 14 ms in the middle, up to 29 ms. Partly met, see above |
| Code added to pages under 15 KB compressed | 5.0 KB on every page, 10.6 KB on flagged sites |
| Extension and list under 3 MB | 0.65 MB and 0.17 MB |
| No delay to page loading | About 1.5 ms. Not met, see above |
| No polling or permanent background process | Chrome starts LookTwice when it's needed and stops it again: `worker: Chrome may stop the background worker at any time`. After 20 quick extra checks on a page, at most one every 10 seconds: `flood: a page that changes its address all the time is not checked each time`, `flood: but a long visit without reloading is still checked, also at the checkout` |
| List at most once a day, skipped if unchanged | `update: a newer list is installed, and an unchanged list is not downloaded again`. Only failed downloads are tried again sooner |

## Testing

| Rule | Evidence |
|---|---|
| Never visit a real scam site | The test browser can reach only this computer. The separate measurement left out every site on a public scam list |
| francescasonlinesale.com is amber when unlisted and red when listed | `amber: francescasonlinesale.com itself gets the caution when no list knows it`, `red: typing a listed address shows the warning, and the site gets no request`. Both use a local copy |
| francescas.com gets no warning | `no warning: francescas.com, honest shops, popular shops and ordinary pages` |
| No red on 1,000 popular sites, amber on fewer than 0.5% | Red: 0 of the 9,998 most popular addresses. Amber: 0 of 1,413 popular sites and 0 of 1,049 small shops, after one wrong caution was fixed. [All numbers](FALSE_ALARMS.md), bad ones included |
| Slow network, offline, slow processor | `slow network: one host never answers, one stops halfway through the file, and the update still works`, the two offline tests above, and the speed test |
| In real Chrome, not only unit tests | Everything above runs in Google Chrome |

## GitHub

Read from GitHub's settings on 18 December 2026.

| Rule | Evidence |
|---|---|
| No direct pushes to `main`, no force pushes | Rule "Protect main" is active, with no exceptions. One branch and one pull request per milestone |
| Secret scanning and dependency alerts | On, with push protection. 0 open alerts |
| Checks on every pull request | Static checks, unit and Chrome tests, size limits and the network test in [`ci.yml`](../.github/workflows/ci.yml), plus GitHub's code scanning. GitHub shows a failed check but doesn't block the merge. There's no separate style linter: it would have been the only dependency |
| No secrets in the repository | `files: no links, keys or unexpected files`, and none found in the history |

## Install from the README

Done step by step from a fresh download into an empty home folder: download,
install, check the files, update, uninstall. The names the README uses for Chrome's
buttons were compared with Chrome 159. The tests also install with the script and
run that copy, but load it through Chrome's test interface. Clicking **Load
unpacked** and choosing the folder is the one step no test covers.
