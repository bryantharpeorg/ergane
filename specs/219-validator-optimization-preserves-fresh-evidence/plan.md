# Plan: CI-B — Measured validator optimization

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`5e80014fc6f7c5ef2b8dd707e965b1807a39ce7a`. The original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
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

## Named traps and independent review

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
reviewed_revision: 5e80014fc6f7c5ef2b8dd707e965b1807a39ce7a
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
```
