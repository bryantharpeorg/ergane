# 275-US4 evidence: one Antigravity attempt at a time, none on a used-up limit

## Resumed attempt: expired-holder ordering, test first

The stored holder must be journaled before reading limits, including when the
read refuses or reports a used-up bucket. The previous implementation journaled
only after granting a replacement. New regression tests, before that repair:

```text
$ uv run pytest -q tests/test_275_us4_one_antigravity_attempt_at_a_time.py -k 'expired_holder or locked_transaction or simultaneous_admissions'
tests/test_275_us4_one_antigravity_attempt_at_a_time.py:230: AssertionError
E       AssertionError: assert [] == [{'lease_id':...+00:00', ...}]
FAILED tests/test_275_us4_one_antigravity_attempt_at_a_time.py::test_expired_holder_is_journaled_before_limits_are_read[False]
FAILED tests/test_275_us4_one_antigravity_attempt_at_a_time.py::test_expired_holder_is_journaled_before_limits_are_read[True]
================== 2 failed, 2 passed, 25 deselected in 0.16s ==================
```

Base: `785cf4925595e48f6434627a11b78a275a1bb9f2`. Every run below was made in this
worktree. Current tests use no real `agy`, bus or keyring (plan trap 14): the lease
runs under a temporary state home, the limits reader answers from recorded
envelopes, and the two lease activities are stubbed by name in the epic runs.

The factory's CLI was not run (D-081); native output measurement belongs to the
factory. The final raw `git diff` estimate is about 64 KiB, below the declared
96 KiB refusal. Source citations were resolved by symbol.

## The failing tests first (T022)

`tests/test_275_us4_one_antigravity_attempt_at_a_time.py` against the base,
before `factory/workgraph/antigravity_lease.py` existed:

```
$ uv run pytest -q tests/test_275_us4_one_antigravity_attempt_at_a_time.py
tests/test_275_us4_one_antigravity_attempt_at_a_time.py:29: in <module>
    from factory.workgraph import antigravity_lease as lease_module
E   ImportError: cannot import name 'antigravity_lease' from 'factory.workgraph'
1 error in 0.09s
```

An import error stops collection, so it says nothing about the workflow. With the
lease module present and the workflow unedited, the new module was run again. The
lease tests passed; the epic tests did not, each for want of a lease the workflow
never asked for. Their failure lines, from separate runs at that point, were:

```
E       IndexError: list index out of range
E       AssertionError: timed out after 10.0s waiting for the first admission
E       AssertionError: assert <NodeState.KILLED: 'KILLED'> == <NodeState.PASSED: 'PASSED'>
E       temporalio.exceptions.ApplicationError: GRAPH_INVALID: agy usage could not start agy
```

No summary line is quoted for that run because the run was not kept whole.

Two things in that red run are worth keeping. The `GRAPH_INVALID` line came
from an early harness that let the real limits reader run, and it started `agy`
on this host (it is not installed). No login was reached, but that is trap 14
broken by a test, so the recorded reader is now an autouse fixture for the whole
module and no test there can start `agy`.

## What the preservation suites cover

| Suite | What its passing shows |
| --- | --- |
| `tests/test_interpreter.py` | Every epic without an Antigravity persona runs the schedule it ran before |
| `tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py`, `tests/test_252_us5_owner_busy_backoff.py`, `tests/test_159_us2_codex_owner.py`, `tests/test_180_us2_owner_bracket.py` | Codex owner admission, its busy backoff, and the bracket's release and retention are unchanged |
| `tests/test_worker.py` | Every activity the workflow invokes is registered |
| `tests/test_temporal_payload_shape.py` | Every field of the lease's records has a default |
| `tests/test_workgraph_sweep.py` | The new module reads no exit status and adds no `Termination` member |
| `tests/test_final_sweep.py` | No enforcement word is spelled under `factory/`, and its imports are on the approved roster |

## Historical gate failures

Earlier local attempts recorded one declared-gate PASS and three failures. The
last local failure and both independent prior-attempt verdicts failed tests in
`tests/test_release_path.py`. The inherited diagnosis identified a SIGPIPE race
in the unedited release dry-run helper's `unzip -p ... METADATA | grep -m1
'^Name:'` under `pipefail`. Historical output:

```text
E       assert 141 == 0
2 failed, 3465 passed, 28 skipped in 963.26s (0:16:03)
```

The inherited standalone control passed all tests that had failed in those runs:

```text
$ uv run pytest -q tests/test_release_path.py tests/test_234_partition_result_capacity.py tests/test_220_partition_inventory.py
77 passed in 251.02s (0:04:11)
```

Those historical observations do not substitute for the current declared gate.
The release tests, manifest and gate runner remain unedited in this story.

## Integration details

**An Antigravity persona takes no Codex owner.** The plan has
`_acquire_codex_owner` run as today and its answer replaced by the lease's. An
Antigravity persona always runs on the subscription route, so under an epic that
carries an explicit Codex owner it would be granted that owner and the grant
would then be dropped with no release. Such a grant blocks every later Codex
attempt on the host. `_acquire_codex_owner` now returns before anything else for
an Antigravity persona. Claude Code and Codex personas do not reach that line.
`test_an_antigravity_node_never_takes_the_epics_codex_owner` fails without it,
and the four Codex owner suites pass with it (48 passed).

**A refusal uses the existing node error handler.** The plan has the workflow raise
`ApplicationError(refusal, type=GRAPH_INVALID, non_retryable=True)`. That is what
it does. The node's own error handler ends that node as KILLED with the refusal
as its reason, charges no attempt and holds no lease, and the other nodes of the
epic continue. This is recorded because an `agy` that is logged out ends every
Antigravity node of an epic that way, until someone logs in on the worker host.

## Resumed attempt coverage and verification

The repaired lease journals an expired holder before reading limits, including a
refusal or a used-up bucket. The new tests also check a held transaction without
an active lease or limits read, and eight concurrent admissions granting one lease.

Workflow coverage now includes release after TIMEOUT, AGENT_ERROR, an in-flight
kill, and standards, prompt and key failures after admission in both ordinary and
recovery attempts. A successful recovery admits before its second key and releases
afterward. Busy backoff reaches and stays at 60 seconds. The mixed graph contains
two Antigravity nodes and a Codex node; each direction of independence is tested:
Codex runs beside an Antigravity lease wait, and Antigravity runs beside a busy
Codex owner. A simulated old Antigravity history with the patch off schedules no
lease activity. Existing suites remain unedited against the frozen base.

```text
$ uv run pytest -q tests/test_275_us4_one_antigravity_attempt_at_a_time.py tests/test_interpreter.py tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_252_us5_owner_busy_backoff.py tests/test_159_us2_codex_owner.py tests/test_180_us2_owner_bracket.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
================= 1381 passed, 1 warning in 124.65s (0:02:04) ==================
```

This is 41 US4 cases and 1340 cases in the nine unedited preservation modules.
The warning is an existing ledger-path deprecation. `git diff --quiet` against
the frozen base confirms those modules, `tests/test_release_path.py`, the gate
runner and `ergane.yaml` are all unedited.

The declared gate is run unchanged, with no other test command running alongside:

First run, at `ec46a59`, with the tool shell's inherited `TERM=dumb`:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-fd56d01a0bc34f6eb8b5bdcc091e1d55
{"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only']"]}
E       AssertionError: assert {'PATH': '/st...TERM': 'dumb'} == {'PATH': '/st...'en_US.UTF-8'}
E         Left contains 1 more item:
E         {'TERM': 'dumb'}
tests/test_config.py:638: AssertionError
1 failed, 3411 passed, 6 skipped, 3 warnings in 1002.58s (0:16:42)
```

The fixture sets PATH and LANG but leaves TERM ambient, although TERM is an
intentional passthrough variable. This is outside the US4 write slice; neither
`tests/test_config.py` nor the adapter is changed. Bounded controls confirmed the
failure depends on this terminal metadata alone:

```text
$ uv run pytest -q tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
============================== 1 failed in 0.11s ===============================
$ env -u TERM uv run pytest -q tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
============================== 1 passed in 0.08s ===============================
```

The second full gate clears TERM in its invoking shell, then runs the unchanged
manifest command, with no test selection or source changes:

At `d40ca38`, with TERM cleared before invoking the manifest's exact command:

```text
$ unset TERM
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-4e1a7b0c18fe4572ad71cfea9cbfdbae
{"status": "PASS", "errors": []}
```

The gate's fresh plan assigned all 9910 collected tests. Its final audit passed,
including the previously failing configuration test and the release-path tests.
Only this evidence artifact was edited after the successful run; implementation
and tests are the exact versions it verified. No existing suite, gate, manifest,
or acceptance criterion was edited. The independent pipeline, judge and protected
landing remain the factory's responsibility.
