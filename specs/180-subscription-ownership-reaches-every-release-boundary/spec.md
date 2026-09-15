---
state: landed
# Source-attested 2026-09-15: US1 b9a457bf4abfd8e48efb61c55be348f0bfb234a4;
# US2 086911a11ce5573a1f1ab7af2cc720538ff52ff6; US3
# 7e60296ee6c40fc386f04aee4ce3bb41bed85439; US4
# 00a0c55cb28ce7f70443e89104150e319c2c7959.
depends_on_landed:
  - 159-a-subscription-credential-has-one-durable-owner
  - 182-a-dispatch-assertion-compares-command-tokens
fixes:
  - credential/a-kill-while-admission-is-busy-still-charges-an-attempt-and-mints-a-key
  - credential/pre-agent-failures-leak-the-host-global-owner-lease
  - credential/a-missing-candidate-leaves-a-releasable-nonterminal-journal-intent
  - credential/the-documented-external-token-mode-is-reported-as-unknown
  - credential/a-none-runner-subscription-status-falls-through-to-claude-and-can-report-eligible
  - credential/gateway-not-applicable-status-renders-an-empty-remedy
  - credential/build-credential-status-ignores-the-effective-runner-and-route
---

# Feature Specification: subscription ownership reaches every release boundary

**Created**: 2026-09-13

## Why this continuation exists

Spec 159 landed through its normal merge queue at exact buildout commit
`3f2d104465f72693fea52fdc3d35a3a564080d6a`. Its five stories establish
file-backed Codex credential validation, one host-global owner, process fencing,
durable generations and a shared status model. Independent final-head controls
then proved seven gaps that the dispatched stories did not cover. Landed story
numbers are immutable, so these repairs receive four new, deliberately small
story identities here.

Every test in this continuation uses synthetic credential-shaped bytes and
temporary owner roots. It authorizes no login, account inspection, provider
request, live route change, worker deployment, private pilot or governance
amendment. Those holds remain with spec 161.

## User Scenarios & Testing

### User Story 1 - A kill during owner admission opens no attempt (Priority: P1)

As an operator, when a kill arrives while a subscription-routed node is waiting
for the shared credential owner, the node stops before accounting or dispatch
rather than minting a key for work that cannot run.

**Independent Test**: Run the real `EpicWorkflow` in a time-skipping Temporal
test environment with a held temporary owner, deliver kill while admission is
BUSY, and inspect workflow history, node state and activity calls.

**Acceptance Scenarios**:

1. **Given** another synthetic use holds the declared owner, **When** a node
   observes BUSY and receives kill during its replay-safe workflow wait, **Then**
   it reaches KILLED with attempt and launch ordinals unchanged, no ladder entry,
   key issuance, child, candidate or new lease, and the original holder's lease
   bytes unchanged.
2. **Given** kill is already recorded before the first admission call or arrives
   immediately after a BUSY result, **When** workflow replay and redelivery run,
   **Then** both paths settle identically without charging work and without an
   extra owner-release call for a lease this node never acquired.
3. **Given** unrelated gateway work is ready while the subscription owner is
   BUSY, **When** the owner-waiting node remains live or is killed, **Then** the
   gateway node continues under the existing concurrency rules and receives no
   subscription owner state.

### User Story 2 - Every admitted owner closes across pre-agent exits (Priority: P1)

As an operator, once a node acquires the host-global owner, every failure before
the child starts either releases that exact lease or records an explicit durable
retention outcome that recovery can finish.

**Independent Test**: Parameterize the real ordinary and landing-recovery node
paths with one injected failure at each post-admission/pre-agent seam and inspect
the temporary `active-lease.json` plus activity history.

**Acceptance Scenarios**:

1. **Given** successful owner admission, **When** effective routing, standards
   resolution, prompt construction or attempt-key issuance fails, **Then** the
   ordinary path releases the acquired lease exactly once, starts no child and
   preserves the original error as the terminal cause.
2. **Given** the same failures during clean or conflicted landing recovery,
   **When** recovery exits before the agent, **Then** it applies the same owner
   bracket and accounting contract rather than leaving the global owner BUSY.
3. **Given** cancellation at any post-admission/pre-agent await, **When** cleanup
   runs or is redelivered, **Then** the lease is absent after one idempotent
   release and no later attempt inherits the cancelled attempt's owner state.
4. **Given** the adapter explicitly reports that fencing could not prove the
   child dead, **When** the attempt closes, **Then** deliberate owner retention
   remains observable and recovery does not release or overwrite that state.

### User Story 3 - A missing candidate reaches one durable outcome (Priority: P1)

As an operator, a fenced credential candidate that disappears still reaches a
terminal journal result, so recovery and redelivery cannot repeatedly fail before
the owner knows what happened.

**Independent Test**: Drive `CodexCredentialOwner` through real temporary files,
missing candidates, disappearance after a positive path observation but before
byte capture, crash points and redelivery, then reopen the journal from a fresh
owner object and verify its selected generation and lease state.

**Acceptance Scenarios**:

1. **Given** a valid current generation and a next-generation candidate that is
   initially absent or disappears after a positive path observation but before
   byte capture or persistence, **When** finalization runs, **Then** it records
   one terminal missing-source or quarantine outcome before release, retains the
   valid current generation, and returns a typed result rather than raw
   `FileNotFoundError`; a separate `exists()` check is not proof that a later
   read or copy can succeed.
2. **Given** crash or activity retry before, during or after that terminal write,
   **When** recovery and the identical delivery run, **Then** both observe the
   same durable outcome, create no second event or candidate, and leave the owner
   in the declared released-or-recoverable state.
3. **Given** generations 1 and 2 committed successfully, **When** the generation-1
   intent is replayed, **Then** generation 2 and its bytes remain current while
   the older delivery returns its original idempotent result.
4. **Given** malformed, unsupported, stale or provider-rejected candidate bytes,
   **When** existing validation and recovery run, **Then** their named quarantine
   outcomes and no-refresh-network boundary remain unchanged.

### User Story 4 - Every status surface names its effective runner and route (Priority: P1)

As an operator, credential status says which runner and route it evaluated and
never falls through to an unrelated client's credential or emits an empty remedy.

**Independent Test**: Invoke the real shared resolver, install/preflight
renderers and build CLI parser with a table of Claude, Codex, gateway, no-runner
and contradictory inputs using temporary source files only.

**Acceptance Scenarios**:

1. **Given** Codex's documented `auth_mode: chatgptAuthTokens`, **When** local
   validation and every status renderer see it, **Then** they identify the stable
   external-token mode, keep it unsupported and unqualified, and never expose a
   token value.
2. **Given** runner `none` with a subscription route or any other contradictory
   runner/route pair, **When** status resolves it, **Then** it returns a stable
   invalid/not-applicable result for the supplied runner rather than consulting
   Claude credentials or rewriting the runner.
3. **Given** a gateway or no-runner status for which credential checks do not
   apply, **When** install, preflight and build render it, **Then** output names
   not-applicable without a false missing-source sentence or empty remedies list.
4. **Given** the build credential-status command, **When** an operator selects a
   runner and optional route, **Then** the actual parser passes that explicit
   selection into the shared resolver; the backward-compatible bare command is
   explicitly labeled Claude/subscription rather than pretending to resolve an
   effective Codex persona.
5. **Given** an explicit Codex subscription selection without a declared source,
   **When** status runs, **Then** it reports missing-source from the shared model
   without scanning an ambient Codex home; deployment wiring remains spec 161.

## Functional Requirements

- **FR-001**: A kill observed before owner admission completes MUST stop the node
  before attempt/launch accounting, ladder mutation, key issuance, child start,
  candidate staging or lease acquisition.
- **FR-002**: BUSY admission MUST remain a short activity transaction plus
  replay-safe workflow wait and MUST NOT block unrelated gateway work.
- **FR-003**: Ordinary and landing-recovery paths MUST establish one cleanup
  bracket immediately after successful owner admission and cover routing,
  standards, prompt, key issuance, cancellation and agent launch.
- **FR-004**: Owner release MUST be idempotent and exact-lease scoped; explicit
  fence-driven retention MUST remain durable and MUST NOT be silently released.
- **FR-005**: A missing fenced candidate, including one that disappears between
  observation and byte capture or persistence, MUST produce one durable typed
  terminal outcome before release; raw filesystem failure MUST NOT strand the
  journal or owner lease, and a prior metadata/existence check MUST NOT be
  treated as proof that a later read or copy can succeed.
- **FR-006**: Recovery and redelivery MUST observe the same candidate outcome and
  MUST NOT create duplicate events or regress the current generation.
- **FR-007**: The landed malformed, unsupported, stale and provider-rejected
  quarantine behavior and denied network-refresh seam MUST remain covered.
- **FR-008**: `chatgptAuthTokens` MUST map to the stable external-token mode while
  remaining unsupported for managed ChatGPT subscription ownership.
- **FR-009**: The shared status resolver MUST validate runner/route combinations
  and MUST NOT fall through from none, gateway or Codex to Claude discovery.
- **FR-010**: Not-applicable statuses MUST render without false missing-source or
  empty-remedy text across install, preflight and build surfaces.
- **FR-011**: The build credential-status parser MUST pass an explicit runner and
  route to the shared resolver; bare-command compatibility MUST be labeled as
  Claude/subscription rather than as effective-persona discovery.
- **FR-012**: Codex status without an explicit source MUST remain missing-source
  and MUST NOT inspect an ambient Codex home or imply account qualification.
- **FR-013**: Tests MUST use real workflow/owner/status public seams with
  temporary private roots and synthetic values; source-string assertions or
  mocked call counts alone MUST NOT establish the lifecycle repairs.
- **FR-014**: Tests and implementation MUST NOT log credential-shaped bytes,
  contact a provider, inspect an operator account, change a live route or mutate
  a worker/service.
- **FR-015**: Existing Claude token-only behavior, gateway behavior, attempt
  accounting, process fencing and usage provenance MUST remain regression-green.
- **FR-016**: Account-backed qualification, private-target eligibility,
  governance and deployed owner delivery MUST remain held for spec 161.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-013, FR-014, FR-015]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-003, FR-004, FR-013, FR-014, FR-015]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-005, FR-006, FR-007, FR-013, FR-014, FR-015]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-015, FR-016]
```

All four stories are merge-ordered because they refine one owner/status contract
and their final controls must run against the preceding landed repair. Re-slice
under new story IDs before dispatch if any assembled implementation, tests and
evidence approach the 64 KiB judge-input ceiling.
