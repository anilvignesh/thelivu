import os
from pathlib import Path

# --- Model API keys ---
# Journalism/research runs on Gemini + Claude ONLY (no compromise). NVIDIA-hosted
# Gemma is used exclusively for the PRESENTATION side (carousel + video) — see
# skill_runner._NVIDIA_SKILLS.
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")
# NVIDIA build.nvidia.com — free hosted Gemma 4, OpenAI-compatible. Presentation only.
NVIDIA_API_KEY  = os.environ.get("NVIDIA_API_KEY", "")
NVIDIA_MODEL    = os.environ.get("NVIDIA_MODEL", "google/gemma-4-31b-it")
NVIDIA_BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

# --- YouTube (Data API v3, Shorts upload) ---
# OAuth client (Desktop app type) + a refresh token minted once via the one-time
# consent flow (publishing/youtube_auth.py) — the channel is whichever Google
# account did that consent (the Thelivu Gmail). Leave blank until set; youtube.py
# raises YouTubeNotConfigured so callers degrade gracefully, same pattern as IG.
YOUTUBE_CLIENT_ID     = os.environ.get("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")

# --- Instagram (graph.instagram.com, Content Publishing) ---
# IG_USER_ID: the Instagram professional account's numeric id. IG_ACCESS_TOKEN:
# a token issued via the "Instagram API with Instagram Login" flow, scoped
# with instagram_business_basic + instagram_business_content_publish. Leave
# blank until the Meta app is set up — slide approval degrades to "saved,
# post it yourself" until both are present.
IG_USER_ID      = os.environ.get("IG_USER_ID", "")
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")

# --- Slide file server (thelivu-agent only) ---
# Public base URL the thelivu-agent service is reachable at (Railway →
# thelivu-agent → Settings → Networking → Generate Domain). Rendered slide
# PNGs are served from here so Instagram's image_url fetch never needs a
# third-party host or an embedded secret. Port defaults to Railway's
# convention of injecting PORT for services with public networking enabled.
SLIDE_SERVER_BASE_URL = os.environ.get("SLIDE_SERVER_BASE_URL", "")
SLIDE_SERVER_PORT = int(os.environ.get("PORT", "8080"))

# --- Reels ---
# How the reel's video-script (a POST-GATE model step — the article is already
# verified + human-approved, so this never touches the trust gate) is produced:
#   "api"      — call the Claude API (Haiku 5.5; video-script is in _HAIKU_SKILLS).
#                ACTIVE default since 2026-09-08. The quota breaker guards it, so a
#                dry Claude budget now blocks reel builds — accepted deliberately.
#   "nvidia"   — free hosted model via NVIDIA (NVIDIA_API_KEY). No Anthropic/Gemini
#                credit, independent of the quota breaker, runs anywhere incl. the
#                dashboard. Was the default 2026-07-26 .. 2026-09-08.
#   "attended" — hand it to the human-driven terminal session (./attend reel <id>);
#                no API. Use when you want a human writing the script.
# Why the default moved (2026-09-08, Anil's call): the free script model was a small
# REASONING model whose deliberation bled into the output — measured 6/6 captions
# leaked on run #186, the cut that reached Instagram, and its leak-free rebuild was
# still an unusable 2-beat 8.4s fragment. Haiku: 0/5 leaked at ~$0.0095/reel. Five
# incidents (2026-08-26 .. 09-08) were all this one cause. Full note in
# engine/agents/skill_runner.py::_HAIKU_SKILLS and docs/mistakes.md.
# Either engine is charter-safe here: this is a POST-GATE step, not the silent
# trust-gate fallback the charter forbids. NVIDIA model overridable via
# NVIDIA_SCRIPT_MODEL; set THELIVU_REEL_MODE=nvidia to roll back.
REEL_MODE = os.environ.get("THELIVU_REEL_MODE", "api").strip().lower()

# Publishing behaviour — reels are the reach default; carousels are OPTIONAL, made
# on demand only for the stories where the receipts are the story (owner's call,
# 2026-07-26). So publishing no longer auto-queues a carousel. Flip to "1"/"true" to
# restore the old auto-carousel-on-every-publish behaviour.
AUTO_CAROUSEL_ON_PUBLISH = os.environ.get(
    "THELIVU_AUTO_CAROUSEL", "false").strip().lower() in ("1", "true", "yes")

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
# Anil's private chat with the bot (for draft review)
TELEGRAM_DRAFT_CHAT_ID = os.environ.get("TELEGRAM_DRAFT_CHAT_ID", "")
# The public channel (@thelivu or numeric ID)
TELEGRAM_CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID", "")
# Contact handle that fills the "[contact]" placeholder in the published footer
# (corrections / grievances). Written as an address, not "@thelivu.reports": Telegram would link that to @thelivu.
# The variable is not the old CONTACT_HANDLE, which may still hold a personal handle on the server.
CONTACT_HANDLE = os.environ.get("CORRECTIONS_CONTACT") or "instagram.com/thelivu.reports"
# Public join link for the channel (https://t.me/<handle>), shown as a permanent
# button at the top of the bio page. Blank until the channel has a public
# @username — the numeric TELEGRAM_CHANNEL_ID is not a linkable URL.
CHANNEL_PUBLIC_URL = os.environ.get("CHANNEL_PUBLIC_URL", "")
# Public profile links shown in the homepage masthead and footer; a link appears only when its variable is set.
INSTAGRAM_URL = os.environ.get("INSTAGRAM_URL", "")

# The 1.0 launch (docs/launch-1.0.md). LAUNCH_AT is a UTC time, "2027-02-01 04:30:00". Empty, or still ahead: one front page
# with every story, and no /beta. Once passed: stories published before it move to /beta in the old design, except the
# ones named in LAUNCH_STORIES ("601,612"), which are part of 1.0.
LAUNCH_AT = os.environ.get("THELIVU_LAUNCH_AT", "").strip()
LAUNCH_STORIES = [int(x) for x in os.environ.get("THELIVU_LAUNCH_STORIES", "").split(",") if x.strip().isdigit()]


def launch_cutoff():
    """LAUNCH_AT as 'YYYY-MM-DD HH:MM:SS' once it has passed, else None. A value that isn't a time counts as not launched."""
    import logging
    from datetime import datetime, timezone
    if not LAUNCH_AT:
        return None
    try:
        at = datetime.strptime(LAUNCH_AT, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        logging.getLogger("config").error("THELIVU_LAUNCH_AT is not a UTC time like 2027-02-01 04:30:00: %r", LAUNCH_AT)
        return None
    return LAUNCH_AT if at <= datetime.now(timezone.utc).replace(tzinfo=None) else None
YOUTUBE_URL = os.environ.get("YOUTUBE_URL", "")

# --- Optional web search ---
# Leave blank to use DuckDuckGo (free, no key). Set to use Brave Search.
BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY", "")

# --- Storage ---
DB_PATH = os.environ.get("DB_PATH", "thelivu.db")

# --- Approval mode ---
# "telegram" : send draft to Telegram bot for approve/kill/hold (production)
# "file"     : save draft to articles/drafts/ and log to dry-run-log (ban period / local)
APPROVAL_MODE = os.environ.get("APPROVAL_MODE", "file")

# --- Orchestrator polling interval ---
CHECK_INTERVAL_HOURS = int(os.environ.get("CHECK_INTERVAL_HOURS", "6"))

# --- Models ---
# Env-overridable so a routing change is a Railway variable, not a code push
# (the tech steward's recommendations apply this way).
# Sonnet 5, not 4.6 (2026-09-08). The 2026-07-26 decision to stay on 4.6 "through
# the Sonnet 5 intro-pricing window" has inverted: Sonnet 5 is now $2/$10 per MTok
# against 4.6's $3/$15, so the newer model is simply 33% cheaper. Railway already
# carried THELIVU_CLAUDE_MODEL=claude-sonnet-5, which is why both models show up in
# 30-day spend — everything that does NOT read that Railway variable (the Oracle
# reel VM, local command-center builds) was quietly running the pricier one. Moving
# the default aligns them and saves ~$1.97/mo at current volume, no quality tradeoff.
# Sonnet 5.6 at medium effort (2026-12-30): same $2/$10 as 5.5, cache reads $0.10. On 4 past
# stories (engine/model_compare.py) its drafts beat Sonnet 5.5 at high effort 4-0 with a blind
# judge, at the same cost. Its thinking cannot be turned off, and it rejects forced tool_choice
# and any change to `tools` or earlier turns once a conversation has thinking blocks.
CLAUDE_MODEL    = os.environ.get("THELIVU_CLAUDE_MODEL", "claude-sonnet-5-6")
# Always sent with CLAUDE_MODEL calls. Do not raise this to "high" without raising the
# 12,000-token output limits too: at high, 4 of 12 calls in the comparison were cut off.
# To go back to Sonnet 5.5 as it ran before, set THELIVU_CLAUDE_MODEL=claude-sonnet-5-5
# and THELIVU_CLAUDE_EFFORT=high.
CLAUDE_EFFORT   = os.environ.get("THELIVU_CLAUDE_EFFORT", "medium")
# Triage/selection/gating runs here — same Claude family, ~1/3 the price.
# Journalism (writing, editorial, verification) never routes to it.
HAIKU_MODEL     = os.environ.get("THELIVU_HAIKU_MODEL", "claude-haiku-5-5")
# Gemini 4 Hydrogen (2026-12-08, GA 2026-11-12): $1.50/$7.50, the same rate 3.8 Flash moves to on
# 2027-01-01 (December costs ~2x Flash's intro rate). Google Search grounding verified on v1 + v1beta.
GEMINI_MODEL    = os.environ.get("THELIVU_GEMINI_MODEL", "gemini-4-hydrogen")
# Stronger Gemini for the highest-stakes search-grounded stage (the trust gate).
# Gemini 4 Neon (2026-12-08, GA 2026-11-18): $3/$15 vs 2.5 Pro's $1.25/$10. Only the trust-gate skills use it.
GEMINI_PRO_MODEL = os.environ.get("GEMINI_PRO_MODEL", "gemini-4-neon")
# When Gemini's quota, billing or key fails, the search skills run on CLAUDE_MODEL with
# Claude's own web search instead of stopping the engine. Set to 0 to pause as before.
GEMINI_BACKUP = os.environ.get("THELIVU_GEMINI_BACKUP", "1").strip() != "0"
# Most searches one backup call may make ($10 per 1,000, on top of tokens).
BACKUP_MAX_SEARCHES = int(os.environ.get("THELIVU_BACKUP_MAX_SEARCHES", "8"))

# --- Paths ---
REPO_ROOT = Path(__file__).parent.parent
SKILLS_DIR = REPO_ROOT / "engine" / "skills"
# Second-desk skills live under their own root, one directory per desk:
# engine/desks/<desk>/skills/<skill>/SKILL.md. The news desk keeps SKILLS_DIR
# unprefixed so nothing about it moves. See docs/everyone-knows-desk.md.
DESKS_DIR = REPO_ROOT / "engine" / "desks"
SOURCES_YAML = REPO_ROOT / "engine" / "sources.yaml"
WATCHLIST_YAML = REPO_ROOT / "engine" / "watchlist.yaml"
ARTICLES_DIR = REPO_ROOT / "articles"
DRY_RUN_LOG = REPO_ROOT / "engine" / "dry-run-log.md"
