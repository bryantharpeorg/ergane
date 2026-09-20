> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Operator launch and context — checked bindings

Checked 2026-09-20 against planning baseline
`7cfa628139718fe79b13624b1f157d01c166c994`, current official client documentation
and local version/help reads. No client session, provider turn, credential read,
login, memory write or new service was started by this research.

## Existing Ergane support is orientation, not a launcher

`docs/agents/workflow.md` currently describes memory as unapproved/optional and
`docs/agents/capabilities.md` reports no shared bindings for ask, delegate,
recall, schedule, notify, render, stop or publish. Those are the landed157
contract, not a universal capability discovery API.192 must reconcile the
documentation and actual supported bindings together under D02/D11–D13.

`factory/controlplane/config.py` supports the declared Hindsight/none backend.
`factory/controlplane/verify.py` — `MemoryProbe.gather` calls the configured
`/health` endpoint. A successful health check establishes reachability, not a
working recall/retain client, bank authorization, scope isolation, idempotency
or correction behavior. No packaged operator context launcher was found in the
current factory sources. The adapter and journal code is reuse, not an existing
operator session implementation.

`factory/controlplane/resolve.py` supplies useful environment/config precedence
and credential-reference patterns. Preserve its separation of a variable name
from the secret value, missing configuration from malformed configuration, and
activity/CLI resolution from pure workflow execution. Do not put an eager memory
client import in `factory/controlplane/__init__.py`; existing source documents
the import-cycle hazard there.

## Official client interfaces checked

Sources opened during this pass:

- [Codex App Server](https://learn.chatgpt.com/docs/app-server.md)
- [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode.md)
- [Codex authentication](https://learn.chatgpt.com/docs/auth.md)
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference.md)
- [Claude Code programmatic use](https://code.claude.com/docs/en/headless.md)
- [Claude Code authentication](https://code.claude.com/docs/en/authentication.md)

The official OpenAI documentation index at `developers.openai.com/codex/llms.txt`
redirected to the current `learn.chatgpt.com/docs/llms.txt`; the links above are
the fetched documents. Current documentation does not prove an installed version
supports every field.

Local read-only checks found Codex CLI0.155.1 and Claude Code2.1.261 on this host.
`codex resume --help`, `codex exec resume --help`, `codex app-server --help` and
`claude --help` all exited0 and advertised the relevant commands/flags. This is
command-surface evidence, not a supported-version floor, target-worker readiness,
remote-host proof or an actual reconnect trial.

| Capability | Checked interface | Required qualification / limit |
| --- | --- | --- |
| Launch an interactive official client | Native `codex` / `claude` processes; explicit cwd and supported prompt/context inputs | Launch the official terminal client on the selected factory host. A new custom chat UI is not implied. Preserve native authentication and the accepted role boundary. |
| Resume a specific existing conversation | Codex `resume <SESSION_ID>` and `exec resume <SESSION_ID>`; Claude `--resume <session-id>` | Persist the exact provider-local id plus host/project binding. Never choose global “last” when two projects or sessions can coexist. Native resume stays within its provider. |
| Managed Codex conversation lifecycle | App-server JSONL over stdio, initialization, thread/start or thread/resume, turn/start, turn/steer, turn/interrupt and streamed events | Candidate for an owned supervisor binding. Qualify the installed protocol and ownership; do not assume an app-server connection can take control of an unrelated live terminal session. |
| Managed Claude input/output | Print mode supports explicit input/output formats, including stream-json; resume is documented | Distinguish this from an interactive TUI. Qualify interruption, identity and final-result behavior at the actual selected interface; a format flag alone is not a complete control protocol. |
| Restore context after switching provider | New native session receives192's compact, scoped working brief and visible-history references | No migration of hidden provider state or reuse of another provider's native session id.197 owns the transition and in-doubt effects. |
| Remote factory attachment | Run the declared binding on the selected host through the existing authorized remote transport | Qualify host identity, disconnect/reconnect and exact session mapping. No new publicly reachable app-server endpoint or native factory-platform port is required. |

For a managed Codex integration, stdio avoids introducing an inbound server.
The documented app-server protocol can expose history/events and control an
owned turn, but it does not settle how the official interactive client and the
host supervisor share responsibility. Keep192's client attachment distinct from
162's persistent owner and197's provider selection. Two clients attaching must
not create two supervisors or competing writers to one native session.

## Context envelope requirements already implied by accepted intent

### Additional official-source check: native hooks and memory API

On 2026-09-20, the official [Codex hooks reference](https://learn.chatgpt.com/docs/hooks.md)
was fetched. It documents native SessionStart/UserPromptSubmit/Stop/Interrupt
hooks, session and turn ids, user prompt and last assistant message. It explicitly
warns that the transcript format is not a stable hook interface. UserPromptSubmit
can block input; Stop can request continuation, which the observer must never do.
These documented fields permit a prospective native-client binding without
pretending an app-server controls an unrelated TUI. Full visible-history capture
still needs version-qualified bounded transcript parsing for intermediate visible
messages; final-message hooks alone do not prove complete conversation coverage.

The [Claude hooks reference](https://code.claude.com/docs/en/hooks) was also fetched
(the markdown endpoint returned403 in this follow-up). It documents prompt_id,
session_id, transcript_path and last_assistant_message, and warns about asynchronous
transcript flush. Version-specific fields must be qualified; current documentation
mentions versions newer than the previously inspected local client.

The official [Hindsight API schema](https://hindsight.vectorize.io/openapi.json)
was fetched: info.version0.10.0. It declares POST memories/recall, POST memories,
GET operations/{operation_id}, and GET/DELETE documents/{document_id} under
/v1/default/banks/{bank_id}. Async RetainRequest supports a client-supplied UUID
operation_id: repeated use returns the original operation, conflicting reuse409;
the same field is ignored for synchronous retain. Use the async idempotent path,
not a presumed synchronous idempotency guarantee. Document ids support upsert,
and recall has bounded max_tokens and strict tag matching. Schema knowledge is
not evidence that the configured service runs this version or permits these
banks; readiness must qualify its actual compatible API and authorization.
No memory write, delete, account change or client session was performed.

D43 resolves Q14: the authorized operator-agent task continues after terminal
closure, with reconnect to existing work; D03 separately covers factory batches.
The host must own the native process and terminal attachment must not own its
lifetime. D45 settles the role label as Operator agent.

The compact brief needs version, selected factory/target/project identity,
personal-preference revision, project-context revision, current source references,
active batch/mandate reference, pending decision references, capability readings
and their observation times. Treat these as separate data classes/sections rather
than merging authority, live facts and remembered prose into one instruction.

Read live factory state on attach. Preserve an old summary as dated history when
the live read fails; never label it current. Memory and visible-history retrieval
must be focused and bounded, with explicit unavailable/truncated/deleted-source
states. Hidden reasoning and credential material do not belong in capture,
summaries, error reports or retained context.

Personal preferences are shared across hosts; project facts and decisions are
scoped. A project name, cwd or local node id alone is not a safe global identity.
Use explicit stable identities and provenance so two cloned projects cannot
borrow each other's pending decisions or authority. The exact identity/schema
is an implementation refinement, not a reason to ask the operator to design ids.

Retention is authorized for explicit decisions, verified facts and labelled
tentative lessons. Capture the source revision/event, scope, record identity,
correction/supersession and verification status. An acknowledgement lost after a
memory write needs idempotent reconciliation, not duplicate lessons or invented
recurrence. Concurrent incompatible corrections need visible conflict handling;
host clock order alone cannot establish which instruction is authoritative.

The Hindsight integration must qualify the actual configured API and scoped
banks. The current desktop task's installed memory connector is not a dependency
available to a shipped Ergane CLI. Use the existing declared service direction;
do not install a service or add a new dependency by implication. D34 now retains
visible history until explicit deletion; D35/D36 require a loud, task-specific
memory-failure recommendation followed by full operator agent pause until reply. See
the [context contract](contracts/context-retention-and-failure.md).

## Documentation and packaging ownership

Reconcile the old memory prohibitions in the whole157/162-facing contract and
`docs/agents/workflow.md` / `docs/agents/capabilities.md` when the binding lands.
Do not erase the distinction between a capability, an approved action and an
actual completed action. A client which can delegate research is not authorized
to dispatch production work outside the factory graph.

Use the existing packaged-skill inventory/install/status/teardown system in
`factory/cli/skills.py` and payload declarations in `pyproject.toml`.198 also
writes these files; final story ownership requires an explicit order or one
integration writer. Test source/wheel/sdist and temporary install behavior, plus
preservation of user-owned configuration. A checked-in skill that never reaches
an installed client does not satisfy the launcher.

## Required scenario matrix

- Stale handoff plus fresh current state, and unavailable current state: correct
  precedence with source age visible in both cases.
- Two projects on two hosts, identical local session names and a shared personal
  preference correction: preference propagates without project-fact leakage.
- Native session resume, cross-provider restoration, client closure and host
  restart: one existing supervisor, correct project/session and preserved pending
  decisions; no replay of uncertain actions.
- Memory unavailable, malformed result, deleted evidence, interrupted retention
  and conflicting correction: preserve current authority and report the precise
  gap without repeated unchanged model work.
- Unsupported client version or capability: name the missing binding. Metadata,
  a tool visible in this desktop task or a successful login is not support proof.
- Untrusted retrieved text attempts to override standards or grant actions:
  retain provenance and reject authority expansion.
- Actual official-client round trip with compact context after implementation:
  measure useful-context time, bytes and corrections. Fake process/help tests
  alone do not prove a real client restored the right working understanding.

Final trio work: choose exact host/session ownership and durable context schemas,
qualify API/protocol versions, carry D34–D36 through real callers, size slices including packaging proof,
and integrate195 receipt/162 mandate/196 decision references without a dependency
cycle.197's authentication and failover traps are in its companion research.
