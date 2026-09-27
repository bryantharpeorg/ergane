# Plan: CI-B — Measured validator optimization

## Source and architecture

Rechecked cited source and line anchors on integration candidate
`deb2284309d88d3730472e9bd6b3f56bbe6690a5` (PR697, pending protected
acceptance), after US4 planning was accepted through PR696 at
`7a60c0c81d88a1d601b52bd265f5b2d7a0b21d29`. This later revision is a
review input, not a claim of protected acceptance or dispatch readiness.
The previous accepted-source review used `c26e98fb9340945a6326f8cb003fc5f75ccab744`;
the original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
symbol names govern and line numbers remain checked hints. Existing sources:

- `factory/roadmap/models.py:351` — `_parse_frontmatter`. Reuse only its inspected responsibility.
- `factory/roadmap/models.py:419` — `_shape_entry`. Reuse only its inspected responsibility.
- `factory/roadmap/models.py:497` — `_cross_validate`. Reuse only its inspected responsibility.
- `factory/spec/composition.py:65` — `validate_spec`. Reuse only its inspected responsibility.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## US1: approach, ownership and checks

The selected repair and exact seams are pinned in `evidence-selection.md`, supported by the bounded refinement profile. Before this epic compiles, accepted CI-A evidence must confirm that measured parsing waste at the dispatch revision. Use bounded reuse of pure frontmatter parsing after fresh enumeration and byte reads; do not cache read_roadmap results, findings or SpecValidation. Preserve _parse_frontmatter/_shape_entry/_cross_validate call contracts and fresh monkeypatch behavior. Content equality, not size/mtime, is the invalidation proof. If A identifies a different repair or no useful waste, revise this unstarted trio rather than expanding an in-flight story. No required change to corpus assertions is presumed.

**Writes**: `factory/roadmap/models.py`, `factory/spec/layers.py`, `tests/test_219_validator_freshness.py`, `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us1-evidence.md`.

**Excluded**: No process-wide verdict cache, frozen corpus list, changed diagnostics, test sample, concurrency or CLI relocation.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_219_validator_freshness.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Reuse 218 profiling and add a separate comparison driver; execute reference and candidate in separate processes/trees with isolated findings stores and the same input corpus overlay. Normalize only declared root prefixes, never ordering or semantic fields. Existing 133 library-versus-CLI parity is retained but is not itself old-versus-new proof. Do not rewrite goldens to the optimized output without a explained, authorized behavioral change; this spec permits none. Preserve the original source and summary hashes, not a huge copied corpus in the story diff.

The US2 return review on accepted `ffcea5c89ca1457a95e3abf07bc9a173388f6365`
reproduced three failures in returned candidate
`3c4aed177b5c70e46a4b2d6447853e06ea27fcd6`: recursive staging with the
documented nested work directory, accepted mismatches in later profile observations,
and omitted setup/teardown assertions before timeout. The US2 traps below make
those existing acceptance boundaries explicit. US1, the four US2 scenarios and
the four owned output paths remain unchanged; no new story or gate waiver is implied.

The next returned source on accepted
`a6b0aa28ded9e431ed4791f49a822b79e0fcab7f`, frozen as driver SHA-256
`4aceec4c1d5abba353f979abf8e7dde2077f83256d2bc73325cd18475a2cecc8`,
resolved nested staging but reproduced four remaining failures. A complete passing
packet plus a genuine collection-error packet still released optimization. Changing
only the second profile observation's Python version was accepted on both sides.
Fresh call/setup/teardown failures followed by a later readiness-armed hang retained
only `F`, `E` or `.E`, not the assertion message. The four owned files occupied
67,253 patch bytes, above the 65,536-byte ceiling, although their source files totaled
64,620 bytes. Preserve the working parity and shallow-baseline controls from
factory-owned recovery commit `cb8537cefb857fea3f386cde725751e09ea474fa`
(`archive/factory/219-validator-optimization-preserves-fresh-evidence/us2/cb8537cefb85`);
repair these failures without dropping controls or changing story scope, owned paths,
limit, gate, model or service configuration.

PR683 then proved two deterministic hosted failures on accepted
`5e80014fc6f7c5ef2b8dd707e965b1807a39ce7a`. Exact head
`36d51ee974329bdc8d429c97d6927591868b76a8` hit the test helper's private
900-second subprocess wall during the full-corpus repeat and asked a default local
upload-pack for an unadvertised raw SHA, which returned `not our ref`. Recovery head
`b6de1f7aa5b26d25961cd94253910bee79b4b77c` reduced local elapsed time but changed
neither mechanism, so the duplicate was killed and reset. The next return must remove
the contradictory inner deadline and use a default-Git-compatible advertised transport;
a speedup alone is not either repair.

PR685 exact head `6495a12dfd4b7faa418c9ef0fc3d5dfbbff5350c` removed the private
deadline and passed the factory gate, but its hosted run completed with six failures
(`7459 passed, 74 skipped in 896.78 seconds`). It resolved `origin` to the raw HTTPS URL
and fetched that URL from the disposable relay. On `actions/checkout`, authentication is
repository-local Git configuration, so the relay lost that context and Git refused for a
username. Two fixture controls also cloned from the hosted checkout's detached `HEAD`, so
their constructed origins advertised an object-valued `HEAD` rather than a symbolic
default branch. Recovery head `d5a2ed132c71aa48e10630537e7db02d9a0c16c6`
changed only recorded timings; it was killed before repeating the known hosted failure.
The next return must exercise the configured remote by name with the declared repository's
own Git configuration available read-only to the disposable relay. It must also construct
an explicit named default branch in every fixture and prove a repository-local transport
rewrite works without being copied into the relay. Never copy, print or persist a checkout
credential, extra header or other transport secret.

Run `01a0dd68-05a6-7c59-940a-649b584f10f4` then returned archive
`b0c953fe4594da696fa1d5afe06a758ca36e7c2e`. Its local controls passed and its
assembled input was 98,280 of 98,304 bytes, but the implementation ran
`fetch --unshallow` against the declared repository and later rewrote the saved
`.git/shallow` bytes. Its documentation claimed the driver never widened history and
immediately conceded that it temporarily widened the shallow boundary. Restoring a marker,
ref set and worktree afterward does not prove the forbidden deepening never occurred, so
the run was killed before acceptance. A bounded operator prototype proved the portable
route: resolve the declared repository's Git config path without the implementation parsing
or copying its values; expose that path only in `GIT_CONFIG_GLOBAL` for the relay subprocess;
fetch remote name `origin`
with `--no-tags --refmap=` into the relay; and verify that the relay's local config retained
no remote, URL rewrite, HTTP header or credential setting. This preserves checkout-local
authentication and transport lookup without touching the declared repository's shallow
metadata, refs, HEAD or worktree. The next return must use that read-only config view or an
equally proved mechanism with no declared-repository history mutation. Literal
`--unshallow`, `--deepen`, `--depth`, writing/removing `.git/shallow`, or reconstructing it
afterward is a refusal, not cleanup.

**Writes**: `scripts/ci_evidence/compare_validator.py`, `docs/ci/validator-qualification.md`, `tests/test_219_validator_parity.py`, `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us2-evidence.md`.

**Excluded**: No modifications to legacy corpus tests or generic runtime configuration.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the current 98,304-byte assembled judge-input ceiling. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_219_validator_parity.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US3: bounded corpus execution after accepted US2

This is the September 26 performance follow-up, not another attempt at US2. Start
from the exact accepted US2 landing and reuse its driver, schema and tests. Do not
rewrite frontmatter optimization, baseline transport or phase recording to satisfy
this story. The new delta must select only US3 after the Operator reconciles US1/US2
fingerprints against the declared landing branch. A checkbox does not satisfy a story.

**Observed lead**: PR688 job 108450775444 spent 37m44s in pytest; the timestamp
interval spanning its full-corpus parity case and fixture work was about 20m26s.
Four per-member subprocess calls imply 836 launches for the observed 209 members.
This is dated candidate evidence, not a benchmark guarantee or accepted US2 result.
The Operator accepted US2 at `d13dedf47aecbdb7707d4b650ccbfe4c5556e9ad`
on 2026-09-26 after PR688's local gate, independent judge, exact-head hosted check,
native merge-group check and actual landing proof. Its tree is
`5711597e9fe6b5671f572c7986dada09ac45c9d9`; its driver/test/document hashes match
the independently reviewed return. US1 remains accepted at
`25e2b18a2e1a3b0de835f68101c0dfc37a742a6d`. These are predecessor inputs,
not US3 completion evidence.

The accepted-US3 interfaces below were rechecked on the pending integration
candidate named above; accepted US1-US3 contracts and historical evidence remain unchanged:

- `scripts/ci_evidence/compare_validator.py:539` — `_stage` creates isolated source/corpus/store inputs through an invocation-private index; preserve its nested-output exclusion and exact baseline source substitution.
- `scripts/ci_evidence/compare_validator.py:593` — `_corpus` freshly enumerates and validates requested membership.
- `scripts/ci_evidence/compare_validator.py:624` — `_input_manifest` binds member and source identities.
- `scripts/ci_evidence/compare_validator.py:726` — `_library_report_persistent` uses the invocation-owned side process; US4 preserves it without edits.
- `scripts/ci_evidence/compare_validator.py:741` — `_cli_validation` executes the real CLI per side/member; keep that independent execution.
- `scripts/ci_evidence/compare_validator.py:923` — `_run_parity` compares ordered full-channel results and emits the existing evidence document.
- `scripts/ci_evidence/compare_validator.py:144` — `pytest_runtest_logreport` emits genuine failed assertion text before a later timeout; preserve it and the serial plugin loading.
- `scripts/ci_evidence/compare_validator.py:1557` — `_parse_args` owns the existing subcommands and declared CLI arguments; US4 does not alter it.

Refactor only the execution boundary into bounded member batches. Keep one reference
library process and one candidate library process per execution worker, alive only
for that immutable invocation, using isolated side roots, stores and mutable state.
Keep a real CLI invocation and comparison for every corpus member. Library-process
reuse must not substitute a mocked CLI or cached expected verdict. Prove at most
twice the requested worker count in library launches, current input reads and all
member outcomes; record CLI launch counts separately rather than hiding their cost.

Expose --workers with explicit integer range 1..4 and default 1. Parameterize the
owned full-corpus pytest comparison by freshly enumerated member identities with
isolated per-member state so generic hosted grouping can distribute it. Share only
immutable staged source/setup; do not stage or rerun the entire old/new corpus for
each case. A cheap multi-member control proves ordering, repeat invocation and merge
failure behavior; the complete serial suite still visits every member and both APIs.
Preserve full-corpus completeness assertions independently of the batch driver.

US3 may replace the monolithic execution shape in the predecessor parity test, under
spec.md FR-005/FR-006, only with assertions that prove the same complete ordered
channels and real CLI outputs. Retain its corruption, matched-profile, collection
failure, call/setup/teardown timeout, Git topology/config exclusion and residue cases.
The US3 record below now identifies that landed test as existing/replace and maps
the assertions that survive the execution-shape replacement. Recheck those mappings
at the final planning/dispatch revision; do not substitute the earlier conditional
fixture delta for the real accepted-US1/US2 delta.
The new batch test file supplies independently failing launch-count, missing-member,
duplicate-result, isolation and serial/parallel controls. No change to legacy 089,
102 or 133 suites is authorized.

Run cheap transport, identity and recorder controls before costly full-corpus work
in development. Their success does not replace handoff. A hosted partition selects
one internal execution worker; the four hosted runners own parallelism and cannot
each spawn four comparison workers. Standalone use may explicitly select up to four.
Measure startup/member/merge times and longest-batch imbalance from repeated matched
runs; unit tests assert deterministic work/coverage invariants, not noisy stopwatch
thresholds. Actual <=900-second PR landing proof remains 221's post-return pilot.

**Writes**: `scripts/ci_evidence/compare_validator.py`, `docs/ci/validator-qualification.md`, `tests/test_219_validator_parity.py`, `tests/test_219_corpus_batches.py`, `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us3-evidence.md`.

The first three paths are explicitly ordered after US2 by the declared merge edge.
Only the new US3 evidence is written; preserve US2's evidence and accepted identity.

**Sizing**: estimate 32–56 KiB changed code/tests plus at most 8 KiB compact evidence,
measured as a delta from the actual US2 landing. Prefer <=64 KiB and preserve the
current 98,304-byte assembled ceiling. Recheck the real assembled input before
handoff; split before dispatch if the delta cannot fit without dropping controls.
Do not add this work to the near-limit accepted US2 diff.

Historical US2 recovery directions below remain provenance for the accepted story,
not a new US3 four-path allowlist. US3 owns exactly the five paths listed above and
does not write either predecessor's evidence. Its original task slice stays new.

**Development checks**: `uv run pytest -q tests/test_219_corpus_batches.py`; then
preserved predecessor transport/phase controls, full-corpus comparisons and declared
handoff/independent checks. No live service or worker is used for fixture validation.

## US4: measured test lanes after accepted US3

US3 was accepted at `339c9dcd93b01a2edbf11b3f41072ec964584786` after
PR692's actual native landing, exact reviewed-tree equality and supported
US1-US3 landed scan. The implementation landed through PR690; PR692 added only
the missing story attribution evidence. The sole Operator's immutable receipt is
`/home/admin/ergane-ops/0.7/219-pr692-landing-proof.json` (SHA-256
`59254ca06f40c6abc6b2acf76df02e5e13c59579f4151fac746fcb61e27cc7ce`).
The original detached US4 draft remains untouched; this separate planning copy
starts on the actual accepted revision. The Operator approved adoption and
conditional automatic US4-only dispatch on September 27. Protected planning
acceptance, a fresh delta, exact Sol/xhigh qualification and a safe supported
worker boundary still precede execution; this approval changes none of US1-US3.

At this revision the family is
`tests/test_219_validator_parity.py:130` — `test_full_corpus_member`,
parametrized by fresh `_members` enumeration. Its module-owned `corpus_run`
fixture enters `scripts/ci_evidence/compare_validator.py:872` — `parity_session`;
each case calls `_ParityRun.compare`. Eight other test functions in that module,
including the new nested-repeat control, remain routine. Do not carry the old
draft's seven-function count or monolith name into a selector. Exact independently
collected IDs, not a remembered member count, define this family.

The later PR697 integration adds
`test_parity_uses_the_same_current_declared_registry` with three ambient-registry
parameters. There are now nine non-member test functions in this module; the
eight-function count and timings below remain historical US3 observations.
The new control is routine work under the existing admission-by-default rule.
Preserve its actual independent library/CLI comparison and registry input hash;
do not mark it extended with the full-corpus member family.

PR697's subsequent concurrency repair adds routine preservation controls in
`tests/test_219_corpus_batches.py`: reference staging must preserve a sibling's
in-progress Git registration, and cold transport must own the canonical Git
common directories through cleanup on success and failure, including linked
declarations. These are current review inputs, not yet protected acceptance.
US4 preserves this module and the driver without edits; neither the new controls
nor their safeguards belong to the measured extended member family.

Post-US3 timing refresh completed through the accepted 218 recorder at accepted
US3 revision `339c9dcd93b01a2edbf11b3f41072ec964584786`: full collection, then
two serial runs of all six candidate modules. These are not timings of PR697.
Both executions passed all 244 cases with zero skips or phase failures, in
626.984 and 625.393 seconds. Their node inventories, declared identities, lock,
tool versions and arguments match; tracked source and all Git refs stayed
unchanged. Raw hashes, execution seals and every setup/call/teardown event were
independently reconciled against both packets. Raw evidence remains under
`/home/admin/ergane-ops/0.7/219-us4-post-us3-thrbfocb/`; the terminal index is
`/home/admin/ergane-ops/0.7/219-us4-post-us3-timings.json`. The analysis is
`/home/admin/ergane-ops/0.7/219-us4-post-us3-analysis.json` (SHA-256
`403dfbf92b8d839830dc3628977533ad052b0a01c29232075cd412a7d0c03b05`).
The two execution packet hashes are
`a4ddbd29e808a8790e464180bb3380ebd1c1df932b350488bf55c9508e2d3565`
and `9b6b1a3a4609ccfba9ca8115e358f5e1b39fa279569dba95790944734fd1c9e2`.

Full collection observed 7,781 node IDs, not 7,781 executions. Its process exited
zero, but the execution recorder correctly marks its packet `failed` without a
seal because every execution phase is absent. Retain that distinction; do not
turn collection into a passing execution packet. The recorder did not collect
markers or a complete host-environment snapshot. These same-checkout local
observations support family classification, not full-gate completion, a matched
before/after speedup, hosted benefit or release qualification. Do not land this
planning package until the current release-DAG audit and final validator report
are complete; US4 admission and dispatch remain separate boundaries.

Measured phase sums include setup, call and teardown, with fixture cost charged
to the node where pytest actually reported it. In particular, keep the four
image cases together so their shared build is not hidden. Counts below describe
this observation only; the policy must enumerate fresh IDs rather than freezing
the observed 209-member corpus size.

| Family | Cases | Run 1 / run 2 seconds | Proposed owner, role and rationale | Complete-regression route |
| --- | ---: | ---: | --- | --- |
| 219 full-corpus members | 209 | 433.371 / 434.054 | 219-US4 marker policy; extended validator coverage, still the dominant measured family after US3 | Exact-candidate unfiltered regression; targeted validator changes |
| 218 full profiler scenario | 1 | 37.919 / 37.690 | 219-US4 marker policy; extended profiling, separate from routine validator-triggered parity | Exact-candidate unfiltered regression; all-extended selection |
| 089 real-corpus control | 1 | 12.157 / 12.156 | 219-US4 marker policy; extended validator corpus sweep, preserving every assertion | Exact-candidate unfiltered regression; targeted validator changes |
| 102 real-corpus control | 1 | 24.556 / 24.734 | 219-US4 marker policy; extended validator corpus sweep, preserving every assertion | Exact-candidate unfiltered regression; targeted validator changes |
| 133 real-corpus parity | 1 | 24.980 / 24.173 | 219-US4 marker policy; extended validator corpus sweep, preserving every assertion | Exact-candidate unfiltered regression; targeted validator changes |
| Shared real-image family | 4 | 43.336 / 42.477 | 219-US4 marker policy; extended image coverage, preserving the shared build and runtime assertions | Exact-candidate unfiltered regression; targeted image changes |
| Other 219 controls | 8 | 46.273 / 45.740 | Existing control owners; routine, retaining transport, corruption, nested-repeat and phase safeguards | Routine admission and every complete regression |
| Other controls in 218/089/102/133 | 19 | 1.163 / 1.168 | Existing control owners; routine, retaining all focused validator/profiler safeguards | Routine admission and every complete regression |

This is a separate post-US3 planning patch. Do not add it to the compiled
September 26 US3-only continuation: the compiler retains a blocked successor as
part of the same epic even when `depends_on_merged` prevents early execution.
Start implementation only from the exact accepted US3 landing, refresh this
record against that revision and derive a delta that selects only US4. US4 uses a
merge edge because its policy must inspect the member cases and execution
interface US3 actually lands rather than the monolithic pre-US3 test shape.

The September 26 inventory is a lead, not classification proof. At accepted US2,
7,540 collected outcomes included a roughly 552-second full-corpus parity case;
all eight 219 parity tests together occupied about 578 seconds of a roughly
1,253-second run. The profiler scenario took about 131 seconds, the three legacy
real-corpus controls about 62 seconds after optimization, and the four image tests
shared a roughly 56-second real build. US3 deliberately changes the first shape,
so repeat same-revision collection and timings after US3. A member family made
cheap enough by US3 stays in routine admission. The detector's intentional real
timeout remains routine admission and becomes separate optimization work; its
sixty-second wait is not a reason to hide that coverage.

Define three selection roles without changing test behavior:

- `extended_regression` names deterministic work omitted from the future routine
  PR selector but retained by exact-candidate complete regression.
- `validator_corpus` and `container_image` are category markers on the applicable
  extended cases. They allow targeted qualification for declared changed paths;
  neither category is a separate coverage tier. An extended case without either
  category, including the full profiler, runs on schedule and release and when
  the policy selects all extended work.
- Existing `live_*` markers remain environment-gated and independently reported.
  They are not reclassified as deterministic extended work.

The role inventory partitions the complete collection into disjoint routine
deterministic, extended deterministic and live sets. Execution envelopes are
larger than roles: the ordinary command `uv run pytest -q -m "not
extended_regression"` selects `routine + live`, so the existing hook can report
the live skips; a targeted envelope adds the selected validator or image subset;
the complete envelope selects `routine + all extended + live`. The verifier must
compare results with the declared envelope, never confuse the collected live
skips with routine role membership, and refuse any other node. Targeted marker
expressions are `extended_regression and validator_corpus` and
`extended_regression and container_image`. Exact release, scheduled and manual
regression uses unfiltered `uv run pytest -q` plus reporting options. Counting
node identities cannot substitute for executing them.

These repeated post-US3 measurements support the following bounded extended
classification proposal; it remains inert until US4 implements and proves it:

- the independently collected full-corpus member-parity family that replaces
  `test_scenario_1_full_corpus_repeats_without_mutation`, marked at the function/
  member-family boundary rather than marking all of
  `tests/test_219_validator_parity.py`;
- `tests/test_218_profile_validator.py::test_scenario_1_profile_names_named_work_and_actual_identity`,
  marked `extended_regression` only so routine validator changes do not add its
  full profile automatically;
- `tests/test_089_validate_checks_fixes.py::test_validate_fixes_less_specs_in_real_corpus_unchanged`,
  `tests/test_102_unprovable_criteria.py::test_the_real_corpus_verdict_is_unchanged`
  and `tests/test_133_us4_corpus_parity.py::test_both_faces_agree_over_every_corpus_spec`;
- all four cases in `tests/test_container_image_builds.py`, which retain their
  shared real-image build fixture and assertions.

Keep every other 219 parity control in routine admission: they prove report
channels, corruptions, transport, configuration exclusion, matched profiles and
phase-failure retention at a small fraction of the monolith's measured cost.
Every test not explicitly classified above, including a newly collected test,
defaults to routine admission. Removal from routine admission therefore requires
a named family, owner, post-US3 duration evidence, reason and complete-regression
route in the committed policy.

Apply extended/category markers at the named function boundary in every listed
module, including each of the four image functions; never use a blanket module
marker. A newly added ordinary test beside an image or corpus control must
remain routine. Fresh parameters of the explicitly declared full-corpus member
function are members of that known family, not an excuse to freeze today's
member IDs. An undeclared extended marker or blanket marker is policy drift and
must refuse, not silently make a new test extended. Prove both the newly added
unmarked-test positive and the blanket-marker negative with independent
collection and the real marker selector.

Implement `scripts/ci_evidence/test_lanes.py` with three deterministic commands:
`inventory --repo PATH --output FILE`, `select --repo PATH --event-json FILE
--base SHA --head SHA --output FILE`, and `verify --repo PATH --inventory FILE
--results FILE --junit FILE --summary FILE --status FILE --revision SHA
--policy-digest DIGEST --run-id ID --run-attempt N --output FILE`. Inventory
records exact node identity, role, expected skip contract, candidate commit/tree,
collection hash and policy digest. Selection first verifies the repository's
checked-out commit/tree is the declared head and that both base and head commits
are locally available, then emits fixed JSON booleans and named families rather
than shell expressions. It always selects routine admission and adds validator
or image qualification only for the paths declared in
`scripts/ci_evidence/test-lanes.json`. Accepted 221 must fetch or otherwise
provide both exact revisions; it cannot rely on a default shallow checkout.
Missing, ambiguous or unavailable base/head identity, an unknown path class,
policy drift or malformed event data selects every extended family. A change to
the policy, selector, marker registration, regression workflow, dependency lock
or an uncategorized extended test also selects all extended work.

The same module exposes a pytest recorder loaded with `-p
scripts.ci_evidence.test_lanes` and `--test-lanes-results FILE`. It writes exact
raw node IDs, phase/outcome, duration, skip reason and session exit status to a
closed JSON result packet. The workflow also requests explicit JUnit XML,
captures combined terminal output and saves the real pytest status before the
step exits. `verify` runs even after pytest failure, recomputes repository HEAD,
tree and policy digest, binds inventory, result packet, JUnit, summary, status,
workflow revision/run/attempt and output hashes, and is the final job verdict.
It refuses zero, missing, duplicate, foreign or stale results; disagreement
between any identity source; an incomplete terminal summary; a nonzero status;
and any skip absent from the committed node/reason/environment expectation.
Existing live-tier non-execution is classified and reported separately from
deterministic expected skips; neither can silently absorb a new skip. Standard
JUnit alone is never treated as exact node or revision proof.

Add `.github/workflows/regression.yml` as a non-mutating reusable workflow with
`workflow_call`, scheduled and manual entry points. It checks out one exact SHA,
installs the lock, inventories the suite, and runs unfiltered `uv run pytest -q`
with the recorder and `--junitxml`. A failure-tolerant capture step writes the
raw status and summary; an `if: always()` verifier produces the final result. A
second `if: always()` step uploads the raw inputs, verified packet and SHA-256
manifest with a declared retention period so 222 can consume the same evidence.
The workflow grants only `contents: read`. The file must not contain the word that
`tests/test_release_path.py::test_no_workflow_can_publish_on_branch_pr_or_merge_group`
uses to identify release-capable workflows, even in comments. Extend the existing
tag-only `.github/workflows/release.yml` with a reusable-regression prerequisite on
the same tag commit. `build-and-publish` directly needs that job; the existing
`publish-github-release` direct dependency on `build-and-publish` remains intact
and is therefore transitively gated. This preserves the existing release-path
assertion while ensuring both external actions follow successful regression. The
change creates no branch, pull-request or merge-group trigger and grants no
release authority by itself.

Do not edit `.github/workflows/test.yml`,
`tests/test_185_required_ci_headroom.py`, `.github/workflows/test-release.yml`,
`scripts/ci_evidence/compare_validator.py`, `tests/test_219_corpus_batches.py`,
`ergane.yaml` or `docs/decisions.md`. The active required workflow remains owned
by 220/221; accepted 221 later consumes this selector for the protected routine
lane, and accepted 222 consumes the exact-candidate regression result. Do not
delete tests, change assertions, add software dependencies, repair the detector,
consolidate heartbeat controls or mutate rulesets and live services in this story.

The Operator approved this post-US3 scope on September 27. Before the
separate planning patch can be accepted, the Operator must
regenerate the release package and DAG, append rather than rewrite the retained
scope history, and reconcile the 221 activation and 222 exact-candidate contracts
with this lane policy. The affected planning sources are
`docs/ci-concurrency-refinement-2026-09-26/README.md`, the shared Q07 contracts
and decision proposals, and the release package/DAG JSON and Markdown. Their
counts, trio hashes, validator output and schedule matrices must come from the
actual accepted US3 state; none is guessed or hand-patched. Retain the approved
39-story admission as history alongside the newly approved 40-story selection;
neither regenerated schedules nor passing validators prove protected landing.
Accepted PR694 at `c26e98fb9340945a6326f8cb003fc5f75ccab744` supplies the
shared 128 KiB UTF-8 per-node-ID boundary; preserve it and the complete existing
70,098-byte parametrized ID. No other input limit or coverage control changes.
As a cross-check only, adding US4 after US3 acceptance should yield 40 stories,
154 scenarios and 232 tasks, with 27 accepted and 13 remaining; fresh derivation
is authoritative. 221 and 222 need semantic contract amendments but their whole-
219/transitive edges already order them, 220 needs no new prerequisite, and the
dated US3-only continuation remains immutable provenance.

**Writes**: `pyproject.toml`, `scripts/ci_evidence/test_lanes.py`,
`scripts/ci_evidence/test-lanes.json`, `docs/ci/test-strategy.md`,
`.github/workflows/regression.yml`, `.github/workflows/release.yml`,
`tests/test_219_test_lanes.py`, the six listed marker-bearing test modules, and
`specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us4-evidence.md`.
The parity module write is ordered after US3 by the merge edge and changes only
selection metadata around the landed member family.

**Sizing**: estimate 36–56 KiB implementation/tests plus at most 8 KiB compact
evidence. This is one medium-large story because the policy, selector, reusable
workflow and release dependency must agree atomically. Split before dispatch if
the assembled change exceeds 64 KiB or if preserving the existing controls would
otherwise be traded for size.

**Development checks**: `uv run pytest -q tests/test_219_test_lanes.py
tests/test_release_path.py`; collect and compare default, routine, each targeted
family and complete selections; then run the complete declared handoff gate. The
evidence names the exact post-US3 SHA, commands, policy/inventory hashes, node
unions, outcomes, durations, declared deterministic skips and expected live
skips. No scheduled workflow,
release action or protected-check activation is performed during fixture proof.

## Named traps and independent review

- **A single giant case defeats sharding**: prove fresh independently isolated member cases and their exact union; four jobs cannot divide an indivisible twenty-minute test.
- **A fresh interpreter per member discards reuse**: library launch count scales with workers, real CLI checks still cover every member and expected/actual state stays separate.
- **Delta dispatch operates on whole stories**: US3 alone owns this follow-up; preserve US1/US2 criteria and reconcile actual landing fingerprints before deriving the delta. Never infer completion from task checkboxes.
- **The complete judge prompt also spends the bound**: PR688's earlier 97,896-byte canonical diff plus a 455-byte passing-gate section exceeded the shared 98,304-byte allowance. Prefer the declared <=64 KiB US3 target; before costly gates check canonical `judge_input`/`assembled` and `factory.verify.judge.build_prompt` with the declared passing-gate layout, then recheck the final actual gate results and require `truncated_input` false. A guessed layout is only an early sizing control, never final gate evidence; do not raise limits or omit assertions.
- **Object presence does not make a checkout deep**: hosted full-corpus recovery can import the baseline object while the invoking checkout stays shallow. Preserve `_two_hop_repositories`' non-shallow guard as well as object probing; exercise a depth-one detached checkout both before and after the baseline object exists, keeping the named fixture default branch and repository-local config isolation. Never infer push safety from `cat-file` alone.
- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Shared-host residue** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): isolate temporary stores and compare before/after path identities; never clean unrelated operator data to make a test pass.
- **Candidate is not landing** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): a green shipped suite has missed reserved controls; require independently failing counterexamples and requalification of the exact final tree.
- **Speculative merge is its own revision**: PR source head, synthetic PR checkout, merge-group SHA and landed SHA differ. Each phase checks actual checkout and event identity; no artifact reuse across revisions/attempts.
- **Same computation is not independent evidence**: compare independent frozen inputs and intentionally corrupted results, not two readers of one cached verdict.
- **US2 output is not an input**: execute the documented parity and profile commands on a disposable target with the documented work directory nested beneath that target. Staging must finish without copying its own output recursively or reintroducing artifacts from a previous invocation. Prove equivalent complete corpus inputs, separate reference/candidate trees and stores, unchanged source sentinels and preserved unrelated paths. A helper-only test with a work directory outside the target does not exercise the documented invocation. Keep temporary output excluded from input staging without dropping legitimate corpus or source members; never solve this by deleting someone else's data.
- **Every input packet must close cleanly**: qualification releases only when every supplied packet independently proves a complete passing serial run. Combine the genuine complete passing packet with the genuine exit-2 collection-error packet and require HOLD with that packet's `failed` state and `collection-error:test_control.py` reason. A recognized-reason whitelist cannot turn an unknown failed or incomplete terminal reason into success, and one passing packet cannot erase another packet's failure. Keep the passing-only release control so an evaluator that always holds cannot pass.
- **Every US2 profile observation must match**: retain and compare the full locked environment alongside schema, corpus identity and membership, dependency lock and declared side/revision identity for every observation on both sides before supporting a reduction. Use the genuine three-observation exports for a matched positive. Independently change only `environment.python_version` in the second reference observation and then the second candidate observation; each must produce an explicit environment mismatch and no supported reduction. A projection that drops the environment, a first-row check, aggregate or precomputed matched flag cannot prove the remaining rows share its inputs. Preserve all observations in the timing distribution and variance.
- **US2 failures have phases** (extends memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): for each of call, setup and teardown, run one genuine recorder invocation whose earlier test raises a distinctive assertion and whose later test creates the readiness marker before hanging. Prove the earlier phase event precedes that later test, the process times out, and the exact distinctive message survives in both hash-bound raw child output and the qualification summary. `F`, `E`, `.E`, a nonempty field, or a test/phase label alone is insufficient assertion evidence. Hold optimization in every case. Keep the complete passing serial control and never replace the required same-run ordering with separate completed-failure and timeout packets.
- **The factory weighs assembled judge input, not the owned-files patch**: before any focused or full handoff gate, call `factory.verify.diffcheck.judge_input` against the exact node base and pass that result to `factory.verify.diffbounds.assembled`; repeat the same measurement on the final returned tree. Do not substitute `git diff --cached`, `wc -c`, a source-file total or a hand-built scratch index. Accepted base `cbbc929df77332464fc7f1e22f8e3fcccbde4121` sets both the hard diff refusal and judge-input allowance to 98,304 bytes. Archive `b0c953fe4594da696fa1d5afe06a758ca36e7c2e` assembled to 98,280 bytes, leaving only 24 bytes and no room for another workaround; simplify the recovery instead of dropping controls or crossing the bound. Keep the four owned paths, unowned `.cache/us1_evidence.py` and ignore configuration untouched; preserve readable names, type annotations, diagnostics, tests and evidence. Only the canonical assembled measurement proves admission, and crossing 98,304 requires the already-declared slicing decision rather than a ceiling or scope change.
- **US2 evidence reports the run it measured**: derive corpus membership/count and source identities from retained raw results. The rejected summary claimed 206 members while its six profile observations recorded 207; do not hardcode either count or copy that summary into the retry. Record actual execution revisions, source hashes and commands; if sandbox and returned Git identities differ, explain their mapping and recheck the final returned source. Local profile or test success does not claim factory, hosted or landed qualification.
- **A frozen baseline is an input, not ambient checkout history**: pin accepted pre-US1 revision `787ba8503855dca30a5b67c39feca463d0663666` and expected `factory/roadmap/models.py` SHA-256 `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`. Probe the independent target and declared baseline repository first. A one-commit shallow declared repository cannot ask its configured origin's default upload-pack for an unadvertised raw SHA; PR683 proved that fails even when the object is reachable from an advertised branch. Query `origin` by remote name with `git -C <declared-repository> ls-remote --symref origin HEAD`. Resolve the declared repository's config path with Git itself, without the implementation parsing or copying any config value. Initialize the disposable private bare relay and give only its `ls-remote`/`fetch` subprocesses a read-only view of that path via `GIT_CONFIG_GLOBAL`; use remote name `origin`, the advertised default ref, `--no-tags` and an empty `--refmap=` so no configured tracking ref appears. The relay's own local config remains authoritative for its bare identity and must contain no copied remote, URL-rewrite, HTTP-header or credential entry before or after. Verify the pinned commit and source hash in the relay, expose the pin under an ephemeral private transport ref, fetch that advertised relay ref into the declared repository, and use the now-advertised declared ref to fetch into the independent target. Delete both transport refs and the relay in a `finally` path. The declared repository's `.git/shallow` existence and bytes, object absence before the relay hop, refs, HEAD and worktree must remain untouched until it receives the advertised pinned ref; the origin is never mutated, and no private ref is pushed or survives. Construct the regression origin with an explicit named branch and symbolic default `HEAD`; never inherit that contract from the invoking checkout, which may be detached. In a separate control, give only the declared repository a local URL rewrite from an opaque authenticated-style origin URL to the fixture origin. The config-view relay fetch must work through remote name `origin`, while the same relay without that view must fail; neither output nor retained relay config may contain the opaque URL, rewrite or credential marker. Prove both shallow repositories initially lack the object, both receive the pinned commit and hash, and their before/after shallow bytes, ref sets and checked-out worktrees are identical with no private ref or relay left behind. Refuse if the default branch does not advertise or contain the pin, the hash differs, authentication/transport context is unavailable, config isolation fails, or cleanup cannot be proved. **Forbidden**: implementation-level reading or copying of credential-bearing config values; exposing the config path outside the relay environment or exposing its values in arguments, output or evidence; `--unshallow`, `--deepen`, `--depth`, writing/removing/reconstructing `.git/shallow`, or otherwise deepening the declared repository; inferring the baseline with `HEAD^` or `git log`; copying baseline source/corpus into the story; publishing a support ref; fetching tags; changing upload-pack configuration; or weakening the independent process/tree/store checks.
- **Local and hosted deadlines are different**: preserve the 1800-second local pin, 60-minute hosted job policy and separately evaluate the queue's end-to-end 60-minute response allowance. Generic parity and profile subprocess helpers must not impose a private bound shorter than 1800 seconds: remove the literal 900-second cutoff and rely on the declared outer gate, or pass a declared bound of at least 1800 seconds. Short deadlines remain permitted only for the intentional readiness-armed hang controls. A faster local run does not cure a contradictory inner wall; exact-head hosted execution must complete under the declared policies.
- **Pre-US3 timings are stale classification evidence**: remeasure the landed member family on one exact accepted US3 revision. The old monolith identifies where to look, not what to defer.
- **A module marker moves cheap controls with the hotspot**: mark only the post-US3 full-corpus member family in `tests/test_219_validator_parity.py`; keep every other transport, nested-repeat, corruption, profile and phase control in routine admission.
- **A registry is a current input, not frozen validator code**: the PR697 repair stages the same current declared registry independently for both sides and hashes it. Preserve `test_parity_uses_the_same_current_declared_registry`, including empty/malformed ambient-registry negatives, in routine admission. Its addition changes neither the corpus-member family nor US4's marker-only write authority.
- **A blanket image marker silently defers tomorrow's test**: mark the four named image functions individually, not their module. Add a new unmarked function beside them and prove routine selection; inject a module-wide extended marker and require marker/policy-drift refusal. Only fresh parameters of an explicitly declared family inherit that family's classification.
- **A linked worktree does not isolate Git refs**: the post-US3 audit reproduced concurrent baseline transports colliding on their shared private ref. PR697's pending repair locks canonical common directories in a stable order through the initial object probe, transport and cleanup, including failure paths and linked declarations. Preserve the lock-ownership control and strict before/after ref, HEAD, shallow and worktree checks; never delete the retained lock inode or unrelated refs. Use an independent Git object/ref store for matched measurements because unrelated Git writers do not participate in that lock. Execution isolation alone is not a production-concurrency fix. Mechanism and repair evidence: `/home/admin/ergane-ops/0.7/baseline-staging-repair-review.json`.
- **A private checkout path still shares Git registration**: concurrent linked-worktree creation can observe a sibling's empty, not-yet-filled `commondir` file and fail before parity starts. PR697's pending repair materializes the pinned baseline with an invocation-private index instead of registering a linked worktree. Preserve its pinned bytes and executable mode, original index and dirty candidate content, sibling metadata and invocation-owned cleanup controls in routine admission. US4 adds no driver or batch-test write authority.
- **A Git marker is not a repository** (memory 5added43-8239-4ca4-bfdb-ac7263359058): selector identity uses Git's actual top-level, commit and tree resolution; preserve valid linked-worktree gitfiles and refuse an invalid marker instead of accepting directory existence.
- **Unclassified means routine**: an unknown test, marker or path cannot disappear into neither lane. Default new deterministic tests to routine admission and default ambiguous routing to every extended family.
- **Collection is not execution**: exact node counts and set equality do not prove outcomes. Complete regression verifies the same-revision JUnit identities, terminal outcomes, expected live skips and exit status.
- **The extended selector is not the release gate**: `-m extended_regression` omits routine tests. Exact-candidate qualification runs unfiltered `uv run pytest -q` and proves routine plus extended work together.
- **Hosted and internal parallelism must not multiply**: category selection does not change US3's execution contract. One hosted partition still selects one internal worker; standalone one-to-four worker behavior remains intact.
- **Workflow ownership is already ordered elsewhere**: US4 adds the inert selector and reusable complete-regression route but does not edit `.github/workflows/test.yml`; 220 and 221 retain their declared activation ownership.
- **Release-workflow scanning is lexical**: the release-path control treats any workflow containing its release verb as capable of that action. Keep that word entirely out of the scheduled/manual regression workflow, including comments and step names.
- **A planned successor is not an authorized dispatch**: keep this patch separate from the US3-only continuation. After US3 acceptance, refresh identities and derive US4 alone; planning neither compiles nor starts it.
- **Planning readiness is not admission**: branch-local ready frontmatter does not authorize the shared roadmap, pilot, worker refresh or release action.
- **Future observations cannot be pre-PR criteria**: commit bounded local tests/evidence now; the Operator collects genuine hosted/landing proof after return.
- **Four workers can accidentally become five**: the user clarified four per workflow run; collection, serial control and aggregate phases must not overlap the four-worker phase. Multiple runs are not a repository-wide quota claim.

## Verification and checkpoints

Test first at the owning boundary; keep useful incremental checkpoints before risky
or long work. A focused development check is not the full handoff gate. Rerun relevant
checks after changes/failures, then complete the declared gate and independent pipeline.
Retain selected exact output in story artifacts, full raw evidence outside the diff.
The validator checks record structure, not semantics; this refinement's adversarial
review and post-return Operator checks remain distinct. No model/provider or shared
service is required for deterministic fixtures. Rollback preserves evidence and uses
normal protected changes; a failed gate never authorizes bypass.

## Refinement Record

```yaml
version: 1
reviewed_revision: deb2284309d88d3730472e9bd6b3f56bbe6690a5
stories:
  US1:
    tests:
    - path: tests/test_219_validator_freshness.py
      status: new
      disposition: add
      assertion: Run differential validation against a frozen baseline implementation using fresh independent
        inputs; count the proven hotspot work and mutate specs, source, registry and corpus between calls.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md US1
    - path: tests/test_089_validate_checks_fixes.py
      status: existing
      disposition: preserve
      assertion: Unknown fixes keys refuse with key/store attribution; archived/open findings keep their
        existing routing; current and legacy store roots remain isolated under test.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_102_unprovable_criteria.py
      status: existing
      disposition: preserve
      assertion: Unevidenced runtime clauses refuse; committed-test or declared-gate evidence admits;
        absent manifest is an honest skip and corpus verdict remains unchanged.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: Library composition preserves layer execution and checked ordering, report channels and
        honest absent-input coverage without importing the CLI back into the library.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_219_validator_freshness.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - factory/roadmap/models.py
    - factory/spec/layers.py
    - tests/test_219_validator_freshness.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_219_validator_parity.py
      status: new
      disposition: add
      assertion: Exercise the real library and CLI over every corpus member, compare all report channels
        to a separate baseline checkout and deliberately corrupt a result; run before/after profiles on
        matched inputs. Exercise documented nested staging without recursive output or input loss;
        reject environment and every other mismatch in any later observation on either side; require
        every supplied serial packet to close cleanly; retain distinctive call, setup and teardown
        assertions in raw and summary evidence before a later readiness-armed timeout; acquire the pinned
        baseline through advertised refs in a disposable relay under default Git settings; remove the
        private 900-second wall; and measure assembled input below 98,304 bytes, alongside matched-profile
        and complete-serial positives.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md US2
    - path: tests/test_089_validate_checks_fixes.py
      status: existing
      disposition: preserve
      assertion: Unknown fixes keys refuse with key/store attribution; archived/open findings keep their
        existing routing; current and legacy store roots remain isolated under test.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_102_unprovable_criteria.py
      status: existing
      disposition: preserve
      assertion: Unevidenced runtime clauses refuse; committed-test or declared-gate evidence admits;
        absent manifest is an honest skip and corpus verdict remains unchanged.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: Library composition preserves layer execution and checked ordering, report channels and
        honest absent-input coverage without importing the CLI back into the library.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_219_validator_parity.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/compare_validator.py
    - docs/ci/validator-qualification.md
    - tests/test_219_validator_parity.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_219_validator_parity.py
      status: existing
      disposition: replace
      assertion: Replace only test_scenario_1_full_corpus_repeats_without_mutation's monolithic execution
        shape with fresh independently assignable member cases whose exact union retains every ordered
        library channel and real CLI stdout/stderr/exit comparison, baseline/source identities, separate
        side processes/roots/stores, nested-work repeat and unchanged source/unrelated sentinels.
        Preserve test_scenario_1_all_report_channels_and_streams_agree; the shallow-baseline refusal/recovery,
        two-hop default-Git and local-config-exclusion controls; test_scenario_2_deliberate_corruptions_fail_individually;
        test_scenario_3_profile_reduction_and_later_row_controls with all three observations per side; and
        test_scenario_4_phase_failures_hold_and_passing_control_releases with actual call/setup/teardown
        assertion messages in hash-bound raw and summary output, genuine collection-error HOLD and passing RELEASE.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-005/FR-006/FR-007;
        user-adopted September 26 continuation, docs/ci-concurrency-refinement-2026-09-26/operator-continuation.md
    - path: tests/test_219_corpus_batches.py
      status: new
      disposition: add
      assertion: Complete fresh member inventory; serial/parallel full-channel and real CLI parity; bounded
        isolated library process reuse; failed, missing, duplicate and foreign results; mutations and no
        nested fanout; deterministic launch counts and actual phase evidence.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-005/FR-006/FR-007
    - path: tests/test_219_validator_freshness.py
      status: existing
      disposition: preserve
      assertion: Same-size/mtime edits, corpus changes, monkeypatched readers, mutable parse results and
        concurrent roots preserve current reads and isolated parse intermediates.
      decision: Accepted 219-US1; unchanged
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: Every freshly enumerated corpus member retains actual CLI/library parity and complete report
        channels; corruption fails.
      decision: Existing landed corpus contract; unchanged
    preserved_behavior:
    - US1/US2 criteria, task slices and accepted evidence remain immutable; US3 executes only after the
      actual US2 landing.
    - The accepted predecessor tests/test_219_validator_parity.py retains every corruption, Git transport,
      phase-failure, full-channel comparison and no-residue assertion; only the monolithic execution shape
      is replaced under FR-005/FR-006 with the exact assertion mapping above.
    - Local serial gate, 1800-second limit, native speculative merge verification and independent judge
      remain unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_219_corpus_batches.py
      - uv run pytest -q tests/test_219_validator_parity.py tests/test_219_validator_freshness.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator verifies the actual US2 landing and refreshes its test reference before US3-only delta
        dispatch; accepted US3 evidence joins the complete 221 pilot and 222 release packet.
    writes:
    - scripts/ci_evidence/compare_validator.py
    - docs/ci/validator-qualification.md
    - tests/test_219_validator_parity.py
    - tests/test_219_corpus_batches.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us3-evidence.md
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_219_test_lanes.py
      status: new
      disposition: add
      assertion: Independently collect disjoint routine, extended and live roles and prove each execution
        envelope, admission-by-default, exact marker policy and post-US3 member preservation. Refuse missing,
        duplicate, foreign, stale, zero-test, newly skipped or failed recorder evidence and any mismatch among
        repository commit/tree, policy digest, result packet, supplemental JUnit, terminal/status evidence and
        workflow run attempt. Prove explicit-repository changed-path routing, fail-closed ambiguous identity,
        retained hashed evidence, a same-revision reusable complete-regression workflow and the tag-only
        release prerequisite without activating required PR checks.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-008/FR-009/FR-010/FR-012/FR-013/FR-014
    - path: tests/test_219_validator_parity.py
      status: existing
      disposition: replace
      assertion: Add selection metadata only to the accepted US3 full-corpus member family after remeasurement;
        preserve every member identity, full-channel library/real-CLI assertion, worker bound, transport,
        corruption, profile, phase-failure and cleanup control, including the current-registry parity
        control added by PR697. Every non-hotspot control remains routine.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-008/FR-011
    - path: tests/test_218_profile_validator.py
      status: existing
      disposition: replace
      assertion: Mark only test_scenario_1_profile_names_named_work_and_actual_identity as uncategorized
        extended regression after post-US3 timing; preserve its profiling, identity and evidence assertions,
        route its own or policy changes to all extended work and leave the other three scenarios routine.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-009/FR-011
    - path: tests/test_089_validate_checks_fixes.py
      status: existing
      disposition: replace
      assertion: Mark only test_validate_fixes_less_specs_in_real_corpus_unchanged as validator-corpus
        extended regression; preserve its complete real-corpus verdict and every other test's routine selection.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-009/FR-011
    - path: tests/test_102_unprovable_criteria.py
      status: existing
      disposition: replace
      assertion: Mark only test_the_real_corpus_verdict_is_unchanged as validator-corpus extended regression;
        preserve its corpus result and all focused admission/refusal controls in routine selection.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-009/FR-011
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: replace
      assertion: Mark only test_both_faces_agree_over_every_corpus_spec as validator-corpus extended regression;
        preserve every report channel and keep corruption, fresh-enumeration and in-process CLI controls routine.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-009/FR-011
    - path: tests/test_container_image_builds.py
      status: existing
      disposition: replace
      assertion: Classify all four real-image cases together as container-image extended regression while
        preserving the shared build fixture, confinement UID, writable home and installed-CLI assertions.
        Mark named functions individually so a new ordinary test in the same module remains routine;
        blanket module markers and undeclared extended families are refused as policy drift.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md FR-009/FR-011
    - path: tests/test_219_corpus_batches.py
      status: existing
      disposition: preserve
      assertion: Preserve exact fresh member union, full-channel serial/parallel equivalence, side/invocation
        isolation, missing/duplicate/failed/foreign result refusal, one hosted worker, standalone 1..4 bounds,
        launch accounting, phase failures and cleanup. Preserve PR697's sibling-registration/private-index
        control and common-directory lock ownership through successful or failed cold-transport cleanup,
        including linked declarations. This module remains routine and is not edited.
      decision: Accepted 219-US3; spec.md FR-008/FR-011
    - path: tests/test_219_validator_freshness.py
      status: existing
      disposition: preserve
      assertion: Same-size/mtime changes, added/removed/renamed corpus entries, monkeypatched readers,
        mutable results and concurrent roots still prove fresh isolated validation. No marker or code edits.
      decision: Accepted 219-US1; spec.md FR-008
    - path: tests/test_release_path.py
      status: existing
      disposition: preserve
      assertion: Ordinary branch/PR/merge-group workflows cannot publish; tag/version and package checks,
        protected dependency relationships and dry-run no-publication assertions remain unchanged.
      decision: Existing release contract; spec.md FR-014 adds only the regression prerequisite
    preserved_behavior:
    - US1-US3 criteria, accepted evidence, execution semantics and story identities remain immutable; US4 starts
      only from the accepted US3 landing and refreshes this record against that revision before dispatch.
    - Marker edits change selection metadata only. No listed assertion, fixture, corpus member, worker limit,
      expected skip, test body or terminal outcome is deleted, sampled, rewritten, skipped or xfailed.
    - The local serial gate and active required workflow remain unchanged. Complete scheduled, manual and tag
      regression runs the full deterministic suite on one exact revision and reports declared deterministic
      skip conditions plus existing live-tier skips without accepting an unclassified skip.
    - The release workflow remains operator-tag-only; successful regression supplies evidence and no release,
      workflow activation, ruleset mutation or external action authority.
    checks:
      development:
      - uv run pytest -q tests/test_219_test_lanes.py tests/test_release_path.py
      - uv run pytest -q --collect-only
      - uv run pytest -q -m "not extended_regression" --collect-only
      - uv run pytest -q -m "extended_regression and validator_corpus" --collect-only
      - uv run pytest -q -m "extended_regression and container_image" --collect-only
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator verifies the accepted US3 landing, refreshes post-US3 timings and derives a US4-only delta;
        accepted 221 activates routine admission and accepted 222 consumes exact-candidate regression evidence.
    writes:
    - pyproject.toml
    - scripts/ci_evidence/test_lanes.py
    - scripts/ci_evidence/test-lanes.json
    - docs/ci/test-strategy.md
    - .github/workflows/regression.yml
    - .github/workflows/release.yml
    - tests/test_219_test_lanes.py
    - tests/test_219_validator_parity.py
    - tests/test_218_profile_validator.py
    - tests/test_089_validate_checks_fixes.py
    - tests/test_102_unprovable_criteria.py
    - tests/test_133_us4_corpus_parity.py
    - tests/test_container_image_builds.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us4-evidence.md
    shared_writes: []
    open_questions: []
```
