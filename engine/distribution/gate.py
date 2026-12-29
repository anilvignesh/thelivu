"""The publish gate: does the reviewer's verdict, and do the sources, allow this run out?

Added 2026-12-29. Until then the sweep published every `pending_human` run whatever the
reviewer had written on it, so "Verdict: Hold" and a revision request nobody resolved
both went out. The rule now:

  automated publish  the reviewer must have cleared the draft, and the sources must check out
  a person's tap     may overrule the reviewer, but not a placeholder, missing or dead link

The LEGAL-FLAG is deliberately NOT read here. Publishing legally flagged stories without a
tap is Anil's explicit decision of 2026-08-29 (see sweep.py). It stays a heads-up.

Enforced inside publishing.publish.publish_run, the one path every surface uses, so a new
caller cannot forget it. An unreadable or missing verdict blocks: silence is not approval.
"""
import re

from engine.desks.ek import linkcheck

# `Verdict: X`, `## Verdict: **X**`, `**Verdict:** X`, at the start of a line.
_VERDICT_RE = re.compile(
    r"^[ \t#>*_`\-]*(?:\d+\.[ \t]*)?VERDICT[*_`]*[ \t]*:[ \t*_`\[]*([A-Za-z][A-Za-z\-]*)([^\n]*)",
    re.IGNORECASE | re.MULTILINE)
_REVISION_RE = re.compile(r"^[ \t#>*_`]*REVISION_NEEDED\b", re.MULTILINE)

_CLEAR = {"READY", "APPROVE", "APPROVED"}
_NEEDS_FIX = {"FIX-THEN-PUBLISH", "FIX", "REVISE"}
_STOP = {"HOLD", "KILL", "BLOCK"}


def review_verdict(review_text):
    """'CLEAR', 'FIX', 'REVISION', 'STOP' or None (absent or unreadable).

    When a review carries several verdict lines the strictest one wins. A line that echoes
    the template's own menu ('Ready | Fix-then-publish | Hold | Kill') is no verdict."""
    text = review_text or ""
    if _REVISION_RE.search(text):
        return "REVISION"
    found = set()
    for word, rest in _VERDICT_RE.findall(text):
        w = word.upper()
        if "|" in rest:
            found.add(None)
        elif w in _STOP:
            found.add("STOP")
        elif w in _NEEDS_FIX:
            found.add("FIX")
        elif w in _CLEAR:
            found.add("CLEAR")
        else:
            found.add(None)
    for v in ("STOP", "FIX", None, "CLEAR"):
        if v in found:
            return v
    return None


def review_blockers(run):
    """Why the reviewer has not cleared this run. [] means cleared."""
    out = []
    trust = (run.get("trust_gate") or "").upper()
    if trust in ("HOLD", "KILL"):
        out.append(f"the source verifier said {trust}")
    verdict = review_verdict(run.get("review_text"))
    reason = {
        "STOP": "the reviewer said not to publish it (Hold, Kill or Block)",
        "FIX": "the reviewer asked for fixes that were not resolved",
        "REVISION": "the reviewer asked for a revision that was not resolved",
        None: "there is no readable reviewer verdict",
    }.get(verdict)
    if reason:
        out.append(reason)
    return out


# ── sources ──────────────────────────────────────────────────────────────────

# "Sources: ..." or a "## Sources" heading. NOT the footer's "Sources above."
_SOURCES_START = re.compile(r"^[ \t>*_#]*Sources?[ \t*_]*(?::|$)", re.IGNORECASE | re.MULTILINE)
_LINK_TARGET = re.compile(r"\[[^\]\n]+\]\(([^)\n]*)\)")
_PLACEHOLDERS = [
    # [link], [source URL], [named sources, each with ...]: bracketed and not a real link
    re.compile(r"\[(?!!)[^\]\n]*\b(?:links?|urls?|sources?|citations?|insert|placeholder|tbd|todo)\b[^\]\n]*\](?!\()",
               re.IGNORECASE),
    re.compile(r"\(\s*(?:urls?|links?)\b(?![^)\n]*https?://)[^)\n]*\)", re.IGNORECASE),
    re.compile(r"<\s*(?:urls?|links?|source)[^>\n]*>", re.IGNORECASE),
    re.compile(r"\b(?:urls?|links?)\s+(?:here|tk|tbd|to come|in (?:the )?(?:evidence )?dossier)\b", re.IGNORECASE),
    re.compile(r"\b(?:in|per|see|from) (?:the )?(?:evidence )?dossier\b", re.IGNORECASE),
    # "Permanent links to the CAG PDF ... to be attached at publication" (story 601)
    re.compile(r"\b(?:urls?|links?)\b[^.\n]{0,120}\bto be (?:attached|added|inserted|supplied|provided|confirmed)\b",
               re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?example\.(?:com|org|net)\S*", re.IGNORECASE),
]


def sources_block(text):
    """From the last Sources line to the end of the piece, or ''."""
    starts = list(_SOURCES_START.finditer(text or ""))
    return text[starts[-1].start():] if starts else ""


def placeholders(text):
    """Text standing where a source link should be."""
    found = [f"({t})" for t in _LINK_TARGET.findall(text or "")
             if t.strip() != "contact" and not re.match(r"\s*(?:https?://|mailto:|/)", t)]
    block = sources_block(text)
    for rx in _PLACEHOLDERS:
        found += [m.group(0) for m in rx.finditer(block)]
    return list(dict.fromkeys(found))


def source_problems(text, desk="news"):
    """(blockers, unreachable). `blockers` are faults in the piece. `unreachable` is True
    when there are links and nothing is wrong with them, but none could be opened from here:
    many .gov.in hosts refuse foreign addresses, so that is a question and not a fault."""
    block = sources_block(text)
    if not block.strip():
        return ["it has no sources block"], False
    out = []
    ph = placeholders(text)
    if ph:
        out.append("placeholder text where a source link should be: " + ", ".join(ph[:3]))
    urls = linkcheck.extract_urls(block)
    if (desk or "news") == "news":
        if not urls:
            out.append("its sources carry no link")
    else:
        # The belief desks may cite a named book with no address (owner's ruling, 2026-08-04).
        unnamed = linkcheck.unnamed_sources(text)
        if unnamed:
            out.append(f"{len(unnamed)} source(s) name no findable work")
    if out:
        return out, False
    results, dead = linkcheck.check_text(block)
    if any(linkcheck.SEARCH_REDIRECT in u for u in urls):
        return ["a source link is a temporary search redirect that no longer opens"], False
    if dead:
        return ["dead source link: " + ", ".join(u for u, _, _ in dead[:3])], False
    working = any(s in (linkcheck.LIVE, linkcheck.BLOCKED) for _, s, _ in results)
    return [], bool(results) and not working


def publish_blockers(run, approved_by_human=False):
    """(blockers, retry). An empty list means publish. `retry` is True when the only
    problem is that no source link could be reached just now."""
    out = []
    if not approved_by_human:
        if run.get("status") != "pending_human":
            out.append(f"its status is '{run.get('status')}', not waiting to publish")
        out += review_blockers(run)
    problems, unreachable = source_problems(run.get("draft_text"), run.get("desk"))
    out += problems
    if out:
        return out, False
    if unreachable and not approved_by_human:
        return ["none of its source links could be opened"], True
    return [], False


def social_blocked(run):
    """True when an automated reel or carousel must not go out for this run: the run was
    stopped, or its reviewer said Hold, Kill or revise. Audit reels (source 'animate') have
    no article review; their own fact-check gates them before they reach 'ready'."""
    status = (run.get("status") or "").lower()
    if status not in ("published", "animate"):
        return True
    return review_verdict(run.get("review_text")) in ("STOP", "REVISION")
