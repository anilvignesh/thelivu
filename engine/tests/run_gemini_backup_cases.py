"""Gemini out of quota: search skills move to Claude with web search. No key, no network.

    python -m engine.tests.run_gemini_backup_cases
"""
import os
import tempfile
from types import SimpleNamespace as NS

os.environ.pop("DATABASE_URL", None)
os.environ.pop("THELIVU_GEMINI_BACKUP", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="thelivu-backup-"), "test.db")

from engine.agents import orchestrator as orch                  # noqa: E402
from engine.agents import skill_runner as sr                    # noqa: E402
from shared import quota                                        # noqa: E402
from shared.config import CLAUDE_MODEL                          # noqa: E402
from shared.costs import daily_spend_usd                        # noqa: E402
from shared.db import _conn, init_db                            # noqa: E402

FAIL = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        FAIL.append(label)
        print(f"        got {got!r}, want {want!r}")


def text(t):
    return NS(type="text", text=t)


SEARCH = NS(type="server_tool_use", name="web_search", id="s", input={"query": "q"})
RESULT = NS(type="web_search_tool_result", content=[NS(type="web_search_result")])
FAILED = NS(type="web_search_tool_result", content=NS(error_code="too_many_requests"))
GOOD = ([SEARCH, RESULT, text("Gate: "), text("READY"), text(" https://x.in/a")], "end_turn", 2)


class Claude:
    """Replays (blocks, stop_reason, searches) tuples; an exception is raised."""
    def __init__(self, *replies):
        self.calls, self.messages, self.replies = [], self, list(replies)

    def create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return NS(content=r[0], stop_reason=r[1], container=NS(id="c1"),
                  usage=NS(input_tokens=1000, output_tokens=100,
                           server_tool_use=NS(web_search_requests=r[2])))


QUOTA = RuntimeError("429 RESOURCE_EXHAUSTED. You exceeded your current quota")
gemini_calls, sent = [], []


def gemini(error):
    def run(skill, *a, **k):
        gemini_calls.append(skill)
        if error:
            raise error
        return "from gemini"
    return run


def setup(error, *replies):
    """Fresh state; returns the fake Claude."""
    conn = _conn()
    for t in ("kv_store", "token_usage", "engine_events"):
        conn.cursor().execute(f"DELETE FROM {t}")
    conn.commit()
    conn.close()
    gemini_calls.clear()
    sent.clear()
    sr._run_gemini, sr._claude_client, sr.GEMINI_BACKUP = gemini(error), Claude(*replies), True
    return sr._claude_client


def raised(fn):
    try:
        fn()
    except Exception as e:
        return e


def rows(sql):
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        return [tuple(r) for r in cur.fetchall()]
    finally:
        conn.close()


init_db()
sr.GEMINI_API_KEY = "test"
from shared import notify                                                  # noqa: E402
notify.note = lambda text, **k: sent.append(text) or True
notify.send = lambda text, **k: sent.append("AT ONCE " + text) or True
run = lambda skill="source-verifier": sr.run_skill(skill, "x", run_id=7)

print("quota used up:")
c = setup(QUOTA, GOOD, GOOD)
check("Claude's answer comes back, split sentences rejoined", run(), "Gate: READY https://x.in/a")
check("on the writing model, with Claude's own search",
      (c.calls[0]["model"], c.calls[0]["tools"][0]["type"]), (CLAUDE_MODEL, "web_search_20260318"))
check("searches are capped", c.calls[0]["tools"][0]["max_uses"], sr.BACKUP_MAX_SEARCHES)
check("the engine is not stopped", quota.is_blocked(), None)
check("the switch is on the record",
      rows("SELECT kind, run_id FROM engine_events"), [("gemini-backup", 7)])
check("Vignesh is told once, and told nothing stopped",
      (len(sent), "running on Claude" in sent[0]), (1, True))
check("in the daily summary, because nothing is needed from them", sent[0].startswith("AT ONCE"), False)
check("tokens and search fees both count as spend",
      round(daily_spend_usd(), 6), round(1000 * 2e-6 + 100 * 10e-6 + 2 * 0.01, 6))
run("news-investigator")
check("for the next hour Gemini is not asked again", gemini_calls, ["source-verifier"])
check("and no second message", len(sent), 1)
quota.clear()
sr._run_gemini = gemini(None)
check("clearing the breaker goes back to Gemini", run(), "from gemini")

print("\na long search turn:")
c = setup(QUOTA, ([SEARCH, RESULT, text("one")], "pause_turn", 1), ([RESULT, text("two")], "end_turn", 1))
check("resumes and keeps both halves", run(), "one\ntwo")
check("the paused turn goes back unchanged, in the same container",
      (len(c.calls[1]["messages"]), c.calls[1]["extra_body"]), (2, {"container": "c1"}))
check("tools never change (Sonnet 5.6 rejects that)", c.calls[0]["tools"], c.calls[1]["tools"])

print("\nwhen the backup cannot do it:")
setup(QUOTA, RuntimeError("529 overloaded"))
e = raised(run)
check("Claude down too: pause and re-queue", orch._is_provider_outage(e))
check("and the breaker opens as before", quota.is_blocked() is not None)
setup(QUOTA, ([SEARCH, FAILED, text("from memory")], "end_turn", 0))
check("searches failing is an outage, never an answer", orch._is_provider_outage(raised(run)))
setup(QUOTA, ([text("from memory")], "end_turn", 0))
e = raised(run)
check("an answer without a search is refused", type(e).__name__, "UngroundedBackup")
check("and counts against the item, not the engine",
      (orch._is_provider_outage(e), quota.is_blocked()), (False, None))
setup(QUOTA, ([SEARCH, RESULT, text("par")], "refusal", 1))
check("a refused half-answer is not used", type(raised(run)).__name__, "UngroundedBackup")

print("\nwhat does not change:")
c = setup(RuntimeError("503 UNAVAILABLE"))
check("a short Gemini outage still pauses", str(raised(run)), "503 UNAVAILABLE")
check("without calling Claude", c.calls, [])
c = setup(QUOTA)
sr.GEMINI_BACKUP = False
check("THELIVU_GEMINI_BACKUP=0 restores the full stop",
      (raised(run), c.calls, quota.is_blocked() is not None), (QUOTA, [], True))

print(f"\n{'FAILED: ' + ', '.join(FAIL) if FAIL else 'all Gemini backup cases pass'}")
raise SystemExit(bool(FAIL))
