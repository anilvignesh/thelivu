# Which model should draw the reel pictures (December 2026)

A recommendation, not a change: `publishing/illustrate.py` still asks FLUX.1-dev on NVIDIA first and FLUX.1-schnell on Cloudflare second.

**Recommendation: make FLUX.2 [klein] 4B on Cloudflare Workers AI the main model.** Same account and token we already use.

| Model | Cost of one reel picture | Notes |
|---|---|---|
| FLUX.1-schnell, Cloudflare (today's fallback) | about 96 neurons at 1024x1024, 8 steps | no size or seed control in our calls |
| **FLUX.2 [klein] 4B, Cloudflare** | **104 neurons ($0.0011)** | takes width, height and seed, so real 9:16; open weights, Apache 2.0 |
| FLUX.2 [klein] 9B, Cloudflare | 1,364 neurons ($0.015) | about 7 pictures a day inside the free 10,000 neurons |
| Gemini 3.1 Flash Image, Google | $0.067 at 1K | paid tier only; about 60 times the cost of klein 4B |
| Z-Image Turbo, on the laptop | free | about 4 to 9.5 minutes a picture there; laptop must be on |

Why not stay on NVIDIA: the October audit records FLUX.1-dev failing there, and a developer-forum report of 28 December 2026 says NVIDIA's hosted
klein 4B returns a filtered black frame for harmless prompts. A public model list also has a change titled "remove retired FLUX.1 dev, schnell and
Kontext dev" for NVIDIA; only its title could be read, and NVIDIA's own notice was not found, so treat retirement as likely, not confirmed.

**Side-by-side test, 2026-12-29** (six scenes in our house style, one picture each per model, judged by Claude, not yet by a person):

| | FLUX.1-schnell | FLUX.2 klein 4B |
|---|---|---|
| Matches the scene | 2 of 6, 3 partly, 1 not (it drew two people and no canal) | 5 of 6, 1 mostly |
| Size | 1024x1024, a 9:16 crop loses 44% of the width | 768x1344 |
| Time | 2 to 8 s | 3 to 6 s |
| Gibberish lettering | none | none |

klein is softer and more shaded than flat screenprint; schnell has the bolder print look when it works. One picture per scene shows a direction, not a failure rate.

When switching: klein takes multipart form data, not JSON, and its step count is fixed at 4, so `_try_cloudflare` needs a new request shape. `illustration_health.py` pings the old models and must follow.

Sources, read 2026-12-29 (some through stored copies up to a month old): [Cloudflare pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/),
[Cloudflare klein 4B notes](https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/),
[klein 4B model card](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B/blob/main/README.md),
[Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing),
[NVIDIA forum report](https://forums.developer.nvidia.com/t/cosmos3-nano-returns-http-404-not-provisioned-public-api-endpoints-and-flux-2-klein-4b-returns-content-filtered-for-every-prompt/394076),
[models.dev change](https://github.com/anomalyco/models.dev/pull/17165). Laptop timings come from its own past runs.
