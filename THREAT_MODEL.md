# Threat model

Version 0.1.0 (milestone 1: the red warning). Updated with each milestone.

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
| Load before the warning | Chrome's blocking rules redirect the page before any request is sent. Rules are stored by Chrome and survive restarts. Tabs that were already open are checked when Chrome starts and when the first list arrives | Chrome may open a connection early while you type an address (preloading). No page is loaded. Turning off "Preload pages" in Chrome stops it |
| Dodge the list with subdomains, capitals, a trailing dot, https, links, new tabs, or frames | All tested: each is caught | — |
| Serve itself from its own offline cache, which Chrome's rules don't see | — | A site you visited *before* it was listed could still show its cached page. Milestone 2 adds a second check on shop pages |
| Open or embed LookTwice's pages, or fake its warning page | The warning page has a random address that changes every session. Other pages aren't web-accessible. The page refuses frames and needs a token (tested) | A site can draw its own fake "warning" in its own page. That can't change LookTwice's settings |
| Send messages to LookTwice | Web pages can't (`externally_connectable` is empty). Messages from LookTwice's own scripts are checked for sender and shape | — |
| Read LookTwice's storage (the sites you chose to open) | Locked to LookTwice's own pages (tested) | — |
| Inject HTML or script through its address or title | Text is set with `textContent` only; Trusted Types blocks HTML writing (tested) | — |
| Hide or cover the reminder on a site you chose to continue on | The reminder is drawn in a closed shadow root, on top of the page | A hostile page can still hide it with CSS. You already chose to continue, so this only removes a reminder. Milestone 2 adds tamper detection for the amber warning |
| Detect that LookTwice is installed | — | A page on a site you continued on can see the reminder's element. No other site can tell |
| Exploit a bug in Chrome's renderer | Chrome's sandbox; LookTwice's checks use only data that Chrome's browser process reports | A full Chrome exploit is out of scope |

### A poisoned or broken scam list

The list comes from HaGeZi's GitHub repository, or a mirror if GitHub is down.

| What could happen | What stops it | What's left |
|---|---|---|
| Code hidden in the list | The list is only ever read as domain names. Nothing in it runs or reaches a page as HTML | — |
| A huge or endless download | Stopped at 5 MB, counted after decompression (tested). Downloads give up after 30 seconds | — |
| A truncated, wrong or garbled file (an error page, another format) | Title, version, date and line-count checks; at most 1% bad lines; strict hostname check (tested) | — |
| An entry that blocks a whole platform (myshopify.com, github.io, co.uk) | A built-in never-block set drops such entries. Single shops on a platform can still be listed | The set is curated by hand; milestone 4 tests 1,000+ popular sites |
| A rollback to an old list | Only newer versions are installed (tested) | — |
| Mass removal or mass addition | A change of more than 40% in size is held until it's still there 48 hours later (tested) | A careful attacker with control of the list could add a few legitimate sites. They would get a red warning, which you can override with "Continue anyway" |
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

## Known limits (milestone 1)

- Only sites on the list are stopped. New fake shops are usually listed
  within days, so a brand-new copycat won't be caught yet. Milestone 2 adds
  the amber warning, which looks at the page itself.
- A tab restored at startup may show a listed site for a moment before the
  startup check sends it to the warning page.
- Restarting Chrome and updating the extension are covered by design, but the
  automated tests don't restart Chrome yet. Milestone 3 adds that.
