# Tasks: a Codex worker proves its deployment

Do not touch a live worker, unit, registry, merge-queue rule, or public
account-backed target. Stories 1–3 and 5 use synthetic credentials and denied
mutation seams. Story 4 is the only real-account phase and uses only the
approved private target with an immutable non-landing dispatch.

This is the approved current-deployment slice: systemd-user worker, host bwrap,
and the selected installed standalone Codex. Spec 112 onboarding, new container
credential delivery, cross-layout parity and image-pin changes are outside it.
The trio is ready because its dependencies and governance/target holds are
resolved. The operator approved the narrow governance amendment, named
`bryantharpeorg/paperpelican`, authorized factory-specific login and real use,
and approved the full controlled pilot matrix on 2026-09-14. Those approvals do
not permit a private landing, a public account-backed run, or a worker change.

## Phase 1: User Story 1 — Deployment carries the declared owner, not an operator home

- [ ] [US1-S1] Add failing systemd-user/host-bwrap artifact tests proving host-side policy can read narrow bootstrap/owner paths while the Codex child receives only a staged copy and cannot mount the owner.
- [ ] [US1-S2] Add gateway-only and Claude-only semantic controls requiring no Codex mounts or secret values.
- [ ] [US1-S3] Add absent, inaccessible, wrong-mode, and mismounted path tests shared across install verification and worker preflight.
- [ ] [US1-S4] Add regeneration/uninstall filesystem-difference tests preserving operator and durable-generation files.
- [ ] [US1] Extend `factory/supervision/units.py`, the current host install/launch layout, and uninstall ownership to carry declarations only; leave container credential wiring outside this slice.

## Phase 2: User Story 2 — The deployed Codex layout exposes one qualified toolchain

- [ ] [US2-S1] Add selected-standalone, missing-payload, mismatched-declared-version, and leaf-bind failing tests for `factory/verify/toolchain.py`; preserve existing npm behavior as a compatibility control.
- [ ] [US2-S2] Add artifact-to-resolver tests for generated systemd-user/host-bwrap PATH and bind layout, proving required tools work beyond `--version`; leave the image npm pin unchanged.
- [ ] [US2-S3] Add competing-version tests proving no silent host-newest selection.
- [ ] [US2] Implement the selected layout result containing executable, install root, declared/observed version, and payload facts; refuse an unqualified or changed selection rather than silently installing another layout or choosing the host's newest version.

## Phase 3: User Story 3 — Startup proves confinement before dispatch

- [ ] [US3-S1] Add a failing production host-bwrap synthetic task that reads/writes allowed paths, exercises its declared tools, and is denied host-owner and outside-canary reads.
- [ ] [US3-S2] Add one-at-a-time mutation tests for profile, mounts, executable, payload, and worker revision, all requiring preflight refusal.
- [ ] [US3-S3] Add a local descendant-process cancellation test requiring group reap, current archive finalization, and owner fencing.
- [ ] [US3] Implement the production-path qualification probe and stable refusal codes without adding bypasses or unconfined fallback.

## Phase 4: User Story 5 — Governance separates a private pilot from landing proof

- [ ] [US5-S1] Add governance tests that preserve every existing decision byte, append D-057 if D-056 is still last, and require the constitution's derived minor version bump plus exact runner/route, private non-landing, unknown-usage, independent-judge and rollback clauses.
- [ ] [US5-S2] Add the complete declared-target/observed-owner/visibility/route/halt matrix. Its only account-backed positive cell is the exact PaperPelican declaration with organization ownership, private visibility, subscription route and immutable `halt_after_pass: true`.
- [ ] [US5-S3] Add tests proving halt mode ignores only landing-related forge findings while local manifest/worktree findings still refuse, and proving a false or absent halt flag refuses the private Team target before any mutation.
- [ ] [US5-S4] Add denied ruleset, proposal, PR, queue, push and landing seams for the private positive cell; retain current public gateway controls and the exact four-cell `repository_can_host_merge_queue` contract unchanged.
- [ ] [US5-S5] Add undeclared, public account-backed, user-owned, mismatched and unavailable-fact refusals that never infer identity or trust from an ambient checkout or remote.
- [ ] [US5] Apply the approved governance amendment through `.specify/memory/constitution.md` and a new immutable `docs/decisions.md` entry, then implement only the narrow declaration/readiness guard needed to bind account execution to the private halting cell; do not widen merge-queue eligibility or touch a live worker.

## Phase 5: User Story 4 — A private non-landing pilot proves a complete Codex attempt

- [ ] [US4-S1] With the factory-specific owner initialized, run one small story in an isolated PaperPelican clone through the exact deployed worker with `halt_after_pass: true`; record immutable search/edit/gate/commit/archive/refresh/judge/PASS/worktree-removal identities and prove no proposal, PR, push, queue or landing action occurred.
- [ ] [US4-S2] Run controlled refusal, retry, auth, question, timeout/cancel, and route-transition exercises and assemble the redacted outcome matrix.
- [ ] [US4-S3] Add qualification-report tests that render missing account, target, confinement, refresh, non-landing-stop or separate gateway-landing evidence as held/failed and cannot switch defaults.
- [ ] [US4-S4] Commit a redacted supported-version stdout/stderr event fixture and prove spec 160 decodes current identity, messages, classifications, and usage completeness.
- [ ] [US4-S5] Qualify an automatic ladder-selected Codex subscription upper rung after controlled gateway failures, retaining configured bounds, independent judge, non-landing stop and refresh ownership; record absent/disabled/exhausted controls and prove no per-use confirmation is introduced.
- [ ] [US4-S6] Independently re-derive one existing public gateway execution's exact native merge-group candidate, required-check result and merged git identity; label it separate landing-mechanism evidence and state explicitly that no account-backed private execution landed.
- [ ] [US4] Commit only the redacted composite qualification artifact; retain raw private and credential evidence in authorized host stores and keep the two execution identities distinct.

## Verification

- [ ] Run focused deployment, unit, toolchain, confinement, uninstall, credential, evidence, and 155 regressions, then the declared repository gate.
- [ ] Keep existing npm/container compatibility controls green without labelling them new deployment qualification; preserve the explicit gateway builders, independent gateway judge and Claude alternatives.
- [ ] Re-derive every account-backed field from the approved private halting execution and every landing field from the separately named public gateway merge group before recommending any default change; reject any packet that conflates them.
