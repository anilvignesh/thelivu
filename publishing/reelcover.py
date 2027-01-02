"""The cover Instagram shows for a reel: the story's own headline, drawn big. Pillow only, like sharecard.py.

Without it the grid shows whatever frame the video had at one second. The profile grid crops a 1080x1920 cover to its middle 3:4,
so everything sits between y=240 and y=1680.
"""
import io

from PIL import Image, ImageDraw

from publishing.feedpage import key_figure
from publishing.slides import _font
from publishing.sharecard import ARCHIVO, GOLD, INK, WHITE, draw_headline, draw_wordmark, face_for, poster_font

W, H, PAD, TOP, BOTTOM = 1080, 1920, 84, 320, 1600
GROUNDS = ((GOLD, INK, INK), (INK, WHITE, GOLD), (WHITE, INK, INK))   # ground, headline, figure


def render_cover(title, seed=0, label=""):
    """JPEG bytes. `label` marks a piece that argues a view; it must be on the cover as it is on every frame. `seed` (the reel id) turns the ground through the three colours so the profile grid reads as blocks."""
    ground, text, accent = GROUNDS[seed % 3]
    img = Image.new("RGB", (W, H), ground)
    d = ImageDraw.Draw(img)
    draw_wordmark(d, PAD, TOP, 92, accent)
    top = TOP + 190
    if label:
        f = _font(ARCHIVO, 44)
        x0, y0, x1, y1 = d.textbbox((PAD + 20, top), label, font=f)
        d.rectangle([PAD, y0 - 18, x1 + 20, y1 + 18], outline=accent, width=4)
        d.text((PAD + 20, top), label, font=f, fill=accent)
        top = y1 + 70
    found = key_figure(title)
    if found:
        number, unit = found
        size = 620
        while d.textlength(number, font=poster_font(size)) > W - 2 * PAD:
            size -= 4
        f = poster_font(size)
        box = d.textbbox((0, 0), number, font=f)
        d.text((PAD - box[0], top - box[1]), number, font=f, fill=accent)
        top += box[3] - box[1] + 36
        if unit:
            size = 150
            while d.textlength(unit, font=poster_font(size)) > W - 2 * PAD:
                size -= 4
            f = poster_font(size)
            box = d.textbbox((0, 0), unit, font=f)
            d.text((PAD - box[0], top - box[1]), unit, font=f, fill=accent)
            top += box[3] - box[1] + 36
        top += 34
    draw_headline(d, title, (PAD, top, W - 2 * PAD, BOTTOM - top), text, 170 if found else 250, 56)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def cover_for_reel(reel_id):
    """Cover bytes for a reel made from a story, or None when it has no story the story has no headline, or
    we cannot set the headline right (see face_for)."""
    from engine.desks.ek.carousel import slide_label
    from publishing.parser import extract_article
    from shared.db import get_belief, get_reel, get_run
    reel = get_reel(reel_id)
    run = get_run(reel["run_id"]) if reel and reel.get("run_id") else None
    title = extract_article(run["draft_text"])[0] if run and run.get("draft_text") else ""
    if not title or face_for(title) is None:   # without a cover Instagram shows a frame of the reel
        return None
    return render_cover(title, int(reel_id), slide_label(get_belief(run["id"]), run["draft_text"]))
