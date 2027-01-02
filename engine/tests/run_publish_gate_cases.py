"""Held drafts cannot publish.

    python -m engine.tests.run_publish_gate_cases

No network and no model call: a scratch SQLite file stands in for the database, and
Telegram, link checks and skills are replaced. The gate, the sweep, publish_run and the
revision loop are the real ones.
"""
import os
import sys
import tempfile

# Before ANY shared.* import: shared.config reads these at import time.
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="publish_gate_"), "scratch.db")
os.environ["DATABASE_URL"] = ""
os.environ["DATABASE_PUBLIC_URL"] = ""
os.environ["SLIDE_SERVER_BASE_URL"] = "https://example.invalid"

from shared import db                                              # noqa: E402
from engine.agents import orchestrator as orch                     # noqa: E402
from engine.desks.ek import linkcheck                              # noqa: E402
from engine.distribution import gate, sweep                        # noqa: E402
from publishing import parser, publish                             # noqa: E402

assert not db._is_postgres(), "refusing to run against a real database"

_fails = []


def check(name, got, want=True):
    ok = got == want
    if not ok:
        _fails.append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n        got {got!r}\n        want {want!r}"))


# ── stand-ins ────────────────────────────────────────────────────────────────
posted, notices, link_status = [], [], {}
publish._post_html = lambda html: posted.append(html) or [len(posted)]
publish._post_plain = lambda text: posted.append(text) or [len(posted)]
sweep._notify_safe = lambda text, now=False: notices.append(text)
sweep.content_safety.check = lambda text: None
linkcheck.check_url = lambda url, timeout=20: link_status.get(url, (linkcheck.LIVE, 200))

GOOD = "https://cag.gov.in/report.pdf"
REDIRECT = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"
linkcheck._redirect_target = lambda url: GOOD if url.endswith("NEW") else ""
HOUSE = "Drafted with AI assistance, reviewed by a human editor before publishing."


def draft(sources=f"CAG report, {GOOD}", tail=HOUSE):
    return ("# DRAFT — for human review\n\n# Paddy tonnage fell\n\nThe tonnage fell by a tenth.\n\n"
            f"*Confidence: Confirmed — one record.*\n\n*Sources: {sources}. {tail}*")


def review(verdict, legal="NO"):
    return (f"APPROVED\n\n## Verdict: {verdict}\n## Required edits (for human to decide on): 1. Name the year.\n\n"
            f"LEGAL-FLAG: {legal}\nLEGAL-REASON: x")


REVISION = "REVISION_NEEDED\n\nInvestigator tasks:\n- find the 2025 figure\n\nEND_REVISION"


def new_run(review_text, text=None, status="pending_human", trust="READY-FOR-HUMAN", desk="news"):
    return db.save_run(None, "test", "Paddy", trust, draft_text=text or draft(),
                       review_text=review_text, status=status, desk=desk)


def swept(*args, **kw):
    """(status after a sweep, number of posts made)"""
    rid, before = new_run(*args, **kw), len(posted)
    sweep._autopublish_pending_runs()
    return db.get_run(rid)["status"], len(posted) - before


def main():
    db.init_db()

    print("\nverdicts:")
    for text, want in [("## Verdict: Ready", "CLEAR"), ("**Verdict:** **Hold**", "STOP"),
                       ("## Verdict: Fix-then-publish", "FIX"), ("Verdict: Kill", "STOP"),
                       ("VERDICT: APPROVE", "CLEAR"), ("VERDICT: REVISE", "FIX"), ("VERDICT: BLOCK", "STOP"),
                       (REVISION, "REVISION"), ("", None), (None, None), ("Looks good to me.", None),
                       ("## Verdict: Ready | Fix-then-publish | Hold | Kill", None),
                       ("Verdict: Ready\nVerdict: Hold", "STOP")]:
        check(f"{(text or repr(text)).splitlines()[0]!r}", gate.review_verdict(text), want)

    print("\nthe sweep:")
    check("Ready publishes", swept(review("Ready")), ("published", 1))
    check("Ready with a legal flag still publishes, no tap", swept(review("Ready", "YES")), ("published", 1))
    for name, text in [("Hold", review("Hold")), ("Kill", review("Kill")),
                       ("Fix-then-publish", review("Fix-then-publish")),
                       ("an unresolved revision", REVISION), ("no verdict", "Fine."), ("no review", None)]:
        check(f"{name} is held, nothing posted", swept(text), ("held", 0))
    check("a verifier HOLD is held", swept(review("Ready"), trust="HOLD"), ("held", 0))
    check("belief desk REVISE is held", swept("VERDICT: REVISE", desk="ek"), ("held", 0))
    n = len(notices)
    sweep._autopublish_pending_runs()
    check("a held run is reported once", len(notices), n)

    print("\npublish_run itself refuses, whoever calls it:")
    rid = new_run(review("Ready"), status="held")
    check("status held, reviewer Ready", publish.publish_run(rid)["ok"], False)
    rid = new_run(review("Hold"))
    check("reviewer Hold", publish.publish_run(rid)["ok"], False)
    check("a person's tap may overrule the reviewer", publish.publish_run(rid, approved_by_human=True)["ok"])

    print("\nsource links:")
    link_status["https://a.in/gone"] = (linkcheck.DEAD, 404)
    link_status["https://a.in/slow"] = (linkcheck.UNKNOWN, "Timeout")
    link_status["https://a.in/bot"] = (linkcheck.BLOCKED, 403)
    for name, src in [("no link", "The Hindu; CAG report"), ("[link]", "CAG report [link]"),
                      ("[source URL]", f"CAG [source URL]; {GOOD}"), ("(URL in dossier)", f"CAG (URL in dossier); {GOOD}"),
                      ("[CAG](#)", f"[CAG](#); {GOOD}"), ("[CAG](link)", f"[CAG](link); {GOOD}"),
                      ("story 601's wording", f"CAG Report No. 5, {GOOD}. Permanent links to the CAG PDF and the "
                                              "two judgments to be attached at publication"),
                      ("an expired search redirect", REDIRECT + "OLD"),
                      ("example.com", "https://example.com/report"),
                      ("a dead link", f"{GOOD}; https://a.in/gone")]:
        rid = new_run(review("Ready"), draft(src))
        check(f"{name} blocks the sweep", publish.publish_run(rid)["ok"], False)
        check(f"{name} blocks a tap too", publish.publish_run(rid, approved_by_human=True)["ok"], False)
    rid = new_run(review("Ready"), draft(f"[CAG]({REDIRECT}NEW)"))
    check("a live search redirect publishes", publish.publish_run(rid)["ok"])
    check("with the page's own address", REDIRECT not in db.get_run(rid)["draft_text"] and GOOD in db.get_run(rid)["draft_text"])
    check("no sources block", gate.source_problems("# T\n\nBody.\n\nSources above. " + HOUSE)[0],
          ["it has no sources block"])
    check("a real markdown link passes", gate.source_problems(draft(f"[CAG report]({GOOD})")), ([], False))
    check("a bot-blocked page counts as working", gate.source_problems(draft("https://a.in/bot")), ([], False))
    check("[contact] is not a placeholder", gate.placeholders(draft(tail="We correct openly — [contact].")), [])
    check("a bracketed URL survives", linkcheck.extract_urls("(https://w.org/E_(India)), *https://b.in/x.*"),
          ["https://w.org/E_(India)", "https://b.in/x"])
    check("belief desk may cite a named book",
          gate.source_problems('# T\n\n## Sources\n\n1. Guha, "India After Gandhi" (2007)', "ek"), ([], False))

    print("\nlinks that cannot be reached right now:")
    rid = new_run(review("Ready"), draft("https://a.in/slow"))
    sweep._autopublish_pending_runs()
    check("stays pending for a retry", db.get_run(rid)["status"], "pending_human")
    db.kv_set(f"links_unreachable_since_{rid}", "2026-01-01T00:00:00+00:00")
    sweep._autopublish_pending_runs()
    check("is held once the retry window is over", db.get_run(rid)["status"], "held")

    print("\nwho reviewed it:")
    auto, tap = new_run(review("Ready")), new_run(review("Ready"))
    publish.publish_run(auto)
    publish.publish_run(tap, approved_by_human=True)
    a, t = db.get_run(auto)["draft_text"], db.get_run(tap)["draft_text"]
    check("automated: no claim of a human", "reviewed by a human" not in a and "not by a human editor" in a)
    check("tapped: says a human approved it", "approved by a human editor before publishing" in t)
    check("one statement only", (a.count("human editor"), t.count("human editor")), (1, 1))
    check("the page shows the stored statement", "reviewed by a human" not in parser.prepare_for_publish(a, "@x"))
    check("restating replaces the old one", parser.state_review(a, True).count("human editor"), 1)
    check("a draft with no footer gets one", "not by a human editor" in parser.state_review("# T\n\nBody", False))

    print("\nreels and carousels:")
    pub = {"id": 9, "status": "published"}
    check("reel of a cleared story", gate.social_blocked({**pub, "review_text": review("Ready")}), False)
    check("reel of a Hold story", gate.social_blocked({**pub, "review_text": review("Hold")}))
    check("reel of a held run", gate.social_blocked({"status": "held", "review_text": review("Ready")}))
    check("audit reel has no review", gate.social_blocked({"status": "animate", "source": "animate"}), False)

    revision_loop()

    print("\n" + "=" * 68)
    if _fails:
        print(f"{len(_fails)} FAILED: {', '.join(_fails)}")
        return 1
    print("all publish gate cases pass")
    return 0


def revision_loop():
    print("\nthe revision loop:")
    calls, reviews, gates = [], [], []

    def skill(name, prompt, **kw):
        calls.append((name, prompt))
        return reviews.pop(0) if name == "editorial-reviewer" else draft()

    def structured(name, prompt, **kw):
        calls.append((name, prompt))
        return f"## Trust gate: {gates.pop(0)}" if name == "source-verifier" else "# Evidence Dossier\nNEW FIGURE"

    orch.run_skill, orch.run_structured_skill = skill, structured
    orch._published_context = lambda **kw: ""
    orch._send_via_telegram = orch._save_to_file = lambda *a, **k: None
    orch._notify_card = lambda *a, **k: None

    def loop(rs, gs=()):
        calls.clear()
        reviews[:], gates[:] = rs, gs
        return orch._revision_loop("B", "OLD DOSSIER", "OLD REPORT", "P", draft(), 1, "t", "READY-FOR-HUMAN")

    _, _, ver, g = loop([REVISION, review("Ready")], ["READY-FOR-HUMAN"])
    names = [c[0] for c in calls]
    check("new research is verified before it is written up", names,
          ["editorial-reviewer", "news-investigator", "source-verifier", "article-writer", "editorial-reviewer"])
    check("the verifier sees new and earlier research",
          "NEW FIGURE" in calls[2][1] and "OLD DOSSIER" in calls[2][1])
    check("the writer gets the new report", "OLD REPORT" not in calls[3][1])
    check("the new report is returned", (ver, g), ("## Trust gate: READY-FOR-HUMAN", "READY-FOR-HUMAN"))

    _, _, _, g = loop([REVISION], ["HOLD"])
    check("research that fails verification stops the loop", (g, "article-writer" in [c[0] for c in calls]),
          ("HOLD", False))

    d, r, v, g = loop([review("Fix-then-publish"), review("Ready")])
    check("required edits reach the writer", "Name the year" in calls[1][1])

    rid = new_run(None, status="writing")
    d, r, v, g = loop([review("Fix-then-publish")] * 3)
    orch._finish_run(rid, d, r, v, g)
    check("fixes still open after the last cycle: held", db.get_run(rid)["status"], "held")
    d, r, v, g = loop([review("Ready")])
    orch._finish_run(rid, d, r, v, g)
    check("a cleared draft waits for the sweep", db.get_run(rid)["status"], "pending_human")

    def spine(rs, gs):
        reviews[:], gates[:] = rs, gs
        run = new_run(None, status="investigating")
        return orch._run_spine("B", "lead", run, "t", "Story", "T", lambda e: None), db.get_run(run)["status"]

    check("spine: failed re-verification ends as a hold", spine([REVISION], ["READY-FOR-HUMAN", "HOLD"]), (None, "hold"))


if __name__ == "__main__":
    sys.exit(main())
