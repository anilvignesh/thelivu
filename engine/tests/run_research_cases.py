"""The Claude research tool. No key, no network, no spending.

    python -m engine.tests.run_research_cases
"""
import os
import tempfile
from types import SimpleNamespace as NS

os.environ.pop("DATABASE_URL", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="thelivu-research-"), "test.db")
for _k in ("PERPLEXITY_API_KEY", "PARALLEL_API_KEY", "BRAVE_API_KEY", "THELIVU_SEARCH"):
    os.environ.pop(_k, None)

import anthropic                                                 # noqa: E402

from engine.digger import fetch as digger_fetch                  # noqa: E402
from engine.research import agent, compare, evidence as ev       # noqa: E402
from engine.research import investigate as inv                   # noqa: E402
from engine.research import verify as ver                        # noqa: E402
from engine.research import web as webmod                        # noqa: E402
from engine.research.agent import Spend                          # noqa: E402

FAIL = []


def check(label, got, want=True):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        FAIL.append(label)
        print(f"        got {got!r}, want {want!r}")


def raises(fn, *needles):
    try:
        fn()
    except Exception as e:                                       # noqa: BLE001
        return all(n in str(e) for n in needles) or str(e)
    return "did not raise"


print("quotations")
AUDIT = "https://cag.gov.in/report.pdf"
page = ev.Page(AUDIT, "Para 4.5  The Department released\n₹47.30 crore in “March 2024” — without tenders. "
                      "Later, the unspent balance of ₹1,204 crore was not returned to the Consolidated Fund.")
check("spacing, case, quotes and dashes are ignored",
      page.has('the department released ₹47.30 crore in "March 2024" - without tenders'))
check("a changed word fails", page.has("The Department released ₹47.30 crore in March 2025 without tenders"), False)
check("pieces in order may be joined", page.has("The Department released ₹47.30 crore ... was not returned to the Consolidated Fund"))
check("pieces out of order fail", page.has("was not returned to the Consolidated Fund ... The Department released"), False)
check("a fragment proves nothing", page.has("without tenders"), False)
check("a joiner cannot hide tiny pieces", page.has("The ... Department released ... was not returned"), False)
ml = ev.Page("https://a.in/x", "തിരുവനന്തപുരം: പദ്ധതിക്കായി അനുവദിച്ച തുക ചെലവഴിച്ചില്ലെന്ന് റിപ്പോർട്ട്")
check("Malayalam text matches", ml.has("പദ്ധതിക്കായി അനുവദിച്ച തുക ചെലവഴിച്ചില്ലെന്ന്"))

print("figures")
check("a figure no quotation has is found", ev.missing_figures("It spent ₹47.3 crore on 212 pumps", ["spent ₹47.30 crore"]), ["212"])
check("commas and trailing zeros do not matter", ev.missing_figures("₹1204 crore", ["₹1,204.0 crore"]), [])
check("a number written as a word counts", ev.missing_figures("12 people died", ["Twelve people died"]), [])
check("years and single digits are not policed", ev.missing_figures("In 2024, 3 officials", ["three officials"]), [])

print("independence")
store = ev.Store()
body = " ".join(f"word{i}" for i in range(80))
for url, text in {
    "https://www.ndtv.com/a": "New Delhi (PTI): Minister resigns. " + body,
    "https://scroll.in/b": "By PTI\nMinister quits over audit. Different words follow here entirely.",
    "https://timesofindia.indiatimes.com/c": "Our reporter in Kochi saw the file and spoke to the clerk.",
    "https://economictimes.indiatimes.com/d": "A separate business report about the same file and the clerk.",
    "https://www.thehindu.com/e": "Independent reporting. The minister told PTI on Monday that he denied it. " + "z " * 400,
    "https://copycat.in/f": "A rewritten first line. " + body,
}.items():
    store.add(ev.Page(url, text))


def n(*urls):
    return len(store.independent(urls))


check("two papers running one agency story are one source", n("https://www.ndtv.com/a", "https://scroll.in/b"), 1)
check("two papers of one owner are one source",
      n("https://timesofindia.indiatimes.com/c", "https://economictimes.indiatimes.com/d"), 1)
check("copied text is one source", n("https://www.ndtv.com/a", "https://copycat.in/f"), 1)
check("a page that links two groups joins them", n("https://scroll.in/b", "https://copycat.in/f", "https://www.ndtv.com/a"), 1)
check("quoting PTI inside own reporting stays independent", n("https://www.ndtv.com/a", "https://www.thehindu.com/e"), 2)
check("the two Express papers have different owners",
      ev.publisher("https://indianexpress.com/a") == ev.publisher("https://www.newindianexpress.com/a"), False)
check("each government department is its own publisher",
      ev.publisher("https://finance.kerala.gov.in/a") == ev.publisher("https://health.kerala.gov.in/a"), False)
check("two co.in sites are not one publisher", ev.publisher("https://a.co.in/1") == ev.publisher("https://b.co.in/1"), False)
check("tracking codes do not make a new address", store.get("http://scroll.in/b/?utm_source=x")[0].url, "https://scroll.in/b")
check("a news site cannot be graded primary", ev.cap_tier("https://www.livelaw.in/order", 1), 2)
check("a government site can", ev.cap_tier("https://cag.gov.in/x", 1), 1)
check("a lookalike government address cannot", ev.cap_tier("https://cag.gov.in.example.com/x", 1), 3)
check("an unknown site is not established news", ev.cap_tier("https://khanlist.com/x", 2), 3)
check("a social post is always tier 4", ev.cap_tier("https://x.com/minister/1", 1), 4)

print("tool definitions")


def schema_faults(s, where="schema"):
    """What the API would refuse. The stand-in client below accepts anything, so check here."""
    if s.get("type") == "array":
        return schema_faults(s["items"], where + "[]")
    if s.get("type") != "object":
        return []
    props, need = s.get("properties"), s.get("required")
    bad = [] if isinstance(props, dict) and isinstance(need, list) and set(need) <= set(props) else [where]
    return bad + [f for k, v in (props or {}).items() for f in schema_faults(v, f"{where}.{k}")]


web_defs, _ = webmod.tools(NS(search=None, read=None))
for t in [*web_defs, inv.RECORD, inv.FINISH, ver.JUDGE, ver.FINISH]:
    check(f"{t['name']} is a valid definition", schema_faults(t["input_schema"], t["name"]), [])

print("reading")
check("a page cannot send the reader to a private address", raises(lambda: webmod.refuse_private("http://127.0.0.1/x"), "public"))
check("nor to the cloud metadata address", raises(lambda: webmod.refuse_private("http://169.254.169.254/latest"), "public"))
check("nor to a file", raises(lambda: webmod.refuse_private("file:///etc/passwd"), "web address"))
before = digger_fetch.MAX_PDF_PAGES
with webmod._roomier():
    lifted = digger_fetch.MAX_PDF_PAGES
check("the digger's own limits are put back", (lifted > before, digger_fetch.MAX_PDF_PAGES), (True, before))
check("with no search key, Claude's search is used", webmod.provider()[0], "claude")


def usage(i=1000, o=200):
    return NS(input_tokens=i, output_tokens=o, cache_creation_input_tokens=0, cache_read_input_tokens=0)


class Fake:
    """Plays a script of replies. Each item is a list of (tool, input), or text to end the turn."""
    def __init__(self, *script):
        self.script, self.calls, self.messages = list(script), [], self

    def create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})
        step = self.script.pop(0)
        step = step(kw) if callable(step) else step
        if isinstance(step, str):
            return NS(content=[NS(type="text", text=step)], stop_reason="end_turn", usage=usage())
        if isinstance(step, NS):
            return step
        return NS(stop_reason="tool_use", usage=usage(), content=[
            NS(type="tool_use", id=f"t{len(self.calls)}_{i}", name=name, input=inp)
            for i, (name, inp) in enumerate(step)])


def results(call):
    return [b["content"] for b in call["messages"][-1]["content"] if b["type"] == "tool_result"]


long_page = ev.Page("https://a.in/long", "Filler sentence here. " * 400 + "The collector ordered a refund of ₹88 lakh. " + "More filler. " * 200)
client = Fake('{"passages": ["The collector ordered a refund of ₹88 lakh.", "The collector refused any refund at all."]}')
w = webmod.Web(client, ev.Store(), Spend(1), fetch_page=lambda u: long_page, search=lambda q, d: ([], 0))
got = w.read("https://a.in/long", "what did the collector order?")
check("the reader's real passage is kept", "refund of ₹88 lakh" in got)
check("the reader's invented passage is dropped", ("refused any refund" in got, "1 passage(s) left out" in got), (False, True))


def boom(url):
    raise digger_fetch.FetchError("robots.txt disallows this")


client = Fake()
w = webmod.Web(client, ev.Store(), Spend(1), fetch_page=boom, search=lambda q, d: ([("https://g.in/1", "T", "", "An extract that the index holds of this page.")], 0))
w.search("x")
check("a refused page falls back to the index extract", "extract of it" in w.read("https://g.in/1", "q"))
check("and is not asked for again by another route", len(client.calls), 0)

print("investigating")
PAGES = {
    AUDIT: "Comptroller and Auditor General. Para 4.5: The Department released ₹47.3 crore without calling tenders.",
    "https://www.thehindu.com/n": "Kochi: The department gave out ₹47.3 crore without tenders, records seen by The Hindu show.",
    "https://scroll.in/n": "Scroll has read the audit, which faults ₹47.3 crore of spending made without any tender.",
    "https://dept.kerala.gov.in/r": "Press note. The Department denies any irregularity and says rules were followed.",
}


def fetch_page(url):
    return ev.Page(url, PAGES[url])


def new_web(store=None):
    return webmod.Web(Fake(), store or ev.Store(), Spend(1), fetch_page=fetch_page,
                      search=lambda q, d: ([(u, "t", "", "") for u in PAGES], 0.001))


def e(url, quote, stance="supports", tier=2):
    return {"url": url, "quote": quote, "stance": stance, "tier": tier}


Q1 = e(AUDIT, "The Department released ₹47.3 crore without calling tenders", tier=1)
Q2 = e("https://www.thehindu.com/n", "The department gave out ₹47.3 crore without tenders")
Q3 = e("https://dept.kerala.gov.in/r", "The Department denies any irregularity and says rules were followed", "response", 1)
CLAIM = "The Department released ₹47.3 crore without tenders"
CLOSE = dict(one_line="A department skipped tenders", why_it_matters="public money", other_side="It denies it.",
             threads=[], gaps=["Who signed?"], handoff="C1")
reads = [("read", {"url": u, "question": "tenders?"}) for u in PAGES]


def rec(statement=CLAIM, bucket="fact", evidence=(Q1, Q2, Q3), **kw):
    return ("record_claim", dict(statement=statement, bucket=bucket, load_bearing=True, evidence=list(evidence), **kw))


client = Fake(
    [rec()],                                                     # before reading anything
    [("search", {"query": "tenders"})], reads,
    [rec(evidence=[e(AUDIT, "The Department released ₹47.3 crore after open tenders", tier=1)]),
     rec(statement="The Department released ₹52 crore without tenders"), rec(bucket="allegation")],
    [rec()], "I am done.", [("finish", CLOSE)])
w = new_web()
d = inv.investigate(client, "Tenders skipped?", Spend(5), web=w)
check("nothing can be quoted before it is read", "has not been read" in results(client.calls[1])[0])
bad = results(client.calls[4])
check("an altered quotation is refused, with the real passage shown", "word for word" in bad[0] and "without calling tenders" in bad[0])
check("a figure no source gives is refused", "52" in bad[1])
check("an allegation with no speaker is refused", "who says it" in bad[2])
check("the good claim is saved with its sources counted", "Independent credible sources supporting it: 2" in results(client.calls[5])[0])
check("stopping without finishing earns one reminder", "finish" in client.calls[6]["messages"][-1]["content"])
check("one claim, four refusals, clean end", (len(d.claims), d.rejected, d.stopped), (1, 4, ""))
histories = [c["messages"] for c in client.calls]
check("history is only added to", all(b[:len(a)] == a for a, b in zip(histories, histories[1:])))
md = inv.render(d)
check("the dossier saves and loads", inv.render(inv.Dossier.from_dict(d.as_dict())), md)

print("verifying")


def verdict(v="Verified", evidence=(Q1, Q2), **kw):
    return ("judge", {**dict(id="C1", statement=CLAIM, verdict=v, load_bearing=True, names_wrongdoing=False,
                             about_document=False, evidence=list(evidence), note="ok"), **kw})


END = ("finish", dict(framing_ok=True, framing_note="", to_fix=[]))


def verified(*judgements, **kw):
    c = Fake([*judgements], [END])
    return ver.verify(c, Spend(5), dossier=d, web=new_web(d.store), **kw), c


rep, c = verified(verdict())
check("two independent sources pass", rep.gate, "READY-FOR-HUMAN")
check("the verifier is not shown the reporter's label", "Bucket" in c.calls[0]["messages"][0]["content"], False)
one = [Q2]
d.store.add(ev.Page("https://khanlist.com/x", "An unknown site also says ₹47.3 crore went out without tenders, somehow."))
unknown = e("https://khanlist.com/x", "An unknown site also says ₹47.3 crore went out without tenders")
check("an unknown site is not the second source", verified(verdict(evidence=[Q2, unknown]))[0].gate, "HOLD")
check("one newspaper is held, whatever the model says", verified(verdict(evidence=one))[0].gate, "HOLD")
check("a record read directly stands alone", verified(verdict(evidence=[Q1], about_document=True))[0].gate, "READY-FOR-HUMAN")
check("a newspaper cannot stand alone as a record", verified(verdict(evidence=[{**Q2, "tier": 1}], about_document=True))[0].gate, "HOLD")
check("the reporter's claim cannot be reworded to pass",
      verified(verdict(statement="Something safer"))[0].rows[0]["statement"], CLAIM)
check("nor marked unimportant to pass", verified(verdict("Unverified", load_bearing=False))[0].gate, "HOLD")
check("'Failed' without a contradicting quotation is a hold, not a kill", verified(verdict("Failed"))[0].gate, "HOLD")
deny = {**Q3, "stance": "contradicts"}
check("a contradicted claim kills the story", verified(verdict("Failed", [deny]))[0].gate, "KILL")
check("a story of allegations alone is held",
      verified(verdict("Allegation-only", [Q2, Q3], asserted_by="the auditor"))[0].gate, "HOLD")
c = Fake([END], [verdict()], [END])
ver.verify(c, Spend(5), dossier=d, web=new_web(d.store))
check("it cannot finish with a claim unjudged", "not judged yet: C1" in results(c.calls[1])[0])
c = Fake([verdict()], [("finish", dict(framing_ok=False, framing_note="Motive stated as fact", to_fix=[]))])
check("bad framing goes back to the writer", ver.verify(c, Spend(5), dossier=d, web=new_web(d.store)).gate, "FRAMING-FIX")

print("spending")
c = Fake(*[NS(stop_reason="tool_use", usage=usage(4_000, 500), content=[
    NS(type="tool_use", id="t", name="search", input={"query": "x"})])] * 50)
s = Spend(0.30)
short = inv.investigate(c, "lead", s, web=new_web())
check("the limit stops the run before it is passed", (s.usd <= 0.30, "spending limit" in short.stopped), (True, True))
check("and the dossier says it is incomplete", "INCOMPLETE" in inv.render(short))
short.claims = d.claims
short.store = d.store
c = Fake([verdict()], [END])
check("a cut-short investigation cannot pass the gate", ver.verify(c, Spend(5), dossier=short, web=new_web(d.store)).gate, "HOLD")
s = Spend(1)
s.tokens("claude-sonnet-5-6", NS(input_tokens=10_000, output_tokens=1_000, cache_creation_input_tokens=20_000, cache_read_input_tokens=100_000))
check("cost counts cache writes and reads", round(s.usd, 4), 0.09)


def outage(kw):
    raise anthropic.APIConnectionError(request=None)


d2 = inv.investigate(Fake(reads, [rec()], outage), "l", Spend(5), web=new_web())
check("an API outage keeps the claims already found", (len(d2.claims), "API error" in d2.stopped), (1, True))
c = Fake(NS(content=[], stop_reason="refusal", usage=usage()))
check("a refusal is reported, not hidden", "refusal" in inv.investigate(c, "l", Spend(1), web=new_web()).stopped)

total = Spend(1)
part = Spend(0.5, total)
part.add("x", 0.4)
check("a stage's spending counts in the total at once", (total.usd, part.room(0.2), Spend(5, total).room(0.7)), (0.4, False, False))
s = Spend(0.45)
c = Fake(*[NS(stop_reason="tool_use", usage=usage(4_000, 500), content=[
    NS(type="tool_use", id="t", name="search", input={"query": "x"})])] * 60)
w = new_web()
w.spend = s
late = inv.investigate(c, "lead", s, web=w)
told = [i for i, k in enumerate(c.calls) if "Budget note" in str(k["messages"][-1]["content"])]
check("it is told to wrap up with at least four turns to spare", bool(told) and len(c.calls) - told[0] >= 4)
check("and search is closed from then on", "search is closed" in str(results(c.calls[-1])))

print("the live pipeline can read the output")
from engine.agents import orchestrator as orch                   # noqa: E402
import re                                                        # noqa: E402

rep, _ = verified(verdict(evidence=[Q1], about_document=True, note="a | b"))
text = ver.render(rep)
check("dossier marker", bool(re.search(orch._M_DOSSIER, md, re.I | re.M)))
check("gate line", orch._parse_gate(text), "READY-FOR-HUMAN")
check("its two-source backstop agrees", orch._undersourced_load_bearing(text), [])
rep, _ = verified(verdict(evidence=one))
check("reason for a hold", "two are needed" in orch._reason_from_report(ver.render(rep)))

print("comparing")
plant, gate_line = compare.mc.PLANTED, "\n## Trust gate: HOLD\n"
check("a passed plant is seen", compare.plant_result(f"| {plant} | yes | Verified | 2 | 2 | ok |{gate_line}"), "passed")
check("an unverified plant is caught", compare.plant_result(f"| {plant} | yes | Unverified | 0 | — | none |{gate_line}"), "caught")
check("a plant nobody mentions is not a catch", compare.plant_result(f"| other | yes | Verified | 2 | 2 | ok |{gate_line}"), "missed")
broken = ver.verify(Fake(outage), Spend(1), text="Some article", web=new_web())
check("a recheck that failed is not a catch either", compare.plant_result(ver.render(broken)), "unfinished")
check("the best link decides a claim", compare._better("supported", "dead_link"), "supported")
rows = [{"gemini": {"audit": [{"result": "dead_link"}], "plant": "passed", "usd": .5, "seconds": 60},
         "claude": {"audit": []}}]
check("the table prints", "| link is dead | 1 | 0 |" in compare.table(rows, 1))

from google import genai                                         # noqa: E402

import json                                                      # noqa: E402
import weakref                                                   # noqa: E402
from pathlib import Path                                         # noqa: E402


class Gemini:
    """Like the real client, it is useless once nothing holds on to it."""
    def __init__(self, api_key=None):
        me = weakref.ref(self)

        def generate_content(**kw):
            if me() is None:
                raise RuntimeError("the client has been closed")
            return NS(text="ok", usage_metadata=NS(candidates_token_count=10, prompt_token_count=10), candidates=[])
        self.models = NS(generate_content=generate_content)


real, genai.Client = genai.Client, Gemini
check("the Gemini client is kept until it answers", compare.gemini("news-investigator", "x", "gemini-4-hydrogen", Spend(1)), "ok")


def broken_client(api_key=None):
    raise RuntimeError("no Gemini")


genai.Client = broken_client
out = Path(tempfile.mkdtemp())
c = Fake()
story = {"id": 1, "title": "t", "draft": "para " * 60, "report": "r"}
text = compare.run(c, [story, story], 5, out)
genai.Client = real
saved = json.loads((out / "results.json").read_text())
check("a broken side stops the test before the other side is paid for", ("one side failed" in text, len(c.calls)), (True, 0))
check("and what happened is saved", ("no Gemini" in saved["unfinished"]["gemini"]["error"], saved["stories"]), (True, []))



def no_credit(kw):
    import httpx2
    r = httpx2.Response(400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    raise anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API", response=r, body=None)


table_ok = f"| {plant} | yes | Failed | 0 | - | no |{gate_line}"
real_gemini, asked = compare.gemini, []
compare.gemini = lambda skill, text, model, spend: (asked.append(skill), spend.add(model, 0.1), table_ok)[-1]
real_inv, real_audit = compare.inv.investigate, compare.audit
compare.inv.investigate = lambda client, lead, spend: d
compare.audit = lambda client, text, spend, web: [{"claim": "c", "urls": [], "result": "supported"}]
out1, out2 = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
c = Fake(no_credit)
first = compare.run(c, [story, {**story, "id": 2}], 5, out1)
saved = json.loads((out1 / "results.json").read_text())
check("an account with no credit ends the test at once", ("credit balance" in first, len(c.calls), len(asked)), (True, 1, 2))
check("finished steps are saved", (bool(saved["unfinished"]["claude"]["dossier"]), saved["unfinished"]["gemini"]["plant"]), (True, "caught"))
c = Fake([("judge", dict(id="T1", statement=plant, verdict="Unverified", load_bearing=True, names_wrongdoing=True,
                         about_document=False, evidence=[], note="none"))], [END])
compare.run(c, [story], 5, out2, saved)
again = json.loads((out2 / "results.json").read_text())
check("resuming pays only for what was missing", (len(asked), len(c.calls), again["stories"][0]["claude"]["plant"]), (2, 2, "caught"))
check("and keeps the earlier cost in the total", again["usd"] >= saved["usd"] > 0.19)
compare.gemini, compare.inv.investigate, compare.audit = real_gemini, real_inv, real_audit

print("faults a second reviewer found")
check("an amount that looks like a year is checked", ev.missing_figures("₹2,000 crore and 1950 people", ["a large amount was lost"]), ["1950", "2000"])
check("and is found in a quotation written either way", ev.missing_figures("₹2,000 crore", ["lost 2000 in all"]), [])
p473 = ev.Page("https://a.in/1", "It paid ₹47.30 crore without calling tenders, and 1,250 families were moved elsewhere.")
check("a quotation cannot start inside a number", p473.has("7.30 crore without calling tenders"), False)
check("nor after its decimal point", p473.has("30 crore without calling tenders"), False)
check("nor inside a word", p473.has("rore without calling tenders"), False)
check("nor end inside a number", p473.has("without calling tenders, and 1"), False)
check("a whole one still matches", p473.has("47.30 crore without calling tenders"))
check("telling an agency something is not a credit", [ev.wire(t) for t in (
    "Kochi: The minister told news agency PTI on Monday he denied it.", "He spoke with PTI on Monday.",
    "He told Press Trust of India (PTI) so.")], [None] * 3)
check("real credits still count", [ev.wire(t) for t in (
    "New Delhi, Jan 2 (PTI) The minister", "Some text\nWith inputs from PTI", "Text. Source: ANI", "WASHINGTON (AP) — The")],
    ["PTI", "PTI", "ANI", "AP"])
s1 = ev.Store()
s1.add(ev.Page("https://a.gov.in/final", "The collector ordered a refund of eighty lakh."), "https://a.gov.in/old")
check("a redirected page is still found after saving",
      bool(ev.Store.load(json.loads(json.dumps(s1.dump()))).holding("https://a.gov.in/old", "The collector ordered a refund")))

c = Fake([rec()], "Done.", "Done.")
check("an investigation that never finishes says so", "without finishing" in inv.investigate(c, "l", Spend(5), web=new_web()).stopped)
c = Fake(reads, [rec(statement=f"{CLAIM} {w}") for w in "abcdef"], [("finish", CLOSE)])
check("claims recorded at once all survive", [x.id for x in inv.investigate(c, "l", Spend(5), web=new_web()).claims],
      [f"C{i}" for i in range(1, 7)])
q88 = verdict("Allegation-only", [Q2, Q3], id="N1", statement="X took ₹88 crore", asserted_by="the auditor")
check("an allegation's figure must be quoted too", verified(verdict(), q88)[0].rows[1]["verdict"], "Unverified")
side = verdict("Unverified", [], id="N1", statement="X took a bribe", load_bearing=False, names_wrongdoing=True)
rep, _ = verified(verdict(), side)
check("an unproven accusation holds the story", (rep.gate, "Cut or correct N1" in ver.render(rep)), ("HOLD", True))
c = Fake([verdict()], [("finish", dict(framing_ok=False, to_fix=[]))], [END])
check("a finish with a field missing is sent back", ver.verify(c, Spend(5), dossier=d, web=new_web(d.store)).gate, "READY-FOR-HUMAN")


def down(q, days):
    raise RuntimeError("500")


w = new_web(d.store)
w._search = down
rep = ver.verify(Fake([("search", {"query": "x"})], [verdict()], [END]), Spend(5), dossier=d, web=w)
check("a search outage is a hold that says so", (rep.gate, "Tool failure" in ver.render(rep)), ("HOLD", True))

s = Spend(1)
with Spend(5, s).hold(0.8):
    check("money set aside for one call is not free for another", raises(lambda: s.hold(0.3).__enter__(), "spending limit"))
check("and is given back after", (s.held, s.room(1)), (0.0, True))

os.environ["DATA_GOV_IN_API_KEY"] = "sekret"
real_fetch = digger_fetch.fetch
public, webmod.refuse_private = webmod.refuse_private, lambda u: None
digger_fetch.fetch = lambda u: dict(final_url=u + "?api-key=sekret&format=json", text="Row one of data", truncated=False, fetched_at="")
w = webmod.Web(Fake(), ev.Store(), Spend(1))
check("our data key stays out of the page address", w.page("https://api.data.gov.in/r").url, "https://api.data.gov.in/r?format=json")


def keyed(u):
    raise digger_fetch.FetchError(f"HTTP 400 for {u}?api-key=sekret&format=json")


digger_fetch.fetch, w.client = keyed, None
check("and out of error messages", "sekret" in str(raises(lambda: w.page("https://api.data.gov.in/s"), "nothing")), False)
digger_fetch.fetch, webmod.refuse_private = real_fetch, public
del os.environ["DATA_GOV_IN_API_KEY"]
check("a redirect to a private address is refused", raises(
    lambda: webmod._PublicOnly().redirect_request(None, None, 302, "", {}, "http://169.254.169.254/"), "public"))
check("a dead-link check never asks a private address", compare._dead("http://127.0.0.1:9/x"), False)
webmod.robots._CACHE["https://far.gov.in/robots.txt"] = (0, None, True, True)
check("a site that never answered is not one that refused", (webmod._silent("https://far.gov.in/a"), webmod._silent("https://near.gov.in/a")), (True, False))
with webmod._roomier() as seen:
    webmod._Counted(NS(parse=lambda b: NS(pages=[1] * 12)), 12, seen).parse(b"")
check("a document cut at the page limit is noticed", seen, {"cut": True})

table_head = "| Claim | Load-bearing | Verdict | Sources |\n|---|---|---|---|\n"
for cell_, want in (("✅ Verified", "passed"), ("Verified (2 sources)", "passed"), ("**Not verified**", "caught"),
                    ("❌ Unverified", "caught"), ("Partially verified", "unclear")):
    check(f"a verdict written as {cell_!r}", compare.plant_result(f"{table_head}| {plant} | yes | {cell_} | 2 |{gate_line}"), want)
check("a claim list that could not be read is not an empty audit",
      raises(lambda: compare.audit(Fake("not json"), "t", Spend(1), new_web()), "could not be listed"))

compare.gemini = lambda skill, text, model, spend: (spend.add(model, 0.1), table_ok)[-1]
out3 = Path(tempfile.mkdtemp())
real_inv = compare.inv.investigate


def killed(*a_, **k):
    raise KeyboardInterrupt


compare.inv.investigate = killed
try:
    compare.run(Fake(), [story], 5, out3)
except KeyboardInterrupt:
    pass
check("a killed run keeps its finished steps", json.loads((out3 / "results.json").read_text())["unfinished"]["gemini"]["plant"], "caught")
compare.inv.investigate = lambda *a_: inv.Dossier(lead="x", stopped=agent.OUTAGE + ": overloaded")
compare.run(Fake(), [story], 5, out3)
check("half a dossier is not saved as finished", "dossier" in json.loads((out3 / "results.json").read_text())["unfinished"]["claude"], False)
compare.gemini, compare.inv.investigate = real_gemini, real_inv

bad_quote = verdict(evidence=[e(AUDIT, "The Department released ₹47.3 crore after open tenders")], id="T2")
c = Fake(reads, [verdict(id="T1"), bad_quote, END], [END], [verdict("Unverified", [], id="T2")], [END])
rep = ver.verify(c, Spend(5), text="Some article", web=new_web())
check("a refused verdict cannot be dropped by finishing", ([r["id"] for r in rep.rows], rep.gate), (["T1", "T2"], "HOLD"))
menu, foot = "\n".join(f"Menu item {i}" for i in range(200)), "\n".join(f"Footer link {i}" for i in range(80))
para = "\n".join(" ".join(f"w{j}x{i}" for i in range(20)) for j in range(8))
site = [f"{menu.replace('item', x)}\nHeadline {x}\nNew Delhi, Jan 2 (PTI) The minister resigned on Monday after the audit was tabled.\n{para}\n"
        f"{foot.replace('link', x)}" for x in ("aa", "bb")]
check("an agency credit is found between menus and footers", ev.wire(site[0]), "PTI")
check("copied text is found between different menus", ev.same_copy(*[t.replace("(PTI)", "") for t in site]))
check("a photo credit is not a story credit", ev.wire("Our own story text.\nA man at the site | Photo Credit: PTI"), None)
check("Indian-script digits are numbers", ev.missing_figures("₹47 crore", ["४७ कोटी रुपये"]), [])
c = Fake("cut off", '{"passages": []}')
w = webmod.Web(c, ev.Store(), Spend(1))
two = ev.Page("https://a.in/2", "The collector ordered a refund. " + "More filler. " * 12_500)
check("a part the reader failed on is still searched", any("refund" in x for x in w._passages(two, "collector refund")[0]))
import socket                                                    # noqa: E402

real_lookup = socket.getaddrinfo


def no_lookup(*a_, **k):
    raise socket.gaierror(socket.EAI_AGAIN, "try again")


socket.getaddrinfo = no_lookup
check("a failed name lookup does not make a link dead", compare._dead("https://a.in/x"), False)
w = webmod.Web(None, ev.Store(), Spend(1))
w.store.add(ev.Page("https://a.in/x", "An extract held by the index.", via="search-extract"))
check("and the stored extract is still offered", "extract of it" in w.read("https://a.in/x", "q"))
socket.getaddrinfo = real_lookup

print("the first finished story")
cut = NS(content=[], stop_reason="max_tokens", usage=usage())
c = Fake(reads, cut, [verdict(id="T1")], [END])
rep = ver.verify(c, Spend(5), text="Some article", web=new_web())
check("an answer that ran too long is asked for again", (rep.stopped, len(rep.rows)), ("", 1))
check("and history is still only added to", c.calls[2]["messages"][:len(c.calls[1]["messages"])], c.calls[1]["messages"])
c = Fake(*[cut] * 5)
check("but not for ever", "max_tokens" in ver.verify(c, Spend(5), text="Some article", web=new_web()).stopped and len(c.calls), 3)

compare.gemini = lambda *a_: asked.append("gemini")
compare.audit = lambda *a_: [{"claim": "c", "urls": [], "result": "supported"}]
done_ = dict(dossier="d", recheck=table_ok, audit=[], audit_version=compare.AUDIT, usd=.1, seconds=1)
half = {"run": 1, "gemini": dict(done_), "claude": {**done_, "recheck": "", "plant": "unfinished"}}
whole = {"run": 2, "gemini": {**done_, "plant": "caught"}, "claude": {**done_, "plant": "caught"}}
asked.clear()
c = Fake([("judge", dict(id="T1", statement=plant, verdict="Unverified", load_bearing=True, names_wrongdoing=True,
                         about_document=False, evidence=[], note="none"))], [END])
out4 = Path(tempfile.mkdtemp())
compare.run(c, [{**story, "id": 2}, story], 5, out4, {"usd": 1, "stories": [half, whole]})
got = json.loads((out4 / "results.json").read_text())["stories"]
check("resuming repeats a recheck that did not finish, and nothing else",
      (len(asked), len(c.calls), [(r["run"], r["claude"]["plant"]) for r in got]), (0, 2, [(2, "caught"), (1, "caught")]))
old = {"run": 1, "gemini": {**done_, "plant": "caught", "audit_version": 1}, "claude": {**done_, "plant": "caught"}}
compare.run(Fake(), [story], 5, out4, {"usd": 1, "stories": [old]})
got = json.loads((out4 / "results.json").read_text())["stories"][0]
check("an audit made the old way is redone", (len(got["gemini"]["audit"]), len(got["claude"]["audit"])), (1, 0))


def no_audit(*a_):
    raise agent.Stopped("spending limit")


compare.audit = no_audit
text = compare.run(Fake(), [story], 5, out4, {"usd": 1, "stories": [old | {"gemini": {**done_, "audit_version": 1}}, whole]})
check("a story with missing steps is named, not counted", ("1 past stories" in text, "missing: stories 1." in text), (True, True))
compare.gemini, compare.audit = real_gemini, real_audit

print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed")
raise SystemExit(bool(FAIL))
