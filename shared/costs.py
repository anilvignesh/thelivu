"""The one cost model.

USD-per-MTok used to live in three places — the orchestrator's daily report,
the Streamlit dashboard, and the command center — and they had already diverged
(gemini-pro output was $5 in one and $10 in the others, and neither the
orchestrator nor the dashboard knew that NVIDIA-hosted Gemma is free, so free
presentation calls were being billed at Claude rates in the daily report).
Everything imports from here now.

Rates are USD per million tokens, verified against the providers' current
pricing pages on 2026-07-26, Gemini re-verified 2026-08-04. `RATES` is the introspectable table (the tech
steward reads it); `cost_usd` is the resolver — model strings in `token_usage`
are whatever the provider was called with, so matching is substring-based.
"""
from datetime import date

RATES = {
    # tier          (input, output)  USD per MTok
    "claude-opus":   (5.00, 25.00),
    # Sonnet 5's intro price ($2/$10) was made PERMANENT rather than stepping
    # up after 2026-08-31 as originally priced (see Cost Control.md's
    # "revisit 2026-09-01" note — this is that revisit, found by the
    # tech-steward's 2026-08-29 sweep, confirmed against the live Anthropic
    # pricing page before switching). tier_for()'s substring match doesn't
    # distinguish sonnet-4-6 from sonnet-5 (neither contains "haiku"/"opus"),
    # so THIS row is whatever sonnet build THELIVU_CLAUDE_MODEL is actually
    # pointed at — update it again if that ever changes model FAMILY, not
    # just version. Caveat carried over from the prior note: Sonnet 5's
    # tokenizer runs ~30% heavier, so the real saving is smaller than the
    # headline $/MTok drop suggests — still net positive, just not 1:1.
    "claude":        (2.00, 10.00),   # sonnet-class, the default (sonnet-5, 2026-08-29)
    # Haiku 5.5 (claude-haiku-5-5): $0.10/$0.50 for prompts up to 100k tokens,
    # $0.50/$2.50 above that. Verified against platform.claude.com pricing
    # 2026-10-08. Every Haiku call here (18k-char chunks, triage, reel scripts)
    # is far below 100k, so the low tier is used. Haiku 4.5 was $1/$5 — rows
    # logged under claude-haiku-4-5 are repriced by this change if cost is
    # recomputed from tokens.
    "claude-haiku":  (0.10,  0.50),
    "gemini-pro":    (1.25, 10.00),
    # Gemini 4 (2026-12-08): flat across context, standard tier, from aistudio.google.com/docs/pricing
    # as reported 2026-12-08 (Neon $3/$15 since GA; Hydrogen $1.50/$7.50). Re-verify in January.
    "gemini-neon":     (3.00, 15.00),
    "gemini-hydrogen": (1.50,  7.50),
    # Gemini 3.8 Flash replaced 2.5 Flash (retiring 2026-10-16) as the default.
    # $0.75/$3.75 through 2026-12-31, then $1.50/$7.50 from 2027-01-01 — CHANGE
    # THE ROW BELOW THEN (done: it switches by date; re-verify the price page in January). Thinking tokens bill as output. Verified against
    # ai.google.dev/gemini-api/docs/pricing 2026-10-13.
    # Flash OUTPUT was raised to $2.50 (it is $1.00 in plenty of older
    # write-ups, which is where the stale value came from). Verified against
    # ai.google.dev/gemini-api/docs/pricing on 2026-08-04, page updated
    # 2026-07-30. Understating this by 2.5x understated every research call the
    # engine makes — the budget governor's whole job is to be right about this.
    "gemini":        (1.50,  7.50) if date.today() >= date(2027, 1, 1) else (0.75, 3.75),   # flash — switches itself on 2027-01-01, see above;
    # costs are repriced from tokens at read time, so a 30-day view that spans the date shows the older rows at the new rate
    "gemini-lite":   (0.30,  2.50),   # flash-lite (3.5 Flash-Lite: stable price)
    # Claude's web search fee, $10 per 1,000 searches. Not a model: one search is
    # recorded as SEARCH_FEE_UNITS "input tokens" under SEARCH_FEE_MODEL, so every
    # report and the budget governor count the fee without a column of its own.
    "web-search":    (10.00, 0.00),
    "free":          (0.00,  0.00),   # NVIDIA-hosted Gemma/FLUX, attended work
}

SEARCH_FEE_MODEL = "claude-web-search"
SEARCH_FEE_UNITS = 1000

USD_TO_INR = 84

# Substrings that mean "this cost us nothing": NVIDIA's free hosted catalog and
# work a human did in a session.
_FREE_MARKERS = ("gemma", "nvidia", "attended", "flux")


def tier_for(model):
    """Resolve a raw model string to a RATES key. Order matters."""
    m = (model or "").lower()
    if any(f in m for f in _FREE_MARKERS):
        return "free"
    if m == SEARCH_FEE_MODEL:
        return "web-search"
    if "gemini" in m:
        if "neon" in m:
            return "gemini-neon"
        if "hydrogen" in m:
            return "gemini-hydrogen"
        if "pro" in m:
            return "gemini-pro"
        return "gemini-lite" if "lite" in m else "gemini"
    if "haiku" in m:
        return "claude-haiku"
    if "opus" in m:
        return "claude-opus"
    return "claude"


# Prompt-cache multipliers on the tier's INPUT rate. A write costs more than a
# fresh read of the same tokens; a read costs a tenth. Both were priced at zero
# until 2026-08-05 because neither was recorded — see shared/db.record_usage.
CACHE_WRITE_MULT = 1.25   # 5-minute TTL (the only TTL the engine uses)
CACHE_READ_MULT = 0.10


def cost_usd(model, in_tok, out_tok, cache_write=0, cache_read=0):
    """USD for one skill call.

    `in_tok` is the UNCACHED REMAINDER the provider billed at full rate, not the
    prompt size. Callers that only have the old two-token pair still get the old
    answer; pass the cache columns to get the true one.
    """
    rate_in, rate_out = RATES[tier_for(model)]
    return (((in_tok or 0) / 1e6 * rate_in)
            + ((out_tok or 0) / 1e6 * rate_out)
            + ((cache_write or 0) / 1e6 * rate_in * CACHE_WRITE_MULT)
            + ((cache_read or 0) / 1e6 * rate_in * CACHE_READ_MULT))


def cost_inr(model, in_tok, out_tok, cache_write=0, cache_read=0):
    return cost_usd(model, in_tok, out_tok, cache_write, cache_read) * USD_TO_INR


def spend_by_skill_model(days=30):
    """[{skill, model, in_tok, out_tok, calls, usd}] over the last N days,
    priciest first. The tech steward's view of where the money actually goes."""
    from shared.db import _conn, _is_postgres

    conn = _conn()
    try:
        cur = conn.cursor()
        cols = ("SELECT skill, model, SUM(input_tokens), SUM(output_tokens), COUNT(*), "
                "SUM(COALESCE(cache_write_tokens,0)), SUM(COALESCE(cache_read_tokens,0)) ")
        if _is_postgres():
            cur.execute(cols + "FROM token_usage WHERE recorded_at >= NOW() - INTERVAL %s "
                        "GROUP BY skill, model", (f"{days} days",))
        else:
            cur.execute(cols + "FROM token_usage WHERE recorded_at >= datetime('now', ?) "
                        "GROUP BY skill, model", (f"-{days} days",))
        rows = [{"skill": r[0], "model": r[1], "in_tok": r[2] or 0,
                 "out_tok": r[3] or 0, "calls": r[4],
                 "cache_write": r[5] or 0, "cache_read": r[6] or 0,
                 "usd": cost_usd(r[1], r[2], r[3], r[5], r[6])} for r in cur.fetchall()]
        rows.sort(key=lambda r: r["usd"], reverse=True)
        return rows
    finally:
        conn.close()


def daily_spend_usd(day=None):
    """Total spend for a UTC day (default: today), summed from token_usage.

    Dual-dialect — same postgres/sqlite split as shared.db.get_cost_report_data.
    The budget governor calls this once per tick from inside Railway, so it is
    deliberately one round trip and does no caching.
    """
    from shared.db import _conn, _is_postgres

    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            if day is None:
                cur.execute(
                    "SELECT model, SUM(input_tokens), SUM(output_tokens), "
                    "SUM(COALESCE(cache_write_tokens,0)), SUM(COALESCE(cache_read_tokens,0)) "
                    "FROM token_usage WHERE recorded_at::date = CURRENT_DATE "
                    "GROUP BY model")
            else:
                cur.execute(
                    "SELECT model, SUM(input_tokens), SUM(output_tokens), "
                    "SUM(COALESCE(cache_write_tokens,0)), SUM(COALESCE(cache_read_tokens,0)) "
                    "FROM token_usage WHERE recorded_at::date = %s "
                    "GROUP BY model", (day,))
        else:
            if day is None:
                cur.execute(
                    "SELECT model, SUM(input_tokens), SUM(output_tokens), "
                    "SUM(COALESCE(cache_write_tokens,0)), SUM(COALESCE(cache_read_tokens,0)) "
                    "FROM token_usage WHERE date(recorded_at) = date('now') "
                    "GROUP BY model")
            else:
                cur.execute(
                    "SELECT model, SUM(input_tokens), SUM(output_tokens), "
                    "SUM(COALESCE(cache_write_tokens,0)), SUM(COALESCE(cache_read_tokens,0)) "
                    "FROM token_usage WHERE date(recorded_at) = ? "
                    "GROUP BY model", (str(day),))
        return sum(cost_usd(r[0], r[1], r[2], r[3], r[4]) for r in cur.fetchall())
    finally:
        conn.close()
