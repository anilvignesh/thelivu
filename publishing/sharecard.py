"""The 1200x630 picture a shared link shows, and the drawing tools the reel covers share. Pillow only.

The Light look: Night ground, the name in Lamp, the headline in white, and the story's drawing (publishing/lightart.py) lit beside it.
A story without a drawing gets one pool of light behind its headline.
"""
import io

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from publishing.lightart import LAMP, NIGHT, OFF
from publishing.slides import FONT_DIR, SERIF_BOLD, _font

W, H, PAD = 1200, 630, 64
WHITE, MIST = "#FFFFFF", "#C5C9D3"
BOLD = FONT_DIR / "SchibstedGrotesk-ExtraBold.ttf"
TEXT = FONT_DIR / "SchibstedGrotesk-SemiBold.ttf"
WORDMARK = FONT_DIR / "Thelivu-ml.ttf"     # holds only the letters of the name
SITE_LINE = "Public records, explained, with the sources named."
TIGHT = -.035                              # letter spacing of headlines, in ems


def face_for(text):
    """The font for a headline: Schibsted Grotesk, or Noto Serif for letters our small cut lacks. None when neither can set it right:
    Malayalam and other Indian scripts need their letters reordered, which the live server's Pillow cannot do, and emoji have no
    glyph. The answer must not depend on the machine: a cover may be checked on one and served by another."""
    for path in (BOLD, SERIF_BOLD):
        font = _font(path, 40)
        box = bytes(font.getmask("\uffff"))
        if all(c.isspace() or bytes(font.getmask(c)) != box for c in set(text)):
            return path
    return None


def draw_wordmark(d, x, y, size, fill=LAMP):
    """തെളിവ്. The live server's Pillow cannot reorder Malayalam, so the letters are given in the order they are drawn, with that
    reordering turned off everywhere; otherwise the name comes out misspelled there and right on a laptop."""
    f = ImageFont.truetype(str(WORDMARK), size, layout_engine=ImageFont.Layout.BASIC)
    drawn = "\u0d46\u0d24\u0d33\u0d3f\u0d35\u0d4d"
    box = d.textbbox((0, 0), drawn, font=f)
    d.text((x - box[0], y - box[1]), drawn, font=f, fill=fill)


def _word_width(d, word, font, size):
    return d.textlength(word, font=font) + TIGHT * size * len(word)


def _draw_word(d, xy, word, font, size, fill):
    """One word with headline letter spacing, each letter placed by the width of what comes before it, so kerning is kept."""
    x, y = xy
    for i, c in enumerate(word):
        start = d.textlength(word[:i + 1], font=font) - d.textlength(c, font=font)
        d.text((x + start + TIGHT * size * i, y), c, font=font, fill=fill)


def _wrap(words, space, width):
    """Lines of (word, x offset) from (word, width) pairs."""
    lines, line, used = [], [], 0
    for word, w in words:
        if line and used + space + w > width:
            lines.append(line)
            line, used = [], 0
        start = used + space if line else 0
        line.append((word, start))
        used = start + w
    return lines + [line]


def fit_headline(d, title, width, height, largest, smallest):
    """(font, size, step, lines) for `title` at the largest size that fits."""
    face, best = face_for(title), None
    for size in range(largest, smallest - 1, -4):
        if best and size < best[0] * .8:
            break
        font, space, step = _font(face, size), size * .2, round(size * (1 if face == BOLD else 1.2))
        words = [(w, _word_width(d, w, font, size)) for w in title.split()]
        lines, long = _wrap(words, space, width), max(w for _, w in words)
        if (step * len(lines) > height or long > width) and size - 4 >= smallest:
            continue
        # same number of lines, set narrower, is often more even; a slightly smaller size with even lines beats one with a stray word
        widths = dict(words)
        for w in range(int(max(long, width * .5)), int(width) + 1, 12):
            rows = _wrap(words, space, w)
            if len(rows) == len(lines):
                ends = [r[-1][1] + widths[r[-1][0]] for r in rows]
                score = size * (1 - .8 * sum(1 - e / max(ends) for e in ends) / len(ends))
                if not best or score > best[1]:
                    best = (best[0] if best else size, score, (font, size, step, rows))
        best = best or (size, 0, (font, size, step, lines))
    return best[2]


def draw_headline(d, xy, setting, fill=WHITE):
    """Draw what fit_headline returned, its capitals starting at xy."""
    (x, y), (font, size, step, lines) = xy, setting
    top = d.textbbox((0, 0), "H", font=font)[1]
    for row in lines:
        for word, dx in row:
            _draw_word(d, (x + dx, y - top), word, font, size, fill)
        y += step


def pool(img, box, strength=.3):
    """A soft oval of lamplight inside box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = map(int, box)
    fall = ImageOps.invert(Image.radial_gradient("L")).point(lambda v: int(max(0, v - 75) ** 1.5 / 180 ** 1.5 * 255 * strength))
    img.paste(Image.new("RGB", (x1 - x0, y1 - y0), LAMP), (x0, y0), fall.resize((x1 - x0, y1 - y0), Image.BICUBIC))


def draw_art(img, art, box):
    """The drawing, as large as fits in box (x0, y0, x1, y1), from its top left: lit shapes glow, missing ones are hollow."""
    x0, y0, x1, y1 = box
    art = art.tall or art
    k, up = min((x1 - x0) / art.width, (y1 - y0) / art.height), 3   # drawn three times as large, then reduced, for smooth edges
    on, off, line = (Image.new("L", (img.width * up, img.height * up)) for _ in range(3))

    def put(d, part, grow=0, fill=255):
        kind, v = part[0], part[1:]
        at = lambda x, y: ((x0 + x * k) * up, (y0 + y * k) * up)
        g = grow * up
        if kind == "poly":
            pts = [at(*p) for p in v[0]]
            d.polygon(pts, fill=fill)
            if grow:
                d.line(pts + pts[:2], fill=fill, width=int(2 * g), joint="curve")
            return
        x, y, w, h = (v[0] - v[2], v[1] - v[2], 2 * v[2], 2 * v[2]) if kind == "disc" else v
        (a, b), (c, e) = at(x, y), at(x + w, y + h)
        if kind == "rect":
            d.rectangle((a - g, b - g, c + g, e + g), fill=fill)
        elif kind == "disc":
            d.ellipse((a - g, b - g, c + g, e + g), fill=fill)
        else:
            d.pieslice((a - g, b - g, c + g, 2 * e - b + g), 180, 360, fill=fill)
            if grow:
                d.rectangle((a - g, e, c + g, e + g), fill=fill)

    for lit, parts in art.shapes:
        for p in parts:
            if lit:
                put(ImageDraw.Draw(on), p)
            else:
                put(ImageDraw.Draw(line), p, 3.5 * img.width / 1080)
                put(ImageDraw.Draw(off), p)
    on, off, line = (m.resize(img.size, Image.LANCZOS) for m in (on, off, line))
    img.paste(LAMP, (0, 0), on.filter(ImageFilter.GaussianBlur(img.width / 45)).point(lambda v: int(v * .34)))
    img.paste(LAMP, (0, 0), on)
    img.paste(OFF, (0, 0), line)
    img.paste(NIGHT, (0, 0), off)


def render_card(title, label="", art=None):
    """PNG bytes. A headline we cannot set right gets the site's own card; the link's text still carries the headline."""
    if face_for(title) is None:
        title, label, art = SITE_LINE, "", None
    img = Image.new("RGB", (W, H), NIGHT)
    d = ImageDraw.Draw(img)
    width = 560 if art else W - 2 * PAD
    setting = fit_headline(d, title, width, 380, 84 if art else 124, 34)
    top = H - 62 - setting[2] * len(setting[3]) + round(setting[1] * .2)
    if art:
        art = art.tall or art
        k = min(440 / art.width, 400 / art.height)
        draw_art(img, art, (W - PAD - art.width * k, (H + 60 - art.height * k) / 2, W - PAD, H))
    else:
        pool(img, (-160, top - 190, 900, top + 210))
    draw_wordmark(d, PAD, 54, 78)
    if label:
        f = _font(TEXT, 30)
        d.text((W - PAD - d.textlength(label, font=f), 60), label, font=f, fill=MIST)
    draw_headline(d, (PAD, top), setting)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
