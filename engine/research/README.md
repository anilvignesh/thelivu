# Claude research tool

Takes a lead, researches it, then verifies it, using Claude. It is meant to replace Gemini's
`news-investigator` and `source-verifier` jobs if it proves better. **It is not connected to the live
pipeline.** `compare` measures whether it is better.

```
python -m engine.research story "the lead"                       # shows the likely cost, runs nothing
python -m engine.research story "the lead" --max-usd 1.50        # runs, and cannot pass $1.50
python -m engine.research check article.md --max-usd 0.60        # verifies a finished text
python -m engine.research compare --runs 561,564 --max-usd 6     # Gemini against this, on past stories
python -m engine.research compare --resume <folder> --runs 561,564 --max-usd 3   # finish a stopped comparison
python -m engine.tests.run_research_cases                        # free, offline
```

Output goes to `articles/drafts/research/` (git-ignored): the dossier, the verification report, and for
`story` an `evidence.json` with the full text of every page read.

## What it does that the Gemini path does not

Gemini searches and writes in one step, and we see only its final text. Nothing checks that a cited page
exists or says what is claimed, and that has gone wrong before: one piece cited six sources and three were
404s (`engine/desks/ek/linkcheck.py`). Here the model only proposes, and code decides:

| Rule | Where |
|---|---|
| A quotation must be on the page it names, word for word | `evidence.Page.has` |
| Every figure in a fact or allegation must be in one of its quotations (plain years are not checked) | `evidence.missing_figures` |
| One owner, one agency story or copied text counts as one source | `evidence.Store.independent` |
| Only official sites can be graded primary, and only listed outlets count towards the two sources a claim needs | `evidence.cap_tier` |
| The gate (KILL, HOLD, FRAMING-FIX, READY-FOR-HUMAN) is worked out from the evidence, not written by the model | `verify.gate` |
| A run that is cut short, or skips a claim, is a HOLD | `verify.gate` |

Claude Haiku reads whole documents and passes back exact passages, and passages that do not match the page
are dropped. That keeps long audit reports cheap to read. Claude Sonnet 5.6 investigates, and a second Sonnet
conversation verifies without seeing the first one's labels.

These rules prove that a source says something. They cannot prove that the source is right.

## Settings

| Variable | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | required |
| `PERPLEXITY_API_KEY`, `PARALLEL_API_KEY` or `BRAVE_API_KEY` | optional search index. With none, Claude's own search is used |
| `THELIVU_SEARCH` | force `perplexity`, `parallel`, `brave` or `claude` |
| `THELIVU_RESEARCH_MODEL`, `THELIVU_VERIFY_MODEL` | default `claude-sonnet-5-6`; `claude-opus-5-6` also has a price set |

PDFs need `pip install liteparse`, as on the digger server.

It uses the Claude API. A Claude subscription is not an option for unattended runs: see the note above
`_run_attended` in `engine/agents/skill_runner.py`.

## Search options, checked 2027-01-02

| Search | Per 1,000 | [vals.ai web search test](https://vals.ai/benchmarks/web_search) with Claude Opus 5.5 |
|---|---|---|
| [Perplexity fast](https://docs.perplexity.ai/docs/search/fast-search) | $1 | 58.2% |
| [Parallel fast](https://parallel.ai/articles/best-free-web-search-api) | $1, with $5 free a month | 57.5% |
| [Claude's own](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool) | $10 | 53.8% |
| [Brave](https://api-dashboard.search.brave.com/documentation/pricing) | $5, with $5 free a month | not tested |
| Google, through Gemini | $14 after 5,000 free a month | 49.3% (with Gemini 4 Neon) |

That test is law and finance research, not Indian news. The three outside search services are written from
their documentation and have not been called yet.

## Known limits

- `evidence.OWNERS` and `evidence.ESTABLISHED` are hand-written lists. An owner missing from the first means
  two sister outlets count as two sources. A sound outlet missing from the second means a claim is held.
- Many `.gov.in` sites refuse foreign addresses. The tool then tries Claude's fetcher, then the search
  index's extract, and the dossier marks an extract as one. It does not work around robots.txt or a CAPTCHA.
- The lead-finding jobs (`story-scout`, `beat-monitor`, `story-tracker`, `source-scout`) are not covered yet.
