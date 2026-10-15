# US2 complete-evidence verification

Assignment base: `6c7711513364c0f6a9066b736df13e7141779aa9`.
The saved `820de3e` draft was reviewed and its evidence reproduced here.
D-078 appends after D-077; constitution 2.18.0 follows 2.17.0. Tests compare
the complete earlier decision-log prefix and historical amendment text with
the assignment base. The Operator's continuation ruling permits this scope
below 65,536 assembled bytes; required controls have been retained.

Fresh test-first output, before implementing the evidence and governance changes:

```text
5 failed, 15 deselected in 0.74s
```

Those failures cover the maximum admitted diff, both exact evidence boundaries,
the largest corpus prompt and the governance append. The first full focused
run exposed the saved draft's 150,170-byte fixture expecting whole delivery:

```text
1 failed, 1103 passed, 1 warning in 364.55s (0:06:04)
```

That fixture remains a refusal control, with a separate fitting real-reader
control added. After correction, the current boundary,
admission-ripple and small-diff controls subsequently produced:

```text
21 passed in 0.86s
```

The boundary activity control records exactly one transport call at 131,072,
asserting the complete diff and every gate block in the actual request. At
131,073 it records zero calls and a non-retryable `INCOMPLETE_REVIEW_INPUT`,
never `JUDGE_UNAVAILABLE`. The real `_score` / activity / `_reap_finished`
chain ends KILLED with the measured overflow as its terminal reason, so it
cannot compose a PASS. A 150,170-byte historical real-reader fixture still
refuses; a real-reader diff between the legacy preparation limit and evidence
limit is carried whole, while direct `prepare_diff` retains disclosed elisions.

Production diagnostics, pasted from this attempt's tool output:

```text
ordinary complete evidence: diff=98304, gates=516, total=98820, limit=131072
evidence=131072: assembled whole; truncated_input=False
evidence=131073: INCOMPLETE_REVIEW_INPUT: incomplete review input: diff=98304 bytes, gates=32769 bytes, total=131073 bytes, limit=131072 bytes
largest base parser-rendered criteria: specs/017-peer-channel/spec.md; requirements=30; scenarios=40
full content bytes=139742; role+content bytes=139752; template allowance=1024; output reserve=16000; required synthetic window=156776
fit sufficient (156776) accepted: required=156776
fit None: PROVIDER_INPUT_CAPACITY: judge input window is unknown or invalid
fit 156775: PROVIDER_INPUT_CAPACITY: judge input window insufficient: messages=139752 bytes, template=1024 tokens, output=16000 tokens, required=156776 tokens, window=156775 tokens
judge entry sha256=33b567ea292c8a02a88d287ea9d0542e342d16ea65067d10561b419c1315db24; base identical=True; entries=1; max retries=2
governance: base D-077 / 2.17.0; append D-078 / 2.18.0
```

The corpus search parses every valid base `specs/*/spec.md` with production
`parse_spec` and renders every requirement and scenario through `build_prompt`.
The largest content envelope is 017, with all 30 requirements / 40 scenarios.
The synthetic fit controls preserve the prompt and the exact judge entry;
no real model input window is claimed. The Operator's real current-model
release canary and empty-floor exact-revision refresh remain separate actions.

Full logs remain in ignored `.cache/us2/`, outside the judged patch. The four
validate goldens were regenerated from the production CLI. No live worker,
workflow, persona, route, manifest or hosted timing hint was changed.

Complete declared handoff gate on checkpoint
`4b99bad6aa3cf7e1f2cca55f48e3d047a64c3461`, fresh tool output:

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-41741fc36d3147139c60859bdb6fa380
{"status": "PASS", "errors": []}
Audited outcomes: 9212 passed, 56 skipped, 0 failed; 9268 total.
```

All four owned processes completed with exit 0. All five US2 controls passed
inside this gate. The raw aggregate retains all 9,268 per-test phase records.
The pre-suite pinned output check returned:

```text
output: PASS
has_diff: yes
patch_bytes: 63066
limit_bytes: 98304
```

Only this evidence artifact was amended after the successful handoff gate.
