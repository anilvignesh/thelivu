"""
Thelivu bot — always-on Telegram bot.

Handles the human approval gate:
  Anil taps [✓ Approve] → draft posts to @thelivu channel
  Anil taps [✗ Kill]    → story discarded
  Anil taps [⏸ Hold]   → story held; orchestrator retries in 3 days

Entry point: python -m thelivu_bot.bot
"""

import asyncio
import html
import os
import logging
import sys
import time

import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from shared.config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHANNEL_ID,
    CONTACT_HANDLE,
    SLIDE_SERVER_BASE_URL,
)
from shared.db import get_run, get_pending_runs, get_cost_report_data, get_queue_state, kv_get, kv_set, init_db, update_run, queue_topic, approve_proposal, skip_proposal, reset_run_for_review, get_recheckable_runs, clear_agents_for_run, clear_stale_agents, clear_stale_topics, deactivate_approved_source, get_approved_sources, get_carousel_run, update_carousel_run, add_bio_link, list_bio_links, delete_bio_link, set_bio_link_pinned, get_reel, update_reel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("thelivu_bot")

_TG_LIMIT = 4096


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _split_chunks(text):
    chunks, current = [], ""
    for para in text.split("\n\n"):
        candidate = (current + "\n\n" + para).strip() if current else para
        if len(candidate) <= _TG_LIMIT:
            current = candidate
        else:
            if current:
                chunks.append(current)
            while len(para) > _TG_LIMIT:
                chunks.append(para[:_TG_LIMIT])
                para = para[_TG_LIMIT:]
            current = para
    if current:
        chunks.append(current)
    return chunks


def _prepare_for_publish(text):
    """Turn an approved draft into exactly what goes to the channel. Shared
    implementation in publishing.parser — the /a/ article pages use the same
    one, so channel and web always show identical text."""
    from publishing.parser import prepare_for_publish
    return prepare_for_publish(text, CONTACT_HANDLE)


def _post_to_channel(text):
    """Post chunked text to the public channel. Returns list of message IDs."""
    text = _prepare_for_publish(text)
    chunks = _split_chunks(text)
    msg_ids = []
    for chunk in chunks:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHANNEL_ID, "text": chunk},
            timeout=30,
        )
        r.raise_for_status()
        msg_ids.append(r.json()["result"]["message_id"])
        time.sleep(0.5)
    return msg_ids


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Thelivu bot active.\n"
        "One summary a day, plus a message when something needs you.\n"
        "/inbox goes through everything waiting on you, one at a time."
    )


async def cmd_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    topic = " ".join(context.args).strip() if context.args else ""
    if not topic:
        await update.message.reply_text(
            "Usage: /topic [your story idea or question]\n\n"
            "Example: /topic Who is actually paying for Kerala's coastal protection works?"
        )
        return
    queue_topic(topic, source="owner-telegram")
    await update.message.reply_text(
        f"Queued. The agent picks this up within 2 minutes — I'll send the draft when ready.\n\nTopic: {topic}"
    )
    log.info("Topic queued: %s", topic[:80])


async def cmd_longform(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/longform <run_id> [why] — ask for a long video of a story.

    The editorial door. The automatic one fires only when a reel is still over
    the seconds ceiling after a shorter rewrite, which in production has never
    once been true — so the queue sat empty and there was no way to say "this
    one needs a long video". Anil, 2026-09-11: "if we find something substantial
    which needs a long video we do that."

    Queues only. The script is written on the next engine tick and comes back
    here to read; both human gates are unchanged.
    """
    args = context.args or []
    if not args or not args[0].isdigit():
        await update.message.reply_text(
            "Usage: /longform <run_id> [why it needs more than 90s]\n\n"
            "Example: /longform 214 the penalty-vs-recovery gap needs the "
            "register and the parliamentary answer side by side")
        return
    run_id = int(args[0])
    why = " ".join(args[1:]).strip()
    from publishing.longform import request_longform
    try:
        ok, msg = request_longform(run_id, why=why, by="telegram")
    except Exception as e:
        await update.message.reply_text(f"Could not queue it: {e}")
        return
    await update.message.reply_text(("✅ " if ok else "⚠️ ") + msg)
    log.info("long-form requested for run #%s: %s", run_id, msg)


async def cmd_remake(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/remake <reel_id> <notes> — the Telegram analog of the command center's
    remake-suggestion box. This bot has no Chatterbox access (that's the
    reel_worker's job, co-located with the voice server on the Oracle VM), so
    all this does is flag the request in the DB — reel_worker.py polls for
    status='remake_requested' and does the actual rebuild on its next pass,
    pushing the fresh cut back here the same way the original was pushed."""
    args = context.args or []
    if not args or not args[0].isdigit():
        await update.message.reply_text(
            "Usage: /remake <reel_id> <what to change>\n\n"
            "Example: /remake 42 open on the pellet round, cut the third beat"
        )
        return
    reel_id = int(args[0])
    notes = " ".join(args[1:]).strip()
    if not notes:
        await update.message.reply_text("Give it something to change — /remake <reel_id> <notes>.")
        return
    reel = get_reel(reel_id)
    if reel is None:
        await update.message.reply_text(f"Reel #{reel_id} not found.")
        return
    if reel.get("status") == "posted":
        await update.message.reply_text(f"Reel #{reel_id} is already posted — can't remake it.")
        return
    if reel.get("status") == "remake_requested":
        await update.message.reply_text(f"Reel #{reel_id} already has a remake queued — it'll pick up these notes too on the next pass.")
    update_reel(reel_id, status="remake_requested", notes=notes)
    await update.message.reply_text(
        f"Remake queued for reel #{reel_id}. The worker builds a fresh cut with "
        f"your notes on its next pass (~10 min) and sends it here.\n\nNotes: {notes}")
    log.info("Remake requested for reel #%d: %s", reel_id, notes[:120])


async def cmd_runnow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Signal the agent to run an RSS cycle on its next 2-minute tick."""
    from shared.db import kv_set
    kv_set("force_rss_run", "1")
    await update.message.reply_text("Signalled the agent to run an RSS cycle now. Check /track in a minute.")
    log.info("Force RSS run signalled via /runnow")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from shared.db import _conn, _is_postgres
    from datetime import datetime, timezone
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"

        def count(status):
            cur.execute(f"SELECT COUNT(*) FROM pipeline_runs WHERE status = {ph} "
                        f"AND desk = 'news'", (status,))
            return cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM publications")
        published = cur.fetchone()[0]
        pending  = count("pending_human")
        held     = count("held")
        killed   = count("killed")
        writing  = count("writing")
        investig = count("investigating")

        # Active agents (non-ghost)
        if _is_postgres():
            cur.execute("SELECT skill, run_id, started_at FROM active_agents WHERE started_at > NOW() - INTERVAL '30 minutes' ORDER BY started_at")
        else:
            cur.execute("SELECT skill, run_id, started_at FROM active_agents WHERE started_at > datetime('now', '-30 minutes') ORDER BY started_at")
        live_agents = cur.fetchall()

        # Ghost agents (>30 min)
        if _is_postgres():
            cur.execute("SELECT COUNT(*) FROM active_agents WHERE started_at < NOW() - INTERVAL '30 minutes'")
        else:
            cur.execute("SELECT COUNT(*) FROM active_agents WHERE started_at < datetime('now', '-30 minutes')")
        ghost_count = cur.fetchone()[0]

        # Stuck topics
        cur.execute("SELECT COUNT(*) FROM pending_topics WHERE status='running'")
        stuck_topics = cur.fetchone()[0]

        # Latest run
        cur.execute("SELECT id, status, LEFT(throughline, 60) FROM pipeline_runs "
                    "WHERE desk = 'news' ORDER BY id DESC LIMIT 1")
        row = cur.fetchone()
        latest = f"#{row[0]} [{row[1]}] {row[2]}" if row else "none"

    finally:
        conn.close()

    lines = [
        "Thelivu pipeline status:",
        f"  Pending review: {pending}",
        f"  Writing: {writing}  |  Investigating: {investig}",
        f"  Held: {held}  |  Killed: {killed}  |  Published: {published}",
        "",
        f"Latest run: {latest}",
        "",
    ]

    if live_agents:
        lines.append(f"Active agents ({len(live_agents)}):")
        now = datetime.now(timezone.utc)
        for ag in live_agents:
            skill, run_id, started = ag
            elapsed = int((now - started.replace(tzinfo=timezone.utc)).total_seconds() / 60) if started else "?"
            lines.append(f"  {skill} (run #{run_id}) — {elapsed}m ago")
    else:
        lines.append("Active agents: none")

    if ghost_count:
        lines.append(f"  ⚠️ Ghost agents (>30m): {ghost_count} — run /clearghosts")
    if stuck_topics:
        lines.append(f"  ⚠️ Stuck topics (running state): {stuck_topics} — run /clearghosts")

    await update.message.reply_text("\n".join(lines))


async def cmd_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from shared.config import CHECK_INTERVAL_HOURS
    from datetime import datetime, timezone, timedelta

    state = get_queue_state()
    last_cycle = kv_get("last_cycle_at")
    lines = []

    # Owner topics
    topics = state["topics"]
    if topics:
        lines.append(f"Owner topics ({len(topics)}):")
        for t in topics:
            stale = t.get("stale") or t.get("stale", False)
            if t["status"] == "running" and stale:
                status = "⚠️ stuck (run /clearghosts)"
            elif t["status"] == "running":
                status = "🔄 running now"
            else:
                status = "⏳ queued"
            lines.append(f"  #{t['id']} — {t['topic'][:80]} [{status}]")
    else:
        lines.append("Owner topics: none queued")

    lines.append("")

    # Recent pipeline runs
    runs = state["recent_runs"]
    if runs:
        lines.append("Recent runs:")
        for r in runs:
            date = str(r.get("created_at", ""))[:10]
            gate = r.get("trust_gate") or ""
            status = r.get("status", "")
            lines.append(f"  #{r['id']} [{date}] {r['throughline'][:70]}")
            lines.append(f"    → {gate} | {status} | src: {r['source']}")
    else:
        lines.append("No pipeline runs yet.")

    lines.append("")

    # Cycle timing
    if last_cycle:
        try:
            last_dt = datetime.fromisoformat(last_cycle)
            next_dt = last_dt + timedelta(hours=CHECK_INTERVAL_HOURS)
            now = datetime.now(timezone.utc)
            diff = next_dt - now
            mins = int(diff.total_seconds() / 60)
            if mins > 0:
                lines.append(f"Last cycle: {last_cycle[:16]} UTC")
                lines.append(f"Next cycle: in ~{mins // 60}h {mins % 60}m")
            else:
                lines.append("Next cycle: starting soon")
        except Exception:
            lines.append(f"Last cycle: {last_cycle[:16]} UTC")
    else:
        lines.append("No cycle has run yet. Use /runnow to trigger one.")

    await update.message.reply_text("\n".join(lines))


async def cmd_feeds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import yaml
    from shared.config import SOURCES_YAML
    try:
        data = yaml.safe_load(SOURCES_YAML.read_text())
        sources = data.get("sources", [])
    except Exception as e:
        await update.message.reply_text(f"Could not read sources.yaml: {e}")
        return

    active = [s for s in sources if s.get("status") == "active"]
    candidates = [s for s in sources if s.get("status") == "candidate"]

    lines = [f"RSS feeds ({len(active)} active):\n"]
    for s in active:
        platform = s.get("platform", "")
        lean = s.get("lean", "")[:50]
        lines.append(f"  ✓ {s['name']} ({platform})")
        lines.append(f"    {lean}")

    if candidates:
        lines.append("\nCandidates (not yet active):")
        for s in candidates:
            lines.append(f"  ? {s['name']} — {s.get('notes','')[:60]}")

    lines.append("\nTo add a new source, use /addfeed [YouTube channel URL]")
    await update.message.reply_text("\n".join(lines))


async def cmd_scoutnow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kv_set("force_scout_run", "1")
    await update.message.reply_text(
        "Signalled the agent to run a source scout now.\n"
        "New suggestions land in /inbox in a few minutes."
    )
    log.info("Source scout signalled via /scoutnow")


async def cmd_dig(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Signal a targeted story-scout dig on a watchlist theme (or free text).

    No argument = let the story-scout pick the ripest watchlist theme itself. The kv
    value must stay non-empty or run.py's `if dig_theme:` never fires the dig, so the
    no-theme case sends the sentinel `*`, which run.py maps back to theme_hint=None."""
    theme = " ".join(context.args).strip() if context.args else ""
    kv_set("dig_request", theme or "*")
    await update.message.reply_text(
        f"Dig signalled: {theme or 'scout picks the ripest watchlist theme'}\n\n"
        "The agent will produce a dig brief within ~2 minutes — it arrives here "
        "with an 'Investigate this now' button. Tapping that runs the full "
        "verification pipeline; the draft still ends at your approve/kill gate."
    )
    log.info("Targeted dig signalled via /dig: %s", theme)


async def cmd_priors(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show what the learning loop currently believes (docs/learning-loop.md) —
    news desk first, then the EK/GK belief-desk counterpart added 2026-08-18."""
    from engine.agents.learning import format_priors_block
    news_block = format_priors_block()
    await update.message.reply_text(
        (news_block if news_block else
         "News desk: not enough outcome history yet for any learned signal "
         "(features need an effective n ≥ 1.5). Fills in as stories get "
         "published/killed.")
    )
    try:
        from engine.desks.ek.learning import format_priors_block as ek_priors_block
        ek_block = ek_priors_block()
    except Exception as e:
        log.warning("EK priors unavailable for /priors: %s", e)
        ek_block = None
    await update.message.reply_text(
        (ek_block if ek_block else
         "Belief desk (EK/GK): not enough outcome history yet for any learned "
         "signal. This desk is newer and smaller — expect this to say so for a "
         "while.")
    )
    try:
        from engine.agents.style_learning import format_style_report
        style_block = format_style_report()
    except Exception as e:
        log.warning("style report unavailable for /priors: %s", e)
        style_block = None
    await update.message.reply_text(
        style_block or "Presentation style: no matured post data yet."
    )


async def cmd_track(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show live status of the most recent pipeline run or a specific run ID."""
    from shared.db import _conn, _is_postgres

    run_id = None
    if context.args:
        try:
            run_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("Usage: /track or /track [run_id]")
            return

    conn = _conn()
    try:
        cur = conn.cursor()
        if run_id:
            ph = "%s" if _is_postgres() else "?"
            cur.execute(
                f"SELECT id, throughline, source, status, trust_gate, created_at, updated_at "
                f"FROM pipeline_runs WHERE id = {ph}", (run_id,)
            )
        else:
            cur.execute(
                "SELECT id, throughline, source, status, trust_gate, created_at, updated_at "
                "FROM pipeline_runs WHERE desk = 'news' ORDER BY id DESC LIMIT 1"
            )
        from shared.db import _fetchone
        run = _fetchone(cur)
    finally:
        conn.close()

    if not run:
        await update.message.reply_text("No pipeline runs found yet.")
        return

    STATUS_LABELS = {
        "investigating":  "🔍 Investigating sources...",
        "writing":        "✍️ Writing the draft...",
        "pending_human":  "📬 Ready for your review",
        "published":      "✅ Published",
        "killed":         "❌ Killed",
        "held":           "⏸ On hold",
        "kill":           "❌ Killed",
        "hold":           "⏸ On hold",
    }
    label = STATUS_LABELS.get(run["status"], run["status"])
    updated = str(run.get("updated_at", ""))[:16]

    msg = (
        f"Run #{run['id']}\n\n"
        f"Story: {(run.get('throughline') or 'TBD')[:100]}\n"
        f"Source: {run.get('source', 'N/A')}\n"
        f"Status: {label}\n"
        f"Trust gate: {run.get('trust_gate') or 'pending'}\n"
        f"Last updated: {updated} UTC"
    )

    if run["status"] == "pending_human":
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✓ Approve", callback_data=f"approve_{run['id']}"),
            InlineKeyboardButton("✗ Kill",    callback_data=f"kill_{run['id']}"),
            InlineKeyboardButton("⏸ Hold",   callback_data=f"hold_{run['id']}"),
        ]])
        await update.message.reply_text(msg, reply_markup=keyboard)
    else:
        await update.message.reply_text(msg)


async def cmd_addfeed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Queue a new YouTube channel for the source-scout to evaluate."""
    url = " ".join(context.args).strip() if context.args else ""
    if not url:
        await update.message.reply_text(
            "Usage: /addfeed [YouTube channel URL]\n\n"
            "Example: /addfeed https://www.youtube.com/@FactCheckIndia"
        )
        return
    queue_topic(f"EVALUATE SOURCE: {url}", source="owner-addfeed")
    await update.message.reply_text(
        f"Queued for source evaluation: {url}\n\n"
        f"The source-scout will check its reliability, lean, and beat coverage. "
        f"I'll report back when done."
    )
    log.info("Source evaluation queued: %s", url)


# Every /inbox card starts with this, which is how a tap on one is told from a tap on an old card.
_INBOX_MARK = "📥"
_INBOX_BUTTONS = {
    "reel": [("✓ Post now", "reelapprove"), ("✗ Kill", "reelkill")],
    "draft": [("✓ Publish", "approve"), ("✗ Kill", "kill"), ("⏸ Hold", "hold")],
    "held": [("🔄 Re-check", "recheck"), ("✓ Publish anyway", "approve"), ("✗ Kill", "kill")],
    "carousel": [("✓ Post", "carouselapprove"), ("✗ Kill", "carouselkill")],
    "source": [("✓ Add", "addsrc"), ("✗ Skip", "skipsrc")],
    "halted": [("🔄 Re-check", "recheck"), ("✗ Kill", "kill")],
    "dig": [("📝 Write it", "digpromote"), ("✗ Park", "digpark")],
}
_INBOX_LONGFORM = {"scripted": ("✓ Script OK, render it", "lfscript"), "rendered": ("📤 Post to YouTube", "lfpost")}


def _inbox_buttons(item):
    if item["kind"] == "longform":
        return [_INBOX_LONGFORM[item["state"]], ("✗ Drop", "lfdrop")]
    buttons = _INBOX_BUTTONS[item["kind"]]
    if item["kind"] == "held" and not item["has_draft"]:
        buttons = [b for b in buttons if b[1] != "approve"]      # stopped before anything was written
    return buttons


def _inbox_key(data):
    """'reelkill_184' -> 'reel:184', the key shared/inbox.py uses."""
    action, _, id_ = data.rpartition("_")
    kinds = {a: k for k, buttons in _INBOX_BUTTONS.items() for _, a in buttons}
    kinds.update(lfscript="longform", lfpost="longform", lfdrop="longform")
    if action in ("approve", "kill", "recheck"):   # shared by several kinds: the live list decides
        return f"run:{id_}"
    return f"{kinds.get(action, '?')}:{id_}"


def _inbox_text(item, n, total):
    from shared.inbox import label
    head = f"{_INBOX_MARK} {n} of {total} · {label(item['kind'])} #{item['id']}"
    if item["since"]:
        head += f" · {item['since'].strftime('%d %b')}"
    lines = [head, "", f"<b>{html.escape(item['title'][:300], quote=False)}</b>"]
    if item["why"]:
        lines += ["", html.escape(item["why"][:500], quote=False)]
    return "\n".join(lines)


def _inbox_link(item):
    """A page with what there is to read for this item, or ''. Opens inside Telegram."""
    if item["kind"] == "longform":
        from shared.db import longform_item
        row = longform_item(item["id"]) or {}
        if item["state"] == "rendered":
            return f"https://youtu.be/{row['youtube_video_id']}" if row.get("youtube_video_id") else ""
        body = row.get("script_text")
    elif item["kind"] == "dig":
        from shared.db import get_dig_updates
        body = "\n\n".join(u["body"] or "" for u in get_dig_updates(item["id"])[-3:])
    elif item["kind"] in ("draft", "held", "halted"):
        run = get_run(item["id"]) or {}
        body = "\n\n".join(t for t in (run.get("draft_text"), run.get("review_text") or run.get("verification_report")) if t)
    else:
        return ""
    if not body:
        return ""
    try:
        from publishing.telegram import report_to_telegraph
        return report_to_telegraph(item["title"][:120], body)
    except Exception as e:                                   # noqa: BLE001
        log.warning("inbox preview failed for run #%s: %s", item["id"], e)
        return ""


async def _inbox_show(message, item, all_items):
    """Send one item with its buttons."""
    n = [i["key"] for i in all_items].index(item["key"]) + 1
    text = _inbox_text(item, n, len(all_items))
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(t, callback_data=f"{a}_{item['id']}") for t, a in _inbox_buttons(item)],
        [InlineKeyboardButton("Later ›", callback_data=f"inboxnext_{item['key']}")],
    ])
    base = (SLIDE_SERVER_BASE_URL or "").rstrip("/")
    if item["kind"] == "reel" and base:
        url = f"{base}/reel/{item['id']}.mp4"
        try:
            await message.chat.send_video(video=url, caption=text[:1024], parse_mode="HTML", reply_markup=kb)
            return
        except Exception as e:                               # noqa: BLE001
            log.warning("inbox could not load reel #%s inline: %s", item["id"], e)
            text += f"\n\n{url}"
    if item["kind"] == "carousel":
        from shared.db import get_carousel_slides
        urls = [s["image_url"] for s in await asyncio.to_thread(get_carousel_slides, item["id"]) if s.get("image_url")]
        if urls:
            text += f'\n\n{len(urls)} slides, first one: {urls[0]}'
    link = await asyncio.to_thread(_inbox_link, item)
    if link:
        text += f'\n\n▸ <a href="{html.escape(link, quote=True)}">{"Watch it" if item["kind"] == "longform" and item["state"] == "rendered" else "Read it"}</a>'
    await message.chat.send_message(text, parse_mode="HTML", reply_markup=kb)


async def _inbox_next(message, key, before):
    """Replace the card for `key` with the next item still waiting."""
    from shared import inbox
    if key.startswith("run:"):
        key = next((i["key"] for i in before if i["kind"] in ("draft", "held", "halted") and i["key"].endswith(key[3:])), key)
    live = await asyncio.to_thread(inbox.items)
    item = inbox.after(key, before, live)
    try:
        await message.delete()                               # keeps the chat to one open card
    except Exception:                                        # noqa: BLE001
        pass                                                 # older than 48 hours: Telegram refuses
    if item:
        await _inbox_show(message, item, live)
    elif live:
        await message.chat.send_message(f"That was the last one. Still waiting: {inbox.counts_line(live)}. /inbox starts again.")
    else:
        await message.chat.send_message("Nothing is waiting on you. ✓")


async def cmd_inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Everything waiting on the owner: the counts, then one at a time."""
    from shared import inbox
    live = await asyncio.to_thread(inbox.items)
    if not live:
        await update.message.reply_text("Nothing is waiting on you. ✓")
        return
    rows = [[InlineKeyboardButton("Go through them", callback_data="inboxnext_")]]
    for kind in inbox.BULK:
        n = len(inbox.old(kind, live))
        if n > 1:
            rows.append([InlineKeyboardButton(f"Clear {n} old {inbox.label(kind, n)}…", callback_data=f"inboxold_{kind}")])
    await update.message.reply_text(
        f"Waiting on you: {inbox.counts_line(live)}.\n\n"
        "Older messages in this chat can be ignored or deleted. Everything still open is in here.",
        reply_markup=InlineKeyboardMarkup(rows))


async def _handle_inbox(query):
    """The /inbox buttons that are not a decision about one item."""
    from shared import inbox
    action, _, payload = query.data.partition("_")
    if action == "inboxnext":
        live = await asyncio.to_thread(inbox.items)
        await _inbox_next(query.message, payload, live)
    elif action == "inboxold" and payload in inbox.BULK:
        hit = inbox.old(payload, await asyncio.to_thread(inbox.items))
        if not hit:
            await query.message.chat.send_message("Those are already dealt with.")
            return
        token = await asyncio.to_thread(inbox.offer_clear, payload, hit)
        names = "\n".join(f"#{i['id']} {i['since'].strftime('%d %b')} {i['title'][:70]}" for i in hit)
        await query.message.chat.send_message(
            f"These {len(hit)} {inbox.label(payload, len(hit))} are more than {inbox.OLD_DAYS} days old:\n\n{names}",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"Clear these {len(hit)}", callback_data=f"inboxclear_{token}"),
                InlineKeyboardButton("Keep them", callback_data="inboxkeep_")]]))
    elif action == "inboxkeep":
        await query.edit_message_reply_markup(reply_markup=None)
    elif action in ("inboxclear", "inboxundo"):
        fn = inbox.clear if action == "inboxclear" else inbox.undo
        n = await asyncio.to_thread(fn, payload)
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:                                    # noqa: BLE001
            pass
        if n is None:
            await query.message.chat.send_message("That list has expired. Send /inbox again.")
        elif action == "inboxclear":
            await query.message.chat.send_message(f"Cleared {n}.", reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Undo", callback_data=f"inboxundo_{payload}")]]))
        else:
            await query.message.chat.send_message(f"Put back {n}.")
        log.info("inbox %s %s: %s", action, payload, n)


_HELP_TEXT = """What this chat sends you.

ONCE A DAY: a summary of what is waiting on you, what went out, what is not working, and the spend. Change the time with /setcost HH:MM (UTC).

RIGHT AWAY, only for:
🎬 a reel or long video to watch, with its buttons
⚠️ a story that went out carrying a legal or safety flag
🔴 something only you can fix: an empty account, a rejected key, an expired login, or a job that has failed for six hours
📬 the result of something you asked for with /topic, /dig, /remake or a re-check

Everything else is kept in the command center.

KEY COMMANDS:
/inbox goes through everything waiting on you, one at a time, and can clear old items together
/drafts /held /queue /status show what is in the pipeline
/reels shows every reel in the queue, with its video
/topic [text] submits a story idea
/remake <reel_id> <notes> rebuilds a reel with your changes
/dig [theme] starts a targeted investigation
/priors shows what the learning loop currently believes
/links /addlink /dellink /pinlink manage the bio page
/cost /stats show spend and lifetime numbers
/setbudget <usd> sets the daily spend cap
Full manual: MANUAL.md in the repo."""


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(_HELP_TEXT)


async def cmd_links(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List the bio-page links, ids first so /dellink and /pinlink can target them."""
    links = list_bio_links()
    page_url = SLIDE_SERVER_BASE_URL or "(SLIDE_SERVER_BASE_URL not set)"
    if not links:
        await update.message.reply_text(
            f"Bio page is empty.\n\nPage: {page_url}\n"
            "Add one: /addlink [url] | [title]"
        )
        return
    lines = [f"Bio page — {len(links)} link(s):", ""]
    for l in links:
        pin = "📌 " if l.get("pinned") else ""
        lines.append(f"#{l['id']} {pin}{l['title'] or '(untitled)'}\n{l['url']}")
    lines += ["", f"Page: {page_url}", "Manage: /addlink /dellink /pinlink"]
    await update.message.reply_text("\n".join(lines), disable_web_page_preview=True)


async def cmd_addlink(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manually add a link to the bio page. Published articles are added
    automatically on approval — this is for evergreen links (channel, about)."""
    raw = " ".join(context.args).strip() if context.args else ""
    if "|" in raw:
        url, title = (part.strip() for part in raw.split("|", 1))
    else:
        url, title = raw, ""
    if not url.startswith(("http://", "https://")):
        await update.message.reply_text(
            "Usage: /addlink [url] | [title]\n\n"
            "Example: /addlink https://t.me/thelivu | Telegram channel"
        )
        return
    link_id = add_bio_link(title or url, url)
    await update.message.reply_text(f"Added to bio page as #{link_id}: {title or url}")
    log.info("Bio link #%s added via /addlink: %s", link_id, url)


async def cmd_dellink(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        link_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /dellink [id] — ids are in /links")
        return
    if delete_bio_link(link_id):
        await update.message.reply_text(f"Removed bio link #{link_id}.")
        log.info("Bio link #%d deleted", link_id)
    else:
        await update.message.reply_text(f"No bio link #{link_id}. See /links.")


async def cmd_pinlink(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Toggle pinned: pinned links stay above the (newest-first) article links."""
    try:
        link_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /pinlink [id] — ids are in /links")
        return
    current = next((l for l in list_bio_links() if l["id"] == link_id), None)
    if not current:
        await update.message.reply_text(f"No bio link #{link_id}. See /links.")
        return
    now_pinned = not current.get("pinned")
    set_bio_link_pinned(link_id, now_pinned)
    verb = "Pinned" if now_pinned else "Unpinned"
    await update.message.reply_text(f"{verb} #{link_id}: {current['title']}")


async def cmd_cost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _CLAUDE_IN  = 3.00;  _CLAUDE_OUT = 15.00
    _FLASH_IN   = 0.30;  _FLASH_OUT  = 1.00
    _PRO_IN     = 1.25;  _PRO_OUT    = 5.00
    _INR        = 84

    def calc(model, i, o):
        m = (model or "").lower()
        if "gemini" in m:
            if "pro" in m:
                return (i/1e6*_PRO_IN) + (o/1e6*_PRO_OUT)
            return (i/1e6*_FLASH_IN) + (o/1e6*_FLASH_OUT)
        return (i/1e6*_CLAUDE_IN) + (o/1e6*_CLAUDE_OUT)

    data = get_cost_report_data()
    rows = data["by_model"]
    runs_today = data["runs_today"]

    today_usd = month_usd = total_usd = 0.0
    lines = []
    for row in rows:
        m = row["model"] or "unknown"
        c = calc(m, row["today_in"] or 0, row["today_out"] or 0)
        today_usd += c
        month_usd += calc(m, row["month_in"] or 0, row["month_out"] or 0)
        total_usd += calc(m, row["total_in"] or 0, row["total_out"] or 0)
        if c > 0 or (row["today_in"] or 0) > 0:
            lines.append(f"  {m}: ${c:.4f}")

    await update.message.reply_text(
        f"Thelivu costs:\n\n"
        f"Today:      ₹{today_usd*_INR:.2f} (${today_usd:.4f})\n"
        f"This month: ₹{month_usd*_INR:.2f} (${month_usd:.4f})\n"
        f"All time:   ₹{total_usd*_INR:.2f} (${total_usd:.4f})\n\n"
        + "\n".join(lines or ["No usage today."]) + f"\n\nRuns today: {runs_today}"
    )


async def cmd_drafts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    runs = get_pending_runs()
    if not runs:
        await update.message.reply_text("No drafts pending review right now.")
        return

    await update.message.reply_text(f"{len(runs)} draft(s) pending your review:")

    for run in runs:
        run_id = run["id"]
        throughline = (run.get("throughline") or "Untitled")[:120]
        date = str(run.get("created_at", ""))[:10]
        gate = run.get("trust_gate", "") or "?"
        legal = " ⚠️ LEGAL" if run.get("legal_flag") else ""

        text = f"#{run_id} — {throughline}\n{gate}{legal} | {date}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✓ Approve", callback_data=f"approve_{run_id}"),
            InlineKeyboardButton("✗ Kill",    callback_data=f"kill_{run_id}"),
            InlineKeyboardButton("⏸ Hold",   callback_data=f"hold_{run_id}"),
        ]])
        await update.message.reply_text(text, reply_markup=keyboard)


async def cmd_reels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Every reel waiting on you (held) or waiting for its slot (ready), newest last, each with its video and Post / Kill buttons.
    The channel scrolls fast; this brings the videos back to the bottom of it."""
    from shared.db import _conn, _fetchall
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT r.id, r.run_id, r.kind, r.status, r.caption FROM reels r WHERE r.status IN ('held', 'ready') "
                    "AND NOT EXISTS (SELECT 1 FROM reels p WHERE p.run_id = r.run_id AND p.status = 'posted') "
                    "AND r.id = (SELECT max(x.id) FROM reels x WHERE x.run_id = r.run_id AND x.status IN ('held', 'ready')) "
                    "ORDER BY r.id DESC LIMIT 8")
        rows = list(reversed(_fetchall(cur)))
    finally:
        conn.close()
    if not rows:
        await update.message.reply_text("No reels waiting.")
        return
    base = os.environ.get("SLIDE_SERVER_BASE_URL", "").rstrip("/")
    await update.message.reply_text(f"{len(rows)} reel(s) waiting. 'held' needs your Post tap; 'ready' posts itself at the next slot unless you Kill it.")
    for r in rows:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✓ Post now", callback_data=f"reelapprove_{r['id']}"),
                                    InlineKeyboardButton("✗ Kill", callback_data=f"reelkill_{r['id']}")]])
        cap = f"🎬 Reel #{r['id']} · {r['status'].upper()} · {r['kind']}\n\n{(r.get('caption') or '')[:800]}"
        try:
            await update.message.reply_video(video=f"{base}/reel/{r['id']}.mp4", caption=cap[:1024], reply_markup=kb)
        except Exception as e:                                   # noqa: BLE001
            await update.message.reply_text(f"{cap[:900]}\n\nVideo link: {base}/reel/{r['id']}.mp4\n(Telegram would not load it inline: {str(e)[:120]})", reply_markup=kb)


async def cmd_held(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List held stories the owner can ask to re-develop."""
    runs = get_recheckable_runs()
    if not runs:
        await update.message.reply_text("No held stories right now.")
        return
    await update.message.reply_text(
        f"{len(runs)} held stor(y/ies). Tap to re-investigate fresh, or use /recheck <id>:"
    )
    for run in runs:
        run_id = run["id"]
        throughline = (run.get("throughline") or "Untitled")[:120]
        date = str(run.get("created_at", ""))[:10]
        gate = run.get("trust_gate") or "held"
        # Show why it was held: trust gate decision + reason if available
        gate_label = {
            "HOLD": "⏸ verifier: needs more sources",
            "FRAMING-FIX": "🔧 verifier: framing issue",
            "held": "⏸ held by you",
            "hold": "⏸ held by verifier",
            "PAUSED": "⏸ provider was down",
            "NEEDS-ATTENTION": "⚠️ halted (bad output)",
        }.get(gate, f"⏸ {gate}")
        text = f"#{run_id} [{date}] {throughline}\n{gate_label}"
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔄 Re-check now", callback_data=f"recheck_{run_id}"),
            InlineKeyboardButton("✗ Kill",         callback_data=f"kill_{run_id}"),
        ]])
        await update.message.reply_text(text, reply_markup=keyboard)


async def cmd_recheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Flag a held story for a fresh re-investigation, optionally with editorial
    direction: /recheck <id> [your direction — what to search / how to frame; links OK]."""
    if not context.args:
        await update.message.reply_text(
            "Usage: /recheck <run_id> [direction]\n\n"
            "Re-investigates a held story from scratch. Add optional direction — what "
            "to search for, how to handle a claim, even a source link — and the agent "
            "applies it:\n"
            "• /recheck 86\n"
            "• /recheck 86 attribute the Gadkari claim + add his denial; lean on the "
            "verified spine\n"
            "• /recheck 86 verify against https://example.com/report\n\n"
            "It steers the search + framing; it never overrides the trust gate. "
            "Use /held to see held stories."
        )
        return
    try:
        run_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Usage: /recheck <run_id> [direction] — run_id must be a number.")
        return
    note = " ".join(context.args[1:]).strip()
    await _request_recheck(update.message, run_id, note=note)


async def _request_recheck(message, run_id, note=""):
    run = get_run(run_id)
    if run is None:
        await message.chat.send_message(f"Run #{run_id} not found.")
        return
    if run.get("status") not in ("held", "hold", "needs_attention"):
        await message.chat.send_message(
            f"Run #{run_id} isn't held (status: {run.get('status')}). Only held / "
            "needs-attention stories can be re-checked."
        )
        return
    if note:
        kv_set(f"recheck_note_{run_id}", note[:1500])
    kv_set(f"recheck_asked_{run_id}", "1")      # so the result is sent, not kept for the summary
    update_run(run_id, status="recheck_requested")
    await message.chat.send_message(
        f"Re-check queued for #{run_id}"
        + (" with your direction." if note else ".")
        + " The agent will re-investigate it on its next tick"
        + (" applying what you said" if note else "")
        + " and send back a fuller draft if it develops enough to publish."
    )
    log.info("Recheck requested for run #%d%s", run_id, " (with direction)" if note else "")


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: reset a stuck run back to 'held' so it can be /recheck'd or killed.

    Useful when a run is frozen at 'investigating' or 'writing' due to a provider
    crash — resets it to held and clears any ghost active_agent entries."""
    if not context.args:
        await update.message.reply_text(
            "Usage: /reset <run_id>\n\n"
            "Resets a run stuck at 'investigating' or 'writing' back to 'held', "
            "clears ghost agents, and makes it available for /recheck or /kill.\n\n"
            "Use /track <id> first to check the current status."
        )
        return
    try:
        run_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Usage: /reset <run_id> — run_id must be a number.")
        return

    run = get_run(run_id)
    if run is None:
        await update.message.reply_text(f"Run #{run_id} not found.")
        return

    status = run.get("status", "")
    if status in ("published",):
        await update.message.reply_text(
            f"Run #{run_id} is already published — use /republish if you need to review it again."
        )
        return
    if status in ("killed",):
        await update.message.reply_text(
            f"Run #{run_id} is killed. Reset it anyway? Tap to confirm:",
        )

    old_status = status
    clear_agents_for_run(run_id)
    update_run(run_id, status="held")

    throughline = (run.get("throughline") or "N/A")[:120]
    await update.message.reply_text(
        f"✅ Run #{run_id} reset.\n\n"
        f"Story: {throughline}\n"
        f"Was: {old_status} → now: held\n\n"
        f"Ghost agents cleared. Use /held to recheck it, or tap Kill if it's not worth retrying."
    )
    log.info("Run #%d reset to held (was: %s) via /reset", run_id, old_status)


async def cmd_clearghosts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin: clear all stale active_agents (>30min old) and reset stuck 'running' topics."""
    cleared_agents = 0
    cleared_topics = 0
    try:
        clear_stale_agents()
        cleared_agents = 1  # clear_stale_agents doesn't return count; just run it
    except Exception as e:
        await update.message.reply_text(f"Error clearing agents: {e}")
        return
    try:
        cleared_topics = clear_stale_topics()
    except Exception as e:
        await update.message.reply_text(f"Error resetting stuck topics: {e}")
        return

    await update.message.reply_text(
        f"🧹 Ghost cleanup done.\n\n"
        f"Stale active_agents cleared (all >30min old)\n"
        f"Stuck pending_topics reset to queued: {cleared_topics}\n\n"
        f"Use /status to check the pipeline state."
    )
    log.info("Ghost cleanup done via /clearghosts; %d stuck topics reset", cleared_topics)


async def cmd_kill(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Kill a run by ID from text — no need to go through /republish first."""
    if not context.args:
        await update.message.reply_text(
            "Usage: /kill <run_id>\n\nKills a held, stuck, or pending run. "
            "Use /held or /track <id> first to confirm you have the right one."
        )
        return
    try:
        run_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Usage: /kill <run_id> — run_id must be a number.")
        return
    run = get_run(run_id)
    if run is None:
        await update.message.reply_text(f"Run #{run_id} not found.")
        return
    old_status = run.get("status", "")
    if old_status == "published":
        await update.message.reply_text(
            f"Run #{run_id} is already published — can't kill a published story. "
            "Use /republish if you need to review it."
        )
        return
    if old_status == "killed":
        await update.message.reply_text(f"Run #{run_id} is already killed.")
        return
    update_run(run_id, status="killed")
    throughline = (run.get("throughline") or "N/A")[:120]
    await update.message.reply_text(
        f"✗ Run #{run_id} killed.\n\n{throughline}\n\nWas: {old_status}"
    )
    log.info("Run #%d killed (was: %s) via /kill", run_id, old_status)


async def cmd_sources(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all active sources (yaml + DB approved) with tier/lean and a deactivate button for DB ones."""
    import yaml
    from shared.config import SOURCES_YAML

    try:
        yaml_sources = yaml.safe_load(SOURCES_YAML.read_text()).get("sources", [])
    except Exception:
        yaml_sources = []
    db_sources = get_approved_sources()

    active_yaml = [s for s in yaml_sources if s.get("status") == "active"]
    active_db   = [s for s in db_sources if s.get("status", "active") == "active"]

    if not active_yaml and not active_db:
        await update.message.reply_text("No active sources found.")
        return

    tier_icon = lambda t: {1: "🟢", 2: "🟡", 3: "🟠"}.get(int(t or 3), "⚪")

    # YAML sources — static, can't deactivate via bot
    if active_yaml:
        lines = [f"Static sources ({len(active_yaml)}) — edit sources.yaml to change:\n"]
        for s in active_yaml:
            t = s.get("tier", 3)
            lines.append(
                f"{tier_icon(t)} T{t} {s.get('name', '?')} "
                f"({s.get('platform','?')}) | {s.get('lean','?')} | {s.get('role','?')}"
            )
        await update.message.reply_text("\n".join(lines))

    # DB sources — can deactivate inline
    if active_db:
        await update.message.reply_text(f"Bot-approved sources ({len(active_db)}):")
        for s in active_db:
            src_id = s["id"]
            t = s.get("tier", 3)
            text = (
                f"{tier_icon(t)} T{t} {s.get('name','?')} ({s.get('platform','?')})\n"
                f"Handle: {s.get('handle','—')} | {s.get('lean','?')} | {s.get('role','?')}"
            )
            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton("✗ Deactivate", callback_data=f"deactivatesrc_{src_id}")
            ]])
            await update.message.reply_text(text, reply_markup=keyboard)


async def cmd_setbudget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set the daily spend cap in USD. Usage: /setbudget 0.75 (0 disables)"""
    from shared import budget

    if not context.args:
        spent, cap, over = budget.status()
        await update.message.reply_text(
            f"Daily budget: {'disabled (no cap)' if cap is None else f'${cap:.2f}'}\n"
            f"Spent today: ${spent:.4f}{'  ⚠️ cap reached — model stages parked' if over else ''}\n\n"
            "Usage: /setbudget <usd>  (e.g. /setbudget 0.75, or 0 to disable)"
        )
        return
    try:
        cap = budget.set_cap_usd(float(context.args[0].strip()))
    except ValueError as e:
        await update.message.reply_text(f"Invalid: {e}")
        return
    await update.message.reply_text(
        "Budget governor disabled — no daily cap." if cap is None
        else f"Daily budget cap set to ${cap:.2f}. Model stages park at the cap "
             f"and resume at midnight UTC."
    )
    log.info("Daily budget cap set to %s", cap)


async def cmd_pauseposting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stop autoposting reels/carousels to Instagram/YouTube (2026-08-30) —
    Anil, after a no-illustration reel and a caption-pacing issue: "I would
    rather stop posting rather than posting this shit." Drafting, review, and
    rendering keep running underneath; only the final post step pauses, so
    nothing already in flight is lost. See engine/distribution/sweep.py's
    AUTOPOST_PAUSE_KEY."""
    from shared.db import kv_set
    kv_set("autopost_paused", "1")
    await update.message.reply_text(
        "⏸ Autoposting paused — reels/carousels will build and queue as usual "
        "but won't post to Instagram/YouTube. /resumeposting to turn back on."
    )


async def cmd_resumeposting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Undo /pauseposting."""
    from shared.db import kv_set
    kv_set("autopost_paused", "")
    await update.message.reply_text("▶️ Autoposting resumed.")


async def cmd_pause(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Full engine pause (2026-08-30) — broader than /pauseposting. Anil:
    "pause thelivu". Skips the ENTIRE orchestrator tick body (run.py) — no
    news cycles, no belief desk, no autopost, no scouts, nothing runs until
    /resume. The web server and this bot are separate processes and stay up,
    so the site stays live and this command itself still works to undo it."""
    from shared.db import kv_set
    kv_set("engine_paused", "1")
    await update.message.reply_text(
        "⏸ Thelivu fully paused — no new cycles, no belief desk, no autopost, "
        "nothing runs. The site stays up and this bot stays responsive. "
        "/resume to turn everything back on."
    )


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Undo /pause."""
    from shared.db import kv_set
    kv_set("engine_paused", "")
    await update.message.reply_text("▶️ Thelivu resumed — back to normal operation.")


async def cmd_setcost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set the daily summary time (UTC). Usage: /setcost HH:MM"""
    if not context.args:
        current = kv_get("cost_report_utc") or "14:30"
        await update.message.reply_text(
            f"Current daily summary time: {current} UTC\n\n"
            "Usage: /setcost HH:MM (UTC, 24h)\n"
            "Example: /setcost 13:00 sends the summary at 6:30pm IST"
        )
        return
    raw = context.args[0].strip()
    try:
        h, m = (int(x) for x in raw.split(":"))
        assert 0 <= h <= 23 and 0 <= m <= 59
    except Exception:
        await update.message.reply_text("Invalid time. Use HH:MM (24h UTC), e.g. /setcost 14:30")
        return
    kv_set("cost_report_utc", f"{h:02d}:{m:02d}")
    ist_h = (h + 5) % 24
    ist_m = m + 30
    if ist_m >= 60:
        ist_m -= 60; ist_h = (ist_h + 1) % 24
    await update.message.reply_text(
        f"Daily summary time set to {h:02d}:{m:02d} UTC ({ist_h:02d}:{ist_m:02d} IST)."
    )
    log.info("Cost report time set to %02d:%02d UTC", h, m)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show lifetime pipeline statistics."""
    from shared.db import get_pipeline_stats
    s = get_pipeline_stats()
    by_status = s["by_status"]
    total = s["total"]
    published = by_status.get("published", 0)
    killed    = by_status.get("killed", 0)
    held      = by_status.get("held", 0) + by_status.get("hold", 0)
    kill_rate = f"{killed/total*100:.0f}%" if total else "n/a"
    pub_rate  = f"{published/total*100:.0f}%" if total else "n/a"

    lines = [
        f"Thelivu lifetime stats ({total} runs):\n",
        f"  Published:  {published}  ({pub_rate})",
        f"  Killed:     {killed}  ({kill_rate})",
        f"  Held:       {held}",
        f"  Avg tokens: {s['avg_tokens']:,} / story",
        "",
        "Top sources by publications:",
    ]
    for src in s["top_sources"]:
        t = src["total"]; p = src["published"]; k = src["killed"]
        pct = f"{p/t*100:.0f}%" if t else "?"
        lines.append(f"  {src['source']}: {p} pub / {t} total ({pct}), {k} killed")

    await update.message.reply_text("\n".join(lines))


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Search past runs by throughline keyword."""
    from shared.db import search_runs
    if not context.args:
        await update.message.reply_text("Usage: /search <keywords>\n\nSearches past runs by throughline.")
        return
    q = " ".join(context.args)
    results = search_runs(q)
    if not results:
        await update.message.reply_text(f"No runs found matching '{q}'.")
        return
    lines = [f"Search: '{q}' ({len(results)} found)\n"]
    for r in results:
        date = str(r.get("created_at", ""))[:10]
        gate = r.get("trust_gate") or "?"
        lines.append(f"#{r['id']} [{r['status']}] {date}\n  {(r['throughline'] or '')[:100]}\n  gate: {gate}")
    await update.message.reply_text("\n\n".join(lines))


async def cmd_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View or add to the investigative watchlist."""
    import yaml
    from shared.config import WATCHLIST_YAML

    if context.args and context.args[0] == "add":
        theme = " ".join(context.args[1:]).strip()
        if not theme:
            await update.message.reply_text("Usage: /watchlist add <question>")
            return
        try:
            data = yaml.safe_load(WATCHLIST_YAML.read_text()) or {}
            themes = data.get("themes") or []
            import re as _re
            slug = _re.sub(r"[^a-z0-9]+", "-", theme.lower())[:40].strip("-")
            themes.append({"id": slug, "question": theme, "status": "scoping"})
            data["themes"] = themes
            WATCHLIST_YAML.write_text(yaml.dump(data, allow_unicode=True, default_flow_style=False))
            await update.message.reply_text(f"Added to watchlist: {theme}")
        except Exception as e:
            await update.message.reply_text(f"Failed to save: {e}")
        return

    try:
        data = yaml.safe_load(WATCHLIST_YAML.read_text()) or {}
    except Exception:
        await update.message.reply_text("Watchlist not found or unreadable.")
        return

    themes = data.get("themes") or []
    if not themes:
        await update.message.reply_text("Watchlist is empty. Add with /watchlist add <question>")
        return

    status_icon = {"scoping": "🔍", "records-pending": "📋", "verifying": "🔎",
                   "ready-to-write": "✅", "parked": "⏸", "killed": "✗"}
    lines = [f"Watchlist ({len(themes)} themes):\n"]
    for t in themes:
        icon = status_icon.get(t.get("status", "scoping"), "•")
        q = t.get("question", t.get("id", "?"))[:120]
        lines.append(f"{icon} {q}")
    lines.append("\nAdd: /watchlist add <question>")
    await update.message.reply_text("\n".join(lines))


async def cmd_setinterval(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Set the RSS cycle interval in hours."""
    if not context.args:
        current = kv_get("check_interval_hours") or "6"
        await update.message.reply_text(
            f"Current RSS cycle interval: {current}h\n\n"
            "Usage: /setinterval <hours> (1–24)\nExample: /setinterval 4"
        )
        return
    try:
        hours = int(context.args[0])
        assert 1 <= hours <= 24
    except Exception:
        await update.message.reply_text("Usage: /setinterval <hours> (1–24)")
        return
    kv_set("check_interval_hours", str(hours))
    await update.message.reply_text(f"RSS cycle interval set to {hours}h. Takes effect next tick.")
    log.info("Check interval set to %dh via /setinterval", hours)


async def cmd_republish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Reset a run that was already published (or wrongly marked published) back
    to review, then re-send the draft with Approve/Kill/Hold buttons.

    Recovery path for runs that left the human gate in error. The reset only
    touches the database — a bad post already on the channel must be deleted
    there by hand."""
    if not context.args:
        await update.message.reply_text(
            "Usage: /republish [run_id]\n\n"
            "Resets a run back to review and re-sends the draft with buttons. "
            "Use it when a run was published in error and you want to approve it again."
        )
        return
    try:
        run_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Usage: /republish [run_id] — run_id must be a number.")
        return

    existing = get_run(run_id)
    if existing is None:
        await update.message.reply_text(f"Run #{run_id} not found.")
        return
    if not (existing.get("draft_text") or "").strip():
        # /republish is documented for runs that WERE published (so had a
        # draft) and need another pass — not for a run that was HELD/killed
        # before ever reaching the writer. Calling it on one of those used to
        # silently flip status to pending_human with Approve/Kill/Hold buttons
        # over nothing to review — found 2026-08-17 auditing run #180, which
        # got left in exactly that state (trust_gate still 'HOLD', no draft).
        # Tapping Approve there would have tried to publish an empty draft.
        await update.message.reply_text(
            f"Run #{run_id} has no draft text — it was never written (status "
            f"'{existing.get('status')}', trust_gate '{existing.get('trust_gate')}'). "
            f"/republish is for undoing a real publication, not for a run that "
            f"never reached the writer. Use /recheck {run_id} to send it back "
            f"through, or /kill {run_id} if it's not worth pursuing."
        )
        return

    run = reset_run_for_review(run_id)
    if run is None:
        await update.message.reply_text(f"Run #{run_id} not found.")
        return

    draft = run.get("draft_text") or ""
    throughline = (run.get("throughline") or "Untitled")[:120]
    gate = run.get("trust_gate") or "pending"

    await update.message.reply_text(
        f"Run #{run_id} reset to review; any prior publication record was cleared.\n"
        f"⚠️ If a bad post reached the channel, delete it there by hand — this only resets the database.\n\n"
        f"Re-read the draft below, then tap to decide."
    )

    if draft:
        for chunk in _split_chunks(draft):
            await update.message.reply_text(chunk)
            time.sleep(0.3)

    summary = f"#{run_id} — {throughline}\n{gate} | ready for your decision"
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✓ Approve", callback_data=f"approve_{run_id}"),
        InlineKeyboardButton("✗ Kill",    callback_data=f"kill_{run_id}"),
        InlineKeyboardButton("⏸ Hold",   callback_data=f"hold_{run_id}"),
    ]])
    await update.message.reply_text(summary, reply_markup=keyboard)
    log.info("Run #%d reset for re-review via /republish", run_id)


# ---------------------------------------------------------------------------
# Inline button callbacks (the human gate)
# ---------------------------------------------------------------------------

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data.startswith("inbox"):
        await _handle_inbox(query)
        return
    # Telegram hands over an old card without its text, so both are looked up with a default.
    shown = getattr(query.message, "text", None) or getattr(query.message, "caption", None) or ""
    if not shown.startswith(_INBOX_MARK):
        await _decide(query)
        return
    # A card from /inbox: act on it, then put the next one up in its place.
    from shared import inbox
    key = _inbox_key(query.data)
    before = await asyncio.to_thread(inbox.items)
    await _decide(query)
    await _inbox_next(query.message, key, before)


async def _decide(query):
    data = query.data  # e.g. "approve_42" or "investigate_scout"
    parts = data.split("_", 1)
    if len(parts) != 2:
        await query.message.chat.send_message("Unrecognised action.")
        return

    action, payload = parts

    # Non-run-id actions handled first
    if action == "investigate" and payload == "scout":
        await _handle_investigate_scout(query)
        return
    if action in ("lfscript", "lfpost", "lfdrop"):
        try:
            qid = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad long-form ID.")
            return
        if action == "lfscript":
            await _handle_longform_script_ok(query, qid)
        elif action == "lfpost":
            await _handle_longform_post(query, qid)
        else:
            await _handle_longform_drop(query, qid)
        return

    if action == "digadv":
        try:
            kv_set("advance_dig_id", str(int(payload)))
        except ValueError:
            await query.message.chat.send_message("Bad dig ID.")
            return
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await query.message.chat.send_message(
            f"Advancing dig #{payload} — the next step is saved to the dig in the command center. "
            "You hear here when it is ready to write.")
        return
    if action == "digpark":
        from shared.db import add_dig_update, update_dig
        dig_id = int(payload)
        update_dig(dig_id, status="parked", next_action_at=None)
        add_dig_update(dig_id, "Parked by the owner from /inbox.", kind="note")
        await query.message.chat.send_message(f"Dig #{dig_id} parked.")
        return
    if action == "digpromote":
        if kv_get("promote_dig_id") not in (None, "", payload):      # the engine takes one at a time
            await query.message.chat.send_message(f"Dig #{payload} not sent: another one is being picked up. Try again in a few minutes.")
            return
        try:
            kv_set("promote_dig_id", str(int(payload)))
        except ValueError:
            await query.message.chat.send_message("Bad dig ID.")
            return
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await query.message.chat.send_message(
            f"Promoting dig #{payload} to the pipeline — the draft will come back to your gate.")
        return
    if action == "addsrc":
        try:
            proposal_id = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad proposal ID.")
            return
        await _handle_addsrc(query, proposal_id)
        return
    if action == "skipsrc":
        try:
            proposal_id = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad proposal ID.")
            return
        await _handle_skipsrc(query, proposal_id)
        return
    if action == "deactivatesrc":
        try:
            src_id = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad source ID.")
            return
        await _handle_deactivatesrc(query, src_id)
        return
    if action in ("carouselapprove", "carouselkill"):
        try:
            carousel_id = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad carousel ID.")
            return
        carousel = get_carousel_run(carousel_id)
        if carousel is None:
            await query.message.chat.send_message(f"Carousel #{carousel_id} not found in database.")
            return
        if action == "carouselapprove":
            await _handle_carousel_approve(query, carousel_id, carousel)
        else:
            await _handle_carousel_kill(query, carousel_id)
        return

    if action in ("reelapprove", "reelkill"):
        try:
            reel_id = int(payload)
        except ValueError:
            await query.message.chat.send_message("Bad reel ID.")
            return
        reel = get_reel(reel_id)
        if reel is None:
            await query.message.chat.send_message(f"Reel #{reel_id} not found in database.")
            return
        if action == "reelapprove":
            await _handle_reel_approve(query, reel_id, reel)
        else:
            await _handle_reel_kill(query, reel_id)
        return

    # All remaining actions operate on a pipeline run
    try:
        run_id = int(payload)
    except ValueError:
        await query.message.chat.send_message("Bad run ID.")
        return

    run = get_run(run_id)
    if run is None:
        await query.message.chat.send_message(f"Run #{run_id} not found in database.")
        return

    if action == "approve":
        await _handle_approve(query, run_id, run)
    elif action == "kill":
        await _handle_kill(query, run_id)
    elif action == "hold":
        await _handle_hold(query, run_id)
    elif action == "recheck":
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await _request_recheck(query.message, run_id)
    else:
        await query.message.chat.send_message(f"Unknown action: {action}")


async def _handle_investigate_scout(query):
    """Queue the latest story-scout brief as a topic for immediate investigation."""
    brief = kv_get("latest_scout_brief")
    if not brief:
        await query.message.chat.send_message(
            "No scout brief found in store — the brief may have been overwritten or expired. "
            "Run /scoutnow to get a fresh one."
        )
        return
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    queue_topic(f"[SCOUT DIG] {brief[:800]}", source="story-scout-manual")
    await query.message.chat.send_message(
        "Scout dig queued for investigation. The agent will pick it up within 2 minutes "
        "and send you the full draft when ready."
    )
    log.info("Scout brief queued for investigation via button")


async def _handle_addsrc(query, proposal_id):
    source = approve_proposal(proposal_id)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    if source:
        await query.message.chat.send_message(
            f"Source added: {source['name']}\n"
            f"It will be picked up on the next RSS cycle."
        )
        log.info("Source approved: %s (#%d)", source["name"], proposal_id)
    else:
        await query.message.chat.send_message(f"Proposal #{proposal_id} not found.")


async def _handle_skipsrc(query, proposal_id):
    skip_proposal(proposal_id)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(f"Source proposal #{proposal_id} skipped.")
    log.info("Source skipped: proposal #%d", proposal_id)


async def _handle_deactivatesrc(query, src_id):
    ok = deactivate_approved_source(src_id)
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    if ok:
        await query.message.chat.send_message(
            f"Source #{src_id} deactivated. It will be skipped from the next RSS cycle."
        )
        log.info("Source #%d deactivated via /sources", src_id)
    else:
        await query.message.chat.send_message(f"Source #{src_id} not found.")


async def _handle_approve(query, run_id, run):
    if run["status"] == "published":
        await query.message.chat.send_message(f"Run #{run_id} was already published.")
        return

    draft = run.get("draft_text") or ""
    if not draft:
        await query.message.chat.send_message(f"Run #{run_id} has no draft text. Cannot publish.")
        return

    # The publisher is "deliberately the dumbest stage": it formats, posts, and
    # logs — it never alters the article's substance (see publisher/SKILL.md).
    # The draft the human reviewed and approved is exactly what gets posted; we
    # do NOT run a free-form LLM over an approved article (that risks rewriting
    # it, and once posted a conversational meta-message instead of the article).
    #
    # Preferred presentation: the self-hosted article page (/a/<slug> on our
    # own domain — Telegraph is out of the article path, see
    # docs/article-hosting.md) + a short HTML teaser in the channel. If
    # anything in that path fails, fall back to the chunked plain-text post —
    # approval must never hard-fail.
    # Publish via the ONE shared flow (publishing/publish.py) — the dashboard
    # calls the exact same code, so the two paths can never drift again (that
    # divergence is what produced link-less posts with no article page). It does
    # the article page + slug + teaser + bio link + linked carousel, with the
    # plain-text fallback baked in.
    from publishing.publish import publish_run
    res = publish_run(run_id, approved_by_human=True)
    if not res.get("ok"):
        # The run is still pending_human (publish failed before marking published),
        # so a retry re-runs the same approve path.
        retry_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔁 Retry publish", callback_data=f"approve_{run_id}"),
            InlineKeyboardButton("✗ Kill",           callback_data=f"kill_{run_id}"),
        ]])
        await query.message.chat.send_message(
            f"Failed to publish run #{run_id}:\n{res.get('error')}\n\nTap Retry to try again.",
            reply_markup=retry_kb)
        log.error("Publish failed for run #%d: %s", run_id, res.get("error"))
        return
    msg_ids, how = res["msg_ids"], res["how"]

    # Remove the inline keyboard from the original summary message
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

    # Build a direct link to the published post
    channel_link = ""
    if msg_ids and TELEGRAM_CHANNEL_ID:
        ch = TELEGRAM_CHANNEL_ID.lstrip("@")
        try:
            ch_int = int(ch.removeprefix("-100"))
            channel_link = f"\nt.me/c/{ch_int}/{msg_ids[0]}"
        except ValueError:
            channel_link = f"\nt.me/{ch}/{msg_ids[0]}"

    await query.message.chat.send_message(
        f"Published run #{run_id} ✓ ({how})\n"
        f"{len(msg_ids)} message(s) posted to {TELEGRAM_CHANNEL_ID}.{channel_link}"
    )
    log.info("Published run #%d (%s, %d msgs)", run_id, how, len(msg_ids))


async def _handle_kill(query, run_id):
    update_run(run_id, status="killed")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(f"Story #{run_id} killed.")
    log.info("Killed run #%d", run_id)


async def _handle_hold(query, run_id):
    update_run(run_id, status="held")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("🔄 Re-check now", callback_data=f"recheck_{run_id}"),
        InlineKeyboardButton("✗ Kill it",       callback_data=f"kill_{run_id}"),
    ]])
    await query.message.chat.send_message(
        f"Story #{run_id} held.\n\nRe-check it when there's more to find, or kill it if it's a dead end.",
        reply_markup=keyboard,
    )
    log.info("Held run #%d", run_id)


async def _handle_carousel_approve(query, carousel_id, carousel):
    if carousel["status"] == "posted":
        await query.message.chat.send_message(f"Carousel #{carousel_id} was already posted.")
        return

    # image_url per slide is hosted by the orchestrator right after rendering
    # (self-hosted file server) — this bot runs as a separate Railway service
    # with its own filesystem, so it can't read local image_paths written by
    # that process. See process_queued_carousels() in engine/agents/orchestrator.py.
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

    # One shared path for the bot and the dashboard (dedupe + cap 10 + publish).
    from publishing.publish import post_carousel_run
    res = post_carousel_run(carousel_id)
    if res.get("ok"):
        link_line = f"\n{res['permalink']}" if res.get("permalink") else ""
        await query.message.chat.send_message(
            f"Posted {res['count']}-slide carousel #{carousel_id} to Instagram ✓{link_line}")
        log.info("Posted carousel #%d to Instagram (media %s)", carousel_id, res.get("media_id"))
    elif res.get("needs_config"):
        await query.message.chat.send_message(
            f"Carousel #{carousel_id} approved — but Instagram isn't configured yet "
            f"(set IG_USER_ID / IG_ACCESS_TOKEN once the Meta app is ready). "
            f"The slides are above in this chat — post them manually for now.")
    else:
        # Offer a one-tap retry — the carousel is still pending_review (post failed,
        # not marked posted), so re-tapping runs the same shared post path again.
        retry_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔁 Retry post", callback_data=f"carouselapprove_{carousel_id}"),
            InlineKeyboardButton("✗ Kill",        callback_data=f"carouselkill_{carousel_id}"),
        ]])
        await query.message.chat.send_message(
            f"Instagram publish failed for carousel #{carousel_id}:\n{res.get('error')}\n\n"
            "Often a transient Meta error — tap Retry.", reply_markup=retry_kb)


async def _handle_carousel_kill(query, carousel_id):
    update_carousel_run(carousel_id, status="killed")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(f"Carousel #{carousel_id} killed.")
    log.info("Killed carousel #%d", carousel_id)


async def _handle_reel_approve(query, reel_id, reel):
    """Mirrors _handle_carousel_approve exactly — same shared publish path
    (publishing/publish.py::post_reel_run), same one-tap-retry-on-failure
    shape. This is the ONLY place a reel gets posted from Telegram; the
    reel_worker that builds/pushes reels never has IG credentials."""
    if reel.get("status") == "posted":
        await query.message.chat.send_message(f"Reel #{reel_id} was already posted.")
        return
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

    from publishing.publish import post_reel_run
    res = post_reel_run(reel_id)
    if res.get("ok"):
        link_line = f"\n{res['permalink']}" if res.get("permalink") else ""
        await query.message.chat.send_message(f"Posted reel #{reel_id} to Instagram ✓{link_line}")
        log.info("Posted reel #%d to Instagram (media %s)", reel_id, res.get("media_id"))
    elif res.get("needs_config"):
        await query.message.chat.send_message(
            f"Reel #{reel_id} approved — but Instagram isn't configured yet "
            f"(set IG_USER_ID / IG_ACCESS_TOKEN). Post it manually for now.")
    else:
        retry_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔁 Retry post", callback_data=f"reelapprove_{reel_id}"),
            InlineKeyboardButton("✗ Kill",        callback_data=f"reelkill_{reel_id}"),
        ]])
        await query.message.chat.send_message(
            f"Instagram publish failed for reel #{reel_id}:\n{res.get('error')}\n\n"
            "Often a transient Meta error — tap Retry.", reply_markup=retry_kb)


async def _handle_longform_script_ok(query, queue_id):
    """GATE 1 — Anil has READ the script against the record.

    This is the gate the pipeline may never pass for itself: a script can be
    wrong about a fact in a way no amount of watching the finished video
    reveals. Approving here is what releases ~an hour of narration on the
    reel-worker's only voice server, which is why it is not spent earlier.
    """
    from publishing import longform
    try:
        longform.advance(queue_id, longform.SCRIPTED, longform.SCRIPT_OK, by="telegram")
    except Exception as e:
        await query.message.chat.send_message(f"Could not approve: {e}")
        return
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(
        f"✅ Script #{queue_id} approved. Rendering is released — it runs "
        f"overnight and comes back here to watch before anything is posted.")
    log.info("Long-form script #%s approved", queue_id)


async def _handle_longform_post(query, queue_id):
    """GATE 2 — Anil has WATCHED the video. This is the only path to YouTube."""
    from publishing import longform
    if kv_get("post_longform_id") not in (None, "", str(queue_id)):  # the engine publishes one at a time
        await query.message.chat.send_message(f"Long-form #{queue_id} not posted: another one is still publishing. Try again in a few minutes.")
        return
    try:
        longform.advance(queue_id, longform.RENDERED, longform.POSTED, by="telegram")
    except Exception as e:
        await query.message.chat.send_message(f"Could not post: {e}")
        return
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    kv_set("post_longform_id", str(queue_id))
    await query.message.chat.send_message(f"📤 Long-form #{queue_id} queued to publish on YouTube.")
    log.info("Long-form #%s approved for posting", queue_id)


async def _handle_longform_drop(query, queue_id):
    """Reject at either gate. A story can turn out wrong at any point.

    Goes through longform_build.drop() rather than writing the status
    directly: by gate 2 there is an UNLISTED video sitting on the channel that
    only exists to be reviewed, and a "no" that leaves it there is a no that
    did not take.
    """
    try:
        from publishing.longform_build import drop
        drop(queue_id)
    except Exception as e:
        # The rejection must land even if YouTube is unreachable.
        log.warning("longform drop #%s fell back to status-only: %s", queue_id, e)
        from shared.db import set_longform_status
        set_longform_status(queue_id, "dropped")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(f"Long-form #{queue_id} dropped.")
    log.info("Long-form #%s dropped", queue_id)


async def _handle_reel_kill(query, reel_id):
    update_reel(reel_id, status="killed")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.chat.send_message(f"Reel #{reel_id} killed.")
    log.info("Killed reel #%d", reel_id)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def _post_init(app):
    from telegram import BotCommand
    try:
        await app.bot.set_my_commands([
            BotCommand("inbox",    "Go through what is waiting on you"),
            BotCommand("topic",    "Submit a story to investigate now"),
            BotCommand("remake",   "Redo a reel with notes: /remake <id> <notes>"),
            BotCommand("track",    "Check status of current or recent story"),
            BotCommand("drafts",   "List all drafts pending your review"),
            BotCommand("held",     "List held stories you can re-develop"),
            BotCommand("recheck",  "Re-investigate a held story fresh by id"),
            BotCommand("reset",    "Reset a stuck run back to held (admin)"),
            BotCommand("republish","Reset a published run back to review by id"),
            BotCommand("queue",    "What's running, queued, and when next cycle fires"),
            BotCommand("runnow",   "Trigger an RSS cycle immediately"),
            BotCommand("feeds",    "List active RSS sources"),
            BotCommand("addfeed",  "Add a YouTube channel for evaluation"),
            BotCommand("help",     "What each card means + command list"),
            BotCommand("links",    "Manage the link-in-bio page"),
            BotCommand("scoutnow", "Signal source scout to run now"),
            BotCommand("status",   "Story counts: pending / published / held / killed"),
            BotCommand("cost",     "API spend today / month / all-time in ₹"),
        ])
        log.info("Bot command menu registered.")
    except Exception as e:
        log.warning("Could not set bot commands (rate limit?): %s", e)


def main():
    if not TELEGRAM_BOT_TOKEN:
        log.error("TELEGRAM_BOT_TOKEN not set.")
        sys.exit(1)

    init_db()
    log.info("Thelivu bot starting...")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).post_init(_post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CommandHandler("track", cmd_track))
    app.add_handler(CommandHandler("feeds", cmd_feeds))
    app.add_handler(CommandHandler("addfeed", cmd_addfeed))
    app.add_handler(CommandHandler("dig", cmd_dig))
    app.add_handler(CommandHandler("priors", cmd_priors))
    app.add_handler(CommandHandler("inbox", cmd_inbox))
    app.add_handler(CommandHandler("pending", cmd_inbox))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("links", cmd_links))
    app.add_handler(CommandHandler("addlink", cmd_addlink))
    app.add_handler(CommandHandler("dellink", cmd_dellink))
    app.add_handler(CommandHandler("pinlink", cmd_pinlink))
    app.add_handler(CommandHandler("scoutnow", cmd_scoutnow))
    app.add_handler(CommandHandler("drafts", cmd_drafts))
    app.add_handler(CommandHandler("cost", cmd_cost))
    app.add_handler(CommandHandler("topic", cmd_topic))
    app.add_handler(CommandHandler("remake", cmd_remake))
    app.add_handler(CommandHandler("longform", cmd_longform))
    app.add_handler(CommandHandler("runnow", cmd_runnow))
    app.add_handler(CommandHandler("republish", cmd_republish))
    app.add_handler(CommandHandler("held", cmd_held))
    app.add_handler(CommandHandler("reels", cmd_reels))
    app.add_handler(CommandHandler("recheck", cmd_recheck))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("clearghosts", cmd_clearghosts))
    app.add_handler(CommandHandler("kill", cmd_kill))
    app.add_handler(CommandHandler("sources", cmd_sources))
    app.add_handler(CommandHandler("setcost", cmd_setcost))
    app.add_handler(CommandHandler("setbudget", cmd_setbudget))
    app.add_handler(CommandHandler("pauseposting", cmd_pauseposting))
    app.add_handler(CommandHandler("resumeposting", cmd_resumeposting))
    app.add_handler(CommandHandler("pause", cmd_pause))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("watchlist", cmd_watchlist))
    app.add_handler(CommandHandler("setinterval", cmd_setinterval))
    app.add_handler(CallbackQueryHandler(button_callback))

    log.info("Polling for updates. Human gate active.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
