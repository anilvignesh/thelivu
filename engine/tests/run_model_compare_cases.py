"""Model comparison, the tool-round cap and thinking-safe calls. No key, no network.

    python -m engine.tests.run_model_compare_cases
"""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

os.environ.pop("DATABASE_URL", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="thelivu-compare-"), "test.db")

from engine import model_compare as mc                          # noqa: E402
from engine.agents import skill_runner as sr                    # noqa: E402
from engine.digger import local_trial                           # noqa: E402
from publishing.animate import auto                             # noqa: E402
from shared.config import CLAUDE_EFFORT, HAIKU_MODEL            # noqa: E402
from shared.db import _conn, init_db                            # noqa: E402

FAIL = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        FAIL.append(label)
        print(f"        got {got!r}, want {want!r}")


class Fake:
    """Stands in for the Anthropic client; `reply(kwargs)` returns (blocks, stop)."""
    def __init__(self, reply):
        self.calls, self.messages, self._reply = [], self, reply

    def create(self, **kw):
        self.calls.append(kw)
        blocks, stop = self._reply(kw)
        return NS(content=blocks, stop_reason=stop, usage=NS(input_tokens=1000, output_tokens=500))


THINK = NS(type="thinking", thinking="")


def text(t):
    return [THINK, NS(type="text", text=t)]


init_db()

print("the tool-round cap:")
fake = Fake(lambda kw: (text("done"), "end_turn") if kw.get("tool_choice") == {"type": "none"}
            else ([NS(type="tool_use", id="t", name="web_search", input={"query": "q"})], "tool_use"))
sr._claude_client, sr.execute_tool = fake, lambda name, args: "result"
out = sr._run_claude("long-form-script", "x", "sys", None, 1000)
check("a search loop still ends in an answer", out, "done")
check("after the same number of rounds", len(fake.calls), sr._MAX_TOOL_ROUNDS + 1)
check("the tool list never changes (Sonnet 5.6 rejects that)",
      all(c["tools"] == fake.calls[0]["tools"] and c["tools"] for c in fake.calls))
check("effort is always explicit", all(c["output_config"] == {"effort": CLAUDE_EFFORT} for c in fake.calls))
fake = sr._claude_client = Fake(lambda kw: (text("ok"), "end_turn"))
sr._run_claude("news-monitor", "x", "sys", None, 1000, model=HAIKU_MODEL)
check("Haiku calls are left alone", "output_config" in fake.calls[0], False)
sr._claude_client = None

print("the reel planner:")
fake = Fake(lambda kw: (text('{"a": 1}'), "end_turn"))
auto._client = lambda: fake
check("reads the answer past a thinking block", auto._ask("s", "u", 6000), '{"a": 1}')
check("sends no thinking setting", "thinking" in fake.calls[0], False)
check("stays under the SDK's non-streaming limit", fake.calls[0]["max_tokens"] <= 21_333)

print("the newsworthiness gate:")
from engine.agents import orchestrator as orch                  # noqa: E402
seen = {}


def gate_reply(reply):
    def fake_skill(name, prompt, **kw):
        seen.update(kw)
        return reply
    orch.run_skill = fake_skill
    return orch._newsworthiness_verdict({"throughline": "t"})


check("a DROP verdict drops", gate_reply("VERDICT: DROP\nREASON: thin"), (False, "thin"))
check("no verdict still lets the story through", gate_reply("")[0])
check("there is room to think before answering", seen["max_tokens"] >= 2000)

print("story selection:")
conn = _conn()
long = "The audit found ₹25 crore unspent. " * 60
for i, (desk, pub) in enumerate((("news", 1), ("ek", 1), ("news", 0), ("news", 1)), 1):
    conn.execute("INSERT INTO pipeline_runs (id, throughline, draft_text, verification_report, desk) "
                 "VALUES (?, ?, ?, ?, ?)", (i, f"s{i}", long, long, desk))
    if pub:
        conn.execute("INSERT INTO publications (run_id) VALUES (?)", (i,))
conn.commit()
conn.close()
check("only published news runs, newest first", [s["id"] for s in mc.load_stories()], [4, 1])
check("named runs", [s["id"] for s in mc.load_stories([1], 1)], [1])

print("the checks:")
check("an invented figure is found",
      mc.unsupported_numbers("₹1,950 crore and ₹1,800 crore", "Rs 1950 crore"), ["1800"])
check("the planted line is in the article", mc.PLANTED in mc.plant(long))
check("and recognised when quoted", bool(mc._CAUGHT.search("cut the line about Velayudhan Menon")))
verdict = lambda w: Fake(lambda kw: (text('{"winner": %d}' % w(kw)), "end_turn"))
pick_new = lambda kw: 1 if kw["messages"][0]["content"].index("NEW") < kw["messages"][0]["content"].index("OLD") else 2
story = {"id": 1, "report": "r", "draft": long, "title": "t"}
check("a consistent judge counts", mc.judge(mc.Caller(verdict(pick_new), 9), story, "OLD", "NEW")[0], "new")
check("a judge swayed by order does not", mc.judge(mc.Caller(verdict(lambda kw: 1), 9), story, "OLD", "NEW")[0], "split")

print("a whole run, and the spending limit:")
stories = mc.load_stories()
likely, most = mc.estimate(stories)
check("the likely cost is below the most", 0 < likely < most)
fake = Fake(lambda kw: (text('{"winner": 0} Velayudhan'), "end_turn"))
call = mc.Caller(fake, most)
tmp = Path(tempfile.mkdtemp())
results, stopped = mc.run(stories, call, tmp)
check("finishes inside its own upper estimate", stopped, None)
check("every arm reviews the plant", "2/2 | 2/2 | 2/2" in (tmp / "report.md").read_text())
fake = Fake(lambda kw: (text("x"), "end_turn"))
_, stopped = mc.run(stories, mc.Caller(fake, 0.01), tmp)
check("makes no call that could pass the limit", len(fake.calls), 0)
check("and says so", "partial" in (tmp / "report.md").read_text())

print("the local trial:")
raw = ('[{"claim": "a", "excerpt": "Rs 1,950 crore across all departments"},'
       ' {"claim": "b", "excerpt": "Rs 9,999 crore was stolen"}, {"claim": "c", "excerpt": ""}]')
good, bad = local_trial.score(raw, "irregularities of Rs 1,950 crore across all departments")
check("a made-up or missing quote is not counted as good", (len(good), len(bad)), (1, 2))

print(f"\n{'FAILED: ' + ', '.join(FAIL) if FAIL else 'all model comparison cases pass'}")
raise SystemExit(bool(FAIL))
