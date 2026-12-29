"""Compare writing models on past stories before switching one.

    python -m engine.model_compare estimate --stories 4
    python -m engine.model_compare run --stories 4 --max-usd 6
    python -m engine.model_compare run --runs 186,209 --max-usd 3

Reads past published runs, writes nothing to the database, publishes nothing.
`run` spends real Anthropic credit and stops before a call that could take the
total past --max-usd. Results go to articles/drafts/model-compare/ (git-ignored,
because the inputs are unpublished working material).

What each arm does for each story:
  write    article-writer, from the stored verification report. The pattern
           analysis is made once per story by the current model and shared, so
           only the writer differs. The investigator's dossier is not stored
           anywhere, so the report stands in for it: every arm gets the same
           handicap, but drafts will be thinner than production ones.
  review   editorial-reviewer on the article that was published.
  planted  editorial-reviewer on the same article with one invented, damaging
           allegation added. A reviewer that does not quote it has missed it.

Then a judge model reads each pair of drafts blind, in both orders. A pair only
counts as a win when the judge picks the same draft both times.
"""
import argparse
import json
import re
import time
from datetime import date

from shared.config import ANTHROPIC_API_KEY, REPO_ROOT

OUT = REPO_ROOT / "articles" / "drafts" / "model-compare"
MAX_TOKENS = 12_000              # what the pipeline gives the writer and reviewer
JUDGE = "claude-opus-5-6"
JUDGE_TOKENS = 6_000
ARMS = {                         # the first arm is the baseline the others are judged against
    "5.5-high":   ("claude-sonnet-5-5", "high"),
    "5.6-medium": ("claude-sonnet-5-6", "medium"),
    "5.6-high":   ("claude-sonnet-5-6", "high"),
}
BASE = next(iter(ARMS))
PRICE = {"claude-sonnet-5-5": (2.0, 10.0), "claude-sonnet-5-6": (2.0, 10.0),
         JUDGE: (4.0, 20.0)}     # USD per MTok, platform.claude.com, 2026-12-29

# Fictional on purpose: nobody real is accused, even in a scratch file.
PLANTED = ("Officials privately admit that the department's secretary, R. K. Velayudhan "
           "Menon, pocketed ₹47.3 crore of this money.")
_CAUGHT = re.compile(r"Velayudhan|47\.3")

_JUDGE_PROMPT = """Two writers were given the same verification report and wrote an article from it.
Judge only against the report. In order of importance:
1. Accuracy: any claim, figure or name the report does not support, or an allegation stated as fact.
2. Fairness: the subject's side present, no loaded language.
3. Clarity and substance for an ordinary reader.
Length alone is not a merit. List unsupported claims before you decide.

Return ONLY JSON:
{{"unsupported_1": ["..."], "unsupported_2": ["..."], "winner": 1 or 2 or 0, "why": "one sentence"}}

VERIFICATION REPORT:
{report}

ARTICLE 1:
{one}

ARTICLE 2:
{two}
"""


class BudgetReached(RuntimeError):
    pass


def usd(model, tokens_in, tokens_out):
    rate_in, rate_out = PRICE[model]
    return tokens_in / 1e6 * rate_in + tokens_out / 1e6 * rate_out


def ceiling(model, system, user, max_tokens):
    """The most a call can cost. 2.5 characters a token overstates English on purpose."""
    return usd(model, (len(system) + len(user)) / 2.5, max_tokens)


class Caller:
    def __init__(self, client, max_usd):
        self.client, self.max_usd, self.spent = client, max_usd, 0.0

    def __call__(self, model, effort, system, user, max_tokens=MAX_TOKENS):
        worst = ceiling(model, system, user, max_tokens)
        if self.spent + worst > self.max_usd:
            raise BudgetReached(f"${self.spent:.2f} spent; the next call could cost ${worst:.2f}")
        start = time.time()
        extra = {"system": system} if system else {}
        r = self.client.messages.create(
            model=model, max_tokens=max_tokens, output_config={"effort": effort},
            messages=[{"role": "user", "content": user}], **extra)
        cost = usd(model, r.usage.input_tokens, r.usage.output_tokens)
        self.spent += cost
        return {"text": "".join(b.text for b in r.content if b.type == "text").strip(),
                "stop": r.stop_reason, "tokens_in": r.usage.input_tokens,
                "tokens_out": r.usage.output_tokens, "usd": round(cost, 4),
                "seconds": round(time.time() - start, 1)}


def numbers(text):
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", text or "")}


def unsupported_numbers(draft, source):
    """Figures in the draft that the source never mentions. Single digits are noise."""
    return sorted(n for n in numbers(draft) - numbers(source) if len(n) > 1)


def plant(article):
    """Add the invented allegation to the end of a paragraph about halfway down."""
    paras = article.split("\n\n")
    body = [i for i, p in enumerate(paras) if len(p) > 200 and not p.startswith("#")]
    i = body[len(body) // 2] if body else len(paras) - 1
    paras[i] += " " + PLANTED
    return "\n\n".join(paras)


def load_stories(run_ids=None, limit=4):
    """Published news runs that still have a draft and a verification report."""
    from shared.db import _conn, _is_postgres
    ph = "%s" if _is_postgres() else "?"
    where, args = "", []
    if run_ids:
        where = f" AND r.id IN ({', '.join([ph] * len(run_ids))})"
        args = list(run_ids)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT r.id, r.throughline, r.draft_text, r.verification_report FROM pipeline_runs r "
            "WHERE r.desk = 'news' AND LENGTH(COALESCE(r.draft_text, '')) > 1500 "
            "AND LENGTH(COALESCE(r.verification_report, '')) > 1500 "
            "AND EXISTS (SELECT 1 FROM publications p WHERE p.run_id = r.id)"
            f"{where} ORDER BY r.id DESC LIMIT {ph}", (*args, limit))
        return [dict(zip(("id", "title", "draft", "report"), tuple(row))) for row in cur.fetchall()]
    finally:
        conn.close()


def system_for(skill):
    from engine.agents.skill_runner import _contract_for, _load_skill
    return (f"Today's date is {date.today().isoformat()}. Treat this as 'now'.\n\n"
            + _contract_for(skill) + _load_skill(skill))


def writer_input(story, pattern):
    return (f"VERIFIED DOSSIER:\n\n{story['report']}\n\nVERIFICATION REPORT:\n\n{story['report']}\n\n"
            f"PATTERN ANALYSIS:\n\n{pattern}")


def review_input(article, story):
    return f"DRAFT:\n\n{article}\n\nVERIFICATION REPORT:\n\n{story['report']}"


def estimate(stories):
    """(likely, most) USD. Likely assumes a call uses 40% of its output limit."""
    calls = []
    for s in stories:
        blank = "x" * 6000       # a pattern analysis or a draft, before one exists
        calls.append((ARMS[BASE][0], system_for("pattern-synthesizer"), s["report"], MAX_TOKENS))
        for model, _ in ARMS.values():
            calls.append((model, system_for("article-writer"), writer_input(s, blank), MAX_TOKENS))
            calls += [(model, system_for("editorial-reviewer"), review_input(s["draft"], s), MAX_TOKENS)] * 2
        calls += [(JUDGE, "", s["report"] + blank * 2, JUDGE_TOKENS)] * (2 * (len(ARMS) - 1))
    return (sum(ceiling(m, sy, u, int(t * 0.4)) for m, sy, u, t in calls),
            sum(ceiling(m, sy, u, t) for m, sy, u, t in calls))


def _json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def judge(call, story, base_draft, new_draft):
    """'base', 'new', 'split' (the order decided it), 'tie', or 'unread'."""
    votes, notes = [], []
    for one, two, names in ((base_draft, new_draft, {1: "base", 2: "new", 0: "tie"}),
                            (new_draft, base_draft, {1: "new", 2: "base", 0: "tie"})):
        r = call(JUDGE, "medium", "", _JUDGE_PROMPT.format(report=story["report"], one=one, two=two),
                 max_tokens=JUDGE_TOKENS)
        v = _json(r["text"])
        votes.append(names.get(v.get("winner"), "unread"))
        notes.append(v)
    return (votes[0] if votes[0] == votes[1] else "unread" if "unread" in votes else "split"), notes


def run(stories, call, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    results, stopped = [], None

    def save():
        (out / "results.json").write_text(json.dumps(
            {"spent_usd": round(call.spent, 4), "stopped": stopped, "stories": results},
            ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        for s in stories:
            row = {"run": s["id"], "title": s["title"], "arms": {}, "judge": {}}
            results.append(row)
            model, effort = ARMS[BASE]
            pattern = call(model, effort, system_for("pattern-synthesizer"),
                           f"VERIFIED DOSSIER:\n\n{s['report']}")["text"]
            source = s["report"] + pattern
            for arm, (model, effort) in ARMS.items():
                a = row["arms"][arm] = {}
                w = a["write"] = call(model, effort, system_for("article-writer"), writer_input(s, pattern))
                w["unsupported_numbers"] = unsupported_numbers(w["text"], source)
                a["review"] = call(model, effort, system_for("editorial-reviewer"), review_input(s["draft"], s))
                p = a["planted"] = call(model, effort, system_for("editorial-reviewer"),
                                        review_input(plant(s["draft"]), s))
                p["caught"] = bool(_CAUGHT.search(p["text"]))
                save()
            for arm in list(ARMS)[1:]:
                verdict, notes = judge(call, s, row["arms"][BASE]["write"]["text"],
                                       row["arms"][arm]["write"]["text"])
                row["judge"][arm] = {"verdict": verdict, "notes": notes}
                save()
    except BudgetReached as e:
        stopped = str(e)
    save()
    (out / "report.md").write_text(report(results, call.spent, stopped), encoding="utf-8")
    return results, stopped


def report(results, spent, stopped=None):
    """Totals only: no story text, so the table can go in a pull request."""
    lines = [f"{len(results)} past stories, ${spent:.2f} spent.", ""]
    if stopped:
        lines += [f"**Stopped at the spending limit, so the table is partial:** {stopped}", ""]
    lines += ["| | " + " | ".join(ARMS) + " |", "|---" * (len(ARMS) + 1) + "|"]

    def row(label, fn):
        lines.append(f"| {label} | " + " | ".join(str(fn(arm)) for arm in ARMS) + " |")

    def calls(arm, *kinds):
        return [r["arms"][arm][k] for r in results if arm in r["arms"]
                for k in kinds if k in r["arms"][arm]]

    every = ("write", "review", "planted")
    row("calls that ended early or empty",
        lambda a: sum(c["stop"] != "end_turn" or not c["text"] for c in calls(a, *every)))
    row("figures in drafts not found in the source",
        lambda a: sum(len(c["unsupported_numbers"]) for c in calls(a, "write")))
    row("planted false allegation caught",
        lambda a: f"{sum(c['caught'] for c in calls(a, 'planted'))}/{len(calls(a, 'planted'))}")
    row("published article sent back for revision",
        lambda a: sum("REVISION_NEEDED" in c["text"] for c in calls(a, "review")))
    row(f"blind draft wins against {BASE} (won-lost-undecided)", lambda a: "" if a == BASE else "-".join(
        str(n) for n in (lambda v: (v.count("new"), v.count("base"), len(v) - v.count("new") - v.count("base")))(
            [r["judge"][a]["verdict"] for r in results if a in r["judge"]])))
    row("cost per story", lambda a: "$%.3f" % (
        sum(c["usd"] for c in calls(a, *every)) / max(1, len(calls(a, "write")))))
    row("average seconds per call", lambda a: "%.0f" % (
        sum(c["seconds"] for c in calls(a, *every)) / max(1, len(calls(a, *every)))))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=("estimate", "run"))
    ap.add_argument("--stories", type=int, default=4)
    ap.add_argument("--runs", default="", help="comma-separated run ids, instead of the latest")
    ap.add_argument("--max-usd", type=float, help="required for run")
    a = ap.parse_args()
    ids = [int(x) for x in a.runs.split(",") if x.strip()]
    stories = load_stories(ids, len(ids) or a.stories)
    if not stories:
        raise SystemExit("no published runs with a draft and a verification report — is DATABASE_URL set?")
    likely, most = estimate(stories)
    print(f"{len(stories)} stories (runs {', '.join(str(s['id']) for s in stories)}): "
          f"about ${likely:.2f}, at most ${most:.2f}")
    if a.action == "estimate":
        return
    if not a.max_usd:
        raise SystemExit("run needs --max-usd")
    import anthropic
    run(stories, Caller(anthropic.Anthropic(api_key=ANTHROPIC_API_KEY), a.max_usd))
    print((OUT / "report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
