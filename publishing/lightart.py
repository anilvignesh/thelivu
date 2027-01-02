"""The one drawing a story can have: 100 lights, as many of them on as the percentage in its headline.

It is made from the headline's own number and needs no work per story. A headline with another telling figure gets that figure in large
type on the front page; one with no figure is just a headline. Nothing is ever drawn by hand for one story. Rules: engine/BRAND.md.
Used by the site (SVG), link previews and reel covers (Pillow, sharecard.draw_art).

A shape is (lit, parts); a part is ("disc", cx, cy, r).
"""
import re
from typing import NamedTuple

LAMP, NIGHT, OFF = "#FFE08A", "#07080B", "#6B7489"


class Art(NamedTuple):
    width: int
    height: int
    shapes: list
    note: str = ""
    tall: "Art | None" = None   # the same drawing in a squarer shape, for covers, link previews and phones


def lamps(total, off, across, note="", tall=0):
    """One lamp for each 1/total of a thing; the last `off` of them, at the lower right, are off."""
    down = -(-total // across)
    return Art(across * 50 - 10, down * 50 - 10,
               [(i < total - off, [("disc", i % across * 50 + 20, i // across * 50 + 20, 19)]) for i in range(total)],
               note, lamps(total, off, tall) if tall else None)


_NUMBER = re.compile(r"(?P<rs>₹\s?)?(?P<n>\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?P<dec>\.\d+)?(?P<pct>\s?%|\s+per\s?cent\b)?"
                     r"(?P<unit>(?:[-\s]+(?:lakh|crore|tonnes?|million|billion)\b)*)", re.IGNORECASE)
# What, standing before or after a number, means it is not the whole amount: a range or list, a unit we do not draw, another currency.
_NOT_BEFORE = re.compile(r"(?:[\w.,/–−$€£¥-]|[$€£¥−]\s*|\d\s*(?:%|lakh|crore)?\s*(?:[-–—/]|to|or|and)\s*|\b(?:Rs\.?|INR|USD|AED|EUR|GBP|dollars?|minus|sections?|articles?|rules?|clauses?|nos?\.?)\s*)$", re.IGNORECASE)
_NOT_AFTER = re.compile(r"[\w/–]|[,.]\d|\s*(?:[-–—/]|to|or|and)\s*₹?\s?\d|[-\s]+(?:crs?|lakhs|crores|lacs?|bn|mn|trillion|thousand|hundred|k|m|b|l|tn|trn|tln|arab|hazar)\b|[-\s(]+(?:\w+[-\s]+)?(?:lakh|crore|million|billion)\b|\s*[^\x00-\u024f\u2000-\u206f]", re.IGNORECASE)


def key_figure(title):
    """(number, unit) for the headline's telling figure, or None. Telling means money, a share, a lakh or crore, or a count with
    a comma in it. The first one wins. Anything doubtful gives None: no figure is better than a wrong one in giant type."""
    title = title or ""
    for m in _NUMBER.finditer(title):
        if _NOT_BEFORE.search(title[:m.start()]) or _NOT_AFTER.match(title[m.end():]):
            continue
        unit = re.sub(r"[-\s]+", " ", m["unit"]).strip()
        if m["rs"] or m["pct"] or unit or "," in m["n"]:
            return ("₹" if m["rs"] else "") + m["n"] + (m["dec"] or "") + ("%" if m["pct"] else ""), unit
    return None


# The only wording that gets lights: a whole part of a headline that says "N% of a thing is there" or "is not there", in words we know.
# A rise, a rate, a comparison or a word not listed here gets no lights, because lights that say the opposite are worse than none.
_THERE = "there|paid|spent|used|built|filled|finished|completed|delivered|working|found"
_SHARE = re.compile(rf"(?:only |just )?(?P<n>[1-9]\d?)(?P<pct>%| ?per ?cent)(?: of(?: (?!(?:is|are|was|were|not|no|never|without)\b)[\w'’-]+){{1,6}})?"
                    rf" (?:is|are|was|were) (?:still |now )?(?:(?P<on>{_THERE})|(?:not|never) (?:{_THERE})|empty|missing|vacant|unpaid|unspent|unused|unbuilt|gone|idle)",
                    re.IGNORECASE)


def art_for(title):
    """The lights for a headline that says what share of a thing is there, or is not; else None."""
    for part in re.split(r"[.,;:?!](?:\s+|$)|\s+[–—]\s+", title or ""):
        m = _SHARE.fullmatch(part.strip())
        if m:
            n, on = int(m["n"]), bool(m["on"])
            return lamps(100, 100 - n if on else n, 20, tall=10,
                         note=f"{n} of the 100 lights {'is' if n == 1 else 'are'} {'on' if on else 'off'}, for the {n}% in the headline.")
    return None


def _path(part):
    _, cx, cy, r = part
    return f"M{cx - r} {cy}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0z"


def _svg(art, kind):
    """`bed`: every light as an empty outline, seen only while they come on. --x is where a light stands from left to right."""
    d = lambda on: "".join(_path(p) for lit, parts in art.shapes for p in parts if lit == on)
    lit = [parts[0] for on, parts in art.shapes if on]
    return (f'<svg class="art{kind}" viewBox="-3 -3 {art.width + 6} {art.height + 6}" style="--r:{(art.width + 6) / (art.height + 6):.3f}" aria-hidden="true" focusable="false">'
            f'<path class="bed" d="{d(True)}"/><path class="off" d="{d(False)}"/><g class="on">'
            + "".join(f'<path style="--x:{p[1] / art.width:.2f}" d="{_path(p)}"/>' for p in lit) + "</g></svg>")


def svg(art, head=False):
    """Decoration for a page whose text already says it, so screen readers skip it. `head`: the large one at the top of a page, which
    comes in two shapes, one for a phone and one for a computer."""
    if head and art.tall:
        return _svg(art, " large") + _svg(art.tall, " small")
    return _svg(art, "")
