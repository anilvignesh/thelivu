"""Minimal public web server: rendered slide images + the bio page.

Runs inside the thelivu-agent process on a background thread, serving
articles/slides/*.png plus the "link in bio" page (/ and /bio — see
publishing/biopage.py) over plain HTTP. Exists so Instagram's Graph API
(which needs a fetchable image_url) can pull the rendered slide straight from
our own infrastructure — no third-party image host, no bot token embedded in
a URL handed to Meta. The bot service that handles the approve tap runs as a
separate Railway service with its own filesystem, so it needs a URL, not a
local path — see process_queued_carousels() in engine/agents/orchestrator.py.
"""
import http.server
import logging
import re
import threading
from pathlib import Path

log = logging.getLogger("fileserver")

# carousel_<carouselId>_<position>.(png|jpg) — the on-demand-renderable slides.
_SLIDE_RE = re.compile(r"^carousel_(\d+)_(\d+)\.(?:png|jpg)$")


def _make_handler(slides_dir):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.lstrip("/").split("?")[0]
            # The real homepage: a scroll feed of published stories with their
            # reel/carousel media. Rendered per request from the DB, same
            # no-cache reasoning as everything else self-hosted here.
            # Once 1.0 has launched, the stories from before it have a front page of their own at /beta.
            if name in ("", "beta", "beta/"):
                try:
                    from publishing.feedpage import render_feed
                    from shared.config import CHANNEL_PUBLIC_URL, CONTACT_HANDLE, INSTAGRAM_URL, LAUNCH_STORIES, SLIDE_SERVER_BASE_URL, YOUTUBE_URL, launch_cutoff
                    from shared.db import get_feed_items
                    from urllib.parse import parse_qs, urlsplit
                    try:
                        pg = max(1, min(int(parse_qs(urlsplit(self.path).query).get("page", ["1"])[0]), 500))
                    except ValueError:
                        pg = 1
                    size = 30
                    cutoff, era, extra = launch_cutoff(), None, {}
                    if name and not cutoff:
                        self.send_response(404)
                        self.end_headers()
                        return
                    if name:
                        from publishing.beta.feedpage import render_feed
                        era = "beta"
                    elif cutoff:
                        era, extra = "launch", {"beta_url": "/beta"}
                    rows = get_feed_items(size + 1, (pg - 1) * size, era, cutoff, LAUNCH_STORIES)  # one extra row says whether an older page exists
                    page = render_feed(rows[:size], CONTACT_HANDLE, CHANNEL_PUBLIC_URL, pg, len(rows) > size,
                                       socials=[(n, u) for n, u in (('Instagram', INSTAGRAM_URL), ('YouTube', YOUTUBE_URL)) if u],
                                       base_url=SLIDE_SERVER_BASE_URL, **extra).encode("utf-8")
                except Exception as e:
                    log.error("Feed page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(page)
                return
            # Static privacy policy page — the publicly-reachable URL Google
            # requires before reviewing the YouTube Data API youtube.upload
            # scope for "In production" status (docs/HANDOFF.md §4a). No DB
            # read needed; content is static, cacheable for a day.
            if name == "privacy":
                try:
                    from publishing.privacypage import render
                    page = render().encode("utf-8")
                except Exception as e:
                    log.error("Privacy page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(page)
                return
            # Public sources list: names and links only (see shared.db.get_public_sources).
            if name == "sources":
                try:
                    from publishing.sourcespage import render as render_sources
                    from shared.db import get_public_sources
                    page = render_sources(get_public_sources()).encode("utf-8")
                except Exception as e:
                    log.error("Sources page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "public, max-age=900")
                self.end_headers()
                self.wfile.write(page)
                return
            # The public corrections log (CHARTER.md §6). no-cache for the same
            # reason as the article pages: a correction must show immediately.
            if name == "corrections":
                try:
                    from publishing.correctionspage import render as render_corrections
                    from shared.config import CONTACT_HANDLE
                    from shared.db import get_public_corrections
                    page = render_corrections(get_public_corrections(), CONTACT_HANDLE).encode("utf-8")
                except Exception as e:
                    log.error("Corrections page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(page)
                return
            # Static Terms of Service page — same pattern as /privacy above.
            if name == "terms":
                try:
                    from publishing.termspage import render
                    page = render().encode("utf-8")
                except Exception as e:
                    log.error("Terms page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(page)
                return
            # The minimal "link in bio" page — kept deliberately separate from
            # the feed above. Every slide footer says "Thelivu · link in bio"
            # and Instagram's in-app browser opens it from the bio tap, so it
            # stays the lightest, most self-contained page on the site.
            # Rendered per request — the bot process writes bio_links and this
            # process reads them, so there's nothing to cache.
            if name == "bio":
                try:
                    from publishing.biopage import render
                    from shared.config import CHANNEL_PUBLIC_URL
                    from shared.db import list_bio_links
                    page = render(list_bio_links(), CHANNEL_PUBLIC_URL).encode("utf-8")
                except Exception as e:
                    log.error("Bio page render failed: %s", e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                # The page changes with every publish; without this, in-app
                # browsers (Instagram especially) show stale copies for hours.
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(page)
                return
            # Self-hosted JS for the feed and article pages (GSAP + ScrollTrigger,
            # see publishing/static/) — allowlisted by exact filename, same
            # no-path-traversal posture as the slide serving below.
            if name.startswith("static/"):
                fname = name[len("static/"):]
                if fname not in ("gsap.min.js", "ScrollTrigger.min.js", "Archivo.woff2", "SchibstedGrotesk.woff2", "SchibstedGrotesk-ext.woff2", "Thelivu-ml.woff2", "icon.png"):
                    self.send_response(404)
                    self.end_headers()
                    return
                path = Path(__file__).parent / "static" / fname
                if not path.is_file():
                    self.send_response(404)
                    self.end_headers()
                    return
                data = path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", {".woff2": "font/woff2", ".png": "image/png"}.get(path.suffix, "application/javascript; charset=utf-8"))
                self.send_header("Content-Length", str(len(data)))
                # These files only change when we bump the GSAP version or the font by hand.
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
                return
            # The picture a shared link shows. A story's card exists only while the story is published.
            m = re.match(r"^share/(site|\d{1,9})\.png$", name)
            if m:
                try:
                    from publishing.sharecard import SITE_LINE, render_card
                    title, label, art = SITE_LINE, "", None
                    if m.group(1) != "site":
                        from publishing.parser import extract_article
                        from shared.db import get_run
                        run = get_run(int(m.group(1)))
                        title = ""
                        if run and run.get("status") == "published" and run.get("draft_text"):
                            title, label = extract_article(run["draft_text"])
                            from publishing.lightart import art_for
                            art = art_for(run["id"])
                    data = render_card(title, label, art) if title else None
                except Exception as e:
                    log.error("Share card failed for %r: %s", name, e)
                    self.send_response(500)
                    self.end_headers()
                    return
                if data is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                self.wfile.write(data)
                return
            # Self-hosted article pages: /a/<run_id>-<kebab-headline>. Rendered
            # per request from the approved draft in the DB — the human gate
            # holds because anything not status='published' 404s.
            if name.startswith("a/"):
                try:
                    from publishing.articlepage import render_article, render_not_found
                    from publishing.parser import parse_article, prepare_for_publish
                    from shared.config import CONTACT_HANDLE, LAUNCH_STORIES, SLIDE_SERVER_BASE_URL, launch_cutoff
                    from shared.db import get_run_by_slug, get_carousel_slides_for_run, get_playable_reel_id, get_public_corrections, is_beta_story
                    run = get_run_by_slug(name[2:])
                    if run and run.get("status") == "published" and run.get("draft_text"):
                        article = parse_article(prepare_for_publish(run["draft_text"], CONTACT_HANDLE))
                        slides = get_carousel_slides_for_run(run["id"])
                        try:
                            reel_id = get_playable_reel_id(run["id"])
                        except Exception:
                            reel_id = None  # a missing video must never take the article down
                        try:
                            corrections = get_public_corrections(run["id"])
                        except Exception as e:
                            # The corrected text still serves; only its note is missing, so be loud about it.
                            log.error("Corrections missing from article %r: %s", name, e)
                            corrections = None
                        try:
                            cutoff = launch_cutoff()
                            if cutoff and is_beta_story(run["id"], cutoff, LAUNCH_STORIES):
                                from publishing.beta.articlepage import render_article
                        except Exception as e:
                            log.error("Beta check failed for %r, showing it in the current design: %s", name, e)
                        page, code = render_article(article, run.get("updated_at"), slides, reel_id, corrections,
                                                    run_id=run["id"], base_url=SLIDE_SERVER_BASE_URL).encode("utf-8"), 200
                    else:
                        page, code = render_not_found().encode("utf-8"), 404
                except Exception as e:
                    log.error("Article page render failed for %r: %s", name, e)
                    self.send_response(500)
                    self.end_headers()
                    return
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                # Corrections must show immediately — we correct openly, and a
                # cached wrong version defeats that.
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(page)
                # Counted AFTER the bytes are out, and only for a real article.
                # A 404 is a wrong or unpublished URL, not a read. `record` only
                # queues — the DB write happens on another thread, so a Railway
                # round trip never lands in front of a reader.
                if code == 200:
                    try:
                        from publishing import reads
                        reads.record(name[2:], run_id=(run or {}).get("id"),
                                     ip=self._client_ip(),
                                     user_agent=self.headers.get("User-Agent"),
                                     referrer=self.headers.get("Referer"))
                    except Exception as e:
                        log.warning("Read not counted for %r: %s", name, e)
                return
            # Reel MP4s: /reel/<id>.mp4 — served from the DB (Piper/ffmpeg run on
            # Anil's laptop, so Railway can't regenerate them; the bytes live in the
            # reels table). Range + HEAD supported because Instagram's video
            # ingestion probes with them.
            m = re.match(r"^reel/(\d+)\.mp4$", name)
            if m:
                from shared.db import get_reel_bytes
                data = get_reel_bytes(int(m.group(1)))
                if data is None:
                    self.send_response(404); self.end_headers(); return
                self._serve_bytes(data, "video/mp4")
                return
            m = re.match(r"^reel/(\d{1,9})(-cover)?\.jpg$", name)
            if m:
                rid = int(m.group(1))
                try:
                    from shared.db import get_reel, get_reel_poster
                    if not m.group(2):
                        data = get_reel_poster(rid)
                    elif (get_reel(rid) or {}).get("status") in ("posting", "posted"):   # a cover prints the headline: public only once the post is
                        from publishing.reelcover import cover_for_reel
                        data = cover_for_reel(rid)
                    else:
                        data = None
                except Exception as e:
                    log.error("Reel still failed for %r: %s", name, e)
                    self.send_response(500); self.end_headers(); return
                if data is None:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
                return

            # Bare filename only, inside slides_dir — no path traversal, no
            # directory listing, nothing else on disk is reachable. Serve PNG
            # (legacy) and JPG (Instagram prefers JPEG — see below).
            if "/" in name or ".." in name or not (name.endswith(".png") or name.endswith(".jpg")):
                self.send_response(404)
                self.end_headers()
                return
            path = slides_dir / name
            # ?fresh=1 forces a re-render even when a cached file exists — the
            # command center uses it after an owner edits a slide headline, so
            # the file Meta fetches at post time matches the DB, not a stale
            # pre-edit render. Idempotent (renders only what's in the DB).
            force_fresh = "fresh=1" in (self.path.split("?", 1)[1] if "?" in self.path else "")
            if force_fresh or not path.is_file():
                # On-demand render: regenerate the slide from the DB so rendered
                # PNGs never have to survive a redeploy or the cleanup sweep — same
                # self-hosting philosophy as the /a/<slug> article pages. Rendered
                # once here, then cached on disk for subsequent fetches.
                m = _SLIDE_RE.match(name)
                if m:
                    try:
                        from shared.db import get_slide_render_data
                        from publishing.slides import render_dossier_slide
                        cid, pos = int(m.group(1)), int(m.group(2))
                        d = get_slide_render_data(cid, pos)
                        if d:
                            slide_stamp = d["stamp"] if pos == 1 else f"{pos}/{d['total']}"
                            # out path keeps the requested extension → PIL saves PNG
                            # or JPEG accordingly (Image.save infers from extension).
                            # view_label is the belief desks' shape-B marker and
                            # rides on EVERY slide — dropping it here would strip
                            # it from the image Instagram actually fetches.
                            render_dossier_slide(d["headline"], stamp=slide_stamp,
                                                 dark=d["dark"], out=str(path),
                                                 label=d.get("view_label") or "")
                            log.info("On-demand rendered %s", name)
                    except Exception as e:
                        log.error("On-demand slide render failed for %r: %s", name, e)
                if not path.is_file():
                    self.send_response(404)
                    self.end_headers()
                    return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg" if name.endswith(".jpg") else "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _client_ip(self):
            """The reader's address, for hashing only — never stored.

            Railway terminates TLS at its edge, so `client_address` is the
            proxy for every request and would hash every reader to the same
            value, turning "unique readers" into "1". The leftmost
            X-Forwarded-For entry is the original client.
            """
            fwd = self.headers.get("X-Forwarded-For")
            if fwd:
                return fwd.split(",")[0].strip()
            return self.client_address[0] if self.client_address else ""

        def _serve_bytes(self, data, content_type):
            """Serve an in-memory blob with HTTP Range support (Instagram's video
            fetcher issues ranged GETs). Full 200 when no Range header."""
            total = len(data)
            rng = self.headers.get("Range")
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)", rng)
                if m:
                    start = int(m.group(1)) if m.group(1) else 0
                    end = int(m.group(2)) if m.group(2) else total - 1
                    end = min(end, total - 1)
                    if start > end or start >= total:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{total}")
                        self.end_headers()
                        return
                    chunk = data[start:end + 1]
                    self.send_response(206)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.end_headers()
                    self.wfile.write(chunk)
                    return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(total))
            self.end_headers()
            self.wfile.write(data)

        def do_HEAD(self):
            name = self.path.lstrip("/").split("?")[0]
            m = re.match(r"^reel/(\d+)\.mp4$", name)
            if m:
                from shared.db import get_reel_bytes
                data = get_reel_bytes(int(m.group(1)))
                if data is None:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass  # keep Railway deploy logs to what the app itself logs

    return Handler


def start(slides_dir: Path, port: int):
    """Start the file server on a daemon thread. Returns the server instance."""
    slides_dir.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), _make_handler(slides_dir))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("Slide file server listening on :%d, serving %s", port, slides_dir)
    return server
