"""One Telegram message a day, in place of a stream of notices.

It replaces the cost report, the health digest and every notice that needs nothing from
the owner. Those are all still saved to engine_events, which the command center shows in
full. Anything that does need the owner is sent when it happens.
"""
import logging
import re
from datetime import datetime, timezone

log = logging.getLogger("daily_summary")

SENT_KEY = "daily_summary_sent_on"
LAST_EVENT_KEY = "daily_summary_last_event"
MAX_LINES = 5          # per section; the rest is a count


def due(now_utc):
    """True once the configured time (/setcost, default 14:30 UTC) has passed and today's has not gone.

    Kept in the database: the old cost report remembered this in memory, so a deploy in the
    same hour sent it again."""
    from shared.db import kv_get
    try:
        h, m = (int(x) for x in (kv_get("cost_report_utc") or "14:30").split(":"))
    except ValueError:
        h, m = 14, 30
    return (now_utc.hour, now_utc.minute) >= (h, m) and kv_get(SENT_KEY) != now_utc.date().isoformat()


def grouped(titles):
    """[(title, count)], most frequent first. Titles differing only in numbers are one problem."""
    seen = {}
    for t in titles:
        key = re.sub(r"\d+", "#", t)
        first, n = seen.get(key, (t, 0))
        seen[key] = (first, n + 1)
    return sorted(seen.values(), key=lambda p: -p[1])


def _listed(pairs):
    lines = [f"• {t[:140]}" + (f" ({n} times)" if n > 1 else "") for t, n in pairs[:MAX_LINES]]
    if len(pairs) > MAX_LINES:
        lines.append(f"• and {len(pairs) - MAX_LINES} more")
    return lines


def _health():
    """What is not working, with the digger's many sources as one line."""
    from shared.health import BROKEN, UNKNOWN, run_all
    bad = [c for c in run_all(include_models=False)
           if c.status in (BROKEN, UNKNOWN) and c.name != "reels held"]     # held reels are in the inbox
    sources = [c for c in bad if c.name.startswith("digger/")]
    out = [(f"{c.name}: {c.detail}", 1) for c in bad if c not in sources]
    if sources:
        names = ", ".join(c.name.split("/", 1)[1] for c in sources[:3])
        out.append((f"{len(sources)} audit source(s) finding nothing: {names}"
                    + (" and others" if len(sources) > 3 else ""), 1))
    return out


def _spend():
    from shared.costs import USD_TO_INR, cost_usd
    from shared.db import get_cost_report_data
    data = get_cost_report_data()
    day = sum(cost_usd(r["model"] or "unknown", r["today_in"], r["today_out"]) for r in data["by_model"])
    month = sum(cost_usd(r["model"] or "unknown", r["month_in"], r["month_out"]) for r in data["by_model"])
    return f"Spend: ₹{day * USD_TO_INR:.0f} today, ₹{month * USD_TO_INR:.0f} this month (/cost)"


def _went_out():
    from shared.db import _is_postgres
    from shared.inbox import _rows
    since = "NOW() - INTERVAL '24 hours'" if _is_postgres() else "datetime('now', '-24 hours')"
    stories = _rows("SELECT p.id, r.throughline FROM publications p JOIN pipeline_runs r ON r.id = p.run_id "
                    f"WHERE p.published_at > {since} ORDER BY p.id")
    lines = [f"• {(s['throughline'] or 'Untitled')[:140]}" for s in stories[:MAX_LINES]]
    if len(stories) > MAX_LINES:
        lines.append(f"• and {len(stories) - MAX_LINES} more stories")
    for table, what in (("reels", "reel"), ("carousel_runs", "carousel")):
        n = _rows(f"SELECT COUNT(*) AS n FROM {table} WHERE status = 'posted' AND posted_at > {since}")[0]["n"]
        if n:
            lines.append(f"• {n} {what}{'s' if n > 1 else ''} on Instagram")
    return lines


def _events():
    """Events since the last summary that were kept for it or that Telegram refused, oldest first."""
    from shared.db import _is_postgres, kv_get
    from shared.inbox import _rows
    last = int(kv_get(LAST_EVENT_KEY) or 0)
    recent = "NOW() - INTERVAL '2 days'" if _is_postgres() else "datetime('now', '-2 days')"
    return _rows(f"SELECT id, level, title FROM engine_events WHERE id > {last} "
                 f"AND created_at > {recent} AND tg_message_id IS NULL AND tg_error IS NOT NULL ORDER BY id")


def _part(name, fn, default):
    try:
        return fn()
    except Exception as e:                                  # noqa: BLE001
        log.warning("daily summary: %s failed: %s", name, e, exc_info=True)
        return default


def build(now_utc):
    """(text, newest event id). A section that fails says so rather than reading as empty."""
    from shared.inbox import counts_line, items
    failed = "could not be read, so check the command center"
    lines = [f"Thelivu, {now_utc.strftime('%a')} {now_utc.day} {now_utc.strftime('%b')}", ""]

    waiting = _part("inbox", items, None)
    if waiting is None:
        lines.append(f"Waiting on you: {failed}.")
    elif waiting:
        lines.append(f"Waiting on you: {counts_line(waiting)}. Send /inbox to go through them.")
    else:
        lines.append("Nothing is waiting on you.")

    went = _part("went out", _went_out, [f"• {failed}"])
    lines += ["", "Went out:"] + went if went else ["", "Nothing went out in the last 24 hours."]

    events = _part("events", _events, None)
    bad = [e["title"] for e in events or [] if e["level"] in ("warn", "error")]
    problems = _part("health", _health, [(f"health checks {failed}", 1)]) + grouped(bad)
    if events is None:
        problems.append((f"today's notices {failed}", 1))
    if problems:
        lines += ["", "Not working or stopped:"] + _listed(problems)
    rest = len(events or []) - len(bad)
    lines += ["", _part("spend", _spend, f"Spend {failed}.")]
    if rest:
        lines.append(f"{rest} routine notice{'s' if rest > 1 else ''} kept in the command center.")
    return "\n".join(lines), max((e["id"] for e in events or []), default=None)


def send_if_due(now_utc=None):
    """Send today's summary if it is time. Marked sent only once Telegram has taken it."""
    from shared.db import kv_set
    from shared.notify import send
    now_utc = now_utc or datetime.now(timezone.utc)
    if not due(now_utc):
        return False
    text, last = build(now_utc)
    if not send(text):
        return False
    kv_set(SENT_KEY, now_utc.date().isoformat())
    if last:
        kv_set(LAST_EVENT_KEY, str(last))
    return True
