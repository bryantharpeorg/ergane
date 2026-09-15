# Implementation Plan: a Codex worker proves its deployment

## Current seams

- `factory/supervision/units.py` owns the current generated systemd-user worker artifacts; add the narrow host-side declaration without embedding secret bytes.
- `CODEX_RUNNER_PACKAGE` and `CODEX_RUNNER_VERSION` in `factory/verify/toolchain.py` name the image's npm 0.153.4 pin, not the actual host's standalone version. The preparation snapshot resolves standalone 0.154.0; remeasure the exact selected path/version/payload for qualification. `factory/verify/toolchain.py:434` — `install_root` and `factory/verify/toolchain.py:450` — `npm_install_root` expose the existing layout seams.
- `factory/supervision/container_project.py` and `Dockerfile` remain regression surfaces. New container credential wiring, npm parity and image-version changes are outside this narrowed phase.
- `factory/workgraph/adapter.py:426` — `BwrapBackend` is the outer host boundary; `factory/workgraph/adapter.py:2097` — `CodexAdapter` receives its bypass flag inside that boundary.
- `factory/workgraph/adapter.py:877` — `transcript_dir` and the shared policy archive every attempt.
- `factory/workgraph/workflow.py:1419` — `_onboard_target` already excludes forge-only findings when the immutable epic input has `halt_after_pass`; `factory/workgraph/workflow.py:2675` — `_run_node` makes PASS terminal before `_land` on that same frozen input.
- `factory/mergequeue/wiring.py:356` — `repository_can_host_merge_queue` and `factory/mergequeue/github_forge.py:302` — `_readiness_visibility_finding` continue to refuse every private landing under D-007/D-049; this epic does not widen either seam.
- Specs 159 and 180 supply shared credential readiness, ownership and final-head lifecycle behavior; spec 160 supplies current-attempt evidence. This deployment already has a gateway and independent gateway judge, so spec 112's subscription-only onboarding is not a prerequisite. The approved amendment is derived from `docs/codex-primary-governance-proposal-2026-09-09.md`, reconciled with current D-056; 157 covers only the operator contract.

## Story slices

### US1 — Declared credential delivery

Extend the current systemd-user/host-bwrap declaration with paths and access
modes, never credential contents. Do not add a second container deployment path.
Host-side factory policy may reach owner state; the Codex child receives only its
staged copy and has an explicit negative mount for the owner. Verification runs
against generated artifacts and shared readiness before any service starts.
Teardown preserves owned state under the existing digest discipline.

### US2 — Toolchain layout

Define and measure the minimum payload for the standalone layout actually used
by this host. Resolve its explicitly declared executable/version and install
root together; qualify required tool behavior through the production boundary.
If that selected layout cannot be qualified, refuse it and name the gap rather
than silently installing npm, upgrading a version, or broadening the bind set.
Existing npm/container controls stay green but do not imply a new support claim.

### US3 — Synthetic production-path qualification

Drive a harmless local task through the real invocation builder, host bwrap
profile, process group, current-attempt archive, and owner fencing. Canary reads
prove the negative boundary. Tests modify one declaration at a time and require
refusal.

### US5 — Governed private non-landing eligibility

Apply the approved policy through the normal factory path. Append the next
decision after current D-056 and make the corresponding minor constitution
amendment, preserving every existing decision byte-for-byte. The rule separates
runner, credential route, and landing: an account-backed Codex pilot may run only
for the exact declared, observed organization-owned private target when the
epic's immutable input has `halt_after_pass: true`; it gains no private landing
right. Retain unknown subscription usage, independent gateway judging and
Claude/gateway rollback.

Use the existing halt-mode seams rather than widening merge-queue eligibility.
Prove local onboarding still gates the target, every forge mutation seam remains
untouched, and the same Team repository is refused if landing is requested.
Public account-backed, user-owned, undeclared, mismatched and unavailable cells
remain refused. Existing public gateway behavior remains unchanged.

### US4 — Account-backed private non-landing pilot

This is operational qualification after implementation, not a unit-test story.
Use an isolated clone of the named PaperPelican target only after approval and
US5 governance. Freeze `halt_after_pass: true` at dispatch and record immutable
identities and redacted evidence, including a supported-version event sample
decoded by 160; do not store account tokens, raw private repository content, or
secrets in the artifact. PASS must be terminal before proposal creation and the
worktree must be removed. Failure keeps future defaults unchanged.

Include the intended automatic upper-rung use: trigger controlled ordinary
gateway failures, let the configured ladder select the declared Codex
subscription persona, and record the route, owner, model, bounded attempt,
judge, and non-landing stop. Qualification approval concerns setting up this pilot;
there is no extra approval per selected rung. Absent/disabled/exhausted controls
must retain the existing ladder behavior without reaching account credentials.

Assemble the final packet from two explicitly separate proof lines. The private
PaperPelican execution proves account-backed runner, credential refresh,
confinement, gate, judge, and PASS-before-landing behavior. An independently
re-derived public gateway execution with a passing native merge-group check
proves the unchanged landing mechanism. Never describe those records as one
execution or claim that an account-backed private attempt landed.

## Traps

1. **A config path is not a staged credential.** A correct host declaration must deliver the selected attempt copy inside bwrap; do not infer this from an environment value or a version command.
2. **Do not mount the operator's whole home.** Deliver only declared bootstrap and owner paths.
3. **Paths are the contract.** Renderer, readiness, and adapter must agree exactly.
4. **Uninstall ownership is digest-based.** Never delete operator or refreshed state because a directory name matches.
5. **Executable-only is incomplete.** Measure which required tools live beside the selected binary and which are separately declared; prove they remain usable inside the production boundary.
6. **The image pin is not the host selection.** The image's npm 0.153.4 constant does not prove the observed standalone 0.154.0 is qualified. Bind qualification to the exact declared executable/version/payload; reject a changed host selection without silently changing the image pin.
7. **A shell stub proves argument plumbing only.** It is not a Codex turn.
8. **The bypass flag is inside the boundary.** Do not add unconfined fallback or hook-trust bypass.
9. **Confinement must deny the owner store.** The attempt receives a staged copy only.
10. **Cancellation includes descendants.** Fencing cannot succeed while a child process survives.
11. **Implementation evidence and account evidence differ.** Preserve both labels.
12. **Official account automation excludes public/open-source targets.** Only the exact declared private, halting pilot cell is approved.
13. **No live imported edits.** Use an isolated deployment or wait for quiescence.
14. **A green PR check is not landing evidence.** The separate public gateway proof must name the native merge-group candidate and observed attribution.
15. **Private is not landing eligibility.** PaperPelican's Team plan and absent queue are accepted only because the immutable pilot halts before every landing action; do not modify `repository_can_host_merge_queue` or infer a queue capability.
16. **The worker is not the child.** Host-side policy may read owner state; the launched Codex sandbox must not.
17. **Scope is the deployment in use.** Do not reintroduce spec 112, general host/container parity, a new runner installation or a future-default switch. A failed selected-layout qualification is an explicit hold, not permission to pick another layout.

## Verification

Stories 1–3 and 5 use temporary install roots, planted toolchains, canary files,
fake forge responses, denied mutation seams, decision-byte digests and local fake
children. Story 4 follows the approved non-landing runbook and generates redacted
evidence. Run unit, toolchain, adapter, confinement,
credential, evidence, and uninstall regressions, then the declared full gate.
Keep existing container/npm tests as compatibility controls only. No production
dispatch occurs until its credential/evidence dependencies and approved
governance/private-target conditions are satisfied. No private pilot execution
may omit `halt_after_pass`, and no private pilot PASS is landing evidence.
