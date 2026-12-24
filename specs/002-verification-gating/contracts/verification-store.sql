-- Verification evidence store: .factory/verification.db
-- Owned by spec 002. Same operational pattern as the 001 usage ledger:
-- WAL mode, busy_timeout=5000, one connection per activity invocation,
-- single-INSERT/UPSERT transactions, single designated worker host.
-- This DDL is the documented direct-SQL surface (queryable by operators,
-- BI tools, and any future operations UI).

PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);
-- seeded with 1 on bootstrap

CREATE TABLE IF NOT EXISTS verification_results (
    id                INTEGER PRIMARY KEY,
    epic_id           TEXT    NOT NULL CHECK (epic_id <> ''),
    node_id           TEXT    NOT NULL CHECK (node_id <> ''),
    attempt           INTEGER NOT NULL CHECK (attempt >= 1),
    form              TEXT    NOT NULL CHECK (form IN ('PHASE', 'NODE')),
    verdict           TEXT    NOT NULL CHECK (verdict IN ('PASS', 'FAIL')),
    -- evidence bundles (JSON text, schemas in data-model.md)
    gate_results      TEXT    NOT NULL,   -- JSON: list[GateResult]
    output_check      TEXT    NOT NULL,   -- JSON: OutputCheck
    judge_verdict     TEXT,               -- JSON: JudgeVerdict | NULL (gates failed / no scenarios)
    -- flags
    judge_unavailable INTEGER NOT NULL DEFAULT 0 CHECK (judge_unavailable IN (0, 1)),
    criteria_drift    INTEGER NOT NULL DEFAULT 0 CHECK (criteria_drift IN (0, 1)),
    criteria_sha256   TEXT    NOT NULL,   -- dispatch-snapshot hash (FR-010)
    spec_ref          TEXT    NOT NULL CHECK (spec_ref <> ''),
    started_at        TEXT    NOT NULL,   -- ISO-8601 UTC
    finished_at       TEXT    NOT NULL,
    -- 035-US1: non-NULL for externally-completed work, otherwise NULL.
    provenance        TEXT,
    -- 023-US4: resolved loop configuration, carried with every verdict (FR-010).
    -- NULL for rows written before this feature; additive, never backfilled.
    loop_digest       TEXT,
    loop_summary      TEXT,
    -- 118-US2: the base the node's worktree was pinned to, so a verdict names
    -- what it was measured against (FR-006). NULL for rows written before this
    -- feature, read back as `UNKNOWN_BASE_REF`; additive, never backfilled.
    base_ref          TEXT,
    -- 116-US3: the judge findings this attempt did not charge the node for, and
    -- the recorded gate each one contradicted (JSON: list[GateContradiction]).
    -- NULL for rows written before this feature, read back as the empty tuple;
    -- additive, never backfilled. Without it a PASS composed over a judge that
    -- returned FAIL reads, on the row alone, as a composer that ignored its
    -- judge.
    gate_contradictions TEXT,
    -- 117-US1: the interpreter run that produced this attempt, and part of the
    -- upsert key. Last in the table because a store written before it gets the
    -- column appended, and a migrated store must have the same column order as
    -- a fresh one. NOT NULL with a reserved default rather than nullable: a
    -- NULL here is distinct from every other NULL in a UNIQUE index, which
    -- would key every unnamed row on itself and disable the idempotence below.
    dispatch          TEXT    NOT NULL DEFAULT '<unknown>' CHECK (dispatch <> ''),
    -- 117-US2: who built this attempt — the persona the rung selected, the alias
    -- it was dispatched under and the credential path it ran through (FR-005).
    -- Filled from the routing that dispatched the attempt, never re-derived from
    -- the persona at write time: the debugger rung relabels the persona without
    -- re-resolving the alias (FR-006). NULL for rows written before these
    -- columns, read back as `UNKNOWN_BUILDER`; additive, never backfilled.
    -- After `dispatch` because ALTER TABLE ADD COLUMN appends and a migrated
    -- store must have the same column order as a fresh one.
    persona           TEXT,
    model_alias       TEXT,
    route             TEXT,
    -- What the judge did with this attempt, in one word. `judge_unavailable` = 0
    -- alone means "it answered" or "it was never asked", so a query for coverage
    -- reads this instead. NOT_REACHED: the gates or the output check failed
    -- first, the story has no scenarios, or the loop excludes the judge, so a
    -- PASS row can carry it. Derived from the two facts it reads, so it cannot
    -- disagree with them and older rows need no backfill. Never written, and
    -- hidden from `PRAGMA table_info`.
    judge_status      TEXT GENERATED ALWAYS AS (
        CASE WHEN judge_unavailable = 1 THEN 'UNAVAILABLE'
             WHEN judge_verdict IS NULL THEN 'NOT_REACHED'
             ELSE 'SCORED' END
    ) VIRTUAL,
    UNIQUE (epic_id, node_id, attempt, form, dispatch)   -- upsert key (record_verification)
);

CREATE INDEX IF NOT EXISTS idx_vr_epic    ON verification_results (epic_id);
CREATE INDEX IF NOT EXISTS idx_vr_node    ON verification_results (epic_id, node_id);
CREATE INDEX IF NOT EXISTS idx_vr_specref ON verification_results (spec_ref);
CREATE INDEX IF NOT EXISTS idx_vr_verdict ON verification_results (verdict);

CREATE TABLE IF NOT EXISTS escalations (
    escalation_id  TEXT PRIMARY KEY,       -- 12-hex token (callback_data key)
    workflow_id    TEXT NOT NULL,
    epic_id        TEXT NOT NULL,
    node_id        TEXT NOT NULL,
    choices        TEXT NOT NULL,          -- JSON: list[EscalationChoice]
    history_summary TEXT NOT NULL,         -- full failure history (SC-005)
    delivered      INTEGER NOT NULL DEFAULT 0 CHECK (delivered IN (0, 1)),
    sent_at        TEXT NOT NULL,
    expires_at     TEXT NOT NULL,          -- sent_at + 1h
    resolution     TEXT CHECK (resolution IN ('RETRY', 'KILL', 'PAUSE_EPIC', 'KILL_EPIC', 'EXPIRED')),
    resolved_at    TEXT,
    resolved_via   TEXT CHECK (resolved_via IN ('BUTTON', 'TIMEOUT')),
    -- 041-US2 (schema 3): the failing merge-queue checks the escalation was
    -- raised over (JSON: list[CheckFailure]). Last in the table because stores
    -- written before this version get it via ALTER TABLE ADD COLUMN, which
    -- appends; a migrated store and a fresh one must agree column for column.
    check_evidence TEXT NOT NULL DEFAULT '[]',
    -- 095-US2 (schema 9): the fail-safe default applied on silence, which varies
    -- with the escalation's cause. NULL means the ordinary default (KILL); an
    -- authentication escalation records PAUSE_EPIC here.
    default_choice TEXT,
    -- 126-US3 (schema 13): the stale ref blocking this node when the escalation
    -- is for a non-fast-forward push refusal (JSON: RefConflictInfo). NULL for
    -- every other escalation, which renders exactly as it did before this field.
    ref_conflict TEXT,
    -- Schema 15: the message that paged the operator, and when its buttons were
    -- taken away. message_id is NULL until a transport that can edit its
    -- messages delivers one; retired_at is NULL while that message may still
    -- show buttons.
    message_id INTEGER,
    retired_at TEXT,
    CHECK ((resolution IS NULL) = (resolved_at IS NULL))
);

CREATE INDEX IF NOT EXISTS idx_esc_pending ON escalations (resolution) WHERE resolution IS NULL;
CREATE INDEX IF NOT EXISTS idx_esc_node    ON escalations (epic_id, node_id);

-- 008-US1: a sibling to escalations for operator questions. The escalations
-- CHECK constraints cannot hold a free-text answer, which is the whole reason
-- this table exists. message_id is the Telegram message id the send returned
-- (the reply-routing key, FR-008); NULL until delivered. resolution is
-- ANSWERED/EXPIRED; NULL while the node is parked WAITING_OPERATOR.
CREATE TABLE IF NOT EXISTS questions (
    question_id    TEXT PRIMARY KEY,
    workflow_id    TEXT NOT NULL,
    epic_id        TEXT NOT NULL,
    node_id        TEXT NOT NULL,
    attempt        INTEGER NOT NULL CHECK (attempt >= 1),
    question_text  TEXT NOT NULL,
    message_id     INTEGER,
    sent_at        TEXT NOT NULL,
    expires_at     TEXT NOT NULL,
    resolution     TEXT CHECK (resolution IN ('ANSWERED', 'EXPIRED')),
    answer_text    TEXT,
    resolved_at    TEXT,
    CHECK ((resolution IS NULL) = (resolved_at IS NULL)),
    CHECK ((answer_text IS NULL OR resolution = 'ANSWERED'))
);

CREATE INDEX IF NOT EXISTS idx_q_pending ON questions (resolution) WHERE resolution IS NULL;
CREATE INDEX IF NOT EXISTS idx_q_node    ON questions (epic_id, node_id);

-- 035-US1: every external-completion signal the workflow receives, accepted or
-- refused. The signal is buffered by the workflow and validated at the ladder
-- decision point, so this log records what happened rather than what was sent.
CREATE TABLE IF NOT EXISTS external_completion_signals (
    id          INTEGER PRIMARY KEY,
    epic_id     TEXT    NOT NULL CHECK (epic_id <> ''),
    node_id     TEXT    NOT NULL CHECK (node_id <> ''),
    branch      TEXT    NOT NULL CHECK (branch <> ''),
    provenance  TEXT    NOT NULL CHECK (provenance <> ''),
    accepted    INTEGER NOT NULL DEFAULT 0 CHECK (accepted IN (0, 1)),
    reason      TEXT,
    recorded_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_extcomp_epic_node ON external_completion_signals (epic_id, node_id);

-- 035-US3: a durable counter of accepted external completions. Keyed by the
-- completion identity (epic, node, branch, provenance) so a repeat signal is
-- recorded once, not twice — the count is evidence of a trend, and a
-- double-count would invent one.
CREATE TABLE IF NOT EXISTS external_completion_counts (
    epic_id     TEXT    NOT NULL CHECK (epic_id <> ''),
    node_id     TEXT    NOT NULL CHECK (node_id <> ''),
    branch      TEXT    NOT NULL CHECK (branch <> ''),
    provenance  TEXT    NOT NULL CHECK (provenance <> ''),
    recorded_at TEXT    NOT NULL,
    PRIMARY KEY (epic_id, node_id, branch, provenance)
);

CREATE INDEX IF NOT EXISTS idx_extcomp_counts_epic ON external_completion_counts (epic_id);

-- Canonical queries -----------------------------------------------------------

-- Failure history for one node (retry prompts, escalation summaries, SC-005):
--   SELECT attempt, form, verdict, gate_results, judge_verdict, criteria_drift
--   FROM verification_results
--   WHERE epic_id = :epic AND node_id = :node
--   ORDER BY attempt, form;

-- Verification health by epic:
--   SELECT epic_id,
--          COUNT(*)                                        AS verifications,
--          SUM(verdict = 'PASS')                           AS passed,
--          SUM(judge_unavailable)                          AS judge_unavailable,
--          SUM(criteria_drift)                             AS drifted
--   FROM verification_results GROUP BY epic_id;

-- Judge coverage by epic (`judge_unavailable = 0` would count every gate failure
-- as a judged story):
--   SELECT epic_id, judge_status, COUNT(*) AS attempts
--   FROM verification_results GROUP BY epic_id, judge_status;

-- Retry pressure by spec ref (pairs with 001's per-spec-ref cost rollup):
--   SELECT spec_ref, MAX(attempt) AS attempts, MAX(verdict = 'FAIL') AS ever_failed
--   FROM verification_results GROUP BY spec_ref;
-- (MAX over the failing predicate, not MIN over the passing one: MIN(verdict =
--  'PASS') is 0 exactly when something failed, which reads as the opposite of
--  the column it names.)

-- Pending escalations (bridge service + operator visibility):
--   SELECT escalation_id, epic_id, node_id, expires_at
--   FROM escalations WHERE resolution IS NULL;
