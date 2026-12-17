"""Address checks, the Python twin of extension/lib/address.js.

tools/build_data.py uses these to pick which popular sites must never get
a brand warning. tests/unit/vectors.json holds cases that both versions
must agree on; the build fails if this file disagrees with them.
"""
import unicodedata

# Words that copycat shops add to a brand name. A brand plus only these
# words (or digits) is suspicious; a brand plus any other word is not.
BAIT_WORDS = frozenset('''
sale sales outlet outlets store stores shop shops shopping online official clearance closing
closeout closedown discount discounts deal deals cheap factory wholesale mall market us usa uk
au ca nz eu de fr black friday blackfriday cyber monday promo promos offer offers buy best new
the my get and hot mega big flash final liquidation bargain bargains off save savings special
event season seasonal summer winter spring fall holiday xmas christmas gift gifts global world
intl direct club vip
'''.split())

# Domain endings that scam shops favour because they are cheap. Supporting
# sign only. A brand alone on one of these endings (francescas.shop) also
# counts as a brand plus bait.
CHEAP_TLDS = frozenset('''
shop store sale online outlet deals discount shopping boutique top xyz site vip club icu buzz cfd
sbs bond click cyou lol live fun space website today best pw monster rest
'''.split())

# Digits and letters that copycats swap in for letters.
_DIGIT_SWAPS = {'0': 'o', '1': 'l', '3': 'e', '4': 'a', '5': 's', '7': 't', '8': 'b'}
_PAIR_SWAPS = (('rn', 'm'), ('vv', 'w'), ('cl', 'd'))
# Non-Latin letters that look like Latin ones (Cyrillic and Greek).
CONFUSABLES = {
    'а': 'a', 'в': 'b', 'е': 'e', 'ё': 'e', 'к': 'k', 'м': 'm', 'н': 'h', 'о': 'o', 'р': 'p',
    'с': 'c', 'т': 't', 'у': 'y', 'х': 'x', 'ѕ': 's', 'і': 'i', 'ї': 'i', 'ј': 'j', 'ԁ': 'd',
    'ɡ': 'g', 'ո': 'n', 'ս': 'u', 'α': 'a', 'β': 'b', 'ε': 'e', 'ι': 'i', 'κ': 'k', 'ν': 'v',
    'ο': 'o', 'ρ': 'p', 'τ': 't', 'υ': 'u', 'χ': 'x', 'ı': 'i', 'ł': 'l', 'ø': 'o', 'đ': 'd',
}


def fold(text):
    """Lowercase ASCII letters and digits only: accents and look-alike letters folded."""
    out = []
    for ch in unicodedata.normalize('NFKD', text.lower()):
        ch = CONFUSABLES.get(ch, ch)
        if 'a' <= ch <= 'z' or '0' <= ch <= '9':
            out.append(ch)
    return ''.join(out)


def skeleton(label):
    s = ''.join(_DIGIT_SWAPS.get(c, c) for c in label)
    for a, b in _PAIR_SWAPS:
        s = s.replace(a, b)
    return s


def unicode_label(label):
    """Decodes a punycode label (xn--...); other labels are returned as they are."""
    if label.startswith('xn--'):
        try:
            return label[4:].encode('ascii').decode('punycode')
        except (UnicodeError, ValueError):
            return label
    return label


def segment(label, tokens):
    """Brand tokens found if `label` splits fully into brand tokens plus bait words
    or digit runs, with at least one bait word; else None. Longest brand first."""
    n = len(label)
    # best[i] = (brands, baits) for label[i:], or None
    best = [None] * (n + 1)
    best[n] = ((), 0)
    max_len = 40
    for i in range(n - 1, -1, -1):
        found = None
        if label[i].isdigit():
            j = i
            while j < n and label[j].isdigit():
                j += 1
            if best[j] is not None:
                found = best[j]
        for j in range(min(n, i + max_len), i, -1):
            rest = best[j]
            if rest is None:
                continue
            piece = label[i:j]
            if piece in tokens:
                cand = ((piece,) + rest[0], rest[1])
            elif piece in BAIT_WORDS:
                cand = (rest[0], rest[1] + 1)
            else:
                continue
            if found is None or _better(cand, found):
                found = cand
        best[i] = found
    res = best[0]
    if res is None or not res[0]:
        return None
    return res


def _better(a, b):
    # Prefer more brand coverage, then more bait words.
    la = sum(len(t) for t in a[0])
    lb = sum(len(t) for t in b[0])
    if la != lb:
        return la > lb
    return a[1] > b[1]


def brand_in_address(labels, tld, tokens):
    """Brand tokens named in the address together with only bait words.

    `labels` are the labels left of the public suffix, registrable label
    last; `tld` is the last label of the public suffix.
    """
    if not labels:
        return []
    found = []
    for i, raw in enumerate(labels):
        if i < len(labels) - 1 and raw == 'www':
            continue
        label = fold(unicode_label(raw))
        res = segment(label, tokens)
        if res is None:
            continue
        brands, baits = res
        registrable = i == len(labels) - 1
        if baits == 0 and not (registrable and tld in CHEAP_TLDS):
            continue
        for b in brands:
            if b not in found:
                found.append(b)
    return found


def _dl1(a, b):
    """True if a and b differ by exactly one edit or one swap of neighbours."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if la > lb:
        a, b = b, a
    for i in range(len(b)):
        if b[:i] + b[i + 1:] == a:
            return True
    return False


def lookalike(label, official_labels):
    """Official labels that `label` imitates by one typo or swapped characters."""
    if not label:
        return []
    raw = unicode_label(label)
    folded = fold(raw)
    hits = []
    for off in official_labels:
        if folded == off and raw != off:
            hits.append(off)  # accents or non-Latin letters
        elif folded != off and skeleton(folded) == skeleton(off):
            hits.append(off)
        elif len(off) >= 6 and _dl1(folded, off):
            hits.append(off)
    return hits


def deletion_keys(word):
    return {word[:i] + word[i + 1:] for i in range(len(word))}
