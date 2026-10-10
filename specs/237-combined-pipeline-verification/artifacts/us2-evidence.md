# US2 admission evidence

## Sealed input

The private input manifest declares schema `ergane.operator.approved-pilot-inputs/1`,
revision 7, 11 new trios, 33 authored files, prior corpus 218, expected corpus
229, and exact accepted source `b2d5368624ed8cd782a2c34bff564e34f760f4de`.
Its SHA-256 is
`400b3cf3cc0dc530b0ccddb43bc05f735d8b4fee9c1d6f1128e0de7cf11daa8b`.
All 33 declared source hashes matched their manifest entries byte-for-byte before
admission. The destination directories were absent before the copy.

The admitted files are exactly the declared 33 files for features
`239-recovery-pilot-admission` through `249-size-refusal-base`; each copied file
matched its sealed SHA-256 after admission. No existing trio was modified. The
only existing tracked file changed is the corpus-size constant in
`tests/test_218_profile_validator.py`; the existing release, runtime, CI,
standards, model, and manifest declarations are unchanged. The ten maintenance
specifications explicitly remain outside the selected 47-story release.

## Corpus proof

The unchanged complete-corpus assertion was run immediately after admission and
before metadata reconciliation. It failed truthfully:

```text
AssertionError: assert 229 == 218
```

Only `EXPECTED_CORPUS_SIZE` was changed from `218` to `229`. The same
scenario-level assertion then passed. The complete focused file
`tests/test_218_profile_validator.py` also passed: 4 tests in 33.36 seconds
(1 deprecation warning about the legacy `factory.yaml` name). No test, marker,
skip, or assertion was removed or weakened.

## Validator and assembly

The actual `ergane spec validate --json` command passed for all eleven trios
against an owned materialization of the exact accepted source. The actual
`ergane spec derive --json` command also passed for all eleven trios.
`239-recovery-pilot-admission` skipped only `refinement_record`; each of the ten
maintenance trios skipped `fixes` because no findings store was present and
`refinement_record` by legacy policy. No validator findings or refusals occurred.

Assembly produced the immutable identities below:

- `239-recovery-pilot-admission`: `us1`, and `us2` with merged dependency on `us1`.
- `240-findings-credential-boundaries` through `249-size-refusal-base`, except `239`: one `us1` identity each.
- All ten maintenance stories have the new `US1` story keys and feature-qualified immutable refs.

## Input refusal controls

A positive manifest audit admitted all 33 declared inputs. Negative controls
were then exercised in owned temporary fixtures and all refused before copying
an unauthorized result:

```text
missing:    REFUSED missing input specs/240-findings-credential-boundaries/spec.md
changed:    REFUSED changed input specs/240-findings-credential-boundaries/spec.md
foreign:    REFUSED invalid manifest shape
incomplete: REFUSED invalid manifest shape
```

The controls covered an absent source, a byte-changed source with a hash
mismatch, a destination outside `specs/`, and a 32-file manifest. The positive
control passed; no missing trio was manufactured and no scope was broadened.

## Output and declared gate

The exact ordinary output/hygiene check passed before the expensive gates:

```text
output: PASS
has_diff: yes
patch_bytes: 85722
limit_bytes: 98304
```

Two runs of the unchanged default declared gate command
(`uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400`)
reached the finite deadline and therefore failed, without a test assertion
failure. The first run completed two workers and left one worker incomplete
after 2,378 seconds. The second run completed all three non-exclusive workers
with 8,264 passed and 46 skipped tests, but its longest worker required 2,385
seconds, leaving no time to launch the 286-test exclusive worker before the
2,400-second deadline.

A subsequent complete run of the same gate implementation at the unchanged
2,400-second deadline, supplying the three raw runs as existing diagnostic
timing-history inputs, passed with status `PASS`, no errors, and no
cancellation. Its fresh full inventory contained 8,596 IDs: 8,538 passed and 58
skipped. All four local workers completed successfully. The incomplete and
deadline-failed runs remain diagnostic timing evidence, not PASS claims.

## Verification boundary

This prerequisite supplies no defect implementation, ordinary pilot throughput
credit, worker deployment, live activation, or release-completion claim.
Independent native, Kimi, hosted, protected-delivery, and attestation outcomes
remain pending and are not claimed here.
