# Extending Ergane

Ergane has explicit interfaces for runners, launch backends, forges, messaging
and stack data. This guide describes the source at
`91213ff31f055e04372cbd5d7c43786312b3637a`. These are Python/source integration
points, not a general installed-plugin discovery protocol or a promise that an
unlisted service works. A new integration still needs the applicable policy,
configuration, packaging and execution qualification.

Read [architecture](architecture.md), [development](development.md) and the
[constitution](../.specify/memory/constitution.md) before changing an interface.
Runtime changes follow the repository's spec and declared-gate workflow.

## Coding runner and launch backend

[adapter.py](../factory/workgraph/adapter.py) defines `AgentAdapter.run_attempt`.
It receives an `AttemptContext`, runtime root and callbacks for heartbeats,
usage observation and question transport, and returns `AdapterResult`.
`adapter_for` selects from `_ADAPTERS`; unknown names refuse rather than falling
back to another runner. This registry is source code, not an entry-point loader.

Claude Code and Codex implement runner-specific argv, input, credentials and
output handling. `SharedAttemptPolicy` owns the common lifecycle. A new runner
must preserve cancellation, timeout/process-group cleanup, evidence archival,
constructed environments and the distinction between process outcome and verdict.
It cannot declare acceptance from its own final message. Structured usage belongs
to the accounting path, with unavailable counters left unknown.

`AgentBackend` is a separate interface for process launch. `HostAgentBackend`
and `BwrapBackend` consume the prepared invocation. The manifest accepts only
`bwrap`; the host backend exists for explicit controls and tests, not a supported
manifest runtime. Changing a runner does not
implicitly select a new backend or grant new filesystem access. Toolchain
resolution and bind construction live in [toolchain.py](../factory/verify/toolchain.py);
paths, symlinks and versioned CLI layouts need execution tests, not only argv tests.

Start from [adapter tests](../tests/test_adapter.py),
[Codex event tests](../tests/test_codex_events.py),
[current-attempt evidence tests](../tests/test_160_us2_codex_attempt_evidence.py),
and [confinement tests](../tests/test_190_us2_confinement.py). Preserve credential
fencing and release tests when modifying subscription paths. Adapter capability
does not widen Constitution XI's authorized producing-node cell.

## Judge completion transport

Judging is distinct from a coding runner. The
[judge transport](../factory/verify/judge_transport.py) and
[Codex scorer](../factory/verify/codex_judge.py) provide completion at the existing
scoring seam; prompt assembly, strict scenario parsing and composed verification
remain factory-owned.

The opt-in subscription transport has additional private-target, login, no-tools,
no-fallback and actual-PASS requirements. A coding adapter cannot substitute for
it. Any transport change must preserve evaluation/invocation identity, bounded
input/output, malformed-verdict re-ask limits, cancellation and historical replay.
Use [scorer tests](../tests/test_codex_judge.py) and the
[subscription scoring guide](subscription-judge.md).

## Forge

[forge.py](../factory/mergequeue/forge.py) defines the `Forge` protocol and
`register_forge` / `resolve_forge`. GitHub is the shipped implementation.
A forge reports repository and landing policy, finds/opens proposals, requests
and withdraws landing, observes proposals, retrieves failing-check evidence,
applies declared landing policy, and supports explicit reset cleanup.

Translate provider responses into Ergane's records. Shared onboarding and
classification decide whether a repository qualifies and what an observation
means. An adapter must not bypass deterministic gates, infer a dequeue from
missing metadata, or silently perform direct merges. Repeated proposal creation
must find existing work; reset must preserve the old head before retirement.

Manifest resolution checks registered forge names. Registration alone does not
qualify policy support or guarantee that a separately started worker imports a
third-party module. Include initialization and distribution explicitly in a new
integration's spec. Preserve private non-landing guards at every effect seam.

Use [seam tests](../tests/test_forge_seam.py),
[readiness tests](../tests/test_forge_readiness.py),
[landing tests](../tests/test_forge_landing.py),
[wiring tests](../tests/test_forge_wiring.py), and
[FakeForge](../tests/fake_forge.py). A fake passing the interface is not live
provider qualification; separately authorized live tests need a scratch target.

## Messenger

[notify/adapter.py](../factory/notify/adapter.py) defines `MessengerAdapter`:
`deliver` receives an already-rendered message and correlation ID;
`relay` translates a transport event into correlation ID, reply and sender.
Delivery failure is returned as `DeliveryReceipt(delivered=False)`. The factory
owns authorization, offered choices, deadlines, signal ordering and settlement.
The adapter must not answer or expire a decision itself.

Telegram, outbound webhook and `none` are built in. `register_adapter` and
`resolve_adapter` provide registration, but control-plane configuration also has
a closed accepted-name set. A new selectable transport needs both to agree.
The module remains independent of Temporal so host supervision can report a
Temporal outage through the same delivery seam.

The webhook adapter is outbound only; operators return replies through the
existing answer command. Implementing a new listener is additional design and
security scope, not a missing method to improvise. See
[messenger tests](../tests/test_messenger_adapter.py) and
[webhook reply tests](../tests/test_webhook_answer.py).

## Stack packs and verification declarations

A stack pack is package data under `factory/stack_packs/`. It declares detection
markers, toolchain, commands, allowed tools, dependency policy and explanatory
text. [stack_packs.py](../factory/stack_packs.py), `StackPack` and
`detect_stack_packs`, load and interpret that data. Multiple matching packs are
an ambiguity to resolve; an unmatched repository uses the declared fallback.
New packs should not require branches keyed on pack names in generic code.

Use [stack-pack tests](../tests/test_057_us2_stack_pack.py), including the built-wheel
content checks. A declared command does not install its toolchain. The target
still owns its manifest and standards; inspect generated output before adopting it.

Verification composition selects implemented steps; it is not permission for
arbitrary workflow code. New manifest keys require parser support, tests,
compatible dispatch payloads, documentation and a worker that understands the
schema. Do not document a new verification step as usable before its activity
and registry/wiring actually exist.

## Evidence consumers and source-only subsystems

Prefer the versioned [observability bundle](observability-bundle.md) and
[attestation packet](attestation-packets.md) contracts for offline consumers.
Use explicit subject/execution identity and preserve missing/partial states.
Avoid deriving facts from log wording or current registry values. A consumer's
readback cannot authorize an action. See [data and evidence](data-and-evidence.md).

Buildout also contains operator-context/memory interfaces, batch policy records,
supervision observation, guarded action journals and readiness receipts. These
modules support current development; their presence alone does not establish a
complete supported operator product or a new public CLI. Document the actual
caller, schema and tested boundary when extending them, and keep planned release
vocabulary separate from implemented integration.
