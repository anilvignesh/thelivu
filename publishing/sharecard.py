"""The 1200x630 picture a shared link shows: marigold, wordmark, the story's own headline. Pillow only, like slides.py."""
import io

from PIL import Image, ImageDraw, ImageFont

from publishing.slides import FONT_DIR, SERIF_BOLD, _font

W, H, PAD = 1200, 630, 64
GOLD, INK, WHITE = "#FFB612", "#14110B", "#FFFFFF"
ARCHIVO = FONT_DIR / "Archivo-Bold.ttf"
POSTER = FONT_DIR / "ArchivoPoster-Black.ttf"
WORDMARK = FONT_DIR / "Thelivu-ml.ttf"     # holds only the letters of the name
SITE_LINE = "Public records, explained, with the sources named."


def poster_font(size):
    return _font(POSTER, size)


def face_for(text):
    """The font for a headline: Archivo Poster, or Noto Serif for letters our small cut lacks. None when neither can set it right:
    Malayalam and other Indian scripts need their letters reordered, which the live server's Pillow cannot do, and emoji have no
    glyph. The answer must not depend on the machine: a cover may be checked on one and served by another."""
    for path in (POSTER, SERIF_BOLD):
        font = _font(path, 40)
        box = bytes(font.getmask("\uffff"))
        if all(c.isspace() or bytes(font.getmask(c)) != box for c in set(text)):
            return path
    return None


def draw_wordmark(d, x, y, size, fill):
    """തെളിവ്. The live server's Pillow cannot reorder Malayalam, so the letters are given in the order they are drawn, with that
    reordering turned off everywhere; otherwise the name comes out misspelled there and right on a laptop."""
    f = ImageFont.truetype(str(WORDMARK), size, layout_engine=ImageFont.Layout.BASIC)
    drawn = "\u0d46\u0d24\u0d33\u0d3f\u0d35\u0d4d"
    box = d.textbbox((0, 0), drawn, font=f)
    d.text((x - box[0], y - box[1]), drawn, font=f, fill=fill)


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


def draw_headline(d, title, box, fill, largest, smallest):
    """Set `title` in box (x, y, width, height) at the largest size that fits, from the top, words a little apart."""
    x, y, width, height = box
    face = face_for(title)
    for size in range(largest, smallest - 1, -4):
        font, space = _font(face, size), size * (.22 if face == POSTER else .25)
        step = round(size * (.94 if face == POSTER else 1.2))
        words = [(w, d.textlength(w, font=font)) for w in title.split()]
        lines = _wrap(words, space, width)
        if step * len(lines) <= height and max(w for _, w in words) <= width:
            break
    for narrower in range(int(width * .6), width, 20):   # even lines: the narrowest setting that adds no line
        if len(even := _wrap(words, space, narrower)) == len(lines):
            lines = even
            break
    top = d.textbbox((0, 0), "H", font=font)[1]
    for row in lines:
        for word, dx in row:
            d.text((x + dx, y - top), word, font=font, fill=fill)
        y += step
    return y


def render_card(title, label=""):
    """PNG bytes. A headline we cannot set right gets the site's own card; the link's text still carries the headline."""
    if face_for(title) is None:
        title, label = SITE_LINE, ""
    img = Image.new("RGB", (W, H), GOLD)
    d = ImageDraw.Draw(img)
    d.rectangle([(0, 0), (W, 112)], fill=INK)
    draw_wordmark(d, PAD, 32, 56, GOLD)
    if label:
        f = _font(ARCHIVO, 30)
        d.text((W - PAD - d.textlength(label, font=f), 38), label, font=f, fill=WHITE)
    draw_headline(d, title, (PAD, 166, W - 2 * PAD, H - 166 - 44), INK, 190, 40)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
