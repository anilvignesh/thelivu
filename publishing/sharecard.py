"""The 1200x630 picture a shared link shows: ink ground, wordmark, the story's own headline. Pillow only, like slides.py."""
import io

from PIL import Image, ImageDraw

from publishing.slides import FONT_DIR, PALETTE, SERIF_BOLD, _draw_spaced, _fit_block, _font

W, H, PAD = 1200, 630, 72
ARCHIVO = FONT_DIR / "Archivo-Bold.ttf"
ML = FONT_DIR / "NotoSerifMalayalam-Bold.ttf"
SITE_LINE = "Every claim checked against its sources."


def _face(text):
    """Archivo, or Noto Serif when the headline holds a character our small Archivo cut lacks (it would print as a box)."""
    if any("\u0d00" <= c <= "\u0d7f" for c in text):
        return ML
    font = _font(ARCHIVO, 40)
    box = bytes(font.getmask("\uffff"))
    return SERIF_BOLD if any(not c.isspace() and bytes(font.getmask(c)) == box for c in set(text)) else ARCHIVO


def render_card(title, label=""):
    """PNG bytes."""
    bg, fg, gold = (PALETTE["dark"][k] for k in ("bg", "fg", "accent"))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _draw_spaced(d, (PAD, 60), "THELIVU", _font(ARCHIVO, 34), gold, spacing=10)
    if label:
        f = _font(ARCHIVO, 28)
        d.text((W - PAD - d.textlength(label, font=f), 65), label, font=f, fill=fg)
    d.line([(PAD, 124), (W - PAD, 124)], fill=gold, width=2)
    font, lines, step = _fit_block(d, title, _face(title), W - 2 * PAD, H - 124 - 2 * 48, 84, 34, line_gap=1.14)
    y = 124 + (H - 124 - step * len(lines)) // 2
    for line in lines:
        d.text((PAD, y), line, font=font, fill=fg)
        y += step
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
