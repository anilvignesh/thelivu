"""The single publish path — used by BOTH the Telegram bot and the dashboard.

There used to be two: the bot's full flow (self-hosted article page + slug + bio
link + linked carousel) and the dashboard's simpler plain-text post. They drifted,
and a dashboard approve produced a linkless post with no article page. This is the
one implementation both call, so they can never drift again (see docs/HANDOFF.md
§5.3 — "every past title bug came from a second, slightly-different implementation").

`publish_run(run_id)` does exactly what the bot's approve did:
  prepare → self-hosted /a/<slug> page + HTML teaser to the channel + bio link +
  mark published + queue the Instagram carousel with the article URL.
If the article-page path fails, it falls back to a chunked plain-text post so an
approval never hard-fails. It does NOT run an LLM over the approved draft.

Whether a run MAY go out is decided by engine/distribution/gate.py and enforced here, so
no caller can skip it. A caller acting on a person's tap says so with
`approved_by_human=True`; that overrules the reviewer but not broken source links.
"""

import time
import logging

import requests

from shared.config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID, CONTACT_HANDLE, SLIDE_SERVER_BASE_URL,
)
from shared.db import (
    get_run, set_run_slug, add_bio_link, save_publication, update_run,
    queue_carousel_run,
)

log = logging.getLogger("publish")

_TG_LIMIT = 4096
_TG_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def _chunks(text):
    out, cur = [], ""
    for para in text.split("\n\n"):
        cand = (cur + "\n\n" + para).strip() if cur else para
        if len(cand) <= _TG_LIMIT:
            cur = cand
        else:
            if cur:
                out.append(cur)
            while len(para) > _TG_LIMIT:
                out.append(para[:_TG_LIMIT]); para = para[_TG_LIMIT:]
            cur = para
    if cur:
        out.append(cur)
    return out


def _post_html(html_text):
    r = requests.post(
        f"{_TG_API}/sendMessage",
        json={"chat_id": TELEGRAM_CHANNEL_ID, "text": html_text,
              "parse_mode": "HTML", "disable_web_page_preview": False},
        timeout=30,
    )
    r.raise_for_status()
    return [r.json()["result"]["message_id"]]


def _post_plain(prepared_text):
    ids = []
    for chunk in _chunks(prepared_text):
        r = requests.post(
            f"{_TG_API}/sendMessage",
            json={"chat_id": TELEGRAM_CHANNEL_ID, "text": chunk},
            timeout=30,
        )
        r.raise_for_status()
        ids.append(r.json()["result"]["message_id"])
        time.sleep(0.5)
    return ids


def publish_run(run_id, approved_by_human=False):
    """Publish a run if the gate allows it. Returns a result dict:
       {ok, how, msg_ids, article_url, slug, error}, plus {blocked, retry} when the
       gate refuses. Never raises for the normal
       failure modes — a publish is best-effort with a plain-text fallback."""
    from publishing.parser import prepare_for_publish, parse_article, state_review
    from publishing.articlepage import make_slug
    from publishing.telegram import build_teaser

    run = get_run(run_id)
    if run is None:
        return {"ok": False, "error": f"run #{run_id} not found"}
    draft = run.get("draft_text") or ""
    if not draft:
        return {"ok": False, "error": f"run #{run_id} has no draft text"}

    if approved_by_human and run.get("status") == "published":
        return {"ok": False, "error": f"run #{run_id} is already published"}
    from engine.desks.ek.linkcheck import resolve_search_redirects
    from engine.distribution.gate import publish_blockers
    draft = resolve_search_redirects(draft)
    run = {**run, "draft_text": draft}
    blocked, retry = publish_blockers(run, approved_by_human)
    if blocked:
        log.warning("Not publishing run #%s: %s", run_id, "; ".join(blocked))
        return {"ok": False, "blocked": blocked, "retry": retry,
                "error": "not published: " + "; ".join(blocked)}

    # Stored, not only rendered: the article page is built from draft_text on every request.
    draft = state_review(draft, approved_by_human)
    update_run(run_id, draft_text=draft)
    prepared = prepare_for_publish(draft, CONTACT_HANDLE)
    how, article_url, slug = "teaser", "", None

    # Build the teaser and post it. The plain-text fallback exists for when the
    # article path can't be BUILT or Telegram *rejects* the HTML (bad entity → 400,
    # which means it did NOT post). It must NOT fire when the send itself failed
    # ambiguously — a dropped connection mid-send may have posted, and re-posting as
    # plain text would duplicate the story on the channel (the Telegram analogue of
    # the Instagram 2207085 double-post). So: build errors and HTTP rejections fall
    # back; network/ambiguous errors return without a second post.
    teaser_html = None
    try:
        if not SLIDE_SERVER_BASE_URL:
            raise RuntimeError("SLIDE_SERVER_BASE_URL not set — no domain to host the article")
        article = parse_article(prepared)
        slug = make_slug(run_id, article.title)
        set_run_slug(run_id, slug)
        article_url = f"{SLIDE_SERVER_BASE_URL}/a/{slug}"
        teaser_html = build_teaser(article, article_url, CONTACT_HANDLE)
    except Exception as e:
        log.warning("Article-page build failed for run #%d (%s) — plain-text fallback", run_id, e)
        how = "plain-text"

    if teaser_html is not None:
        try:
            msg_ids = _post_html(teaser_html)
            log.info("Published run #%d at %s", run_id, article_url)
            try:
                add_bio_link(article.title, f"/a/{slug}")  # deduped; relative URL
            except Exception as e:
                log.warning("Bio page update failed for run #%d: %s", run_id, e)
        except requests.HTTPError as e:
            # Telegram rejected the HTML (4xx/5xx) — it did not post. Safe to fall back.
            log.warning("Teaser rejected by Telegram for run #%d (%s) — plain-text fallback", run_id, e)
            how, teaser_html = "plain-text", None
        except Exception as e:
            # Connection reset / timeout / malformed 2xx body: the send is AMBIGUOUS,
            # the message may already be on the channel. Do not post again.
            log.error("Publish send ambiguous for run #%d (%s) — not retrying to avoid a duplicate", run_id, e)
            return {"ok": False, "error": f"send failed ambiguously (not retried to avoid duplicate): {e}"}

    if teaser_html is None:
        try:
            msg_ids = _post_plain(prepared)
        except Exception as e2:
            log.error("Publish failed for run #%d: %s", run_id, e2)
            return {"ok": False, "error": str(e2)}

    save_publication(run_id, msg_ids, "Confirmed")
    update_run(run_id, status="published")

    # Reels are the reach default; carousels are OPTIONAL now (owner's call 2026-07-26)
    # — made on demand for the stories where the receipts are the story, not auto on
    # every publish. Set THELIVU_AUTO_CAROUSEL=1 to restore the old behaviour.
    from shared.config import AUTO_CAROUSEL_ON_PUBLISH
    if AUTO_CAROUSEL_ON_PUBLISH:
        try:
            queue_carousel_run(run_id, article_url=article_url)
        except Exception as e:
            log.error("Failed to queue carousel for run #%d: %s", run_id, e)

    return {"ok": True, "how": how, "msg_ids": msg_ids,
            "article_url": article_url, "slug": slug, "error": None}


def carousel_image_urls(carousel_id):
    """The deduped, ordered, ≤10 slide image URLs for a carousel — exactly one per
    position, capped at Instagram's carousel limit so a stray duplicate can never
    make us post 20 (which Meta rejects). The slide server renders any missing slide
    (JPEG) on demand, so every hosted URL resolves."""
    from shared.db import get_carousel_slides
    by_pos = {}
    for s in get_carousel_slides(carousel_id):
        p = s.get("position")
        if p is not None and p not in by_pos and s.get("image_url"):
            by_pos[p] = s["image_url"]
    return [by_pos[p] for p in sorted(by_pos)][:10]


def post_carousel_run(carousel_id, progress=None):
    """Post an approved carousel to Instagram — the ONE path the bot and dashboard
    both call. `progress(fraction, message)` is an optional UI callback (the dashboard
    passes one for its progress bar). Returns {ok, media_id, permalink, count,
    needs_config, error}."""
    from shared.db import get_carousel_run, update_carousel_run
    from shared.config import IG_USER_ID, IG_ACCESS_TOKEN
    cr = get_carousel_run(carousel_id)
    if not cr:
        return {"ok": False, "error": f"carousel #{carousel_id} not found"}
    # Guard against a double-post if Retry is tapped after it actually succeeded.
    if cr.get("status") == "posted" and cr.get("ig_media_id"):
        return {"ok": True, "media_id": cr["ig_media_id"], "permalink": cr.get("ig_permalink"),
                "count": 0, "already_posted": True}
    image_urls = carousel_image_urls(carousel_id)
    if not image_urls:
        return {"ok": False, "error": "no hosted slide images"}
    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        update_carousel_run(carousel_id, status="approved_manual")
        return {"ok": False, "needs_config": True,
                "error": "Instagram not configured (IG_USER_ID / IG_ACCESS_TOKEN)"}
    from publishing.instagram import publish_carousel
    try:
        media_id, permalink = publish_carousel(image_urls, cr.get("caption") or "", progress=progress)
    except Exception as e:
        log.error("Instagram post failed for carousel #%s: %s", carousel_id, e)
        return {"ok": False, "error": str(e)}
    from datetime import datetime, timezone
    update_carousel_run(carousel_id, status="posted", ig_media_id=media_id,
                        ig_permalink=permalink, posted_at=datetime.now(timezone.utc))
    return {"ok": True, "media_id": media_id, "permalink": permalink, "count": len(image_urls)}


def post_reel_run(reel_id, progress=None):
    """Post a stored reel to Instagram as a Reel — the video is served from our own
    fileserver (/reel/<id>.mp4) so Meta can fetch it. Returns {ok, media_id,
    permalink, needs_config, error}. Same double-post guard + human-gate model as
    the carousel path: this only executes an already-approved post."""
    from shared.db import get_reel, update_reel
    from shared.config import IG_USER_ID, IG_ACCESS_TOKEN, SLIDE_SERVER_BASE_URL
    r = get_reel(reel_id)
    if not r:
        return {"ok": False, "error": f"reel #{reel_id} not found"}
    if r.get("status") == "posted" and r.get("ig_media_id"):
        return {"ok": True, "media_id": r["ig_media_id"], "permalink": r.get("ig_permalink"),
                "already_posted": True}
    # ...and the OTHER double-post: a DIFFERENT reel for a story that already has one
    # live (2026-09-09). The check above only stops the same row going twice.
    #
    # Found because Anil recognised a queued reel as one he had already seen on
    # Instagram: run #121 had reels #14 and #15 sitting ready while #16 was long
    # posted, and run #154 had #30 ready against #31 posted. get_ready_reels() now
    # excludes those, but that is the SELECTION query — the command centre's Post
    # button and the Telegram approve handler call this function directly and never
    # touch it. With autoposting on (Anil: "since you are autoposting, that duplicate
    # reels never get posted"), the guard belongs at the irreversible step, not only
    # at the step that chooses.
    #
    # A remake is unaffected: reel_worker marks the old row 'superseded', not
    # 'posted'. This only fires when the story genuinely went out already.
    try:
        from shared.db import _conn, _is_postgres
        run_id = r.get("run_id")
        if run_id:
            conn = _conn()
            try:
                cur = conn.cursor()
                ph = "%s" if _is_postgres() else "?"
                cur.execute(
                    f"SELECT id, ig_permalink FROM reels WHERE run_id = {ph} "
                    f"AND status = 'posted' AND id <> {ph} LIMIT 1", (run_id, reel_id))
                row = cur.fetchone()
            finally:
                conn.close()
            if row:
                log.error("refusing to post reel #%s: run #%s already posted reel #%s (%s)",
                          reel_id, run_id, row[0], row[1])
                return {"ok": False, "duplicate": True, "error": (
                    f"run #{run_id} already has a reel on Instagram — reel #{row[0]}, "
                    f"{row[1] or 'no permalink recorded'}. Posting this one would put the "
                    f"same story out twice. Kill it, or delete the live post first.")}
    except Exception as e:
        # Fail closed: a reel goes out at most once, so if the duplicate check cannot run, nothing is posted.
        log.error("could not check run #%s for an existing posted reel: %s", r.get("run_id"), e)
        return {"ok": False, "error": f"duplicate check failed, not posting reel #{reel_id}: {e}"}
    # LEAKED TEMPLATE TEXT, CHECKED AT THE IRREVERSIBLE STEP. The same argument
    # as the duplicate guard above, and it has now cost a live post.
    #
    # make_reel hard-blocks a script whose spoken line is template residue, and
    # has since 2026-09-02. Reel #71 was RENDERED on 2026-08-26, before that
    # existed, sat in the queue contaminated for eighteen days, and the posting
    # sweep published it on 2026-09-13 — eleven days after the fix. It is live
    # with "<the spoken opening line>" as the first thing in its caption.
    #
    # A render-time guard cannot protect anything already rendered. Six reels
    # still queued today predate it. So the check runs again here, on the text
    # that is actually about to be published, where nothing that came before can
    # get past it.
    #
    # Refuse and park rather than kill: the reel may be salvageable by a remake,
    # and a person should decide that.
    from publishing.reel import looks_like_self_talk

    caption = r.get("caption") or ""
    leaked = next((seg for seg in [caption] + caption.split(". ")[:6]
                   if looks_like_self_talk(seg)), None)
    if leaked:
        log.error("refusing to post reel #%s: leaked template text in the caption "
                  "— %r", reel_id, leaked[:120])
        update_reel(reel_id, status="held",
                    notes=f"held at post time: leaked template text — {leaked[:160]}")
        return {"ok": False, "leaked": True, "error": (
            f"reel #{reel_id} carries leaked template/instruction text, not "
            f"narration: {leaked[:120]!r}. Held, not posted — remake it.")}

    if not SLIDE_SERVER_BASE_URL:
        return {"ok": False, "error": "SLIDE_SERVER_BASE_URL not set — no public host for the reel"}
    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        update_reel(reel_id, status="approved_manual")
        return {"ok": False, "needs_config": True,
                "error": "Instagram not configured (IG_USER_ID / IG_ACCESS_TOKEN)"}
    video_url = f"{SLIDE_SERVER_BASE_URL.rstrip('/')}/reel/{reel_id}.mp4"
    from publishing.instagram import publish_reel
    from shared.db import claim_reel_for_post
    cover_url = ""   # without one, Instagram takes the frame at COVER_MS
    try:
        from publishing.reelcover import cover_for_reel
        if cover_for_reel(reel_id):
            cover_url = f"{SLIDE_SERVER_BASE_URL.rstrip('/')}/reel/{reel_id}-cover.jpg"
        else:
            # posters stored before January 2027 are 540px stills taken before the title appears; the time offset beats them
            import io
            from PIL import Image
            from shared.db import get_reel_poster
            poster = get_reel_poster(reel_id)
            if poster and Image.open(io.BytesIO(poster)).width >= 1080:
                cover_url = f"{SLIDE_SERVER_BASE_URL.rstrip('/')}/reel/{reel_id}.jpg"
    except Exception as e:
        log.warning("no cover for reel #%s: %s", reel_id, e)
    if claim_reel_for_post(reel_id) is None:
        log.error("refusing to post reel #%s: already posted, being posted, or no longer postable", reel_id)
        return {"ok": False, "duplicate": True, "error": f"reel #{reel_id} is already posted, being posted, or retired. Not posting it again."}
    try:
        media_id, permalink = publish_reel(video_url, r.get("caption") or "", progress=progress, cover_url=cover_url)
    except Exception as e:
        log.error("Instagram reel post failed for #%s: %s", reel_id, e)
        # Instagram may have accepted the post before the error came back, so the reel stays 'posting' and a
        # person checks the account. Restoring it to 'ready' here could put it out a second time.
        update_reel(reel_id, notes=f"post attempt errored: {str(e)[:200]}. Check Instagram before retrying; set status back to ready only if it is not live.")
        return {"ok": False, "error": str(e)}
    from datetime import datetime, timezone
    try:
        update_reel(reel_id, status="posted", ig_media_id=media_id,
                    ig_permalink=permalink, posted_at=datetime.now(timezone.utc))
    except Exception:
        log.critical("reel #%s IS LIVE on Instagram (media %s) but the database update failed; it stays 'posting' so it cannot go out again", reel_id, media_id)
        raise
    # Cross-post to YouTube Shorts in the same beat as the Instagram post — every
    # NEW reel goes out to both platforms together, whether posted via the
    # dashboard tap or the autopost sweep (both funnel through this function).
    # Old reels that predate this (Instagram-only) are caught up separately by
    # sweep.run_youtube_backfill_sweep, paced at YOUTUBE_BACKFILL_DAILY_CAP/day —
    # that backlog path is intentionally decoupled from this one. (Anil, 2026-08-16)
    try:
        from shared.db import get_run
        from engine.distribution.sweep import _crosspost_youtube
        _crosspost_youtube(reel_id, get_run(r.get("run_id")) if r.get("run_id") else None)
    except Exception as e:
        log.error("YouTube cross-post (same-beat) failed for reel #%s: %s", reel_id, e, exc_info=True)
    return {"ok": True, "media_id": media_id, "permalink": permalink}
