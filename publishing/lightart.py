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
    tall: "Art | None" = None   # the same drawing in a squarer shape, for covers and link previews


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


def _plots():
    return Art(400, 220, [(i != 6, [("rect", i % 4 * 102, i // 4 * 76, 94, 68)]) for i in range(12)])


def _gate():
    bars = [("rect", 12 + i * 37, 0, 18, 220) for i in range(11)]
    return Art(400, 220, [(True, bars + [("rect", 0, 28, 400, 13), ("rect", 0, 178, 400, 13)])])


def _hearing():
    chair = ((0, 0), (14, 0), (14, 42), (54, 42), (54, 86), (42, 86), (42, 55), (14, 55), (14, 86), (0, 86))
    chairs = [(False, [("poly", tuple((x + i * 69, y + 104) for x, y in chair))]) for i in range(6)]
    return Art(400, 190, [(True, [("rect", 0, 0, 400, 20), ("rect", 26, 20, 14, 54), ("rect", 360, 20, 14, 54)])] + chairs,
               "Six hollow chairs, for the six chief secretaries who did not come.")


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


def svg(art):
    """Decoration for a page whose text already says it, so screen readers skip it. --i orders the lights that go out."""
    lit = "".join(_path(p) for on, parts in art.shapes if on for p in parts)   # one path, so it glows as one light
    out = [f'<path class="on" d="{lit}"/>'] if lit else []
    out += [f'<path class="off" style="--i:{n}" d="{"".join(map(_path, parts))}"/>'
            for n, parts in enumerate(parts for on, parts in art.shapes if not on)]
    return f'<svg class="art" viewBox="-3 -3 {art.width + 6} {art.height + 6}" aria-hidden="true" focusable="false">{"".join(out)}</svg>'
