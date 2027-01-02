"""Gemini replies cut off at the output limit. No key, no network.

    python -m engine.tests.run_gemini_limit_cases

Run #678 (2027-01-02) was lost because the trust gate answered twice without a
verdict, most likely cut off at 8,192 tokens that thinking had mostly used.
"""
import os
import tempfile
from types import SimpleNamespace as NS

os.environ.pop("DATABASE_URL", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="thelivu-gemini-"), "test.db")

from engine.agents import skill_runner as sr                    # noqa: E402
from shared import budget, db, quota                                    # noqa: E402

FAIL = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        FAIL.append(label)
        print(f"        got {got!r}, want {want!r}")


db.init_db()
sent, usage = [], []
db.record_usage = lambda **kw: usage.append(kw)


def gemini(text, finish):
    def generate(model, contents, config):
        sent.append(config.max_output_tokens)
        return NS(text=text, prompt_feedback=None, candidates=[NS(finish_reason=finish)],
                  usage_metadata=NS(prompt_token_count=10, candidates_token_count=100,
                                    thoughts_token_count=900))
    sr._gemini_client = NS(models=NS(generate_content=generate))


sr.GEMINI_API_KEY = "test"
sr._send_quota_alert = lambda *a, **k: None


def verify():
    try:
        return sr.run_skill("source-verifier", "dossier", max_tokens=4096)
    except ValueError as e:
        return f"raised: {e}"


real_status = budget.status
budget.status = lambda: (0.0, 1.00, False)

print("a full reply:")
gemini("## Trust gate: HOLD", "FinishReason.STOP")
check("comes back unchanged", verify(), "## Trust gate: HOLD")
check("with room for thinking", sent[-1], sr.GEMINI_MAX_OUTPUT)
check("and thinking counted in the cost", usage[-1]["output_tokens"], 1000)

print("a reply cut off at the limit:")
gemini("| Claim | Load-bearing |", "FinishReason.MAX_TOKENS")
check("is an error even when it has text", verify().startswith("raised: Gemini response truncated"))
gemini(None, "FinishReason.MAX_TOKENS")
check("and when it has none", verify().startswith("raised: Gemini response truncated"))

check("and is not mistaken for a billing or key problem",
      sr._classify_error("gemini", ValueError(verify())), None)

print("today's budget:")
gemini("## Trust gate: HOLD", "FinishReason.STOP")
for label, status, want in [
    ("leaves only what it can pay for", (0.70, 1.00, False), 20_000),
    ("never goes below the old limit", (0.99, 1.00, True), 8192),
    ("nor when already overspent", (1.40, 1.00, True), 8192),
    ("gives full room when switched off", (5.00, None, False), 65_536),
]:
    budget.status = lambda s=status: s
    verify()
    check(label, abs(sent[-1] - want) <= 1)


def broken():
    raise RuntimeError("database down")


budget.status = broken
verify()
check("falls back to the old limit when it can't be read", sent[-1], 8192)
budget.status = real_status
verify()
check("is read from the real settings", sent[-1], 65_536)

print("the Claude backup:")
asked = []
sr._run_backup = lambda *a, **k: asked.append(a[3]) or "backup"
quota.mark_gemini_out("out")
check("runs while Gemini is out", verify(), "backup")
check("without the large limit, which its SDK would refuse", asked, [8192])

print(f"\n{'FAILED: ' + ', '.join(FAIL) if FAIL else 'all Gemini limit cases pass'}")
raise SystemExit(bool(FAIL))
