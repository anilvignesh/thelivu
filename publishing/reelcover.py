"""The cover Instagram shows for a reel, in the Light look: the name, the headline, and lights when it names a percentage. Pillow only, like sharecard.py.

Without it the grid shows whatever frame the video had at 2.5 seconds. The profile grid crops a 1080x1920 cover to its middle 3:4,
so everything sits between y=240 and y=1680.
"""
import io

from PIL import Image, ImageDraw

from publishing.lightart import NIGHT, art_for
from publishing.sharecard import MIST, TEXT, draw_art, draw_headline, draw_wordmark, face_for, fit_headline, pool
from publishing.slides import _font

W, H, PAD, TOP, BOTTOM = 1080, 1920, 76, 310, 1610


def render_cover(title, art=None, label=""):
    """JPEG bytes. `label` marks a piece that argues a view; it must be on the cover as it is on every frame."""
    img = Image.new("RGB", (W, H), NIGHT)
    d = ImageDraw.Draw(img)
    width = W - 2 * PAD
    setting = fit_headline(d, title, width, 560 if art else 860, 150 if art else 176, 60)
    top = BOTTOM - setting[2] * len(setting[3]) + round(setting[1] * .28)
    room = (TOP + 190, top - (150 if label else 80))
    if art and room[1] - room[0] >= 200:   # a very long headline leaves no space for the drawing
        art = art.tall or art
        k = min(width / art.width, (room[1] - room[0]) / art.height)
        draw_art(img, art, (PAD, room[0] + (room[1] - room[0] - art.height * k) / 2, W - PAD, room[1]))
    else:
        pool(img, (-420, top - 420, 1180, top + 400), .34)
    draw_wordmark(d, PAD, TOP, 122)
    if label:
        f = _font(TEXT, 40)
        x0, y0, x1, y1 = d.textbbox((PAD + 20, top - 96), label, font=f)
        d.rectangle([PAD, y0 - 14, x1 + 20, y1 + 14], outline=MIST, width=3)
        d.text((PAD + 20, top - 96), label, font=f, fill=MIST)
    draw_headline(d, (PAD, top), setting)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)
    return out.getvalue()


def cover_for_reel(reel_id):
    """Cover bytes for a reel made from a story, or None when it has no story, the story has no headline, or
    we cannot set the headline right (see face_for)."""
    from engine.desks.ek.carousel import slide_label
    from publishing.parser import extract_article
    from shared.db import get_belief, get_reel, get_run
    reel = get_reel(reel_id)
    run = get_run(reel["run_id"]) if reel and reel.get("run_id") else None
    title = extract_article(run["draft_text"])[0] if run and run.get("draft_text") else ""
    if not title or face_for(title) is None:   # without a cover Instagram shows a frame of the reel
        return None
    return render_cover(title, art_for(title), slide_label(get_belief(run["id"]), run["draft_text"]))
