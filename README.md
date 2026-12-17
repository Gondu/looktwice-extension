# LookTwice

A Chrome extension that warns you before you pay a fake online shop.

LookTwice checks every website you open against a public list of reported scam
sites. The check happens on your computer. If a site is on the list, LookTwice
stops it before the page loads and shows a warning instead.

- **Private.** It never sends the sites you visit anywhere. Its only automatic
  request is a daily download of the same public list everyone gets.
- **Free.** No account, no ads, no tracking, no paid services.
- **No upkeep.** The list updates itself once a day while you browse.

> Status: milestone 1 of 5. LookTwice blocks sites on the scam list (the red
> warning). Warnings for unlisted shops that *look* fake (the amber warning) come
> in milestone 2.

| Red warning | Reminder after "Continue anyway" |
|---|---|
| ![LookTwice's warning page for a listed scam site](docs/images/red-warning-details.png) | ![A small reminder in the corner of every page of that site](docs/images/reminder.png) |

| Toolbar popup | Settings |
|---|---|
| ![Popup showing the scam list's size and age](docs/images/popup.png) | ![Settings with sites you chose to open, and the list's status](docs/images/settings.png) |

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
  turn on **Allow in Incognito**.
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

## What the warning means

**Reported scam:** the site is on [HaGeZi's Fake list](https://github.com/hagezi/dns-blocklists),
a public list of fake shops and scam sites updated several times a day.
LookTwice stopped the page before it loaded. You can leave, or click
**Continue anyway** and confirm. LookTwice then remembers your choice and shows
a small reminder on every page of that site. You can undo it in LookTwice's
settings with **Block again**.

**No known problems found** (in the popup): the site isn't on the list. That
alone doesn't prove a shop is honest. New fake shops appear every day and
often live only a few days, so they may not be listed yet.

## Privacy

LookTwice stores only the scam list, its download status, and the sites you
chose to open anyway. It sends nothing about your browsing anywhere. The full
policy is in [PRIVACY.md](PRIVACY.md).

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

`python3 tests/check_real_list.py` checks today's real list against LookTwice's
rules. It downloads the list once.

## How it works

- `extension/background.js` downloads the list once a day. It validates the list,
  then turns it into Chrome blocking rules. Chrome applies the rules itself, so
  checking a site costs no JavaScript and works even while LookTwice is idle.
- `extension/pages/blocked.html` is the red warning page.
- `extension/content/reminder.js` is the reminder. It runs only on sites you
  chose to continue on.
- Design and risks: [THREAT_MODEL.md](THREAT_MODEL.md) and [SECURITY.md](SECURITY.md).

## License

GPL-3.0, see [LICENSE](LICENSE). The scam list is HaGeZi's, also GPL-3.0; it
isn't stored in this repository but downloaded by the extension.
