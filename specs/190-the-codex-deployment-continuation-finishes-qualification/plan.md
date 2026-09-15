# Implementation Plan: the Codex deployment continuation finishes qualification

## Landed baseline and recovered source

- `04d104d87cc021bbda2af357102a22f6b1b1ff8e` is the exact landed US2
  baseline from PR 594. Never replay that story.
- PR 593 head `01e3e23018267b6e8e3801342d3a763ba5c6a6db`
  is the first US1 salvage after factory gate and judge PASS. The killed
  debugger worktree merged US2 as `dd0250077523fdb5d753278dc4c78256d4c95705`
  and then recorded empty final salvage
  `a6a5c547010861df4ffa1ba7d481976e06931f78`; neither step changed the
  failing US1 test or supervision module. Re-derive and reuse the narrow source
  diff; do not blindly replay merge/salvage metadata.
- Hosted run 34925090996, retry job 104253322720, is the red: 6,840 passed and
  only `test_regeneration_and_uninstall_preserve_durable_owner_files` failed
  because it reached `factory/cli/nouns/__init__.py::_open_client` at
  localhost port 7233.
- `factory/supervision/units.py:946` — `install` owns generated deployment
  reconciliation; `factory/supervision/units.py:1040` — `uninstall` accepts
  injectable open-epic state; `factory/supervision/units.py:1309` is the live
  default that tests must not accidentally invoke.
- `factory/workgraph/adapter.py:428` — `BwrapBackend` is the outer
  confinement boundary; `factory/workgraph/adapter.py:2105` —
  `CodexAdapter` runs inside it.
- `factory/workgraph/workflow.py:1375` — halting onboarding excludes only
  landing findings; the immutable halt path remains terminal before landing.
- `factory/mergequeue/wiring.py:356` — public organization ownership and
  visibility remain the unchanged merge-queue boundary.

Before implementing, inspect the final kill/salvage record and the exact
candidate diff. Preserve useful source changes but treat factory/judge PASS as
evidence, not proof: the hosted red is binding until reproduced green with the
service absent.

## Story slices

### US1 — Hermetic recovery of the owner deployment

Recover the narrow US1 production diff on top of the landed US2 baseline.
Resolve overlaps semantically, especially generated PATH/bind declarations.
Make the lifecycle test pass its explicit empty/fake `open_epics` seam so
`uninstall` exercises filesystem ownership without querying Temporal. Add a
closed-port/no-service control that would fail if the live default is reached.
Re-run the complete original owner/path/mode/regeneration matrix and the full
gate with Temporal variables removed or pointed at a closed listener. Do not
weaken production's real open-workflow refusal merely to make a test hermetic.

### US2 — Synthetic production-path confinement

Carry forward spec 161's former US3 exactly. Drive a harmless local child
through the real launch builder, bwrap profile, process group, archive and
owner fence. Use canaries for negative access. Mutate one declared fact at a
time and require stable refusal. No provider turn or live worker change.

### US3 — Governed private non-landing eligibility

Carry forward spec 161's former US5 exactly. Append the next decision after the
then-current log and apply the derived minor constitution update, preserving
all prior bytes. The only account-backed positive cell is exact declared
PaperPelican + observed organization/private facts + subscription route +
immutable halt. Deny every forge mutation and leave public gateway behavior
and `repository_can_host_merge_queue` unchanged.

### US4 — Account-backed private pilot plus separate landing proof

Carry forward spec 161's former US4 exactly after US2 and US3 land. Use only an
isolated PaperPelican clone and frozen `halt_after_pass: true`. Produce a
redacted supported-version execution/matrix/ladder record and stop before any
proposal or landing action. Independently re-derive a public gateway PR-head,
native merge-group and merged-tree proof. Keep raw credentials and private
content out of committed artifacts and never combine the two executions.

## Traps

1. **The old retry is a deterministic red.** A local PASS with Temporal running
   does not repair it. Inject the seam and prove the service is unreachable.
2. **Do not weaken production safety.** The real uninstall must still refuse
   while relevant workflows are open; only tests supply known state.
3. **Recover source, not workflow identity.** Story numbers and killed execution
   records are immutable. Do not reset or redispatch spec 161.
4. **US2 is already landed.** Preserve its exact resolver/toolchain behavior and
   do not rebuild or relabel it.
5. **The worker is not the child.** Host policy may read owner state; Codex sees
   only one staged copy and never the owner store or operator home.
6. **The bypass flag is inside bwrap.** Add no unconfined fallback.
7. **Private execution is not landing.** The approved Team target must halt
   before every forge mutation and does not widen D-007/D-049.
8. **Runner and route differ.** Retain independent gateway judging, unknown
   subscription dollars and Claude/gateway rollback.
9. **One packet, two proof lines.** Private execution and public native landing
   must remain separately attributable.
10. **No live imported edits.** Do not change or restart the deployed worker,
    unit, routes, models, Ollama, Docker or credentials.

## Verification

US1 runs focused unit/deployment/credential/uninstall controls and the full
declared gate with no reachable Temporal service, then normal judge and native
merge-group qualification. US2 and US3 use synthetic credentials, local fake
children and denied forge seams. US4 is the separately approved real-account
non-landing qualification. Each story stays below 64 KiB, leaves README and
package/release state untouched, and names exact source and evidence identities.
