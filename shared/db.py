import json
import logging
import os
from datetime import datetime, timezone

log = logging.getLogger(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL", "")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv_store (
    key   TEXT PRIMARY KEY,
    value TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS source_proposals (
    id          SERIAL PRIMARY KEY,
    name        TEXT,
    platform    TEXT,
    handle      TEXT,
    feed_url    TEXT,
    lean        TEXT,
    role        TEXT,
    tier        INTEGER,
    notes       TEXT,
    tg_msg_id   INTEGER,
    status      TEXT DEFAULT 'pending',
    proposed_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS approved_sources (
    id        SERIAL PRIMARY KEY,
    name      TEXT,
    platform  TEXT,
    handle    TEXT,
    feed_url  TEXT,
    lean      TEXT,
    role      TEXT DEFAULT 'lead',
    tier      INTEGER DEFAULT 3,
    notes     TEXT,
    status    TEXT DEFAULT 'active',
    added_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS token_usage (
    id              SERIAL PRIMARY KEY,
    run_id          INTEGER,
    skill           TEXT,
    model           TEXT,
    input_tokens    INTEGER DEFAULT 0,
    output_tokens   INTEGER DEFAULT 0,
    recorded_at     TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pending_topics (
    id          SERIAL PRIMARY KEY,
    topic       TEXT NOT NULL,
    source      TEXT DEFAULT 'owner',
    submitted_at TIMESTAMP DEFAULT NOW(),
    status      TEXT DEFAULT 'queued'
);

CREATE TABLE IF NOT EXISTS engine_events (
    id          SERIAL PRIMARY KEY,
    kind        TEXT,
    level       TEXT DEFAULT 'info',
    title       TEXT NOT NULL,
    body        TEXT,
    report      TEXT,
    run_id      INTEGER,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS seen_items (
    video_id    TEXT PRIMARY KEY,
    source      TEXT,
    ingested_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id                  SERIAL PRIMARY KEY,
    video_id            TEXT,
    source              TEXT,
    throughline         TEXT,
    trust_gate          TEXT,
    draft_text          TEXT,
    review_text         TEXT,
    verification_report TEXT,
    status              TEXT DEFAULT 'investigating',
    tg_msg_id           INTEGER,
    legal_flag          BOOLEAN DEFAULT FALSE,
    legal_reason        TEXT,
    slug                TEXT,
    -- Which desk produced this run: 'news' | 'ek' | 'gk'. Declared here as well as
    -- in the ALTER migration so a fresh database can carry the index below.
    desk                TEXT NOT NULL DEFAULT 'news',
    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS publications (
    id              SERIAL PRIMARY KEY,
    run_id          INTEGER REFERENCES pipeline_runs(id),
    channel_msg_ids TEXT,
    confidence      TEXT,
    published_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS active_agents (
    id          SERIAL PRIMARY KEY,
    run_id      INTEGER,
    skill       TEXT,
    model       TEXT,
    topic       TEXT,
    started_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS lead_queue (
    id           SERIAL PRIMARY KEY,
    video_id     TEXT UNIQUE,
    source       TEXT,
    source_id    TEXT,
    video_url    TEXT,
    title        TEXT,
    throughline  TEXT,
    claims       TEXT,
    status       TEXT DEFAULT 'queued',
    created_at   TIMESTAMP DEFAULT NOW(),
    processed_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS carousel_runs (
    id             SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES pipeline_runs(id),
    article_url    TEXT,
    caption        TEXT,
    status         TEXT DEFAULT 'queued',
    tg_msg_id      INTEGER,
    ig_media_id    TEXT,
    ig_permalink   TEXT,
    created_at     TIMESTAMP DEFAULT NOW(),
    posted_at      TIMESTAMP,
    files_cleaned_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS carousel_slides (
    id             SERIAL PRIMARY KEY,
    carousel_id    INTEGER REFERENCES carousel_runs(id),
    position       INTEGER,
    headline       TEXT,
    image_path     TEXT,
    image_url      TEXT
);

CREATE TABLE IF NOT EXISTS reels (
    id             SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES pipeline_runs(id),
    kind           TEXT DEFAULT 'narrated',
    caption        TEXT,
    mp4            BYTEA,
    status         TEXT DEFAULT 'ready',
    ig_media_id    TEXT,
    ig_permalink   TEXT,
    notes          TEXT,
    created_at     TIMESTAMP DEFAULT NOW(),
    posted_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bio_links (
    id          SERIAL PRIMARY KEY,
    title       TEXT,
    url         TEXT,
    pinned      BOOLEAN DEFAULT FALSE,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS digs (
    id             SERIAL PRIMARY KEY,
    title          TEXT NOT NULL,
    question       TEXT,
    kerala_anchor  TEXT,
    hypothesis     TEXT,
    status         TEXT DEFAULT 'scoping',
    priority       INTEGER DEFAULT 2,
    watchlist_id   TEXT,
    owner_note     TEXT,
    next_action_at TIMESTAMP,
    created_at     TIMESTAMP DEFAULT NOW(),
    updated_at     TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dig_updates (
    id          SERIAL PRIMARY KEY,
    dig_id      INTEGER REFERENCES digs(id),
    kind        TEXT DEFAULT 'note',
    body        TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_desk ON pipeline_runs(desk);

CREATE TABLE IF NOT EXISTS belief_pieces (
    id            SERIAL PRIMARY KEY,
    run_id        INTEGER REFERENCES pipeline_runs(id),
    belief        TEXT NOT NULL,
    shape         TEXT,
    currency      TEXT,
    case_anchor   TEXT,
    counter_case  TEXT,
    so_what       TEXT,
    spine         TEXT,
    label         TEXT,
    created_at    TIMESTAMP DEFAULT NOW()
);

-- The belief desks' intake. Owner-supplied beliefs land here as 'queued' and the
-- scout's proposals as 'proposed', so the owner's own submission never waits
-- behind an approval step it doesn't need. See docs/everyone-knows-desk.md §6.
CREATE TABLE IF NOT EXISTS belief_queue (
    id          SERIAL PRIMARY KEY,
    belief      TEXT NOT NULL,
    source      TEXT,                      -- owner | scout
    theme       TEXT,
    lane        TEXT,                      -- the scout's guess: ek | gk
    note        TEXT,                      -- currency / record / so-what, as found
    status      TEXT NOT NULL DEFAULT 'queued',  -- proposed|queued|running|done|dropped
    run_id      INTEGER,
    result      TEXT,
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW()
);

-- Readership. The engine has measured its own production in detail since day
-- one and its readership not at all. See docs/reach-analytics.md.
--
-- No IP, no raw user-agent, no cookie, no third party. `visitor_hash` is
-- sha256(ip + ua + a salt regenerated each UTC day), so "unique readers today"
-- is answerable and cross-day tracking is impossible by construction rather
-- than by policy. `referrer_host` is the host only — a full referrer can carry
-- a search query, which is content about the reader.
CREATE TABLE IF NOT EXISTS page_reads (
    id            SERIAL PRIMARY KEY,
    slug          TEXT NOT NULL,
    run_id        INTEGER,
    is_bot        BOOLEAN DEFAULT FALSE,   -- crawlers/link-unfurlers, kept not dropped
    visitor_hash  TEXT,
    referrer_host TEXT,
    read_at       TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_page_reads_at ON page_reads (read_at);
CREATE INDEX IF NOT EXISTS idx_page_reads_slug ON page_reads (slug);

-- Instagram. One row per post; `run_id` ties it back to the story it came from.
CREATE TABLE IF NOT EXISTS ig_media (
    media_id      TEXT PRIMARY KEY,
    media_type    TEXT,               -- CAROUSEL_ALBUM | VIDEO
    product_type  TEXT,               -- FEED | REELS
    permalink     TEXT,
    caption       TEXT,
    run_id        INTEGER,
    posted_at     TIMESTAMP,
    seen_at       TIMESTAMP DEFAULT NOW()
);

-- Append-only snapshots: a post's numbers keep moving for days and the shape of
-- that curve is the interesting part. Both media types return this exact metric
-- set, which is why one table covers reels and carousels.
CREATE TABLE IF NOT EXISTS ig_media_metrics (
    id          SERIAL PRIMARY KEY,
    media_id    TEXT NOT NULL,
    reach       INTEGER,
    views       INTEGER,
    likes       INTEGER,
    comments    INTEGER,
    saved       INTEGER,
    shares      INTEGER,
    captured_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ig_metrics_media ON ig_media_metrics (media_id, captured_at);

-- One row per UTC day, upserted. Exists because the API will not give us
-- yesterday: account reach with period=day returns two days, and
-- followers_count is a bare current number with no history at all. If we do not
-- snapshot, the history does not exist.
CREATE TABLE IF NOT EXISTS audience_daily (
    day                TEXT PRIMARY KEY,   -- YYYY-MM-DD, UTC
    followers          INTEGER,   -- Instagram
    reach_day          INTEGER,
    accounts_engaged   INTEGER,
    total_interactions INTEGER,
    tg_subscribers     INTEGER,   -- Telegram channel; per-post views are MTProto-only
    updated_at         TIMESTAMP DEFAULT NOW()
);

-- YouTube — added 2026-08-17. Deliberately no yt_media table mirroring
-- ig_media: a Short's video_id/run_id already lives on reels.youtube_video_id
-- (set the moment it's cross-posted, see engine/distribution/sweep.py), so a
-- title/permalink duplicate table would just be a second place for that to
-- drift out of sync. This is metrics only, append-only same as Instagram's —
-- the videos.list API gives current totals, not history, so if we don't
-- snapshot it the curve doesn't exist.
CREATE TABLE IF NOT EXISTS yt_video_metrics (
    id          SERIAL PRIMARY KEY,
    video_id    TEXT NOT NULL,
    views       INTEGER,
    likes       INTEGER,
    comments    INTEGER,
    captured_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_yt_metrics_video ON yt_video_metrics (video_id, captured_at);

-- System-wide health snapshots — added 2026-08-18, the third piece of the
-- self-improving-framework work (news-desk learning, EK-desk learning, this).
-- Same "if we don't write it down the history doesn't exist" reasoning as
-- ig/yt metrics above: a model going from 0.5s to 18s doesn't announce
-- itself, and yesterday's stuck-reel incident was exactly that happening
-- invisibly until a real render failed. See engine/agents/model_health.py.
CREATE TABLE IF NOT EXISTS model_health_checks (
    id          SERIAL PRIMARY KEY,
    model       TEXT NOT NULL,
    ok          BOOLEAN NOT NULL,
    latency_s   REAL,
    error       TEXT,
    checked_at  TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_model_health_model ON model_health_checks (model, checked_at);

-- Tier-0 digger (docs/plans/07-tier0-digger.md). Deliberately its OWN tables:
-- free-tier models write here continuously and unreviewed, so they must not
-- touch pending_topics/digs, which are live in production. Promotion into the
-- real pipeline happens later, behind the pre-filter and the batched review.
CREATE TABLE IF NOT EXISTS digger_candidates (
    id          SERIAL PRIMARY KEY,
    target_key  TEXT NOT NULL,
    title       TEXT NOT NULL,
    finding     TEXT,
    source_url  TEXT NOT NULL,
    excerpt     TEXT,
    model_a     TEXT,
    model_b     TEXT,
    answer_a    TEXT,
    answer_b    TEXT,
    -- 'agree' | 'differ' | 'single'. 'differ' is a signal to a reviewer, not an
    -- error: two free models reading the same page differently is exactly the
    -- extraction slip the cross-check exists to surface.
    agreement   TEXT DEFAULT 'single',
    status      TEXT DEFAULT 'new',
    fetched_at  TIMESTAMP,
    created_at  TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_digger_candidates_status ON digger_candidates (status, created_at);
CREATE INDEX IF NOT EXISTS idx_digger_candidates_target ON digger_candidates (target_key, created_at);

-- Per-cycle accounting. Kept HERE and not in shared/budget.py on purpose: Tier 0
-- is free-tier by definition, and a free-provider outage must never trip the
-- $3/day cap that guards real Claude/Gemini spend.
-- Every document the digger has read, by content hash.
--
-- Until 2026-09-13 a published Thelivu figure was backed by a URL and a short
-- quote; the document itself was read and dropped. That is the wrong exposure
-- for an outlet whose whole claim is that it runs on facts — government PDFs
-- move and vanish, and sansad.in silently reshaped every question URL under us
-- in the same week (see engine/digger/routing.py).
--
-- The bytes are NOT here. They go to the laptop, content-addressed: a 15MB
-- audit report per row would turn a Railway Postgres into a file server, and
-- the cheapest disk we own has 383GB free. This table is the index — what we
-- read, when, from where, whether it took OCR, and whether the bytes have been
-- collected yet (pulled_at IS NULL means still on the digger's spool).
CREATE TABLE IF NOT EXISTS archived_docs (
    sha256       TEXT PRIMARY KEY,
    url          TEXT NOT NULL,
    final_url    TEXT,
    content_type TEXT,
    byte_size    INTEGER,
    fetched_at   TIMESTAMP,
    ocr_used     BOOLEAN DEFAULT FALSE,
    -- The copy we do not host. Independently timestamped and citable, and it
    -- outlives us — which is the point of citing it rather than ourselves.
    wayback_url  TEXT,
    pulled_at    TIMESTAMP,
    created_at   TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_archived_docs_pending ON archived_docs (pulled_at, created_at);

-- The full text of every document we have read, kept so it can be READ AGAIN.
--
-- Anil, 2026-09-14, on why our findings look like a normal agency's: "the what
-- we find is on par with a normal news agency." The measurement that explained
-- it: Kerala's 2024 audit report is 258 pages and 561,598 characters, and the
-- digger read 40,000 of them — 7.1%%. What it kept afterwards was a 125-char
-- excerpt.
--
-- So every finding came from the executive summary of a report whose findings
-- the auditor had already announced, and nothing could ever be compared with
-- anything else, because nothing was retained. A better model reading the first
-- 7%% of one document still produces a one-document finding.
--
-- THE TEXT LIVES HERE AND THE BYTES LIVE ON THE LAPTOP. Text is small (a
-- 258-page report is ~0.5MB) and has to be queryable from anywhere; the PDF is
-- 2MB and only has to be producible on demand. archived_docs is the index of
-- the bytes; this is the index of the words.
--
-- Deliberately NOT filled by the digger. That box is 945MB and stalls parsing a
-- 258-page PDF (measured 2026-09-14) — full reads happen on the laptop or the
-- worker, which is also where an attended pass would run.
CREATE TABLE IF NOT EXISTS documents (
    sha256      TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    title       TEXT,
    source_key  TEXT,          -- which target/office it came from
    published   TEXT,          -- the year or date on the document, when known
    pages       INTEGER,
    chars       INTEGER,
    text        TEXT NOT NULL,
    read_at     TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_documents_source ON documents (source_key, published);

-- Findings extracted from the corpus, one row per claim.
--
-- The corpus (126.7M characters across 29 states and 10 years) had no consumer
-- until this. A pile of text nobody queries is not an asset.
--
-- WHY `cause` IS A COLUMN AND NOT A DETAIL. The first scan of the corpus
-- returned, in its top eight results, three flood-damage figures — Karnataka
-- floods, Karnataka drought, Bihar floods — presented exactly like failures.
-- They are enormous numbers in audit reports next to the word "loss", and no
-- amount of pattern-matching separates them from the Punjab finding beside
-- them, where 33,973 crore was advanced and 1,422 crore recovered.
--
-- "The state failed" and "it rained" are different stories, and confusing them
-- once would cost more than every finding here is worth. So the extractor must
-- commit to one, and a row that cannot say which is held for a person.
CREATE TABLE IF NOT EXISTS findings (
    id          SERIAL PRIMARY KEY,
    doc_sha256  TEXT NOT NULL,          -- the document in `documents`
    source_key  TEXT,                   -- which office/state
    published   TEXT,                   -- the document's year
    claim       TEXT NOT NULL,          -- what was found, in our words
    excerpt     TEXT,                   -- VERBATIM from the document, or empty
    amount_cr   NUMERIC,                -- rupees crore, when one is stated
    category    TEXT,                   -- recovery|idle|non-compliance|delay|...
    -- 'state' = an act or omission of government; 'external' = flood, drought,
    -- pandemic; 'unclear' = held for a person rather than guessed.
    cause       TEXT,
    status      TEXT DEFAULT 'new',     -- new | promoted | rejected
    model       TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_findings_doc ON findings (doc_sha256);
CREATE INDEX IF NOT EXISTS idx_findings_triage ON findings (status, cause, amount_cr);
CREATE INDEX IF NOT EXISTS idx_findings_where ON findings (source_key, published);

CREATE TABLE IF NOT EXISTS digger_runs (
    id               SERIAL PRIMARY KEY,
    target_key       TEXT,
    started_at       TIMESTAMP DEFAULT NOW(),
    finished_at      TIMESTAMP,
    ok               BOOLEAN DEFAULT FALSE,
    docs_fetched     INTEGER DEFAULT 0,
    candidates_found INTEGER DEFAULT 0,
    model_calls      INTEGER DEFAULT 0,
    error            TEXT
);
CREATE INDEX IF NOT EXISTS idx_digger_runs_started ON digger_runs (started_at);

-- Candidate record-sources the scout turns up. Mirrors how source-scout already
-- treats media sources (engine/skills/source-scout/SKILL.md): it NOMINATES and
-- stops. A source, once trusted, quietly shapes every story that flows through
-- it, so the bar is higher than for a single story and activation is a human
-- decision. `status` starts 'proposed' and only a person moves it to 'active'.
-- The validation columns exist so that decision is well-informed rather than a
-- guess about a URL.
CREATE TABLE IF NOT EXISTS digger_targets (
    id           SERIAL PRIMARY KEY,
    key          TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    index_url    TEXT NOT NULL,
    link_pattern TEXT,
    brief        TEXT NOT NULL,
    status       TEXT DEFAULT 'proposed',   -- proposed | active | rejected
    proposed_by  TEXT DEFAULT 'scout',
    -- validation evidence, filled by engine/digger/discover.py
    robots_ok    BOOLEAN,
    fetch_ok     BOOLEAN,
    doc_links    INTEGER,
    sample_url   TEXT,
    doc_format   TEXT,
    validation_error TEXT,
    validated_at TIMESTAMP,
    decided_by   TEXT,
    decided_at   TIMESTAMP,
    created_at   TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_digger_targets_status ON digger_targets (status);

-- RTI applications. The statutory route to records nobody publishes, which is
-- where the genuinely unavailable material turned out to be (see
-- publishing/rti.py). Filing is a person's act — identity, fee, address — so
-- this table drafts, tracks and reminds; it does not file.
--
-- `status` distinguishes a written refusal from silence past the 30-day
-- deadline (deemed_refused). Both are appealable and both are leads: what an
-- authority declines to disclose, and which exemption it reaches for, is often
-- more revealing than the record.
CREATE TABLE IF NOT EXISTS rti_requests (
    id            SERIAL PRIMARY KEY,
    authority     TEXT NOT NULL,
    subject       TEXT NOT NULL,
    body          TEXT NOT NULL,
    gap_claim     TEXT,
    status        TEXT DEFAULT 'drafted',
    filed_on      TIMESTAMP,
    reply_by      TIMESTAMP,
    replied_on    TIMESTAMP,
    exemption_cited TEXT,
    outcome_note  TEXT,
    lead_flagged  BOOLEAN DEFAULT FALSE,
    created_at    TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rti_status ON rti_requests (status, reply_by);

-- Stories a reel could not hold. Written by the reel build at the exact moment
-- the format's own overflow rule runs out: the script was rewritten shorter
-- ONCE, told to cut whole beats, and is still over the ceiling — so the only
-- remaining cuts are the hook, the close, or a load-bearing attribution, which
-- the rule forbids. That is the graduation signal, and it is the reel pipeline
-- reporting it about itself rather than a second judgement bolted alongside.
--
-- The reel still ships. This records that the story ALSO owes a long video.
CREATE TABLE IF NOT EXISTS longform_queue (
    id          SERIAL PRIMARY KEY,
    run_id      INTEGER,
    title       TEXT,
    reason      TEXT,
    reel_seconds REAL,
    -- queued -> scripted -> script_ok -> rendered -> posted (or dropped).
    -- publishing/longform.py owns the legal moves; this column only stores them.
    status      TEXT DEFAULT 'queued',
    -- Where the two artefacts live. They are FILES, not columns: a 1,300-word
    -- script and an eight-minute MP4 do not belong in a row, and both review
    -- gates need to hand a human the thing itself, not a database id.
    script_path TEXT,
    -- The script ITSELF, not just where it was written. Railway writes it and
    -- the reel-worker box renders it: a path is meaningful only on the machine
    -- that created it, and Railway's filesystem is ephemeral besides. Found on
    -- the first successful script (2026-09-13) — script_path pointed at
    -- /app/articles/drafts/... and the render box could not see a byte of it.
    script_text TEXT,
    video_path  TEXT,
    -- Uploaded UNLISTED at render time so gate 2 can be watched on YouTube
    -- itself rather than off a fileserver that would have to stream 200MB.
    -- "Posting" is then a privacy flip, not a second upload.
    youtube_video_id TEXT,
    queued_at   TIMESTAMP DEFAULT NOW(),
    decided_at  TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_longform_queue_status ON longform_queue (status, queued_at);

-- Every check the scout has made of an active source.
--
-- A source does not fail with an error. It produces plausible nothing: the
-- index fetches, the extractor reads, the cycle logs "0 candidate(s)" and
-- sleeps, which is also what a healthy source on a quiet day looks like. On
-- 2026-09-14 four of nine targets turned out to have produced ZERO candidates
-- in every run they had ever made, and the only reason anyone found out was
-- someone asking the question by hand.
--
-- barren_targets() could already answer it. What was missing is that nobody
-- was asking on a schedule and nothing was written down, so "this has been
-- dead for six days" was an inference from a week of logs instead of a query.
-- That is what this table is: the scout's verify job, kept.
CREATE TABLE IF NOT EXISTS source_checks (
    id          SERIAL PRIMARY KEY,
    target_key  TEXT NOT NULL,
    checked_at  TIMESTAMP DEFAULT NOW(),
    robots_ok   BOOLEAN,
    fetch_ok    BOOLEAN,
    doc_links   INTEGER,
    -- ok | barren | unreachable | refused — `refused` is robots.txt or a bot
    -- wall and is NOT a fault to fix, it is an answer to respect.
    verdict     TEXT,
    detail      TEXT
);
CREATE INDEX IF NOT EXISTS idx_source_checks_key ON source_checks (target_key, checked_at);

-- What the synthesise tier found ACROSS documents.
--
-- `findings` answers "what does this document say". Nothing asked the questions
-- that no single document answers: the same objection in six consecutive years,
-- the same failure in fourteen states, a figure moving the wrong way after an
-- assurance. Those are where we stop being a commentator on a published audit
-- and become the primary source.
--
-- `evidence` is a JSON array of finding ids and is NOT NULL, because a
-- synthesis that cannot name its rows is an opinion. Every id in it points at a
-- finding that quotes a retained document, so provenance survives the whole
-- chain: document -> excerpt -> finding -> synthesis.
--
-- `peer_count` is stored rather than computed at read time. "14 of 30 states"
-- and "14 of 16 states" are different findings, and the peer set grows when a
-- new audit office is discovered — a claim must keep the denominator it was
-- true against.
--
-- `fingerprint` is UNIQUE so a nightly re-run updates rather than duplicates.
CREATE TABLE IF NOT EXISTS syntheses (
    id           SERIAL PRIMARY KEY,
    kind         TEXT NOT NULL,      -- recurring|structural|no-follow-through|wrong-direction
    jurisdiction TEXT,
    entities     TEXT,               -- JSON array of entity names
    years        TEXT,               -- JSON array of fiscal labels
    category     TEXT,
    claim        TEXT NOT NULL,
    evidence     TEXT NOT NULL,      -- JSON array of findings.id
    amount_cr    NUMERIC,
    peer_count   INTEGER,
    status       TEXT DEFAULT 'new', -- new | promoted | rejected
    fingerprint  TEXT UNIQUE,
    created_at   TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_syntheses_triage ON syntheses (status, kind);

-- The public corrections log (CHARTER.md §6). Append-only: there is no update or
-- delete helper, because a log that can be quietly edited is not a log. A mistake
-- in a correction is fixed by recording another one.
--
-- `headline` is a snapshot so an entry still reads if its story is later pulled.
-- `draft_before`/`draft_after` hold the full text either side of the change (NULL
-- when only a note was added). They are the internal audit trail and never leave
-- through get_public_corrections.
CREATE TABLE IF NOT EXISTS corrections (
    id           SERIAL PRIMARY KEY,
    run_id       INTEGER NOT NULL REFERENCES pipeline_runs(id),
    headline     TEXT,
    note         TEXT NOT NULL,
    draft_before TEXT,
    draft_after  TEXT,
    corrected_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_corrections_run ON corrections (run_id);
"""

# SQLite fallback schema (same structure, SQLite syntax)
_SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS kv_store (
    key   TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS source_proposals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT,
    platform    TEXT,
    handle      TEXT,
    feed_url    TEXT,
    lean        TEXT,
    role        TEXT,
    tier        INTEGER,
    notes       TEXT,
    tg_msg_id   INTEGER,
    status      TEXT DEFAULT 'pending',
    proposed_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS approved_sources (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT,
    platform  TEXT,
    handle    TEXT,
    feed_url  TEXT,
    lean      TEXT,
    role      TEXT DEFAULT 'lead',
    tier      INTEGER DEFAULT 3,
    notes     TEXT,
    status    TEXT DEFAULT 'active',
    added_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS token_usage (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER,
    skill           TEXT,
    model           TEXT,
    input_tokens    INTEGER DEFAULT 0,
    output_tokens   INTEGER DEFAULT 0,
    recorded_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pending_topics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    topic       TEXT NOT NULL,
    source      TEXT DEFAULT 'owner',
    submitted_at TEXT DEFAULT (datetime('now')),
    status      TEXT DEFAULT 'queued'
);

CREATE TABLE IF NOT EXISTS engine_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT,
    level       TEXT DEFAULT 'info',
    title       TEXT NOT NULL,
    body        TEXT,
    report      TEXT,
    run_id      INTEGER,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS seen_items (
    video_id    TEXT PRIMARY KEY,
    source      TEXT,
    ingested_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id            TEXT,
    source              TEXT,
    throughline         TEXT,
    trust_gate          TEXT,
    draft_text          TEXT,
    review_text         TEXT,
    verification_report TEXT,
    status              TEXT DEFAULT 'investigating',
    tg_msg_id           INTEGER,
    legal_flag          INTEGER DEFAULT 0,
    legal_reason        TEXT,
    slug                TEXT,
    desk                TEXT NOT NULL DEFAULT 'news',
    created_at          TEXT DEFAULT (datetime('now')),
    updated_at          TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS publications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER REFERENCES pipeline_runs(id),
    channel_msg_ids TEXT,
    confidence      TEXT,
    published_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS active_agents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER,
    skill       TEXT,
    model       TEXT,
    topic       TEXT,
    started_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS lead_queue (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id     TEXT UNIQUE,
    source       TEXT,
    source_id    TEXT,
    video_url    TEXT,
    title        TEXT,
    throughline  TEXT,
    claims       TEXT,
    status       TEXT DEFAULT 'queued',
    created_at   TEXT DEFAULT (datetime('now')),
    processed_at TEXT
);

CREATE TABLE IF NOT EXISTS carousel_runs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER REFERENCES pipeline_runs(id),
    article_url    TEXT,
    caption        TEXT,
    status         TEXT DEFAULT 'queued',
    tg_msg_id      INTEGER,
    ig_media_id    TEXT,
    ig_permalink   TEXT,
    created_at     TEXT DEFAULT (datetime('now')),
    posted_at      TEXT,
    files_cleaned_at TEXT
);

CREATE TABLE IF NOT EXISTS carousel_slides (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    carousel_id    INTEGER REFERENCES carousel_runs(id),
    position       INTEGER,
    headline       TEXT,
    image_path     TEXT,
    image_url      TEXT
);

CREATE TABLE IF NOT EXISTS reels (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER REFERENCES pipeline_runs(id),
    kind           TEXT DEFAULT 'narrated',
    caption        TEXT,
    mp4            BLOB,
    status         TEXT DEFAULT 'ready',
    ig_media_id    TEXT,
    ig_permalink   TEXT,
    notes          TEXT,
    created_at     TEXT DEFAULT (datetime('now')),
    posted_at      TEXT
);

CREATE TABLE IF NOT EXISTS bio_links (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT,
    url         TEXT,
    pinned      INTEGER DEFAULT 0,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS digs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    title          TEXT NOT NULL,
    question       TEXT,
    kerala_anchor  TEXT,
    hypothesis     TEXT,
    status         TEXT DEFAULT 'scoping',
    priority       INTEGER DEFAULT 2,
    watchlist_id   TEXT,
    owner_note     TEXT,
    next_action_at TEXT,
    created_at     TEXT DEFAULT (datetime('now')),
    updated_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS dig_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dig_id      INTEGER REFERENCES digs(id),
    kind        TEXT DEFAULT 'note',
    body        TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_desk ON pipeline_runs(desk);

CREATE TABLE IF NOT EXISTS belief_pieces (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER REFERENCES pipeline_runs(id),
    belief        TEXT NOT NULL,
    shape         TEXT,
    currency      TEXT,
    case_anchor   TEXT,
    counter_case  TEXT,
    so_what       TEXT,
    spine         TEXT,
    label         TEXT,
    created_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS belief_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    belief      TEXT NOT NULL,
    source      TEXT,
    theme       TEXT,
    lane        TEXT,
    note        TEXT,
    status      TEXT NOT NULL DEFAULT 'queued',
    run_id      INTEGER,
    result      TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS page_reads (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    slug          TEXT NOT NULL,
    run_id        INTEGER,
    is_bot        INTEGER DEFAULT 0,
    visitor_hash  TEXT,
    referrer_host TEXT,
    read_at       TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_page_reads_at ON page_reads (read_at);
CREATE INDEX IF NOT EXISTS idx_page_reads_slug ON page_reads (slug);

CREATE TABLE IF NOT EXISTS ig_media (
    media_id      TEXT PRIMARY KEY,
    media_type    TEXT,
    product_type  TEXT,
    permalink     TEXT,
    caption       TEXT,
    run_id        INTEGER,
    posted_at     TEXT,
    seen_at       TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ig_media_metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    media_id    TEXT NOT NULL,
    reach       INTEGER,
    views       INTEGER,
    likes       INTEGER,
    comments    INTEGER,
    saved       INTEGER,
    shares      INTEGER,
    captured_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_ig_metrics_media ON ig_media_metrics (media_id, captured_at);

CREATE TABLE IF NOT EXISTS audience_daily (
    day                TEXT PRIMARY KEY,
    followers          INTEGER,
    reach_day          INTEGER,
    accounts_engaged   INTEGER,
    total_interactions INTEGER,
    tg_subscribers     INTEGER,
    updated_at         TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS yt_video_metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    TEXT NOT NULL,
    views       INTEGER,
    likes       INTEGER,
    comments    INTEGER,
    captured_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_yt_metrics_video ON yt_video_metrics (video_id, captured_at);

CREATE TABLE IF NOT EXISTS model_health_checks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    model       TEXT NOT NULL,
    ok          INTEGER NOT NULL,
    latency_s   REAL,
    error       TEXT,
    checked_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_model_health_model ON model_health_checks (model, checked_at);

CREATE TABLE IF NOT EXISTS digger_candidates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_key  TEXT NOT NULL,
    title       TEXT NOT NULL,
    finding     TEXT,
    source_url  TEXT NOT NULL,
    excerpt     TEXT,
    model_a     TEXT,
    model_b     TEXT,
    answer_a    TEXT,
    answer_b    TEXT,
    agreement   TEXT DEFAULT 'single',
    status      TEXT DEFAULT 'new',
    -- Drifted: Postgres got this column and an ALTER in 2026-09-14, SQLite got
    -- neither, so record_digger_candidate() raised OperationalError on every
    -- scratch database and run_digger_cases has been aborting mid-suite ever
    -- since — after 229 PASS lines, with the summary never printed. A suite
    -- that dies quietly on its second-to-last case reads exactly like a suite
    -- that passed.
    doc_sha256  TEXT,
    fetched_at  TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_digger_candidates_status ON digger_candidates (status, created_at);
CREATE INDEX IF NOT EXISTS idx_digger_candidates_target ON digger_candidates (target_key, created_at);

-- Every document the digger has read, by content hash.
--
-- Until 2026-09-13 a published Thelivu figure was backed by a URL and a short
-- quote; the document itself was read and dropped. That is the wrong exposure
-- for an outlet whose whole claim is that it runs on facts — government PDFs
-- move and vanish, and sansad.in silently reshaped every question URL under us
-- in the same week (see engine/digger/routing.py).
--
-- The bytes are NOT here. They go to the laptop, content-addressed: a 15MB
-- audit report per row would turn a Railway Postgres into a file server, and
-- the cheapest disk we own has 383GB free. This table is the index — what we
-- read, when, from where, whether it took OCR, and whether the bytes have been
-- collected yet (pulled_at IS NULL means still on the digger's spool).
CREATE TABLE IF NOT EXISTS archived_docs (
    sha256       TEXT PRIMARY KEY,
    url          TEXT NOT NULL,
    final_url    TEXT,
    content_type TEXT,
    byte_size    INTEGER,
    fetched_at   TEXT,
    ocr_used     INTEGER DEFAULT 0,
    wayback_url  TEXT,
    pulled_at    TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_archived_docs_pending ON archived_docs (pulled_at, created_at);

-- The full text of every document we have read, kept so it can be READ AGAIN.
--
-- Anil, 2026-09-14, on why our findings look like a normal agency's: "the what
-- we find is on par with a normal news agency." The measurement that explained
-- it: Kerala's 2024 audit report is 258 pages and 561,598 characters, and the
-- digger read 40,000 of them — 7.1%%. What it kept afterwards was a 125-char
-- excerpt.
--
-- So every finding came from the executive summary of a report whose findings
-- the auditor had already announced, and nothing could ever be compared with
-- anything else, because nothing was retained. A better model reading the first
-- 7%% of one document still produces a one-document finding.
--
-- THE TEXT LIVES HERE AND THE BYTES LIVE ON THE LAPTOP. Text is small (a
-- 258-page report is ~0.5MB) and has to be queryable from anywhere; the PDF is
-- 2MB and only has to be producible on demand. archived_docs is the index of
-- the bytes; this is the index of the words.
--
-- Deliberately NOT filled by the digger. That box is 945MB and stalls parsing a
-- 258-page PDF (measured 2026-09-14) — full reads happen on the laptop or the
-- worker, which is also where an attended pass would run.
CREATE TABLE IF NOT EXISTS documents (
    sha256      TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    title       TEXT,
    source_key  TEXT,          -- which target/office it came from
    published   TEXT,          -- the year or date on the document, when known
    pages       INTEGER,
    chars       INTEGER,
    text        TEXT NOT NULL,
    read_at     TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_documents_source ON documents (source_key, published);

-- Findings extracted from the corpus, one row per claim.
--
-- The corpus (126.7M characters across 29 states and 10 years) had no consumer
-- until this. A pile of text nobody queries is not an asset.
--
-- WHY `cause` IS A COLUMN AND NOT A DETAIL. The first scan of the corpus
-- returned, in its top eight results, three flood-damage figures — Karnataka
-- floods, Karnataka drought, Bihar floods — presented exactly like failures.
-- They are enormous numbers in audit reports next to the word "loss", and no
-- amount of pattern-matching separates them from the Punjab finding beside
-- them, where 33,973 crore was advanced and 1,422 crore recovered.
--
-- "The state failed" and "it rained" are different stories, and confusing them
-- once would cost more than every finding here is worth. So the extractor must
-- commit to one, and a row that cannot say which is held for a person.
CREATE TABLE IF NOT EXISTS findings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_sha256  TEXT NOT NULL,          -- the document in `documents`
    source_key  TEXT,                   -- which office/state
    published   TEXT,                   -- the document's year
    claim       TEXT NOT NULL,          -- what was found, in our words
    excerpt     TEXT,                   -- VERBATIM from the document, or empty
    amount_cr   REAL,                -- rupees crore, when one is stated
    category    TEXT,                   -- recovery|idle|non-compliance|delay|...
    -- 'state' = an act or omission of government; 'external' = flood, drought,
    -- pandemic; 'unclear' = held for a person rather than guessed.
    cause       TEXT,
    status      TEXT DEFAULT 'new',     -- new | promoted | rejected
    model       TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_findings_doc ON findings (doc_sha256);
CREATE INDEX IF NOT EXISTS idx_findings_triage ON findings (status, cause, amount_cr);
CREATE INDEX IF NOT EXISTS idx_findings_where ON findings (source_key, published);

CREATE TABLE IF NOT EXISTS digger_runs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    target_key       TEXT,
    started_at       TEXT DEFAULT (datetime('now')),
    finished_at      TEXT,
    ok               INTEGER DEFAULT 0,
    docs_fetched     INTEGER DEFAULT 0,
    candidates_found INTEGER DEFAULT 0,
    model_calls      INTEGER DEFAULT 0,
    error            TEXT
);
CREATE INDEX IF NOT EXISTS idx_digger_runs_started ON digger_runs (started_at);

CREATE TABLE IF NOT EXISTS digger_targets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    key          TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    index_url    TEXT NOT NULL,
    link_pattern TEXT,
    brief        TEXT NOT NULL,
    status       TEXT DEFAULT 'proposed',
    proposed_by  TEXT DEFAULT 'scout',
    robots_ok    INTEGER,
    fetch_ok     INTEGER,
    doc_links    INTEGER,
    sample_url   TEXT,
    doc_format   TEXT,
    validation_error TEXT,
    validated_at TEXT,
    decided_by   TEXT,
    decided_at   TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_digger_targets_status ON digger_targets (status);

CREATE TABLE IF NOT EXISTS rti_requests (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    authority     TEXT NOT NULL,
    subject       TEXT NOT NULL,
    body          TEXT NOT NULL,
    gap_claim     TEXT,
    status        TEXT DEFAULT 'drafted',
    filed_on      TEXT,
    reply_by      TEXT,
    replied_on    TEXT,
    exemption_cited TEXT,
    outcome_note  TEXT,
    lead_flagged  INTEGER DEFAULT 0,
    created_at    TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_rti_status ON rti_requests (status, reply_by);

CREATE TABLE IF NOT EXISTS longform_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER,
    title       TEXT,
    reason      TEXT,
    reel_seconds REAL,
    status      TEXT DEFAULT 'queued',
    script_path TEXT,
    script_text TEXT,
    video_path  TEXT,
    youtube_video_id TEXT,
    queued_at   TEXT DEFAULT (datetime('now')),
    decided_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_longform_queue_status ON longform_queue (status, queued_at);

CREATE TABLE IF NOT EXISTS source_checks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_key  TEXT NOT NULL,
    checked_at  TEXT DEFAULT (datetime('now')),
    robots_ok   INTEGER,
    fetch_ok    INTEGER,
    doc_links   INTEGER,
    verdict     TEXT,
    detail      TEXT
);
CREATE INDEX IF NOT EXISTS idx_source_checks_key ON source_checks (target_key, checked_at);

CREATE TABLE IF NOT EXISTS syntheses (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,
    jurisdiction TEXT,
    entities     TEXT,
    years        TEXT,
    category     TEXT,
    claim        TEXT NOT NULL,
    evidence     TEXT NOT NULL,
    amount_cr    REAL,
    peer_count   INTEGER,
    status       TEXT DEFAULT 'new',
    fingerprint  TEXT UNIQUE,
    created_at   TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_syntheses_triage ON syntheses (status, kind);

CREATE TABLE IF NOT EXISTS corrections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES pipeline_runs(id),
    headline     TEXT,
    note         TEXT NOT NULL,
    draft_before TEXT,
    draft_after  TEXT,
    corrected_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_corrections_run ON corrections (run_id);
"""


# Dial retries for the Postgres connection (see _conn). Small and bounded: this
# runs inside the 2-minute tick, so it must fail fast enough to not stack ticks.
_CONNECT_TRIES = 3
_CONNECT_BACKOFF = 1.5


def _conn():
    if DATABASE_URL:
        import psycopg2
        import psycopg2.extras
        # Keepalives are NOT optional here. Indian ISPs silently drop idle NAT
        # entries (HANDOFF §5), and Railway's public PG proxy is reached over the
        # open internet from Anil's laptop. Without these, a dropped connection
        # leaves psycopg2 blocked in recv() with no timeout — forever. That wedged
        # an attended cycle mid-ingest on 2026-07-22 with zero log output.
        # With them a dead socket surfaces as OperationalError in ~60s.
        # Timing out is better than hanging, but not good enough on its own: with a
        # flaky link a bare timeout just moves the failure one level up, and a
        # single dropped dial mid-ingest kills a whole source for the cycle
        # ("Ingest failed for The Hindu — Kerala: timeout expired", 2026-07-22).
        # Retry the dial a few times before giving up — the link recovers in
        # seconds, and every caller here is safe to retry (we've not sent a
        # statement yet, so there is nothing to double-apply).
        import time as _time
        last = None
        for attempt in range(_CONNECT_TRIES):
            try:
                return psycopg2.connect(
                    DATABASE_URL,
                    connect_timeout=10,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=3,
                )
            except psycopg2.OperationalError as e:
                last = e
                if attempt < _CONNECT_TRIES - 1:
                    _time.sleep(_CONNECT_BACKOFF * (2 ** attempt))
        raise last
    else:
        import sqlite3
        import pathlib
        from shared.config import DB_PATH
        pathlib.Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH)
        c.row_factory = sqlite3.Row
        return c


def _is_postgres():
    return bool(DATABASE_URL)


def _fetchone(cur):
    row = cur.fetchone()
    if row is None:
        return None
    if _is_postgres():
        cols = [desc[0] for desc in cur.description]
        return dict(zip(cols, row))
    return dict(row)


def _fetchall(cur):
    rows = cur.fetchall()
    if _is_postgres():
        cols = [desc[0] for desc in cur.description]
        return [dict(zip(cols, r)) for r in rows]
    return [dict(r) for r in rows]


def _strip_sql_comments(sql):
    """Drop `-- …` line comments so the naive split on ';' can't cut a statement.

    Only line comments, and only outside single quotes — the schema has no
    string literals containing `--`, but stripping inside one would corrupt a
    default value rather than a comment, and that is a worse failure than the
    one being fixed.
    """
    out = []
    for line in sql.splitlines():
        in_str, cut = False, None
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "'":
                in_str = not in_str
            elif not in_str and ch == "-" and line[i + 1:i + 2] == "-":
                cut = i
                break
            i += 1
        out.append(line if cut is None else line[:cut])
    return "\n".join(out)


def init_db():
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            # Comments are stripped BEFORE the split, because the split is on ";"
            # and a semicolon inside a `-- comment` cuts the statement it belongs
            # to in half. Both halves then fail silently in the rollback below,
            # and the table simply never exists — which is exactly how
            # `ig_media` and `audience_daily` failed to be created on
            # 2026-08-08 while their neighbours were fine. A schema loader that
            # loses a table because of a punctuation mark in a comment should
            # not stay that way.
            for statement in _strip_sql_comments(_SCHEMA).strip().split(";"):
                s = statement.strip()
                if s:
                    try:
                        cur.execute(s)
                        conn.commit()
                    except Exception:
                        conn.rollback()
            # Migrations for existing tables
            for col, defn in [("legal_flag", "BOOLEAN DEFAULT FALSE"), ("legal_reason", "TEXT"), ("slug", "TEXT"),
                              # Which desk produced this run. Everything that predates
                              # the second desk is news, hence the default — and every
                              # news-desk read filters on it explicitly rather than
                              # relying on that default. See docs/everyone-knows-desk.md §7.
                              ("desk", "TEXT NOT NULL DEFAULT 'news'")]:
                try:
                    cur.execute(f"ALTER TABLE pipeline_runs ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # `view_label` is the belief desks' shape-B marker. It lives on the
            # carousel_run, not only in the rendered file, because the fileserver
            # RE-RENDERS a slide from the DB on demand (and on ?fresh=1 after an
            # owner edits a headline) — a label that existed only in the first
            # render would quietly vanish from the image Meta actually fetches.
            for col, defn in [("files_cleaned_at", "TIMESTAMP"),
                              ("dark", "BOOLEAN DEFAULT FALSE"), ("stamp", "TEXT"),
                              ("view_label", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE carousel_runs ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # A topic's fate. `status` only ever said 'done' — published and
            # binned-in-five-seconds looked identical, and the reason lived only
            # in a Telegram card whose "Full report" link points at telegra.ph,
            # which is blocked on the owner's ISP. So the reason is stored HERE
            # and Telegraph is a mirror, not the system of record.
            for col, defn in [("outcome", "TEXT"), ("reason", "TEXT"),
                              ("report", "TEXT"), ("run_id", "INTEGER"),
                              ("decided_at", "TIMESTAMP")]:
                try:
                    cur.execute(f"ALTER TABLE pending_topics ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # Cache tokens were being thrown away, so the cost table under-reported
            # real spend (writes bill at 1.25x and counted as zero) and there was
            # no way to tell whether the caching we already implement works.
            for col, defn in [("cache_write_tokens", "INTEGER DEFAULT 0"),
                              ("cache_read_tokens", "INTEGER DEFAULT 0")]:
                try:
                    cur.execute(f"ALTER TABLE token_usage ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # The script and the rendered video (2026-09-11). longform_queue
            # predates the renderer, so rows existed that recorded a story owed
            # a long video with nowhere to put the video once it had one.
            # Which document this lead came out of (2026-09-14). Nullable:
            # every candidate recorded before the archive existed has no
            # hash, and backfilling one would mean re-fetching URLs that
            # may already be gone — the problem the archive exists for.
            # A DB-defined target may name a code READER instead of an
            # HTML link_pattern, for a source whose documents are not in
            # its markup (2026-09-14). See engine/digger/jsonapi.py.
            for col, defn in [("reader", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE digger_targets ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            for col, defn in [("doc_sha256", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE digger_candidates ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            for col, defn in [("script_path", "TEXT"), ("video_path", "TEXT"),
                              ("youtube_video_id", "TEXT"), ("script_text", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE longform_queue ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            for col, defn in [("notes", "TEXT"),
                              # YouTube Shorts cross-post (2026-08-16) — separate
                              # from ig_media_id/ig_permalink so each platform's
                              # post status/double-post guard is independent.
                              ("youtube_video_id", "TEXT"), ("youtube_permalink", "TEXT"),
                              # Separate from posted_at (the Instagram post time) —
                              # needed to rate-limit the YouTube backfill by day
                              # (2026-08-16), which posted_at can't do since it's
                              # already the IG timestamp, often days earlier.
                              ("youtube_posted_at", "TIMESTAMP"),
                              # Presentation-style bandit (2026-08-19) —
                              # engine/agents/style_learning.py. Which renderer
                              # drew this reel, so its later engagement can be
                              # scored back to that choice. Defaults 'static'
                              # (the only renderer that exists today) so every
                              # already-posted reel backfills as a valid,
                              # comparable data point rather than NULL.
                              ("presentation_style", "TEXT DEFAULT 'static'"),
                              # Permanent ~40KB still frame; outlives the MP4 blob so
                              # old stories keep a real image on the homepage.
                              ("poster", "BYTEA")]:
                try:
                    cur.execute(f"ALTER TABLE reels ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # The spine is the reel's narration and the label is the shape-B view
            # marker. Both used to live inside draft_text, which put the spine on
            # the reader's page — see engine/desks/ek/draft.py.
            for col, defn in [("spine", "TEXT"), ("label", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE belief_pieces ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # Delivery outcome per card (2026-09-08). record_event already made the
            # CONTENT survive a Telegram outage (see its docstring) — but whether the
            # card actually reached Anil was still recorded nowhere, so a silently
            # failing _tg_post looked exactly like a working one. Found when a topic
            # he submitted was declined, the decision was recorded at 18:31, and he
            # never saw it; the next card 17 min later never arrived either, and
            # nothing in the system could say whether either had been sent.
            # NULL message id + NULL error = not yet attempted (or pre-migration).
            for col, defn in [("tg_message_id", "BIGINT"), ("tg_error", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE engine_events ADD COLUMN {col} {defn}")
                    conn.commit()
                except Exception:
                    conn.rollback()  # column already exists
            # Indexes over migrated columns must come AFTER the ALTERs. The copy in
            # _SCHEMA only fires for a fresh database, where CREATE TABLE already
            # carries the column; on an existing one it runs before `desk` exists,
            # fails, and is swallowed by the per-statement rollback — which is how
            # this index silently failed to appear the first time.
            for stmt in ["CREATE INDEX IF NOT EXISTS idx_pipeline_runs_desk ON pipeline_runs(desk)"]:
                try:
                    cur.execute(stmt)
                    conn.commit()
                except Exception:
                    conn.rollback()
        else:
            cur.executescript(_SCHEMA_SQLITE)
            for col, defn in [("legal_flag", "INTEGER DEFAULT 0"), ("legal_reason", "TEXT"), ("slug", "TEXT"),
                              ("desk", "TEXT NOT NULL DEFAULT 'news'")]:
                try:
                    cur.execute(f"ALTER TABLE pipeline_runs ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("files_cleaned_at", "TEXT"),
                              ("dark", "INTEGER DEFAULT 0"), ("stamp", "TEXT"),
                              ("view_label", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE carousel_runs ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("notes", "TEXT"),
                              ("youtube_video_id", "TEXT"), ("youtube_permalink", "TEXT"),
                              ("youtube_posted_at", "TEXT"),
                              ("presentation_style", "TEXT DEFAULT 'static'"),
                              ("poster", "BLOB")]:
                try:
                    cur.execute(f"ALTER TABLE reels ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("spine", "TEXT"), ("label", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE belief_pieces ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("tg_message_id", "INTEGER"), ("tg_error", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE engine_events ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            # See the Postgres branch: a topic's fate, stored rather than left
            # to a Telegram card on a domain the owner's ISP blocks.
            for col, defn in [("outcome", "TEXT"), ("reason", "TEXT"),
                              ("report", "TEXT"), ("run_id", "INTEGER"),
                              ("decided_at", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE pending_topics ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("cache_write_tokens", "INTEGER DEFAULT 0"),
                              ("cache_read_tokens", "INTEGER DEFAULT 0")]:
                try:
                    cur.execute(f"ALTER TABLE token_usage ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            for col, defn in [("script_path", "TEXT"), ("video_path", "TEXT"),
                              ("youtube_video_id", "TEXT"), ("script_text", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE longform_queue ADD COLUMN {col} {defn}")
                except Exception:
                    pass
            # The Postgres branch has carried this since 2026-09-14; the SQLite
            # branch never did.
            for col, defn in [("doc_sha256", "TEXT")]:
                try:
                    cur.execute(f"ALTER TABLE digger_candidates ADD COLUMN {col} {defn}")
                except Exception:
                    pass
        conn.commit()
    finally:
        conn.close()


def is_seen(video_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM seen_items WHERE video_id = %s" if _is_postgres()
                    else "SELECT 1 FROM seen_items WHERE video_id = ?", (video_id,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def mark_seen(video_id, source):
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "INSERT INTO seen_items (video_id, source) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (video_id, source),
            )
        else:
            cur.execute(
                "INSERT OR IGNORE INTO seen_items (video_id, source) VALUES (?, ?)",
                (video_id, source),
            )
        conn.commit()
    finally:
        conn.close()


def save_run(video_id, source, throughline, trust_gate,
             draft_text=None, review_text=None, verification_report=None, status="investigating",
             desk="news"):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""INSERT INTO pipeline_runs
               (video_id, source, throughline, trust_gate,
                draft_text, review_text, verification_report, status, desk)
               VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})""",
            (video_id, source, throughline, trust_gate,
             draft_text, review_text, verification_report, status, desk),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            run_id = cur.fetchone()[0]
        else:
            run_id = cur.lastrowid
        conn.commit()
        return run_id
    finally:
        conn.close()


def update_run(run_id, **kwargs):
    kwargs["updated_at"] = datetime.now(timezone.utc).isoformat()
    ph = "%s" if _is_postgres() else "?"
    sets = ", ".join(f"{k} = {ph}" for k in kwargs)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"UPDATE pipeline_runs SET {sets} WHERE id = {ph}",
            (*kwargs.values(), run_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_run(run_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT * FROM pipeline_runs WHERE id = " + ph, (run_id,))
        return _fetchone(cur)
    finally:
        conn.close()


def get_belief(run_id):
    """The belief_pieces row for a run, or None when the run is not a belief
    piece. Kept here rather than in the desk package because the reel builder
    and the command centre both need it and neither should import the desk."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT * FROM belief_pieces WHERE run_id = " + ph +
                    " ORDER BY id DESC LIMIT 1", (run_id,))
        return _fetchone(cur)
    except Exception:
        # A database that predates the belief desks has no such table. That is a
        # news-only install, not an error — the caller wants "not a belief piece".
        return None
    finally:
        conn.close()


def save_belief_parts(run_id, **fields):
    """Update belief_pieces columns for a run. Used by the writer step (spine,
    label) and the backfill; column names are internal, never request text."""
    fields = {k: v for k, v in fields.items() if k in
              ("belief", "shape", "currency", "case_anchor", "counter_case",
               "so_what", "spine", "label")}
    if not fields:
        return
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        sets = ", ".join(f"{k} = {ph}" for k in fields)
        cur.execute(f"UPDATE belief_pieces SET {sets} WHERE run_id = {ph}",
                    tuple(fields.values()) + (run_id,))
        conn.commit()
    finally:
        conn.close()


def add_belief_candidate(belief, *, source="owner", theme="", lane="", note="",
                         status=None):
    """Queue a belief for the desks. Owner submissions are 'queued' (they are the
    approval); scout proposals are 'proposed' and wait for one.

    Returns the new row id, or None when this belief has already been taken —
    deduped against both the queue and the runs that exist, because the cheapest
    place to notice a repeat is before the gate call."""
    if not (belief or "").strip():
        return None
    belief = belief.strip()
    if status is None:
        status = "queued" if source == "owner" else "proposed"
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        key = belief.lower()[:200]
        cur.execute(f"SELECT id FROM belief_queue WHERE LOWER(belief) LIKE {ph} "
                    f"AND status NOT IN ('dropped')", (key + "%",))
        if _fetchone(cur):
            return None
        cur.execute(f"SELECT id FROM pipeline_runs WHERE desk IN ('ek','gk') "
                    f"AND LOWER(throughline) LIKE {ph}", (key + "%",))
        if _fetchone(cur):
            return None
        cur.execute(
            f"INSERT INTO belief_queue (belief, source, theme, lane, note, status) "
            f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph})"
            + (" RETURNING id" if _is_postgres() else ""),
            (belief, source, theme, lane, note, status))
        new_id = _fetchone(cur)["id"] if _is_postgres() else cur.lastrowid
        conn.commit()
        return new_id
    finally:
        conn.close()


def list_belief_queue(status=None, limit=50):
    """Queue rows, newest first. `status` is matched exactly when given."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if status:
            cur.execute(f"SELECT * FROM belief_queue WHERE status = {ph} "
                        f"ORDER BY id DESC LIMIT {ph}", (status, limit))
        else:
            cur.execute(f"SELECT * FROM belief_queue ORDER BY id DESC LIMIT {ph}",
                        (limit,))
        return _fetchall(cur)
    finally:
        conn.close()


def pop_next_belief():
    """Claim the oldest approved belief, marking it 'running'. Same
    SKIP LOCKED shape as pop_next_topic so two ticks can't take the same row."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if _is_postgres():
            cur.execute("SELECT * FROM belief_queue WHERE status = 'queued' "
                        "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED")
        else:
            cur.execute("SELECT * FROM belief_queue WHERE status = 'queued' "
                        "ORDER BY id LIMIT 1")
        row = _fetchone(cur)
        if not row:
            return None
        cur.execute(f"UPDATE belief_queue SET status = 'running' WHERE id = {ph}",
                    (row["id"],))
        conn.commit()
        return row
    finally:
        conn.close()


def set_belief_status(qid, status, *, run_id=None, result=None):
    """Move a queue row on. `result` is a short human-readable outcome — the
    gate's verdict or the reason it stopped — so the command centre can say what
    happened without re-reading the run."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(f"UPDATE belief_queue SET status = {ph}, run_id = COALESCE({ph}, run_id), "
                    f"result = COALESCE({ph}, result), updated_at = {now} WHERE id = {ph}",
                    (status, run_id, result, qid))
        conn.commit()
    finally:
        conn.close()


def taken_beliefs(limit=200):
    """Every belief this desk has already worked, for the scout to dedupe
    against — the queue and the runs together."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT belief FROM belief_queue WHERE status != 'dropped' "
                    "ORDER BY id DESC LIMIT %d" % int(limit))
        out = [r["belief"] for r in _fetchall(cur)]
        cur.execute("SELECT throughline FROM pipeline_runs WHERE desk IN ('ek','gk') "
                    "ORDER BY id DESC LIMIT %d" % int(limit))
        out += [r["throughline"] for r in _fetchall(cur) if r.get("throughline")]
        return out
    finally:
        conn.close()


def get_held_runs(older_than_days=3, limit=None, desk="news"):
    """Held stories untouched for older_than_days, oldest first.

    Covers BOTH 'held' (owner/dashboard) and 'hold' (the verifier's gate
    verdict, gate.lower()) — the old status='held' filter matched zero rows in
    prod, so the daily auto-recheck was a silent no-op (audit 2026-07-26).
    Filters on updated_at, not created_at: a story rechecked and held again
    yesterday was 'created weeks ago' and would have re-rechecked every single
    day forever. `limit` lets the auto-recheck cap its daily spend instead of
    queueing the whole backlog in one wave."""
    conn = _conn()
    try:
        cur = conn.cursor()
        lim = f" LIMIT {int(limit)}" if limit else ""
        if _is_postgres():
            cur.execute(
                "SELECT * FROM pipeline_runs WHERE status IN ('held', 'hold') "
                "AND desk = %s "
                "AND updated_at < NOW() - INTERVAL '%s days' "
                "ORDER BY updated_at" + lim,
                (desk, older_than_days),
            )
        else:
            cur.execute(
                "SELECT * FROM pipeline_runs WHERE status IN ('held', 'hold') "
                "AND desk = ? "
                "AND updated_at < datetime('now', ?) "
                "ORDER BY updated_at" + lim,
                (desk, f"-{older_than_days} days"),
            )
        return _fetchall(cur)
    finally:
        conn.close()


def get_recent_leads_by_source(source, days=14, limit=25):
    """Recent throughlines from one lead source (e.g. 'beat-monitor'), newest
    first. Used to hand a monitor its own recent output so it can recognise a
    re-worded repeat of a finding it already surfaced, not just an exact-string
    match (audit 2026-08-15: beat-monitor's CAG beat re-surfaced the same
    findings under fresh phrasing daily, defeating the sha1(throughline) dedup)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if _is_postgres():
            cur.execute(
                f"""SELECT throughline, created_at::date as date FROM pipeline_runs
                    WHERE source = {ph} AND created_at > NOW() - INTERVAL '{int(days)} days'
                    ORDER BY created_at DESC LIMIT {ph}""",
                (source, limit),
            )
        else:
            cur.execute(
                f"""SELECT throughline, created_at FROM pipeline_runs
                    WHERE source = {ph} AND created_at > datetime('now', '-{int(days)} days')
                    ORDER BY created_at DESC LIMIT {ph}""",
                (source, limit),
            )
        return _fetchall(cur)
    finally:
        conn.close()


def get_recheckable_runs(limit=30, desk="news"):
    """Held stories the owner can ask to re-develop — both human-held ('held') and
    verifier-held ('hold'), newest first."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, throughline, trust_gate, status, created_at "
            "FROM pipeline_runs WHERE status IN ('held', 'hold') AND desk = "
            + ("%s" if _is_postgres() else "?") + " "
            "ORDER BY id DESC LIMIT " + ("%s" if _is_postgres() else "?"),
            (desk, limit),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def get_runs_by_status(status, limit=20, desk="news"):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"SELECT * FROM pipeline_runs WHERE status = {ph} AND desk = {ph} "
            f"ORDER BY id LIMIT {ph}",
            (status, desk, limit),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def queue_topic(topic, source="owner"):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO pending_topics (topic, source) VALUES ({ph}, {ph})",
            (topic, source),
        )
        conn.commit()
    finally:
        conn.close()


def pop_next_topic():
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "SELECT * FROM pending_topics WHERE status = 'queued' ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
            )
        else:
            cur.execute(
                "SELECT * FROM pending_topics WHERE status = 'queued' ORDER BY id LIMIT 1"
            )
        row = _fetchone(cur)
        if not row:
            return None
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"UPDATE pending_topics SET status = 'running' WHERE id = {ph}", (row["id"],)
        )
        conn.commit()
        return row
    finally:
        conn.close()


# The fates a submitted topic can meet. `investigating` is the only one that
# means the topic became a story; every other value is a form of "no", and the
# whole point of this table is that they stop looking alike.
TOPIC_OUTCOMES = {
    "investigating",   # PROCEED + past the gate → a run exists (see run_id)
    "declined",        # topic-intake said DECLINE
    "parked",          # topic-intake said PARK
    "no_brief",        # said PROCEED but returned no STORY_BRIEF
    "gate_dropped",    # the absolute-floor newsworthiness gate dropped it
    "intake_failed",   # intake returned nothing usable (StructuredOutputError)
    "abandoned",       # repeated provider/spine failures; capped and dropped
}


def finish_topic(topic_id, outcome, reason="", report="", run_id=None):
    """Close a topic AND record what happened to it.

    `outcome` is required on purpose. Every terminal path used to call
    finish_topic(topic_id) and put its reasoning in a Telegram card, so
    pending_topics ended up 46 rows all reading 'done' — a published topic and
    one binned in five seconds were indistinguishable, and the reasoning was
    unrecoverable once the card scrolled away (worse: its Telegraph link is on
    a domain the owner's ISP blocks). Giving this parameter a default would let
    that failure back in the moment someone adds a seventh exit.

    `reason` is the short human-readable why; `report` is the model's full
    output, stored so the Command Center can render it without Telegraph.
    """
    if outcome not in TOPIC_OUTCOMES:
        raise ValueError(
            f"unknown topic outcome {outcome!r}; expected one of {sorted(TOPIC_OUTCOMES)}"
        )
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(
            f"UPDATE pending_topics SET status = 'done', outcome = {ph}, reason = {ph}, "
            f"report = {ph}, run_id = {ph}, decided_at = {now} WHERE id = {ph}",
            (outcome, (reason or "")[:2000], report or "", run_id, topic_id),
        )
        conn.commit()
    finally:
        conn.close()


def record_event(kind, title, body="", report="", run_id=None, level="info"):
    """Persist one engine notification so the dashboard has it too.

    The engine used to speak only to Telegram: 19 `_notify_card` call sites —
    dropped leads, halted runs, steward recommendations, gate decisions — had no
    row anywhere, so a card that scrolled away (or a Telegraph link on a domain
    the owner's ISP blocks) took the information with it. Owner's rule, 2026-08-05:
    nothing may be visible only in Telegram.

    Written BEFORE the Telegram post on purpose — if Telegram is down or the token
    is wrong, the record still exists. That was the other half of the bug: an
    outage didn't just delay the notice, it erased it.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        sql = (f"INSERT INTO engine_events (kind, level, title, body, report, run_id) "
               f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph})")
        args = (kind or "note", level or "info", (title or "")[:400],
                (body or "")[:8000], report or "", run_id)
        # Returns the new row id so the caller can stamp the delivery outcome on it
        # once Telegram has answered — see mark_event_delivery().
        if _is_postgres():
            cur.execute(sql + " RETURNING id", args)
            new_id = cur.fetchone()[0]
        else:
            cur.execute(sql, args)
            new_id = cur.lastrowid
        conn.commit()
        return new_id
    finally:
        conn.close()


def mark_event_delivery(event_id, message_id=None, error=None):
    """Stamp whether the Telegram card for `event_id` actually landed.

    Deliberately best-effort and swallowing: this is telemetry about a
    notification, and it must never be the thing that breaks the notification
    path (or the engine tick above it). A row that never gets stamped reads as
    'unknown', which is exactly what it is.
    """
    if not event_id:
        return
    try:
        conn = _conn()
        try:
            cur = conn.cursor()
            ph = "%s" if _is_postgres() else "?"
            cur.execute(
                f"UPDATE engine_events SET tg_message_id = {ph}, tg_error = {ph} "
                f"WHERE id = {ph}",
                (message_id, (error or "")[:500] or None, event_id))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        log.warning("could not stamp delivery for event %s", event_id, exc_info=True)


# Stamped on an event that was deliberately kept for the daily summary, so it is
# not mistaken for a card that failed to arrive.
SUMMARY_MARK = "daily-summary"


def undelivered_events(hours=24, limit=50):
    """Cards recorded but never confirmed delivered — the query that would have
    answered 'did he get it?' in one line."""
    conn = _conn()
    try:
        cur = conn.cursor()
        interval = ("now() - interval '%d hours'" % int(hours)) if _is_postgres() \
            else ("datetime('now', '-%d hours')" % int(hours))
        cur.execute(
            "SELECT id, created_at, title, tg_error FROM engine_events "
            f"WHERE created_at > {interval} AND tg_message_id IS NULL "
            f"AND COALESCE(tg_error, '') <> '{SUMMARY_MARK}' "
            "ORDER BY id DESC LIMIT %d" % int(limit))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    finally:
        conn.close()


def get_engine_events(limit=200, kind=None, level=None):
    """Recent engine notifications, newest first — the dashboard's feed."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        where, args = [], []
        if kind:
            where.append(f"kind = {ph}"); args.append(kind)
        if level:
            where.append(f"level = {ph}"); args.append(level)
        sql = ("SELECT id, kind, level, title, body, report, run_id, created_at "
               "FROM engine_events")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY id DESC LIMIT {ph}"
        args.append(limit)
        cur.execute(sql, tuple(args))
        return _fetchall(cur)
    finally:
        conn.close()


def get_topic_outcomes(limit=100):
    """Recent submitted topics with their fate, for the Command Center. Rows
    from before outcomes were recorded carry outcome NULL — shown as unknown
    rather than guessed at."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, topic, source, status, outcome, reason, report, run_id, "
            f"submitted_at, decided_at FROM pending_topics ORDER BY id DESC LIMIT {ph}",
            (limit,),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def requeue_topic(topic_id):
    """Put an owner topic back in the queue (e.g. a provider outage paused it) so a
    later cycle retries it instead of dropping it."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"UPDATE pending_topics SET status = 'queued' WHERE id = {ph}", (topic_id,)
        )
        conn.commit()
    finally:
        conn.close()


# ── Lead queue ────────────────────────────────────────────────────────────────
# Captured leads persist here so the cheap "find leads" stage survives a provider
# outage; the expensive spine drains the queue when credit is available.

def enqueue_lead(lead):
    """Insert a captured lead if its video_id isn't already queued. Returns True
    if newly enqueued. Dedup is by video_id (ON CONFLICT DO NOTHING)."""
    vid = lead.get("video_id")
    if not vid:
        return False
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        conflict = "ON CONFLICT (video_id) DO NOTHING" if _is_postgres() else "OR IGNORE"
        if _is_postgres():
            sql = (f"INSERT INTO lead_queue (video_id, source, source_id, video_url, "
                   f"title, throughline, claims) VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph}) {conflict}")
        else:
            sql = (f"INSERT OR IGNORE INTO lead_queue (video_id, source, source_id, video_url, "
                   f"title, throughline, claims) VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph})")
        cur.execute(sql, (
            vid, lead.get("source"), lead.get("source_id"), lead.get("video_url"),
            lead.get("title"), lead.get("throughline"),
            json.dumps(lead.get("claims") or []),
        ))
        newly = cur.rowcount > 0
        conn.commit()
        return newly
    finally:
        conn.close()


def get_queued_leads(limit=40, max_age_days=7):
    """Return queued leads newer than max_age_days, freshest first, as lead dicts
    the daily cycle can feed straight into news-monitor / the spine."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "SELECT * FROM lead_queue WHERE status = 'queued' "
                "AND created_at > NOW() - INTERVAL '%s days' "
                "ORDER BY created_at DESC LIMIT %s",
                (max_age_days, limit),
            )
        else:
            cur.execute(
                "SELECT * FROM lead_queue WHERE status = 'queued' "
                "AND created_at > datetime('now', ?) ORDER BY created_at DESC LIMIT ?",
                (f"-{max_age_days} days", limit),
            )
        leads = []
        for row in _fetchall(cur):
            try:
                row["claims"] = json.loads(row.get("claims") or "[]")
            except Exception:
                row["claims"] = []
            row["queue_id"] = row["id"]
            leads.append(row)
        return leads
    finally:
        conn.close()


def mark_lead_processed(queue_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        ts = datetime.now(timezone.utc).isoformat()
        cur.execute(
            f"UPDATE lead_queue SET status = 'processed', processed_at = {ph} WHERE id = {ph}",
            (ts, queue_id),
        )
        conn.commit()
    finally:
        conn.close()


def requeue_lead(queue_id):
    """Put a lead back in the queue (e.g. a provider went down mid-spine) so it is
    retried from scratch on a later cycle instead of being lost."""
    if not queue_id:
        return
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"UPDATE lead_queue SET status = 'queued', processed_at = NULL WHERE id = {ph}",
            (queue_id,),
        )
        conn.commit()
    finally:
        conn.close()


def expire_old_leads(max_age_days=7):
    """Drop queued leads older than the window so the backlog can't fill with
    stale news. Returns the number expired."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "UPDATE lead_queue SET status = 'dropped' WHERE status = 'queued' "
                "AND created_at < NOW() - INTERVAL '%s days'", (max_age_days,),
            )
        else:
            cur.execute(
                "UPDATE lead_queue SET status = 'dropped' WHERE status = 'queued' "
                "AND created_at < datetime('now', ?)", (f"-{max_age_days} days",),
            )
        n = cur.rowcount
        conn.commit()
        return n
    finally:
        conn.close()


# ── Reach: Instagram snapshots + article reads ────────────────────────────────
# See docs/reach-analytics.md. The Instagram API keeps two days of account reach
# and no follower history at all, so these tables ARE the record.

def upsert_ig_media(media_id, *, media_type=None, product_type=None,
                    permalink=None, caption=None, posted_at=None, run_id=None):
    """One row per post. Idempotent — a sweep runs every 6 hours over the same
    posts, and `seen_at` is deliberately not touched on update so it keeps
    meaning 'when we first saw this'."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "INSERT INTO ig_media (media_id, media_type, product_type, permalink, "
                "caption, run_id, posted_at) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (media_id) DO UPDATE SET permalink = EXCLUDED.permalink, "
                "caption = EXCLUDED.caption, "
                # COALESCE so a later sweep that cannot resolve the run does not
                # erase a link an earlier one worked out.
                "run_id = COALESCE(EXCLUDED.run_id, ig_media.run_id)",
                (media_id, media_type, product_type, permalink, caption, run_id, posted_at))
        else:
            cur.execute("SELECT run_id FROM ig_media WHERE media_id = ?", (media_id,))
            row = _fetchone(cur)
            if row:
                # _fetchone returns a dict keyed by column name in BOTH dialects,
                # never a tuple — row[0] is a KeyError, not the first column.
                cur.execute("UPDATE ig_media SET permalink=?, caption=?, run_id=? "
                            "WHERE media_id=?",
                            (permalink, caption, run_id or row["run_id"], media_id))
            else:
                cur.execute("INSERT INTO ig_media (media_id, media_type, product_type, "
                            "permalink, caption, run_id, posted_at) VALUES (?,?,?,?,?,?,?)",
                            (media_id, media_type, product_type, permalink, caption,
                             run_id, posted_at))
        conn.commit()
    finally:
        conn.close()


def add_ig_media_metrics(media_id, **vals):
    """Append one snapshot. Append-only on purpose: a post's numbers keep moving
    for days and the shape of that curve is the interesting part."""
    cols = ("reach", "views", "likes", "comments", "saved", "shares")
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO ig_media_metrics (media_id, {', '.join(cols)}) "
            f"VALUES ({', '.join([ph] * (len(cols) + 1))})",
            (media_id, *[vals.get(c) for c in cols]))
        conn.commit()
    finally:
        conn.close()


def add_yt_video_metrics(video_id, **vals):
    """Append one snapshot, same append-only reasoning as add_ig_media_metrics —
    videos.list gives current totals, not a curve, so if we don't write today's
    number down there is no way to see it moved."""
    cols = ("views", "likes", "comments")
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO yt_video_metrics (video_id, {', '.join(cols)}) "
            f"VALUES ({', '.join([ph] * (len(cols) + 1))})",
            (video_id, *[vals.get(c) for c in cols]))
        conn.commit()
    finally:
        conn.close()


def get_yt_posted_videos():
    """Every reel that made it to YouTube — video_id, run_id, permalink, the
    post's own posted_at — the join key for pulling fresh stats and for the
    command centre's YouTube reach view. No separate yt_media table (see
    schema comment): reels.youtube_video_id is already the one source of truth
    for which videos exist."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id AS reel_id, run_id, youtube_video_id AS video_id, "
            "youtube_permalink, youtube_posted_at FROM reels "
            "WHERE youtube_video_id IS NOT NULL ORDER BY youtube_posted_at DESC")
        return _fetchall(cur)
    finally:
        conn.close()


def get_yt_latest_metrics():
    """One row per video: the reel/run it's for, and its most recent snapshot.
    Mirrors reach.py's _LATEST_METRICS pattern for Instagram — DISTINCT ON in
    Postgres, portable correlated-subquery spelling for SQLite (the suites run
    on SQLite, production talks to Postgres; see ig equivalent for the same
    note)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT r.id AS reel_id, r.run_id, r.youtube_video_id AS video_id, "
            "r.youtube_permalink, r.youtube_posted_at, p.throughline, "
            "x.views, x.likes, x.comments, x.captured_at "
            "FROM reels r "
            "LEFT JOIN pipeline_runs p ON p.id = r.run_id "
            "LEFT JOIN yt_video_metrics x ON x.id = ("
            "  SELECT id FROM yt_video_metrics WHERE video_id = r.youtube_video_id "
            "  ORDER BY captured_at DESC, id DESC LIMIT 1) "
            "WHERE r.youtube_video_id IS NOT NULL "
            "ORDER BY r.youtube_posted_at DESC")
        return _fetchall(cur)
    finally:
        conn.close()


def add_model_health_check(model, ok, latency_s=None, error=None):
    """Append one health snapshot. Append-only, same reasoning as the ig/yt
    metrics tables — a single 'current status' overwrite would lose exactly
    the trend (a model getting slower over days) that matters here."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        ok_val = bool(ok) if _is_postgres() else int(bool(ok))
        cur.execute(
            f"INSERT INTO model_health_checks (model, ok, latency_s, error) "
            f"VALUES ({ph},{ph},{ph},{ph})",
            (model, ok_val, latency_s, (error or "")[:500] or None))
        conn.commit()
    finally:
        conn.close()


def get_model_health_latest(hours=24):
    """One row per model checked in the last `hours`: its most recent
    snapshot. What /health (or the CC) shows — current status, not the curve."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if _is_postgres():
            cur.execute(
                "SELECT DISTINCT ON (model) model, ok, latency_s, error, checked_at "
                "FROM model_health_checks WHERE checked_at > NOW() - INTERVAL '1 hour' * "
                + ph + " ORDER BY model, checked_at DESC", (hours,))
        else:
            cur.execute(
                "SELECT model, ok, latency_s, error, checked_at FROM model_health_checks m "
                "WHERE checked_at = (SELECT MAX(checked_at) FROM model_health_checks "
                "WHERE model = m.model) ORDER BY model")
        return _fetchall(cur)
    finally:
        conn.close()


def upsert_audience_day(day, **vals):
    """One row per UTC day. Upserted rather than appended — several sweeps a day
    are describing the same day, not different ones."""
    cols = ("followers", "reach_day", "accounts_engaged", "total_interactions",
            "tg_subscribers")
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                f"INSERT INTO audience_daily (day, {', '.join(cols)}, updated_at) "
                f"VALUES (%s,%s,%s,%s,%s,%s,NOW()) ON CONFLICT (day) DO UPDATE SET "
                + ", ".join(f"{c} = COALESCE(EXCLUDED.{c}, audience_daily.{c})"
                            for c in cols)
                + ", updated_at = NOW()",
                (day, *[vals.get(c) for c in cols]))
        else:
            cur.execute("INSERT OR REPLACE INTO audience_daily "
                        f"(day, {', '.join(cols)}) VALUES (?,?,?,?,?,?)",
                        (day, *[vals.get(c) for c in cols]))
        conn.commit()
    finally:
        conn.close()


def ig_run_id_for_media(media_id, permalink=None):
    """Trace a post back to the story it came from, via the ids we stored at
    post time. Returns None when it cannot be resolved — an older post from
    before we recorded the linkage, which is not an error."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        for table in ("reels", "carousel_runs"):
            try:
                cur.execute(f"SELECT run_id FROM {table} WHERE ig_media_id = {ph}",
                            (media_id,))
                row = _fetchone(cur)
                if row and row.get("run_id"):
                    return row["run_id"]
                if permalink:
                    cur.execute(f"SELECT run_id FROM {table} WHERE ig_permalink = {ph}",
                                (permalink,))
                    row = _fetchone(cur)
                    if row and row.get("run_id"):
                        return row["run_id"]
            except Exception:
                # carousel_runs may not carry these columns on an older schema;
                # an unresolved link is not worth failing a sweep over.
                continue
        return None
    finally:
        conn.close()


def kv_set(key, value):
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "INSERT INTO kv_store (key, value, updated_at) VALUES (%s, %s, NOW()) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()",
                (key, value),
            )
        else:
            cur.execute(
                "INSERT OR REPLACE INTO kv_store (key, value) VALUES (?, ?)", (key, value)
            )
        conn.commit()
    finally:
        conn.close()


def kv_get(key, default=None):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT value FROM kv_store WHERE key = {ph}", (key,))
        row = cur.fetchone()
        return row[0] if row else default
    finally:
        conn.close()


def get_queue_state(desk="news"):
    """Return pending topics + last pipeline run for /queue display."""
    conn = _conn()
    try:
        cur = conn.cursor()
        # Queued topics only — 'running' ones are either live (agent is on it right
        # now) or stale (crashed; startup cleanup resets them). Show both but tag
        # stale ones so the /queue display can warn appropriately.
        if _is_postgres():
            cur.execute(
                "SELECT id, topic, source, status, submitted_at, "
                "(status='running' AND submitted_at < NOW() - INTERVAL '1 hour') AS stale "
                "FROM pending_topics WHERE status IN ('queued', 'running') ORDER BY id"
            )
        else:
            cur.execute(
                "SELECT id, topic, source, status, submitted_at, "
                "(status='running' AND submitted_at < datetime('now', '-1 hour')) AS stale "
                "FROM pending_topics WHERE status IN ('queued', 'running') ORDER BY id"
            )
        topics = _fetchall(cur)
        # Last 5 pipeline runs
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, throughline, source, status, trust_gate, created_at "
            f"FROM pipeline_runs WHERE desk = {ph} ORDER BY id DESC LIMIT 5",
            (desk,),
        )
        recent_runs = _fetchall(cur)
        return {"topics": topics, "recent_runs": recent_runs}
    finally:
        conn.close()


def get_daily_costs(days=7):
    """Return per-day, per-model token usage for the last N days (for trend chart).

    Includes the cache counters. The 2026-08-05 change added
    `cache_write_tokens`/`cache_read_tokens` to `token_usage` and taught
    `cost_usd` to price them (writes at 1.25x, reads at 0.10x), then converted
    the governor, the steward's view and the cost report — **and missed this
    query.** The command centre's overview banner summed the two plain columns
    and reported $0.2967 for a day the governor priced at $0.5707, a 48%
    undercount of the same day from the same table. Since 2026-08-08 that number
    also decides whether the day is parked, so the disagreement stopped being
    cosmetic. Those figures must not disagree — see shared/costs.py.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "SELECT recorded_at::date AS day, model, "
                "SUM(input_tokens) AS in_tok, SUM(output_tokens) AS out_tok, "
                "SUM(COALESCE(cache_write_tokens,0)) AS cw_tok, "
                "SUM(COALESCE(cache_read_tokens,0)) AS cr_tok "
                "FROM token_usage WHERE recorded_at >= NOW() - INTERVAL %s "
                "GROUP BY recorded_at::date, model ORDER BY day",
                (f"{days} days",),
            )
        else:
            cur.execute(
                "SELECT date(recorded_at) AS day, model, "
                "SUM(input_tokens) AS in_tok, SUM(output_tokens) AS out_tok, "
                "SUM(COALESCE(cache_write_tokens,0)) AS cw_tok, "
                "SUM(COALESCE(cache_read_tokens,0)) AS cr_tok "
                "FROM token_usage WHERE recorded_at >= datetime('now', ?) "
                "GROUP BY date(recorded_at), model ORDER BY day",
                (f"-{days} days",),
            )
        return _fetchall(cur)
    finally:
        conn.close()


def deactivate_approved_source(source_id):
    """Mark a DB-approved source as inactive so it stops being ingested."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE approved_sources SET status='inactive' WHERE id={ph}", (source_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def record_usage(skill, model, input_tokens, output_tokens, run_id=None,
                 cache_write_tokens=0, cache_read_tokens=0):
    """Record one skill call's token usage.

    `input_tokens` is the UNCACHED REMAINDER, not the prompt size — the real
    prompt is input + cache_write + cache_read. Recording only the first (which
    this did until 2026-08-05) silently under-reports spend: cache writes bill at
    1.25x and were being counted as zero. Pass all three.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO token_usage (run_id, skill, model, input_tokens, "
            f"output_tokens, cache_write_tokens, cache_read_tokens) "
            f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph})",
            (run_id, skill, model, input_tokens, output_tokens,
             cache_write_tokens or 0, cache_read_tokens or 0),
        )
        conn.commit()
    finally:
        conn.close()


def get_pipeline_stats(desk="news"):
    """Lifetime pipeline statistics for /stats command, for ONE desk."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT status, COUNT(*) FROM pipeline_runs WHERE desk = {ph} "
                    "GROUP BY status", (desk,))
        by_status = {r[0]: r[1] for r in cur.fetchall()}
        cur.execute("""
            SELECT source,
                   COUNT(*) AS total,
                   SUM(CASE WHEN status='published' THEN 1 ELSE 0 END) AS published,
                   SUM(CASE WHEN status='killed' THEN 1 ELSE 0 END) AS killed
            FROM pipeline_runs
            WHERE source IS NOT NULL AND desk = """ + ph + """
            GROUP BY source ORDER BY published DESC LIMIT 5
        """, (desk,))
        top_sources = _fetchall(cur)
        if _is_postgres():
            cur.execute("""
                SELECT AVG(tok) FROM (
                    SELECT run_id, SUM(input_tokens + output_tokens) AS tok
                    FROM token_usage WHERE run_id IS NOT NULL
                    GROUP BY run_id
                ) t
            """)
        else:
            cur.execute("""
                SELECT AVG(tok) FROM (
                    SELECT run_id, SUM(input_tokens + output_tokens) AS tok
                    FROM token_usage WHERE run_id IS NOT NULL
                    GROUP BY run_id
                )
            """)
        avg_tokens = cur.fetchone()[0] or 0
        cur.execute(f"SELECT COUNT(*) FROM pipeline_runs WHERE desk = {ph}", (desk,))
        total = cur.fetchone()[0]
        return {"by_status": by_status, "top_sources": top_sources,
                "avg_tokens": int(avg_tokens), "total": total}
    finally:
        conn.close()


def search_runs(query, limit=10, desk="news"):
    """Search pipeline_runs by throughline keyword, within one desk."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "SELECT id, throughline, status, trust_gate, created_at "
                "FROM pipeline_runs WHERE throughline ILIKE %s AND desk = %s "
                "ORDER BY id DESC LIMIT %s",
                (f"%{query}%", desk, limit),
            )
        else:
            cur.execute(
                "SELECT id, throughline, status, trust_gate, created_at "
                "FROM pipeline_runs WHERE throughline LIKE ? AND desk = ? "
                "ORDER BY id DESC LIMIT ?",
                (f"%{query}%", desk, limit),
            )
        return _fetchall(cur)
    finally:
        conn.close()


def get_cost_report_data():
    """Return token usage aggregated for today, this month, and all time."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("""
                SELECT
                    model,
                    SUM(input_tokens)  FILTER (WHERE recorded_at::date = CURRENT_DATE)  AS today_in,
                    SUM(output_tokens) FILTER (WHERE recorded_at::date = CURRENT_DATE)  AS today_out,
                    SUM(input_tokens)  FILTER (WHERE DATE_TRUNC('month', recorded_at) = DATE_TRUNC('month', NOW())) AS month_in,
                    SUM(output_tokens) FILTER (WHERE DATE_TRUNC('month', recorded_at) = DATE_TRUNC('month', NOW())) AS month_out,
                    SUM(COALESCE(cache_write_tokens,0)) FILTER (WHERE recorded_at::date = CURRENT_DATE) AS today_cw,
                    SUM(COALESCE(cache_read_tokens,0))  FILTER (WHERE recorded_at::date = CURRENT_DATE) AS today_cr,
                    SUM(COALESCE(cache_write_tokens,0)) FILTER (WHERE DATE_TRUNC('month', recorded_at) = DATE_TRUNC('month', NOW())) AS month_cw,
                    SUM(COALESCE(cache_read_tokens,0))  FILTER (WHERE DATE_TRUNC('month', recorded_at) = DATE_TRUNC('month', NOW())) AS month_cr,
                    SUM(COALESCE(cache_write_tokens,0)) AS total_cw,
                    SUM(COALESCE(cache_read_tokens,0))  AS total_cr,
                    SUM(input_tokens)  AS total_in,
                    SUM(output_tokens) AS total_out
                FROM token_usage
                GROUP BY model
            """)
        else:
            cur.execute("""
                SELECT
                    model,
                    SUM(CASE WHEN date(recorded_at)=date('now') THEN input_tokens ELSE 0 END)  AS today_in,
                    SUM(CASE WHEN date(recorded_at)=date('now') THEN output_tokens ELSE 0 END) AS today_out,
                    SUM(CASE WHEN strftime('%Y-%m',recorded_at)=strftime('%Y-%m','now') THEN input_tokens ELSE 0 END)  AS month_in,
                    SUM(CASE WHEN strftime('%Y-%m',recorded_at)=strftime('%Y-%m','now') THEN output_tokens ELSE 0 END) AS month_out,
                    SUM(CASE WHEN date(recorded_at)=date('now') THEN COALESCE(cache_write_tokens,0) ELSE 0 END) AS today_cw,
                    SUM(CASE WHEN date(recorded_at)=date('now') THEN COALESCE(cache_read_tokens,0) ELSE 0 END)  AS today_cr,
                    SUM(CASE WHEN strftime('%Y-%m',recorded_at)=strftime('%Y-%m','now') THEN COALESCE(cache_write_tokens,0) ELSE 0 END) AS month_cw,
                    SUM(CASE WHEN strftime('%Y-%m',recorded_at)=strftime('%Y-%m','now') THEN COALESCE(cache_read_tokens,0) ELSE 0 END)  AS month_cr,
                    SUM(COALESCE(cache_write_tokens,0)) AS total_cw,
                    SUM(COALESCE(cache_read_tokens,0))  AS total_cr,
                    SUM(input_tokens)  AS total_in,
                    SUM(output_tokens) AS total_out
                FROM token_usage
                GROUP BY model
            """)
        rows = _fetchall(cur)
        # Runs today — deliberately ACROSS ALL DESKS, unlike every other read in
        # this module. This is the spend report, and the budget cap is one shared
        # pot: a day where Everyone Knows burned the cap is a day the news desk
        # has no money left. Splitting this by desk would hide that.
        if _is_postgres():
            cur.execute("SELECT COUNT(*) FROM pipeline_runs WHERE created_at::date = CURRENT_DATE")
        else:
            cur.execute("SELECT COUNT(*) FROM pipeline_runs WHERE date(created_at) = date('now')")
        runs_today = cur.fetchone()[0]
        return {"by_model": rows, "runs_today": runs_today}
    finally:
        conn.close()


def save_proposal(name, platform, handle, feed_url, lean, role, tier, notes):
    """Store a suggested source. Returns its id, or None if that name was suggested before:
    by January 2027, 60 were waiting and one tribunal was nine of them."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT id FROM source_proposals WHERE LOWER(TRIM(name)) = LOWER(TRIM({ph}))", (name,))
        if cur.fetchone():
            return None
        cur.execute(
            f"INSERT INTO source_proposals (name, platform, handle, feed_url, lean, role, tier, notes) "
            f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})",
            (name, platform, handle, feed_url, lean, role, tier, notes),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            pid = cur.fetchone()[0]
        else:
            pid = cur.lastrowid
        conn.commit()
        return pid
    finally:
        conn.close()


def set_proposal_msg_id(proposal_id, tg_msg_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE source_proposals SET tg_msg_id={ph} WHERE id={ph}", (tg_msg_id, proposal_id))
        conn.commit()
    finally:
        conn.close()


def _settle_repeats(cur, ph, proposal_id):
    """One decision covers every waiting suggestion of the same name."""
    cur.execute("UPDATE source_proposals SET status='skipped' WHERE status='pending' AND LOWER(TRIM(name)) = "
                f"(SELECT LOWER(TRIM(name)) FROM source_proposals WHERE id={ph})", (proposal_id,))


def approve_proposal(proposal_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT * FROM source_proposals WHERE id={ph}", (proposal_id,))
        row = _fetchone(cur)
        if not row:
            return None
        cur.execute(
            f"INSERT INTO approved_sources (name, platform, handle, feed_url, lean, role, tier, notes) "
            f"VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})",
            (row["name"], row["platform"], row["handle"], row["feed_url"],
             row["lean"], row["role"], row["tier"], row["notes"]),
        )
        cur.execute(f"UPDATE source_proposals SET status='approved' WHERE id={ph}", (proposal_id,))
        _settle_repeats(cur, ph, proposal_id)
        conn.commit()
        return row
    finally:
        conn.close()


def skip_proposal(proposal_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE source_proposals SET status='skipped' WHERE id={ph}", (proposal_id,))
        _settle_repeats(cur, ph, proposal_id)
        conn.commit()
    finally:
        conn.close()


def get_approved_sources():
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM approved_sources WHERE status='active'")
        return _fetchall(cur)
    finally:
        conn.close()


def get_playable_reel_id(run_id):
    """Latest ready/posted reel of a run whose MP4 bytes still exist (see release_posted_reel_bytes), else None."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT id FROM reels WHERE run_id = " + ph + " AND status IN ('ready', 'posted') "
                    "AND mp4 IS NOT NULL ORDER BY id DESC LIMIT 1", (run_id,))
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def get_public_sources():
    """What the /sources page shows: name + public link only. `lean`, `notes`, `role` and handles are internal
    editorial metadata and deliberately never leave this function."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, index_url FROM digger_targets WHERE status = 'active' ORDER BY name")
        records = [{"name": r[0], "url": r[1]} for r in cur.fetchall()]
        cur.execute("SELECT name, platform FROM approved_sources WHERE status = 'active' AND LOWER(COALESCE(platform, '')) NOT IN ('x', 'twitter') ORDER BY tier, name")
        feeds = [{"name": r[0], "platform": r[1] or ""} for r in cur.fetchall()]
        return {"records": records, "feeds": feeds}
    finally:
        conn.close()


def get_pending_runs(desk="news"):
    """Runs awaiting the human gate. Per-desk: each desk has its own queue, and
    mixing them would put an Everyone Knows piece in the news editor's list."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, throughline, trust_gate, created_at FROM pipeline_runs "
            f"WHERE status = 'pending_human' AND desk = {ph} ORDER BY id DESC",
            (desk,),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def agent_start(skill, model, topic=None, run_id=None):
    """Record that a skill agent has started. Returns the active_agent id."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO active_agents (run_id, skill, model, topic) VALUES ({ph},{ph},{ph},{ph})",
            (run_id, skill, model, (topic or "")[:120]),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            aid = cur.fetchone()[0]
        else:
            aid = cur.lastrowid
        conn.commit()
        return aid
    finally:
        conn.close()


def agent_done(agent_id):
    """Remove the active_agent entry when a skill finishes."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM active_agents WHERE id = {ph}", (agent_id,))
        conn.commit()
    finally:
        conn.close()


def clear_stale_agents():
    """Remove active_agent rows older than 30 minutes (crash recovery)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("DELETE FROM active_agents WHERE started_at < NOW() - INTERVAL '30 minutes'")
        else:
            cur.execute("DELETE FROM active_agents WHERE started_at < datetime('now', '-30 minutes')")
        conn.commit()
    finally:
        conn.close()


def clear_agents_for_run(run_id):
    """Remove active_agent entries for a specific run (manual ghost cleanup)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM active_agents WHERE run_id = {ph}", (run_id,))
        conn.commit()
    finally:
        conn.close()


# The statuses the spine passes THROUGH. Anything sitting in one of these after
# the engine restarted belongs to a process that no longer exists.
TRANSIENT_RUN_STATUSES = ("investigating", "writing", "verifying",
                          "scoping", "pending_review")


def clear_stale_runs(minutes=45):
    """Park pipeline_runs orphaned by an engine restart. Returns the ids parked.

    Railway restarts on every deploy, which kills whatever run was mid-spine.
    The belief desk already handles this (`scout._reclaim_stale_runs`, whose own
    comment notes the restart "is the normal case, not the exotic one") — the
    news desk never got the same treatment, so an interrupted run sat in
    'writing' forever, invisible to the gate and to every retry path.

    Parked as `needs_attention` rather than re-queued on purpose: there is no
    resume, so recovery means paying for the whole spine again. That is the
    owner's call, not an automatic one — and a story silently re-running its
    research on every deploy is exactly how a spend cap gets eaten.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        marks = ",".join([ph] * len(TRANSIENT_RUN_STATUSES))
        cutoff = (f"NOW() - INTERVAL '{int(minutes)} minutes'" if _is_postgres()
                  else f"datetime('now', '-{int(minutes)} minutes')")
        cur.execute(
            f"SELECT id FROM pipeline_runs WHERE status IN ({marks}) "
            f"AND COALESCE(updated_at, created_at) < {cutoff}",
            TRANSIENT_RUN_STATUSES)
        ids = [r[0] for r in cur.fetchall()]
        if ids:
            id_marks = ",".join([ph] * len(ids))
            cur.execute(
                f"UPDATE pipeline_runs SET status = 'needs_attention', "
                f"trust_gate = 'NEEDS-ATTENTION' WHERE id IN ({id_marks})", tuple(ids))
            conn.commit()
        return ids
    finally:
        conn.close()


def clear_stale_topics():
    """Reset pending_topics rows stuck in 'running' for more than 1 hour back to 'queued'.

    This happens when the agent crashes between pop_next_topic() and finish_topic(),
    leaving the row permanently 'running' and invisible to the next pop_next_topic() call.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                "UPDATE pending_topics SET status='queued' "
                "WHERE status='running' AND submitted_at < NOW() - INTERVAL '1 hour'"
            )
        else:
            cur.execute(
                "UPDATE pending_topics SET status='queued' "
                "WHERE status='running' AND submitted_at < datetime('now', '-1 hour')"
            )
        n = cur.rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def get_source_reliability():
    """Return per-source trust gate outcomes computed from pipeline_runs."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("""
                SELECT source,
                       COUNT(*) as total,
                       COUNT(*) FILTER (WHERE trust_gate IN ('READY-FOR-HUMAN','FRAMING-FIX')) as verified,
                       COUNT(*) FILTER (WHERE trust_gate = 'KILL') as killed,
                       COUNT(*) FILTER (WHERE trust_gate = 'HOLD') as held
                FROM pipeline_runs
                WHERE source IS NOT NULL AND desk = 'news'
                GROUP BY source
                HAVING COUNT(*) >= 2
                ORDER BY verified DESC
            """)
        else:
            cur.execute("""
                SELECT source,
                       COUNT(*) as total,
                       SUM(CASE WHEN trust_gate IN ('READY-FOR-HUMAN','FRAMING-FIX') THEN 1 ELSE 0 END) as verified,
                       SUM(CASE WHEN trust_gate = 'KILL' THEN 1 ELSE 0 END) as killed,
                       SUM(CASE WHEN trust_gate = 'HOLD' THEN 1 ELSE 0 END) as held
                FROM pipeline_runs
                WHERE source IS NOT NULL AND desk = 'news'
                GROUP BY source
                HAVING COUNT(*) >= 2
                ORDER BY verified DESC
            """)
        return _fetchall(cur)
    finally:
        conn.close()


def get_published_stories(days=90, desk="news"):
    """Return published stories for follow-up tracking.

    Per-desk. This feeds the anti-repetition context, and an Everyone Knows
    piece about a 1904 etymology is not competing for the same slot as today's
    news story — blending them would suppress legitimate work on both sides."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("""
                SELECT r.id, r.throughline, r.source, r.created_at,
                       LEFT(r.draft_text, 800) as draft_summary,
                       r.trust_gate
                FROM pipeline_runs r
                JOIN publications p ON p.run_id = r.id
                WHERE r.created_at > NOW() - INTERVAL '%s days' AND r.desk = %s
                ORDER BY r.created_at DESC
                LIMIT 20
            """, (days, desk))
        else:
            cur.execute("""
                SELECT r.id, r.throughline, r.source, r.created_at,
                       SUBSTR(r.draft_text, 1, 800) as draft_summary,
                       r.trust_gate
                FROM pipeline_runs r
                JOIN publications p ON p.run_id = r.id
                WHERE r.created_at > datetime('now', ?) AND r.desk = ?
                ORDER BY r.created_at DESC
                LIMIT 20
            """, (f"-{days} days", desk))
        return _fetchall(cur)
    finally:
        conn.close()


def get_all_runs_summary(limit=60, desk="news"):
    """Return summary of all runs for meta-synthesis. Per-desk: meta-synthesis
    reasons about one desk's editorial pattern, and blending desks would draw
    conclusions from two different products."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if _is_postgres():
            cur.execute("""
                SELECT r.id, r.throughline, r.source, r.trust_gate, r.status,
                       r.created_at::date as date,
                       LEFT(r.review_text, 400) as review_summary,
                       EXISTS(SELECT 1 FROM publications p WHERE p.run_id = r.id) as published
                FROM pipeline_runs r
                WHERE r.desk = %s
                ORDER BY r.created_at DESC
                LIMIT %s
            """, (desk, limit))
        else:
            cur.execute("""
                SELECT r.id, r.throughline, r.source, r.trust_gate, r.status,
                       date(r.created_at) as date,
                       SUBSTR(r.review_text, 1, 400) as review_summary,
                       EXISTS(SELECT 1 FROM publications p WHERE p.run_id = r.id) as published
                FROM pipeline_runs r
                WHERE r.desk = ?
                ORDER BY r.created_at DESC
                LIMIT ?
            """, (desk, limit))
        return _fetchall(cur)
    finally:
        conn.close()


def update_run_legal_flag(run_id, legal_flag, legal_reason=""):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"UPDATE pipeline_runs SET legal_flag={ph}, legal_reason={ph}, updated_at={ph} WHERE id={ph}",
            (legal_flag, legal_reason, datetime.now(timezone.utc).isoformat(), run_id),
        )
        conn.commit()
    finally:
        conn.close()


def save_publication(run_id, channel_msg_ids, confidence):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO publications (run_id, channel_msg_ids, confidence) VALUES ({ph},{ph},{ph})",
            (run_id, json.dumps(channel_msg_ids), confidence),
        )
        conn.commit()
    finally:
        conn.close()


def queue_carousel_run(run_id, article_url=""):
    """Queue carousel generation for a just-approved article. The orchestrator
    picks up 'queued' rows on its next tick; bot.py never does the heavy
    composer/render work itself. Returns the new carousel_runs id."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO carousel_runs (run_id, article_url, status) VALUES ({ph}, {ph}, 'queued')",
            (run_id, article_url),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            carousel_id = cur.fetchone()[0]
        else:
            carousel_id = cur.lastrowid
        conn.commit()
        return carousel_id
    finally:
        conn.close()


def get_queued_carousel_runs():
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM carousel_runs WHERE status = 'queued' ORDER BY id")
        return _fetchall(cur)
    finally:
        conn.close()


def update_carousel_run(carousel_id, **kwargs):
    ph = "%s" if _is_postgres() else "?"
    sets = ", ".join(f"{k} = {ph}" for k in kwargs)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE carousel_runs SET {sets} WHERE id = {ph}", (*kwargs.values(), carousel_id))
        conn.commit()
    finally:
        conn.close()


def get_carousel_run(carousel_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT * FROM carousel_runs WHERE id = " + ph, (carousel_id,))
        return _fetchone(cur)
    finally:
        conn.close()


def make_reel_poster(mp4_bytes, width=1080):
    """The reel's cover as a JPEG, or None. Titles draw themselves in, so the cover is the most finished frame of the opening
    scene: of the stills from 1 s on, the one with the most detail, stopping where the picture cuts away.
    Best-effort: needs ffmpeg on PATH (the render worker has it) and must never stop a reel from being saved."""
    import glob, os, shutil, subprocess, tempfile
    if not mp4_bytes or not shutil.which("ffmpeg"):
        return None
    d = tempfile.mkdtemp(prefix="poster_")
    try:
        from PIL import Image, ImageChops, ImageStat
        src = os.path.join(d, "in.mp4")
        with open(src, "wb") as f:
            f.write(mp4_bytes)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-t", "4", "-i", src, "-vf", f"fps=2,scale={width}:-2",
                        "-q:v", "4", os.path.join(d, "f%02d.jpg")], capture_output=True, timeout=120)
        if not glob.glob(os.path.join(d, "f*.jpg")):          # shorter than a second
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-frames:v", "1", "-vf", f"scale={width}:-2",
                            "-q:v", "4", os.path.join(d, "f01.jpg")], capture_output=True, timeout=60)
        best, last = None, None
        for path in sorted(glob.glob(os.path.join(d, "f*.jpg"))):
            small = Image.open(path).convert("L").resize((54, 96))
            if last is not None and ImageStat.Stat(ImageChops.difference(small, last)).mean[0] > 18:
                break
            last = small
            if best is None or os.path.getsize(path) > os.path.getsize(best):
                best = path
        if best is None or os.path.getsize(best) < 1000:
            return None
        with open(best, "rb") as f:
            return f.read()
    except Exception:
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _store_poster(cur, reel_id, jpeg):
    ph = "%s" if _is_postgres() else "?"
    if _is_postgres():
        import psycopg2 as _pg
        blob = _pg.Binary(jpeg)
    else:
        import sqlite3 as _sq
        blob = _sq.Binary(jpeg)
    cur.execute(f"UPDATE reels SET poster = {ph} WHERE id = {ph}", (blob, reel_id))


def backfill_reel_posters(limit=40):
    """Make a poster for every reel that still has its MP4 but no poster. Run before the MP4s are released.
    Returns how many were made."""
    conn = _conn()
    made = 0
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM reels WHERE mp4 IS NOT NULL AND poster IS NULL ORDER BY id DESC LIMIT %d" % int(limit))
        ids = [r[0] for r in cur.fetchall()]
        for rid in ids:
            data = get_reel_bytes(rid)
            jpeg = make_reel_poster(data) if data else None
            if jpeg:
                _store_poster(cur, rid, jpeg)
                conn.commit()
                made += 1
        return made
    finally:
        conn.close()


def get_reel_poster(reel_id):
    """The still frame for a reel as JPEG bytes. None if absent."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT poster FROM reels WHERE id = " + ph, (reel_id,))
        row = cur.fetchone()
        return bytes(row[0]) if row and row[0] is not None else None
    finally:
        conn.close()


def save_reel(run_id, mp4_bytes, caption, kind="narrated", notes=None, presentation_style=None):
    """Store a locally-generated reel MP4 in the DB so the Railway fileserver can
    serve it at a public URL for Instagram to fetch (Piper/ffmpeg run on Anil's
    laptop; Railway can't regenerate it — so the bytes live in the DB, same
    survive-redeploys philosophy as slides). Returns the reel id.

    `notes` is the owner's revision direction that shaped THIS cut (the remake
    suggestion box). Stored with the reel it produced, so the next remake can show
    what was asked last time instead of re-rolling blind.

    `presentation_style` names which renderer drew this reel (see
    engine/agents/style_learning.py) — defaults to 'static', the only one that
    exists today, so callers that don't know about the bandit yet still get a
    valid, comparable value rather than NULL."""
    ph = "%s" if _is_postgres() else "?"
    if _is_postgres():
        import psycopg2 as _pg
        blob = _pg.Binary(mp4_bytes)
    else:
        import sqlite3 as _sq
        blob = _sq.Binary(mp4_bytes)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"INSERT INTO reels (run_id, kind, caption, mp4, notes, status, presentation_style) "
            f"VALUES ({ph},{ph},{ph},{ph},{ph},'ready',{ph})",
            (run_id, kind, caption, blob, notes or None, presentation_style or "static"),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()"); rid = cur.fetchone()[0]
        else:
            rid = cur.lastrowid
        conn.commit()
        jpeg = make_reel_poster(mp4_bytes)
        if jpeg:
            try:
                _store_poster(cur, rid, jpeg)
                conn.commit()
            except Exception:
                conn.rollback()
        return rid
    finally:
        conn.close()


def get_reel(reel_id):
    """Reel metadata WITHOUT the mp4 blob (cheap)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, run_id, kind, caption, status, ig_media_id, ig_permalink, "
            "notes, created_at, posted_at FROM reels WHERE id = " + ph, (reel_id,))
        return _fetchone(cur)
    finally:
        conn.close()


def get_reel_for_run(run_id):
    """The most recent reel for a run (metadata only, no mp4 blob) — the dashboard
    uses it to tell whether a carousel's story already has a reel built, and to show
    its status / preview / Post button. None if no reel exists for the run yet."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, run_id, kind, caption, status, ig_media_id, ig_permalink, "
            "notes, created_at, posted_at FROM reels WHERE run_id = " + ph +
            " ORDER BY id DESC LIMIT 1", (run_id,))
        return _fetchone(cur)
    finally:
        conn.close()


def get_youtube_backfill_candidates(limit=50):
    """Reels already posted to Instagram (so already through full editorial +
    human approval, whenever that happened) that haven't reached YouTube yet.
    Oldest first — 'catch up' means chronological, not newest-first. Ordered by
    created_at, not posted_at: posted_at turns out to be unset on every existing
    posted reel (checked 2026-08-16, 0/26) — a pre-existing gap in
    publishing/publish.py, not something to silently rely on here."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            "SELECT id, run_id, kind, caption, status, created_at FROM reels "
            "WHERE status = 'posted' AND youtube_video_id IS NULL "
            "ORDER BY created_at ASC LIMIT " + ph, (limit,))
        return _fetchall(cur)
    finally:
        conn.close()


def count_youtube_crossposts_today():
    """How many reels crossed over to YouTube today (server-local UTC day) —
    the backfill's daily rate limit reads this before adding more."""
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("SELECT count(*) AS n FROM reels WHERE "
                        "youtube_posted_at >= date_trunc('day', now())")
        else:
            cur.execute("SELECT count(*) AS n FROM reels WHERE "
                        "date(youtube_posted_at) = date('now')")
        row = _fetchone(cur)
        return (row or {}).get("n", 0) or 0
    finally:
        conn.close()


def get_ready_reels():
    """The LATEST reel waiting for its Post tap, one per run — one query, NOT a
    per-run lookup. Added 2026-08-16 alongside the autopublish sweep.

    Deliberately dedupes to one row per run_id (keeping the highest id). A
    /remake leaves the OLD reel row's status at 'ready' too (reel_worker.py:
    "don't strand it stuck mid-remake") — the first version of this function
    returned every one of them, and autopublish.py posted run #120's floods
    story THREE TIMES (reels #18/19/20, three separate remakes) before this fix.
    That bug is exactly why this used to be a plain WHERE status='ready' query
    and now is not — see the incident note in autopublish.py.

    The 2026-08-16 dedupe only ever looked at READY rows, which left the other
    half of the same bug open: a run whose reel has ALREADY POSTED is invisible
    to it, because the posted sibling never appears in the set being deduped.
    Found 2026-09-08 — Anil recognised a queued reel as one he had already seen
    on Instagram. Run #121 had reels #14 and #15 sitting ready while #16 was
    long posted, and run #154 had #30 ready while #31 was posted; both would
    have gone out a second time. Nothing in the system could see it: the reels
    table knew, but no query asked. So this now excludes any run that already
    has a posted reel — the check the dedupe above should always have carried."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, run_id, kind, caption, status, ig_media_id, ig_permalink, "
            "notes, created_at, posted_at FROM reels r WHERE status = 'ready' "
            "AND NOT EXISTS (SELECT 1 FROM reels p "
            "                WHERE p.run_id = r.run_id AND p.status = 'posted') "
            "ORDER BY id")
        rows = _fetchall(cur)
    finally:
        conn.close()
    latest_by_run = {}
    for r in rows:
        rid = r.get("run_id")
        if rid is None or rid not in latest_by_run or r["id"] > latest_by_run[rid]["id"]:
            latest_by_run[rid] = r
    return list(latest_by_run.values())


# The homepage plays the reels of this many newest published stories inline, so their bytes are kept.
# ~7MB each, so about 85MB: the 1GB problem was keeping every reel forever, not keeping the front page.
FEED_VIDEO_KEEP = 12

_FEED_REELS_SQL = """SELECT x FROM (
        SELECT (SELECT rl.id FROM reels rl WHERE rl.run_id = r.id AND rl.status IN ('ready', 'posted')
                ORDER BY rl.id DESC LIMIT 1) AS x
        FROM pipeline_runs r
        JOIN (SELECT run_id, MAX(published_at) AS published_at
              FROM publications GROUP BY run_id) p ON p.run_id = r.id
        WHERE r.status = 'published' AND r.draft_text IS NOT NULL
        ORDER BY p.published_at DESC, r.id DESC LIMIT %d) t WHERE x IS NOT NULL""" % FEED_VIDEO_KEEP


def release_posted_reel_bytes(older_than_days=2):
    """Drop the MP4 of reels that no longer need serving. Returns rows freed.

    THE BLOB IS A TRANSPORT, NOT AN ARCHIVE, and the distinction is the whole
    point. The reel renders on the worker VM; the fileserver Instagram fetches
    from runs on Railway with an ephemeral filesystem. Postgres is how the bytes
    cross between them — a deliberate design, and moving them to local disk
    would break posting outright.

    What was never deliberate is keeping the buffer forever. By 2026-09-15 the
    reels table was 1,043MB — 92% of the database, and twenty times the size of
    the entire national audit corpus it shares space with. 833MB of that was
    reels already live on Instagram, plus killed and superseded cuts that would
    never be served at all.

    A posted reel has a permalink; the bytes have done their job. Nothing that
    is still awaiting posting is touched, and the grace period exists so a reel
    posted minutes ago is still servable if the platform re-fetches it.
    """
    try:
        backfill_reel_posters()   # keep a still before the video goes
    except Exception:
        pass
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute(
                """UPDATE reels SET mp4 = NULL
                    WHERE mp4 IS NOT NULL
                      AND id NOT IN (""" + _FEED_REELS_SQL + """)
                      AND (status IN ('killed', 'superseded', 'orphaned_killed_run')
                           OR (status = 'posted'
                               AND posted_at < NOW() - (%s || ' days')::interval))""",
                (int(older_than_days),))
        else:
            cur.execute(
                """UPDATE reels SET mp4 = NULL
                    WHERE mp4 IS NOT NULL
                      AND id NOT IN (""" + _FEED_REELS_SQL + """)
                      AND (status IN ('killed', 'superseded', 'orphaned_killed_run')
                           OR (status = 'posted'
                               AND posted_at < datetime('now', ?)))""",
                ("-%d days" % int(older_than_days),))
        n = cur.rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def get_reel_bytes(reel_id):
    """The raw MP4 bytes for the fileserver to serve. None if absent."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute("SELECT mp4 FROM reels WHERE id = " + ph, (reel_id,))
        row = cur.fetchone()
        if not row or row[0] is None:
            return None
        return bytes(row[0])
    finally:
        conn.close()


def claim_reel_for_post(reel_id):
    """Atomically move a reel to 'posting' and return the status it had, or None if it cannot be claimed.

    A reel goes to Instagram at most once. Two callers (the Telegram tap and the autopost sweep) can reach
    post_reel_run together; the UPDATE ... WHERE is the single door, so only one of them gets the claim.
    A reel that is already posted, being posted, killed or superseded is never claimable."""
    ph = "%s" if _is_postgres() else "?"
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT status FROM reels WHERE id = {ph}", (reel_id,))
        row = cur.fetchone()
        if not row:
            return None
        prev = row[0]
        cur.execute(
            f"UPDATE reels SET status = 'posting' WHERE id = {ph} "
            "AND status NOT IN ('posted', 'posting', 'killed', 'superseded', 'orphaned_killed_run')", (reel_id,))
        claimed = cur.rowcount == 1
        conn.commit()
        return prev if claimed else None
    finally:
        conn.close()


def update_reel(reel_id, **kwargs):
    ph = "%s" if _is_postgres() else "?"
    sets = ", ".join(f"{k} = {ph}" for k in kwargs)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE reels SET {sets} WHERE id = {ph}", (*kwargs.values(), reel_id))
        conn.commit()
    finally:
        conn.close()


def get_slide_render_data(carousel_id, position):
    """Everything needed to re-render one carousel slide from the DB, so rendered
    PNGs never have to survive a redeploy. Returns {headline, position, total,
    dark, stamp, view_label} or None. Style defaults gracefully for carousels
    composed before dark/stamp/view_label were persisted.

    `view_label` matters more than the other two: it is the belief desks'
    shape-B marker, and a re-render that dropped it would strip the one thing on
    the slide that says the frame is argued."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT headline FROM carousel_slides WHERE carousel_id={ph} AND position={ph}",
                    (carousel_id, position))
        row = _fetchone(cur)
        if not row:
            return None
        headline = row["headline"]
        cur.execute(f"SELECT COUNT(*) AS n FROM carousel_slides WHERE carousel_id={ph}", (carousel_id,))
        total = (_fetchone(cur) or {}).get("n", 1)
        cur.execute(f"SELECT dark, stamp, view_label FROM carousel_runs WHERE id={ph}",
                    (carousel_id,))
        cr = _fetchone(cur) or {}
        return {"headline": headline, "position": position, "total": total,
                "dark": bool(cr.get("dark")), "stamp": (cr.get("stamp") or "VERIFIED"),
                "view_label": cr.get("view_label") or ""}
    finally:
        conn.close()


def clear_carousel_slides(carousel_id):
    """Remove a carousel's slide rows before a (re-)compose so re-rendering can't
    leave duplicate positions in carousel_slides."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM carousel_slides WHERE carousel_id = {ph}", (carousel_id,))
        conn.commit()
    finally:
        conn.close()


def add_carousel_slide(carousel_id, position, headline, image_path="", image_url=""):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""INSERT INTO carousel_slides (carousel_id, position, headline, image_path, image_url)
               VALUES ({ph},{ph},{ph},{ph},{ph})""",
            (carousel_id, position, headline, image_path, image_url),
        )
        conn.commit()
    finally:
        conn.close()


def get_carousel_slides(carousel_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"SELECT * FROM carousel_slides WHERE carousel_id = {ph} ORDER BY position", (carousel_id,)
        )
        return _fetchall(cur)
    finally:
        conn.close()


_CAROUSEL_TERMINAL_STATUSES = ("posted", "killed", "approved_manual", "failed")


def get_unclean_finished_carousels():
    """Carousels in a terminal state whose rendered slide files haven't been
    deleted from disk yet. Drives the orchestrator's automatic cleanup pass —
    see cleanup_finished_carousels() in engine/agents/orchestrator.py."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        placeholders = ", ".join(ph for _ in _CAROUSEL_TERMINAL_STATUSES)
        cur.execute(
            f"SELECT * FROM carousel_runs WHERE status IN ({placeholders}) "
            f"AND files_cleaned_at IS NULL ORDER BY id",
            _CAROUSEL_TERMINAL_STATUSES,
        )
        return _fetchall(cur)
    finally:
        conn.close()


def mark_carousel_cleaned(carousel_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(f"UPDATE carousel_runs SET files_cleaned_at = {now} WHERE id = {ph}", (carousel_id,))
        conn.commit()
    finally:
        conn.close()


def get_pending_carousels():
    """Carousels rendered and waiting for the owner's post/kill tap."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM carousel_runs WHERE status = 'pending_review' ORDER BY id")
        return _fetchall(cur)
    finally:
        conn.close()


def get_pending_proposals():
    """Source-scout proposals the owner hasn't approved/skipped yet."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM source_proposals WHERE status = 'pending' ORDER BY id")
        return _fetchall(cur)
    finally:
        conn.close()


def set_run_slug(run_id, slug):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE pipeline_runs SET slug = {ph} WHERE id = {ph}", (slug, run_id))
        conn.commit()
    finally:
        conn.close()


def get_run_by_slug(slug):
    """The pipeline run a public article URL points at, or None.

    Slugs are '<run_id>-<kebab-headline>'; only the run-id prefix is matched,
    so a link keeps working even if the article is later retitled and gets a
    fresh slug. The caller (the /a/ route) checks status — this just resolves."""
    m = str(slug).split("-", 1)[0]
    if not m.isdigit():
        return None
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT * FROM pipeline_runs WHERE id = {ph}", (int(m),))
        return _fetchone(cur)
    finally:
        conn.close()


def get_feed_items(limit=30, offset=0, era=None, cutoff=None, launch_stories=()):
    """Published stories for the public homepage feed (see publishing/feedpage.py):
    id, slug, draft_text (parsed client-side via publishing.parser for title/hook/
    confidence), updated_at, plus each story's most recent posted carousel (for a
    thumbnail) and most recent ready/posted reel (for an inline video card).

    'posted'/'approved_manual' and 'ready'/'posted' are deliberately the only
    statuses shown — a queued or failed carousel/reel has no real file behind it
    yet, so surfacing it would 404 the image/video for a reader.

    era: 'launch' or 'beta' keeps one side of the 1.0 launch (see launch_cutoff in
    shared/config.py); launch_stories are run ids that count as 1.0 whatever their date."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        where, args = "", []
        if era:
            own = f" OR r.id IN ({','.join([ph] * len(launch_stories))})" if launch_stories else ""
            where = f"AND {'NOT ' if era == 'beta' else ''}(p.published_at >= {ph}{own})"
            args = [cutoff, *launch_stories]
        cur.execute(f"""
            SELECT r.id, r.slug, r.draft_text, r.updated_at, p.published_at,
                   (SELECT cr.id FROM carousel_runs cr
                    WHERE cr.run_id = r.id AND cr.status IN ('posted', 'approved_manual')
                    ORDER BY cr.id DESC LIMIT 1) AS carousel_id,
                   (SELECT rl.id FROM reels rl
                    WHERE rl.run_id = r.id AND rl.status IN ('ready', 'posted')
                      AND rl.mp4 IS NOT NULL
                    ORDER BY rl.id DESC LIMIT 1) AS reel_id,
                   (SELECT rl.id FROM reels rl
                    WHERE rl.run_id = r.id AND rl.status IN ('ready', 'posted')
                      AND rl.poster IS NOT NULL
                    ORDER BY rl.id DESC LIMIT 1) AS poster_id
            FROM pipeline_runs r
            JOIN (SELECT run_id, MAX(published_at) AS published_at
                  FROM publications GROUP BY run_id) p ON p.run_id = r.id
            WHERE r.status = 'published' AND r.draft_text IS NOT NULL {where}
            ORDER BY p.published_at DESC, r.id DESC
            LIMIT {ph} OFFSET {ph}
        """, (*args, limit, offset))
        return _fetchall(cur)
    finally:
        conn.close()


def is_beta_story(run_id, cutoff, launch_stories=()):
    """True for a story on the beta side of the launch, by the same rule as get_feed_items."""
    if run_id in launch_stories:
        return False
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT 1 AS newer FROM publications WHERE run_id = {ph} AND published_at >= {ph} LIMIT 1", (run_id, cutoff))
        return _fetchone(cur) is None
    finally:
        conn.close()


# ── Corrections — the public log (CHARTER.md §6) ────────────────────────────────

def save_correction(run_id, headline, note, draft_before, draft_after):
    """Swap a published story's text and log the correction, both or neither.

    Returns the new correction id, or None when nothing was written because the run
    is no longer published or its text is not `draft_before` any more. Pass the same
    text twice to log a note without changing the story.

    `updated_at` is deliberately left alone: the article page prints it as the
    "Published" date, so touching it would silently re-date the story.

    On Postgres this is one statement, not two in a transaction: the command
    center's pooled connections are autocommit, so two statements could leave a
    silently edited story behind if the second one failed.
    """
    changed = draft_before != draft_after
    logged = (headline, note, draft_before if changed else None, draft_after if changed else None)
    conn = _conn()
    try:
        cur = conn.cursor()
        if _is_postgres():
            cur.execute("""
                WITH fixed AS (
                    UPDATE pipeline_runs SET draft_text = %s
                    WHERE id = %s AND status = 'published' AND draft_text = %s
                    RETURNING id)
                INSERT INTO corrections (run_id, headline, note, draft_before, draft_after)
                SELECT id, %s, %s, %s, %s FROM fixed
                RETURNING id
            """, (draft_after, run_id, draft_before, *logged))
            row = cur.fetchone()
            new_id = row[0] if row else None
        else:
            cur.execute("UPDATE pipeline_runs SET draft_text = ? "
                        "WHERE id = ? AND status = 'published' AND draft_text = ?",
                        (draft_after, run_id, draft_before))
            new_id = None
            if cur.rowcount == 1:
                cur.execute("INSERT INTO corrections (run_id, headline, note, draft_before, draft_after) "
                            "VALUES (?,?,?,?,?)", (run_id, *logged))
                new_id = cur.lastrowid
        conn.commit()
        return new_id
    finally:
        conn.close()


def get_public_corrections(run_id=None):
    """Corrections for the public pages, newest first: one story's, or all of them.

    `live` says whether the story is still published. An entry outlives its story:
    a pulled story stays in the log, it just has no page to link to."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        where, params = (f"WHERE c.run_id = {ph}", (run_id,)) if run_id is not None else ("", ())
        cur.execute(f"""
            SELECT c.id, c.run_id, c.headline, c.note, c.corrected_at, r.slug,
                   CASE WHEN r.status = 'published' THEN 1 ELSE 0 END AS live
            FROM corrections c JOIN pipeline_runs r ON r.id = c.run_id
            {where}
            ORDER BY c.corrected_at DESC, c.id DESC
        """, params)
        return _fetchall(cur)
    finally:
        conn.close()


def get_carousel_slides_for_run(run_id):
    """Illustrated slides for a run's most recent posted carousel, or [] if none —
    the article page (publishing/articlepage.py) weaves these into the story as
    scroll-reveal figures. Same posted/approved_manual filter as get_feed_items,
    for the same reason (no file behind a queued/failed carousel)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"""
            SELECT cs.position, cs.headline, cs.image_url
            FROM carousel_slides cs
            JOIN carousel_runs cr ON cr.id = cs.carousel_id
            WHERE cr.run_id = {ph} AND cr.status IN ('posted', 'approved_manual')
            ORDER BY cr.id DESC, cs.position ASC
        """, (run_id,))
        rows = _fetchall(cur)
        if not rows:
            return []
        # Only the most recent carousel's slides — a run can have more than one
        # carousel_runs row (retries), so keep whichever carousel_id the first
        # (highest cr.id, per ORDER BY) row belongs to and drop the rest.
        first_id_slides = []
        seen_positions = set()
        for row in rows:
            if row["position"] in seen_positions:
                break
            seen_positions.add(row["position"])
            first_id_slides.append(row)
        return first_id_slides
    finally:
        conn.close()


def add_bio_link(title, url, pinned=False):
    """Add a link to the public bio page. Deduped by URL: re-adding an existing
    URL updates its title instead of creating a second row (republishing a run
    must not double-list it). Returns the link id."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT id FROM bio_links WHERE url = {ph}", (url,))
        row = _fetchone(cur)
        if row:
            cur.execute(f"UPDATE bio_links SET title = {ph} WHERE id = {ph}", (title, row["id"]))
            conn.commit()
            return row["id"]
        cur.execute(
            f"INSERT INTO bio_links (title, url, pinned) VALUES ({ph}, {ph}, {ph})",
            (title, url, pinned if _is_postgres() else int(pinned)),
        )
        conn.commit()
        if _is_postgres():
            cur.execute("SELECT id FROM bio_links WHERE url = %s", (url,))
            return _fetchone(cur)["id"]
        return cur.lastrowid
    finally:
        conn.close()


def list_bio_links():
    """All bio links in page order: pinned first, then newest first."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM bio_links ORDER BY pinned DESC, id DESC")
        return _fetchall(cur)
    finally:
        conn.close()


def delete_bio_link(link_id):
    """Remove a bio link. Returns True if a row was deleted."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM bio_links WHERE id = {ph}", (link_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def set_bio_link_pinned(link_id, pinned):
    """Pin/unpin a bio link. Returns True if the row exists."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        val = bool(pinned) if _is_postgres() else int(bool(pinned))
        cur.execute(f"UPDATE bio_links SET pinned = {ph} WHERE id = {ph}", (val, link_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def reset_run_for_review(run_id):
    """Undo a publication so a run can be approved again.

    Deletes any publication rows for the run and sets its status back to
    pending_human. Use when a run was published in error (or wrongly marked
    published) and needs to go back through the human gate. Does NOT touch the
    channel — any bad post already sent must be deleted there by hand.

    Returns the refreshed run dict, or None if the run does not exist.
    """
    if get_run(run_id) is None:
        return None
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"DELETE FROM publications WHERE run_id = {ph}", (run_id,))
        conn.commit()
    finally:
        conn.close()
    update_run(run_id, status="pending_human")
    return get_run(run_id)


# ── Digs — persistent, multi-day investigation threads ──────────────────────────
# A dig is a thread we work over days: scope it, pull primary records, try to
# disprove, log findings, and promote to the pipeline only when it holds. The
# dig_updates table is an append-only investigation log. See docs/command-center.md.

_DIG_STATUSES = ("scoping", "records-pending", "verifying", "ready-to-write", "parked", "killed")


def create_dig(title, question="", kerala_anchor="", hypothesis="",
               watchlist_id="", priority=2, owner_note="", status="scoping"):
    """Open a new dig thread. Returns the new dig id."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""INSERT INTO digs
               (title, question, kerala_anchor, hypothesis, watchlist_id,
                priority, owner_note, status)
               VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})""",
            (title, question, kerala_anchor, hypothesis, watchlist_id,
             priority, owner_note, status),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            dig_id = cur.fetchone()[0]
        else:
            dig_id = cur.lastrowid
        conn.commit()
        return dig_id
    finally:
        conn.close()


def add_dig_update(dig_id, body, kind="note"):
    """Append an entry to a dig's investigation log. Also bumps digs.updated_at.
    kind ∈ brief|records|finding|rti|kill-test|note|promoted."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO dig_updates (dig_id, kind, body) VALUES ({ph},{ph},{ph})",
            (dig_id, kind, body),
        )
        now = datetime.now(timezone.utc).isoformat()
        cur.execute(f"UPDATE digs SET updated_at = {ph} WHERE id = {ph}", (now, dig_id))
        conn.commit()
    finally:
        conn.close()


def update_dig(dig_id, **kwargs):
    """Patch dig fields (status, priority, next_action_at, hypothesis, …)."""
    kwargs["updated_at"] = datetime.now(timezone.utc).isoformat()
    ph = "%s" if _is_postgres() else "?"
    sets = ", ".join(f"{k} = {ph}" for k in kwargs)
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE digs SET {sets} WHERE id = {ph}", (*kwargs.values(), dig_id))
        conn.commit()
    finally:
        conn.close()


def get_dig(dig_id):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT * FROM digs WHERE id = {ph}", (dig_id,))
        return _fetchone(cur)
    finally:
        conn.close()


def list_digs(include_closed=True, limit=100):
    """All digs, newest activity first. Set include_closed=False to hide
    parked/killed threads."""
    conn = _conn()
    try:
        cur = conn.cursor()
        where = "" if include_closed else "WHERE status NOT IN ('parked','killed') "
        cur.execute(
            f"SELECT * FROM digs {where}ORDER BY updated_at DESC LIMIT "
            + ("%s" if _is_postgres() else "?"),
            (limit,),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def get_dig_updates(dig_id, limit=200):
    """A dig's investigation log, oldest first (reads as a timeline)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"SELECT * FROM dig_updates WHERE dig_id = {ph} ORDER BY id ASC LIMIT {ph}",
            (dig_id, limit),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def get_due_digs(limit=5):
    """Active digs whose next_action_at has passed — the daily auto-advance set.
    Only live statuses; parked/killed/ready-to-write are excluded."""
    conn = _conn()
    try:
        cur = conn.cursor()
        now = datetime.now(timezone.utc).isoformat()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""SELECT * FROM digs
                WHERE status IN ('scoping','records-pending','verifying')
                  AND next_action_at IS NOT NULL AND next_action_at <= {ph}
                ORDER BY priority ASC, next_action_at ASC LIMIT {ph}""",
            (now, limit),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def queue_ingest(url, note=""):
    """Queue a pasted link (article or video) for the pipeline to pick up.

    Writes a pending_topics row (source='ingest') with a [LINK] marker so
    _run_topic_intake fetches the URL's content before triaging. Returns the
    topic id. The result still lands at the human gate — ingestion never
    auto-publishes."""
    label = f"[LINK] {url}"
    if note:
        label += f"\nAngle/note: {note}"
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"INSERT INTO pending_topics (topic, source) VALUES ({ph}, {ph})",
            (label, "ingest"),
        )
        if _is_postgres():
            cur.execute("SELECT lastval()")
            tid = cur.fetchone()[0]
        else:
            tid = cur.lastrowid
        conn.commit()
        return tid
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tier-0 digger (docs/plans/07-tier0-digger.md)
#
# These write ONLY to digger_* tables. Tier 0 is free-tier models running
# unattended, so nothing here touches pending_topics/digs — promotion into the
# live pipeline is a later, reviewed step.
# ---------------------------------------------------------------------------

def start_digger_run(target_key):
    """Open a run row and return its id."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if _is_postgres():
            cur.execute(
                f"INSERT INTO digger_runs (target_key) VALUES ({ph}) RETURNING id",
                (target_key,),
            )
            run_id = cur.fetchone()[0]
        else:
            cur.execute(
                f"INSERT INTO digger_runs (target_key) VALUES ({ph})", (target_key,)
            )
            run_id = cur.lastrowid
        conn.commit()
        return run_id
    finally:
        conn.close()


def finish_digger_run(run_id, ok, docs_fetched=0, candidates_found=0,
                      model_calls=0, error=None):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(
            f"""UPDATE digger_runs
                   SET finished_at = {now}, ok = {ph}, docs_fetched = {ph},
                       candidates_found = {ph}, model_calls = {ph}, error = {ph}
                 WHERE id = {ph}""",
            (bool(ok) if _is_postgres() else int(bool(ok)),
             docs_fetched, candidates_found, model_calls, error, run_id),
        )
        conn.commit()
    finally:
        conn.close()


def digger_seen_titles(target_key, limit=400):
    """Candidate TITLES already recorded for a target.

    Exists because the dataset path deduplicates by title and was checking
    against digger_seen_urls, which returns URLs. Every row of one dataset
    shares a URL, so per-URL dedup would keep only the first anomaly — the
    comment in loop.py says exactly that and the code then called the URL
    function anyway. Nothing matched, so nothing was ever deduplicated.

    Found on 2026-09-14: four findings had been re-recorded eight and nine times
    each, and roughly 35 of the 43 candidates in the queue were copies of the
    same four rows. A reviewer's queue full of a finding they already read is
    how a reviewer stops reading the queue.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""SELECT title FROM digger_candidates
                 WHERE target_key = {ph}
              ORDER BY created_at DESC LIMIT {int(limit)}""", (target_key,))
        return {r[0] for r in cur.fetchall() if r and r[0]}
    finally:
        conn.close()


def store_findings(rows):
    """Persist extracted findings. Returns how many were written.

    No dedup key: the same claim found in two documents is two findings, because
    the SECOND ONE IS THE STORY — an objection the auditor repeats year after
    year is exactly what a single-document reader cannot see, and collapsing
    them here would destroy the signal the corpus exists to expose.
    """
    if not rows:
        return 0
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = ("doc_sha256, source_key, published, claim, excerpt, "
                "amount_cr, category, cause, model")
        vals = ", ".join([ph] * 9)
        for r in rows:
            cur.execute(
                f"INSERT INTO findings ({cols}) VALUES ({vals})",
                (r.get("doc_sha256"), r.get("source_key"), r.get("published"),
                 r.get("claim"), r.get("excerpt") or None, r.get("amount_cr"),
                 r.get("category"), r.get("cause"), r.get("model")))
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def documents_without_findings(limit=None):
    """Corpus documents nothing has read yet. [(sha256, source_key, published, chars)].

    The corpus pass is resumable on this, not on a cursor: it will be
    interrupted — 261 documents of paid extraction is not a run that completes
    first time — and a document already read must cost nothing to skip.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        sql = ("SELECT d.sha256, d.source_key, d.published, d.chars FROM documents d "
               "WHERE NOT EXISTS (SELECT 1 FROM findings f WHERE f.doc_sha256 = d.sha256) "
               "ORDER BY d.chars")
        if limit:
            sql += f" LIMIT {int(limit)}"
        cur.execute(sql)
        return [tuple(r) for r in cur.fetchall()]
    finally:
        conn.close()


def findings_stats():
    """(total, by cause, total crore in 'state' findings)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM findings")
        total = int(cur.fetchone()[0] or 0)
        cur.execute("SELECT cause, count(*) FROM findings GROUP BY cause")
        by_cause = {r[0]: int(r[1]) for r in cur.fetchall()}
        cur.execute("SELECT coalesce(sum(amount_cr),0) FROM findings WHERE cause='state'")
        return total, by_cause, float(cur.fetchone()[0] or 0)
    finally:
        conn.close()


def store_document(sha256, url, text, title=None, source_key=None,
                   published=None, pages=None):
    """Keep a document's full text. Idempotent on the hash.

    Re-reading a document must be free, because the corpus is built by a backfill
    that will be interrupted and resumed — and because the same report is often
    linked from two places.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = "sha256, url, title, source_key, published, pages, chars, text"
        vals = ", ".join([ph] * 8)
        row = (sha256, url, title, source_key, published, pages, len(text or ""), text)
        if _is_postgres():
            cur.execute(f"INSERT INTO documents ({cols}) VALUES ({vals}) "
                        "ON CONFLICT (sha256) DO NOTHING", row)
        else:
            cur.execute(f"INSERT OR IGNORE INTO documents ({cols}) VALUES ({vals})", row)
        conn.commit()
        return sha256
    finally:
        conn.close()


def have_document(sha256):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT 1 FROM documents WHERE sha256 = {ph}", (sha256,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def corpus_stats():
    """(documents, total characters, distinct sources)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*), coalesce(sum(chars),0), "
                    "count(DISTINCT source_key) FROM documents")
        n, c, s = cur.fetchone()
        return int(n or 0), int(c or 0), int(s or 0)
    finally:
        conn.close()


def search_corpus(phrase, limit=20, source_key=None):
    """Documents containing `phrase`. [(sha256, title, source_key, published)].

    LIKE, not a full-text index. The corpus is a few hundred documents; a
    sequential scan answers in well under a second and needs no extension, no
    tsvector column and no reindex step. When it stops being fast enough, that
    is the moment to add one — not before.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        sql = (f"SELECT sha256, title, source_key, published FROM documents "
               f"WHERE text ILIKE {ph}" if _is_postgres() else
               f"SELECT sha256, title, source_key, published FROM documents "
               f"WHERE lower(text) LIKE lower({ph})")
        args = [f"%{phrase}%"]
        if source_key:
            sql += f" AND source_key = {ph}"
            args.append(source_key)
        sql += f" ORDER BY published DESC NULLS LAST LIMIT {int(limit)}" if _is_postgres() \
               else f" ORDER BY published DESC LIMIT {int(limit)}"
        cur.execute(sql, tuple(args))
        return [tuple(r) for r in cur.fetchall()]
    finally:
        conn.close()


def candidates_since(days=2):
    """How many digger candidates were recorded in the last `days`.

    Counts ROWS, which is only meaningful because duplicates were fixed on
    2026-09-14. Before that the queue grew while the digger found nothing new,
    and this number would have read as healthy throughout.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        since = ("NOW() - INTERVAL '%d days'" % int(days) if _is_postgres()
                 else "datetime('now', '-%d days')" % int(days))
        cur.execute(f"SELECT count(*) FROM digger_candidates WHERE created_at > {since}")
        return int(cur.fetchone()[0] or 0)
    finally:
        conn.close()


def reel_queue_state():
    """(ready, held, last_posted_at) — what the reel pipeline looks like now."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT status, count(*) FROM reels GROUP BY status")
        counts = {r[0]: int(r[1]) for r in cur.fetchall()}
        cur.execute("SELECT max(posted_at) FROM reels WHERE status = 'posted'")
        last = cur.fetchone()[0]
        if last is not None and getattr(last, "tzinfo", None) is None:
            from datetime import timezone as _tz
            last = last.replace(tzinfo=_tz.utc)
        return counts.get("ready", 0), counts.get("held", 0), last
    finally:
        conn.close()


def archive_state():
    """(documents held, documents recorded but never collected)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM archived_docs")
        held = int(cur.fetchone()[0] or 0)
        cur.execute("SELECT count(*) FROM archived_docs WHERE pulled_at IS NULL")
        return held, int(cur.fetchone()[0] or 0)
    finally:
        conn.close()


def referred_targets(days=7):
    """Targets whose documents are all too long for the digger to read.

    {key: (runs, docs)}. These are NOT broken sources — they are the opposite:
    the documents are so substantial the digger's window only reaches the cover.
    Telling a reviewer to "check index_url and link_pattern" for these sends
    them to fix something that is already correct, which is worse than silence
    because it wastes the one thing a health digest is spending: attention.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        since = ("NOW() - INTERVAL '%d days'" % int(days) if _is_postgres()
                 else "datetime('now', '-%d days')" % int(days))
        cur.execute(
            f"""SELECT target_key, count(*), coalesce(sum(docs_fetched),0)
                  FROM digger_runs
                 WHERE started_at > {since} AND target_key IS NOT NULL
                   AND coalesce(model_calls, 0) = 0
                   AND coalesce(docs_fetched, 0) > 0
              GROUP BY target_key""")
        return {r[0]: (int(r[1]), int(r[2])) for r in cur.fetchall()}
    finally:
        conn.close()


def corpus_held_by_source():
    """{source_key: documents held in the corpus}.

    The digger is a detector: once a report is archived and handed to the
    corpus reader it reports "fetched nothing new" run after run. That is a
    source that has been fully collected, not a broken one. On 2026-10-13 26 of
    27 targets flagged BROKEN had 2-13 reports already held; only
    lok-sabha-questions-and-answers (0 held) was genuinely barren.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT source_key, count(*) FROM documents "
                    "WHERE source_key IS NOT NULL GROUP BY source_key")
        return {r[0]: int(r[1]) for r in cur.fetchall()}
    except Exception:                                       # noqa: BLE001
        return {}
    finally:
        conn.close()


def barren_targets(min_runs=5, days=7):
    """Targets that have run repeatedly and never found anything.

    [(key, runs, docs_fetched)], worst first.

    A digger target fails SILENTLY. It fetches, the extractor reads, nothing is
    grounded, the cycle logs "0 candidate(s)" and sleeps — which is also exactly
    what a healthy target on a quiet day looks like. Over a week the difference
    is unmistakable and nobody is reading a week of logs.

    Found on 2026-09-14 by asking this question by hand: four of nine targets
    had produced ZERO candidates in every run they had ever made. cag-reports
    was pointed at cag.gov.in/en/audit-report, whose PDFs are the whistleblower
    policy and a training compendium; cag-press-releases had no link_pattern at
    all and was reading the "About the CAG of India" page once an hour.

    Distinguishing "no news" from "broken" is the whole value: a target with
    docs_fetched > 0 and no candidates is reading the wrong documents, which is
    a different fix from one that cannot fetch at all.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        since = ("NOW() - INTERVAL '%d days'" % int(days) if _is_postgres()
                 else "datetime('now', '-%d days')" % int(days))
        cur.execute(
            f"""SELECT target_key, count(*) AS runs,
                       coalesce(sum(docs_fetched), 0) AS docs
                  FROM digger_runs
                 WHERE started_at > {since} AND target_key IS NOT NULL
              GROUP BY target_key
                HAVING count(*) >= {ph}
                   AND coalesce(sum(candidates_found), 0) = 0
              ORDER BY runs DESC""",
            (int(min_runs),))
        return [(r[0], r[1], r[2]) for r in cur.fetchall()]
    finally:
        conn.close()


def record_archived_doc(sha256, url, final_url=None, content_type=None,
                        byte_size=None, fetched_at=None, ocr_used=False,
                        wayback_url=None, pulled_at=None):
    """Record one document we hold a copy of. Idempotent on the hash.

    An UPSERT rather than an insert because the same document legitimately
    arrives twice — two URLs serving one PDF, or a re-pull after a crash between
    storing the bytes and writing this row. Re-pulling must be free, or the
    recovery path becomes a reason not to run the puller.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = ("sha256, url, final_url, content_type, byte_size, fetched_at, "
                "ocr_used, wayback_url, pulled_at")
        vals = ", ".join([ph] * 9)
        row = (sha256, url, final_url, content_type, byte_size, fetched_at,
               bool(ocr_used) if _is_postgres() else int(bool(ocr_used)),
               wayback_url, pulled_at)
        # Keep a wayback_url we already have if this pass could not get one —
        # the save endpoint times out often, and losing a good snapshot URL to a
        # later failed lookup would be a silent downgrade of the citation.
        cur.execute(
            f"INSERT INTO archived_docs ({cols}) VALUES ({vals}) "
            "ON CONFLICT (sha256) DO UPDATE SET "
            "  wayback_url = COALESCE(EXCLUDED.wayback_url, archived_docs.wayback_url), "
            "  pulled_at   = COALESCE(EXCLUDED.pulled_at, archived_docs.pulled_at)",
            row)
        conn.commit()
        return sha256
    finally:
        conn.close()


def record_digger_candidate(target_key, title, finding, source_url, excerpt,
                            model_a=None, model_b=None, answer_a=None,
                            answer_b=None, agreement="single", fetched_at=None,
                            doc_sha256=None):
    """Persist one lead. `source_url` is NOT NULL by design — a candidate that
    cannot point at the document it came from is exactly the ungrounded output
    this tier exists to avoid."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = ("target_key, title, finding, source_url, excerpt, model_a, "
                "model_b, answer_a, answer_b, agreement, fetched_at, doc_sha256")
        vals = ", ".join([ph] * 12)
        if _is_postgres():
            cur.execute(
                f"INSERT INTO digger_candidates ({cols}) VALUES ({vals}) RETURNING id",
                (target_key, title, finding, source_url, excerpt, model_a,
                 model_b, answer_a, answer_b, agreement, fetched_at, doc_sha256),
            )
            cand_id = cur.fetchone()[0]
        else:
            cur.execute(
                f"INSERT INTO digger_candidates ({cols}) VALUES ({vals})",
                (target_key, title, finding, source_url, excerpt, model_a,
                 model_b, answer_a, answer_b, agreement, fetched_at, doc_sha256),
            )
            cand_id = cur.lastrowid
        conn.commit()
        return cand_id
    finally:
        conn.close()


def digger_seen_urls(target_key, limit=200):
    """URLs already recorded for a target — cheap dedup so a rotating loop does
    not re-report the same document every cycle."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""SELECT source_url FROM digger_candidates
                 WHERE target_key = {ph}
                 ORDER BY id DESC LIMIT {ph}""",
            (target_key, limit),
        )
        return {r["source_url"] for r in _fetchall(cur)}
    finally:
        conn.close()


def digger_candidates(status="new", limit=50):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""SELECT * FROM digger_candidates WHERE status = {ph}
                 ORDER BY id DESC LIMIT {ph}""",
            (status, limit),
        )
        return _fetchall(cur)
    finally:
        conn.close()


def propose_digger_target(key, name, index_url, brief, link_pattern=None,
                          proposed_by="scout", **validation):
    """Record a candidate record-source. Always lands as 'proposed' — the scout
    nominates, a human activates (same rule source-scout already follows for
    media sources)."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = ("key, name, index_url, link_pattern, brief, proposed_by, "
                "robots_ok, fetch_ok, doc_links, sample_url, doc_format, "
                "validation_error, validated_at")
        vals = ", ".join([ph] * 13)
        conflict = ("ON CONFLICT (key) DO NOTHING" if _is_postgres()
                    else "")
        verb = "INSERT INTO" if _is_postgres() else "INSERT OR IGNORE INTO"
        robots_ok = validation.get("robots_ok")
        fetch_ok = validation.get("fetch_ok")
        if not _is_postgres():
            robots_ok = None if robots_ok is None else int(bool(robots_ok))
            fetch_ok = None if fetch_ok is None else int(bool(fetch_ok))
        cur.execute(
            f"{verb} digger_targets ({cols}) VALUES ({vals}) {conflict}",
            (key, name, index_url, link_pattern, brief, proposed_by,
             robots_ok, fetch_ok, validation.get("doc_links"),
             validation.get("sample_url"), validation.get("doc_format"),
             validation.get("validation_error"), validation.get("validated_at")),
        )
        conn.commit()
    finally:
        conn.close()


def digger_targets(status=None):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if status:
            cur.execute(f"SELECT * FROM digger_targets WHERE status = {ph} ORDER BY id", (status,))
        else:
            cur.execute("SELECT * FROM digger_targets ORDER BY id")
        return _fetchall(cur)
    finally:
        conn.close()


def set_digger_target_status(key, status, decided_by="owner"):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(
            f"""UPDATE digger_targets SET status = {ph}, decided_by = {ph},
                   decided_at = {now} WHERE key = {ph}""",
            (status, decided_by, key),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def save_rti(authority, subject, body, gap_claim=None):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = "authority, subject, body, gap_claim"
        vals = ", ".join([ph] * 4)
        if _is_postgres():
            cur.execute(f"INSERT INTO rti_requests ({cols}) VALUES ({vals}) RETURNING id",
                        (authority, subject, body, gap_claim))
            rid = cur.fetchone()[0]
        else:
            cur.execute(f"INSERT INTO rti_requests ({cols}) VALUES ({vals})",
                        (authority, subject, body, gap_claim))
            rid = cur.lastrowid
        conn.commit()
        return rid
    finally:
        conn.close()


def mark_rti_filed(rti_id, filed_on, reply_by):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""UPDATE rti_requests SET status = 'filed', filed_on = {ph},
                   reply_by = {ph} WHERE id = {ph}""",
            (filed_on, reply_by, rti_id))
        conn.commit()
    finally:
        conn.close()


def close_rti(rti_id, status, exemption_cited=None, outcome_note=None,
              lead_flagged=False):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        flag = bool(lead_flagged) if _is_postgres() else int(bool(lead_flagged))
        cur.execute(
            f"""UPDATE rti_requests SET status = {ph}, exemption_cited = {ph},
                   outcome_note = {ph}, lead_flagged = {ph} WHERE id = {ph}""",
            (status, exemption_cited, outcome_note, flag, rti_id))
        conn.commit()
    finally:
        conn.close()


def rti_requests(status=None):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if status:
            cur.execute(f"SELECT * FROM rti_requests WHERE status = {ph} ORDER BY id", (status,))
        else:
            cur.execute("SELECT * FROM rti_requests ORDER BY id")
        return _fetchall(cur)
    finally:
        conn.close()


def rti_overdue(now_iso):
    """Filed requests past their reply deadline — deemed refusals waiting to be
    recognised as such. Silence is appealable and is itself a lead; leaving
    these as 'filed' forever is how that gets missed."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(
            f"""SELECT * FROM rti_requests WHERE status = 'filed'
                 AND reply_by IS NOT NULL AND reply_by < {ph} ORDER BY reply_by""",
            (now_iso,))
        return _fetchall(cur)
    finally:
        conn.close()


def set_digger_candidate_status(candidate_id, status):
    """new -> promoted | held | rejected, after the batched review."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE digger_candidates SET status = {ph} WHERE id = {ph}",
                    (status, candidate_id))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def queue_longform(run_id, title, reason, reel_seconds=None):
    """Record that a story outgrew the reel format. Idempotent per run."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT id FROM longform_queue WHERE run_id = {ph}", (run_id,))
        if cur.fetchone():
            return None
        cur.execute(
            f"""INSERT INTO longform_queue (run_id, title, reason, reel_seconds)
                VALUES ({ph}, {ph}, {ph}, {ph})""",
            (run_id, title, reason, reel_seconds))
        conn.commit()
        return cur.lastrowid if not _is_postgres() else True
    finally:
        conn.close()


def longform_queue(status="queued"):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT * FROM longform_queue WHERE status = {ph} ORDER BY queued_at",
                    (status,))
        return _fetchall(cur)
    finally:
        conn.close()


def set_longform_status(queue_id, status):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        now = "NOW()" if _is_postgres() else "datetime('now')"
        cur.execute(f"UPDATE longform_queue SET status = {ph}, decided_at = {now} "
                    f"WHERE id = {ph}", (status, queue_id))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def longform_item(queue_id):
    """One queue row, or None. The renderer and both review gates need to read
    an item by id — every other accessor here selects by status."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT * FROM longform_queue WHERE id = {ph}", (queue_id,))
        rows = _fetchall(cur)
        return rows[0] if rows else None
    finally:
        conn.close()


def set_longform_artifact(queue_id, script_path=None, video_path=None,
                          youtube_video_id=None, script_text=None):
    """Record where the script or the video landed.

    Deliberately separate from set_longform_status: the file must be on disk
    BEFORE the state says it is, or a crash between the two leaves an item
    marked `rendered` with nothing to watch.
    """
    sets, vals = [], []
    ph = "%s" if _is_postgres() else "?"
    if script_path is not None:
        sets.append(f"script_path = {ph}")
        vals.append(str(script_path))
    if video_path is not None:
        sets.append(f"video_path = {ph}")
        vals.append(str(video_path))
    if youtube_video_id is not None:
        sets.append(f"youtube_video_id = {ph}")
        vals.append(str(youtube_video_id))
    if script_text is not None:
        sets.append(f"script_text = {ph}")
        vals.append(str(script_text))
    if not sets:
        return 0
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE longform_queue SET {', '.join(sets)} WHERE id = {ph}",
                    (*vals, queue_id))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


# ── The scout's verify job ──────────────────────────────────────────────────
#
# barren_targets() answers "which sources have found nothing lately". These
# record and read the scout's own checks, so a dead source is a row with a date
# on it rather than an inference from a week of logs.

def record_source_check(target_key, verdict, robots_ok=None, fetch_ok=None,
                        doc_links=None, detail=None):
    """One check of one source. `verdict`: ok | barren | unreachable | refused."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        if not _is_postgres():
            robots_ok = None if robots_ok is None else int(bool(robots_ok))
            fetch_ok = None if fetch_ok is None else int(bool(fetch_ok))
        cur.execute(
            f"""INSERT INTO source_checks
                (target_key, verdict, robots_ok, fetch_ok, doc_links, detail)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
            (target_key, verdict, robots_ok, fetch_ok, doc_links,
             (detail or "")[:1000] or None))
        conn.commit()
        return cur.lastrowid if not _is_postgres() else None
    finally:
        conn.close()


def source_checks(target_key=None, limit=200):
    """Recent checks, newest first."""
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        where, params = "", []
        if target_key:
            where = f"WHERE target_key = {ph}"
            params.append(target_key)
        cur.execute(
            f"""SELECT id, target_key, checked_at, robots_ok, fetch_ok,
                       doc_links, verdict, detail
                  FROM source_checks {where}
              ORDER BY checked_at DESC, id DESC LIMIT {int(limit)}""",
            tuple(params))
        return _fetchall(cur)
    finally:
        conn.close()


def source_health():
    """Latest verdict per source, worst first.

    'Worst' is ordered by consequence, not alphabetically: unreachable before
    barren before refused before ok. A refused source is LAST among the
    non-ok ones on purpose — robots.txt saying no is an answer to respect, not
    a fault to fix, and sorting it beside a broken fetch invites someone to
    'fix' it."""
    order = {"unreachable": 0, "barren": 1, "refused": 2, "ok": 3}
    rows, seen = [], set()
    for r in source_checks(limit=2000):
        if r["target_key"] in seen:
            continue
        seen.add(r["target_key"])
        rows.append(r)
    rows.sort(key=lambda r: (order.get(r["verdict"], 9), r["target_key"]))
    return rows


# ── The synthesise tier ─────────────────────────────────────────────────────

def store_synthesis(kind, claim, evidence_ids, jurisdiction=None, entities=None,
                    years=None, category=None, amount_cr=None, peer_count=None,
                    fingerprint=None):
    """Record one cross-document finding. Refuses one with no evidence.

    A synthesis that cannot name the findings it rests on is an opinion, and an
    opinion in this table would be indistinguishable at read time from a claim
    backed by twelve quoted documents."""
    if not evidence_ids:
        raise ValueError("a synthesis must cite the findings it rests on")
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cols = ("kind, jurisdiction, entities, years, category, claim, "
                "evidence, amount_cr, peer_count, fingerprint")
        vals = ", ".join([ph] * 10)
        params = (kind, jurisdiction, json.dumps(list(entities or [])),
                  json.dumps(list(years or [])), category, claim,
                  json.dumps([int(i) for i in evidence_ids]), amount_cr,
                  peer_count, fingerprint)
        if _is_postgres():
            cur.execute(
                f"""INSERT INTO syntheses ({cols}) VALUES ({vals})
                    ON CONFLICT (fingerprint) DO UPDATE SET
                        claim = EXCLUDED.claim, evidence = EXCLUDED.evidence,
                        amount_cr = EXCLUDED.amount_cr,
                        peer_count = EXCLUDED.peer_count,
                        entities = EXCLUDED.entities, years = EXCLUDED.years
                    RETURNING id""", params)
            row = cur.fetchone()
            conn.commit()
            return row[0] if row else None
        cur.execute(f"INSERT OR REPLACE INTO syntheses ({cols}) VALUES ({vals})",
                    params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def syntheses(status=None, kind=None, limit=200):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        where, params = [], []
        if status:
            where.append(f"status = {ph}")
            params.append(status)
        if kind:
            where.append(f"kind = {ph}")
            params.append(kind)
        sql = "SELECT * FROM syntheses"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY coalesce(amount_cr, 0) DESC, id DESC LIMIT {int(limit)}"
        cur.execute(sql, tuple(params))
        rows = _fetchall(cur)
        for r in rows:
            for col in ("entities", "years", "evidence"):
                try:
                    r[col] = json.loads(r.get(col) or "[]")
                except (TypeError, ValueError):
                    r[col] = []
        return rows
    finally:
        conn.close()


def set_synthesis_status(synthesis_id, status):
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"UPDATE syntheses SET status = {ph} WHERE id = {ph}",
                    (status, synthesis_id))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def state_findings(limit=20000):
    """Findings the synthesise tier is allowed to read.

    `cause = 'state'` ONLY, and that filter lives here rather than in the
    caller so no future detector can forget it. Karnataka's 97,814 crore of
    flood damage sits in this corpus looking exactly like a governance failure:
    an enormous number, in an audit report, next to the word 'loss'. A
    cross-year pattern built out of monsoons would be confidently, repeatedly
    wrong, and it would be wrong in public."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""SELECT id, doc_sha256, source_key, published, claim, excerpt,
                       amount_cr, category, cause, status
                  FROM findings
                 WHERE cause = 'state'
              ORDER BY source_key, published LIMIT {int(limit)}""")
        return _fetchall(cur)
    finally:
        conn.close()


def corpus_coverage():
    """[(source_key, published, docs, chars)] — what the corpus actually holds.

    Two consumers, and the second is the non-obvious one. The surface needs it
    for freshness. `no_follow_through` needs it to tell 'the objection was never
    raised again' from 'we never read a later report', which are opposite
    conclusions from the same absence."""
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT source_key, published, count(*) AS docs,
                      coalesce(sum(chars), 0) AS chars, max(read_at) AS last_read
                 FROM documents
                WHERE source_key IS NOT NULL
             GROUP BY source_key, published
             ORDER BY source_key, published""")
        return _fetchall(cur)
    finally:
        conn.close()


def document_text(sha256):
    """One corpus document's full text, or None.

    The corpus pass reads documents_without_findings() (which deliberately does
    NOT select `text` — a 561,598-character report per row makes a listing
    query unusable) and then fetches the text of the one it is reading.
    """
    conn = _conn()
    try:
        cur = conn.cursor()
        ph = "%s" if _is_postgres() else "?"
        cur.execute(f"SELECT sha256, url, title, source_key, published, chars, text "
                    f"FROM documents WHERE sha256 = {ph}", (sha256,))
        return _fetchone(cur)
    finally:
        conn.close()
