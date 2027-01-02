"""Does this story need to be told? The test before a reel is written, and before an older reel posts itself.

Vignesh, 2027-01-02: "we are not gonna post everyday, rather we will post based on what needs to be reported". Most days the right answer
is nothing. Two questions, and a story needs yes to both:
  1. Harm, from the story's own evidence: real people lost money, health, safety, water, work or a right, and a quote says so. The code
     looks the quote up. Rupees misspent with nobody affected is not enough.
  2. Search: it still matters now, and the main media has not already told it.

The search question is asked only when the first is a yes, because it costs more. A verdict is kept in kv_store (worth_doc_<sha> or
worth_run_<id>, "yes: why" or "no: why"); clear the key to have a story judged again. When the model cannot answer, Unavailable is raised:
nothing is made, nothing is posted, and nothing is recorded against the story.
"""
import json
import logging
import os
import re
from datetime import date

log = logging.getLogger("worth")

_HARM = """You are the editor of Thelivu, a small Indian news desk that publishes only what people need to know. You get one story: its EVIDENCE.
Decide from the evidence alone whether it shows serious, concrete harm to ordinary people: deaths, illness, unsafe water, food, buildings or
transport, wages or benefits not paid, people denied treatment, schooling, housing or a legal right, or money taken from them.
Answer no when it is only late paperwork, accounting, procedure, unspent or misspent government money, or targets missed, with no people shown to be
affected; when the harm is your own guess; or when it is small or affects a handful of cases. Being large in rupees does not make it a yes.
Most stories are a no. Reply with ONLY JSON:
{"answer": "yes" or "no", "quote": "the sentence or phrase of the evidence that shows the harm, copied character for character", "why": "one plain sentence"}"""

_NOW = """You are the editor of Thelivu, a small Indian news desk that reports what the main media leaves out. Use Google Search. You get one story.
Find out two things:
  "current": is it still a live problem or newly revealed? "no" if it has been fixed, or is too old to matter to anyone today.
  "covered": have big national outlets already told people this same finding prominently? One short item, or a local report, is not prominent cover.
When the search does not settle one of them, say "unclear". Reply with ONLY JSON:
{"current": "yes" | "no" | "unclear", "covered": "yes" | "no" | "unclear", "why": "one plain sentence naming what you found"}"""


class Unavailable(RuntimeError):
    """The question could not be asked, or its answer could not be used. Never a yes, and never a no."""


def _ask(system, user, search=False):
    from shared.config import GEMINI_API_KEY, GEMINI_MODEL
    if not GEMINI_API_KEY:
        raise Unavailable("GEMINI_API_KEY is not set")
    model = os.environ.get("THELIVU_WORTH_MODEL") or GEMINI_MODEL
    try:
        from google import genai
        from google.genai import types
        extra = {"tools": [types.Tool(google_search=types.GoogleSearch())]} if search else {"response_mime_type": "application/json"}
        client = genai.Client(api_key=GEMINI_API_KEY)            # keep the name: an unreferenced Client closes itself before the request goes out
        r = client.models.generate_content(model=model, contents=user,
                                           config=types.GenerateContentConfig(system_instruction=system, max_output_tokens=8000, **extra))
        text = r.text or ""
    except Exception as e:                                       # noqa: BLE001
        raise Unavailable(f"{type(e).__name__}: {str(e)[:200]}") from e
    try:
        from shared.db import record_usage
        u = r.usage_metadata
        record_usage(skill="worth-reporting", model=model, input_tokens=u.prompt_token_count or 0,
                     output_tokens=(u.candidates_token_count or 0) + (u.thoughts_token_count or 0))
    except Exception as e:                                       # noqa: BLE001
        log.warning("could not record usage: %s", e)
    try:
        reply = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        return {k: str(v).strip() for k, v in reply.items()}
    except (AttributeError, ValueError) as e:
        raise Unavailable(f"the reply was not JSON ({text[:80]!r})") from e


def _norm(s):
    return re.sub(r"\W+", " ", s or "").strip().lower()


def judge(title, evidence, when=""):
    """(True or False, why). Raises Unavailable."""
    story = f"TODAY: {date.today():%d %B %Y}\nSTORY: {title}\n" + (f"DATED: {when}\n" if when else "") + "EVIDENCE:\n" + "\n".join(f"- {e}" for e in evidence)
    harm = _ask(_HARM, story)
    if harm.get("answer") not in ("yes", "no"):
        raise Unavailable(f"no clear answer on harm: {harm}")
    if harm["answer"] == "no":
        return False, harm.get("why") or "no serious harm to people shown"
    quote = _norm(harm.get("quote"))
    if len(quote) < 12 or not any(quote in _norm(e) for e in evidence):
        return False, "the harm could not be found in the story's own evidence"
    now = _ask(_NOW, story, search=True)
    if {now.get("current"), now.get("covered")} - {"yes", "no", "unclear"}:
        raise Unavailable(f"no clear answer on timing and coverage: {now}")
    if now["current"] != "yes":
        return False, f"not shown to matter now: {now.get('why', '')}"
    if now["covered"] == "yes":
        return False, f"already widely reported: {now.get('why', '')}"
    return True, f"{harm.get('why', '')} {now.get('why', '')}".strip()


def verdict(key, title, evidence, when=""):
    """judge(), asked once per story and remembered."""
    from shared.db import kv_get, kv_set
    kept = str(kv_get(key) or "")
    if kept.startswith(("yes:", "no:")):
        return kept.startswith("yes:"), kept.split(":", 1)[1].strip()
    ok, why = judge(title, evidence, when)
    kv_set(key, f"{'yes' if ok else 'no'}: {why[:400]}")
    log.info("%s %s: %s", "worth reporting" if ok else "not worth a post", title[:70], why)
    return ok, why


def run_verdict(run):
    """The verdict on a published story, from its own article."""
    from publishing.animate.articles import split_article
    headline, passages = split_article(run.get("draft_text") or "")
    return verdict(f"worth_run_{run['id']}", headline or run.get("throughline") or "", passages, str(run.get("created_at") or "")[:10])


def first_worth(pairs):
    """The first (run, item) whose story needs telling, or None. A reel from an audit report was judged before it was written."""
    for run, item in pairs:
        if run.get("source") == "animate":
            return run, item
        try:
            if run_verdict(run)[0]:
                return run, item
        except Unavailable as e:
            log.warning("run #%s could not be judged, so it waits: %s", run["id"], e)
            return None
    return None
