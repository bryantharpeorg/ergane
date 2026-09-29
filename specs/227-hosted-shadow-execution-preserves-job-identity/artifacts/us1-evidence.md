# US1 verification evidence

- Base revision: `09f519e582895bf03c7b892539dfd546c0e1407b`.
- Toolchain archive SHA-256: `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`.
- `actionlint_1.7.12_linux_arm64.tar.gz`; `.cache/actionlint-v1.7.12/actionlint --version` reported `1.7.12`.
- Positive controls executed the real serial recorder, timing collector, planner, four workers and aggregator rendered from `.github/workflows/test.yml` in disposable roots. Each partition used a distinct whitespace- or metacharacter-bearing runner value and completed with disjoint serial outcome parity.
- Independent frozen provider controls exercised the actual two-page `gh api` projection through a fake credential-bearing CLI at the boundary. Direct REST names and snake-case `runner_name`, `run_attempt`, and `head_sha` fields passed. Independently mutated prefixed names, camel-case runner fields, missing/duplicate/truncated pages, wrong run/attempt/head, failed or unavailable rows refused.
- Mutually agreeing result and packet forgeries with wrong job or runner versus the frozen provider expectation refused in aggregate.
- Timeout controls declared `3300` inside the job's unchanged `60` minutes (explicit `300`-second headroom), rejected restored hosted `1800`, preserved the local `1800`-second gate, and proved scaled timeout evidence remained non-success.

Outcomes:

```text
actionlint -shellcheck= -pyflakes= .github/workflows/test.yml -> exit 0 (pre-suite and post-suite)
uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py -> 74 passed; exit 0
uv run ergane check output . --base-ref 09f519e582895bf03c7b892539dfd546c0e1407b --write-scope worktree --diff-size-limit 98304 -> PASS; has_diff=yes; patch_bytes=64231
uv run pytest -q -> 8077 passed, 58 skipped, 26 warnings; exit 0
```

- Declared handoff gate: the final `uv run pytest -q` command above.
- Declared independent pipeline: the outside-of-node pipeline remains mandatory; its judge verdict is expected after return.
- No hosted activation, provider contact, credential material, workflow mutation, release action, or historical evidence rewrite occurred.
- Worktree SHA-256 fingerprints: workflow `8ca5aa421069e086821d870634e2cbd166bc2b0646b1b6151573e4cb96b21366`, aggregate `176d1ea7b6abc4bbc6405113cadb46cde71d6d73c8c52f2caa73ba3891ea37a6`, provider assembler `cfb8cbe403e66bc58cb89d2d861eb085f2e6aecc745f22fe7fba9e2184219d0e`, executable controls `17837d580315a65972e2000d7c65fd5ffcc64e51532049470f84a5020a10a12f`, shadow workflow policy `3909516b2fe0dafeb9c247f7f36e3af3aad523aaf02973a04fbf600eab9258a5`, checklist `13dfd627f4dc07eeb54b0db190448d8dd0982da16a8248276a4e0e3d45849332`.
