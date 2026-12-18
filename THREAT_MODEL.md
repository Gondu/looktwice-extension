# Threat model

For version 1.0.1. The proof for each rule is in [docs/EVIDENCE.md](docs/EVIDENCE.md).

## What we protect

1. **Your privacy:** which sites you visit must never leave your computer.
2. **The warning:** a listed scam site must not load without you seeing the
   warning.
3. **The extension itself:** nobody may change what LookTwice does, or use it
   against you.
4. **Legitimate sites:** a real shop must not be blocked by mistake.

## Who might attack, and what stops them

### A malicious website

Assume every page is hostile.

| What it might try | What stops it | What's left |
|---|---|---|
| Load before the warning | Chrome's blocking rules redirect the page before any request is sent. Rules are stored by Chrome and survive restarts. Tabs that were already open are checked when LookTwice starts and after every new list (tested) | Chrome may open a connection early while you type an address (preloading). No page is loaded. Turning off "Preload pages" in Chrome stops it |
| Dodge the list with subdomains, odd characters, a very long address, capitals, a trailing dot, https, links, new tabs, or frames | All tested: each is caught | — |
| Serve itself from its own offline cache, which Chrome's rules don't see | When a shop or payment page is checked, it's also checked against the scam list, and sent to the red warning (tested) | The page is visible for a moment first. A cached page that doesn't look like a shop isn't caught |
| Open or embed LookTwice's pages, or fake its warning page | The warning page has a random address that changes every session. Other pages aren't web-accessible. The page refuses frames and needs a token (tested) | A site can draw its own fake "warning" in its own page. That can't change LookTwice's settings |
| Send messages to LookTwice | Web pages and other extensions can't: `externally_connectable` names only LookTwice itself (tested). Messages from LookTwice's own scripts are checked for sender and shape | — |
| Find out which listed sites you chose to open | The storage is locked to LookTwice's own pages. A listed site you chose still doesn't load inside other sites' frames, so a page can't find out by trying (tested) | — |
| Inject HTML or script through its address or title | Text is set with `textContent` only; Trusted Types blocks HTML writing (tested) | — |
| Avoid the amber caution: prices as images, invented contact details, a neutral address, or a design made to score under 5 points | Signs of several kinds, so one trick isn't enough | LookTwice's rules are public, and a careful scammer can design around them. Amber catches the common, careless fakes. "No known problems found" never means "safe" |
| Hide, cover, fade or delete the caution | It's drawn in Chrome's top layer, in a closed shadow root, with styles the page can't override. Chrome reports whether it's really visible. It must also keep its size and be what a click would hit. After three failed attempts, LookTwice shows a full page instead (tested with pages that delete, cover, hide, fade, shrink or recolor it, or draw a picture over it) | A page can cover it for a few seconds before the full page appears |
| Press the caution's buttons, or stop you from pressing them | Only real clicks count. LookTwice listens before any page script runs. If a page switches off clicks or wipes LookTwice's listeners, the full page takes over (tested) | — |
| Feed LookTwice false information about the page | The address always comes from Chrome, never from the page. The page's summary is checked for exact shape and size. The worst result is a wrong caution on the attacker's own site | — |
| Break the check with page elements named after browser functions | Functions are taken from the browser's originals, not from the page (tested) | — |
| Slow your computer down with a huge page or endless page changes | Text is read up to 150,000 characters, every search pattern has a length limit, and after 20 quick re-checks there is at most one every 10 seconds (tested with text made to be slow and with endless page changes) | — |
| Use the caution to learn about you | The page can't read it. LookTwice answers only about the page that asks | — |
| Move you to another page before you can read the full caution | It counts as seen only after it was usable for 2 seconds, or when you close it. Until then the next shop page shows it again (tested) | A page that doesn't look like a shop shows only the small reminder |
| Hide the small reminder on a later page | Same card as the caution | There's no full-page fallback for the small reminder. At checkout the full caution comes back |
| Detect that LookTwice is installed | — | A flagged site can see that something was added to its page. Any site can also try to load an address from the public list in a frame and notice that it's blocked. That shows a blocker is at work, as with ad blockers, but not which one, and nothing about you |
| Exploit a bug in Chrome's renderer | Chrome's sandbox; LookTwice's checks use only data that Chrome's browser process reports | A full Chrome exploit is out of scope |

### A poisoned or broken scam list

The list comes from HaGeZi's GitHub repository, or a mirror if GitHub is down.

| What could happen | What stops it | What's left |
|---|---|---|
| Code hidden in the list | The list is only ever read as domain names. Nothing in it runs or reaches a page as HTML | — |
| A huge or endless download | Stopped at 5 MB, counted after decompression (tested). Each host gets 20 seconds (tested with hosts that hang before and during the download) | — |
| A truncated, wrong or garbled file (an error page, another format) | Title, version, date and line-count checks; at most 1% bad lines; strict hostname check (tested) | — |
| An entry that blocks a whole platform (myshopify.com, github.io, co.uk) | A built-in never-block set drops such entries. Single shops on a platform can still be listed | The set is curated by hand. None of Chrome's 10,000 most visited addresses was on the list when compared; further down a few honest sites were ([numbers](docs/FALSE_ALARMS.md)) |
| A rollback to an old list | Only newer versions are installed (tested) | — |
| A version far in the future, so that every real update looks old | A version or date more than 24 hours ahead is rejected (tested) | — |
| Mass removal or mass addition | If more than 20% of the entries are added or removed at once, the change is held until it's still there 48 hours later (tested). The real list changed by 0.4% in a day and 5.4% in a week | Someone who controls the list can stay under 20%, or keep a bigger change up for two days. They could then flag honest sites outside the never-block set, or remove scam sites. "Continue anyway" still opens a flagged site. The list isn't signed, so LookTwice can't tell HaGeZi from someone who took over the account |
| A rejected download, then a mirror tried as a fallback | Fallback happens only when a host is unreachable, never after a failed check (tested) | — |
| A mirror is compromised | Same checks apply. Mirrors are used only when GitHub is down | Each mirror is trusted to the same degree as GitHub |
| The list stops updating | LookTwice keeps the last good list, and opens one notice tab after 30 days without a new version or without contact | — |
| A list host tracks you | It sees your IP address once a day, like any download. No cookies, referrer or ID are sent (tested) | A host could hand out a unique version tag (ETag) to recognise the same browser on later days. LookTwice returns a tag only to the host that sent it, and drops tags whenever the list changes. The host already sees your IP address anyway |

### A stolen GitHub account

If someone took over this repository, they could change the code there.

- LookTwice never updates itself, so a change on GitHub does nothing until
  you pull and reinstall it.
- Read the changes before you update (`git log -p`), and keep 2-factor
  authentication on your GitHub account.
- The `main` branch is protected: changes only through pull requests, with no
  force-push and no deletion.

### A compromised dependency

LookTwice has none: no npm packages and no libraries. The tests use only
Python's standard library and Chrome. The CI workflow pins `actions/checkout`
to a commit hash.

### Someone trying to get a legitimate site flagged

They would have to get the site onto HaGeZi's list. HaGeZi reviews
submissions, and the never-block set protects the most-used sites. If it
happens, the warning names the list and gives you links to check the site
yourself. "Continue anyway" lets you open it.

### Malware on your computer

LookTwice can't defend against software already running as you. It could
change the installed files. Chrome doesn't verify the files of extensions you
load yourself; it only verifies Chrome Web Store installs. To reduce the risk:

- Chrome loads LookTwice from a separate folder, not from the code folder.
  That folder is locked against accidental changes (`chflags uchg` and
  read-only permissions).
- `sh scripts/install.sh verify` compares every installed file with the
  checksums recorded at install time.

Malware running as you can unlock the folder, so this is a tripwire, not a
wall.

### Other extensions

Other extensions can't message LookTwice or open its pages. An extension
with broad permissions can still change any page you see, including warning
pages drawn inside a site. That's true of Chrome in general.

### Someone who uses your computer after you

- The settings show the listed sites you chose to open and the shops you trust.
  **Block again** and **Warn again** remove them.
- Nothing from Incognito windows is saved. A test visits a flagged shop there,
  closes the window and searches all of LookTwice's files on disk.
- Chrome's own history isn't LookTwice's to control.

### Wrong cautions on honest shops

An unfair caution harms a real shop and teaches you to ignore warnings.

- One sign is never enough, and an address alone never causes a caution.
- Chrome's 10,000 most visited sites and the official sites of about 3,000
  brands are never flagged.
- Popularity isn't proof of honesty. A fake shop, francescasonlinesale.com,
  was in Chrome's top million sites, probably because of ads. So only the top 100,000 are exempt from the brand signs.
  Between there and the top million, a site whose address resembles a brand
  needs 8 points instead of 5.
- The brand, popularity and ending lists are a snapshot from December 2026.
  They change only when LookTwice is updated. A brand that moves to a new
  address could be flagged there until then.
- A brand whose name is an everyday word or a person's name counts only if the
  page uses exactly that name. Before that rule, a real shop was flagged.
- Measured on 2,633 real websites: [docs/FALSE_ALARMS.md](docs/FALSE_ALARMS.md).

### A dishonest registry answer

A registry's answer is read only for one date, for the domain that was asked
about. A future or impossible date is ignored. A young age supports other signs
but can't cause a caution by itself, and an old age never removes one.

## Known limits

- Fake login pages (a copy of your bank, PayPal or your email) get no amber
  caution. The brand list holds shop brands, and the check only looks at shops and
  payment pages. The scam list is mostly about fake shops. Chrome's Safe Browsing
  is the main protection there, so keep it on.
- A missing returns policy isn't one of the signs.
- The amber caution understands mostly English pages. Some signs work in other
  European languages, others don't.
- A careful fake (normal prices, a phone number, a company name) on an address
  without the brand's name gets no amber caution. Only the scam list stops it.
- Many large shops refuse automated browsers, so they couldn't be measured.
- Accessibility is checked by measurements in Chrome, not yet by a person with a
  screen reader.
- It looks at the page you're on. A shop that shows its contact details only
  on another page can get one or two extra points.
- Scam pages inside another site's frame aren't checked for amber. Listed
  sites in frames are blocked.
- A tab restored at startup may show a listed site for a moment before the
  startup check sends it to the warning page.
- After LookTwice is updated or switched on again, pages that are already open
  are checked against the scam list, but not for the amber caution until they
  load again.
- If stored data is lost, the sites you chose to continue on and the shops you
  trust are lost too. LookTwice then warns again, which is the safe side.
- Crashes are tested by killing Chrome. A power cut that damages Chrome's own
  files isn't tested.
- The domain-age lookup worked with 18 of 19 real registries tried on 17 December
  2026. Australia's doesn't publish the date. Another 9 endings tried, such as .de
  and .us, have no such service. LookTwice then says the registry gave no date.
