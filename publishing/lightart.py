"""The drawing that stands for a story in the Light look: simple shapes, lit when the thing is there, hollow when it is missing.

Each drawing is written by hand for one story, from facts in that story. When a figure is drawn, lit and hollow must match the true
share, and the note says what one light stands for. A story without a drawing gets its headline and one pool of light, never an
invented picture. Rules: engine/BRAND.md. Used by the site (SVG), link previews and reel covers (Pillow, sharecard.draw_art).

A shape is (lit, parts); a part is ("rect", x, y, w, h), ("disc", cx, cy, r), ("dome", x, y, w, h) or ("poly", ((x, y), ...)).
"""
import random
from typing import NamedTuple

LAMP, NIGHT, OFF = "#FFE08A", "#07080B", "#6B7489"


class Art(NamedTuple):
    width: int
    height: int
    shapes: list
    note: str = ""
    tall: "Art | None" = None   # the same drawing in a squarer shape, for covers, link previews and phones
    wide: "Art | None" = None   # the same idea in a wider shape, for the head of a page on a computer
    never: bool = False   # the missing things were never there, so the page must not light them even for a moment


def lamps(total, off, across, note="", tall=0):
    """One lamp for each 1/total of a thing; the last `off` of them, at the lower right, are out."""
    down = -(-total // across)
    return Art(across * 50 - 10, down * 50 - 10,
               [(i < total - off, [("disc", i % across * 50 + 20, i // across * 50 + 20, 19)]) for i in range(total)],
               note, lamps(total, off, tall) if tall else None)


def people(total, off, across, note="", tall=0):
    spread = set(random.Random(3).sample(range(total), off))   # scattered, but the same every time
    shapes = []
    for i in range(total):
        x, y = i % across * 52, i // across * 62
        shapes.append((i not in spread, [("disc", x + 20, y + 11, 11), ("dome", x, y + 25, 40, 24)]))
    return Art(across * 52 - 12, -(-total // across) * 62 - 13, shapes, note, people(total, off, tall) if tall else None)


def _plots(across=4, gone=6):
    wide = None if across > 4 else _plots(8, 13)
    return Art(across * 102 - 8, 220, [(i != gone, [("rect", i % across * 102, i // across * 76, 94, 68)]) for i in range(across * 3)], wide=wide)


def _gate(bars=11):
    """Bars and rails are cut into pieces, so that the gate lights up from one side to the other."""
    shapes = [(True, [("rect", 12 + i * 37, 0, 18, 220), ("rect", i * 37 - (8 if i else 0), 28, 22 if i else 14, 13),
                      ("rect", i * 37 - (8 if i else 0), 178, 22 if i else 14, 13)]) for i in range(bars)]
    return Art(bars * 37 - 7, 220, shapes, wide=None if bars > 11 else _gate(27))


def _squares(lit, total, across, note, tall=0, wide=0):
    return Art(across * 50 - 6, -(-total // across) * 50 - 6, [(i < lit, [("rect", i % across * 50, i // across * 50, 44, 44)]) for i in range(total)],
               note, _squares(lit, total, tall, note) if tall else None, _squares(lit, total, wide, note) if wide else None)


def _papers():
    """21 front pages: a masthead, a picture and two lines each."""
    def page(x, y):
        return [("rect", x, y, 46, 9), ("rect", x, y + 14, 26, 24), ("rect", x + 31, y + 14, 15, 24), ("rect", x, y + 43, 46, 5), ("rect", x, y + 53, 46, 5)]
    return Art(7 * 62 - 16, 3 * 76 - 18, [(True, page(i % 7 * 62, i // 7 * 76)) for i in range(21)], "One front page for each of the 21 publishers.")


def _doors():
    return Art(400, 190, [(True, [("rect", i * 84, 0, 64, 12), ("rect", i * 84, 18, 64, 172)]) for i in range(5)],
               "One door for each of the five food licences that were suspended.")


def _hearing():
    chair = ((0, 0), (14, 0), (14, 42), (54, 42), (54, 86), (42, 86), (42, 55), (14, 55), (14, 86), (0, 86))
    chairs = [(False, [("poly", tuple((x + i * 69, y + 104) for x, y in chair))]) for i in range(6)]
    return Art(400, 190, [(True, [("rect", 0, 0, 400, 20), ("rect", 26, 20, 14, 54), ("rect", 360, 20, 14, 54)])] + chairs,
               "Six hollow chairs, for the six chief secretaries who did not come.", never=True)


def _lines():
    return Art(400, 212, [(i < 3, [("rect", 0, i * 32, w, 18)]) for i, w in enumerate((360, 400, 318, 380, 400, 276, 344))],
               "The lit lines stand for what SBI confirmed, the empty ones for what it did not. They are not a count.")


# run id -> drawing
ART = {
    601: lamps(100, 48, 20, tall=10, note="Each light is 1% of the 1,24,587 tonnes the computer showed. The 48 that are off were not in the mills when auditors counted."),
    599: _plots(),
    564: _gate(),
    417: _hearing(),
    398: people(30, 10, 10, tall=6, note="About a third of the names came off the draft roll, so 10 of these 30 people are unlit."),
    397: _lines(),
    561: lamps(52, 2, 13, tall=8, note="Each light is one of 52 water samples from private borewells in the ward. The 50 that are lit carried coliform bacteria.")._replace(never=True),
    420: people(21, 1, 7, note="The empty place is for Gurubari Khara, who died eight months before the register says she was there. The others are not a count.")._replace(never=True),
    411: _doors(),
    408: _squares(1, 26, 7, "The lit square is the ₹5,680 crore the bank paid. The 25 empty ones are the ₹1.44 lakh crore claimed from it, which is not on its books.", wide=13)._replace(never=True),
    383: _papers(),
    327: _squares(6, 100, 20, "Each square is 1% of the land. Five are set aside for an IT park and one went to the Higher Education Department. The rest sits idle.", tall=10)._replace(never=True),
}


def art_for(run_id):
    return ART.get(int(run_id or 0))


def _path(part):
    kind, v = part[0], part[1:]
    if kind == "rect":
        x, y, w, h = v
        return f"M{x} {y}h{w}v{h}h{-w}z"
    if kind == "disc":
        cx, cy, r = v
        return f"M{cx - r} {cy}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0z"
    if kind == "dome":
        x, y, w, h = v
        return f"M{x} {y + h}a{w / 2:g} {h} 0 0 1 {w} 0z"
    return "M" + "L".join(f"{x} {y}" for x, y in v[0]) + "z"


def _svg(art, kind, never=False):
    """`bed`: every light as an empty outline. `on`: the lights that stay. `was`: the missing ones, which the page may switch on
    for a moment before they go out. --x is where a light stands from left to right, --i the order in which the missing go out (0 to 1)."""
    lit = [parts for on, parts in art.shapes if on]
    off = [parts for on, parts in art.shapes if not on]
    d = lambda parts: "".join(map(_path, parts))
    def x(parts):
        p = parts[0]
        left = min(a for a, _ in p[1]) if p[0] == "poly" else p[1]
        return f"{left / art.width:.2f}".replace("0.", ".", 1) if left > 0 else "0"
    return (f'<svg class="art{kind}" viewBox="-3 -3 {art.width + 6} {art.height + 6}" style="--r:{(art.width + 6) / (art.height + 6):.3f}" aria-hidden="true" focusable="false">'
            + (f'<path class="bed" d="{"".join(map(d, lit))}"/>' if lit else "")
            + (f'<path class="off" d="{"".join(map(d, off))}"/>' if off else "")
            + '<g class="on">' + "".join(f'<path style="--x:{x(p)}" d="{d(p)}"/>' for p in lit) + "</g>"
            + "".join(f'<path class="was" style="--x:{x(p)};--i:{n / len(off):.2f}" d="{d(p)}"/>' for n, p in enumerate(() if never else off)) + "</svg>")


def svg(art, head=False):
    """Decoration for a page whose text already says it, so screen readers skip it. `head`: the large one at the top of a page, which
    may come in two shapes, one for a phone and one for a computer."""
    small, large = art.tall or art, art.wide or art
    if head and small is not large:
        return _svg(large, " large", art.never) + _svg(small, " small", art.never)
    return _svg(art, "", art.never)
