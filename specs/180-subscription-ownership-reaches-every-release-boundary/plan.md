# Implementation Plan: subscription ownership reaches every release boundary

## Landed baseline and exact seams

The immutable baseline is spec 159's normal merge-queue landing
`3f2d104465f72693fea52fdc3d35a3a564080d6a`. Re-resolve line numbers from each
story's captured base; the function names below are the stable boundaries.

- `factory/workgraph/workflow.py` — `EpicWorkflow._run_node` and
  `_recovery_attempt` acquire the Codex owner before attempt accounting, routing,
  standards, prompt and key setup, while their current release `finally` begins
  only immediately around `_attempt`.
- `factory/workgraph/workflow.py` — `_acquire_codex_owner` returns `None` when
  kill becomes true during a BUSY wait; its callers currently continue into the
  attempt boundary.
- `factory/workgraph/codex_credential.py` — `CodexCredentialOwner.finalize_intent`
  hashes a candidate before a durable missing-source outcome exists;
  `recover` already has the vocabulary for interrupted missing intents.
- `factory/workgraph/codex_credential.py` — `_unsupported` recognizes only
  `external-token` spellings, not the documented `chatgptAuthTokens` mode.
- `factory/workgraph/credential_status.py` — `credential_status` falls through
  every non-Codex subscription input to Claude discovery, while
  `render_credential_status` renders absent source even for not-applicable.
- `factory/cli/nouns/build.py` — `credential_status_command` calls the resolver
  with no runner or route, and its parser exposes no selector.

The operator's exact final-head control is
`/tmp/ergane-159-final-controls.py`; its temporary roots and synthetic values
are evidence for refinement, not code to copy into production. Re-express every
case as committed tests through supported public seams.

## Story implementation

### US1 — Stop before the attempt boundary

Make `_acquire_codex_owner` return an explicit acquired/busy-killed outcome, or
move the post-wait kill branch into a single caller helper, so both ordinary and
recovery callers must handle it before mutating the node record. Use a real
time-skipping workflow and activity log: pre-hold the private temporary owner,
wait until BUSY is recorded, signal kill, and prove no `issue_attempt_key` or
agent activity exists. Preserve the existing mixed gateway/subscription test.

### US2 — Bracket every post-admission exit

Create one typed owner bracket whose cleanup starts immediately after acquisition
and encloses routing, per-attempt standards, prompt construction, key issuance,
agent launch and cancellation. Apply it to both `_run_node` and
`_recovery_attempt`; do not duplicate a second partial `try/finally`. Separate
owner cleanup from attempt-key teardown so a failure before key issuance never
fabricates a key ending. Preserve explicit `owner_retained` semantics when the
adapter cannot prove the child fenced.

### US3 — Terminalize a missing candidate

Journal intent identity without reading candidate bytes first. Under the existing
transaction, capture candidate bytes with one read operation whose own
`FileNotFoundError` is the missing-source decision; do not separate correctness
across `exists()` and a later read or `copyfile()`. Persist only the bytes already
captured, so disappearance after a positive path observation cannot reopen the
race. Distinguish missing bytes from malformed bytes and append one terminal
missing-source/quarantined event that recovery and redelivery can read. Only then
settle the exact lease according to the typed outcome. Do not invent a digest,
candidate path or refreshed generation for absent bytes. Keep the current
generation monotonic; replay of a prior committed intent returns its old outcome
without moving the selection backward.

### US4 — Make status selection explicit and total

Extend the shared mode classifier with the documented `chatgptAuthTokens`
spelling, mapped to external-token and still locally ineligible. Validate the
runner/route pair before any runner-specific discovery. Render source/remedies
only for applicable checks. Extend `ergane build credential-status` with explicit
runner and optional route selectors; keep the bare form compatible but label it
as Claude/subscription in help and output. Codex selection accepts only an
explicit configured/source seam and otherwise reports missing-source; it never
searches an ambient Codex home. Spec 161 later connects the deployed declaration.

## Traps

1. **Kill is an outcome, not a missing lease.** Returning `None` and continuing
   lets accounting and key issuance cross the cancellation boundary.
2. **Admission creates the cleanup obligation.** The release bracket starts at
   successful acquisition, not at child start and not after key issuance.
3. **Owner lease and attempt key differ.** Releasing one does not settle the
   other; a pre-key failure must not manufacture teardown evidence.
4. **Deliberate retention is not a leak.** An unproved child fence retains owner
   state under a typed recovery contract; generic pre-agent exceptions do not.
5. **Missing bytes have no digest.** Record an honest terminal absence rather
   than hashing, copying or quarantining a path that does not exist. An
   `exists()` result is stale immediately; the byte read itself decides whether
   bytes exist, and later persistence uses that captured buffer.
6. **Idempotent replay is monotonic.** Returning an old outcome must never make
   an old generation current again. Keep the repaired final-head control.
7. **Runner and route form one input.** Contradictory pairs refuse or report
   not-applicable; none/gateway/Codex never fall through to Claude discovery.
8. **Not-applicable is not missing.** Do not print `source: none found` or an
   empty remedy when no credential check applies.
9. **A CLI unit stub is not integration.** Exercise the real parser and resolver
   arguments; do not prove explicit selection by monkeypatching a prepared status.
10. **A TIMEOUT may hide a red assertion.** Memory lead
   `4c38d1c7-47ec-497b-9ca9-a1d9189154b0`, revalidated against 159's history:
   inspect bounded gate tails and preserve behavioral failure separately from
   runtime contention.
11. **Size before the full gate.** Measure authoritative assembled input after
   focused green tests. Split with new story IDs instead of trimming required
   evidence near 64 KiB.
12. **No account qualification here.** Synthetic ownership correctness does not
   approve login, credential inspection, a private pilot or automatic live use.

## Testing and evidence

Use temporary directories with exact `0700` owner roots and synthetic auth
shapes. Lifecycle tests use a real time-skipping workflow or invoke the actual
workflow method with real local admission plus captured activity seams; they
must assert durable filesystem and node-record state, not only call counts.
Journal tests reopen state through a fresh owner object. CLI tests invoke the
real parser in both human and JSON modes and sweep output for planted values.

For every story: run its focused tests first, measure assembled judge input,
then run the repository's declared full gate. Commit compact red/green evidence
without raw histories or credential-shaped values. A gate timeout requires
bounded failure-tail review. Normal judge and native merge-queue landing remain
mandatory; a branch-green PR alone is insufficient.

## Scope and release boundary

Production scope is limited to the owner workflow/journal and shared status/CLI
seams named above. Existing Claude, gateway, usage, fencing and package behavior
remain regression surfaces. No worker, service, route, model, credential store,
provider, Docker daemon or publication target is touched by factory tests.

After all four stories land, rerun the seven exact final-head controls and the
repaired monotonic replay control from a disposable snapshot. Only then resolve
the promoted findings. Spec 180 must become a landed prerequisite of specs 161
and 175 before either is dispatched.
