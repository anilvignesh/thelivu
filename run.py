import os
import logging

# httpx logs every request URL at INFO, and Telegram bot URLs contain the bot
# token (api.telegram.org/bot<TOKEN>/...), so INFO leaked it into Railway logs.
for _noisy in ("httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

service = os.environ.get("RAILWAY_SERVICE_NAME", "thelivu")

if service == "thelivu-agent":
    from engine.agents.orchestrator import run_daily_cycle, process_recheck_requests, process_queued_carousels, cleanup_finished_carousels, send_cost_report, run_source_scout, run_story_scout, run_story_tracker, run_meta_synthesis, run_dig_advance, promote_dig, run_chief_of_staff, run_tech_steward, _cost_report_due
    import time, logging, sys, json
    from datetime import datetime, timezone, timedelta
    from shared.config import ANTHROPIC_API_KEY, APPROVAL_MODE, TELEGRAM_BOT_TOKEN, TELEGRAM_DRAFT_CHAT_ID, CHECK_INTERVAL_HOURS, REPO_ROOT, SLIDE_SERVER_BASE_URL, SLIDE_SERVER_PORT
    from shared.db import init_db, kv_get, kv_set, update_run, get_due_digs, _is_postgres
    from shared import quota, budget

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", stream=sys.stdout)
    log = logging.getLogger("orchestrator")

    if not ANTHROPIC_API_KEY:
        log.error("ANTHROPIC_API_KEY not set."); sys.exit(1)
    if APPROVAL_MODE == "telegram" and (not TELEGRAM_BOT_TOKEN or not TELEGRAM_DRAFT_CHAT_ID):
        log.error("APPROVAL_MODE=telegram but Telegram vars not set."); sys.exit(1)

    if SLIDE_SERVER_BASE_URL:
        from publishing.fileserver import start as start_fileserver
        start_fileserver(REPO_ROOT / "articles" / "slides", SLIDE_SERVER_PORT)
    else:
        log.info("SLIDE_SERVER_BASE_URL not set — slide images will fall back to Telegram's CDN URL.")

    from shared.db import (clear_stale_agents, clear_stale_topics,
                           clear_stale_runs, get_held_runs)
    init_db()
    clear_stale_agents()
    n = clear_stale_topics()
    if n:
        log.warning("Startup: reset %d stuck pending_topic(s) to queued", n)
    # A deploy restarts this process mid-spine; whatever run was in flight is
    # orphaned. Park it visibly instead of leaving it in 'writing' forever.
    orphans = clear_stale_runs()
    if orphans:
        log.warning("Startup: parked %d run(s) orphaned by a restart: %s",
                    len(orphans), orphans)
        try:
            from engine.agents.orchestrator import _notify_card
            _notify_card(
                "⚠️", f"{len(orphans)} run(s) orphaned by an engine restart",
                body=("A deploy or crash interrupted them mid-spine. They are parked as "
                      "needs_attention rather than re-run, because there is no resume and "
                      "recovery costs the whole spine again — that is your call. "
                      f"Runs: {', '.join('#' + str(i) for i in orphans)}"),
            )
        except Exception:
            log.exception("Could not notify about orphaned runs")
    log.info("Thelivu agent starting | Approval: %s | Interval: %dh", APPROVAL_MODE, CHECK_INTERVAL_HOURS)

    _cost_report_sent_date = None

    from shared.db import pop_next_topic

    # Seed the RSS timer from the last completed cycle so a redeploy doesn't
    # immediately run a fresh (token-spending) cycle — every push was
    # triggering one because this lived only in process memory.
    _last_rss_run = None
    try:
        _seed = kv_get("last_cycle_at")
        if _seed:
            _last_rss_run = datetime.fromisoformat(_seed)
    except Exception:
        pass
    _breaker_logged_at = None  # throttle the "paused" log to twice an hour
    _budget_logged_at = None   # same throttle for the spend cap
    _news_cycle_logged_at = None  # same throttle for the news-cycle attended hold
    TOPIC_POLL_SECONDS = 120  # check for owner topics every 2 minutes

    # How long a FAILED rss cycle waits before retrying. The full interval would
    # be too long for a blip; retrying immediately is what produced the 2026-07-21
    # crash loop, because _last_rss_run was only stamped on success.
    RSS_RETRY_MINUTES = 30


    def _tg_notify(text):
        """Send a plain-text notification to the draft chat from run.py.

        Delegates to shared.notify, which chunks rather than truncating. This
        used to cut at 4096 characters — and the health digest, which is the
        longest thing it sends, is precisely the message whose tail matters."""
        from shared.notify import send
        send(text)

    # A persistent failure must be reported once, not once per retry. The
    # Instagram token expired on 2026-09-10 and the sync retries about every two
    # minutes, so the owner's phone took an identical alert every two minutes for
    # hours. That is worse than silence: a hundred identical alerts train you to
    # swipe alerts away, and the next one that matters gets swiped with them.
    _SWEEP_REMIND_AFTER = timedelta(hours=6)

    def _sweep_signature(exc):
        """What makes two failures 'the same'. Digits are stripped because the
        expired-token message embeds a live clock — "The current time is ..." —
        so every retry looked like a brand new error."""
        import re as _re
        return _re.sub(r"\d+", "#", f"{type(exc).__name__}:{exc}")[:200]

    def _sweep_failed(what, exc):
        """A sweep that raised must leave a row, not just a Railway log line.

        Every sweep in this loop is wrapped in `try/except: log.error(...)`, which
        is correct — one broken sweep must not take the tick down. But the owner
        never reads Railway logs, so a sweep that raises every week is invisible
        from the dashboard and looks exactly like a sweep that had nothing to do.

        Repeats of the SAME failure are counted, not re-sent, and a reminder goes
        out at most every six hours carrying the count — which is more useful
        than the first alert was, because "failing for 6 hours, 180 times" is the
        thing worth knowing.
        """
        sig = _sweep_signature(exc)
        state_key = f"sweep_fail_{what.replace(' ', '_').lower()}"
        try:
            raw = kv_get(state_key) or ""
            prev_sig, first_iso, last_iso, count = "", "", "", 0
            if raw:
                parts = raw.split("|", 3)
                if len(parts) == 4:
                    prev_sig, first_iso, last_iso, cnt = parts
                    count = int(cnt or 0)
            now = datetime.now(timezone.utc)

            if prev_sig != sig:
                first_iso, count = now.isoformat(), 0      # a genuinely new failure
            count += 1

            due = True
            if prev_sig == sig and last_iso:
                try:
                    due = now - datetime.fromisoformat(last_iso) >= _SWEEP_REMIND_AFTER
                except Exception:
                    due = True

            if due:
                since = ""
                if count > 1 and first_iso:
                    try:
                        mins = int((now - datetime.fromisoformat(first_iso)).total_seconds() // 60)
                        since = (f"\nThis has now failed <b>{count} times</b> over "
                                 f"{mins // 60}h {mins % 60}m — it is not transient.")
                    except Exception:
                        since = f"\nThis has now failed {count} times."
                from engine.agents.orchestrator import _notify
                _notify(f"⚠️ {what} failed: {exc}{since}\n"
                        f"The tick carried on; the sweep will be retried on its normal "
                        f"cadence. Railway logs have the traceback.")
                last_iso = now.isoformat()

            kv_set(state_key, f"{sig}|{first_iso}|{last_iso}|{count}")
        except Exception as e:
            log.warning("Could not report the %s failure: %s", what, e)

    def _sweep_recovered(what):
        """Clear a sweep's failure state, and say so if it had been failing.

        Without this a fixed problem is silent, and the owner has no way to tell
        'I fixed it' from 'the alert cooldown has not expired yet'."""
        state_key = f"sweep_fail_{what.replace(' ', '_').lower()}"
        try:
            raw = kv_get(state_key) or ""
            if not raw:
                return
            kv_set(state_key, "")
            count = int(raw.split("|", 3)[3] or 0) if raw.count("|") == 3 else 0
            if count > 1:
                from engine.agents.orchestrator import _notify
                _notify(f"✅ {what} is working again after {count} failed attempts.")
        except Exception as e:
            log.warning("Could not clear the %s failure state: %s", what, e)

    while True:
        now_utc = datetime.now(timezone.utc)
        today = now_utc.date()

        # Global kill switch (2026-08-30) — Anil: "pause thelivu". Broader than
        # /pauseposting (which only stops the final Instagram/YouTube post):
        # this skips the ENTIRE tick body — no news cycles, no belief desk, no
        # autopost, no scouts, nothing — via one `continue` right here, before
        # anything below can run. The web server and Telegram bot are separate
        # processes/threads and stay up regardless, so the site stays live and
        # /resume still works. Toggle: /pause, /resume in Telegram.
        if kv_get("engine_paused"):
            time.sleep(TOPIC_POLL_SECONDS)
            continue

        # Daily cost report — time configurable via /setcost HH:MM (kv: cost_report_utc)
        if _cost_report_due(now_utc) and _cost_report_sent_date != today:
            try:
                send_cost_report()
                _cost_report_sent_date = today
            except Exception as e:
                log.error("Cost report failed: %s", e)

        # ── Work that needs no model ──────────────────────────────────────────
        # Deliberately ABOVE the quota breaker: when the APIs run dry the
        # publishing surface must stay alive. Anil can still approve drafts and
        # post carousels from Telegram/the dashboard with no model reachable.

        # Delete rendered slide files for carousels that finished (posted/killed/failed) —
        # keeps the volume from filling up with images nobody needs anymore.
        try:
            cleanup_finished_carousels()
        except Exception as e:
            log.error("Carousel file cleanup failed: %s", e, exc_info=True)

        # Auto-recheck held stories older than 3 days (once per day). Capped at
        # 3/day: a recheck is a full spine run, and with a 50-run held backlog
        # the uncapped version would queue a multi-day token wave the moment
        # credit returns. Oldest-first, so the whole backlog still drains.
        try:
            last_auto = kv_get("last_auto_recheck_at")
            auto_due = (not last_auto) or (now_utc - datetime.fromisoformat(last_auto)).total_seconds() >= 20 * 3600
            if auto_due:
                kv_set("last_auto_recheck_at", now_utc.isoformat())
                stale = get_held_runs(older_than_days=3, limit=3)
                for run in stale:
                    update_run(run["id"], status="recheck_requested")
                    log.info("Auto-queued recheck for held run #%d (>3 days untouched)", run["id"])
                if stale:
                    log.info("Auto-recheck: queued %d held story/stories", len(stale))
        except Exception as e:
            log.error("Auto-recheck failed: %s", e)

        # Instagram insights — snapshot reach/views/likes into our own tables.
        #
        # ABOVE the breaker and the budget governor on purpose, and it belongs
        # there: this is HTTP against Meta, not a model call, so it costs nothing
        # and records no token_usage. Parking it with the model stages would
        # punch holes in the history on exactly the busiest days — and the
        # history is the point, because the API keeps two days of account reach
        # and no follower history at all. If we don't write it down, nobody has
        # it. See docs/reach-analytics.md.
        # Keep the Instagram token alive BEFORE anything tries to use it.
        # Meta's long-lived tokens last 60 days and nothing here refreshed them,
        # so one expired on 2026-09-10 and took every Instagram path down until
        # a human re-issued it. Refreshing needs a token that is still valid, so
        # this runs at the 30-day half-life — a 30-day margin in which many
        # attempts can fail harmlessly. Cheap: one HTTP call, and only when due.
        try:
            from engine.agents.ig_token import refresh, refresh_due
            due, why = refresh_due()
            if due:
                result = refresh()
                log.info("IG token refresh: %s (%s)", result, why)
                if result.startswith("refresh"):
                    # "refreshed;" is success — anything else starting "refresh"
                    # is a rejection or a failed request, and an expiry here has
                    # no automated recovery.
                    if not result.startswith("refreshed"):
                        _sweep_failed("Instagram token refresh", RuntimeError(result))
                    else:
                        _sweep_recovered("Instagram token refresh")
        except Exception as e:
            log.error("IG token refresh failed: %s", e, exc_info=True)
            _sweep_failed("Instagram token refresh", e)

        # Long-form gate 2, the Railway half. The video is already on YouTube,
        # unlisted, uploaded by the worker box at render time — this only flips
        # it public once Anil has watched it and tapped Post. One small HTTP
        # call, no bytes, which is exactly why it lives here: the box with the
        # video has no posting credentials and never will.
        try:
            from publishing.longform_build import publish_approved
            result = publish_approved()
            if result:
                log.info("Long-form publish: %s", result)
                _sweep_recovered("Long-form publish")
        except Exception as e:
            log.error("Long-form publish failed: %s", e, exc_info=True)
            _sweep_failed("Long-form publish", e)

        try:
            from engine.agents.ig_insights import run_ig_sync, sync_due
            forced_ig = kv_get("force_ig_sync")
            if forced_ig:
                kv_set("force_ig_sync", "")
            if forced_ig or sync_due(now_utc):
                log.info("Instagram sync: %s", run_ig_sync())
                _sweep_recovered("Instagram sync")
        except Exception as e:
            log.error("Instagram sync failed: %s", e, exc_info=True)
            _sweep_failed("Instagram sync", e)

        # Same reasoning as the Instagram sync above, same place in the tick
        # (above the budget governor — HTTP against Google, not a model call,
        # costs nothing and must never be parked with the paid stages). Added
        # 2026-08-17 for the command centre's YouTube reach view.
        try:
            from engine.agents.yt_insights import run_yt_sync, sync_due as yt_sync_due
            forced_yt = kv_get("force_yt_sync")
            if forced_yt:
                kv_set("force_yt_sync", "")
            if forced_yt or yt_sync_due(now_utc):
                log.info("YouTube sync: %s", run_yt_sync())
                _sweep_recovered("YouTube sync")
        except Exception as e:
            log.error("YouTube sync failed: %s", e, exc_info=True)
            _sweep_failed("YouTube sync", e)

        # THE DAILY HEALTH DIGEST. Above the budget governor with the others,
        # and for a stronger version of the same reason: it makes no model call
        # at all, and the day the engine parks at its cap is exactly the day a
        # silent component most needs reporting.
        #
        # Added 2026-09-14 (Anil: "Let's get this into a proper commercial grade
        # system"). The two checks below it were each written after one incident
        # to watch one thing — model_health is still NVIDIA-only, so it was
        # watching a provider we had already moved off while the digger's reader
        # 429'd into a fallback beside it. This asks the general question
        # instead: is each component still producing what it exists to produce.
        #
        # Sent only when something is wrong, or once a day regardless so that
        # silence never becomes ambiguous — a digest that stops arriving must be
        # distinguishable from a system with nothing to say.
        try:
            from shared.health import digest, BROKEN, UNKNOWN
            last = kv_get("health_digest_sent_on") or ""
            today = now_utc.date().isoformat()
            text, worst = digest(include_models=False)
            if worst in (BROKEN, UNKNOWN) or last != today:
                _tg_notify("Thelivu health\n\n" + text)
                kv_set("health_digest_sent_on", today)
            log.info("Health: %s", text.splitlines()[0])
        except Exception as e:
            log.error("Health digest failed: %s", e, exc_info=True)

        # Same placement, same reasoning: free NVIDIA HTTP, not a paid model
        # call, must stay above the budget governor so it keeps watching on
        # exactly the days the paid stages are busiest. Added 2026-08-18 —
        # the proactive half of what the reel-worker stuck-alert (2026-08-17)
        # only caught reactively, after a real render had already failed.
        try:
            from engine.agents.model_health import run_health_check, sync_due as health_sync_due
            forced_health = kv_get("force_model_health_check")
            if forced_health:
                kv_set("force_model_health_check", "")
            if forced_health or health_sync_due(now_utc):
                log.info("Model health: %s", run_health_check())
        except Exception as e:
            log.error("Model health check failed: %s", e, exc_info=True)
            _sweep_failed("Model health check", e)

        # Same placement, same reasoning as model_health.py above — free HTTP
        # checks, not paid model calls. Added 2026-09-02 after the Cloudflare
        # illustration fallback was found to have been silently 100% broken
        # since it shipped: it's only ever invoked when FLUX has ALREADY
        # failed, so nothing surfaced its own failure until both providers
        # were down at once. This tests each provider independently, on its
        # own schedule, so a broken fallback is caught within hours, not
        # discovered days later when it was actually needed.
        try:
            from engine.agents.illustration_health import run_health_check as run_illustration_check, sync_due as illustration_sync_due
            forced_illustration = kv_get("force_illustration_health_check")
            if forced_illustration:
                kv_set("force_illustration_health_check", "")
            if forced_illustration or illustration_sync_due(now_utc):
                log.info("Illustration health: %s", run_illustration_check())
        except Exception as e:
            log.error("Illustration health check failed: %s", e, exc_info=True)
            _sweep_failed("Illustration health check", e)

        # Same placement, same reasoning as the two checks above. Added
        # 2026-09-06 (Anil: "are all the apis working? that is a check we
        # should run periodically") — model_health.py/illustration_health.py
        # only ever covered NVIDIA/illustration; everything else (Claude,
        # Gemini, Telegram, Instagram, YouTube) had no proactive check at
        # all. A manual sweep the same day found the YouTube refresh token
        # already silently expired — exactly the class of gap this closes.
        try:
            from engine.agents.api_health import run_health_check as run_api_check, sync_due as api_sync_due
            forced_api = kv_get("force_api_health_check")
            if forced_api:
                kv_set("force_api_health_check", "")
            if forced_api or api_sync_due(now_utc):
                log.info("API health: %s", run_api_check())
        except Exception as e:
            log.error("API health check failed: %s", e, exc_info=True)
            _sweep_failed("API health check", e)

        # Autonomy grant, 2026-08-16, made permanent AND extended 2026-08-29
        # (Anil, explicit): publish + post without a human tap for every run
        # that clears normal editorial review — no legal/defamation carve-out
        # left. Telegram still gets a heads-up per run; Anil's own stated
        # fallback is deleting anything he judges unnecessary after the fact.
        # See engine/distribution/sweep.py docstring before touching this — it
        # also carries the incident note for the duplicate-post bug caught
        # same-day as the original grant.
        #
        # ABOVE the breaker and budget governor (moved 2026-08-24 — was below
        # both, so the whole sweep silently stopped firing for hours every day
        # the moment the budget cap tripped, contradicting this very section's
        # own "publishing must stay alive" premise). Verified model-free:
        # publish_run / post_carousel_run / post_reel_run / recommend_now are
        # all DB writes + Graph/YouTube HTTP, no LLM call anywhere in the path
        # — same class of thing as the IG/YouTube sync blocks above.
        #
        # NEW guard, 2026-09-07 (Anil, explicit): "make sure if any api
        # failures are detected, the publish gets blocked" — scoped to the
        # content APIs specifically (Claude/Gemini/NVIDIA), not the budget cap
        # above. This is a different concern from the 2026-08-24 fix: that
        # fix was "don't let a $ cap or a dry provider stop shipping content
        # that's already safely drafted and approved." This is "don't ship
        # anything new right after the APIs that DRAFTED/VERIFIED/ILLUSTRATED
        # it were themselves failing" — a defence-in-depth call after the
        # 2026-09-02 bad-publish incident, not a claim that publish_run itself
        # calls a model. Telegram/Instagram/YouTube posting failures do NOT
        # gate this — those already fail/retry on their own (see gotcha #10 in
        # docs/HANDOFF.md); only the content-generation side does.
        try:
            from engine.distribution.sweep import run_autopublish_sweep
            from engine.agents.model_health import LAST_RESULT_KEY as _NVIDIA_HEALTH_KEY
            _content_api_issue = quota.is_blocked()
            if not _content_api_issue:
                _nvidia_summary = kv_get(_NVIDIA_HEALTH_KEY) or ""
                if "FAIL" in _nvidia_summary:
                    _content_api_issue = f"NVIDIA unhealthy per last health check: {_nvidia_summary}"
            if _content_api_issue:
                log.warning("Autopublish sweep held — content API issue: %s", _content_api_issue)
            else:
                run_autopublish_sweep()
        except Exception as e:
            log.error("Autopublish sweep failed: %s", e, exc_info=True)
            _sweep_failed("Autopublish sweep", e)

        # YouTube backfill (2026-08-16): catch up the reels that were already
        # posted to Instagram before YouTube existed as a target, 2/day, oldest
        # first — a pure distribution catch-up, not a new editorial decision (see
        # engine/distribution/sweep.py). Separate from the block above on purpose.
        # Same "no model" reasoning — moved up alongside it 2026-08-24.
        try:
            from engine.distribution.sweep import run_youtube_backfill_sweep
            run_youtube_backfill_sweep()
        except Exception as e:
            log.error("YouTube backfill sweep failed: %s", e, exc_info=True)
            _sweep_failed("YouTube backfill sweep", e)

        # Reel-remake backlog — one promotion per day. Added 2026-09-07, Anil:
        # "can you remake and republish [the failed reels] in the coming
        # days?" Same "no model" placement as the sweeps above: this only
        # flips a reels.status to 'remake_requested' (a plain DB write) — the
        # actual rebuild happens on the Oracle VM's reel_worker.py, which
        # already polls for exactly that status and does the real work
        # (publishing/reel_worker.py's existing /remake mechanism, normally
        # triggered by a human's Telegram command; this just triggers it
        # programmatically). Deliberately paced at one/day rather than
        # promoting the whole backlog at once — these are old, already-
        # rejected-or-held reels, and dumping all of them on the worker in one
        # pass would (a) burn a lot of NVIDIA/illustration + Chatterbox
        # compute in one burst and (b) flood Anil's Telegram with a dozen
        # review cards at once. TRIAL_START (engine/distribution/sweep.py)
        # already guarantees none of these can autopublish — they're all
        # pre-trial parent runs — so posting stays entirely on Anil's own tap
        # regardless of this cadence; this only paces how fast they become
        # reviewable, not how fast they'd go live.
        try:
            last_promo = kv_get("last_reel_remake_promo_at")
            if not last_promo or (now_utc - datetime.fromisoformat(last_promo)).total_seconds() >= 24 * 3600:
                backlog_raw = kv_get("reel_remake_backlog")
                backlog = json.loads(backlog_raw) if backlog_raw else []
                if backlog:
                    item = backlog.pop(0)
                    from shared.db import _conn
                    conn = _conn()
                    try:
                        cur = conn.cursor()
                        ph = "%s" if _is_postgres() else "?"
                        cur.execute(
                            f"UPDATE reels SET status = 'remake_requested', notes = {ph} WHERE id = {ph}",
                            (item.get("note"), item["reel_id"]))
                        conn.commit()
                    finally:
                        conn.close()
                    # Stamp BEFORE writing the trimmed backlog back — same
                    # retry-storm rule as every other daily sweep here: if
                    # anything below this line throws, the next tick must not
                    # re-promote the same item a second time.
                    kv_set("last_reel_remake_promo_at", now_utc.isoformat())
                    kv_set("reel_remake_backlog", json.dumps(backlog))
                    log.info("Reel remake: promoted reel #%s (run %s), %d left in backlog",
                             item["reel_id"], item.get("run_id"), len(backlog))
        except Exception as e:
            log.error("Reel remake backlog promotion failed: %s", e, exc_info=True)
            _sweep_failed("Reel remake backlog promotion", e)

        # ── Quota breaker ─────────────────────────────────────────────────────
        # Both providers ran dry on 2026-07-21 and the tick spent 22 hours
        # crashing on a 429 every 2 minutes. While the breaker is open we skip
        # every model stage instead. It auto-expires (60 min) so a top-up or a
        # midnight quota reset recovers on its own. There is deliberately NO
        # fallback to another engine — the work parks and Anil runs the cycle
        # attended. See docs/attended-mode.md.
        try:
            blocked_reason = quota.is_blocked()
        except Exception as e:
            log.warning("Breaker check failed (assuming clear): %s", e)
            blocked_reason = None

        if blocked_reason:
            if _breaker_logged_at is None or (now_utc - _breaker_logged_at).total_seconds() >= 1800:
                _breaker_logged_at = now_utc
                until = quota.blocked_until()
                log.warning("LLM stages paused — %s (retrying after %s)",
                            blocked_reason, until.strftime("%H:%M UTC") if until else "expiry")
            time.sleep(TOPIC_POLL_SECONDS)
            continue
        _breaker_logged_at = None

        # ── Budget governor ───────────────────────────────────────────────────
        # Spend cap for the UTC day. Sits BELOW the breaker (a dry provider takes
        # precedence — its `continue` already covers that case) and ABOVE every
        # model stage, mirroring the breaker's shape: the non-model work above
        # has already run, so publishing and approvals stay alive at the cap.
        # Self-expiring — daily_spend_usd() only counts today, so midnight UTC
        # releases it with no timer to manage.
        try:
            over = budget.is_over_budget()
        except Exception as e:
            # Never let a cost-query blip halt the engine — that would be the
            # governor causing the outage it exists to prevent.
            log.warning("Budget check failed (assuming under): %s", e)
            over = None

        if over:
            spent, cap = over
            reserve = budget.reserve_usd(cap)
            if _budget_logged_at is None or (now_utc - _budget_logged_at).total_seconds() >= 1800:
                _budget_logged_at = now_utc
                log.warning("Model stages paused — $%.4f spent of the $%.2f cap, "
                            "leaving less than the $%.2f reserve a cycle needs. "
                            "Resumes at midnight UTC.", spent, cap, reserve)
            # One Telegram alert per day, the first time the cap trips.
            try:
                if kv_get("last_budget_alert_at") != today.isoformat():
                    kv_set("last_budget_alert_at", today.isoformat())
                    # Name the reserve. Parking at $0.66 of a $1.00 cap looks like
                    # a bug if the message only mentions the cap, and the owner
                    # would reasonably go looking for one.
                    _tg_notify(
                        f"💰 Daily budget: ~${spent:.2f} spent of the ${cap:.2f} cap.\n"
                        f"Model stages are parked — what's left is under the "
                        f"${reserve:.2f} a cycle typically needs, and starting one "
                        f"anyway is how the cap gets overrun.\n"
                        f"Publishing and approvals still work. Engine resumes at "
                        f"midnight UTC. Change the cap with /setbudget <usd> or in "
                        f"the command center."
                    )
            except Exception as e:
                log.warning("Budget alert failed: %s", e)
            time.sleep(TOPIC_POLL_SECONDS)
            continue
        _budget_logged_at = None

        # Belief desks — take one approved belief to the human gate on its turn,
        # or when signalled. The cycle does its own budget and queue checks and
        # returns the reason it did nothing, so a quiet desk is explicable.
        #
        # FIRST thing in the tick, before any other model-costing sweep — not
        # just before the RSS block. The 2026-08-08 fix (docs/alternating-desks.md)
        # only moved this ahead of run_daily_cycle(), on the theory that the RSS
        # cycle was the thing spending the cap before belief got a look. It
        # wasn't the whole story: process_recheck_requests() and
        # process_queued_carousels() run unconditionally on every single tick
        # (whenever Anil has something queued, which is often), and the weekly/
        # monthly scout + chief-of-staff's daily sweep all used to sit between
        # here and the belief block too — any one of them spending past the
        # $0.55-of-cap headroom before belief's own turn reproduces the exact
        # standdown the Aug-8 fix was meant to fix. Confirmed via token_usage:
        # real spend was landing at 00:00:44 UTC, and the belief desk went 12
        # days straight without a single run despite `cycle_due()` correctly
        # returning True the whole time. Moving the whole belief section here —
        # ahead of literally everything else that spends money — is the only
        # place "first crack at a fresh $0.00 cap" is actually true.
        # RETIRED 2026-09-08 (Anil: "lets kill the other desk, thelivu only needs the
        # single desk, news" / "we will merge the other one to didyouknow shorts").
        # Everyone Knows and Turns Out move to the did_you_know Shorts channel
        # (~/trend-shorts), which is already the myth-and-fact format; Thelivu goes
        # back to being one thing — accountability journalism.
        #
        # Gated rather than deleted, deliberately. The desks reach 79 call sites across
        # run.py, orchestrator.py, make_reel.py and skill_runner.py plus an 11-file
        # engine/desks/ek/ subsystem, and ripping that out in one pass is how the NEWS
        # path breaks quietly. This stops all belief spend immediately and reversibly;
        # the code and the 19 finished pieces stay until removal is done as its own
        # careful change. Clear with kv_set("belief_desks_retired", "") to undo.
        if kv_get("belief_desks_retired"):
            _belief_note = "retired"
        else:
            _belief_note = None
        try:
            if _belief_note:
                pass
            elif kv_get("force_belief_scout"):
                kv_set("force_belief_scout", "")
                log.info("Belief scout signalled")
                from engine.desks.ek.scout import run_belief_scout
                run_belief_scout()
        except Exception as e:
            log.error("Belief scout (manual) failed: %s", e, exc_info=True)
            _sweep_failed("Belief scout", e)

        # Belief desks — weekly scout, so the queue is never empty when Anil is.
        # Retired 2026-09-08 — see the note on the manual scout above.
        try:
            last_bs = None if _belief_note else kv_get("last_belief_scout_at")
            if _belief_note:
                pass                # retired — see the note on the manual scout above
            elif not last_bs:
                # First sight: RUN it. This branch used to stamp and return, which
                # deferred the very first scout run by a full week AND wrote a
                # timestamp indistinguishable from a successful one — the command
                # centre read "last scout 04 Aug" when the honest answer was
                # "never". Four days of an empty queue were blamed on the scout's
                # output before anyone looked at the stamp. A weekly sweep that has
                # never run IS due, and kv persists across deploys, so this fires
                # exactly once in the life of the key.
                log.info("Belief scout has never run — running it now")
                kv_set("last_belief_scout_at", now_utc.isoformat())
                from engine.desks.ek.scout import run_belief_scout
                run_belief_scout()
            elif (now_utc - datetime.fromisoformat(last_bs)).days >= 7:
                # Stamp BEFORE running — same retry-storm rule as the sweeps above.
                kv_set("last_belief_scout_at", now_utc.isoformat())
                from engine.desks.ek.scout import run_belief_scout
                run_belief_scout()
        except Exception as e:
            log.error("Belief scout (weekly) failed: %s", e, exc_info=True)
            _sweep_failed("Belief scout", e)

        if not _belief_note:
            try:
                from engine.desks.ek.scout import cycle_due, run_belief_cycle
                forced = kv_get("force_belief_run")
                if forced:
                    kv_set("force_belief_run", "")
                if forced or cycle_due(now_utc):
                    log.info("Belief cycle: %s", run_belief_cycle())
            except Exception as e:
                log.error("Belief cycle failed: %s", e, exc_info=True)

        # News-cycle attended hold (2026-09-07, Anil's explicit ask: "run
        # everything other than the desks in attending mode. The whole desk
        # and publishing, let's resume them.") — separate from the quota
        # breaker above, which already ran and would have `continue`d before
        # reaching here if it were open. This gate covers only the main
        # investigative pipeline below: source/story scouts, meta-synthesis,
        # rechecks, carousel composition (Claude writes the slide text —
        # this is a model call, not just DB/HTTP), digs, chief-of-staff,
        # tech-steward, and the owner-topic/RSS cycle. The belief desks above
        # this point and the publish/autopost sweeps below are unaffected —
        # see shared/quota.py's news-cycle-hold section for the full reasoning.
        _news_cycle_reason = quota.is_news_cycle_held()
        if _news_cycle_reason:
            if _news_cycle_logged_at is None or (now_utc - _news_cycle_logged_at).total_seconds() >= 1800:
                _news_cycle_logged_at = now_utc
                log.info("News cycle held (attended mode): %s", _news_cycle_reason)
        else:
            _news_cycle_logged_at = None

            # Weekly: source scout + story scout + story tracker
            try:
                last_scout = kv_get("last_scout_at")
                if not last_scout:
                    kv_set("last_scout_at", now_utc.isoformat())
                    log.info("Weekly jobs scheduled for 7 days from now.")
                elif (now_utc - datetime.fromisoformat(last_scout)).days >= 7:
                    # Stamp BEFORE running so a mid-way failure can't retry-storm
                    # (re-posting source proposals + re-calling models every 2 min).
                    kv_set("last_scout_at", now_utc.isoformat())
                    run_source_scout()
                    run_story_scout()
                    run_story_tracker()
            except Exception as e:
                log.error("Weekly jobs failed: %s", e)

            # Monthly: meta-synthesis
            try:
                last_meta = kv_get("last_meta_at")
                if not last_meta:
                    kv_set("last_meta_at", now_utc.isoformat())
                elif (now_utc - datetime.fromisoformat(last_meta)).days >= 30:
                    kv_set("last_meta_at", now_utc.isoformat())
                    run_meta_synthesis()
            except Exception as e:
                log.error("Meta-synthesis failed: %s", e)

            # Owner /recheck requests — pick up promptly (cheap when none pending).
            try:
                process_recheck_requests()
            except Exception as e:
                log.error("Recheck processing failed: %s", e, exc_info=True)

            # Carousels queued by an article approval — compose + render + send for review.
            # Paused 2026-09-08 (Anil: "for the time being, lets pause the carousels").
            # carousel-composer routes to google/gemma-4-31b-it on NVIDIA's free tier,
            # and that model stopped answering: measured 50s timeout, a 300s timeout and
            # a 504 in one day, while nemotron-3.5-lightning on the SAME endpoint replied
            # in 9.1s — so it is that model, not the endpoint. Composing would hang the
            # tick for minutes per carousel and produce nothing.
            #
            # A queued carousel is NOT dropped: it stays 'queued' and composes whenever
            # this is cleared, so nothing is lost by leaving the pause on. Clear with
            # kv_set("carousels_paused", "") once the model is answering again or
            # carousel-composer is pointed at one that does.
            try:
                if kv_get("carousels_paused"):
                    pass
                else:
                    process_queued_carousels()
            except Exception as e:
                log.error("Carousel processing failed: %s", e, exc_info=True)

            # Manual source scout signal (/scoutnow)
            try:
                if kv_get("force_scout_run"):
                    kv_set("force_scout_run", "")
                    log.info("Force scout run signalled — running source scout now")
                    run_source_scout()
            except Exception as e:
                log.error("Forced scout run failed: %s", e)

            # Manual story-tracker signal (command center "Run now")
            try:
                if kv_get("force_tracker_run"):
                    kv_set("force_tracker_run", "")
                    log.info("Force story-tracker signalled")
                    run_story_tracker()
            except Exception as e:
                log.error("Forced tracker run failed: %s", e)

            # Manual meta-synthesis signal (command center "Run now")
            try:
                if kv_get("force_meta_run"):
                    kv_set("force_meta_run", "")
                    log.info("Force meta-synthesis signalled")
                    run_meta_synthesis()
            except Exception as e:
                log.error("Forced meta run failed: %s", e)

            # Targeted dig signal (/dig [theme]) — story-scout on that theme now
            try:
                dig_theme = kv_get("dig_request")
                if dig_theme:
                    kv_set("dig_request", "")
                    # `*` is the bot's "no theme given" sentinel — it has to be non-empty to
                    # get past the `if` above, and maps back to no hint so the scout picks
                    # the ripest watchlist theme itself.
                    hint = None if dig_theme.strip() == "*" else dig_theme
                    log.info("Dig signalled — running story scout: %s",
                             hint or "(scout picks from the watchlist)")
                    run_story_scout(theme_hint=hint)
            except Exception as e:
                log.error("Targeted dig failed: %s", e)

            # Persistent dig — manual advance signal (dashboard/bot button)
            try:
                adv_id = kv_get("advance_dig_id")
                if adv_id:
                    kv_set("advance_dig_id", "")
                    log.info("Advancing dig #%s (signalled)", adv_id)
                    run_dig_advance(int(adv_id))
            except Exception as e:
                log.error("Manual dig advance failed: %s", e)

            # Persistent dig — manual promote signal (dashboard/bot button)
            try:
                promo_id = kv_get("promote_dig_id")
                if promo_id:
                    kv_set("promote_dig_id", "")
                    log.info("Promoting dig #%s (signalled)", promo_id)
                    promote_dig(int(promo_id))
            except Exception as e:
                log.error("Manual dig promote failed: %s", e)

            # Persistent digs — daily auto-advance of due threads (next_action_at passed).
            # One per tick to keep model cost bounded; the rest wait for the next tick.
            try:
                last_dig = kv_get("last_dig_sweep_at")
                dig_due = (not last_dig) or (now_utc - datetime.fromisoformat(last_dig)).total_seconds() >= 6 * 3600
                if dig_due:
                    due = get_due_digs(limit=1)
                    if due:
                        kv_set("last_dig_sweep_at", now_utc.isoformat())
                        log.info("Auto-advancing due dig #%s", due[0]["id"])
                        run_dig_advance(due[0]["id"])
            except Exception as e:
                log.error("Auto dig advance failed: %s", e)

            # The scout's verify job — daily. Checks every active source is
            # still reading and reports the ones that are not.
            #
            # DAILY, not hourly, and not per cycle: this re-fetches every index,
            # which is a request to each government server we depend on. The
            # failure it catches took weeks to appear and will keep until
            # tomorrow. It never deactivates anything — see engine/digger/scout.py.
            try:
                last_scout_check = kv_get("last_digger_scout_at")
                scout_due = ((not last_scout_check) or
                             (now_utc - datetime.fromisoformat(last_scout_check))
                             .total_seconds() >= 24 * 3600)
                if scout_due:
                    from engine.digger.scout import run_scout_cycle
                    log.info("Scout: verifying every active source")
                    run_scout_cycle()
            except Exception as e:
                log.error("Scout verify failed: %s", e)

            # Chief of staff — manual signal (dashboard/bot "Run now").
            try:
                if kv_get("run_chief_of_staff"):
                    kv_set("run_chief_of_staff", "")
                    log.info("Chief-of-staff sweep signalled")
                    run_chief_of_staff()
            except Exception as e:
                log.error("Chief-of-staff (manual) failed: %s", e)

            # Chief of staff — daily proactive backlog sweep.
            try:
                last_cos = kv_get("last_cos_at")
                cos_due = (not last_cos) or (now_utc - datetime.fromisoformat(last_cos)).total_seconds() >= 24 * 3600
                if cos_due:
                    # Stamp BEFORE running so a mid-way failure can't retry-storm the
                    # sweep (and its web-search cost) every 2 min. run_chief_of_staff
                    # re-stamps on success.
                    kv_set("last_cos_at", now_utc.isoformat())
                    run_chief_of_staff()
            except Exception as e:
                log.error("Chief-of-staff (daily) failed: %s", e)

            # Tech steward — manual signal (command center "Run now").
            try:
                if kv_get("force_tech_steward"):
                    kv_set("force_tech_steward", "")
                    log.info("Tech-steward sweep signalled")
                    run_tech_steward()
            except Exception as e:
                log.error("Tech steward (manual) failed: %s", e)

            # Tech steward — weekly technical sweep (model routing, prices, catalogues).
            try:
                last_steward = kv_get("last_tech_steward_at")
                if not last_steward:
                    # Run on first sight rather than stamping — see the belief scout
                    # below for what the stamp-and-skip branch cost there. Already
                    # stamped in production (2026-08-04, with a real brief), so this
                    # cannot fire a sweep on the deploy that introduces it.
                    log.info("Tech steward has never run — running it now")
                    kv_set("last_tech_steward_at", now_utc.isoformat())
                    run_tech_steward()
                elif (now_utc - datetime.fromisoformat(last_steward)).days >= 7:
                    # Stamp BEFORE running — same retry-storm rule as the sweeps above.
                    kv_set("last_tech_steward_at", now_utc.isoformat())
                    run_tech_steward()
            except Exception as e:
                log.error("Tech steward (weekly) failed: %s", e)

            # Owner topics — check every 2 minutes, run immediately if queued
            try:
                pending = pop_next_topic()
                if pending:
                    log.info("Owner topic found: %s", pending["topic"][:80])
                    from engine.agents.orchestrator import _run_topic_intake
                    _run_topic_intake(pending)
                else:
                    # RSS cycle — on schedule or when /runnow signals it
                    force = kv_get("force_rss_run")
                    interval_h = int(kv_get("check_interval_hours") or CHECK_INTERVAL_HOURS)
                    due = _last_rss_run is None or (now_utc - _last_rss_run).total_seconds() >= interval_h * 3600
                    if due or force:
                        if force:
                            kv_set("force_rss_run", "")
                        try:
                            run_daily_cycle()
                            _last_rss_run = now_utc
                        except Exception as e:
                            # Stamp on failure too, backdated so the retry comes in
                            # RSS_RETRY_MINUTES rather than on the very next tick.
                            # Without this a persistent failure re-ran every 2 minutes
                            # forever (2026-07-21: 22 hours of it).
                            _last_rss_run = (now_utc
                                             - timedelta(hours=interval_h)
                                             + timedelta(minutes=RSS_RETRY_MINUTES))
                            log.error("RSS cycle failed (retrying in ~%dm): %s",
                                      RSS_RETRY_MINUTES, e, exc_info=True)
            except Exception as e:
                log.error("Topic check failed: %s", e, exc_info=True)

        # Long-form scripting. LAST of the paid stages on purpose, and one per
        # tick: a long-form script is a large model call for a format that
        # publishes monthly, and it must never be what spends the cap the daily
        # pipeline needs. Below the governor, so a parked day parks this too.
        #
        # This is the only automated step between the reel format reporting that
        # a story outgrew it and a human having to read something. It stops at
        # SCRIPTED — a gate — every time.
        try:
            from publishing.longform_script import write_pending
            for _res in write_pending():
                if _res.get("ok"):
                    log.info("Long-form #%s scripted: %s words, %s blocker(s)",
                             _res["id"], _res.get("words"),
                             len(_res.get("blockers") or []))
                    _sweep_recovered("Long-form scripting")
                else:
                    log.warning("Long-form #%s not scripted: %s",
                                _res["id"], _res.get("error"))
        except Exception as e:
            log.error("Long-form scripting failed: %s", e, exc_info=True)
            _sweep_failed("Long-form scripting", e)

        # Idle alert — if no RSS cycle has completed in >8h, ping once per 12h
        try:
            last_cycle = kv_get("last_cycle_at")
            last_alert = kv_get("last_idle_alert_at")
            if last_cycle:
                idle_secs = (now_utc - datetime.fromisoformat(last_cycle)).total_seconds()
                alerted_recently = last_alert and (now_utc - datetime.fromisoformat(last_alert)).total_seconds() < 12 * 3600
                if idle_secs > 8 * 3600 and not alerted_recently:
                    kv_set("last_idle_alert_at", now_utc.isoformat())
                    idle_h = int(idle_secs / 3600)
                    _tg_notify(
                        f"⚠️ Thelivu has been idle for {idle_h}h — no cycle completed since "
                        f"{last_cycle[:16]} UTC.\n\nCheck Railway logs or use /runnow to trigger a cycle."
                    )
        except Exception as e:
            log.error("Idle check failed: %s", e)

        log.info("Sleeping %ds...", TOPIC_POLL_SECONDS)
        time.sleep(TOPIC_POLL_SECONDS)

else:
    from thelivu_bot.bot import main
    main()
