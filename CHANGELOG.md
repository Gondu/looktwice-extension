# Changelog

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
