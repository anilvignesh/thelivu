# Thelivu

## Second Brain (om MCP)

This laptop's persistent memory vault lives at `~/second-brain` (Obsidian, `obsidian-mind` template) and is reachable from this repo via the **`om` MCP server** (registered in `.mcp.json`): `search`, `expand`, `recall`, `remember`, `record_work`, `reason`, `health`.

**Before making an architectural or workflow decision in this repo, call `recall` first** (it's scoped to this project automatically) — this repo's autonomy grants, editorial rules, cost-control setup, and infra gotchas were migrated into the vault on 2026-08-22 and may already answer the question. Don't re-derive or re-decide something `recall` would have surfaced.

**After finishing meaningful work — a decision, a shipped feature, a bug with a non-obvious cause — call `remember`** so it reaches future sessions here (and elsewhere, if `scope` is broader than `project`). Do not write into the vault's `memories/` tree directly; go through `om`.

This repo's own docs (`PROJECT-STATUS.md`, `engine/START-HERE.md`, `docs/HANDOFF.md`) remain the authoritative source for Thelivu's actual architecture and current state — the vault holds durable *lessons and decisions*, not a live mirror of the codebase.

## Design skills (impeccable + design-motion-principles)

Both skills live in `~/.claude/skills/`. Use them for any visual surface in this repo — don't hand-roll UI or motion without them.

- **`impeccable`** — design, critique, audit, polish: `command_center/static/` (dashboard UI), `publishing/sitestyle.py` (public site), reel/carousel frames (`publishing/reel_kinetic.py`, `reel_worker.py`, `belief_reel.py`), `longform.py`. Before first use run `/impeccable init` so it records a PRODUCT.md/DESIGN.md; seed DESIGN.md from `engine/BRAND.md`.
- **`design-motion-principles`** — any animation/transition: dashboard micro-interactions and kinetic reel motion. Use `audit` mode on existing motion, `create` mode for new.

Hard constraints the skills must respect: brand is a single ink-dark ground + gold accent, no tagline (`engine/BRAND.md`, decided 2026-07-26); facts outrank reach — design never changes or crops a claim/number; reel hook cold-opens on the sharpest fact.
