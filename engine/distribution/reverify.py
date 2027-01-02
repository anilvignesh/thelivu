"""Pre-publish re-verification gate — nothing is posted until a second agent re-checks it.

Anil, 2026-10-23: "Journalism can't have lazy people ... Have an agent re-verify
everything before posting; if it's unable to, send it to me for review." This
reverses the 2026-08-29 removal of the human gate (see sweep.py). Design, decision
tree and defaults: docs/prepublish-gate.md.

Two halves, kept apart on purpose:

  decide()   pure code. Takes what the agent reported and returns a route. Every
             branch of the tree is a unit test; no network, no model.
  gate()     the side-effecting wrapper the sweep calls: reuse a stored verdict,
             otherwise run the agent, persist the verdict, tell Anil if it did
             not clear.

FAIL CLOSED. Any path where the agent could not do its job — provider down, quota,
unparseable output, zero claims extracted — is a HOLD to Anil, never a CLEAR. "We
could not look" must not arrive as "we found nothing".
"""
import hashlib
import logging
import re
from dataclasses import dataclass, field

log = logging.getLogger("reverify")

# Routes
CLEAR = "clear"
HELD = "held"          # unable to verify / unconfirmed -> Anil decides (Approve/Kill/Hold)
BLOCKED = "blocked"    # a known defect or contradicted claim -> Anil sees it, no Approve button
HUMAN_APPROVED = "human_approved"
PASSING = {CLEAR, HUMAN_APPROVED}

# Defaults (docs/prepublish-gate.md). Flip here, not at call sites.
MINOR_TOLERANCE = 0                  # unconfirmed claims tolerated before a HOLD
ROUTE_NAMED_PERSON_TO_HUMAN = True   # restores the tap the 2026-08-29 decision removed
DISABLED_KEY = "reverify_disabled"   # kv switch: set to anything truthy to restore the old behaviour

SKILL = "prepublish-verifier"

V_CONFIRMED = "CONFIRMED"
V_CONTRADICTED = "CONTRADICTED"
V_UNSUPPORTED = "UNSUPPORTED"
V_COULD_NOT = "COULD_NOT_CHECK"
_VERDICTS = {V_CONFIRMED, V_CONTRADICTED, V_UNSUPPORTED, V_COULD_NOT}


@dataclass
class Claim:
    num: str
    text: str
    verdict: str
    source: str = ""
    note: str = ""


@dataclass
class AgentResult:
    claims: list
    names_person_allegation: bool


@dataclass
class Decision:
    route: str
    reasons: list = field(default_factory=list)
    claims: list = field(default_factory=list)

    def report(self):
        """The text stored on the run and shown to Anil."""
        lines = [f"ROUTE: {self.route.upper()}"] + [f"- {r}" for r in self.reasons]
        if self.claims:
            lines += ["", "| # | Claim | Verdict | Source | Note |", "|---|---|---|---|---|"]
            for c in self.claims:
                lines.append(f"| {c.num} | {c.text} | {c.verdict} | {c.source} | {c.note} |")
        return "\n".join(lines)


# ── artifact checks (deterministic, conservative) ─────────────────────────────
# Same bucket as the 2026-09-02 incident: internal artefacts that must never
# reach a reader. Kept narrow — a false positive here is a BLOCK, which is loud.

_PLACEHOLDER = re.compile(
    r"<\s*(?:the|a|an|insert|your|spoken|opening|one)\b[^<>\n]{0,80}>"
    r"|\{\{[^}\n]+\}\}|\[\s*(?:INSERT|TODO|TBD|PLACEHOLDER)\b[^\]\n]*\]"
    r"|\bTODO\b|\bLorem ipsum\b", re.IGNORECASE)
_CHATBOT_LEAK = re.compile(
    r"\bas an ai\b|\blet me know if\b|\bI(?:'| a)m ready to receive\b|\bhere(?:'s| is) (?:the|your) (?:revised|final) "
    r"(?:article|draft)\b", re.IGNORECASE)
_PROCESS_NARRATION = re.compile(
    r"\bwe(?:'ve| have)? (?:rewritten|re-?verified) (?:this|the) (?:piece|article)\b"
    r"|\bthis piece replaces\b|\bwe are not repeating (?:that|this) as fact\b"
    r"|\bthe part we got right\b|\bthat cuts both ways\b", re.IGNORECASE)
_CONFIDENCE = re.compile(r"Confidence\s*[:—-]", re.IGNORECASE)
_SOURCES = re.compile(r"^\s*\*?\s*Sources?\s*:", re.IGNORECASE | re.MULTILINE)


def artifact_defects(draft):
    """Reasons this draft is not fit to leave the building, regardless of facts."""
    d = draft or ""
    out = []
    if not d.strip():
        return ["draft is empty"]
    m = _PLACEHOLDER.search(d)
    if m:
        out.append(f"unfilled placeholder in the text: {m.group(0)[:60]!r}")
    m = _CHATBOT_LEAK.search(d)
    if m:
        out.append(f"model chatter leaked into the text: {m.group(0)[:60]!r}")
    m = _PROCESS_NARRATION.search(d)
    if m:
        out.append(f"process narration in a reader-facing piece: {m.group(0)[:60]!r}")
    if not _CONFIDENCE.search(d):
        out.append("no confidence label (charter §5)")
    if not _SOURCES.search(d):
        out.append("no sources block (charter §5)")
    return out


# ── parsing the agent's block ─────────────────────────────────────────────────

_BLOCK = re.compile(r"REVERIFY-RESULT(.*?)END-REVERIFY", re.DOTALL | re.IGNORECASE)
_ALLEGATION = re.compile(r"^\s*NAMES-PERSON-ALLEGATION:\s*(YES|NO)\b", re.IGNORECASE | re.MULTILINE)


def parse_result(text):
    """AgentResult, or None when the block is missing or malformed. None is
    never interpreted as 'fine' — decide() turns it into a HOLD."""
    m = _BLOCK.search(text or "")
    if not m:
        return None
    body = m.group(1)
    am = _ALLEGATION.search(body)
    if not am:
        return None
    claims = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3 or not cells[0] or set(cells[0]) <= set("-: "):
            continue
        if cells[0].lower() in ("#", "no", "num"):
            continue
        verdict = cells[2].upper().replace(" ", "_")
        if verdict not in _VERDICTS:
            return None  # a verdict we do not recognise is not a pass
        claims.append(Claim(num=cells[0], text=cells[1], verdict=verdict,
                            source=cells[3] if len(cells) > 3 else "",
                            note=cells[4] if len(cells) > 4 else ""))
    return AgentResult(claims=claims, names_person_allegation=am.group(1).upper() == "YES")


# ── the decision tree ─────────────────────────────────────────────────────────

_URL = re.compile(r"https?://\S+")


def decide(draft, legal_flag, result):
    """Route a finished article. `result` is an AgentResult, or None when the
    agent could not run / returned something unparseable.

    Order matters and mirrors docs/prepublish-gate.md:
      1 artifact defects -> BLOCK   2 agent unable -> HOLD   3 contradicted -> BLOCK
      4 unconfirmed -> HOLD         5 named person / legal flag -> HOLD   6 CLEAR
    """
    defects = artifact_defects(draft)
    if defects:
        return Decision(BLOCKED, [f"Defect: {d}" for d in defects])

    if result is None:
        return Decision(HELD, ["The re-verifier could not produce a usable result "
                               "(provider failure, quota, or malformed output) — unable to verify."])
    if not result.claims:
        return Decision(HELD, ["The re-verifier extracted no checkable claims from the article — "
                               "that is not a pass."])

    claims = result.claims
    contradicted = [c for c in claims if c.verdict == V_CONTRADICTED]
    if contradicted:
        return Decision(BLOCKED, [f"Claim {c.num} contradicted by a live source: {c.text[:140]} — {c.note[:160]}"
                                  for c in contradicted], claims)

    # A CONFIRMED with no URL is not confirmed (SKILL.md: the URL is the guarantee).
    unconfirmed = []
    for c in claims:
        if c.verdict == V_CONFIRMED and not _URL.search(c.source or ""):
            unconfirmed.append((c, "marked CONFIRMED but cites no URL"))
        elif c.verdict in (V_UNSUPPORTED, V_COULD_NOT):
            unconfirmed.append((c, c.verdict.replace("_", " ").lower()))
    reasons = []
    if len(unconfirmed) > MINOR_TOLERANCE:
        reasons += [f"Claim {c.num} {why}: {c.text[:140]}" for c, why in unconfirmed]

    if ROUTE_NAMED_PERSON_TO_HUMAN:
        if result.names_person_allegation:
            reasons.append("Names a real person alongside an allegation.")
        if legal_flag:
            reasons.append("The editorial reviewer flagged LEGAL-FLAG: YES.")

    if reasons:
        return Decision(HELD, reasons, claims)
    return Decision(CLEAR, [f"All {len(claims)} claims confirmed with a source URL."], claims)


# ── the side-effecting wrapper ────────────────────────────────────────────────

def _sha(draft):
    return hashlib.sha1((draft or "").encode("utf-8")).hexdigest()


def enabled():
    try:
        from shared.db import kv_get
        return not kv_get(DISABLED_KEY)
    except Exception:
        return True  # if we cannot read the switch, stay gated


def run_agent(draft, run_id=None):
    """Run the skill. Returns AgentResult or None (fail closed)."""
    from engine.agents.skill_runner import run_skill
    try:
        out = run_skill(SKILL, f"ARTICLE (final text, as it will be published):\n\n{draft}",
                        max_tokens=8000, run_id=run_id, topic=f"reverify #{run_id}")
    except Exception as e:
        log.error("Re-verifier failed for run #%s: %s", run_id, e, exc_info=True)
        return None
    return parse_result(out)


def _buttons(run, route):
    rid = run["id"]
    if route == BLOCKED:
        return [[{"text": "✗ Kill", "callback_data": f"kill_{rid}"},
                 {"text": "⏸ Hold", "callback_data": f"hold_{rid}"}]]
    return [[{"text": "✓ Approve", "callback_data": f"approve_{rid}"},
             {"text": "✗ Kill", "callback_data": f"kill_{rid}"},
             {"text": "⏸ Hold", "callback_data": f"hold_{rid}"}]]


def _tell_anil(run, decision, already_published):
    """One card per verdict. Never raises — a Telegram failure must not unblock
    anything, and the verdict is already persisted before this runs."""
    try:
        from engine.agents.orchestrator import _notify_card, _esc
        from publishing.parser import extract_headline
        title = extract_headline(run.get("draft_text") or "")[:120] or f"Run #{run['id']}"
        emoji = "⛔" if decision.route == BLOCKED else "🔎"
        head = ("Blocked before posting" if decision.route == BLOCKED
                else "Needs your review before posting")
        body = [f"<b>{_esc(title)}</b>  (run #{run['id']})", ""]
        body += [f"• {_esc(r)}" for r in decision.reasons[:8]]
        if already_published:
            body += ["", "The article is already live; this holds the reel/carousel post."]
        elif decision.route == BLOCKED:
            body += ["", "A contradicted claim or a defect is never waved through — fix and rebuild, or kill."]
        _notify_card(emoji, f"{head} — run #{run['id']}", "\n".join(body),
                     report_title=f"Re-verification — run #{run['id']}",
                     report_md=decision.report(),
                     reply_markup={"inline_keyboard": _buttons(run, decision.route)},
                     run_id=run["id"])
    except Exception:
        log.exception("Could not send the re-verification card for run #%s", run.get("id"))


def needs_agent(run):
    """True when gate() would have to call the agent for this run (cost bounding)."""
    if not enabled():
        return False
    stored = run.get("reverify_verdict")
    if stored == HUMAN_APPROVED:
        return False
    return not (stored and run.get("reverify_draft_sha") == _sha(run.get("draft_text") or ""))


def gate(run, runner=None):
    """Return the stored-or-fresh route for `run`: CLEAR / HUMAN_APPROVED pass,
    HELD / BLOCKED do not. Runs the agent only when there is no verdict for
    THIS draft; a held or blocked run is not re-run (and not re-announced) until
    Anil acts or the draft changes.

    `runner(draft, run_id)` is injectable for tests."""
    if not enabled():
        return CLEAR
    from shared.db import set_run_reverify
    rid = run["id"]
    draft = run.get("draft_text") or ""
    sha = _sha(draft)
    stored = run.get("reverify_verdict")
    if stored == HUMAN_APPROVED:
        return stored  # Anil's own call stands; it is not second-guessed by the agent
    if stored and run.get("reverify_draft_sha") == sha:
        return stored
    # no verdict, or the draft changed after it was issued -> verify again
    from engine.agents.orchestrator import _parse_legal_flag
    legal_flag, _ = _parse_legal_flag(run.get("review_text"))
    result = (runner or run_agent)(draft, rid)
    decision = decide(draft, legal_flag, result)
    set_run_reverify(rid, decision.route, decision.report(), sha)
    log.info("Re-verified run #%s -> %s (%d claims)", rid, decision.route, len(decision.claims))
    if decision.route != CLEAR:
        _tell_anil(run, decision, already_published=(run.get("status") == "published"))
    return decision.route
