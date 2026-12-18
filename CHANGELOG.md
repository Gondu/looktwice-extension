# Changelog

## 1.0.1 (December 2026)

A second review of the whole project, after the first real use. Every fix has a
test that failed before it.

- **A copied shop is noticed more often.** If the web address borrows a brand's
  name, the page now only has to mention that brand, in any wording. Before, a
  title such as "Brand® Official Site" or "Brand's Boutique" went unnoticed. No
  site from the 1.0.0 false-alarm measurement gets a new caution.
- **A shop can't use up the full caution by moving you to another page at once.**
  It now counts as seen only after two seconds, or when you close it.
- The popup no longer says "No known problems found" about an address that borrows
  a brand's name. It says which brand, and that a recent registration is another
  warning sign.
- The reminder "this site is on a scam list" stops when the list drops the site.
- On shops that change pages without reloading, checks stopped for good after 20
  pages. Now they only slow down for a while.
- Chrome no longer shows a "Warnings" button for LookTwice, or an "Errors" button
  after a shop's tab is closed quickly. Both were harmless.
- **Warnings can't lose their words.** After LookTwice is switched off and on, Chrome
  sometimes has no texts for it, and the red page and the popup then showed internal
  names such as "blockedHeading". LookTwice now carries a copy of its texts.
- A rejected download restarts the 48-hour wait for a big list change.
- The test that looks for visited sites on the disk could miss one, because Chrome
  compresses its files. It no longer can, and it still finds none.

## 1.0.0 (milestone 5, December 2026)

Every rule checked one by one, with the proof in [docs/EVIDENCE.md](docs/EVIDENCE.md).
That turned up these problems. Every bug fix has its own test.

- **Incognito now shows LookTwice's warnings.** Until now, listed sites were stopped
  there, but Chrome showed its own "blocked" error page instead of the red warning.
  The 0.3.0 notes said Incognito worked; that test was too weak to notice.
- **Incognito leaves nothing behind.** "Continue anyway" counts for that tab only,
  and everything is forgotten with the last Incognito window.
- A shop could avoid the amber caution with an odd subdomain (such as one with an
  underscore) or a very long address. A listed site with such an address was
  stopped, but the red page couldn't say why.
- Other websites could find out which listed sites you had chosen to open, by
  loading them in a frame.
- Shops on popular shared platforms, such as Gumroad or Tumblr, are no longer
  exempt from the amber caution.
- If LookTwice's stored data was lost, the red page could say "This warning can't
  be shown" for a moment instead of giving the reason. The site was still stopped.
- The text on the red page, in the settings and on the full-page caution was
  smaller than intended, about 11 pixels. It's 15 now.
- The list check is stricter. It holds a change if more than 20% of the entries
  are added or removed at once (it was 40% in total size), and rejects a version
  dated in the future.
- The red page shows when the list was last updated, and whose brand name the
  address uses.
- Each weight in `extension/lib/score.js` now has its reason next to it.

Known gap: fake login pages get no amber caution, only fake shops do.

Permissions: unchanged. Privacy: nothing new is sent or stored.

## 0.4.0 (milestone 4, 18 December 2026)

False alarms, measured on real websites, and accessibility.

- Measured on 2,541 real websites. Results, bad ones included:
  [docs/FALSE_ALARMS.md](docs/FALSE_ALARMS.md).
- Fixed: an honest shop was flagged because its name contains an everyday word
  that is also a brand. Such a brand, and one that is also a person's name, now
  counts only if the page uses exactly that name.
- Fixed: the caution could name a product instead of its maker, or show a brand's
  name with a piece missing.
- Accessibility: the caution is the first thing the Tab key reaches. All buttons
  and links are at least 24 pixels high. Buttons keep a border in high-contrast
  mode. Screen readers are told the caution is in English, also on foreign pages.
- Fixed: "Open the site anyway" can be pressed again after opening failed.
- Fixed: in a very narrow window with a scrollbar, the caution's left edge was cut off.
- The domain-age lookup was tried on real registries: 18 of 19 gave a date.

Permissions and privacy: unchanged.

## 0.3.0 (milestone 3, 17 December 2026)

Reliability, and more attacks on the amber caution.

Fixed, each with a test that failed before:

- A list host that accepts the connection and then hangs no longer stops the
  update. Chrome used to end LookTwice's worker before the next copy was
  tried. Each host now gets 20 seconds, and the next try is planned before a
  download starts.
- Stored data that is lost or damaged is repaired at the next start, and the
  list is downloaded again. Until then Chrome's rules keep blocking known
  sites. Choices that were lost have to be made again.
- A site that is added to the list while it's open in a tab is now stopped.
- Scam sites opened while LookTwice was switched off are caught when it's
  switched on again.
- Choices made at the same moment no longer overwrite each other.
- "Leave this site" still works in a caution that was open while LookTwice
  was updated.
- A page can no longer shrink the caution with page zoom, change its colors,
  or make its buttons dead with a dialog, by switching off clicks or by
  rewriting itself. In the worst cases the full-page caution takes over.
- Text made to be slow to search can no longer freeze the page check.

Tested without needing a change: closing, restarting and crashing Chrome (also
in the middle of a download), restored tabs, and broken or hostile
answers from a domain registry.

Permissions and privacy: unchanged.

## 0.2.0 (milestone 2, 17 December 2026)

The amber caution for shops that look fake but aren't on the scam list.

- Scores shop pages on your computer: brand names in the address, names the
  page claims, prices, payment methods and contact details. One sign alone is
  never enough.
- Shows the caution on the first page, a small reminder on every later page
  (also on sites that change pages without reloading), and the full caution
  again at checkout.
- If a page deletes or covers the caution, LookTwice shows it as a full page.
- "Check domain age" asks the domain's registry when it was registered. Only
  after a click.
- Settings: "Stop warnings" for a shop you know, "Warn again" to undo it, and
  "Show a test warning" to see the red warning on a made-up address.
- The toolbar popup shows why a shop got a caution.
- A listed site that loads from its own offline cache is now caught when its
  page is checked, if the page is a shop.
- The official sites of about 3,000 brands and very popular sites never get a
  warning, red or amber.
- The reminder can no longer be reached by a page that registers a custom HTML
  tag with the reminder's name.
- `tests/demo.py`: a harmless fake shop on your own computer.

Permissions: unchanged.

Privacy: shops that got a caution are kept in memory until Chrome closes. Shops
you trust are stored. The registry of a domain is contacted only when you click
"Check domain age".

## 0.1.0 (milestone 1, 17 December 2026)

First version: the red warning.

- Downloads HaGeZi's Fake list once a day: from raw.githubusercontent.com,
  or the jsDelivr, Codeberg or GitLab copy if GitHub can't be reached. An
  unchanged list isn't downloaded again.
- Validates every download, and keeps the last good list if one fails.
- Stops listed sites before they load and shows a warning page with the
  reason and links to check the site.
- "Continue anyway" asks to confirm. It's remembered, can be undone in
  settings, and adds a small reminder on every page of that site, including
  pages that change without reloading.
- Toolbar popup: the site's status, and the list's size and age.
- Settings: the sites you chose to open, the list's status, and "Check now".
- Opens one notice tab if the list stops updating for 30 days, or if
  LookTwice loses access to sites.
- Install, verify and uninstall script that keeps the installed copy in its
  own locked folder.
- Tests with no dependencies: static checks, unit tests in Chrome, and
  end-to-end tests in a hidden Chrome against local test sites.

Privacy: stores the list, its download status and the sites you chose to
open. The only automatic request is the daily list download.
