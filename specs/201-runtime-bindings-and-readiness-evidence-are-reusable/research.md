> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Launch readiness — checked source and remaining contract decisions

Checked 2026-09-20 against planning baseline
`7cfa628139718fe79b13624b1f157d01c166c994`. This is refinement evidence, not a
successful deployment check. No service, credential, live store or worker was
changed. The spec remains draft; its first complete plan/tasks now use these
checked seams. The narrow 129 overlap is resolved by non-creating projection
without enrolling broader root/store unification. Whole-release integration and
actual implementation qualification remain pending.

## What the current callers actually prove

| Existing seam | Checked behavior | Consequence for 195 |
| --- | --- | --- |
| `factory/cli/nouns/build.py` — `_run_preflight`, `_start_epic` | Direct launch checks prompt assembly, landing readiness, engine identity and aliases on the command's host before starting the workflow. | A CLI-host result must name that host. It cannot certify the worker which eventually runs an activity. Keep early diagnosis, then enforce relevant requirements at the actual execution boundary. |
| `factory/activities/roadmap_activities.py` — `preflight_spec` | Roadmap preflight runs as a worker activity. | It improves locality but does not prove that a later agent or judge activity runs on the same worker. Both dispatch paths need the same requirement contract; the final caller needs its own binding check. |
| `factory/cli/nouns/build.py` — `_worker_advertisement`, `skew_refusal` | Reads a running epic's advertised worker revision. No readable epic produces a distinct unreadable result, which `_start_epic` deliberately does not refuse. A readable missing revision and a known mismatch refuse. | Preserve the existing empty-floor distinction in legacy behavior. An old epic's worker is not universal evidence for all workers on the task queue. An empty floor must not require starting a sacrificial epic to obtain readiness evidence. |
| `factory/supervision/engine_identity.py` — `EngineIdentity`, `read_identity`, `engine_skew` | File carries package version/start time/image identity. Missing or malformed identity returns `None`; absence is not skew. | Distinguish unavailable evidence from agreement. This file does not contain the worker's boot git revision and cannot substitute for it. |
| `factory/worker.py` — `_worker_revision`, `_WorkerRevisionInterceptor` | Captures the imported worker code revision at boot and stamps workflow input. | Carry boot identity as a frozen fact. Separately observe current code/config when needed; do not recompute historical identity from today's tree. Worker deployment/registration changes require a drain/restart barrier in the release plan. |
| `factory/activities/agent_activities.py` — `run_agent_attempt`; `factory/workgraph/models.py` — `AttemptContext` | The activity resolves its runtime root, derives the activity-delivery session id, then invokes the selected adapter. Context already carries target, runner, route and invocation id. | Put the last builder check before the adapter starts. Preserve delivery/session distinctions and existing launch-failure handling; a refused pre-agent launch is not a failed builder attempt. |
| `factory/activities/verify_activities.py` — `RunJudgeInput`, `run_judge` | Scoring has a separate activity and explicit backend, route, model, effort, tested revision and invocation identity. | Checking the builder alone is incomplete. Bind readiness at the scoring call as well; a scorer readiness problem is not an approval or a code rejection. Spec194 owns pending-review orchestration. |

## Runtime identity has an observable side-effect trap

`factory/workgraph/worktree.py` — `resolve_factory_root` honors new/legacy
environment names, then selects the current or legacy directory. With neither
present it creates the current directory. Its defaults and relative overrides
remain relative. `factory/activities/agent_activities.py` — `factory_root` explicitly
documents resolution against the worker's working directory.

The ledger, verification and attestation paths have independent resolvers:
`factory/activities/usage_activities.py` — `_ledger_path`, `_journal_path`;
`factory/activities/verify_activities.py` — `_store_path`;
`factory/attestation/journal.py` — `journal_path`. A runtime-root field alone does
not prove that every reader and writer uses the same stores. The CLI contains two
definitions named `_verification_store_path`; the later definition is the active
binding and must be checked when implementing its consumer.

The receipt must report the actual absolute value and provenance of each binding.
It must neither call a creating resolver as an observation nor open a writable
SQLite connection merely to inspect readiness. Do not silently migrate stores,
prefer a newly empty location over existing data, or resolve a remote worker's
relative path against the CLI's directory.

129 remains a draft with five stories covering root anchoring, store defaults,
readiness and lifecycle/read consumers. None is assumed available. The full
resolver change is not automatically enrolled in 0.7 by a reuse citation. Before
the 195 trio is final, choose a concrete source-ownership disposition: narrowly
reuse/factor a non-creating projection at existing resolvers, or make specific
129 work a declared prerequisite. Requiring manual absolute-path repair for every
launch is not an accepted product decision or an adequate hidden substitute for
the operator reliability goal.

## Reuse launch identity; attach readiness evidence

`factory/attestation/models.py` — `LaunchRecord`, `RungSelection` already freeze
target/spec/workflow/node/invocation/rung/phase identities.
`factory/attestation/journal.py` — `record_launch` checks canonical frozen fields
under an immediate transaction and rejects a conflicting re-use of invocation id.
`factory/activities/usage_activities.py` — `issue_attempt_key` records launch
identity before key issuance, including keyless subscription launches.

195 should attach versioned readiness evidence to this identity, not add a rival
launch journal or rewrite existing rows. An advisory preflight receipt and a
receipt checked at actual execution have different authority and must say so.
Redelivery can change the execution host and session; its evidence must not
overwrite an earlier observation. Legacy missing evidence stays unavailable.

The workflow's credential-owner/key brackets already provide teardown paths.
If a final guard runs after admission, refusal must close those brackets unless
the existing process-fence contract requires retaining an owner. Merely adding a
check before `adapter.run_attempt` without testing cleanup is insufficient.

## Capability evidence is role-specific and expires

`factory/workgraph/credential_status.py` — `CredentialStatus` distinguishes
runner, route, source, checks, issues, remedies and qualification. Offline
credential validity does not qualify a real provider account. Reuse redacted
status and credential-owner generation; never hash, copy or expose credentials
as a cache identity.

`factory/verify/codex_judge.py` — `_require_tool_isolated_model` uses the bounded
local bundled model catalog to require the exact model and reasoning effort for
the private Codex scorer. This is evidence for that specific role and capability,
not general model availability. Preserve spec191's actual strict scorer path.
No new model call, paid canary or builder/judge fallback follows from a cache miss.

Cache only reusable static evidence. Include the relevant executable identity,
configuration/policy digest, worker/deployment identity and credential-owner
generation. Store check time, expiration and evidence kind. Recheck dynamic
admission/owner state at use; do not cache “owner free” as future permission.
An executable change, config change, owner replacement, expiration or unavailable
identity invalidates the affected result. Unknown is not an unsupported
combination and neither is a successful connectivity experiment.

Exact schema, check bounds/expiry and required-tool declarations are still
implementation refinement. Client capability support belongs to192; the shared
receipt format must allow an explicitly unavailable capability rather than
inventing undocumented client APIs.

## Related work dispositions

| Work | Planning disposition |
| --- | --- |
| 129 runtime/store unification | Draft, not reusable implementation. Resolve the narrow source overlap described above before declaring the 195 graph. Do not enroll all five stories by implication. |
| 138 channel/readiness checks | Draft. Notification-channel proof and read-only host battery are distinct from invocation readiness. Reuse a landed implementation only if its status actually changes; otherwise specify the needed narrow checks directly. |
| 145 host on-ramp | Draft. Its Temporal page, requirements guidance and secured endpoint stories are not prerequisites merely because the receipt names host evidence. No provisioning scope is added. |
| 154/155/156/159/180/181/188/190 and implemented191 path | Reuse current runner/route, skew, credential ownership, frozen launch identity, revision and deployment/scorer evidence at their actual boundaries. Do not turn historical frontmatter alone into a new dependency. |
| 192/197 | Consumers of role/capability evidence. Their operator subscription choices must not mutate frozen builder/judge tuples. |
| 194 | Owns review waiting/retries; 195 supplies a typed readiness failure with the same candidate/route identity. One failure must not acquire two retry owners. |
| 198 | Writes shared preflight code. Give the final shared integration to one story or add an explicit landing order; per-epic contention analysis cannot coordinate two epics. |

## Acceptance matrix required in the eventual trio

| Fixture / negative control | Required observation |
| --- | --- |
| CLI and execution hosts differ; two workers have different deployments | CLI-only success cannot authorize the actual caller. The selected builder/scorer checks its own binding before a provider call. |
| No running epic | Evidence names an empty/unavailable advertisement; no fabricated worker identity and no sacrificial agent invocation. |
| Neither runtime directory exists; legacy-only data; both names exist; explicit external stores | Read-only receipt creates/migrates nothing and names actual provenance, ambiguity and unavailable readings. |
| Same invocation is redelivered after worker/config/credential-owner change | Old receipt is retained; stale identity cannot authorize the new delivery. No duplicate journal identity or leaked owner/key. |
| Required executable missing; known runner/model/role conflict | Typed refusal before the producer/scorer call; precise remedy and zero fabricated attempt/review success. |
| Credentials structurally valid but unqualified provider/model | Qualification remains unavailable; offline success is never reported as provider approval. |
| Relevant cache-key component changes individually; unchanged repeat | Only valid static results are reused; dynamic ownership is rechecked; no provider experiment occurs. |
| Declared expected story size differs from the actual frozen diff bound | Report the estimate as an estimate and the resolved bound with source. A missing estimate does not become a measured zero or permission to compress scope. |
| Malformed or secret-bearing probe output | Bounded typed failure, no raw credential/command/prompt leakage and no silent success. |
| Legacy workflow payload and replay | No newly required field is fabricated, no new command is inserted into old history without versioning, and old launch identity remains immutable. |

These cases sharpen the existing requirements; they do not settle open product
questions by recommendation. A complete trio still needs exact story ownership,
size bounds including evidence, activation/compatibility policy, and validation.
