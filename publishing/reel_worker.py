"""Auto-build reels for published runs — the piece that used to be a human
clicking "Make reel" in the command center. See docs/plans/06-reel-autonomy.md.

Runs as a long-lived loop (systemd, restart-always) on a box that is NOT Anil's
laptop — designed to be co-located with `chatterbox_server.py` on the same
always-on VM, talking to it over 127.0.0.1. Everything it calls
(`make_narrated_reel`) is the exact same orchestration the command center's
button uses; this file only adds "find work" + "loop" around it.

What it does NOT do: post. It only ever writes `reels` rows with status='ready'
(via the existing `save_reel`, called inside `make_narrated_reel`) — posting
stays the human-gated tap, now reachable from two places: the command center
(unchanged) and Telegram (thelivu_bot/bot.py's reelapprove_/reelkill_ handlers,
which call the exact same publishing/publish.py::post_reel_run the command
center's button calls). This file never gets IG credentials — it can notify,
it cannot post. It also never rebuilds a run that already has ANY reel row
except in one case: a `reels` row explicitly set to status='remake_requested'
(via the Telegram /remake command) is picked up, rebuilt with the stored notes
as a NEW reel row, and the old one is marked 'superseded' — the direct analog
of the command center's remake-with-suggestions box.

Env required (same variables command_center/run.sh already pulls from Railway):
  DATABASE_URL          — must be set BEFORE shared.db is imported (module-level
                           constant there), which is why this file sets up env
                           first and only imports thelivu modules after.
  NVIDIA_API_KEY         — illustration (FLUX) generation. Was also the script
                           engine until 2026-09-08; the video-script step moved
                           to Claude Haiku (see shared/config.py::REEL_MODE).
  ANTHROPIC_API_KEY      — the video-script step. REQUIRED since 2026-09-08: with
                           REEL_MODE=api and no key, no reel builds at all.
  SLIDE_SERVER_BASE_URL  — for the article_url passed into the reel (source link
                           card / caption) AND the public video URL Telegram
                           fetches to preview it. Reel still builds without it,
                           just can't be pushed to Telegram or posted to IG.
  TELEGRAM_BOT_TOKEN, TELEGRAM_DRAFT_CHAT_ID — optional. Push a preview + the
                           Post/Kill buttons to Anil's draft chat the moment a
                           reel is ready. Deliberately NOT the same credential
                           class as IG_ACCESS_TOKEN — this worker can notify,
                           it can never post. Both unset just skips the push
                           silently (reel still lands in the command center).

Run:  venv/bin/python -m publishing.reel_worker            (loops forever)
      venv/bin/python -m publishing.reel_worker --once      (one pass, for tests)
"""
import argparse
import logging
import subprocess
import os
import sys
import time

log = logging.getLogger("reel_worker")
logging.basicConfig(level=logging.INFO,
                     format="%(asctime)s [reel_worker] %(message)s")

POLL_SECONDS = int(os.environ.get("REEL_WORKER_POLL_SECONDS", "600"))


def _find_candidates():
    """Run ids that are published and have no reel row at all yet. NOT EXISTS
    rather than a LEFT JOIN so a run with multiple carousel_runs rows (if that
    ever happens) can't fan out into duplicate candidates."""
    from shared.db import _conn
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT r.id, r.slug FROM pipeline_runs r "
            "WHERE r.status = 'published' "
            "AND NOT EXISTS (SELECT 1 FROM reels re WHERE re.run_id = r.id) "
            "ORDER BY r.id ASC"
        )
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in rows]
    finally:
        conn.close()


def _find_remake_candidates():
    """Reels a human flagged via /remake <id> <notes> in Telegram. One row per
    remake request — bot.py sets status='remake_requested' + notes, never
    touches anything else, so this is the only place that status is consumed."""
    from shared.db import _conn
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, run_id, notes FROM reels "
            "WHERE status = 'remake_requested' ORDER BY id ASC"
        )
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in rows]
    finally:
        conn.close()


def _carousel_mood(run_id):
    """(dark, article_url) from this run's carousel, same fields the CC's manual
    "Make reel" click uses (command_center/api/media.py::make_reel). None/None
    if there's no carousel yet — make_narrated_reel handles that fine, it just
    means default light + no source-link card."""
    from shared.db import _conn, _is_postgres
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT dark, article_url FROM carousel_runs WHERE run_id = " + ph +
            " ORDER BY id DESC LIMIT 1", (run_id,))
        row = cur.fetchone()
        if not row:
            return None, None
        return row[0], row[1]
    finally:
        conn.close()


def _tg_post_video(video_url, caption, reply_markup, silent=False):
    """Send a reel for review as a native Telegram video (not a link) — one
    call, unlike the carousel's sendMediaGroup-then-follow-up-message dance,
    because sendVideo (unlike sendMediaGroup) accepts reply_markup directly.
    Sent by URL, not file upload: the fileserver already serves the MP4
    publicly (/reel/<id>.mp4) and Telegram fetches it server-side, so this
    worker never needs the raw bytes in memory. Best-effort — a failed push
    must never take the build down with it, the reel already landed in the
    DB and the command center either way."""
    import requests
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_DRAFT_CHAT_ID", "")
    if not token or not chat_id:
        return None
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            json={"chat_id": str(chat_id), "video": video_url,
                  "caption": caption[:1024], "reply_markup": reply_markup,
                  "disable_notification": silent},
            timeout=30,
        )
        r.raise_for_status()
        return r.json().get("result", {}).get("message_id")
    except Exception as e:
        log.warning("Telegram push failed (reel still saved, still in the "
                    "command center): %s", e)
        return None


def _notify_reel_ready(reel_id, run_id, story, kind, notes=None):
    base = os.environ.get("SLIDE_SERVER_BASE_URL", "").rstrip("/")
    if not base:
        log.info("SLIDE_SERVER_BASE_URL not set — skipping Telegram push for reel #%s", reel_id)
        return
    video_url = f"{base}/reel/{reel_id}.mp4"
    lines = [f"🎬 Reel #{reel_id} ready for run #{run_id} ({kind})", story or ""]
    if notes:
        lines.append(f"\nApplied your notes: {notes}")
    lines.append(f"\nReview, then tap Post — or /remake {reel_id} <notes> for another cut.")
    caption = "\n".join(l for l in lines if l is not None)
    keyboard = {"inline_keyboard": [[
        {"text": "✓ Post reel", "callback_data": f"reelapprove_{reel_id}"},
        {"text": "✗ Kill",      "callback_data": f"reelkill_{reel_id}"},
    ]]}
    _tg_post_video(video_url, caption, keyboard)


# A run stuck failing every poll used to be a signal to look at that nobody
# ever looked at — found 2026-08-17 (Anil asked why some published articles
# never got a reel): run #171 had been silently retrying against a timed-out
# NVIDIA endpoint for over an hour, every ~10-26 min, with no notification
# anywhere. This many CONSECUTIVE failed builds (not attempts within one
# build — make_narrated_reel already retries 3x internally) before one
# Telegram alert. After that, keeps retrying at the normal cadence (the free
# NVIDIA tier can recover on its own) but only alerts again if it goes quiet
# and comes back to life failing.
_STUCK_ALERT_AFTER = 3

# A CONTENT failure is not a transient one, and the difference is the whole
# retry policy. make_narrated_reel already marks the transient kind with
# `retry: True` (a fact check that could not RUN, a voice server that is down);
# everything else — a script that states figures the article does not contain —
# fails the same way on the next attempt because the input has not changed.
#
# Found 2026-09-11: run #237 had failed the fact check **128 consecutive times**,
# once every ten minutes, each attempt a paid Haiku call. The wording of the
# complaint drifted; the substance never did — the model kept inventing the same
# two figures. The one alert fired at attempt 3 and then, correctly by the old
# policy, never again, so it looked exactly like a run that was quietly working.
#
# So a content failure now gets a bounded number of attempts and is then PARKED:
# it stops being picked up, and Anil is told once, with the reason. Parking is
# not giving up — it is the same move the digger makes when a source is blocked
# rather than empty. Clear it with kv_set(f"reel_build_parked_{run_id}", "").
_CONTENT_FAILURES_BEFORE_PARK = 5


def _parked(run_id):
    from shared.db import kv_get
    return bool(kv_get(f"reel_build_parked_{run_id}"))


def _tg_post_text(text):
    """Keep a build problem for the daily summary. None of them asks for a tap."""
    from shared.notify import note
    return note(text, level="warn")


def _worker_mode():
    """Which script engine this unattended worker may use.

    Was hardcoded "nvidia" at both call sites until 2026-09-08, which silently
    outranked shared.config.REEL_MODE — so moving the video-script step to Claude
    (36ce10f) changed the config default, the provider routing and this worker's
    behaviour not at all, and the reel it built next still came from the free
    model. Config is the single source of truth now.

    The one thing that must not change: "attended" hands the script to a human at
    a terminal, and there is no terminal here — it would block forever. That is
    why the mode was pinned in the first place; keep the invariant, drop the pin.
    """
    from shared.config import REEL_MODE
    mode = (REEL_MODE or "").strip().lower()
    if mode == "attended":
        log.warning("REEL_MODE=attended cannot run in the unattended worker "
                    "(no terminal to hand the script to) — using api instead")
        return "api"
    return mode or "api"


def _build_one(run_id, slug):
    from publishing.make_reel import make_narrated_reel
    from shared.db import get_run, kv_get, kv_set

    dark, article_url = _carousel_mood(run_id)
    if not article_url:
        base = os.environ.get("SLIDE_SERVER_BASE_URL", "").rstrip("/")
        article_url = f"{base}/a/{slug}" if base and slug else None

    log.info("building reel for run #%s (dark=%s, article_url=%s)",
              run_id, dark, article_url)
    # The voice is started HERE, at the moment there is something to narrate,
    # rather than held for the 99% of the day this box renders nothing.
    ensure_voice()
    try:
        result = make_narrated_reel(run_id, dark=dark, article_url=article_url,
                                    mode=_worker_mode())
    except Exception as e:
        # make_narrated_reel's contract is to never raise for expected failures
        # (voice down, quota, etc. all come back as {ok:False, ...}) — this is
        # the belt-and-braces for anything unexpected. One run blowing up must
        # not take the rest of the batch down with it.
        log.exception("run #%s raised building its reel", run_id)
        result = {"ok": False, "error": str(e)}

    fail_key = f"reel_build_fails_{run_id}"
    if result.get("ok"):
        log.info("run #%s -> reel #%s (%s, %s beats, %sKB)", run_id,
                  result.get("reel_id"), result.get("kind"),
                  result.get("beats"), result.get("size_kb"))
        run = get_run(run_id) or {}
        _notify_reel_ready(result["reel_id"], run_id,
                           run.get("throughline"), result.get("kind"))
        kv_set(fail_key, "")  # clear the streak — it recovered
        kv_set(f"reel_build_alerted_{run_id}", "")
        kv_set(f"reel_content_fails_{run_id}", "")
    else:
        # Never raises by contract (make_reel.py docstring) — log and move on,
        # next poll picks it up again.
        log.warning("run #%s did not build: %s", run_id, result)
        n = int(kv_get(fail_key) or 0) + 1
        kv_set(fail_key, str(n))

        # Content failures are bounded. See _CONTENT_FAILURES_BEFORE_PARK.
        if not result.get("retry"):
            c_key = f"reel_content_fails_{run_id}"
            c = int(kv_get(c_key) or 0) + 1
            kv_set(c_key, str(c))
            if c >= _CONTENT_FAILURES_BEFORE_PARK:
                kv_set(f"reel_build_parked_{run_id}", "1")
                run = get_run(run_id) or {}
                _tg_post_text(
                    f"⏸️ Reel for run #{run_id} parked after {c} content failures.\n\n"
                    f"{(run.get('throughline') or '')[:200]}\n\n"
                    f"{str(result.get('error', ''))[:300]}\n\n"
                    f"This is not a transient error — the same input produces the "
                    f"same failure, so retrying costs a model call every ten "
                    f"minutes and changes nothing. The article or the script "
                    f"skill is what needs a look.\n\n"
                    f"The command centre's Make reel button still works and is "
                    f"not parked; this only stops the unattended retry loop.")
                log.warning("run #%s parked after %d content failures", run_id, c)
        else:
            kv_set(f"reel_content_fails_{run_id}", "")
        # >= + a separate alerted flag, not `== _STUCK_ALERT_AFTER`: a service
        # restart mid-streak (has happened — see the fix that shipped this)
        # must not let the counter sail past the threshold without ever
        # landing on it exactly, which would silently never alert.
        alert_key = f"reel_build_alerted_{run_id}"
        if n >= _STUCK_ALERT_AFTER and not kv_get(alert_key):
            kv_set(alert_key, "1")
            run = get_run(run_id) or {}
            _tg_post_text(
                f"⚠️ Reel stuck: run #{run_id} has failed to build {n}x in a row.\n\n"
                f"{(run.get('throughline') or '')[:200]}\n\n"
                f"Last error: {str(result.get('error', ''))[:300]}\n\n"
                f"Still retrying automatically — this is a heads-up, not a request "
                f"to do anything, unless it stays stuck.")
    return result


def _build_remake(old_reel_id, run_id, notes):
    """Rebuild run_id with owner notes (from /remake in Telegram), the direct
    analog of the command center's remake-suggestion box. make_narrated_reel
    always produces a fresh reel row (never overwrites) — same as the CC path
    — so the old one is marked 'superseded' here to keep it out of both the
    command center's default views and this worker's own candidate query."""
    from publishing.make_reel import make_narrated_reel
    from shared.db import get_run, update_reel

    dark, article_url = _carousel_mood(run_id)
    if not article_url:
        base = os.environ.get("SLIDE_SERVER_BASE_URL", "").rstrip("/")
        run = get_run(run_id) or {}
        article_url = f"{base}/a/{run.get('slug')}" if base and run.get("slug") else None

    log.info("remaking reel for run #%s (was reel #%s) with notes: %s",
              run_id, old_reel_id, notes)
    try:
        result = make_narrated_reel(run_id, dark=dark, article_url=article_url,
                                    mode=_worker_mode(), notes=notes)
    except Exception as e:
        log.exception("remake for run #%s raised", run_id)
        update_reel(old_reel_id, status="ready")  # don't strand it stuck mid-remake
        return {"ok": False, "error": str(e)}
    if result.get("ok"):
        log.info("remake: run #%s -> reel #%s (%s, %s beats, %sKB)", run_id,
                  result.get("reel_id"), result.get("kind"),
                  result.get("beats"), result.get("size_kb"))
        update_reel(old_reel_id, status="superseded")
        run = get_run(run_id) or {}
        _notify_reel_ready(result["reel_id"], run_id, run.get("throughline"),
                           result.get("kind"), notes=notes)
    else:
        log.warning("remake for run #%s did not build: %s", run_id, result)
        update_reel(old_reel_id, status="ready")  # revert — /remake can be retried
    return result


def _worth_telling(run_ids):
    """Of these published runs, the ones whose story needs a reel (engine/distribution/worth.py). Verdicts are kept, and at most three are asked afresh a pass."""
    from engine.distribution import worth
    from shared.db import get_run, kv_get
    out, fresh = [], 0
    for i in run_ids:
        known = worth.standing(kv_get(f"worth_run_{i}"))
        if known is None and fresh == 3:
            continue
        fresh += known is None
        try:
            if worth.run_verdict(get_run(i))[0]:
                out.append(i)
        except worth.BadAnswer as e:
            log.warning("run #%s not judged: %s", i, e)
        except worth.Unavailable as e:
            log.warning("no reels for now, stories cannot be judged: %s", e)
            break
    return out


def run_once():
    did_something = False

    remakes = _find_remake_candidates()
    if remakes:
        log.info("%d remake(s) requested: %s", len(remakes), [r["id"] for r in remakes])
        did_something = True
        for r in remakes:
            _build_remake(r["id"], r["run_id"], r.get("notes"))

    candidates = [c for c in _find_candidates() if not _parked(c["id"])]
    telling = set(_worth_telling([c["id"] for c in candidates]))
    candidates = [c for c in candidates if c["id"] in telling]
    if candidates:
        log.info("%d run(s) awaiting a reel: %s", len(candidates),
                  [c["id"] for c in candidates])
        did_something = True
        for c in candidates:
            _build_one(c["id"], c.get("slug"))

    # Long-form, when there is any. Runs LAST in the pass on purpose: a
    # 1,300-word script is about an hour of the same voice server every reel
    # needs, and the daily format is the one that must not slip. Occasional by
    # design — most passes find nothing here (Anil, 2026-09-11: "if we find
    # something substantial which needs a long video we do that").
    try:
        # Re-imported every pass rather than held from process start: this
        # service runs for days, and on 2026-09-13 a pass executing code from
        # before a fix clobbered a live render that was using the fixed code.
        import importlib

        import publishing.longform_build as _lb
        import publishing.longform_render as _lr
        importlib.reload(_lr)
        importlib.reload(_lb)
        render_pending = _lb.render_pending
        # Ask whether there IS work before starting the voice. render_pending()
        # is a no-op on most passes, and calling ensure_voice() ahead of it
        # would hold 4.7GB every ten minutes to render nothing — which is the
        # behaviour this change exists to remove.
        from shared.db import longform_queue
        if longform_queue(status="script_ok"):
            ensure_voice()
        for res in render_pending():
            did_something = True
            if res.get("ok"):
                log.info("long-form #%s staged for review: %s",
                         res["id"], res.get("url"))
            else:
                log.warning("long-form #%s did not stage: %s",
                            res["id"], res.get("error"))
                _tg_post_text(
                    f"⚠️ Long-form #{res['id']} did not stage for review.\n\n"
                    f"{str(res.get('error'))[:300]}\n\n"
                    f"The render is kept, so a retry does not re-narrate it. "
                    f"Next poll will try again.")
    except Exception:
        log.exception("long-form pass failed — reels are unaffected")

    if not did_something:
        log.info("nothing to build")
        release_voice()
        # Same idea as the voice: stop holding what is no longer needed. The
        # MP4 blob is how bytes cross from this VM to Railway's fileserver, and
        # a posted reel has a permalink — the transport is finished with it.
        try:
            from shared.db import release_posted_reel_bytes
            freed = release_posted_reel_bytes()
            if freed:
                log.info("released %d posted/killed reel blob(s) from the database",
                         freed)
        except Exception as e:                              # noqa: BLE001
            log.info("could not release reel blobs: %s", e)
        # Old stories lost their video; borrow Instagram's thumbnail so they keep an image.
        try:
            from publishing.poster_backfill import run as _poster_backfill
            _poster_backfill()
        except Exception as e:                              # noqa: BLE001
            log.info("poster backfill skipped: %s", e)


# The voice server holds 4.7GB — 39% of this box — and is idle almost all of the
# time. Measured 2026-09-15: stopping it frees 4.5GB, and a cold start is 24
# SECONDS. A render takes nine to seventy minutes, so the trade is not close.
#
# Anil: "the chatterbox can be turned into on demand na". It can, and the worker
# is the right owner: it is the only process that renders, so it is the only one
# that knows whether the voice is wanted. A systemd timer guessing at idleness
# would have to infer what this process already knows.
VOICE_UNIT = os.environ.get("CHATTERBOX_UNIT", "chatterbox")
# How long to wait for a voice server that nobody is starting. Long enough
# for one already up to answer, short enough not to stall a test.
SHORT_VOICE_WAIT = 6


def _voice_unit_state():
    """'active', 'inactive', or None when systemd cannot be asked."""
    try:
        out = subprocess.run(["systemctl", "is-active", VOICE_UNIT],
                             capture_output=True, text=True, timeout=10)
        return (out.stdout or "").strip() or None
    except Exception:                                       # noqa: BLE001
        return None


def ensure_voice():
    """Start the voice server if it is not running, and wait for it.

    Degrades to the old behaviour whenever systemd cannot be reached — a
    developer box running chatterbox by hand, or a host where this user cannot
    manage units. Never fatal: a voice server that will not start surfaces
    through the normal per-run voice_down path, which already exists and already
    parks the run.
    """
    state = _voice_unit_state()
    if state == "active":
        _wait_for_voice()
        return
    if state is None:
        # systemd cannot be asked — a dev box running chatterbox by hand, or a
        # test. NOTHING IS GOING TO START IT, so the long wait is pointless: it
        # exists for "systemd started it and the model is loading", which is not
        # this case. Waiting the full timeout here hung the reel-retry suite for
        # four minutes per build — a regression from this very function,
        # caught 2026-09-15 by the suite it broke.
        _wait_for_voice(timeout_s=SHORT_VOICE_WAIT)
        return
    log.info("voice server is %s — starting it for this pass", state)
    started = False
    try:
        r = subprocess.run(["sudo", "-n", "systemctl", "start", VOICE_UNIT],
                           capture_output=True, timeout=30, check=False)
        started = r.returncode == 0
        if not started:
            log.warning("could not start %s: %s", VOICE_UNIT,
                        (r.stderr or b"").decode("utf-8", "replace")[:120])
    except Exception as e:                                  # noqa: BLE001
        log.warning("could not start %s (%s) — continuing", VOICE_UNIT, e)

    # THE LONG WAIT IS ONLY FOR A SERVER THAT IS ACTUALLY COMING UP. It exists
    # because the Turbo model takes over a minute to load, so a start we just
    # issued deserves patience. A start that FAILED does not: nothing is
    # loading, and waiting four minutes for it stalls the caller for no reason.
    #
    # The first version of this waited the full timeout on every path and hung
    # the reel-retry suite for four minutes per build. A dev box reports the
    # unit 'inactive' rather than unknown, so it took the start branch, failed,
    # and waited anyway — which the suite caught and my own reading had not.
    if started:
        _wait_for_voice()
    elif not _voice_answers():
        # Could not start it and it is not already up by hand. There is nothing
        # to wait FOR, so do not: the per-run voice_down path reports it and
        # parks the run, which is both faster and more honest than a timeout.
        log.info("no voice server and none could be started — the run will "
                 "report voice_down")


def release_voice():
    """Stop the voice server when this pass had nothing to render.

    Only on an EMPTY pass, never after a render: two renders back to back would
    otherwise pay the cold start twice, and the whole point is that the cost is
    paid once per burst of work rather than once per job.
    """
    if _voice_unit_state() != "active":
        return
    try:
        subprocess.run(["sudo", "-n", "systemctl", "stop", VOICE_UNIT],
                       capture_output=True, timeout=30, check=False)
        log.info("nothing to build — released the voice server (frees ~4.5GB)")
    except Exception as e:                                  # noqa: BLE001
        log.info("could not stop %s: %s", VOICE_UNIT, e)


def _voice_answers(timeout_s=3):
    """One probe. True if a voice server is up right now."""
    import requests
    try:
        return requests.get("http://127.0.0.1:3901/health",
                            timeout=timeout_s).status_code == 200
    except Exception:                                       # noqa: BLE001
        return False


def _wait_for_voice(timeout_s=240):
    """Block until Chatterbox answers /health, or timeout_s elapses.

    Co-located deploys (systemd `After=`/`Wants=` on chatterbox.service) only
    guarantee start ORDER, not readiness — the Turbo model can take well over
    a minute to load (longer still on first boot, downloading weights). Without
    this, the worker's first pass burns through the entire backlog against a
    still-loading voice server: every run in that pass fails with voice_down
    and the whole backlog waits a full POLL_SECONDS for nothing. Seen exactly
    this on the first real deploy — 28 queued runs, 28 failures, model was
    still loading underneath. Bounded, not indefinite: a genuinely broken
    voice server should still surface via the normal per-run voice_down path
    rather than hang the process forever.
    """
    import requests
    deadline = time.time() + timeout_s
    waited = False
    while time.time() < deadline:
        try:
            if requests.get("http://127.0.0.1:3901/health", timeout=3).status_code == 200:
                if waited:
                    log.info("voice server ready")
                return
        except Exception:
            pass
        waited = True
        log.info("voice server not ready yet, waiting...")
        time.sleep(5)
    log.warning("voice server still not ready after %ds — proceeding anyway, "
                "individual runs will report voice_down if it's genuinely down", timeout_s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true",
                     help="run a single pass and exit (tests/manual runs)")
    args = ap.parse_args()

    # shared.db reads DATABASE_URL as a module-level constant at import time —
    # everything above this point must not import it. Neither var set means an
    # unconfigured box would silently write into ./thelivu.db — refuse to start
    # instead. DB_PATH (unset DATABASE_URL) is the documented scratch-test path
    # (docs/plans/README.md "test discipline"), so that's allowed through.
    if not os.environ.get("DATABASE_URL") and not os.environ.get("DB_PATH"):
        sys.exit("Neither DATABASE_URL nor DB_PATH set — refusing to start "
                 "(would default to ./thelivu.db)")
    if not os.environ.get("NVIDIA_API_KEY"):
        sys.exit("NVIDIA_API_KEY not set — reel script/illustration steps need it")
    if not (os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_DRAFT_CHAT_ID")):
        log.warning("TELEGRAM_BOT_TOKEN/TELEGRAM_DRAFT_CHAT_ID not set — reels will "
                    "build fine but won't be pushed to Telegram for review")

    # NOT ensure_voice() here. Startup used to block until the voice answered,
    # which was right when the server was always meant to be up: the first pass
    # would otherwise burn a whole backlog against a still-loading model. Now
    # that it is started on demand, waiting at boot would defeat the point —
    # the process would hold 4.7GB from the moment it starts, having been asked
    # to render nothing.
    if _voice_unit_state() == "active":
        _wait_for_voice()

    if args.once:
        run_once()
        return

    log.info("reel_worker starting, polling every %ds", POLL_SECONDS)
    while True:
        try:
            run_once()
        except Exception:
            log.exception("pass failed — will retry next poll")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
