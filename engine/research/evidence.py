"""The evidence store: what was read, which quotes are real, which sources are independent.

No model runs here. A model can misremember a page, tidy up a quotation or count one wire
story as four sources. This module holds the exact text that was read and checks against it.
"""
import difflib
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

MIN_QUOTE = 20            # characters after normalising; shorter matches prove nothing
_ELISION = re.compile(r"\s*(?:\[\s*)?(?:\.{3,}|…)(?:\s*\])?\s*")
_PUNCT = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"', "`": "'",
    "–": "-", "—": "-", "‑": "-", "−": "-", "\u00ad": None, "\u200b": None, "\ufeff": None})


def normalise(text):
    """Same words, same order; typography, case and spacing ignored."""
    text = unicodedata.normalize("NFKC", (text or "").translate(_PUNCT))
    return re.sub(r"\s+", " ", text.translate(_PUNCT)).strip().casefold()


# ── figures ──────────────────────────────────────────────────────────────────

_WORDS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUMBER = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")
# "2000" beside one of these is an amount or a count, not a year.
_MONEY = re.compile(r"(?:[₹$€£]|\bRs\.?|\bINR|\bUSD)\s*$", re.I)
_UNIT = re.compile(r"\s*-?\s*(?:%|(?:per ?cent|crores?|cr|lakhs?|thousand|million|billion|rupees|dollars|tonnes?|tons?|"
                   r"quintals?|kgs?|kms?|kilomet\w+|met(?:re|er)s?|litres?|acres?|hectares?|cents|mw|people|persons|"
                   r"famil\w+|farmers|workers|students|children|women|men|houses|homes|villages|cases|deaths|patients|"
                   r"votes|voters|employees|trees|schools|posts|units)\b|കോടി|ലക്ഷം|രൂപ|करोड़|कोटी|लाख|रुपये)", re.I)


def figures(text, years=False):
    """Numbers worth checking. Single digits and plain years are too common to mean much."""
    out = set()
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c          # ४७ is 47
                   for c in unicodedata.normalize("NFKC", text or ""))
    for m in _NUMBER.finditer(text):
        raw = m.group()
        n = raw.replace(",", "")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        year = (re.fullmatch(r"(?:19|20)\d\d", raw) and not _MONEY.search(text[:m.start()][-8:])
                and not _UNIT.match(text, m.end()))
        if len(n) > 1 and (years or not year):
            out.add(n)
    return out


def missing_figures(statement, quotes):
    """Figures the statement gives that none of its quotes contain."""
    have = set()
    for q in quotes:
        have |= figures(q, years=True)
        have |= {_WORDS[w] for w in re.findall(r"[a-z]+", q.lower()) if w in _WORDS}
    return sorted(figures(statement) - have)


# ── who stands behind a page ─────────────────────────────────────────────────

# Outlets that share an owner count once (charter 4.1). Ownership changes: re-check yearly.
# Written 2027-01-02 from general knowledge, so correct it here when a story shows otherwise.
OWNERS = {
    "times group": "indiatimes.com timesofindia.com economictimes.com timesnownews.com navbharattimes.com "
                   "vijaykarnataka.com maharashtratimes.com",
    "network18": "news18.com moneycontrol.com firstpost.com cnbctv18.com",
    "india today group": "indiatoday.in businesstoday.in aajtak.in",
    "ht media": "hindustantimes.com livemint.com livehindustan.com",
    "the hindu group": "thehindu.com thehindubusinessline.com frontline.in",
    "indian express group": "indianexpress.com financialexpress.com loksatta.com jansatta.com",
    "adani media": "ndtv.com ndtvprofit.com bqprime.com ianslive.in",
    "zee": "zeenews.india.com dnaindia.com wionews.com zeebiz.com",
    "malayala manorama": "manoramaonline.com onmanorama.com theweek.in manoramanews.com",
    "printers mysore": "deccanherald.com prajavani.net",
    "jagran": "jagran.com thejagran.com naidunia.com mid-day.com inextlive.com",
    "db corp": "bhaskar.com divyabhaskar.co.in bhaskarenglish.in",
    "abp": "abplive.com telegraphindia.com anandabazar.com",
}
_OWNER_OF = {d: owner for owner, ds in OWNERS.items() for d in ds.split()}

# Only these may be graded tier 1. A news site hosting a court order is graded tier 2, which
# is the strict way to be wrong: the claim then needs a second source instead of passing alone.
PRIMARY = ("gov.in nic.in gov.uk gov europa.eu rbi.org.in sebi.gov.in sansad.in cag.gov.in eci.gov.in "
           "nseindia.com bseindia.com un.org who.int worldbank.org imf.org").split()
# Outlets with editors and a corrections record, and the agencies. Anything not listed here or above
# is graded 3 at best: it can be quoted, but it is not one of the two credible sources a claim needs.
ESTABLISHED = set(_OWNER_OF) | set("""
    newindianexpress.com scroll.in thewire.in thenewsminute.com newslaundry.com theprint.in thequint.com
    livelaw.in barandbench.com indiaspend.com downtoearth.org.in mongabay.com article-14.com caravanmagazine.in
    reporters-collective.in factly.in altnews.in boomlive.in newschecker.in newsmeter.in medianama.com the-ken.com
    business-standard.com outlookindia.com tribuneindia.com thestatesman.com assamtribune.com thefederal.com
    sentinelassam.com eastmojo.com freepressjournal.in deccanchronicle.com telanganatoday.com thehansindia.com
    siasat.com dtnext.in lokmat.com esakal.com pudhari.news sakshi.com eenadu.net dinamalar.com dinamani.com
    hindutamil.in mathrubhumi.com madhyamam.com madhyamamonline.com keralakaumudi.com deepika.com mediaoneonline.com
    asianetnews.com reporterlive.com amarujala.com prabhatkhabar.com patrika.com punjabkesari.in ptinews.com
    aninews.in uniindia.com prsindia.org adrindia.org myneta.info epw.in supremecourtobserver.in
    reuters.com apnews.com afp.com bbc.com bbc.co.uk theguardian.com nytimes.com washingtonpost.com ft.com
    bloomberg.com economist.com wsj.com aljazeera.com dw.com cnn.com npr.org time.com thediplomat.com nature.com
    science.org thelancet.com bmj.com propublica.org icij.org occrp.org bellingcat.com hrw.org amnesty.org
""".split())
SOCIAL = ("x.com twitter.com facebook.com instagram.com youtube.com reddit.com t.me telegram.me "
          "quora.com threads.net medium.com substack.com blogspot.com wordpress.com").split()
_TWO_PART = {"co", "com", "org", "net", "gov", "nic", "ac", "edu", "res"}


def host(url):
    h = (urlsplit(url or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _under(h, domains):
    return any(h == d or h.endswith("." + d) for d in domains)


def publisher(url):
    """The owner group if known, else the registrable domain."""
    h = host(url)
    parts = h.split(".")
    for i in range(len(parts) - 1):
        owner = _OWNER_OF.get(".".join(parts[i:]))
        if owner:
            return owner
    if _under(h, ("gov.in", "nic.in")):       # each department is its own publisher
        return h
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in _TWO_PART else 2
    return ".".join(parts[-keep:])


def cap_tier(url, claimed):
    """The tier the model gave, corrected where the address settles it."""
    h = host(url)
    tier = claimed if claimed in (1, 2, 3, 4) else 4
    if _under(h, SOCIAL):
        return 4
    if _under(h, PRIMARY):
        return tier
    return max(tier, 2 if _under(h, ESTABLISHED) else 3)


_WIRES = {
    "PTI": r"\bPTI\b|Press Trust of India", "ANI": r"\bANI\b|Asian News International",
    "IANS": r"\bIANS\b", "UNI": r"\bUNI\b", "Reuters": r"\bReuters\b", "AFP": r"\bAFP\b",
    "AP": r"AP(?=\)\s*(?:[-–—:]|\n|$))|Associated Press", "PIB": r"\bPIB\b|Press Information Bureau",
}


def _article(text):
    """(the article with the lines just around it, its long lines only). A fetched page also holds menus,
    lists and footers, which are short lines. Text with no line breaks is returned as it is."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    runs = []
    for i, ln in enumerate(lines):
        if len(ln) >= 60:
            if runs and i - runs[-1][-1] <= 8:
                runs[-1].append(i)
            else:
                runs.append([i])
    if not runs:
        return text or "", text or ""
    best = max(runs, key=lambda r: sum(len(lines[i]) for i in r))
    return "\n".join(lines[max(0, best[0] - 10):best[-1] + 7]), "\n".join(lines[i] for i in best)


def wire(text):
    """The agency a story was taken from, judged by its byline or credit line.

    Only the edges are read, and only credits count: 'the minister told news agency PTI' in a
    paper's own report does not make the report a wire story.
    """
    t = _article(text)[0].strip()
    edges = t[:1200] + "\n" + (t[-600:] if len(t) > 1800 else t[1200:])
    for name, rx in _WIRES.items():
        credit = (rf"(?:^|\n)\W*(?i:(?:by|with|source|credit|agency|published by)\b\s*:?\s*)?(?:{rx})\W*(?:\n|$)|"
                  rf"(?<!India )(?<!International )(?<!Service )(?<!Bureau )(?<!agency )\((?:{rx})\)|"
                  rf"(?<![Pp]hoto )(?<![Ii]mage )(?i:source|credit|agency)\s*:\s*(?:{rx})|(?i:inputs? from)\s+(?i:(?:news )?agency\s+)?(?:{rx})|"
                  rf"(?i:with)\s+(?:{rx})\s+(?i:inputs?)")
        if re.search(credit, edges):
            return name
    return None


def _shingles(text, n=8):
    w = re.findall(r"\w+", normalise(text))
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def same_copy(a, b):
    """True when most of the shorter text also appears in the longer one."""
    sa, sb = _shingles(_article(a)[1]), _shingles(_article(b)[1])
    if min(len(sa), len(sb)) < 20:                          # too little prose: compare everything
        sa, sb = _shingles(a), _shingles(b)
    if min(len(sa), len(sb)) < 20:
        return False
    return len(sa & sb) / min(len(sa), len(sb)) >= 0.5


# ── the store ────────────────────────────────────────────────────────────────

def _inside(text, i):
    """Does position i fall within a word or a number?"""
    if not 0 < i < len(text):
        return False
    a, b = text[i - 1], text[i]
    if a.isdigit() and b.isdigit():
        return True
    if b in ".," and a.isdigit() or a in ".," and b.isdigit():
        return bool(re.match(r"\d[.,]\d", text[i - 1:i + 2]) or i > 1 and re.match(r"\d[.,]\d", text[i - 2:i + 1]))
    return _letter(a) and _letter(b)


def _letter(ch):
    return ch.isalpha() or unicodedata.category(ch).startswith("M")      # vowel signs in Indian scripts


def _find(text, piece, at=0):
    """Where the piece stands as whole words and whole numbers, or -1."""
    while (at := text.find(piece, at)) >= 0:
        if not _inside(text, at) and not _inside(text, at + len(piece)):
            return at
        at += 1
    return -1


@dataclass
class Page:
    url: str
    text: str
    title: str = ""
    date: str = ""
    via: str = "direct"       # direct | claude-fetch | search-extract
    fetched_at: str = ""
    truncated: bool = False
    norm: str = field(default="", repr=False)

    def __post_init__(self):
        self.norm = normalise(self.text)
        self.sha256 = hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    def has(self, quote):
        """Is this quote on the page, word for word? '...' may join pieces that are in order."""
        pieces = [p for p in (normalise(x) for x in _ELISION.split(quote or "")) if p]
        if not pieces or sum(map(len, pieces)) < MIN_QUOTE or min(map(len, pieces)) < 8:
            return False
        at = 0
        for p in pieces:
            at = _find(self.norm, p, at)
            if at < 0:
                return False
            at += len(p)
        return True

    def around(self, quote, width=500):
        """The passage as it stands on the page, so a checker sees what surrounds the quote."""
        first = next((p for p in (normalise(x) for x in _ELISION.split(quote or "")) if p), "")
        at = _find(self.norm, first) if first else -1
        if at < 0:
            return ""
        return self.norm[max(0, at - width):at + len(normalise(quote)) + width]


class Store:
    """Pages by address. One address can hold the page itself and a search extract of it."""

    def __init__(self):
        self.pages = {}

    @staticmethod
    def key(url):
        u = urlsplit((url or "").strip())
        h = (u.hostname or "").lower()
        h = h[4:] if h.startswith("www.") else h
        q = "&".join(p for p in u.query.split("&") if p and not p.lower().startswith(("utm_", "fbclid", "gclid")))
        return h + (u.path.rstrip("/") or "") + (f"?{q}" if q else "")

    def add(self, page, *aliases):
        for url in (page.url, *aliases):
            held = self.pages.setdefault(self.key(url), [])
            if not any(p.sha256 == page.sha256 for p in held):
                held.append(page)
        return page

    def get(self, url):
        """Every version held for an address, the page itself first."""
        return sorted(self.pages.get(self.key(url), []), key=lambda p: p.via == "search-extract")

    def full(self, url):
        return next((p for p in self.get(url) if p.via != "search-extract"), None)

    def holding(self, url, quote):
        return next((p for p in self.get(url) if p.has(quote)), None)

    def why_not(self, url, quote):
        """A correction a model can act on."""
        held = self.get(url)
        if not held:
            return f"{url} has not been read. Read it first, then quote it."
        if len(normalise(quote)) < MIN_QUOTE:
            return f"The quote is too short to prove anything. Give at least {MIN_QUOTE} characters."
        elsewhere = next((p.url for ps in self.pages.values() for p in ps if p.has(quote)), None)
        if elsewhere:
            return f"That text is not on {url}. It is on {elsewhere}."
        return (f"That text is not on {url} word for word. Nearest passage there: "
                f"\"{_nearest(held[0].norm, normalise(quote))}\"")

    def independent(self, urls):
        """Group addresses by who is really behind them. Returns a list of lists of pages."""
        groups = []
        for url in urls:
            held = self.get(url)
            if not held:
                continue
            page = held[0]
            # An owner, an agency or the same copy is enough to merge. Merging can join two
            # groups that were separate until now, so rebuild rather than append to the first.
            linked = [g for g in groups if any(_linked(page, other) for other in g)]
            groups = [g for g in groups if g not in linked] + [[page] + [p for g in linked for p in g]]
        return groups

    def dump(self):
        seen = {}
        for key, ps in self.pages.items():
            for p in ps:
                row = seen.setdefault((p.url, p.sha256), {
                    "url": p.url, "title": p.title, "date": p.date, "via": p.via, "sha256": p.sha256,
                    "fetched_at": p.fetched_at, "truncated": p.truncated, "text": p.text, "held_as": []})
                row["held_as"].append(key)                  # it may have been asked for by another address
        return list(seen.values())

    @classmethod
    def load(cls, rows):
        s = cls()
        for r in rows:
            page = s.add(Page(**{k: v for k, v in r.items() if k not in ("sha256", "held_as")}))
            for key in r.get("held_as", []):
                held = s.pages.setdefault(key, [])
                if not any(p.sha256 == page.sha256 for p in held):
                    held.append(page)
        return s


def _linked(a, b):
    if publisher(a.url) == publisher(b.url):
        return True
    wa, wb = wire(a.text), wire(b.text)
    return bool(wa and wa == wb) or same_copy(a.text, b.text)


def _nearest(haystack, needle, width=240):
    m = difflib.SequenceMatcher(None, haystack[:200_000], needle[:300], autojunk=False)
    at = m.find_longest_match().a
    return haystack[max(0, at - width // 3):at + width]
