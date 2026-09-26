# Data and evidence

Ergane records what ran, what was measured and what landed in different places.
This guide maps those sources at buildout revision
`91213ff31f055e04372cbd5d7c43786312b3637a`. An absent source is an evidence gap;
it is not a zero, a failure verdict or permission to reconstruct a plausible value.

## Sources of truth

| Question | Owning source | Supported starting point |
| --- | --- | --- |
| What work was requested? | Spec trio and the execution's frozen graph/configuration | [Spec](cli/spec.md), [build](cli/build.md), workflow start input |
| What is this execution waiting for? | Temporal workflow state/history | `ergane build status`, `ergane roadmap status`, Temporal UI |
| What code exists and where did it land? | Git commits/ancestry and observed forge outcome | `ergane spec landed` with the intended branch, `ergane build salvage` |
| What did the gates and judge decide? | Verification store and scoring evaluations | `ergane build attempts`, [attestation packets](attestation-packets.md) |
| What usage was measured? | Usage ledger and source-specific observations | [Usage](cli/usage.md) |
| Which invocation produced this evidence? | Attestation launch journal and readiness receipts | `ergane attestation show` with an explicit subject/revision |
| What can be investigated offline? | Immutable packet revisions and terminal observability bundles | [Packets](attestation-packets.md), [bundles](observability-bundle.md) |
| Which defect observations recur? | Doctor's findings ledger | [Findings](cli/findings.md), observing its write caveat below |

An observability bundle is a projection of these authorities. Packet digests prove
internal integrity, not correctness of the software or authenticated authorship of
an attached report. A branch test does not establish merge-group qualification.
A passing verification does not establish landing, release, or deployment.

## Identities that must travel together

An attempt number is an ordinal within context. Joining on `epic_id`, `node_id`
and `attempt` alone can combine different executions or activity deliveries.
The current [LaunchRecord](../factory/attestation/models.py) makes these distinctions:

| Identity | What it distinguishes |
| --- | --- |
| Canonical target, spec revision and fingerprint | Repository and exact requested content |
| Epic ID, workflow ID and run ID | Logical work from one Temporal execution |
| Node ID | Story within that execution |
| `invocation_id` | One recorded launch, including keyless launches |
| `ladder_ordinal` | Semantic repair position |
| `launch_ordinal` | Launch sequence, distinct from semantic repair position |
| `phase`, `form`, resolved rung | Builder/scorer purpose and actual persona/runner/route/model selection |
| Scoring job, call ordinal and delivery identity | A scoring job from a bounded re-ask or transport delivery |
| Base, attempted and verified commit | Starting code from the candidate and revision actually tested |
| Packet subject and content revision | Immutable evidence selection from a later successor packet |

[JudgeEvaluationRecord](../factory/attestation/models.py) binds evaluations to an
invocation, criteria fingerprint and tested revision. Readiness receipts describe
the serving worker and admission checks at that launch; cached readback does not
authorize another action. Older rows can lack these fields. Report that absence
rather than filling it from today's registry, branch tip, clock or another run.

The [glossary](../CONTEXT.md) distinguishes attempt, launch, verdict, landing and
attestation. [Build attempts](cli/build.md) also explains historical output limits:
for example, a missing store can produce an absence message rather than a JSON list.

## Locate the actual state before reading it

There are several roots, not one interchangeable directory:

| Location | Contents and resolution |
| --- | --- |
| Runtime root | Worktrees, per-node homes, process handles and transcripts; `ERGANE_ROOT`, legacy `FACTORY_ROOT`, then `.ergane`/legacy `.factory` selection |
| Usage store | `ERGANE_LEDGER_PATH` or legacy `FACTORY_LEDGER_PATH`; inspect worker configuration and the invoking reader's resolver |
| Verification store | `ERGANE_VERIFICATION_DB_PATH` or legacy `FACTORY_VERIFICATION_DB_PATH` |
| Attestation journal | `ERGANE_ATTESTATION_DB` or legacy `FACTORY_ATTESTATION_DB`; packet CLI can use an explicit `--root` containing `attestation.db` |
| Engine state base | `ERGANE_STATE_HOME`, legacy alias, then `XDG_STATE_HOME` or `~/.local/state`; registry and supervision/deployment state live beneath `<base>/ergane/` |
| Temporal history | Managed native default `<state base>/ergane/temporal/dev.db`; experimental container layout uses `engine.db` in the same directory |
| Operator context / credential ownership | Declared operator-state roots and owner/session identities; these are private state, not arbitrary node homes |

The modern environment name wins over its legacy alias. Managed setup supplies
resolved paths, but standalone store modules still retain legacy `.factory/*.db`
defaults. Setting only `ERGANE_ROOT` is not proof that every standalone reader
selected the same database. Capture effective declarations before comparing reports.
Use [environment](cli/env.md), [configuration](configuration.md), and
[worker](cli/worker.md) to identify the deployment being inspected.

Source resolvers are [env.py](../factory/env.py), `resolve_env_path`;
[worktree.py](../factory/workgraph/worktree.py), `select_factory_root`;
[registry.py](../factory/registry.py), `resolve_state_home`; and
[journal.py](../factory/attestation/journal.py), `journal_path`.
The observation path must not initialize an absent store just to answer “missing.”

At this revision, `ergane findings list` is an exception to a purely observational
interface: its handler opens the writable store and can reconcile promoted findings.
Do not use it as a guaranteed no-write probe. The [findings reference](cli/findings.md)
and [instruction proposals](instruction-amendments.md) make that limitation explicit.

## Evidence files, privacy and retention

Attempt archives normally live at
`<runtime root>/transcripts/<epic>/<node>/attempt-<n>/`. They can contain prompts,
model output, diagnostics, private paths and session material. Per-node homes
and credential-owner candidates are even more sensitive. They are not ordinary
repository documents or public test fixtures.

Codex captures `codex-events.jsonl` separately from `codex-stderr.log` and records
raw-retention status. Structured decoding decides final-message and usage evidence;
prose, stale rollout files and stderr are not substitutes. See
[codex_events.py](../factory/workgraph/codex_events.py) and
[codex_evidence.py](../factory/usage/codex_evidence.py), `read_codex_usage_evidence`.

Attestation archives retain a manifest, report, digests and selected evidence.
Raw runner transcripts and homes are excluded. Attachments are opaque: validation
checks bounds, identity, containment and integrity, not the truth or safety of
all content. Text rendering redacts recognizable sensitive values; it does not
redact opaque attachment bytes. Choose attachment contents before publishing.

Packet revisions are immutable. New attachments produce successor revisions,
and rollups explicitly select their story revisions. `retention: preserve` is
the default; `days:<positive-integer>` records intent rather than running a blanket
cleanup. A failed finalization can retry from retained evidence; it cannot recreate
already-lost input by rerunning coding, scoring or reports. See the
[packet operations guide](attestation-packets.md).

Observability schema v1 retains run directories until explicit archival/removal.
`latest.json` is a discovery pointer, not a retention rule. Bundles omit full
prompts, model output and gate output. They record unknown measurements as `null`.
Phase totals are overlapping work-seconds; use `covered_union + uncovered` to
reconcile wall time rather than summing phase totals. See the
[bundle contract](observability-bundle.md).

## Read usage without overstating it

The ledger separates `usage_source`, `usage_status` and `cost_basis`. Measured
subtotals can be useful while complete totals remain unknown. Legacy rows remain
legacy unless a separately reviewed reconciliation establishes better evidence.
A successful spend-log request alone does not prove complete request detail.

Gateway accounting uses gateway records and independently measured cost. Current
Codex CLI token evidence is tied to the captured attempt; on a gateway route it
can corroborate rather than replace gateway accounting. Subscription charges,
unsupported request counts and missing token fields remain unknown. Neither a
successful process nor an available transcript establishes complete billing data.
The [usage reference](cli/usage.md) gives report semantics and the separate
historical-reconciliation preview.

## Backup and recovery boundary

There is no qualified, general one-command backup/restore or tier-migration
procedure in this baseline. Exported packets and bundles support offline
investigation; neither is a backup of Temporal execution or live credentials.
Do not present a copied directory as a tested recovery plan.

For a separately authorized backup/restore exercise, establish a quiescent
boundary and record the exact worker revision, configuration, persona registry,
Temporal history location, every database path, registered repo path, Git refs,
retained evidence and credential-owner generation. Include the generated deployment
artifacts needed to interpret those paths. Keep sensitive material private.

SQLite WAL state, active processes and mutable credential candidates make a casual
copy of a live `.db` or home incomplete. Native and container Temporal databases
are distinct; never point two servers at one file. A restore qualification must
prove matching execution identities, readable stores/archives, preserved code,
valid ownership and controlled continuation without duplicate effects. A checksum
alone does not prove that. [Operations](operations.md) and
[release process](release-process.md) describe the surrounding lifecycle.

For schema and integration work, consult the current store modules and tests,
not only the bootstrap SQL contracts preserved under historical specs. New fields
must retain old-payload/read compatibility where the owning subsystem requires it.
