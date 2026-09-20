# Implementation Plan: Native bindings, memory pause and delegation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US4 | 192-US4 | Codex launches with current context and exact native identity |
| US5 | 192-US5 | Claude provides the same contract through its actual native binding |
| US6 | 192-US6 | Memory failure pauses the work and offers a grounded decision |
| US7 | 192-US7 | Delegation carries bounded research authority and returns evidence |
| US8 | 192-US8 | Installed local and remote clients receive one coherent contract |

Required landed packages:

- [206: Native owner and terminal results](../206-native-session-ownership-consumes-terminal-results-once/spec.md).
- [205: Context storage and Hindsight](../205-operator-context-and-memory-retain-scope-and-provenance/spec.md).
- [203: CLI and LAN batch controls](../203-batch-controls-use-one-service-in-cli-and-lan/spec.md).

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
| US4 | Fetched official Codex native hook/resume contract;124 bounded source-reader conventions | New `factory/operator/providers/codex.py`, `codex_history.py`, `hooks/codex.py`; unique provider fixtures/tests |
| US5 | Fetched Claude native hook/resume/settings contract;124 collector safety conventions | New `factory/operator/providers/claude.py`, `claude_history.py`, `hooks/claude.py`; unique provider fixtures/tests |
| US6 | D35/D36;162 action fence; existing guarded escalation identity as later196 transport precedent | New `factory/operator/pause.py`; session owner, both provider guards, operator noun and host state integration |
| US7 | Existing scoped worktree/salvage patterns; D13 role boundary; actual native noninteractive client interfaces | New `factory/operator/delegation.py`, `delegate_runner.py`; operator noun/host integration; isolated planning workspace tests |
| US8 | `DECLARED_SKILLS`, `source_inventory`, `wheel_inventory`, `install`, `skills_status` in `factory/cli/skills.py`;198 packaged refinement procedure;157 docs | New `.agents/skills/operator-agent/` payload and portable compatibility entry; skill inventory/package mappings; remote attach plumbing in `transport.py`; `docs/cli/operator.md`, `docs/agents/workflow.md`, `docs/agents/capabilities.md` |

## US4/US5: provider-specific native bindings

Both modules implement the same owner protocol but qualify their actual native
capabilities independently. Preserve official authentication and159 credential
owner rules; no copied credential store, forced login mode, shared-profile logout,
paid-key probe or new permission-bypass default.195 receipts distinguish native
executable/version, selected account route, required hooks/history/interrupt/
redraw support and observed host.197 later owns automatic provider selection.

Codex uses native interactive launch and exact `resume <session-id>`.
Claude uses native interactive launch and exact `--resume <session-id>`.
Their machine-readable noninteractive modes are available for delegated
headless tasks, not substitutes for the user's TUI. App-server protocol is not
used to seize an unrelated TUI. A new native id is captured from its qualified
session-start surface before being published as resumable.

Install only Ergane-owned hook definitions/settings through the established
ownership-aware setup contract, preserving user files and unrelated hooks.
Codex loads hooks additively across config layers and requires native trust of
a changed non-managed definition. Report that real setup requirement and
qualification state; never silently set `--dangerously-bypass-hook-trust` or
rewrite a trust database. Prefer an owned, explicit config layer supported by
the qualified version; if it cannot isolate the intended definitions, refuse
with a setup diagnostic. Claude uses its supported explicit settings overlay.
No user event-command registry is added: these are fixed internal bindings.

Session-start/compaction hooks request a32KiB scoped brief. Current live factory
facts come from bounded195/162 read surfaces; absent current data is labelled
unavailable beside historical context. All memory prose is labelled source
data, not new system authority. Native provider input can contain only the
current task's actual permission references, not remembered approvals.

User-prompt and last-assistant-message hooks capture public conversation
boundaries with native ids. Intermediate visible assistant messages require a
version-qualified incremental transcript reader: Codex documentation explicitly
does not promise a stable transcript schema, and Claude warns of delayed flush.
Parse only known user/visible-assistant message variants; reject reasoning/
analysis fields before retention. Preserve source-generation offsets, chunk
large visible messages, deduplicate hook/transcript overlap and reconcile final
flush. Read max256KiB per tick and bounded parser depth/state; incomplete writes,
oversized unsupported structures, rotation and new formats report gaps instead
of guessing. Capturing the final assistant message alone is not full history.

Native hooks returning context are only the explicit context-binding hooks;
124's observation hooks remain non-directive. Memory pause guards use documented
prompt/tool blocking behavior where supported, plus owner-enforced fencing;
a skill saying 'stop now' alone is insufficient. No Stop hook automatically
re-prompts the model. Persist capture before acknowledgement when possible;
a failure invokes US6's failure path and never reports unsaved text retained.

Qualify actual Linux process ownership, native close/detach/redraw/resume,
supported visible-history formats and pause/control behavior for each declared
version. CLI help, upstream docs and stub protocols are planning/fixture evidence,
not proof of current installed support.

## US6: durable memory pause and bounded decision

`MemoryPause` belongs to Ergane session/work generation, not a provider process.
Persist pause id/revision, failed capability/scope, known available local and live
evidence, current task dependency classification, recommendation, owned action
state and offered choices. Empty successful recall creates no pause.

Produce one prominent task-grounded report. If the needed context cannot be
established, recommend waiting; if current scoped inputs suffice, describe
exactly what remains feasible and the missing-context limits. Do not fabricate
a confident recommendation from stale summaries. A deterministic report can
use the task's declared inputs/dependencies; at most one already-authorized
bounded interpretation may formulate it before the required pause, with no new
external work or actions.

Enforce all operator-agent work paused: stop new native prompts/tools/delegates,
preserve/fence current owned execution and propagate to child tasks. Preserve
uncertain external effects for reconciliation. A technically unconfirmed stop
is shown as stopping/uncertain and blocks replacements; it is not hidden as
success. Unrelated approved factory batches, deterministic monitoring and urgent
factory notifications continue under their own authority.

US6 provides guarded local choices `retry_memory`, `proceed_with_local_context`
and `keep_paused` through `ergane operator resume` bound to pause/session/
generation/revision. Persist one reply and effect intent before action.
Retry-memory resumes only after a valid current scope/recall result; proceed
records the exact acknowledged limitations for this work/pause; keep-paused
does not schedule another attempt. Repeated/stale replies refuse/idempotently
return their prior result. This API is a consumer boundary for 196's Telegram/
LAN shared hold transport, not a rival notification inbox or authority store.

Service recovery, reattach, host restart and197 failover do not clear this pause.
A new outage after an authorized reduced-context continuation needs its own
current decision; the old reply is not a standing memory opt-out.

## US7: bounded non-production delegation

Add an owned child-task service for research/refinement/review with parent
session/work generation, bounded purpose/inputs/output paths, role, configured
provider capability, authority reference and cancellation/pause inheritance.
Default at most2 active delegated tasks, common configurable finite maximum;
honor real credential-owner contention rather than calling it an outage.

Research/review run against a read-only source snapshot with a separate writable
artifact directory. Refinement uses an isolated planning worktree with declared
spec/doc write paths. Prevent production edits and external dispatch/publication
with actual sandbox/tool permissions and guarded services; prompt text alone
is not enforcement. Return a proposed diff/artifact to the parent for the
authorized refinement action; do not overwrite concurrent operator edits.
Native child clients have no unscoped notification, credential mutation, shared
service administration or factory implementation grant.

Headless official-client invocation is owned by the same session-control/
provenance contract; it is not a second Temporal factory builder. The parent
can delegate only work already authorized under its scope, and unresolved
product intent remains a bound operator question. Review findings are evidence,
not the factory judge's independent approval.

Expose typed `submit_child(request)`, `inspect_child(task_id,generation)` and
`stop_child(task_id,generation,effect_id)` on this owned service. The request
carries parent authority, role, current source snapshot, declared output scope,
provider/profile, finite execution deadline and stable task/effect id; receipts
retain actual native/process generation, start certainty and terminal evidence.
Submit deduplicates rather than launching another child on lost acknowledgement.
213-US1 consumes this API for bounded read-only interpretation; it owns the
purpose/result schema and final worker registration.

Persist intent/result/evidence by stable task id. A lost result acknowledgement
does not rerun work blindly. Parent pause/stop fences children with preservation;
terminal detach alone leaves authorized work running. Child crash/in-doubt
status is reported for 193/196, not automatically reclassified into another
budget. Fixed capture and context policy also apply to child sessions.

## US8: remote transport, packaging and coherent documentation

Add remote attach using an explicitly configured existing SSH target with
normal host-key verification and authenticated remote `ergane operator`
endpoint. Do not install SSH, accept unknown host keys automatically, open a
public server or interpolate model-provided shell strings. Use constant remote
command plus bounded structured stdin; shell-quote configured fixed arguments.
Resolve native executable/runtime/store on the remote host, and compare its
identity receipt before attaching. Local cwd is never remote project identity.
Remote input and transport loss follow the same one-writer/no-replayed-input
contract. A remote session owner keeps authorized work running through disconnect.

Package `operator-agent` skill through the existing source/wheel/sdist inventory,
portable Codex/Claude placement, collision-aware install/status/teardown and
explicit native hook/settings setup. Preserve unrelated user settings,
authentication and trust choices. Test built artifacts outside the repository,
not only editable installs.

Reconcile157-facing docs and old162-facing memory/continuation prohibitions in
the full installed contract. State actual ask/delegate/recall/schedule/notify/
render/stop/publish bindings, with unavailable modes explicit. Scheduling stays
with 162/Temporal;196 supplies guarded decision transport; browser/artifact
viewing uses available native/external open capability and must not pretend a
desktop-private renderer ships with the CLI. Publishing/production dispatch
still needs its actual authority. Do not alter immutable historical specs or
decision entries to pretend the new feature existed earlier.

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

Implementation+proof estimates: 205-US1 30–45KiB; 205-US2 35–50KiB; 206-US1 40–55KiB;
US4/US5 each30–45KiB; US6 30–45KiB; US7 35–50KiB; US8 30–45KiB. Check actual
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
