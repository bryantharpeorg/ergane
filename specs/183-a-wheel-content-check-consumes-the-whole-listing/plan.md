# Implementation Plan: a wheel content check consumes the whole listing

## Exact seam and reproduced mechanism

Refined against buildout `9ef5933cee88cb9d78dd6d4cc4d64ccf726c9c92`
and PR562 candidate `18bc5cce6b926213f7836eb78b352d80a1391871`.
Re-resolve these anchors by symbol or workflow step on the dispatch base:

- `tests/test_release_path.py:119` — `_run_release_workflow_dry_run` executes the
  real shell mirror with an isolated temporary output directory and caller
  environment. Its adjacent script enables `set -euo pipefail`, builds the
  wheel, and currently confuses upstream SIGPIPE with an absent archive member.
- `tests/test_release_path.py:327` —
  `test_release_path_builds_validates_and_stops_without_pypi_credentials`
  preserves the no-credential/no-tag publication boundary.
- `.github/workflows/release.yml:68` — `Validate wheel metadata and contents`
  repeats the same unsafe membership pipeline on the production release path.
- `.github/workflows/test-release.yml:36` —
  `Validate wheel metadata and contents` repeats it on the TestPyPI rehearsal.

The fast feedback loop is a dynamic dry-run test with a controlled `unzip`
seam. For metadata reads, the seam delegates to the real executable. For the
listing read, it emits the exact member and then sufficient trailing records
that the current `grep -q` consumer closes the pipe while the producer still
writes. The current script must fail this test for the reproduced reason; the
repair must make it pass by consuming to EOF. A second controlled listing omits
the member and must retain the named refusal.

## Implementation

1. Add the deterministic valid-listing and missing-listing controls at the
   existing dry-run release seam. Keep the fixture isolated in `tmp_path`; do
   not touch a repository-wide executable, real archive, credential or network.
2. Replace the member check with exact matching whose consumer reads the whole
   listing before returning. Do not merely ignore exit 141: a real listing
   failure and a genuinely absent member must still fail closed.
3. Apply equivalent membership semantics to the production and TestPyPI
   workflow steps. Keep each workflow's triggers, permissions, job ordering,
   artifact set and publication steps byte-for-byte unchanged outside the
   smallest necessary membership-check lines.
4. Run the focused dynamic controls, the complete release-path module and the
   declared repository gate. Review the diff for only the owning test and two
   workflow files and keep it beneath the judge-input limit.

## Traps

1. **A successful grep is not a successful pipe.** Under `pipefail`, the
   producer's SIGPIPE is part of the pipeline status even when `grep -q` found
   the exact member.
2. **Do not special-case exit 141.** Swallowing an upstream status can hide a
   corrupt archive or a real `unzip` failure. Consume the listing instead.
3. **Exact member identity remains required.** A substring such as
   `backup/factory/personas.yaml.old` is not the member being validated.
4. **The regression must execute shell behavior.** A source-text assertion
   alone cannot prove that the producer reaches EOF or that the failure branch
   stays closed for a valid wheel.
5. **Keep the three surfaces aligned.** Fixing only the dry-run test leaves the
   actual release or rehearsal path exposed; changing only workflows leaves CI
   unable to detect recurrence.
6. **Do not publish while testing.** Every dynamic control runs without a tag or
   credential and must prove no publish marker appears.
7. **Do not absorb 175.** Docker removal, version 0.6.0, release notes and final
   publication graph remain separate release-candidate work.
8. **No new dependency.** The repository already has the shell, unzip and
   Python facilities needed for this repair.

## Verification and landing

The node works test-first and runs the repository's declared deterministic gate.
The normal judge and native merge queue remain required. After landing, the
operator repeats the long-listing and missing-member controls on the exact final
head, resolves the finding only with that evidence, then resets/retries terminal
182 from a base containing 183. Terminal 180 remains behind 182 and is not
reset by this story.
