# Changelog

## 0.2.0 (milestone 2, unreleased)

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

## 0.1.0 (milestone 1, unreleased)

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
