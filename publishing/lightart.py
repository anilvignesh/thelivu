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


def _figures(title):
    """(number, unit, where it ends) for each telling figure: money, a share, a lakh or crore, or a count with a comma in it.
    Anything doubtful is left out: no figure is better than a wrong one in giant type."""
    title = title or ""
    for m in _NUMBER.finditer(title):
        if _NOT_BEFORE.search(title[:m.start()]) or _NOT_AFTER.match(title[m.end():]):
            continue
        unit = re.sub(r"[-\s]+", " ", m["unit"]).strip()
        if m["rs"] or m["pct"] or unit or "," in m["n"]:
            yield ("₹" if m["rs"] else "") + m["n"] + (m["dec"] or "") + ("%" if m["pct"] else ""), unit, m.end()


def key_figure(title):
    """(number, unit) for the headline's first telling figure, or None."""
    return next((f[:2] for f in _figures(title)), None)


# After a percentage, these say it is the part that is not there, so those lights are off. Either way the note says which is which.
_ABSENT = re.compile(r"[^.;:?!]*?\b(?:empty|missing|vacant|unpaid|unspent|unused|unbuilt|untraced|gone|lost|without|no|not|never)\b", re.IGNORECASE)


def art_for(title):
    """The lights for a headline that names a whole percentage from 1 to 99, else None. The first one counts."""
    for number, _, end in _figures(title):
        if re.fullmatch(r"[1-9]\d?%", number):
            share, absent = int(number[:-1]), bool(_ABSENT.match(title[end:]))
            return lamps(100, share if absent else 100 - share, 20, tall=10,
                         note=f"{share} of the 100 lights {'is' if share == 1 else 'are'} {'off' if absent else 'on'}, for the {number} in the headline.")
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
