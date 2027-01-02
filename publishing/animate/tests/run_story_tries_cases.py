"""A story is dropped for its own faults only, never because the model was down.

    python -m publishing.animate.tests.run_story_tries_cases

No network, no keys, no database. From 28 October to 26 November 2026 the Claude account had no credit, every failed call counted
as a try, and 148 audit reports and 23 articles were dropped for good.
"""
import sys
import types

import anthropic
import httpx

from engine.distribution import worth
from publishing.animate import articles, auto

_fails = []


def check(name, got, want):
    if got != want:
        _fails.append(name)
    print(f"  {'PASS' if got == want else 'FAIL'}  {name}" + ("" if got == want else f"\n        got {got!r}, want {want!r}"))


def no_credit(*_a, **_k):
    r = httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    raise anthropic.BadRequestError("Your credit balance is too low", response=r, body=None)


def cases(mod, prefix, found):
    kv = {}
    mod._kv = lambda k, v=None: kv.get(k) if v is None else kv.__setitem__(k, v)
    mod.candidates = lambda limit=5: found
    real_attempt, tried = mod.attempt, []

    auto._client = lambda: types.SimpleNamespace(messages=types.SimpleNamespace(create=no_credit))
    mod.attempt = lambda *a, **k: (tried.append(a[0]), auto._ask("s", "u"))
    mod.run()
    check(f"{prefix}: no credit records no rejection", [k for k in kv if k.startswith(prefix)], [])
    check(f"{prefix}: and the pass stops at the first story", len(tried), 1)

    def bad(*_a, **_k):
        raise RuntimeError("unsupported: a wrong figure")
    mod.attempt = bad
    mod.run()
    check(f"{prefix}: a story that fails its checks is still counted", [str(v)[:10] for k, v in sorted(kv.items()) if k.startswith(prefix)], ["rejected:1"] * 2)

    kv.clear(); mod.candidates = lambda limit=5: []
    mod.run()
    check(f"{prefix}: a pass with no stories does not use up the day", kv, {})
    mod.attempt = real_attempt


def verifier_case():
    """The outage can also start between writing a story and checking it."""
    story = {"beats": []}
    auto.findings_for = lambda sha: []
    auto.author = lambda *a, **k: dict(story)
    auto.shape_problems = lambda s: []
    auto.verify_claims = lambda *a, **k: auto._ask("s", "u")
    try:
        auto.attempt("abc123", "t", "cag-kerala"); got = "returned"
    except auto.ModelDown:
        got = "ModelDown"
    except Exception as e:                                       # noqa: BLE001
        got = type(e).__name__
    check("an outage during the claim check is an outage, not a rejection", got, "ModelDown")


def main():
    worth.verdict = lambda *a, **k: (True, "")                   # whether a story matters is engine/tests/run_worth_cases.py
    auto.findings_for = lambda sha: []; auto.published = lambda sha: ""
    articles.load = lambda run_id, limit=None: {"headline": "h", "about": "h", "passages": []}
    cases(auto, "animate_doc_", [(1, 1.0, "aaa", "Report A", "cag-kerala"), (1, 0.5, "bbb", "Report B", "cag-goa")])
    cases(articles, "animate_run_", [11, 12])
    verifier_case()
    print("\n" + "=" * 72)
    print(f"{len(_fails)} FAILURE(S): {_fails}" if _fails else "all story tries cases pass")
    return 1 if _fails else 0


if __name__ == "__main__":
    sys.exit(main())
