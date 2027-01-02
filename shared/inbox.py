"""Everything waiting on the owner, in one ordered list.

The Telegram chat is a stream: a card needing a tap scrolls away under whatever came
after it. The database already knows what is undecided, so the bot's /inbox reads it from
here, one item at a time, and old messages in the chat can be ignored or deleted.
"""
import json
from datetime import datetime, timedelta, timezone

DESKS = ("news", "ek", "gk")
# One-off decisions first, then the long tail.
LABELS = {
    "reel": "reel", "longform": "long video", "draft": "draft", "dig": "investigation ready to write",
    "held": "story on hold", "halted": "story that stopped part way",
    "carousel": "carousel", "source": "suggested source",
}
OLD_DAYS = 14
# Kinds that pile up and can be cleared together. Reels, drafts and long videos always go one by one.
BULK = ("held", "halted", "carousel", "source")
BULK_MAX = 40          # never more than the confirmation message can name
_PLURAL = {"held": "stories on hold", "halted": "stories that stopped part way", "dig": "investigations ready to write"}


def label(kind, n=1):
    return LABELS[kind] if n == 1 else _PLURAL.get(kind, LABELS[kind] + "s")


def _rows(sql):
    from shared.db import _conn, _fetchall
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        return _fetchall(cur)
    finally:
        conn.close()


def _when(value):
    try:
        dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def items():
    """[{kind, id, title, why, since}] in the order to decide them, newest first within a kind."""
    from publishing.longform import awaiting_review
    from shared.db import get_pending_proposals, list_digs
    out = []

    def add(kind, id_, title, why="", since=None, **extra):
        out.append({"kind": kind, "id": id_, "key": f"{kind}:{id_}", "title": (title or "Untitled").strip(),
                    "why": (why or "").strip(), "since": _when(since), **extra})

    from engine.distribution.gate import social_blocked
    from engine.distribution.sweep import _autopublish_eligible

    def posts_itself(r):
        """A reel or carousel the posting sweep will take on its own is not waiting on anyone."""
        run = {"id": r["run_id"], "created_at": r["run_created"], "status": r["run_status"], "review_text": r["review_text"]}
        return _autopublish_eligible(run) and not social_blocked(run)

    # A stopped story's leftover reel or carousel is nobody's decision, so only live runs count.
    live = "p.status IN ('published', 'animate')"
    run_cols = "p.throughline, p.created_at AS run_created, p.status AS run_status, p.review_text"

    for r in _rows(f"SELECT r.id, r.run_id, r.status, r.notes, r.created_at, {run_cols} "
                   f"FROM reels r JOIN pipeline_runs p ON p.id = r.run_id WHERE (r.status = 'held' OR (r.status = 'ready' AND {live})) "
                   "AND NOT EXISTS (SELECT 1 FROM reels x WHERE x.run_id = r.run_id "
                   "AND (x.status = 'posted' OR (x.id > r.id AND x.status IN ('held', 'ready')))) "
                   "ORDER BY r.id DESC"):
        if r["status"] == "held" or not posts_itself(r):
            add("reel", r["id"], r["throughline"], r["notes"], r["created_at"])
    for r in awaiting_review():
        add("longform", r["id"], r["title"], r["action"], r["since"], state=r["state"])
    desks = ", ".join(f"'{d}'" for d in DESKS)
    runs = _rows("SELECT id, desk, throughline, status, trust_gate, legal_flag, created_at, "
                 "COALESCE(draft_text, '') <> '' AS has_draft FROM pipeline_runs "
                 f"WHERE status IN ('pending_human', 'held', 'hold', 'needs_attention') AND desk IN ({desks}) ORDER BY id DESC")
    for r in runs:
        if r["status"] == "pending_human":
            add("draft", r["id"], r["throughline"], "carries a legal flag" if r["legal_flag"] else "", r["created_at"])
    sent_on = {r["dig_id"] for r in _rows("SELECT dig_id FROM dig_updates WHERE kind = 'promoted'")}
    for d in list_digs(include_closed=False):
        if d["status"] == "ready-to-write" and d["id"] not in sent_on:
            add("dig", d["id"], d["title"], "", d.get("updated_at"))
    for r in runs:
        if r["status"] in ("held", "hold"):
            add("held", r["id"], r["throughline"], {"HOLD": "the verifier wants more sources",
                                                    "FRAMING-FIX": "the verifier wants the framing fixed"}
                .get(r["trust_gate"] or "", ""), r["created_at"], has_draft=bool(r["has_draft"]))
    for r in runs:
        if r["status"] == "needs_attention":
            add("halted", r["id"], r["throughline"], "", r["created_at"])
    for c in _rows(f"SELECT c.id, c.run_id, c.created_at, {run_cols} "
                   "FROM carousel_runs c JOIN pipeline_runs p ON p.id = c.run_id "
                   f"WHERE c.status = 'pending_review' AND {live} ORDER BY c.id DESC"):
        if not posts_itself(c):
            add("carousel", c["id"], c["throughline"], "", c["created_at"])
    # The scout used to suggest the same source again every week, so one card stands for all of them.
    same = {}
    for p in reversed(get_pending_proposals()):
        same.setdefault((p["name"] or "").strip().lower(), []).append(p)
    for ps in same.values():
        add("source", ps[0]["id"], ps[0]["name"], ps[0].get("notes"), ps[0]["proposed_at"], ids=[p["id"] for p in ps])
    return out


def counts_line(all_items):
    """'2 reels, 14 stories on hold', in the order of LABELS."""
    n = {}
    for i in all_items:
        n[i["kind"]] = n.get(i["kind"], 0) + 1
    return ", ".join(f"{n[k]} {label(k, n[k])}" for k in LABELS if k in n)


def after(key, before, now_waiting):
    """The next item following `key`, given the list before and after a decision."""
    keys = [i["key"] for i in before]
    rest = keys[keys.index(key) + 1:] if key in keys else keys
    live = {i["key"]: i for i in now_waiting}
    return next((live[k] for k in rest if k in live), None)


def old(kind, all_items, now=None):
    """The items of one bulk kind older than OLD_DAYS, oldest first, capped at BULK_MAX."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=OLD_DAYS)
    hit = [i for i in all_items if i["kind"] == kind and i["since"] and i["since"] < cutoff]
    return sorted(hit, key=lambda i: i["since"])[:BULK_MAX]


_TABLE = {"held": "pipeline_runs", "halted": "pipeline_runs", "carousel": "carousel_runs", "source": "source_proposals"}
_WAITING = {"held": ("held", "hold"), "halted": ("needs_attention",), "carousel": ("pending_review",), "source": ("pending",)}
# 'expired', not 'killed', for a story: the learning loop reads a kill as "this was a bad lead",
# and clearing a pile says nothing about any one of them.
_CLEARED = {"held": "expired", "halted": "expired", "carousel": "killed", "source": "skipped"}


def _move(kind, id_, to, only_from):
    """Change one status if it is still one of `only_from`. Returns True if it changed."""
    from shared.db import _conn, _is_postgres
    ph = "%s" if _is_postgres() else "?"
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE {_TABLE[kind]} SET status = {ph} WHERE id = {ph} "
                    f"AND status IN ({', '.join([ph] * len(only_from))})", (to, id_, *only_from))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def offer_clear(kind, shown):
    """Remember exactly which items the owner was shown, and return the token for the button."""
    from shared.db import kv_set
    token = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S%f")
    kv_set(f"inbox_clear_{token}", json.dumps({"kind": kind, "ids": [n for i in shown for n in i.get("ids", [i["id"]])]}))
    return token


def _offer(token):
    from shared.db import kv_get
    raw = kv_get(f"inbox_clear_{token}")
    return json.loads(raw) if raw else None


def clear(token):
    """Clear the items shown under `token` that are still waiting. Returns how many, or None."""
    from shared.db import kv_set
    o = _offer(token)
    if not o:
        return None
    if "done" in o:
        return len(o["done"])
    kind, done = o["kind"], []
    for id_ in o["ids"]:
        for was in _WAITING[kind]:
            if _move(kind, id_, _CLEARED[kind], (was,)):
                done.append([id_, was])
                break
    kv_set(f"inbox_clear_{token}", json.dumps({**o, "done": done}))
    return len(done)


def undo(token):
    """Put back what clear(token) cleared. Returns how many, or None."""
    from shared.db import kv_set
    o = _offer(token)
    if not o or "done" not in o:
        return None
    n = sum(_move(o["kind"], id_, was, (_CLEARED[o["kind"]],)) for id_, was in o["done"])
    kv_set(f"inbox_clear_{token}", "")
    return n
