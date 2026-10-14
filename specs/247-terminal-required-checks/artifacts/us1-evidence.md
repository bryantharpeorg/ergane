# US1 implementation and handoff evidence

Frozen assignment base: `b148a3f93f8d82758e0d077a5fdf7ca8bfd92341`.
Branch: `factory/247-terminal-required-checks/us1`.
Tested implementation: `2076156e0f549b983a4c94f9cfc6a28c8c7e9b83`.
Reviewed-plan source differs from the assignment base; all cited symbols were
resolved in the assigned tree. Only the declared US1 Writes changed.

Owned forge observations use the real `test` context from
`.github/workflows/test.yml`. Production obtains requiredness through GraphQL
`isRequired(pullRequestNumber: $number)`; optional execution failures stay pending.
CANCELLED/TIMED_OUT and skipped mandatory checks retain exact typed conclusions,
CHECK_EXECUTION cause and terminal non-success. Mixed FAILURE, conflict and base
facts remain recorded. Cleanup retains ENQUEUED until terminal cleanup completes,
preventing the scheduler from starting recovery during an activity await.

Actual EpicWorkflow tests assert one producing attempt, original gates, one queue
request, no sync/recovery/debugger/escalation/requeue, preserved cause/evidence,
salvage before removal and archive. They replay new histories and old activity
payloads with the new field removed. Old ordinary FAILURE/CONFLICT recovery and
the historical cancelled-was-pending/STALLED path remain meaningful. Real Temporal
converter tests cover new/old PrSnapshot, ObservedOutcome, Landing and NodeStatus;
the queue remains its original five members. The original pure rejection import
and three-parameter interface remain, accepting additive typed outcome evidence.

## Development observations

Valid pre-implementation red run:
`uv run pytest -q tests/test_247_maintenance_boundary.py`

```text
14 failed, 9 passed in 0.24s
```

An initial harness run reported `18 failed, 5 passed in 0.63s`; its missing
NodeRecord branch was fixed before the valid red run. Subsequent retained failures:

| Observation | Pasted result | Correction |
| --- | --- | --- |
| Real converter fixtures | `3 failed, 188 passed in 0.44s` | Correct NodeStatus constructor fields |
| Actual workflow/replay | `3 failed, 198 passed in 3.11s` | MERGED instead of KILLED exposed REJECTED/cleanup scheduler race |
| Cleanup-error fixture | `1 failed, 309 passed, 3 skipped in 11.03s` | Stub workflow logger outside a workflow loop |
| Terminal PR negative control | `2 failed, 35 deselected in 0.23s` | MERGED/CLOSED precede requiredness read |
| Existing forge import guard | `1 failed, 6 deselected in 0.15s` | Preserve rejection_cause import and legacy signature |

Final focused command:

```bash
uv run pytest -q tests/test_247_maintenance_boundary.py tests/test_mergequeue_models.py tests/test_classify.py tests/test_gh_client.py tests/test_temporal_payload_shape.py tests/test_moved_base_is_not_charged.py tests/test_landing_poller_failure_is_visible.py tests/test_gh_argv_contract.py tests/test_forge_landing.py
```

```text
319 passed, 3 skipped in 11.05s
```

The three existing skips report installed-gh field/capability gaps; the new
required-observation argv passed the installed-gh offline parser. No live forge,
provider, operator answer or protected landing was used by the fixtures.
Logs are local and excluded from the patch under `.cache/247/`.

## Exact output preflight and unchanged full gate

```bash
ergane check output . --base-ref b148a3f93f8d82758e0d077a5fdf7ca8bfd92341 --write-scope worktree --diff-size-limit 98304
```

The worktree-installed CLI was resolved by prefixing PATH with `$PWD/.venv/bin`.
Immediately before the final full-gate invocation:

```text
output: PASS
has_diff: yes
patch_bytes: 42316
limit_bytes: 98304
```

All full invocations used the unchanged declared command:

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

| Local raw record directory under `.cache/` | Result and retained facts | Observed executor seconds |
| --- | --- | ---: |
| `parallel-c2828ae113734b179ebdb47536f5b21d` | FAIL; Stopped locally to add MERGED/CLOSED lifecycle control; incomplete, no PASS. | 1554.315 |
| `parallel-1b494200783c4076afcc6f4fe8c41495` | FAIL; Forge import guard failed in worker 2; stopped locally to correct the pure interface; incomplete, no PASS. | 4786.215 |
| `parallel-d03a7d6d17e9478597fdc9992bda4785` | FAIL; Declared 3600-second deadline expired; workers 0/1 timed out; final exclusive partition never ran; no PASS. | 9372.602 |

Each invocation's actual driver output:

```json
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
```

Final invocation bound 9131 collected tests across four declared partitions.
Only three executors started (four-CPU shared allocation). Raw packet excerpts:

Worker 0:

```json
{"duration_s": 3599.372597398935, "exit_code": 124, "summary": {"call_absent": {"process-terminated": 140, "skipped-in-setup": 22}, "collected": 3506, "collection_errors": 0, "failed": 0, "passed": 3344, "setup_failed": 0, "skipped": 22, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}, "terminal": {"reasons": ["process-timeout", "session-absent"], "state": "incomplete"}}
```

Worker 1:

```json
{"duration_s": 3600.1745028321166, "exit_code": 124, "summary": {"call_absent": {"process-terminated": 525, "skipped-in-setup": 7}, "collected": 2866, "collection_errors": 0, "failed": 0, "passed": 2331, "setup_failed": 0, "skipped": 10, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}, "terminal": {"reasons": ["process-timeout", "session-absent"], "state": "incomplete"}}
```

Worker 2:

```json
{"duration_s": 2173.054578531999, "exit_code": 0, "summary": {"call_absent": {"skipped-in-setup": 12}, "collected": 2473, "collection_errors": 0, "failed": 0, "passed": 2459, "setup_failed": 0, "skipped": 14, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}, "terminal": {"reasons": [], "state": "complete"}}
```

Final runtime identity: `beb7cbadd448465385469f02a769fbfd`.
Fresh source hash: `9c19d5bbe1e5c3556f1e06d5a23d36ef77ef578605f7ac443c7a71a69f912bdc`.

The final run's existing forge import guard passed (raw call duration
47.54597577266395 ms), and all 37 US1 regression calls passed. This does not
supply complete handoff coverage. Workers 0/1 last completed teardown after
`test_build_worker_refuses_rather_than_booting` and
`test_the_reader_opens_no_file_beyond_the_corpus`. Their next declared cases
were worker registration and roadmap operator replay; both fixtures call
WorkflowEnvironment.start_local. Read-only process inspection found no owned
dev-server child at those pending setups. The startup cause was unknown at that
observation. The operator's subsequent answer identifies the boundary: the full
gate could not start the Temporal dev server inside the builder sandbox for want
of network. `WorkflowEnvironment.start_local` downloads the binary into the temp
directory on first use; the builder sandbox cannot fetch it. Worker 2 completed
normally; the other packets remain incomplete. No gate,
negative control, timeout, queue guard or acceptance condition was relaxed.

The preceding run also recorded the server-start fixture passing after
550351.6288739629 ms; that delay and both locally stopped invocations are retained,
not erased or converted into speed evidence. All supervisor cost_usd fields are
null. Producing-account tokens/dollars and test monetary cost are unavailable,
therefore unknown rather than zero. Executor seconds above include failed and
incomplete work and are not provider usage or pilot savings.

## Handoff state

The operator directed immediate handoff of the committed implementation, with no
full `parallel_gate` rerun inside the builder sandbox and no harness, conftest,
SDK fixture-path or runtime repair. The factory's unchanged declared gates run
outside that sandbox with network and remain the authority; a failure there is a
real failure. The operator reports `tests/test_119_the_server_starts_and_verify_proves_it.py`
passed with an empty TMPDIR on this host (`19 passed in 107 s`), downloading the
binary on demand. That operator-provided observation is not a full gate result
for this candidate. The retained focused result is `319 passed, 3 skipped`.

Complete unchanged deterministic gates, independent Kimi judgment, protected
speculative merge, factual attestation and later acceptance remain required and
pending. Owned fixtures receive no pilot or live-delivery credit. The implementation
is checkpointed; this artifact is the subsequent documentation change. No production
code changed in response to the operator answer.

In the preceding attempt the in-flight question ferry could not write its question:
the supplied attempt archive directory was absent (FileNotFoundError). That attempt
returned the operator-question marker; the answer above resolves that fork.


Preceding attempt's final return measurement (same frozen inputs; full local log in
`.cache/247/preflight-return.log`):

```text
output: PASS
has_diff: yes
patch_bytes: 50815
limit_bytes: 98304
```

Operator-answer handoff preflight, using the exact command above after the
evidence correction and before adding this measurement:

```text
output: PASS
has_diff: yes
patch_bytes: 51802
limit_bytes: 98304
```

Only evidence changed on this continuation, so the retained focused checks cover
the unchanged implementation. The exact preflight is repeated after this artifact
is committed and immediately before return.
