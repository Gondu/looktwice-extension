# How often is LookTwice wrong?

Measured on 17 and 18 December 2026. A hidden Chrome with LookTwice opened 3,775
real websites and recorded every warning. Most groups ran before the last rule
changes. What was recorded was then scored again with the rules of version 1.0.0,
and again with those of 1.0.1, with the same result.

## Amber caution on honest sites

| Sites | Opened | Could be measured | Looked like a shop | Wrong cautions |
|---|---|---|---|---|
| Popular sites, picked at random from four parts of Chrome's top million | 2,200 | 1,413 | 200 | 0 |
| Small independent shops, first sample | 650 | 521 | 294 | **1** (0 after the fix) |
| Small independent shops, second sample, opened after the fix | 650 | 528 | 328 | 0 |
| Outlets, factory stores and discounters, chosen by hand | 180 | 79 | 54 | 0 |
| People's own pages on Booth, Gumroad, itch.io, Substack and Wikidot | 95 | 92 | 4 | 0 |

**The one mistake.** A real shop in Canada has a name made of two ordinary
words, and one of them is also a brand. LookTwice took it for a copy of that
brand. The same mistake was one point away for a second shop. The rule is
fixed: a brand whose name is an everyday word, a first name or a common surname
now counts only if the page uses exactly that name, or that name with words
like "outlet" or "store". Because a fix always works on the sites it was made
for, a second sample was opened only afterwards.

**Shared platforms.** Until version 1.0.0, pages on such platforms were never
flagged, because the platform itself is popular. Now they're checked like any
other site. Only 4 of the 92 looked like a shop, so this group says little about
shops there.

**What zero means.** No mistakes among 1,413 popular sites means the real rate
is probably no higher than about 0.2%. For the 328 shops of the second sample
that limit is about 1%. For outlets, 54 is a small number: the real rate could
still be up to about 5%.

**With the safety net removed.** Chrome's 10,000 most visited sites and the
official sites of about 3,000 brands are never flagged, so a good result there
proves little. Scored again without those exemptions, the popular sites still
get 0 cautions. The outlets get 1: a brand's own factory store, on its parent
company's address. That's the case the list of official sites is for.

**Addresses only.** 4,364 independent shops were also scored by name and address
as if their pages had no contact details at all. 8 of them could get a caution
then (13 before the fix), usually because they share or sell a brand's name.

## Red warning on honest sites

LookTwice's red warning is as good as HaGeZi's list. 998,978 popular addresses
were compared with the list of 17 December (9,626 sites):

| Chrome's ranking | Addresses | On the list |
|---|---|---|
| Top 10,000 | 9,998 | 0 |
| 10,000 to 100,000 | 89,947 | 5 |
| 100,000 to 1 million | 899,033 | 27 |

Being popular doesn't make a site honest: fake shops buy ads. Of the five in the
top 100,000, two have mostly angry reviews about goods that were nothing like
the photos, a third is called a fraud by some reviewers, and a fourth is a parcel
tracker that scam shops often use. The fifth couldn't be judged.

Further down, the list is sometimes wrong. Of the ten between 100,000 and
500,000, about six look like real businesses, going by web searches only. That
would be 6 wrong red warnings on 399,615 addresses. "Continue anyway" opens such
a site, and LookTwice remembers it. Most of the 17 below that weren't checked.

## What it still catches

| Copies of about 3,000 brands, simulated | Crude copy | Careful copy |
|---|---|---|
| `brandsale.shop` | 100% | 100% |
| `brand-outlet.com`, `brandonlinestore.com` | 100% | 81% |
| An address without the brand's name | 100% | **0%** |

A crude copy has big discounts on everything and no contact details. A careful
one has normal prices, working links, a phone number and a company name.

So a careful fake on an unrelated address gets no amber caution. Only the scam
list can stop it. Most listed scam sites also don't use a brand's name in their
address: 60 of the 9,626 would get an amber caution for their name alone. The two
warnings cover different fakes.

## What this doesn't show

- **Sites that refuse automated browsers.** The test browser says openly that it
  is one. 787 popular sites refused it, didn't answer, were empty, or don't
  allow robots. They weren't measured, and large shops are over-represented
  among them.
- **Other pages.** Up to three pages were opened per site (two for popular
  sites), never a cart or checkout.
- **Other languages.** About three quarters of the shops are in English, the rest
  mostly in French, Dutch, Portuguese, German and Spanish.
- **Other days.** Sales seasons bring more discounts. This was measured a week
  before Christmas, which is one of them.
- **One frozen browser.** Once, the test Chrome stopped answering, stuck inside its
  own code. The sites open at that moment loaded normally when opened again, and
  3,000 local page loads with LookTwice didn't bring it back. The cause is unknown.
- Sites on public scam, adult, gambling or piracy lists were left out before
  anything was opened.

## Do it again

```bash
python3 tests/measure/sites.py             # builds the lists of sites
python3 tests/measure/visit.py popular     # also: shops, shops-check, outlets, platforms
python3 tests/measure/report.py            # the amber numbers
python3 tests/measure/red.py               # the red numbers
python3 tests/measure/addresses.py         # addresses and simulated copies
```

This opens thousands of real websites from your internet address and takes
an hour or two. It isn't part of the normal tests, which never visit a real site.

Sources: popular sites from the [Chrome UX Report](https://developer.chrome.com/docs/crux)
by Google, CC BY 4.0. Small shops © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
ODbL 1.0, from 14 cities in seven countries.
