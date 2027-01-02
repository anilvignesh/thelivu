"""One way to reach Anil on Telegram.

There were five, and they had drifted apart in ways that matter:

    run.py                      truncates at 4096, timeout 10, plain
    publishing/reel_worker.py   truncates at 4096, timeout 30, parse_mode HTML
    dashboard.py                CHUNKS, timeout 15, plain            (x2 funcs)
    command_center/api/runs.py  truncates, timeout 15, plain

So a long message was silently cut in four places and delivered whole in
one, and a message containing a '<' rendered differently depending on which
function happened to send it. None of that was decided; it accumulated.

Chunking is kept as the correct behaviour. A health digest or a review card
that runs past 4096 characters is exactly the message you do not want to
lose the end of — and the end is where the action usually is.

Never raises. A notification that fails must not take down the thing it was
reporting on; that is how a failure gets hidden by its own alert.
"""

import logging
import os

log = logging.getLogger("notify")

LIMIT = 4000          # under Telegram's 4096 so a chunk marker still fits
TIMEOUT = 20


def _config():
    return (os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            os.environ.get("TELEGRAM_DRAFT_CHAT_ID", ""))


def chunks(text, limit=LIMIT):
    """Split on line boundaries where possible, so a message never tears
    mid-sentence. A single line longer than the limit is cut, because at that
    point there is nothing better to do."""
    text = text or ""
    if len(text) <= limit:
        return [text] if text else []
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if cur:
                out.append(cur); cur = ""
            out.append(line[:limit]); line = line[limit:]
        if len(cur) + len(line) > limit:
            out.append(cur); cur = ""
        cur += line
    if cur:
        out.append(cur)
    return out


def note(text, level="info"):
    """Keep a message for the daily summary instead of sending it now.

    This is the default for anything that does not need the owner: by 2 January 2027
    the chat had so many notices that the few cards needing a tap were lost in it.
    The row also shows in the command center. If it cannot be saved, it is sent,
    because otherwise the only copy would be gone. True if kept or sent."""
    first, _, rest = (text or "").strip().partition("\n")
    try:
        import re
        from shared.db import SUMMARY_MARK, mark_event_delivery, record_event
        kind = re.sub(r"[^a-z0-9]+", "-", first.lower()).strip("-")[:60] or "note"
        event_id = record_event(kind=kind, title=first[:200], body=rest.strip(), level=level)
        mark_event_delivery(event_id, error=SUMMARY_MARK)
        return True
    except Exception as e:                                  # noqa: BLE001
        log.warning("could not save a note, sending it instead: %s", e)
        return send(text)


def should_report(same_failure, first_iso, last_iso, now, urgent_after):
    """(record it, send it at once) for a job that failed again.

    A new failure is recorded. The same one is sent at once when it has lasted
    `urgent_after`, one time, and after that recorded once a day."""
    from datetime import datetime, timedelta
    if not same_failure or not (first_iso and last_iso):
        return True, False
    first, last = datetime.fromisoformat(first_iso), datetime.fromisoformat(last_iso)
    if last - first < urgent_after:
        long_enough = now - first >= urgent_after
        return long_enough, long_enough
    return now - last >= timedelta(days=1), False


def send(text, html=False, chat_id=None, timeout=TIMEOUT):
    """Send to the draft chat, in as many parts as it takes. True if all landed.

    `html` only where a caller deliberately formats — the default is plain,
    because an unescaped '<' in a document quote is far more likely than
    intentional markup.
    """
    token, chat = _config()
    chat = chat_id or chat
    if not token or not chat:
        log.debug("telegram not configured — message dropped")
        return False

    import requests

    ok = True
    for part in chunks(text):
        body = {"chat_id": str(chat), "text": part}
        if html:
            body["parse_mode"] = "HTML"
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json=body, timeout=timeout)
            if r.status_code != 200:
                log.warning("telegram send failed: %s %s",
                            r.status_code, r.text[:160])
                ok = False
        except Exception as e:                              # noqa: BLE001
            log.warning("telegram send failed: %s", e)
            ok = False
    return ok
