"""Does this story need to be told? The test before a reel is written, and before an older reel posts itself.

Vignesh, 2027-01-02: "we are not gonna post everyday, rather we will post based on what needs to be reported". Most days the right answer
is nothing. Two questions, and a story needs yes to both:
  1. Harm, from the story's own evidence: real people lost money, health, safety, water, work or a right, and a quote says so. The code
     looks the quote up. Rupees misspent with nobody affected is not enough.
  2. Search: it still matters now, and the main media has not already told it.

The search question is asked only when the first is a yes, because it costs more. "The media has told it" counts only with at least two
outlets that the search itself returned; the model's word is not enough. A verdict is kept in kv_store (worth_doc_<sha> or worth_run_<id>):
"yes: why", "no: why" (no harm shown, for good) or "later <date>: why" (not now: judged again from that date). Clear the key to have a
story judged again. When the model cannot be reached, Unavailable is raised:
nothing is made, nothing is posted, and nothing is recorded against the story. When it answers but the answer cannot be used, BadAnswer is
raised: that story is asked about again tomorrow, and the next one gets its turn.
"""
import json
import logging
import os
import re
from datetime import date, timedelta

log = logging.getLogger("worth")
PATIENCE = 180          # seconds for one answer: a search can take more than a minute, and nothing waits for the reel machine
SWEEP_PATIENCE = 60     # the publish sweep holds up the whole engine while it waits
RECHECK_DAYS = 30
NEW_PER_CALL = 2        # stories first_worth may judge afresh in one tick of the engine; the rest wait for the next tick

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
  "covered": have big national outlets already told people this same finding prominently? One short item, a local report, or an older story on
     the same subject is not prominent cover of this finding.
  "outlets": when covered is "yes", the website of each national outlet whose report of this finding your search returned, such as "thehindu.com"
When the search does not settle one of them, say "unclear". Reply with ONLY JSON:
{"current": "yes" | "no" | "unclear", "covered": "yes" | "no" | "unclear", "outlets": ["..."], "why": "one plain sentence naming what you found"}"""


class Unavailable(RuntimeError):
    """The question could not be asked. Never a yes, and never a no."""


class BadAnswer(RuntimeError):
    """The model answered this story with something that cannot be used. Never a yes, and never a no."""


class NoSearch(BadAnswer):
    """The model was told to search and did not."""


def _ask(system, user, search=False, patience=PATIENCE):
    from shared.config import GEMINI_API_KEY, GEMINI_MODEL
    if not GEMINI_API_KEY:
        raise Unavailable("GEMINI_API_KEY is not set")
    model = os.environ.get("THELIVU_WORTH_MODEL") or GEMINI_MODEL
    try:
        from google import genai
        from google.genai import types
        extra = {"tools": [types.Tool(google_search=types.GoogleSearch())]} if search else {"response_mime_type": "application/json"}
        # the publish sweep waits for this, so it must end; keep the name, as an unreferenced Client closes itself before the request goes out
        client = genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=patience * 1000))
        r = client.models.generate_content(model=model, contents=user,
                                           config=types.GenerateContentConfig(system_instruction=system, max_output_tokens=65_536, **extra))
        text = r.text or ""
    except Exception as e:                                       # noqa: BLE001
        if (type(e).__name__ != "ConnectTimeout" and "timeout" in type(e).__name__.lower()) or getattr(e, "code", None) == 504:      # may be this story's search: let the next one have its turn
            raise BadAnswer(f"no answer in time ({type(e).__name__})") from e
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
        reply = {k: v if k == "outlets" else str(v).strip() if k in ("quote", "why") else str(v).strip().lower() for k, v in reply.items()}
        reply["sites"] = _sites(r)
    except (AttributeError, ValueError) as e:
        raise BadAnswer(f"the reply was not JSON ({text[:80]!r})") from e
    if search and not reply["sites"] and not _searched(r):       # it answered from memory, or from the story itself
        raise NoSearch("the model did not search")
    return reply


def _sites(response):
    """The websites Google Search really returned for this answer, e.g. {"thehindu.com"}."""
    try:
        chunks = response.candidates[0].grounding_metadata.grounding_chunks or []
        return {re.sub(r"^www\.", "", s.lower()) for c in chunks if c.web for s in (c.web.domain, c.web.title) if s and re.fullmatch(r"[\w.-]+\.\w+", s)}
    except (AttributeError, IndexError, TypeError):
        return set()


def _searched(response):
    try:
        return bool(response.candidates[0].grounding_metadata.web_search_queries)
    except (AttributeError, IndexError, TypeError):
        return False


def _returned(outlets, sites):
    """The outlets the model named that the search also returned, one for each site: two papers on one website count once."""
    named = {re.sub(r"^(https?://)?(www\.)?", "", str(o).strip().lower()).split("/")[0] for o in outlets if str(o).strip()} if isinstance(outlets, list) else set()
    return sorted(set({s: n for n in sorted(named) for s in sites if n == s or s.endswith("." + n) or n.endswith("." + s)}.values()))


def _norm(s):
    return re.sub(r"\W+", " ", s or "").strip().lower()


def judge(title, evidence, when="", patience=PATIENCE):
    """("yes", "no" or "later", why). Raises Unavailable or BadAnswer."""
    story = f"TODAY: {date.today():%d %B %Y}\nSTORY: {title}\n" + (f"DATED: {when}\n" if when else "") + "EVIDENCE:\n" + "\n".join(f"- {e}" for e in evidence)
    harm = _ask(_HARM, story, patience=patience)
    if harm.get("answer") not in ("yes", "no"):
        raise BadAnswer(f"no clear answer on harm: {harm}")
    if harm["answer"] == "no":
        return "no", harm.get("why") or "no serious harm to people shown"
    parts = [_norm(p) for p in re.split(r"\.{3}|…|\[[^\]]*\]", harm.get("quote") or "") if _norm(p)]     # a quote may run over two passages, or skip words
    said = _norm(" ".join(evidence))
    if len(" ".join(parts)) < 12 or not all(p in said for p in parts):
        raise BadAnswer(f"the quoted harm is not in the evidence: {harm.get('quote', '')[:100]!r}")
    try:
        now = _ask(_NOW, story, search=True, patience=patience)
    except NoSearch:                                             # asking once more is usually enough
        now = _ask(_NOW, story + "\n\nSearch first. An answer without a search cannot be used.", search=True, patience=patience)
    if {now.get("current"), now.get("covered")} - {"yes", "no", "unclear"}:
        raise BadAnswer(f"no clear answer on timing and coverage: {now}")
    if now["current"] != "yes":
        return "later", f"not shown to matter now: {now.get('why', '')}"
    if now["covered"] == "yes":
        if not now.get("sites"):
            raise BadAnswer("said to be widely reported, with no search result to show for it")
        told = _returned(now.get("outlets"), now["sites"])
        if len(told) >= 2:
            return "later", f"already told by {', '.join(told)}: {now.get('why', '')}"
        log.info("%s: said to be widely reported, but the search returned %s of the outlets named, so it counts as untold", title[:60], len(told))
    return "yes", f"{harm.get('why', '')} {now.get('why', '')}".strip()


def standing(kept):
    """What a kept verdict says today: True, False, or None when the story has to be judged (again)."""
    kept = str(kept or "")
    m = re.match(r"later (\d{4}-\d\d-\d\d):", kept)
    if m:
        return False if date.today().isoformat() < m.group(1) else None
    return True if kept.startswith("yes:") else False if kept.startswith("no:") else None


def verdict(key, title, evidence, when="", patience=PATIENCE):
    """(True or False, why): judge(), asked once per story and remembered."""
    from shared.db import kv_get, kv_set
    kept = str(kv_get(key) or "")
    if standing(kept) is not None:
        return standing(kept), kept.split(":", 1)[1].strip()
    try:
        answer, why = judge(title, evidence, when, patience)
    except BadAnswer as e:                                       # asked again tomorrow, not on every pass: the loops that call this run all day
        kv_set(key, f"later {date.today() + timedelta(days=1)}: no usable answer ({str(e)[:200]})")
        raise
    ok = answer == "yes"
    kv_set(key, f"{f'later {date.today() + timedelta(days=RECHECK_DAYS)}' if answer == 'later' else answer}: {why[:400]}")
    log.info("%s %s: %s", "worth reporting" if ok else "not worth a post", title[:70], why)
    return ok, why


def run_verdict(run, patience=PATIENCE):
    """The verdict on a published story, from its own article. An audit reel has no article: its verdict is stored by the worker that made it."""
    from shared.db import kv_get
    key = f"worth_run_{run['id']}"
    if run.get("source") == "animate" and not kv_get(key):
        return False, "made before stories were judged"
    from publishing.animate.articles import split_article
    headline, passages = split_article(run.get("draft_text") or "")
    return verdict(key, headline or run.get("throughline") or "", passages, str(run.get("created_at") or "")[:10], patience)


def first_worth(pairs):
    """The first (run, item) whose story needs telling, or None. Raises Unavailable when that cannot be settled now: ask again next tick."""
    from shared.db import kv_get
    fresh = 0
    for run, item in pairs:
        if run.get("source") != "animate" and standing(kv_get(f"worth_run_{run['id']}")) is None:
            if fresh == NEW_PER_CALL:
                raise Unavailable("more stories to judge than one tick allows")
            fresh += 1
        try:
            if run_verdict(run, SWEEP_PATIENCE)[0]:
                return run, item
        except BadAnswer as e:
            log.warning("run #%s skipped: %s", run["id"], e)
    return None
