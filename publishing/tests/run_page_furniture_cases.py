"""What surrounds a story: its sources, its corrections contact, its share picture, its reel cover.

    python -m publishing.tests.run_page_furniture_cases

No outside network and no production database: a throwaway SQLite file and the real web server on a local port. The
contact lines are the ones found on live stories on 2027-01-02. The cover cases need ffmpeg.
"""
import io
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

os.environ.pop("DATABASE_URL", None)
os.environ.pop("DATABASE_PUBLIC_URL", None)
_TMP = tempfile.mkdtemp(prefix="furniture_")
os.environ["DB_PATH"] = os.path.join(_TMP, "scratch.db")
os.environ["SLIDE_SERVER_BASE_URL"] = "https://site.test"

from PIL import Image, ImageStat                                    # noqa: E402

from publishing import instagram                                    # noqa: E402
from publishing.articlepage import _blocks_to_html, _inline         # noqa: E402
from publishing.fileserver import start                             # noqa: E402
from publishing.parser import parse_blocks, prepare_for_publish     # noqa: E402
from shared import db                                               # noqa: E402

assert not db._is_postgres(), "refusing to run against a real database"
_fails = []


def check(name, cond, detail=""):
    if not cond:
        _fails.append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + ("" if cond else f"\n        {detail}"))


def t_contact():
    print("\nthe corrections contact is ours, whatever the draft says:")
    for said in ("— [contact]", "— contact us at [Thelivu's corrections line]", "— write to us at corrections@thelivu.in",
                 "— contact us at [corrections@thelivu.example]", "— contact us at the tip line", "— write to us", ""):
        out = prepare_for_publish(f"# T\n\nBody.\n\n*Sources: A. Drafted with AI assistance. Spotted an error? We correct openly {said}.*", "@desk")
        check(said or "(nothing)", out.endswith("Spotted an error? We correct openly — @desk.*"), out[-120:])
    out = prepare_for_publish("# T\n\nDrafted with AI assistance. Spotted an error? We correct openly — write to us. One more line.\n\nNext.", "@desk")
    check("the text after it is kept", out.endswith("@desk. One more line.\n\nNext."), out)
    out = prepare_for_publish("# T\n\nDrafted with AI assistance.\n\nBody cut off", "@desk")
    check("a draft that discloses only at the top still gets the contact",
          out.endswith("We correct openly — @desk.") and out.count("Drafted with AI") == 1, out)
    for before, after in (("— [contact] Sources: CAG; The Hindu. Drafted with AI assistance.", "@desk. Sources: CAG; The Hindu. Drafted"),
                          ("— [contact]! Sources: CAG.", "@desk. Sources: CAG."), ("— [contact] | Sources: CAG.", "@desk. | Sources: CAG."),
                          ("— [Thelivu's\ncorrections line].\n\nNext part.", "@desk.\n\nNext part."),
                          ("— [contact]\nUpdated on 3 January.", "@desk.\nUpdated on 3 January."),
                          ("— [contact]\n- one\n- two", "@desk.\n- one\n- two"), ("— [contact] **Sources:** CAG.", "@desk. **Sources:** CAG."),
                          ("— [contact] (Sources: CAG).", "@desk. (Sources: CAG).")):
        out = prepare_for_publish("# T\n\nDrafted with AI assistance. Spotted an error? We correct openly " + before, "@desk")
        check("kept after the contact: " + after[7:30].strip(), after in out, out)
    for lead in ("**Spotted an error?** We correct openly", "Spot an error? we correct openly", "Spotted an error? We correct\nopenly"):
        out = prepare_for_publish(f"# T\n\nDrafted with AI assistance. {lead} — bad@x.in.", "@desk")
        check("replaced: " + lead[:22], "bad@" not in out and out.count("@desk") == 1, out)
    once = prepare_for_publish("# T\n\nBody.\n\nSpotted an error? We correct openly — @someone. Drafted with AI assistance.", "instagram.com/desk.x")
    check("an address with dots in it survives a second pass",
          once.count("— instagram.com/desk.x. Drafted") == 1 and prepare_for_publish(once, "instagram.com/desk.x") == once, once)
    check("a draft with no footer gets the contact", "@desk." in prepare_for_publish("# T\n\nBody.", "@desk"))


def t_sources():
    print("\nsources can be opened:")
    url = "https://cag.gov.in/a_(1).pdf?x=1&y=2"
    check("a bare address is a link", _inline(f"CAG report, {url}.") ==
          'CAG report, <a href="https://cag.gov.in/a_(1).pdf?x=1&amp;y=2">cag.gov.in</a>.', _inline(f"CAG report, {url}."))
    check("an address in brackets keeps the bracket out", _inline("(see https://www.a.in/b)") == '(see <a href="https://www.a.in/b">a.in</a>)')
    check("a markdown link is linked once", _inline("[CAG](https://a.in/b)") == '<a href="https://a.in/b">CAG</a>')
    check("an address as link text is linked once", _inline("[https://a.in/b](https://a.in/b)").count("<a ") == 1)
    check("underscores stay in an address", 'href="https://x.in/a__b__c"' in _inline("**See** https://x.in/a__b__c") and "<strong>See" in _inline("**See** https://x.in/a__b__c"))
    check("a bold address is still bold", _inline("**https://x.in/a**") == '<strong><a href="https://x.in/a">x.in</a></strong>', _inline("**https://x.in/a**"))
    check("a bold address in underscores", _inline("__https://x.in/a__") == '<strong><a href="https://x.in/a">x.in</a></strong>', _inline("__https://x.in/a__"))
    check("two addresses joined by a comma are two links", _inline("https://a.in/b,https://c.in/d").count("<a ") == 2)
    check("markup is inert", "<script" not in _inline("https://a.in/<script>x"), _inline("https://a.in/<script>x"))
    page = _blocks_to_html(parse_blocks(
        "*Sources: The News Minute (arrest; remand) — https://tnm.in/a; *The Hindu*, 3 Oct. Drafted with AI assistance, x.*"))
    check("one entry each, split only outside brackets", page.count("<li>") == 2 and "(arrest; remand)" in page, page)
    check("no stray asterisks", "*" not in page, page)
    check("the standing line stays", '<p class="colophon">Drafted with AI assistance, x.</p>' in page, page)
    one = _blocks_to_html(parse_blocks("*Sources: CAG Report No. 5. Kerala High Court.*"))
    check("a single run of text is kept whole", "<p>CAG Report No. 5. Kerala High Court.</p>" in one, one)
    check("the footer's 'Sources above' is not a list", "class=\"sources\"" not in _blocks_to_html(parse_blocks("Sources above. Drafted.")))


def t_pages():
    print("\nshared links show a picture:")
    srv = start(Path(tempfile.mkdtemp()), 0)

    def get(path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}") as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
    rid = db.save_run("v", "test", "line", "PASS", draft_text="# A ₹168.23 crore gap — \"explained\"\n\nBody.", status="published")
    held = db.save_run("v", "test", "line", "PASS", draft_text="# Secret headline\n\nBody.", status="pending_human")
    db.set_run_slug(rid, f"{rid}-x")
    db.save_publication(rid, [1], "Confirmed")
    story, home = get(f"/a/{rid}-x")[1].decode(), get("/")[1].decode()
    check("a story names its own card", f'og:image" content="https://site.test/share/{rid}.png"' in story)
    check("the front page names the site card", 'og:image" content="https://site.test/share/site.png"' in home)
    for path in (f"/share/{rid}.png", "/share/site.png"):
        code, data = get(path)
        check(f"{path.replace(str(rid), 'N')} is a 1200x630 picture", code == 200 and Image.open(io.BytesIO(data)).size == (1200, 630), code)
    check("an unpublished story has no card", get(f"/share/{held}.png")[0] == 404)
    check("a story that does not exist has no card", get("/share/99999.png")[0] == 404)
    for path in ("/", "/bio", "/sources", "/corrections", "/privacy", "/terms", "/about", f"/a/{rid}-x"):
        check(f"{path.replace(str(rid), 'N')} has the icon", b'href="/static/icon.png"' in get(path)[1])
    check("the icon serves", get("/static/icon.png")[1][:4] == b"\x89PNG")
    srv.shutdown()


def t_bold_look():
    print("\nthe figure set giant is the headline's own:")
    from publishing.feedpage import key_figure
    for title, want in [("The computer said 1,24,587 tonnes. The mills held far less.", ("1,24,587", "tonnes")),
                        ("The ₹1.44-lakh-crore number nobody can find", ("₹1.44", "lakh crore")),
                        ("Over 2024–25, 48% of it was short", ("48%", "")), ("Only 9 per cent was paid", ("9%", "")),
                        ("In 2026, 14 mills came up short", None), ("Section 17A, explained", None), ("What $600 million bought", None),
                        ("On 10 November 2026, 22 people died", None), ("Report 5/2026 and WP-1,234", None), ("", None),
                        ("₹1,500-2,000 crore for a port", None), ("₹2 to 3 crore lost", None), ("State owes ₹500 cr", None),
                        ("Debt hits ₹3 lakh cr", None), ("₹1.5 trillion debt", None), ("₹500 കോടി എവിടെ", None), ("Classes 10,12 postponed", None),
                        ("Articles 14,19 and 21", None), ("On January 1,2026 the rule changed", None), ("10 to 15% of wards", None),
                        ("US $ 1.5 billion deal", None), ("₹20 bn loan", None), ("Rs 4,000 a month", None), ("₹500-odd crore missing", None), ("₹1.5 tn debt", None), ("Minus 4% growth", None), ("₹3 L crore debt", None),
                        ("The ₹2,033 crore seizure, a lakh crore later", ("₹2,033", "crore")), ("₹50,000 per day, unpaid", ("₹50,000", ""))]:
        check(f"{title[:44]!r}", key_figure(title) == want, str(key_figure(title)))
    import io
    from PIL import Image
    from publishing.reelcover import render_cover
    from publishing.sharecard import render_card
    print("\ndrawn covers and cards:")
    for title in ("Ok", "The ₹2,033 crore seizure", "Word " * 60, "Ünusual ŵords"):
        cover, card = Image.open(io.BytesIO(render_cover(title))), Image.open(io.BytesIO(render_card(title, "Confirmed")))
        check(f"{title[:20]!r} draws at the right size", cover.size == (1080, 1920) and card.size == (1200, 630))
    from publishing.lightart import art_for, svg
    for title, want in [("Five years on, 94% of it is empty", 6), ("94% went to one firm", None), ("52% of the money was spent, 48% is missing", 52), ("48% of the paddy was not there", 52), ("70% of posts filled, the rest vacant", None), ("65% no longer in debt", None), ("Rice prices rise 30%", None), ("Not 90%: what they found", None), ("Kerala paid ₹2,489 crore for land. Five years on, 94% of it is empty.", 6), ("30% of it is not what was paid", None), ("Only 9 per cent was paid", 9), ("0.94% is paid", None), ("Moving at 0.27%", None), ("Up 148% in a year", None),
                        ("100% of it", None), ("0% of it", None), ("The ₹2,033 crore seizure", None), ("No number here", None), ("", None)]:
        art = art_for(title)
        check(f"{title!r} has {want or 'no'} lights on", (sum(on for on, _ in art.shapes) if art else None) == want)
        if art:
            check("and the same share in its other shape, on a cover and on a card", sum(on for on, _ in art.tall.shapes) == want and len(art.shapes) == 100
                  and svg(art, head=True).count("<svg") == 2 and len(render_cover(title, art)) and len(render_card(title, "Confirmed", art)))
    check("a very long headline drops the lights, not the cover", len(render_cover("word salad headline " * 25, art_for("9% is paid"))) > 0)
    from publishing import opening
    check("the opening's finding has 52 lights on and 48 off", [sum(on for on, _ in opening.FINDING_ART.shapes), len(opening.FINDING_ART.shapes)] == [52, 100])
    check("and links only to a story that is there", "/a/601" in opening.opening_html() and "/a/" not in opening.opening_html(False))

    from publishing.sharecard import SITE_LINE, face_for
    for title in ("തെളിവ് news", "കേരളം", "मुंबई", "Floods 🚨 again"):
        check(f"{title!r} gets the site's card, never a misspelled one", face_for(title) is None and render_card(title, "Confirmed") == render_card(SITE_LINE))
    check("every mark our headlines use can be set", face_for("₹2,033 — 48% “short”, it’s 2024–25… R&D? Yes!") is not None)
    from publishing.feedpage import _summary
    from publishing.parser import parse_article
    lead = "The auditors spent four months in the district and wrote down what every contractor had been paid, which was "
    for rest in ("Rs. 500 a day.", "checked by Dr. K. Nair.", "listed in No. 12 of the annex."):
        check(f"a summary is not cut at {rest[:22]!r}", _summary(parse_article(f"# T\n\n{lead}{rest} Then more.")) == lead + rest)


def t_wordmark():
    print("\nthe name is spelled right without a text shaper, as on the live server:")
    from PIL import ImageDraw, ImageFont, features
    from publishing.sharecard import WORDMARK, draw_wordmark
    if not features.check("raqm"):
        print("  SKIP  this machine has no shaper to compare with")
        return
    ours, shaped = Image.new("L", (700, 200)), Image.new("L", (700, 200))
    draw_wordmark(ImageDraw.Draw(ours), 20, 20, 120, 255)
    d, f = ImageDraw.Draw(shaped), ImageFont.truetype(str(WORDMARK), 120, layout_engine=ImageFont.Layout.RAQM)
    box = d.textbbox((0, 0), "തെളിവ്", font=f)
    d.text((20 - box[0], 20 - box[1]), "തെളിവ്", font=f, fill=255)
    from PIL import ImageChops
    off = ImageStat.Stat(ImageChops.difference(ours, shaped)).sum[0] / ImageStat.Stat(shaped).sum[0]
    check("matches the shaped name", off < .15, off)


def _status(path):
    srv = start(Path(tempfile.mkdtemp()), 0)
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}").status
    except urllib.error.HTTPError as e:
        return e.code
    finally:
        srv.shutdown()


def t_cover_route():
    print("\na drawn cover is public only once its reel is being posted:")
    import io
    from PIL import Image
    from publishing import reelcover
    from shared import db
    run = db.save_run("v", "t", "l", "PASS", draft_text="# Wards without a doctor\n\nText.", status="pending")
    rid = db.save_reel(run, b"not a video", "c")
    got = {}
    for status in ("ready", "killed", "posting", "posted"):
        db.update_reel(rid, status=status)
        got[status] = _status(f"/reel/{rid}-cover.jpg")
    check("only posting and posted", got == {"ready": 404, "killed": 404, "posting": 200, "posted": 200}, str(got))
    plain, real = reelcover.cover_for_reel(rid), db.get_belief
    ml = db.save_run("v", "t", "l", "PASS", draft_text="# കേരളം\n\nText.", status="published")
    check("a Malayalam headline gets no drawn cover", reelcover.cover_for_reel(db.save_reel(ml, b"not a video", "c")) is None)
    db.get_belief = lambda _: {"label": "This piece argues a view."}
    try:
        argued = reelcover.cover_for_reel(rid)
    finally:
        db.get_belief = real
    check("a piece that argues a view says so on its cover", argued != plain and Image.open(io.BytesIO(argued)).size == (1080, 1920))


def t_cover():
    print("\na reel's cover:")
    sent = []
    instagram._require_config = lambda: None
    instagram._token = lambda: "t"
    instagram._graph_post = lambda path, data: sent.append(data) or {"id": "1"}
    instagram._wait_until_ready = lambda *a, **k: None
    instagram._publish_container = lambda *a, **k: "m"
    instagram._permalink = lambda m: "p"
    instagram.publish_reel("v.mp4", cover_url="https://site.test/reel/1.jpg")
    instagram.publish_reel("v.mp4")
    check("the stored cover is sent", sent[0].get("cover_url") == "https://site.test/reel/1.jpg" and "thumb_offset" not in sent[0])
    check("with none stored, a frame after the title", sent[1].get("thumb_offset", 0) >= 2000 and "cover_url" not in sent[1])

    # blank for 1.5 s, a title drawing in until 3 s, then a cut to a busier scene
    clip = os.path.join(_TMP, "c.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=0x17140D:s=270x480:r=10:d=3", "-f", "lavfi", "-i",
                    "testsrc2=s=270x480:r=10:d=3", "-filter_complex",
                    "[0]drawbox=x=30:y=300:w=60:h=40:c=white:t=fill:enable='gte(t,1.5)',drawbox=x=100:y=300:w=120:h=40:c=white:t=fill:enable='gte(t,2.4)'[a];"
                    "[a][1]concat=n=2,format=yuv420p", clip], check=True)
    img = Image.open(io.BytesIO(db.make_reel_poster(Path(clip).read_bytes()))).convert("L")
    w, h = img.size
    lit = lambda x0, x1: ImageStat.Stat(img.crop((int(w * x0), int(h * .64), int(w * x1), int(h * .69)))).mean[0]
    check("is full size for Instagram", (w, h) == (1080, 1920), (w, h))
    check("has the whole title, from the opening scene", lit(.13, .3) > 200 and lit(.4, .8) > 200 and lit(.01, .09) < 60,
          (lit(.13, .3), lit(.4, .8), lit(.01, .09)))
    check("no video, no cover", db.make_reel_poster(b"") is None and db.make_reel_poster(b"not a video") is None)


if __name__ == "__main__":
    db.init_db()
    t_contact()
    t_sources()
    t_pages()
    t_bold_look()
    t_wordmark()
    t_cover_route()
    t_cover()
    print(f"\n{len(_fails)} failed" if _fails else "\nall passed")
    sys.exit(1 if _fails else 0)
