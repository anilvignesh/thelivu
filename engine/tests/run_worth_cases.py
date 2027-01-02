"""Only a story that needs telling becomes a reel or posts itself.

    python -m engine.tests.run_worth_cases

No network, no keys, no database. The model's replies are played back, so these prove what the code does with an answer; they do not
measure how well the model judges.
"""
import sys
import types

import shared.db
from engine.distribution import sweep, worth
from publishing.animate import articles, auto

_fails = []
EV = ["Of 120 samples, 74 drinking water samples were found contaminated and 31 children were treated for jaundice."]
HARM = {"answer": "yes", "quote": "31 children were treated for jaundice", "why": "Children fell ill."}
NOW = {"current": "yes", "covered": "no", "why": "No national report found."}


def check(name, got, want):
    if got != want:
        _fails.append(name)
    print(f"  {'PASS' if got == want else 'FAIL'}  {name}" + ("" if got == want else f"\n        got {got!r}, want {want!r}"))


def answers(harm, now=None):
    """Play back the two replies; returns the list of calls made, as 'harm' / 'search'."""
    calls = []
    def ask(system, user, search=False):
        calls.append("search" if search else "harm")
        r = now if search else harm
        if isinstance(r, Exception):
            raise r
        return r
    worth._ask = ask
    return calls


def outcome():
    try:
        return worth.judge("t", EV)[0]
    except worth.Unavailable:
        return "unavailable"


def judge_cases():
    print("the test")
    answers(HARM, NOW); check("harm, current, not covered: yes", outcome(), True)
    calls = answers({"answer": "no", "why": "late paperwork"}, NOW); check("no harm to people: no", outcome(), False)
    check("and the search is not paid for", calls, ["harm"])
    answers({**HARM, "quote": "hundreds of people died"}, NOW); check("harm the evidence does not state: no", outcome(), False)
    answers({**HARM, "quote": ""}, NOW); check("harm with no quote: no", outcome(), False)
    answers(HARM, {**NOW, "current": "no"}); check("already fixed: no", outcome(), False)
    answers(HARM, {**NOW, "current": "unclear"}); check("not known to matter now: no", outcome(), False)
    answers(HARM, {**NOW, "covered": "yes"}); check("main media has told it: no", outcome(), False)
    answers(HARM, {**NOW, "covered": "unclear"}); check("no cover found for certain: yes", outcome(), True)
    answers(HARM, {"why": "?"}); check("an answer that skips a question is no answer", outcome(), "unavailable")
    answers({"answer": "maybe"}); check("an unclear answer on harm is no answer", outcome(), "unavailable")
    answers(HARM, worth.Unavailable("quota")); check("a search outage is not a yes", outcome(), "unavailable")


def memory_cases():
    print("remembered")
    calls = answers(HARM, NOW)
    check("first time asks", worth.verdict("k1", "t", EV)[0], True)
    check("second time does not", (worth.verdict("k1", "t", EV)[0], len(calls)), (True, 2))
    answers(worth.Unavailable("quota"))
    try:
        worth.verdict("k2", "t", EV)
    except worth.Unavailable:
        pass
    check("an outage leaves nothing behind", KV.get("k2"), None)


def lane_cases():
    print("before a reel is written")
    audit = [(1, 1.0, "aaa", "Report A", "cag-goa"), (1, 0.5, "bbb", "Report B", "cag-goa")]
    auto.findings_for = lambda sha: [{"excerpt": EV[0]}]; auto.published = lambda sha: "2024"
    articles.load = lambda run_id, limit=None: {"headline": "h", "passages": EV, "report": "", "slug": "s"}
    for mod, prefix, found in ((auto, "animate_doc_", audit), (articles, "animate_run_", [11, 12])):
        mod._kv = lambda k, v=None: KV.get(k) if v is None else KV.__setitem__(k, v)
        mod.candidates = lambda limit=5, found=found: found
        written = []
        mod.attempt = lambda *a, **k: written.append(a[0]) or (_ for _ in ()).throw(RuntimeError("stop here"))
        KV.clear(); answers({"answer": "no", "why": "late paperwork"}); mod.run()
        check(f"{prefix}: nothing worth telling, nothing written", written, [])
        kept = [v for k, v in KV.items() if k.startswith(prefix)]
        check(f"{prefix}: turned down for good, not counted as a failed try", kept, ["not news: late paperwork"] * 2)
        KV.clear(); answers(worth.Unavailable("quota")); mod.run()
        check(f"{prefix}: an outage writes nothing and drops nothing", (written, [k for k in KV if k.startswith(prefix)]), ([], []))
        KV.clear(); answers(HARM, NOW); mod.run()
        check(f"{prefix}: a story that matters is written", len(written), 2)


def posting_cases():
    print("at a posting time")
    art = "# Headline\n\n" + EV[0]
    runs = {i: {"id": i, "source": s, "desk": "news", "draft_text": art} for i, s in ((1, "The Hindu"), (2, "Scroll"), (3, "animate"))}
    posted = []
    sys.modules["publishing.publish"] = types.SimpleNamespace(
        post_reel_run=lambda i: posted.append(i) or {"ok": True})
    sweep._current_post_slot = lambda now=None: "slot"; sweep._notify_safe = lambda *a, **k: None
    sweep._last_posted_lane = lambda: None; sweep._autopublish_eligible = bool; sweep.social_blocked = lambda run: None
    shared.db.get_run = lambda i: runs[i]

    def slot(reels, carousels=()):
        KV.clear(); posted.clear()
        shared.db.get_ready_reels = lambda: [{"id": 10 + i, "run_id": i} for i in reels]
        shared.db.get_pending_carousels = lambda: [{"id": 20 + i, "run_id": i} for i in carousels]
        sweep._autopost_ready_slot()
        return list(posted)
    answers({"answer": "no", "why": "x"})
    check("an older reel that is not worth it stays", slot([1]), [])
    check("an audit reel was judged before it was written", slot([3]), [13])
    answers(HARM, NOW)
    check("a story that matters goes out", slot([1, 2]), [11])
    check("a carousel never fills an empty slot", slot([], [1, 2]), [])
    answers(worth.Unavailable("quota"))
    check("nothing goes out while nobody can judge", slot([1]), [])


KV = {}


def main():
    shared.db.kv_get = lambda k, *a: KV.get(k)
    shared.db.kv_set = lambda k, v: KV.__setitem__(k, v)
    judge_cases(); memory_cases(); lane_cases(); posting_cases()
    print("\n" + "=" * 72)
    print(f"{len(_fails)} FAILURE(S): {_fails}" if _fails else "all worth cases pass")
    return 1 if _fails else 0


if __name__ == "__main__":
    sys.exit(main())
