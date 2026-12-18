# LookTwice

A Chrome extension that warns you before you pay a fake online shop.

It does two things, both on your computer:

- **Red warning.** A site on a public list of reported scams is stopped before
  the page loads.
- **Amber caution.** A shop that isn't on the list but *looks* fake, such as a
  copy of a brand's "closing sale", gets a small caution in the corner.

What you can count on:

- **Private.** It never sends the sites you visit anywhere on its own. Its only
  automatic request is a daily download of the same public list everyone gets.
- **Free.** No account, no ads, no tracking, no paid services.
- **No upkeep.** The list updates itself once a day while you browse.

It was tried on 2,633 real websites: [how often LookTwice is wrong](docs/FALSE_ALARMS.md).
Every rule it was built to follow, with the proof or a plain "not met", is in
[docs/EVIDENCE.md](docs/EVIDENCE.md).

| Red warning: on the scam list | Amber caution: looks fake |
|---|---|
| ![LookTwice's warning page for a listed scam site](docs/images/red-warning-details.png) | ![A caution in the corner of a test shop that copies a brand, with the reasons](docs/images/caution.png) |

| Toolbar popup | Settings |
|---|---|
| ![Popup showing why a shop got a caution](docs/images/popup.png) | ![Settings with flagged shops, the list's status and a test warning](docs/images/settings.png) |

## Install

You need Google Chrome 130 or newer, and `git`. Nothing else: no Node.js, no
packages.

1. Open Terminal and download LookTwice:

   ```bash
   git clone https://github.com/Gondu/looktwice-extension.git
   ```

2. Install it:

   ```bash
   sh looktwice-extension/scripts/install.sh
   ```

   This copies the extension to its own folder, records a checksum of every
   file, and locks the folder. It prints the folder's location (on a Mac,
   `~/Library/Application Support/LookTwice/extension`) and copies it to your
   clipboard.

3. In Chrome, open `chrome://extensions` and turn on **Developer mode** (top
   right).
4. Click **Load unpacked**. Press **Cmd+Shift+G**, paste the folder location,
   press **Return**, then click **Select**.
5. Click the puzzle icon in Chrome's toolbar and pin LookTwice if you like.
   The popup shows "Scam list: … sites, updated …" once the first list has
   downloaded (a few seconds).

Optional:

- **Incognito:** on `chrome://extensions`, click **Details** under LookTwice and
  turn on **Allow in Incognito**. Nothing from Incognito windows is saved:
  **Continue anyway** counts only for that tab, and flagged shops are forgotten
  when you close the last Incognito window.
- **Preloading:** Chrome may connect to a site you're typing before you press
  Return. To stop that, search Chrome's settings for "Preload pages" and turn
  it off. LookTwice still stops the page either way; this only stops the early
  connection.

### Keep in mind

- **Leave Developer mode on.** Since Chrome 134, extensions you load yourself
  are switched off when Developer mode is off.
- **Don't delete the installed folder.** Chrome loads LookTwice from it.
- LookTwice never updates its own code. That's on purpose: nobody can push
  new code to it. To update, see below.

## Update

```bash
cd looktwice-extension
git pull
sh scripts/install.sh
```

Then open `chrome://extensions` and click the reload arrow on LookTwice. Your
settings and choices are kept.

## Check the installed files

```bash
sh looktwice-extension/scripts/install.sh verify
```

This prints `OK` if no installed file has changed since you installed it.

## Uninstall

Remove LookTwice on `chrome://extensions`, then run:

```bash
sh looktwice-extension/scripts/install.sh uninstall
```

## See it work

No real scam site is needed.

- **Red:** open LookTwice's settings and click **Show a test warning**.
- **Amber:** run the command below, then open
  `http://francescas-sale.localhost:8765/` in Chrome. It's a harmless fake shop
  that exists only on your computer.

  ```bash
  python3 looktwice-extension/tests/demo.py
  ```

## What the warnings mean

**Red, "This site is on a scam list":** the site is on [HaGeZi's Fake list](https://github.com/hagezi/dns-blocklists),
a public list of fake shops and scam sites updated several times a day.
LookTwice stopped the page before it loaded. You can leave, or click
**Continue anyway** and confirm. LookTwice then remembers your choice and shows
a small reminder on every page of that site. You can undo it in LookTwice's
settings with **Block again**. Click **Why, and how to check** to see when the
list was last updated and links to check the site yourself.

**Amber, "This may be a fake shop":** the site isn't on the list, but the page
shows several signs that fake shops have in common. Click **Why, and how to
check** to see them. LookTwice adds up points, and one sign alone is never
enough:

| Sign | Points |
|---|---|
| The address uses a brand's name but isn't the brand's site | 3 (2 if the name is an everyday word or a person's name) |
| The address is almost the same as a brand's | 3 |
| The page calls itself by a brand's name | 2 |
| It only seems to accept crypto, wire transfer, Zelle or gift cards | 3 |
| Most products are 60% off or more, or the store is "closing" | 2 |
| Missing phone, street address or company name; free email account | 1 or 2 |
| Social media links that lead nowhere | 1 |
| The address has an ending scam shops often use, like .shop or .top | 1 |
| The address was registered in the last 30 or 180 days (only if you click **Check domain age**) | 3 or 2 |

A caution needs 5 points, at least one sign of deception, and signs of at least
two kinds. Very popular sites and the official sites of about 3,000 brands are
never flagged. Shops on a shared platform, such as Shopify, Gumroad or Blogspot,
are checked like any other. Fairly popular sites whose address resembles a brand
need 8 points. The reason for each number is in
[`extension/lib/score.js`](extension/lib/score.js).

The amber check looks at shops and payment pages. It doesn't check fake login
pages, such as a copy of your bank's. Chrome's own Safe Browsing is there for
those, so keep it on.

The full caution shows until you've had two seconds to see it. After that, the
shop's other pages show a small reminder, and a checkout page the full caution again. If a page hides the caution, LookTwice
shows it as a full page instead. If you know the shop, open LookTwice's settings
and click **Stop warnings**.

**It can be wrong, both ways.** An honest shop can look suspicious, and a
careful fake can look honest. Treat amber as "look twice", not as proof. The
measured numbers, bad ones included, are in
[docs/FALSE_ALARMS.md](docs/FALSE_ALARMS.md).

**No known problems found** (in the popup): the site isn't on the list. That
alone doesn't prove a shop is honest. New fake shops appear every day and
often live only a few days, so they may not be listed yet.

**Look twice at this address** (in the popup): the site isn't on the list and got
no caution, but its address uses a brand's name or imitates it. Click **Check
domain age**: an address registered days ago is another warning sign.

## Privacy

LookTwice stores only the scam list, its download status, and the sites you
chose to open anyway or to trust. Shops that got a caution are remembered in
memory until you close Chrome. It shares a site's address only when you click
**Check domain age** or a link to check a site yourself. The full policy is in
[PRIVACY.md](PRIVACY.md).

## Run the tests

```bash
python3 tests/run.py
```

This needs only Python 3.9+ (built into macOS with Apple's developer tools)
and Google Chrome. It runs:

- **Static checks:** permissions, security rules in the code, text, sizes, secrets.
- **Unit tests:** run inside Chrome.
- **End-to-end tests:** in a hidden Chrome with a throwaway profile. Every test
  site is a harmless local page, and the tests never visit a real website.
- **Reliability tests:** Chrome is closed, restarted and killed, stored data is
  damaged, list hosts hang, and LookTwice is updated and switched off and on.
- **Incognito tests:** both warnings work there, and nothing is saved.
- **Accessibility:** every screen is checked for contrast, text size, names for
  screen readers, button size, keyboard use, narrow windows and high-contrast mode.
- **Speed:** page loads with and without LookTwice, on a computer slowed down
  four times.

`python3 tests/check_real_list.py` checks today's real list against LookTwice's
rules. It downloads the list once. `python3 tests/check_registries.py` tries the
domain-age lookup on real registries.

## How it works

- `extension/background.js` downloads the list once a day. It validates the list,
  then turns it into Chrome blocking rules. Chrome applies the rules itself, so
  checking a site costs no JavaScript and works even while LookTwice is idle.
- `extension/pages/blocked.html` is the red warning page.
- `extension/content/check.js` runs on every page after it has loaded. On
  anything that isn't a shop it stops there. On a shop it sends a short summary
  (counts and yes/no answers) to LookTwice's own background worker.
- `extension/lib/score.js` turns that summary into points. The address comes
  from Chrome, not from the page.
- `extension/content/caution.js`, `card.js` and `reminder.js` draw the caution
  and the reminders. Chrome loads them only on flagged sites.
- `extension/data/` holds the brand names, popular sites, domain endings and
  registry addresses. `tools/build_data.py` builds it from public sources.
- Design and risks: [THREAT_MODEL.md](THREAT_MODEL.md) and [SECURITY.md](SECURITY.md).

## License

GPL-3.0, see [LICENSE](LICENSE). The scam list is HaGeZi's, also GPL-3.0; it
isn't stored in this repository but downloaded by the extension.

Data in `extension/data/`, changed into LookTwice's own format:

- Popular sites: [Chrome UX Report](https://developer.chrome.com/docs/crux) by
  Google, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), through
  [crux-top-lists](https://github.com/zakird/crux-top-lists). Filtered to the
  sites LookTwice needs.
- Domain endings: [Public Suffix List](https://publicsuffix.org/),
  [MPL-2.0](https://mozilla.org/MPL/2.0/).
- Brand names and official sites: [Wikidata](https://www.wikidata.org/), CC0.
- Registry addresses: [IANA](https://data.iana.org/rdap/dns.json).

Brand names belong to their owners. They're used only to recognise copies.
