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
    def ask(system, user, search=False, patience=0):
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
    except worth.BadAnswer:
        return "bad answer"


def judge_cases():
    print("the test")
    answers(HARM, NOW); check("harm, current, not covered: yes", outcome(), "yes")
    calls = answers({"answer": "no", "why": "late paperwork"}, NOW); check("no harm to people: no", outcome(), "no")
    check("and the search is not paid for", calls, ["harm"])
    answers({**HARM, "quote": "hundreds of people died"}, NOW); check("harm the evidence does not state is not a yes", outcome(), "bad answer")
    answers({**HARM, "quote": ""}, NOW); check("harm with no quote is not a yes", outcome(), "bad answer")
    answers({**HARM, "quote": "74 drinking water samples were found contaminated ... treated for jaundice"}, NOW); check("a quote may skip words", outcome(), "yes")
    answers({**HARM, "quote": "74 drinking water samples were found contaminated ... hundreds died"}, NOW); check("but every part must be there", outcome(), "bad answer")
    answers(HARM, {**NOW, "current": "no"}); check("already fixed: not now", outcome(), "later")
    answers(HARM, {**NOW, "current": "unclear"}); check("not known to matter now: not now", outcome(), "later")
    told = {**NOW, "covered": "yes", "outlets": ["https://www.thehindu.com/news", "ndtv.com"]}
    answers(HARM, {**told, "sites": {"thehindu.com", "ndtv.com", "x.org"}}); check("main media has told it: not now", outcome(), "later")
    answers(HARM, {**told, "sites": {"theprint.in", "ndtv.com"}}); check("outlets the search never returned do not count", outcome(), "yes")
    answers(HARM, {**told, "sites": set()}); check("cover with no search result behind it settles nothing", outcome(), "bad answer")
    calls = answers(HARM, worth.NoSearch("x")); check("no search, twice: no answer", (outcome(), calls), ("bad answer", ["harm", "search", "search"]))
    web = lambda d, t: types.SimpleNamespace(web=types.SimpleNamespace(domain=d, title=t))
    reply = types.SimpleNamespace(candidates=[types.SimpleNamespace(grounding_metadata=types.SimpleNamespace(grounding_chunks=[web(None, "thehindu.com"), web("www.ndtv.com", "A long headline")]))])
    check("sites are read from the search results", worth._sites(reply), {"thehindu.com", "ndtv.com"})
    check("an answer without search results has none", worth._sites(types.SimpleNamespace(candidates=[])), set())
    answers(HARM, {**NOW, "covered": "unclear"}); check("no cover found for certain: yes", outcome(), "yes")
    answers(HARM, {"why": "?"}); check("an answer that skips a question is no answer", outcome(), "bad answer")
    answers({"answer": "maybe"}); check("an unclear answer on harm is no answer", outcome(), "bad answer")
    answers(HARM, worth.Unavailable("quota")); check("a search outage is not a yes", outcome(), "unavailable")


def client_cases():
    """_ask() itself, with the Gemini client swapped for one that answers as told."""
    print("the call")
    import shared.config
    from google import genai
    shared.config.GEMINI_API_KEY = "test"; shared.db.record_usage = lambda **k: None
    def ask(text="", meta=None, error=None):
        def go(**k):
            if error:
                raise error
            return types.SimpleNamespace(text=text, usage_metadata=types.SimpleNamespace(prompt_token_count=1, candidates_token_count=1, thoughts_token_count=0),
                                         candidates=[types.SimpleNamespace(grounding_metadata=meta)])
        genai.Client = lambda **k: types.SimpleNamespace(models=types.SimpleNamespace(generate_content=go))
        try:
            return REAL_ASK("s", "u", search=True)
        except (worth.Unavailable, worth.BadAnswer) as e:
            return type(e).__name__
    good = '{"current": "Yes", "covered": "NO", "why": "Fine"}'
    queried = types.SimpleNamespace(grounding_chunks=None, web_search_queries=["q"])
    check("an answer given without searching does not count", ask(good), "NoSearch")
    check("a search that found nothing does", ask(good, queried), {"current": "yes", "covered": "no", "why": "Fine", "sites": set()})
    check("a reply that is not JSON", ask("Sure!", queried), "BadAnswer")
    check("a story whose search times out does not stop the rest", ask(error=type("ReadTimeout", (Exception,), {})()), "BadAnswer")
    check("no quota is an outage", ask(error=RuntimeError("429 RESOURCE_EXHAUSTED")), "Unavailable")
    check("but never getting through is an outage", ask(error=type("ConnectTimeout", (Exception,), {})()), "Unavailable")
    check("two papers on one website count once", len(worth._returned(["timesofindia.indiatimes.com", "economictimes.indiatimes.com"], {"indiatimes.com"})), 1)
    check("timesofindia.indiatimes.com is found as indiatimes.com", worth._returned(["timesofindia.indiatimes.com"], {"indiatimes.com"}), ["timesofindia.indiatimes.com"])


REAL_ASK = worth._ask


def memory_cases():
    print("remembered")
    calls = answers(HARM, NOW)
    check("first time asks", worth.verdict("k1", "t", EV)[0], True)
    check("second time does not", (worth.verdict("k1", "t", EV)[0], len(calls)), (True, 2))
    answers(HARM, {**NOW, "current": "no"}); worth.verdict("k3", "t", EV)
    calls = answers(HARM, {"why": "?"})
    for _ in range(3):
        try:
            worth.verdict("k4", "t", EV)
        except worth.BadAnswer:
            pass
    check("an unusable answer is not asked for again the same day", len(calls), 2)
    check("a 'not now' is kept with a date", KV["k3"].startswith("later 20"), True)
    check("and stands until then", worth.standing(KV["k3"]), False)
    check("after which the story is judged again", worth.standing("later 2020-01-01: x"), None)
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
    articles.load = lambda run_id, limit=None: {"headline": "h", "about": "h", "passages": EV, "report": "", "slug": "s"}
    for mod, prefix, found in ((auto, "animate_doc_", audit), (articles, "animate_run_", [11, 12])):
        mod._kv = lambda k, v=None: KV.get(k) if v is None else KV.__setitem__(k, v)
        mod.candidates = lambda limit=5, found=found: found
        written = []
        mod.attempt = lambda *a, **k: written.append(a[0]) or (_ for _ in ()).throw(RuntimeError("stop here"))
        KV.clear(); answers({"answer": "no", "why": "late paperwork"}); mod.run()
        check(f"{prefix}: nothing worth telling, nothing written", written, [])
        check(f"{prefix}: turned down, not counted as a failed try", [k for k in KV if k.startswith(prefix)], [])
        check(f"{prefix}: the reason is kept", [v for k, v in KV.items() if k.startswith("worth_")], ["no: late paperwork"] * 2)
        KV.clear(); answers(worth.Unavailable("quota")); mod.run()
        check(f"{prefix}: an outage writes nothing and drops nothing", (written, [k for k in KV if k.startswith(prefix)]), ([], []))
        check(f"{prefix}: nor uses up the day", [v for k, v in KV.items() if "_tries_" in k], ["0"])
        KV.clear(); answers(worth.BadAnswer("?")); mod.run()
        check(f"{prefix}: a bad answer is no failed try, and the next story has its turn",
              ([k for k in KV if k.startswith(prefix)], sum(v.startswith("later ") for k, v in KV.items() if k.startswith("worth_"))), ([], 2))
        KV.clear(); answers(HARM, NOW); real = worth.judge
        worth.judge = lambda *a, n=[], **k: n.append(1) or (real(*a, **k) if len(n) == 1 else (_ for _ in ()).throw(worth.Unavailable("quota")))
        mod.run(); worth.judge = real; written.clear()
        check(f"{prefix}: an outage after a script was paid for does use up a pass", [v for k, v in KV.items() if "_tries_" in k], ["1"])
        KV.clear(); answers(HARM, NOW); mod.run()
        check(f"{prefix}: a story that matters is written", len(written), 2)


def queue_cases():
    """candidates() itself, against a stand-in database: which stories are still in the queue."""
    print("the queue")
    kv = {"animate_doc_a": "authored: x", "animate_doc_b": "rejected:3: x", "animate_doc_c": "rejected:1: x", "worth_doc_d": "no: x",
          "worth_doc_e": "later 2999-01-01: x", "worth_doc_f": "later 2020-01-01: x", "worth_doc_g": "yes: x"}

    class Cur:
        def execute(self, sql, args=None):
            self.rows = [(k.replace("_doc_", self.kind), v) for k, v in kv.items()] if "kv_store" in sql else self.stories
        def fetchall(self):
            return self.rows
    for mod, kind, stories, real in ((auto, "_doc_", [(s, "Report", "cag-goa", 9, 9, 10) for s in "abcdefgh"], REAL[0]),
                                     (articles, "_run_", [(s,) for s in "abcdefgh"], REAL[1])):
        cur = Cur(); cur.kind, cur.stories = kind, stories
        mod._db = lambda cur=cur: types.SimpleNamespace(cursor=lambda: cur, close=lambda: None)
        got = [x[2] if kind == "_doc_" else x for x in real(limit=9)]
        check(f"{kind}: made, failed out, turned down and not-now stories are out", sorted(got), ["c", "f", "g", "h"])


REAL = (auto.candidates, articles.candidates)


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

    def slot(reels, carousels=(), kept=None):
        KV.clear(); KV.update(kept or {}); posted.clear()
        shared.db.get_ready_reels = lambda: [{"id": 10 + i, "run_id": i} for i in reels]
        shared.db.get_pending_carousels = lambda: [{"id": 20 + i, "run_id": i} for i in carousels]
        sweep._autopost_ready_slot()
        return list(posted)
    answers({"answer": "no", "why": "x"})
    check("an older reel that is not worth it stays", slot([1]), [])
    check("an audit reel from before stories were judged stays", slot([3]), [])
    check("one judged before it was written goes out", slot([3], kept={"worth_run_3": "yes: x"}), [13])
    check("and the slot is done", KV.get(sweep.LAST_POST_SLOT_KEY), "slot")
    answers(HARM, NOW)
    check("a story that matters goes out", slot([1, 2]), [11])
    check("a carousel never fills an empty slot", slot([], [1, 2]), [])
    answers(worth.Unavailable("quota"))
    check("nothing goes out while nobody can judge", slot([1]), [])
    check("and the slot stays open for the next tick", KV.get(sweep.LAST_POST_SLOT_KEY), None)
    runs.update({i: dict(runs[1], id=i) for i in range(30, 36)}); calls = answers({"answer": "no", "why": "x"})
    slot(range(30, 36)); check("one tick judges at most two stories", len(calls), 2)
    worth._ask = lambda s, u, search=False, patience=0, n=[]: n.append(1) or (_ for _ in ()).throw(worth.BadAnswer("?")) if not n else (NOW if search else HARM)
    check("a bad answer does not block the story behind it", slot([1, 2]), [12])


def old_loop_case():
    print("the older reel loop")
    from publishing import reel_worker
    art = "# Headline\n\n" + EV[0]
    shared.db.get_run = lambda i: {"id": i, "source": "x", "draft_text": art}
    KV.clear(); KV.update({"worth_run_1": "no: x", "worth_run_2": "yes: x"}); answers(worth.Unavailable("quota"))
    check("builds only what needs telling", reel_worker._worth_telling([1, 2, 3]), [2])


KV = {}


def main():
    shared.db.kv_get = lambda k, *a: KV.get(k)
    shared.db.kv_set = lambda k, v: KV.__setitem__(k, v)
    client_cases(); judge_cases(); memory_cases(); queue_cases(); lane_cases(); posting_cases(); old_loop_case()
    print("\n" + "=" * 72)
    print(f"{len(_fails)} FAILURE(S): {_fails}" if _fails else "all worth cases pass")
    return 1 if _fails else 0


if __name__ == "__main__":
    sys.exit(main())
