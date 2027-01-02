# Pre-publish re-verification gate

*Requested by Anil, 2026-10-23: "Journalism can't have lazy people. By review I mean we need a
decision tree. Have an agent re-verify everything before posting; if it's unable to, send it to me."*

This **reverses the 2026-08-29 decision** that removed the human gate (see
`engine/distribution/sweep.py` docstring). The reversal is Anil's own, explicit, and replaces
"review after, by deleting" with "re-verify before, escalate when unsure".

## What it does

Nothing reaches the channel, Instagram or YouTube until a **second, independent agent has
re-checked it against live sources**. If that agent cannot clear it, the story goes to Anil's
Telegram with the reasons and the existing Approve / Kill / Hold buttons.

Two independence rules, both deliberate:
- The re-verifier does **not** read the investigator's dossier or the verifier's report. It gets
  the final article text only and starts from the sources. (A check that reads the earlier
  checks' conclusions inherits their blind spots.)
- It runs on Gemini Pro with Google Search grounding, not on the Claude model that wrote and
  reviewed the piece, so the writer and the checker are different models.

## The decision tree

Ordered. First match wins. Pure code in `engine/distribution/reverify.py::decide()`.

```
run enters the sweep (pending_human, or a ready reel/carousel whose run has no verdict)
│
├─ 0. not eligible (pre-TRIAL_START backlog)                      → SKIP  (unchanged)
├─ 1. artifact blocks: leaked self-talk, unfilled placeholder,
│     no sources block, no confidence label                       → BLOCK (known defect, never ship)
├─ 2. agent could not run / timed out / output unparseable /
│     extracted zero claims                                       → HOLD  (fail closed: unable to verify)
├─ 3. any claim CONTRADICTED by a live source                     → BLOCK (known inaccuracy, rebuild)
├─ 4. any claim UNSUPPORTED or COULD_NOT_CHECK                    → HOLD  (Anil decides)
├─ 5. names a real person alongside an allegation, or
│     LEGAL-FLAG: YES                                             → HOLD  (Anil decides)
└─ 6. every claim CONFIRMED with a source URL                     → CLEAR (publishes / posts)
```

- **CLEAR** → proceeds exactly as today. Anil still gets the post-publish heads-up, now with the
  verdict and claim count.
- **HOLD** → Telegram card: why, the claims that failed, Approve / Kill / Hold. Anil's Approve
  goes through the existing `approve_<id>` handler and records `human_approved`.
- **BLOCK** → Telegram card, Kill / Hold only (no Approve button). A story with a contradicted
  claim is rebuilt, not waved through ("never offer shipping a known error as an option").

Reels and carousels inherit the article's verdict. A ready reel whose run has none (everything
published before this gate) is re-verified first, then posted, held, or blocked the same way.

## Defaults I chose (Anil can flip each in `reverify.py`)

| Constant | Default | Meaning |
|---|---|---|
| `MINOR_TOLERANCE` | `0` | unconfirmed claims allowed before HOLD. Strict, per "can't have lazy people". |
| `ROUTE_NAMED_PERSON_TO_HUMAN` | `True` | restores the named-person/allegation human tap that 08-29 removed. |
| `REVERIFY_ENABLED` | `True` (kill switch via kv `reverify_disabled`) | off = old behaviour. |

## Data

`pipeline_runs`: `reverify_verdict` (`clear` / `held` / `blocked` / `human_approved`),
`reverify_report` (the claim table), `reverify_at`. NULL = never re-verified.

## Out of scope for this change (follow-ups)

- Re-verifying a **reel's own spoken lines** against the article. Reels today inherit the article
  verdict and still pass the existing gates (number containment, claim matching, self-talk).
- Carousels (paused) and the EK/GK belief desks (retired) are covered only by the same
  `_autopublish_eligible` check, not tuned.

## Verification plan

`python -m shared.tests.run_reverify_cases` — decision tree on every branch, parser, fail-closed
paths, kill switch, and the sweep wiring (no network, fake agent). Then a dry read-only run of the
agent on one real published article before deploy.

## Deploy note

Pushing to `main` auto-deploys to Railway prod. This lives on branch `prepublish-gate`; nothing is
pushed until Anil says so.
