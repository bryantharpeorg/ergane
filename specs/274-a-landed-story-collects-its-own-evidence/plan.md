# Plan: A landed story collects its own evidence

## Reviewed source

Reviewed at `3d886042beb2deeca6e8aaa9795b55c68fcebd96` on `ergane-buildout`
(the live worker's revision). This spec's own pull request adds D-088. Recheck
every anchor by symbol at your assignment base. The line numbers are hints.

**Packets (US1)**
- `factory/attestation/archive.py:353` — `_usage_rows` (reads `root / "usage.db"`)
- `factory/attestation/archive.py:163` — `_selected_launches`; `factory/attestation/archive.py:409` — `export_packet` (the first selected launch supplies the spec identity, and the predecessor is chosen at `factory/attestation/archive.py:555`)
- `factory/attestation/archive.py:398` — `_read_existing_manifests`
- `factory/attestation/attachments.py:96` — `attach_attachment` (the launch check at `factory/attestation/attachments.py:124`, the repeat check at `factory/attestation/attachments.py:138`)
- `factory/attestation/journal.py:224` — `journal_path`; `factory/attestation/journal.py:375` — `read_launches` (ordered by `launch_ordinal`, which restarts in every epic run)
- `factory/attestation/models.py:20` — `LaunchRecord`
- `factory/attestation/usage.py:90` — `read_usage_evidence` (reads the ledger's `usage_records` and `codex_usage_evidence`)
- `factory/env.py:48` — `resolve_env_path`; `ERGANE_LEDGER_PATH_ENV` (`factory/env.py:19`) and `FACTORY_LEDGER_PATH_ENV` (`factory/env.py:34`)
- `factory/activities/observability_activities.py:53` — the ledger resolution to follow

**Forge (US2)**
- `factory/mergequeue/forge.py:181` — `Forge`; `factory/mergequeue/forge.py:250` — `failing_check_evidence` (the reading pattern); `factory/mergequeue/forge.py:395` — `resolve_forge_for_repo`
- `factory/mergequeue/github_forge.py:66` — `GithubForge`; `factory/mergequeue/github_forge.py:273` — `failing_check_evidence`; `factory/mergequeue/github_forge.py:426` — `_build_github` (the only place a `GhClient` is built)
- `factory/mergequeue/gh.py:204` — `GhClient`; `factory/mergequeue/gh.py:390` — `pr_checks`; `factory/mergequeue/gh.py:636` — `_run_json`; `factory/mergequeue/gh.py:654` — `_run`; `factory/mergequeue/gh.py:691` — `_subprocess_runner` (runs `gh` with `text=True`)
- `tests/fake_forge.py:163` — `FakeForge`
- `SEAM_OPERATIONS` (`tests/test_forge_seam.py:66`); `FORGE_NATIVE_WORDS` (`tests/test_forge_seam.py:79`); `tests/test_forge_seam.py:104` — `declared_names`
- `tests/test_gh_argv_contract.py:96` — `_extract_argvs` (it refuses a method it does not know)

**Intake (US3)**
- `_PACKET_KEYS` (`factory/verify/factory_yaml.py:132`); `factory/verify/factory_yaml.py:1330` — `_read_packet_policy`; `factory/verify/factory_yaml.py:1536` — `load_packet_policy`
- `factory/verify/models.py:324` — `PacketPolicy` (its last field `retention` at `factory/verify/models.py:332`); `factory/verify/models.py:335` — `validate_packet_policy`
- `factory/activities/attestation_activities.py:68` — `collect_packet_evidence`; `factory/activities/attestation_activities.py:92` — `finalize_attempt_packet`; `factory/activities/attestation_activities.py:61` — `_publish` (the record pattern)
- `ACTIVITIES` (`factory/worker.py:116`), with the packet activities at `factory/worker.py:149`
- `factory/workgraph/workflow.py:706` — `EpicInput` (`packet_policy` at `factory/workgraph/workflow.py:776`, validated at `factory/workgraph/workflow.py:1331`)
- `factory/workgraph/workflow.py:1688` — the epic packet call at the end of `run`; `factory/workgraph/workflow.py:1845` — `_finalize_epic_packet`
- `factory/workgraph/workflow.py:4794` — `_packet_id`; `factory/workgraph/workflow.py:4807` — `_finalize_node_packet`
- `factory/workgraph/workflow.py:5436` — the MERGED branch (it sets the landing's merge commit)
- `_RETRIES` (`factory/workgraph/workflow.py:424`), `_PROXY` (`factory/workgraph/workflow.py:503`)
- `factory/workgraph/landed.py:130` — `landed_facts`; `factory/workgraph/landed.py:95` — `LandedFact`
- `factory/cli/nouns/attestation.py:38` — `add_attestation_parser`; `factory/cli/nouns/attestation.py:124` — `_attach_command`

**Rollup (US4)**
- `factory/attestation/rollup.py:72` — `resolve_spec_rollup` (excludes executions of another spec revision)
- `factory/attestation/archive.py:621` — `export_spec_rollup` (with no output it writes `spec/<digest>.zip` under the working directory); `factory/attestation/archive.py:599` — `_atomic_archive_write` (refuses different bytes at one path); `factory/attestation/archive.py:736` — `verify_spec_rollup`; `factory/attestation/archive.py:770` — `_verify_nested_spec_packet`
- `factory/attestation/journal.py:605` — `read_usage_observations`
- `factory/workgraph/landed.py:407` — `fingerprint`
- `factory/activities/roadmap_activities.py:528` — `landed_for_spec`; `factory/activities/roadmap_activities.py:543` — `_landed_from_git` (the landing branch and the no-fetch read to copy)
- `factory/roadmap/workflow.py:1047` — the reap that sets a spec's landed status; `factory/roadmap/workflow.py:1653` — `_landed_status_for`
- `factory/roadmap/workflow.py:1309` — `_dispatch` (reads `read_loop_config` at `factory/roadmap/workflow.py:1418`, and passes `packet_policy` to the child at `factory/roadmap/workflow.py:1491`)
- `factory/cli/nouns/attestation.py:293` — `_rollup_command`

**Tests**
- `tests/test_attestation_lifecycle.py:72` — the packet activity stubs registered by name (the pattern for US3-S9)
- `tests/test_interpreter.py:890` — `ScriptedWorld`; `tests/test_interpreter.py:2064` — `run_epic`
- `tests/test_roadmap_scheduler.py:462` — `RoadmapWorld`
- `tests/test_attestation_policy.py:62` — `test_roadmap_dispatch_freezes_the_manifest_policy` (a roadmap with packets on, in a world that does not register US4's activity)
- `tests/test_worker.py:269` — `test_every_activity_the_workflow_invokes_is_registered`; `tests/test_worker.py:281` — `test_all_four_activity_surfaces_are_registered_whole`
- `tests/test_temporal_payload_shape.py:842` — `test_every_boundary_field_has_a_default_or_is_allowlisted`
- `ENFORCEMENT_WORDS` (`tests/test_final_sweep.py:470`): words no module under `factory/` may spell outside docstrings

## US1 design

**Usage from the ledger.** In `_usage_rows`, the ledger is `root / "ledger.db"`
when that file exists. Otherwise it is
`resolve_env_path(ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV, root / "ledger.db")`,
as `observability_activities.py` resolves it. A missing file still yields no
rows. Nothing names `usage.db` again.

`tests/test_attestation_archive.py` and `tests/test_181_us4_selected_launch.py`
seed `root / "usage.db"` with no ledger variable. Rename that fixture file to
`ledger.db` in both, and change nothing else there. The integration suites
that set `ERGANE_LEDGER_PATH` to `root / "usage.db"` keep working through the
environment branch, unedited.

**`latest_launch(path, target, epic_id, node_id) -> LaunchRecord | None`.**
Add it to `factory/attestation/journal.py`, beside `read_launches`. It
selects the subject's rows and returns the one SQLite recorded last, by
`rowid`, decoded exactly as `read_launches` decodes a row. Share the row
decoding; do not copy it. `launch_ordinal` cannot order launches across epic
runs (trap 9).

**Attach.** Replace the `LIMIT 1` launch read with a read of every distinct
`spec_revision` the subject's launches recorded:
- no launch: refuse "unknown subject", as today;
- the input's revision is not among them: refuse "subject revision mismatch",
  naming the recorded revisions sorted.

For the repeat check, read the existing record's metadata fields. They are
`subject_revision`, `tested_revision`, `run_id`, `producer`, `submitter`,
`claimed_status`, `category`, `relationship`, `attempted_revision` and
`landed_revision`. The outcomes:
- same digest and same fields: return the record, as today;
- same digest and any field differs: refuse "delivery conflict: same delivery
  ID has different metadata";
- different digest: today's refusal.

**Export.** In `export_packet`, take `spec_revision` and `spec_fingerprint`
from `latest_launch`, not from `selected_launches[0]`. Launch history and
receipts still use every selected launch.

Add `packet_chain_head(directory) -> str | None` in `archive.py`. From
`_read_existing_manifests`, a head is a `content_revision` that no other
manifest names as its `predecessor_revision`. With several heads, take the
one ending the longest chain, walking predecessors inside the folder, then
the greatest revision. Use it for the predecessor where the `max(...)` stands
today. Keep the matching-content branch as it is.

## US2 design

**The seam.** Add to `Forge`, in `factory/mergequeue/forge.py`:
- `landed_change_runs(self, landed_revision: str) -> LandedChange`
- `download_run_artifact(self, run_id: int, name: str, destination: Path) -> None`

Add three frozen records beside `RepositoryDescription`, every field
defaulted:
- `RunArtifact`: `name`, `size`, `expired`;
- `DeliveryRun`: `side` (`"proposal"` or `"landing"`), `workflow`, `run_id`,
  `attempt`, `head_revision`, `status`, `conclusion`, `jobs` (a tuple of
  `(name, conclusion)` pairs), `artifacts` (a tuple of `RunArtifact`);
- `LandedChange`: `proposal`, `head_revision`, `landed_revision`, `runs`.

No name may use a word from `FORGE_NATIVE_WORDS` (trap 3).

**`GhClient`.** Add five methods. Each runs through `_run_json` or `_run`
with `{owner}/{repo}` placeholders, as the existing `api` calls do:
- `commit_change_list(sha)`: `api repos/{owner}/{repo}/commits/<sha>/pulls`;
- `workflow_runs(head_sha)`: `api repos/{owner}/{repo}/actions/runs?head_sha=<sha>&per_page=100`;
- `run_jobs(run_id)`: `api repos/{owner}/{repo}/actions/runs/<id>/jobs?per_page=100`;
- `run_artifacts(run_id)`: `api repos/{owner}/{repo}/actions/runs/<id>/artifacts?per_page=100`;
- `download_run_artifact(run_id, name, directory)`: `run download <id> --name <name> --dir <directory>`.

`gh` writes the files itself, so no binary output passes through the
text-mode runner (trap 4). Add one `_extract_argvs` branch for each method in
`tests/test_gh_argv_contract.py` (trap 5).

**`GithubForge`.**
- `landed_change_runs` keeps the merged changes whose merge commit is the
  landed revision.
  - It raises `ForgeError` naming the revision and the count unless exactly
    one remains.
  - It then reads runs for the change's head with `event == "pull_request"`
    (side `proposal`), and runs for the landed revision with
    `event == "merge_group"` (side `landing`).
  - For each side it keeps the greatest run id per workflow name, and fills
    each kept run's jobs and artifacts.
- `download_run_artifact` delegates.

**`FakeForge`.** Model scripted landed changes and artifact files. Its
`download_run_artifact` writes the scripted files under the destination.
US3's tests drive intake through it, so give it a constructor argument or
model field that US3 can script without editing the class.

**Seam tests.** In `tests/test_forge_seam.py`, add
`EVIDENCE_OPERATIONS = {"landed_change_runs", "download_run_artifact"}` beside
`RESET_OPERATIONS`, and union it into `SEAM_OPERATIONS`. Add the three records
to `declared_names`, so their fields are swept for native words. Change
nothing else in that module.

## US3 design

**Manifest.** Add `"intake"` to `_PACKET_KEYS`. Give `PacketPolicy` a last
field, `intake: tuple[IntakeRule, ...] = ()` (trap 2), where `IntakeRule` is a
frozen `{artifact: str, files: str, category: str}` in
`factory/verify/models.py`.

`validate_packet_policy` converts a list of mappings into rules, then checks
each in turn:
- the value is a list: `packet_intake_type`;
- each entry is a mapping with exactly those three keys: `packet_intake_rule`;
- every value is a non-blank string: `packet_intake_value`;
- the category is in Ergane's category set: `packet_intake_category`;
- when `categories` is non-empty, the category is selected:
  `packet_intake_unselected`.

The manifest reader surfaces every refusal as `FactoryConfigError("packet",
...)`, as it does today. An empty list is the default.

**`factory/attestation/intake.py`.** Add
`collect_landed_evidence(root, policy, forge, *, target, epic_id, node_id, landed_revision, packet_id, forge_name) -> IntakeResult`.
`IntakeResult` carries `status` (`attached` or `refused`), `reason`,
`attached`, `skipped` and `revision`.

1. **Subject.** It is `f"{target}:{epic_id}/{node_id}"`. Its revision is
   `latest_launch(...).spec_revision`. No launch is a refusal.
2. **Runs.** Call `forge.landed_change_runs(landed_revision)`.
   - Raise `IntakeUnfinished` while any run's `status` is not `completed`.
   - Return a refusal when a side has no run, when a run's conclusion is not
     `success`, or when an artifact some rule matches has expired.
3. **Download folder.** Work in a fresh folder under `root / "attestation" /
   "intake-work"`, and remove it in a `finally` (trap 10).
4. **Verdict documents.** For each run, attach a canonical JSON verdict
   document as `integration`, skipping it when a non-empty `categories` leaves
   `integration` out. It holds workflow, side, run id, attempt, head revision,
   conclusion and jobs.
5. **Artifacts.**
   - For each artifact, take the first rule whose `artifact` glob matches its
     name (`fnmatch.fnmatchcase`). Download only matched artifacts.
   - Walk the download folder in sorted order. Attach each regular file whose
     path, relative to the folder, matches the rule's `files` with
     `PurePosixPath.match`, under the rule's category.
   - Skip, and add to `skipped`, a link, a file whose resolved path leaves the
     folder, and a file larger than `policy.max_attachment_bytes`.
6. **Attachment fields.**
   - Proposal side: relationship `branch`, attempted revision the head. The
     tested revision is the first 40-hex `tested_sha` or `commit_sha` in that
     run's JSON files that differs from the head. Otherwise it is
     `proposal-<n>-merge@<head>`.
   - Landing side: relationship `merge_group`, tested revision the run's head
     revision, attempted revision the change head.
   - Run id: `f"{run_id}.{attempt}"`.
   - Delivery ID: `f"{side}-{run_id}-{attempt}-{relative path}"`, with
     characters outside `[A-Za-z0-9._-]` replaced by `_`.
   - Producer: `f"{forge_name}:{workflow}/{artifact or 'verdict'}"`.
   - Submitter: `ergane-intake`. Claimed status: the job's conclusion, else
     the run's.
   - Every attach goes through `attach_attachment` with `policy`.
7. **Re-export.** Call `export_packet(root, subject)`, not strict, and record
   it through `record_packet_intent` and `complete_packet` under `packet_id`,
   as `_publish` does.

**Activity.** Add `collect_landed_evidence` in `attestation_activities.py`.
- Its input carries `target`, `epic_id`, `node_id`, `landed_revision`,
  `epic_run_id` and `packet_policy`, every field defaulted (trap 6).
- Root: `journal_path().parent`. Forge:
  `resolve_forge_for_repo(repo_path=target)`.
- Packet id: `f"{epic_id}:{node_id}:evidence:{epic_run_id}"`.
- It raises a retryable `ApplicationError` of type `IntakeUnfinished` while a
  run is unfinished. It returns refusals as data.
- Register it in `ACTIVITIES` on the line after the packet activities
  (`factory/worker.py:150`), not near the roadmap activities (trap 7).

**Workflow.** Insert `await self._collect_landed_evidence(graph)` immediately
before `await self._finalize_epic_packet(graph)` at the end of `run`. It
returns at once unless `self._packet_policy.enabled` and
`self._packet_policy.intake`. Only then does it consult
`workflow.patched("landed-evidence-v1")` (trap 8).

When the marker is set, for each node in graph order whose landing state is
`MERGED` with a merge commit, it executes the activity with:
- `start_to_close_timeout` of 10 minutes;
- `RetryPolicy(initial_interval=60 s, backoff_coefficient=2, maximum_interval=300 s, maximum_attempts=9)`.

It catches every exception, logs a warning naming the node, and never touches
node records or the epic status.

**Back-fill verb.** Add `intake` to `add_attestation_parser` directly after
`attach`, and add `_intake_command` directly after `_attach_command` (trap
11). Its arguments:
- a positional spec folder;
- `--root` and `--target-repo`, both required;
- `--target`, the recorded target string, defaulting to the resolved
  `--target-repo`;
- `--story`, repeatable.

It reads the target's packet policy with `load_packet_policy`, and refuses
when packets are off or `intake` is empty. It reads `landed_facts` on
`landing_branch(target_repo)` with `fetch=False`. For each landed story, in
order and narrowed by `--story`, it runs `collect_landed_evidence`:
- forge: `resolve_forge_for_repo(repo_path=target_repo)`;
- landed revision: the fact's commit;
- packet id: `f"{spec}:{node}:evidence:cli"`.

It prints one line per story and raises `OperatorError` when any story was
refused.

**Docs.** In `docs/attestation-packets.md`, add an "Intake after landing"
section: the rule grammar, epic-end timing, the back-fill verb, and the
retention windows. Replace the sentence that says the CLI never fetches a URL
with one naming what intake reads, and that it reads it through the forge.

## US4 design

**`factory/attestation/spec_rollup.py`.** Add
`roll_up_spec(root, target_repo, spec_dir, *, target=None) -> SpecExportResult`.
The target defaults to the resolved `target_repo`.

1. **Executions.** Group the spec's launches for that target by `epic_run_id`.
   Each execution takes the spec revision and fingerprint of its launch
   recorded last; "recorded last" is journal row order, as `latest_launch`
   uses (trap 9). The chosen revision is that of the execution holding the
   launch recorded last of all.
2. **Stories.**
   - Read `landed_facts(target_repo, spec_name, default_branch=landing_branch(target_repo), fetch=False)`.
   - Each landed story sits under the execution of its node's latest launch,
     or under the chosen execution when it has none.
   - For each, list every packet revision in its folder:
     `root / "attestation" / "packets" / <safe target> / <spec> / <node>`. Give
     each revision its digest and base64 bytes.
   - Select `packet_chain_head`. No packet means `packet_status: missing`.
   - `content_fingerprint` is `fingerprint(target_repo, fact.commit, spec_dir, key).digest`
     (`"absent"` when empty). `provenance` is `str(fact.kind)`.
3. **Usage.** Use `read_usage_observations`, joined to launches by invocation
   id. `builder_or_judge` is the launch's `phase`. `metrics_complete` is true
   when every metric is not `None`.
4. **Export.**
   - Call `resolve_spec_rollup` with the chosen revision and the selections.
   - Export into a temporary file inside
     `root / "attestation" / "packets" / <safe target> / <spec> / "_spec"`.
   - Rename it to `<sha256 of its bytes>.zip`. If that file already exists,
     delete the temporary file and return the existing one (trap 12).

**Activity.** Add `roll_up_landed_spec` in `roadmap_activities.py`, after
`landed_for_spec`. Its input carries `target_repo` and `spec_dir`, and its
result carries `status`, `reason`, `archive` and `complete`, all defaulted.
- It reads `load_packet_policy(target_repo)` and returns `status: "off"` when
  packets are off.
- Otherwise it calls `roll_up_spec` with `journal_path().parent`.
- It returns any `PacketError` or `RollupError` as `status: "refused"`.
- Register it beside `roadmap_activities.landed_for_spec` in `ACTIVITIES`.

**Roadmap.** In `_dispatch`, after `read_loop_config` succeeds, record
`self._packets_on[spec_dir] = loop_config.packet_policy.enabled`. This is plain
workflow state. A child is always reaped in the run that started it, because
continue-as-new waits for quiescence, so no carry-over is needed.

At the reap, after `self._landed[spec_dir] = self._landed_status_for(status)`,
run the activity once, but only when:
- that status is landed;
- `self._packets_on.get(spec_dir)`;
- `workflow.patched("spec-rollup-on-landing-v1")`.

Call it with `start_to_close_timeout` of 5 minutes,
`schedule_to_close_timeout` of 10 minutes and three attempts (trap 13).
Catch every exception and report it through `_report_roadmap_failure`'s
logging, without parking anything and without changing `_landed`.

**CLI.** In `_rollup_command`, accept `--spec` with `--target-repo`,
`--root` and an optional `--target`. `--input` and `--spec` are mutually
exclusive and one is required. With `--spec`, call `roll_up_spec` and print
the same summary shape. Edit the rollup parser lines and `_rollup_command`
in place, and add nothing after `_rollup_command` (trap 11).

**Docs.** In `docs/attestation-packets.md`, add a "Spec rollup on landing"
section after the export section: when it runs, where it writes, the
one-revision rule, and `rollup --spec`.

## Named traps

1. **Enforcement words.** `tests/test_final_sweep.py` refuses "cap",
   "budget", "quota", "throttle", "breach", "enforce", "exceed" and
   "overspend", with their inflections, in identifiers and strings under
   `factory/`. Say "larger than", "limit" or "allowed".
2. **`PacketPolicy` is built positionally.**
   `tests/test_attestation_policy.py:24` compares against
   `PacketPolicy(True, 4096, 2)`. `intake` must be the last field.
3. **No forge-native word on the seam.** `tests/test_forge_seam.py` sweeps
   every operation and record field for `queue`, `pr`, `pull`, `github`, `gh`
   and `draft`. "Proposal", "landing", "change" and "run" are allowed. GitHub
   spellings stay in `gh.py` and `github_forge.py`, and only `_build_github`
   constructs a `GhClient`.
4. **The runner is text mode.** `_subprocess_runner` decodes stdout as text,
   so an artifact's zip can't come back through `api .../zip`. Use
   `run download --name --dir`, and let `gh` write the files.
5. **The argv contract test enumerates methods.** It finds every public
   `GhClient` method that calls `_run` or `_run_json`, and raises "does not
   know how to call" for one without a branch in `_extract_argvs`. Add the
   branches, and record that module as `replace`.
6. **Every payload field has a default.** That covers the activity inputs and
   results, `IntakeRule`, and `PacketPolicy.intake`. An old history must
   decode.
7. **Registration is scanned.** `tests/test_worker.py` checks that every
   activity a workflow invokes is registered, and that every `@activity.defn`
   is. US3 and US4 both edit `ACTIVITIES`, in different places: US3 after the
   packet activities, US4 beside `landed_for_spec`.
8. **Replay.** Consult `landed-evidence-v1` only when packets are on and
   intake rules exist, and `spec-rollup-on-landing-v1` only for a landed spec
   whose dispatch had packets on. Every existing epic and roadmap test runs
   without them and must stay byte-for-byte the same.
9. **`launch_ordinal` restarts in every epic run.** `read_launches` orders by
   it, so the first selected launch is not the oldest, and the last is not the
   newest. Order by journal `rowid`.
10. **`/tmp` ran out of inodes on 2026-11-24.** Intake downloads under the
    evidence root's `attestation/intake-work`, and removes its folder in a
    `finally`. Never use the default temp folder.
11. **US3 and US4 share three files.** In `factory/cli/nouns/attestation.py`,
    US3 adds next to `attach`, and US4 edits `rollup` in place. In
    `factory/worker.py`, see trap 7. In `docs/attestation-packets.md`, each
    story adds its own section. Stay in your place.
12. **`export_spec_rollup` writes under the working directory** when given no
    output, and `_atomic_archive_write` refuses different bytes at an existing
    path. Always pass an output inside the spec's `_spec` folder, and name the
    final file by the digest of its bytes.
13. **A roadmap test runs with packets on.**
    `test_roadmap_dispatch_freezes_the_manifest_policy` reaps a landed child
    in a world that does not register `roll_up_landed_spec`. Without a
    `schedule_to_close_timeout`, that call never starts and the test hangs. It
    must pass unedited.
14. **You are not given the factory's CLI (D-081).** Do not run `ergane`.
    Test `_intake_command` and `_rollup_command` by calling them with an
    `argparse.Namespace`.
15. **The judge sees only the diff (D-037).** Every preserved behaviour is
    proved by the unedited suites passing. Paste that run into the evidence,
    and say which modules it covers.

## Refinement Record

```yaml
version: 1
reviewed_revision: 3d886042beb2deeca6e8aaa9795b55c68fcebd96
stories:
  US1:
    tests:
    - path: tests/test_274_us1_a_packet_is_right_when_made_again.py
      status: new
      disposition: add
      assertion: Usage is read from root/ledger.db, else from the environment's ledger, and never from usage.db; latest_launch returns the last-recorded launch across epic runs; attach accepts any recorded subject revision and names them when refusing another; a repeat with the same bytes and other metadata is refused as a metadata conflict while an exact repeat is a no-op; export_packet carries the latest launch's spec identity; packet_chain_head picks the chain end and breaks forks by length then revision; a matching export returns the existing packet unchanged.
      decision: spec.md FR-001 to FR-005
    - path: tests/test_attestation_archive.py
      status: existing
      disposition: replace
      assertion: The fixtures seed root/ledger.db where they seeded root/usage.db; every assertion in the module is unchanged.
      decision: spec.md FR-001, FR-006
    - path: tests/test_181_us4_selected_launch.py
      status: existing
      disposition: replace
      assertion: The fixtures seed root/ledger.db where they seeded root/usage.db; every assertion in the module is unchanged, including that the selected aliases' usage appears in the report.
      decision: spec.md FR-001, FR-006
    - path: tests/test_attestation_attachments.py
      status: existing
      disposition: preserve
      assertion: Attachment validation, exact-repeat idempotency, byte conflicts, subject refusals and concurrent submissions behave as before.
      decision: spec.md FR-003, FR-004
    - path: tests/test_attestation_lifecycle.py
      status: existing
      disposition: preserve
      assertion: Native packet collection and finalization around a node's end are unchanged.
      decision: spec.md FR-006
    - path: tests/test_attestation_judge_history.py
      status: existing
      disposition: preserve
      assertion: Judge history and usage reach the packet through ERGANE_LEDGER_PATH as before.
      decision: spec.md FR-001
    - path: tests/test_attestation_usage.py
      status: existing
      disposition: preserve
      assertion: read_usage_evidence reads any named ledger as before.
      decision: spec.md FR-001
    - path: tests/test_attestation_rollup.py
      status: existing
      disposition: preserve
      assertion: Rollup resolution and nested-packet verification are unchanged.
      decision: spec.md FR-005
    - path: tests/test_attestation_identity.py
      status: existing
      disposition: preserve
      assertion: Subject parsing and identity are unchanged.
      decision: spec.md FR-006
    - path: tests/test_attestation_report.py
      status: existing
      disposition: preserve
      assertion: The packet report renders as before.
      decision: spec.md FR-006
    - path: tests/test_attestation_cli.py
      status: existing
      disposition: preserve
      assertion: The attestation verbs behave as before.
      decision: spec.md FR-006
    - path: tests/test_239_recorded_persona_snapshot.py
      status: existing
      disposition: preserve
      assertion: Packets built with ERGANE_LEDGER_PATH naming usage.db still carry usage.
      decision: spec.md FR-001
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: preserve
      assertion: Subscription judge packets still carry their usage through the environment's ledger.
      decision: spec.md FR-001
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - An exact repeat of an attachment returns the existing record and writes nothing.
    - A packet whose content matches an existing packet returns that packet's revision and predecessor unchanged.
    - A subject with a single launch is attached and exported exactly as today, except that usage is now found in ledger.db.
    checks:
      development:
      - uv run pytest -q tests/test_274_us1_a_packet_is_right_when_made_again.py tests/test_attestation_archive.py tests/test_181_us4_selected_launch.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_judge_history.py tests/test_attestation_usage.py tests/test_attestation_rollup.py tests/test_attestation_identity.py tests/test_attestation_report.py tests/test_attestation_cli.py tests/test_239_recorded_persona_snapshot.py tests/test_subscription_judge_workflow.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; packets exported by the Operator CLI read ledger.db as soon as the checkout carries the landing, and worker-built packets once the worker runs the landing commit, on Bryan''s word.'
    writes:
    - factory/attestation/archive.py
    - factory/attestation/attachments.py
    - factory/attestation/journal.py
    - tests/test_274_us1_a_packet_is_right_when_made_again.py
    - tests/test_attestation_archive.py
    - tests/test_181_us4_selected_launch.py
    - specs/274-a-landed-story-collects-its-own-evidence/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_274_us2_the_forge_reports_a_landed_change.py
      status: new
      disposition: add
      assertion: GithubForge maps a landed commit to its one merged change, keeps the newest run per workflow on each side with jobs and artifacts, refuses zero or several changes with ForgeError, and downloads an artifact by run and name; every new GhClient method issues the argv the plan names under FakeGh; FakeForge answers both operations from a scripted model and writes scripted files under the destination.
      decision: spec.md FR-007 to FR-010
    - path: tests/test_forge_seam.py
      status: existing
      disposition: replace
      assertion: SEAM_OPERATIONS gains EVIDENCE_OPERATIONS, the two new operations, and declared_names sweeps the three new records; every other assertion is unchanged.
      decision: spec.md FR-007, FR-010
    - path: tests/test_gh_argv_contract.py
      status: existing
      disposition: replace
      assertion: _extract_argvs gains one branch for each new GhClient method; every other assertion is unchanged.
      decision: spec.md FR-010
    - path: tests/test_forge_sweep.py
      status: existing
      disposition: preserve
      assertion: GitHub spellings stay inside the forge's own modules.
      decision: spec.md FR-007
    - path: tests/test_forge_landing.py
      status: existing
      disposition: preserve
      assertion: The landing activities still reach GitHub only through the seam.
      decision: spec.md FR-008
    - path: tests/test_gh_client.py
      status: existing
      disposition: preserve
      assertion: Existing GhClient commands and error classification are unchanged.
      decision: spec.md FR-008
    - path: tests/test_merge_activities.py
      status: existing
      disposition: preserve
      assertion: Merge activities are unchanged.
      decision: spec.md FR-008
    - path: tests/test_256_us1_landing_rides_out_a_forge_outage.py
      status: existing
      disposition: preserve
      assertion: Forge outages during landing are still ridden out.
      decision: spec.md FR-008
    - path: tests/test_mergequeue_sweep.py
      status: existing
      disposition: preserve
      assertion: The merge-queue modules' sweep is unchanged.
      decision: spec.md FR-007
    preserved_behavior:
    - Every existing forge operation and GhClient command behaves exactly as today.
    checks:
      development:
      - uv run pytest -q tests/test_274_us2_the_forge_reports_a_landed_change.py tests/test_forge_seam.py tests/test_gh_argv_contract.py tests/test_forge_sweep.py tests/test_forge_landing.py tests/test_gh_client.py tests/test_merge_activities.py tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_mergequeue_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; nothing calls the new operations until US3 is deployed.'
    writes:
    - factory/mergequeue/forge.py
    - factory/mergequeue/github_forge.py
    - factory/mergequeue/gh.py
    - tests/fake_forge.py
    - tests/test_forge_seam.py
    - tests/test_gh_argv_contract.py
    - tests/test_274_us2_the_forge_reports_a_landed_change.py
    - specs/274-a-landed-story-collects-its-own-evidence/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_274_us3_a_landed_story_collects_its_evidence.py
      status: new
      disposition: add
      assertion: Intake rules load in order and malformed or unselected rules are refused under packet_intake rules; collect_landed_evidence attaches verdicts and rule-matched files with the right relationship, revisions and categories, skips links, escaping and oversized files, downloads no unmatched artifact, raises IntakeUnfinished for a running run, refuses failed, missing or expired evidence without attaching, and is a no-op when repeated; an epic with intake rules runs the activity once per MERGED node in graph order before the epic packet without changing outcomes, and an epic without rules never consults the marker; the intake verb back-fills landed stories and fails when one is refused.
      decision: spec.md FR-011 to FR-018; docs/decisions.md D-088
    - path: tests/test_attestation_policy.py
      status: existing
      disposition: preserve
      assertion: The packet policy's positional shape, rule names and dispatch freezing are unchanged.
      decision: spec.md FR-011
    - path: tests/test_attestation_attachments.py
      status: existing
      disposition: preserve
      assertion: Manifest-declared policies still round-trip into attach.
      decision: spec.md FR-011
    - path: tests/test_attestation_lifecycle.py
      status: existing
      disposition: preserve
      assertion: Epics with packets on and no intake rules end exactly as before.
      decision: spec.md FR-016
    - path: tests/test_attestation_ci_examples.py
      status: existing
      disposition: preserve
      assertion: The documented packet manifest still parses.
      decision: spec.md FR-011, FR-018
    - path: tests/test_attestation_cli.py
      status: existing
      disposition: preserve
      assertion: The existing attestation verbs are unchanged.
      decision: spec.md FR-017
    - path: tests/test_worker.py
      status: existing
      disposition: preserve
      assertion: Every invoked and declared activity is registered once.
      decision: spec.md FR-016
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every new payload field has a default.
      decision: spec.md FR-011, FR-016
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Epic completion is unchanged without intake rules.
      decision: spec.md FR-016
    - path: tests/test_120_rewrite_carries_forward.py
      status: existing
      disposition: preserve
      assertion: The v2 key list is unchanged; intake is nested inside packet.
      decision: spec.md FR-011
    - path: tests/test_forge_seam.py
      status: existing
      disposition: preserve
      assertion: The seam's operations are those US2 declared.
      decision: spec.md FR-012
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - An epic whose target turns packets off, or declares no intake rules, completes exactly as today and consults no new marker.
    - Native packet collection and finalization at each node's end are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py tests/test_attestation_policy.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_ci_examples.py tests/test_attestation_cli.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_interpreter.py tests/test_120_rewrite_carries_forward.py tests/test_forge_seam.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; epic-end intake reaches epics dispatched after the worker runs the landing commit, on Bryan''s word; the Operator then back-fills stories landed earlier with ergane attestation intake while CI still keeps their artifacts, and tells the plate-solver seat.'
    writes:
    - factory/verify/models.py
    - factory/verify/factory_yaml.py
    - factory/attestation/intake.py
    - factory/activities/attestation_activities.py
    - factory/worker.py
    - factory/workgraph/workflow.py
    - factory/cli/nouns/attestation.py
    - docs/attestation-packets.md
    - tests/test_274_us3_a_landed_story_collects_its_evidence.py
    - specs/274-a-landed-story-collects-its-own-evidence/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/worker.py
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US4
      disposition: concurrent
      reason: US3 registers its activity after the packet activities and US4 beside landed_for_spec, seventy lines apart; both declare concurrent_with, and a collision is a clean sync under 069's free rebase.
    - path: factory/cli/nouns/attestation.py
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US4
      disposition: concurrent
      reason: US3 adds the intake verb next to attach and US4 edits the rollup parser and _rollup_command in place; both declare concurrent_with.
    - path: docs/attestation-packets.md
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US4
      disposition: concurrent
      reason: Each story adds its own section; both declare concurrent_with.
    open_questions: []
  US4:
    tests:
    - path: tests/test_274_us4_a_landed_spec_gets_its_rollup.py
      status: new
      disposition: add
      assertion: roll_up_spec builds one execution per epic run, chooses the revision of the last-recorded launch, nests each landed story under its latest launch's execution with every packet revision, the chain head selected and missing when absent, carries fingerprints, provenance and usage, exports into the spec's _spec folder by digest, writes nothing new on an unchanged re-run and nothing under the working directory, and lists other-revision executions as excluded; the roadmap runs roll_up_landed_spec once for a landed spec dispatched with packets on and is unchanged by its failure or when packets are off; rollup --spec builds its own input and rejects both or neither source.
      decision: spec.md FR-019 to FR-025; docs/decisions.md D-088
    - path: tests/test_attestation_rollup.py
      status: existing
      disposition: preserve
      assertion: Rollup resolution, exclusion and verification are unchanged.
      decision: spec.md FR-021
    - path: tests/test_attestation_cli.py
      status: existing
      disposition: preserve
      assertion: rollup --input behaves as before.
      decision: spec.md FR-024
    - path: tests/test_roadmap_scheduler.py
      status: existing
      disposition: preserve
      assertion: Roadmap scheduling, reaping and landed status are unchanged with packets off.
      decision: spec.md FR-023
    - path: tests/test_attestation_policy.py
      status: existing
      disposition: preserve
      assertion: A roadmap dispatched with packets on still completes and freezes the policy, in a world that does not register the rollup activity.
      decision: spec.md FR-023
    - path: tests/test_worker.py
      status: existing
      disposition: preserve
      assertion: Every invoked and declared activity is registered once.
      decision: spec.md FR-022
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every new payload field has a default.
      decision: spec.md FR-022
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A roadmap whose dispatches had packets off reaps, records landed status and continues as new exactly as today, and consults no new marker.
    - ergane attestation rollup --input behaves exactly as today.
    checks:
      development:
      - uv run pytest -q tests/test_274_us4_a_landed_spec_gets_its_rollup.py tests/test_attestation_rollup.py tests/test_attestation_cli.py tests/test_roadmap_scheduler.py tests/test_attestation_policy.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the roadmap rolls up specs that land after the worker runs the landing commit, on Bryan''s word; the Operator rolls up earlier specs with ergane attestation rollup --spec.'
    writes:
    - factory/attestation/spec_rollup.py
    - factory/activities/roadmap_activities.py
    - factory/roadmap/workflow.py
    - factory/worker.py
    - factory/cli/nouns/attestation.py
    - docs/attestation-packets.md
    - tests/test_274_us4_a_landed_spec_gets_its_rollup.py
    - specs/274-a-landed-story-collects-its-own-evidence/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/worker.py
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US3
      disposition: concurrent
      reason: US4 registers its activity beside landed_for_spec and US3 after the packet activities; both declare concurrent_with.
    - path: factory/cli/nouns/attestation.py
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US3
      disposition: concurrent
      reason: US4 edits the rollup parser and _rollup_command in place and US3 adds the intake verb next to attach; both declare concurrent_with.
    - path: docs/attestation-packets.md
      other_spec: 274-a-landed-story-collects-its-own-evidence
      other_story: US3
      disposition: concurrent
      reason: Each story adds its own section; both declare concurrent_with.
    open_questions: []
```
