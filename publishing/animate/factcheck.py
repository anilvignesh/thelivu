"""Independent fact check of a reel script: a Gemini model reads what the Claude writer wrote, and has to quote its evidence.

auto.verify_claims asks the model family that wrote the script whether the script is right, so both can miss the same thing. This is the
last factual gate and differs in two ways:
  * another provider (Gemini, the family that already runs the trust gate). There is no fallback to Claude: if Gemini cannot answer, the
    check did not happen, FactCheckUnavailable is raised, and the reel is held for a person instead of posting itself.
  * a verdict counts only with a verbatim quote from the passages that beat cites. The code looks the quote up; the model's word is not enough.
A passed check is stamped on the story with a digest of everything it read, so a script edited afterwards no longer counts as checked.

Env: GEMINI_API_KEY; THELIVU_REEL_CHECK_MODEL (default: shared.config.GEMINI_MODEL).
"""
import hashlib
import json
import logging
import os
import re

log = logging.getLogger("animate_factcheck")
MAX_OUTPUT = 65_536      # covers the model's thinking as well as its answer: at 16,000 a check of 33 statements was cut off

_NOT_CLAIMS = {"prompt", "bg_prompt", "bg_prompt2", "image", "bg", "bg2", "motion", "cue", "text"}     # pictures, timing, and the excerpt build_piece copies in
_BOILERPLATE = re.compile(r"^(sources? in (bio|the description)|source:.*)$", re.I)

_SYSTEM = """You are the independent fact checker of a news desk. Another model wrote a video script; you decide whether its evidence supports it.
You get numbered STATEMENTS, each with the EVIDENCE it cites. Use only that evidence, never your own knowledge. For every statement return:
  "n": its number
  "verdict": "SUPPORTED" only if the evidence states everything the statement says, otherwise "NOT_SUPPORTED"
  "quotes": the exact sentences or phrases of the evidence that state it, copied character for character, one per fact
  "why": when not supported, what is wrong, in one sentence
NOT_SUPPORTED includes: a number, date, name or place the evidence does not give; a real number attached to a different thing, place or year;
an allegation or denial told as established fact; a cause, motive or judgement the evidence does not state; a total or comparison the evidence does
not state, unless it is plain arithmetic on quoted numbers and is labelled derived; anything stronger than the evidence.
Number words equal digits ("four lakh" is 4,00,000) and "about" may round. A headline is read alone, by someone who hears nothing. Refuse one that reads as true of all, or of none, when the evidence says it of some: "No ICU
service" is NOT_SUPPORTED by "8 of 22 hospitals had no ICU", and "No ICU in 8 hospitals" is SUPPORTED. The one limit a headline may leave out is that
the audit test-checked a sample, and only when a spoken line of the same beat states it.
An official abbreviation in the evidence (DH, CHC, PHC, NHP and the like) may be written out in full in the statement when its meaning in that evidence
is clear; quote the abbreviation as printed. Judge only the words and values shown: the names of data fields and display settings such as "fmt" are not claims.
The SOURCE line may also be quoted. A report by India's Comptroller and Auditor General (source "cag...") may be called "the audit" or "the national audit".
In a timeline's on-screen data, the outer "from" and "to" are only the ends of the axis, and an event's "at" only places it on the axis and is never
printed: a year alone in the evidence matches any month of that year. Refuse an "at" that contradicts the evidence, and judge every label in full.
When torn, answer NOT_SUPPORTED. Reply with ONLY JSON: {"results": [{"n": 1, "verdict": "...", "quotes": ["..."], "why": ""}]}"""


class FactCheckUnavailable(RuntimeError):
    """The check could not run, or its answer could not be used. Never the same as a pass."""


def _claims_data(beat):
    return {k: v for k, v in beat.get("data", {}).items() if k not in _NOT_CLAIMS}


def digest(story):
    """Identity of everything the check reads. Picture files and render settings may change afterwards; words, figures and citations may not."""
    seen = {"title": story.get("title"), "caption": story.get("caption"), "beats": [
        {"type": b.get("type"), "head": b.get("head"), "say": [l["text"] for l in b.get("say", [])], "refs": b.get("refs"), "data": _claims_data(b)}
        for b in story["beats"]]}
    return hashlib.sha256(json.dumps(seen, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def statements(story, rows):
    """[(what, text, [evidence])]: each beat's headline, spoken lines and drawn data against its own citations; title and caption against all of them."""
    by_id = {r["id"]: r["excerpt"] for r in rows}
    out, used = [], []
    for k, b in enumerate(story["beats"], 1):
        ids = list(dict.fromkeys([*b.get("refs", []), *([b["data"]["excerpt_of"]] if "excerpt_of" in b.get("data", {}) else [])]))
        ev = [by_id[i] for i in ids if i in by_id]
        used += [e for e in ev if e not in used]
        if b.get("head"):
            out.append((f"beat {k} headline", " ".join(b["head"]), ev))
        out += [(f"beat {k} line {l['id']}", l["text"], ev) for l in b.get("say", [])]
        shown = {x: v for x, v in _claims_data(b).items() if x != "excerpt_of"}
        if shown:
            out.append((f"beat {k} on screen", json.dumps(shown, ensure_ascii=False), ev))
    if story.get("title"):
        out.append(("title", story["title"], used))
    for s in re.split(r"(?<=[.!?])\s+|\n+", story.get("caption") or ""):
        if s.strip() and not _BOILERPLATE.match(s.strip().rstrip(".")):
            out.append(("caption", s.strip(), used))
    return out


def _norm(s):
    s = (s or "").translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "}))
    return re.sub(r"\s+", " ", s).strip(" .\"'").lower()


def _figures(s):
    """Figures long enough to be unmistakable (3+ digits, or a decimal), without their commas."""
    return {f for f in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", s)) if "." in f or len(f) >= 3}


def judge(items, reply, known=""):
    """Problems in `items` given the checker's parsed reply. Raises FactCheckUnavailable when the reply does not answer every statement."""
    try:
        verdicts = {int(r["n"]): r for r in reply["results"]}
        missing = [n for n in range(1, len(items) + 1) if verdicts[n]["verdict"] not in ("SUPPORTED", "NOT_SUPPORTED")]
    except (KeyError, TypeError, ValueError) as e:
        raise FactCheckUnavailable(f"the checker did not answer every statement ({type(e).__name__}: {e})") from e
    if missing:
        raise FactCheckUnavailable(f"the checker gave no verdict on statements {missing}")
    out = []
    for n, (what, text, ev) in enumerate(items, 1):
        v = verdicts[n]
        pool = [_norm(x) for x in [*ev, known]]
        quotes = [_norm(q) for q in (v.get("quotes") or []) if isinstance(q, str) and _norm(q)]
        if v["verdict"] == "NOT_SUPPORTED":
            out.append(f"{what}: {v.get('why') or 'not supported'} ({text[:120]})")
        elif not quotes:
            out.append(f"{what}: no evidence quoted ({text[:120]})")
        elif bad := [q for q in quotes if not any(q in p for p in pool)]:
            out.append(f"{what}: the quoted evidence is not in the cited passages ('{bad[0][:80]}')")
        elif not what.endswith("on screen") and "derived" not in text.lower() and (extra := _figures(text) - _figures(" ".join(pool))):
            out.append(f"{what}: figure {', '.join(sorted(extra))} is not in the cited passages")
    return out


def _model():
    from shared.config import GEMINI_MODEL
    return os.environ.get("THELIVU_REEL_CHECK_MODEL") or GEMINI_MODEL


def _ask_gemini(system, user):
    from shared.config import GEMINI_API_KEY
    if not GEMINI_API_KEY:
        raise FactCheckUnavailable("GEMINI_API_KEY is not set")
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=GEMINI_API_KEY)            # keep the name: an unreferenced Client closes itself before the request goes out
        r = client.models.generate_content(
            model=_model(), contents=user,
            config=types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                               max_output_tokens=MAX_OUTPUT))
    except Exception as e:                                       # noqa: BLE001
        raise FactCheckUnavailable(f"{type(e).__name__}: {str(e)[:200]}") from e
    try:
        from shared.db import record_usage
        u = r.usage_metadata
        record_usage(skill="animate-fact-check", model=_model(), input_tokens=u.prompt_token_count or 0,
                     output_tokens=(u.candidates_token_count or 0) + (u.thoughts_token_count or 0))
    except Exception as e:                                       # noqa: BLE001
        log.warning("could not record fact-check usage: %s", e)
    if r.candidates and str(r.candidates[0].finish_reason).endswith("MAX_TOKENS"):
        raise FactCheckUnavailable("the checker's reply was cut off at its length limit")
    if not r.text:
        raise FactCheckUnavailable("the checker returned no text")
    return r.text


def check(story, rows, known="", context=""):
    """Problems the independent checker found; empty means it passed.

    rows: the evidence, [{id, excerpt}]. known: a trusted line that may also be quoted (the report's title and state, or the article's headline).
    context: guidance that may NOT be quoted, such as the verification report saying which claims are only allegations."""
    items = statements(story, rows)
    user = (f"SOURCE: {known}\n" + (f"CONTEXT (guidance, not evidence, never quote it): {context}\n" if context else "") + "\n" +
            "\n\n".join(f"STATEMENT {n} ({what}): {text}\nEVIDENCE:\n" + ("\n".join(f"- {e}" for e in ev) or "- (none; only the SOURCE line)")
                        for n, (what, text, ev) in enumerate(items, 1)))
    raw = _ask_gemini(_SYSTEM, user)
    try:
        reply = json.loads(raw)
    except ValueError as e:
        raise FactCheckUnavailable(f"the checker's reply was not JSON ({e})") from e
    return judge(items, reply, known)


def gate(story, rows, known="", context=""):
    """check(), with the outcome stamped on the story. An unavailable checker is recorded, not raised: the script goes on and its reel is held."""
    story.pop("fact_check", None)
    try:
        found = check(story, rows, known, context)
    except FactCheckUnavailable as e:
        log.warning("%s: independent fact check did not run: %s", story.get("name"), e)
        story["fact_check"] = {"status": "unavailable", "reason": str(e)[:200]}
        return []
    if not found:
        story["fact_check"] = {"status": "passed", "model": _model(), "digest": digest(story)}
    return found


def hold_reason(story):
    """Why this story may not post itself, or None when it carries a passed check of exactly these words."""
    fc = story.get("fact_check") or {}
    if fc.get("status") != "passed":
        return "the independent fact check did not run" + (f" ({fc['reason']})" if fc.get("reason") else "")
    if fc.get("digest") != digest(story):
        return "the script changed after its independent fact check"
    return None
