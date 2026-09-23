# Implementation Plan: Context storage and Hindsight

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 192-US1 | Scoped context and visible history remain retrievable |
| US2 | 192-US2 | Hindsight retains and recalls context with honest scope and outcomes |
| US3 | Corrective 205-US3 approved 2026-09-22; split approved 2026-09-23 | Scoped context and local history boundaries are enforced |
| US4 | Corrective 205-US4 split approved 2026-09-23 | Hindsight polling and sync boundaries are enforced |

Required landed packages:

- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Architecture and exact ownership

Keep the official native CLI as the terminal UI. A small host-owned session
process holds its PTY/process group and serves local authenticated attachment;
the terminal client transports bytes and resize events. It renders no chat UI,
implements no terminal emulator and opens no browser terminal. Closing that
transport is not closing the authorized work (D43).162 remains the durable
host authority; one native session has one generation and at most one input
writer. No tmux/new package/service dependency is needed: use Python stdlib PTY/
socket/process primitives on the already-supported Linux factory host.

Memory/history, native control and current authority remain distinct. An owned
session can execute only its authorized task. A reconstructed brief does not
re-grant an old action. A provider's private native state is never migrated
across providers;197 later starts a fresh provider-local session from the brief.

| Story | Checked reference or prerequisite | Owned implementation writes |
| --- | --- | --- |
| US1 |195 runtime binding; attestation immutable-identity patterns; D34 context contract | New `factory/operator/__init__.py`, `context_models.py`, `context_store.py`, `brief.py`; unique storage tests |
| US2 | `ControlPlaneConfig.Memory` and `_read_memory` in `factory/controlplane/config.py`; `MemoryProbe.gather` in `factory/controlplane/verify.py` proves only health; fetched Hindsight OpenAPI0.10.0 | New `factory/operator/memory.py`, `memory_sync.py`; additive operator scope config in `factory/controlplane/config.py` and existing serializer/resolver; unique memory tests |
| US3 | Physically landed US1/US2 trees and the five local independent controls | Correct `context_models.py`, `context_store.py`, `brief.py` and focused context tests; add `tests/test_205_us3_boundaries.py` plus compact proof |
| US4 | Landed US3 local boundary and four remote independent controls | Correct `memory.py`, `memory_sync.py` and focused memory tests; add `tests/test_205_us4_memory_boundaries.py` plus compact proof |

## US1: local records, history and compact brief

Use a dedicated versioned SQLite context store under the selected runtime's
private operator-state root, separate from 124's prunable event journal. Local
read-only commands never initialize it. State directory permissions0700 and
files0600; do not expose it through the ordinary LAN page as arbitrary files.

Records:
- `OperatorIdentity`: explicit stable user identity and configured personal-bank
  binding, shared deliberately across hosts; never inferred from username/cwd.
- `ProjectIdentity`: stable configured project id plus canonical target/runtime
  reference; same folder basename is not identity.
- `SessionIdentity`: host/boot, operator/project, Ergane session UUID, native
  provider/id, owner generation and authorized task reference.
- `VisibleMessage`: stable source id/sequence, user or visible assistant role,
  content chunks, provenance, source completeness and capture status. No hidden
  analysis/reasoning/tool secrets are accepted as assistant conversation.
- `ContextRevision`: logical key, immutable revision id, parent revisions,
  scope, kind (explicit decision/verified fact/tentative lesson/preference),
  text, evidence references, verification label and source identity.
- `DeletionTombstone`: content-free identity/generation covering selected
  conversation and derived managed context; acknowledgement by managed stores.
- `WorkingBrief`: derived current source pointers, task, relevant preference/
  project context revisions, live facts with freshness, authority references,
  pending pauses/decisions and capability receipts. Never the whole transcript.

Visible history has no age expiry. Capture streams into chunks of at most16KiB;
paged retrieval caps100 messages/256KiB. Initial brief cap32KiB, with explicit
omitted/truncated sections and pointers to focused history. Scope/correction/
authority headers cannot be truncated away to make room for prose. Do not
summarize by calling a model on every message; deterministic indexing plus
bounded authorized summarization at meaningful checkpoints is sufficient.
Retain full captured visible text in local chunks until deletion; read limits
do not justify silently dropping it. Disk exhaustion marks capture unsaved,
notifies the owner and holds further operator-agent work until resolved or an
explicit scoped operator decision. Native history is corroboration, not proof
that the managed copy was retained.

Corrections append revisions. Concurrent incomparable heads are a visible
conflict; host clock order is not authority. A brief must not select whichever
revision arrived last. Explicit deletion first persists a tombstone, removes
local managed content, cancels queued retains, then reconciles remote deletion.
Keep only the minimum non-content tombstone to prevent resurrection. Do not
delete separate factory evidence, provider-managed native history or backups by
implication; show local/remote/provider coverage distinctly.

## US2: real Hindsight API, bounded sync and scope

Use approved httpx against the existing declared memory URL and credential
reference; never add the current desktop connector as a packaged dependency.
Extend control-plane configuration with explicit operator/project ids and
personal/project bank references. Preserve omitted/default legacy configs.
No automatic service installation, login, credential mutation or global bank
creation. Missing initial scope configuration produces a precise setup receipt;
new bank provisioning remains an explicit setup operation.

Qualify the configured service against the fetched REST contract before claiming
support. Baseline schema0.10.0 exposes:
- POST `/v1/default/banks/{bank_id}/memories/recall`;
- POST `/v1/default/banks/{bank_id}/memories` with async=true and client UUID
  `operation_id`;
- GET `.../operations/{operation_id}`;
- GET/DELETE `.../documents/{document_id}`;
- paginated GET `.../documents`, with q/tags/time-field/window filters.

Use async idempotency: persist the UUID and exact request digest before sending,
reuse on uncertain acknowledgement, treat409 mismatched reuse as conflict.
A synchronous retain's operation_id is ignored by the documented API and must
not be used as an idempotency guarantee. Poll the named operation with bounded
backoff; success means completed, not merely queued. Keep asynchronous failure,
cancelled and not_found distinct. Do not run a model request to probe support.

Retain only accepted context kinds, using unique immutable document ids per
logical revision and metadata for source/parents/verification. Document upsert
alone is not a compare-and-swap primitive; never store a mutable shared 'latest'
record that concurrent hosts can overwrite. Recall personal and selected project
banks separately, with strict scope tags and document provenance validation;
default 'any' tag semantics can include untagged content and are not isolation.

Use max_tokens2048 per scoped recall, combined response cap256KiB,32 revisions
per brief and no trace/attachment/raw-source expansion. Resolve authoritative
revision headers/tombstones for recalled keys through bounded document queries,
not only semantic recall. For cross-host changes, query created/updated windows
with an overlap, stable deduplication, a frozen end cutoff and at most100 entries
per page/20 pages per pass. Persistent sync cursors advance only for a completely
validated window. Concurrent-window instability or missing metadata yields
partial sync/conflict, not an invented current preference. Reconcile all known
heads and reject stale ancestors from the brief. Exact supported service
pagination/filtering behavior must pass the fake-contract and real qualification
matrix; older servers lacking required semantics are unavailable.

A deletion synchronizes its tombstone before deleting source documents. Retain
operations already in doubt are reconciled/cancelled and any late-created
document is deleted before remote completion is reported. Other hosts consult
tombstones before sync/recall; an offline host cannot claim current deletion
state. Preserve content-free remote tombstones in a separate managed namespace.
Document deletion success must cover its derived memory units under the qualified
API; if that cannot be established report remote deletion incomplete.

Network timeout uses the common declared memory timeout (default5s), maximum
one in-flight request per session and bounded2,000-entry local sync queue.
A timeout/auth/schema/service failure becomes a typed memory failure for 192-US6.
A successful empty result is not an outage. A long-running accepted async retain
has pending status with a bounded completion deadline, not false failure/success.
Record actual retain usage where exposed; auto memory retention is not a zero-
cost claim. No remote call can block process heartbeat or terminal forwarding.

## US3 and US4: forward-only boundary corrections

US1 and US2 are physically present on the landing branch but independent
exact-head controls prove nine acceptance failures. Landed story identities are
immutable. The original corrective US3 attempt was stopped before PR after its
working diff exceeded the 64 KiB limit and its real pending-operation polling
failed. The operator approved splitting the unlanded correction on 2026-09-23:
US3 owns local context/history and US4 owns Hindsight polling/sync. US4 is
merge-gated on US3 so its identity and context contracts come from an accepted
base. Derive only US3 and US4 after this revised trio lands; preserve US1/US2.

US3's exact candidate and landing tree must pass all five local independent
controls, its own focused tests, the original US1/US2 modules, affected checks
and the full declared gate. US4's exact candidate and landing tree must pass
all nine independent controls, both original modules, affected configuration/
verification tests and the full declared gate. Factory gate and judge results
do not waive either independent check. The release-private baseline and harness
are operator qualification evidence; implement the public behavior and
equivalent repository tests without copying host-specific paths or private
checkpoint material into the repository.

Named corrective traps:

The first six apply to US3's local store/brief ownership. The remaining five
apply to US4's remote adapter/sync ownership. Neither story edits the other's
production files or drops a control to fit the refusal bound.

- **Character count called byte bound**: measure encoded UTF-8 bytes; multibyte
  chunks may not exceed 16 KiB.
- **Boundary trim called progress**: a 16,384-byte UTF-8 slice can end on a
  complete character while its final byte has continuation bits. The rejected
  2026-09-23 US3 candidate trimmed both continuation and leading bytes for
  `U+1F600` repeated 4,097 times (16,388 bytes): its first slice became empty,
  consumed zero bytes, and looped forever. Reproduce this with a bounded
  subprocess so a failure cannot consume the full gate timeout. Every iteration
  must consume at least one complete character; assert nonempty chunks, exact
  byte-for-byte reassembly, the 16 KiB byte cap, and termination for inputs
  ending exactly on and crossing a multibyte boundary.
- **Default called maximum**: caller-supplied page, token and byte values cannot
  exceed contract caps.
- **Payload subsection called whole brief**: measure the serialized envelope,
  including conflicts, pointers and the final `bytes_used` value, while
  reserving mandatory headers. The rejected 2026-09-23 US3 candidate measured
  a draft with `bytes_used=0` and then inserted its multi-digit size without
  remeasuring. A brief with 100 three-revision conflict keys, where the last
  key has 1,221 extra ASCII characters, reported 32,765 bytes but its native
  serializer emitted 32,769 bytes against a 32,768-byte cap. Reproduce this
  one-byte overflow before fixing it. Test the final serialized object, not
  only its pre-replacement draft; keep `bytes_used` truthful or conservative
  and preserve explicit conflict truncation and mandatory headers.
- **Logical key called scope**: every revision, head and conflict query includes
  explicit operator/project scope.
- **Source id called conversation identity**: deletion uses a stable scoped
  conversation relation and never a global queue update or wildcard JSON match.
- **OpenAPI dialect called service version**: qualify `openapi` compatibility
  independently from Hindsight `info.version=0.10.0`.
- **Tags called provenance proof**: validate returned operator, project, bank
  and scope fields even when strict tags were requested.
- **First pending response called polling**: pending is neither success nor
  failure; poll with a monotonic deadline and real bounded backoff.
- **Boolean called cursor**: persist the actual frozen window/cursor and advance
  only after every page validates; an explicit partial flag always survives.
- **Test fake defines the contract**: fake responses mirror the fetched schema
  rather than changing schema fields to fit implementation assumptions.

## Preserved checks: Traps, checks, size and rollout

- **Terminal closure owns the task**: owner must keep draining native output;
  neither EOF nor network loss may terminate authorized host work.
- **Native UI replaced by a new chat app**: transport forwards bytes to the
  official UI; no custom rendering or browser terminal.
- **Wrong native session after restart**: exact provider/project/host identity,
  PID start token and generation; never `--last`.
- **Hook existence proves enforcement**: trust/version/capture/control require
  actual qualification. Never bypass native hook trust to make a test green.
- **Latest-message capture called full history**: qualify incremental visible
  message coverage and delayed flush; unknown formats fail visibly.
- **Health means memory works**: scoped recall/retain/delete and async status
  semantics are independently tested.
- **Sync duplicates or resurrects deleted context**: stable async operation ids,
  immutable revisions, tombstones and in-doubt reconciliation.
- **Memory becomes a permission source**: actual current authority is checked
  outside prose. Conflicting or unavailable context cannot broaden scope.
- **A green local suite overrides a concrete counterexample**: the nine exact
  corrective controls remain release-blocking until candidate and landing trees
  both pass them; factory gate and judge results do not waive a reproduction.
- **Helper writes production while parent pauses**: real isolation and parent
  hold propagation, not a role label.
- **Unrelated user files lost in cleanup**: compare owned before/after identities,
  preserve source worktrees/config and never clear global temp/home directories.

Each story begins with failing boundary tests, runs its unique test module plus
affected existing credential/config/skill/workflow suites, then full declared
handoff gates and independent verification. Stub protocols support deterministic
tests; both real-client/host matrices and the D39 pilot are later authorized
release qualification. No provider/account or memory mutation is performed by
this planning task.

Implementation+proof estimates: US1 30–45KiB; US2 35–50KiB; local corrective
US3 30–45KiB; remote corrective US4 25–40KiB; 206-US1 40–55KiB;
192-US4/192-US5 each30–45KiB; 192-US6 30–45KiB; 192-US7 35–50KiB; 192-US8 30–45KiB. Check actual
diffs against the configured64KiB refusal bound and split by ownership if needed;
do not merge the two provider stories or discard isolation evidence to fit.

Land parser/store/owner/worker registration before opt-in native setup. New
sessions carry versioned context/control policy. Old ordinary native sessions
are never seized; migration is an explicit launch/resume with identity checks.
Rollback disables new managed launches while compatible owners finish or safely
pause existing work; retain history/tombstones and unresolved effects. No
service install, runtime activation, dispatch or external publication is part
of this planning deliverable.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
