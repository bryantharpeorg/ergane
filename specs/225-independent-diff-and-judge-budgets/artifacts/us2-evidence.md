# US2 evidence — stopped at the decomposition boundary

Assignment base: `17148c144fb11588b3d758be0e4fcf72b79ebcc4`.
No worker or active workflow was changed. This is a partial handoff, not a
verification claim. The plan requires stopping when the pre-suite output
measurement is materially above 45 KB; the first exact measurement was 56,333
bytes. Required controls and documentation have not been pruned to meet it.
The Operator question was sent through `$ATTEMPT_ARCHIVE/question`; no answer
arrived within the declared three-minute window.

The test-first selected run recorded eight expected failures before the ordinary
prompt, fit helper and governance implementation. After implementation and test
fixture corrections, this focused command passed:

```text
uv run pytest -o addopts= -q tests/test_225_us2_evidence.py tests/test_190_us3_governance.py -k 'not private_halt_runs and not without_runtime and not public_gateway'
17 passed, 3 deselected in 0.59s
```

A separate broad US2 development run was already in progress at the stop. It
started before subsequent fixture corrections and golden regeneration; its
results cannot verify the current tree. It was interrupted at the mandatory
planning boundary, with owned descendant processes terminated. The complete
declared parallel handoff
gate was deliberately not started after the planning refusal. Full logs remain
in ignored `.cache/us2/`, outside the judged patch.

Production measurement and prompt diagnostics, pasted from tool output:

```text
ordinary complete evidence: diff=98304, gates=516, total=98820, limit=131072
evidence=131072: assembled whole; truncated_input=False
evidence=131073: INCOMPLETE_REVIEW_INPUT: incomplete review input: diff=98304 bytes, gates=32769 bytes, total=131073 bytes, limit=131072 bytes
largest base parser-rendered criteria: specs/017-peer-channel/spec.md; requirements=30; scenarios=40
full content bytes=139742; role+content bytes=139752; template allowance=1024; output tokens=16000; synthetic required window=156776
window=156776: accepted required=156776
window=None: PROVIDER_INPUT_CAPACITY: judge input window is unknown or invalid
window=156775: PROVIDER_INPUT_CAPACITY: judge input window insufficient: messages=139752 bytes, template=1024 tokens, output=16000 tokens, required=156776 tokens, window=156775 tokens
judge entry sha256=33b567ea292c8a02a88d287ea9d0542e342d16ea65067d10561b419c1315db24
judge entries=1; judge retries=2
governance: D-077 -> D-078; constitution 2.17.0 -> 2.18.0
```

The committed new controls drive the real activity at both evidence boundaries,
assert one transport call at 131,072 and zero at 131,073, check the non-retryable
error type and measured bytes, and drive `_score` and `_reap_finished` to KILLED
with the innermost refusal reason. The corpus reader uses the production parser
on frozen base specs; invalid drafts cannot supply dispatched criteria. Persona
identity and count are compared to base bytes. The synthetic fit proof is not a
real-model window or release-canary claim.

First exact pre-suite preflight (with `.venv/bin` on PATH):

```text
ergane check output . --base-ref 17148c144fb11588b3d758be0e4fcf72b79ebcc4 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 56333
limit_bytes: 98304
```

D-078 is appended after the complete base decision-log prefix; constitution
2.18.0 keeps the prior amendment history. All required handoff gates, a fresh
post-edit development run, and the Operator's release canary remain outstanding.
