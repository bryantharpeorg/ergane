# 275-US4 evidence: one Antigravity attempt at a time, none on a used-up limit

Base: `785cf4925595e48f6434627a11b78a275a1bb9f2`. Every run below was made in this
worktree. No real `agy`, bus or keyring was involved (plan trap 14): the lease
runs under a temporary state home, the limits reader answers from recorded
envelopes, and the two lease activities are stubbed by name in the epic runs.

The factory's CLI was not run (D-081). The size below is a `git diff` estimate.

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

## The development command (T026)

US4's development command from the plan, on the final tree, with the nine
existing modules it names unedited (`git diff --quiet` on all nine against the
base, after the run):

```
$ uv run pytest -q tests/test_275_us4_one_antigravity_attempt_at_a_time.py tests/test_interpreter.py tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_252_us5_owner_busy_backoff.py tests/test_159_us2_codex_owner.py tests/test_180_us2_owner_bracket.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1365 passed, 1 warning in 121.24s (0:02:01)
```

1365 is the new module's 25 tests and 1340 from the nine unedited modules. The
one warning is a ledger-path deprecation raised by another test.

| Scenario | Tests that hold it |
| --- | --- |
| US4-S1 | `test_an_unheld_lease_is_written_with_a_new_id_the_node_and_an_expiry` |
| US4-S2 | `test_a_held_lease_answers_busy_and_writes_nothing` (a held lease, and the lock held by another process) |
| US4-S3 | `test_an_expired_lease_is_replaced_and_its_holder_journaled` |
| US4-S4 | `test_a_release_removes_only_the_lease_it_names` |
| US4-S5 | `test_a_used_up_gemini_bucket_takes_no_lease_and_reports_the_reset` (2 cases), `test_a_refused_limits_read_is_a_refusal_and_takes_no_lease` |
| US4-S6 | `test_a_busy_lease_is_waited_for_with_backoff_and_no_attempt_is_charged` (timers 1, 2, 4 s), `test_a_used_up_limit_is_waited_for_until_its_reset_and_no_attempt_is_charged` (3 cases: two hours; a later reset waited six hours; a reset time that does not parse, waited one hour), `test_a_kill_ends_either_wait_and_no_attempt_is_charged` (busy and limit), `test_a_refused_limits_read_takes_no_lease_and_charges_no_attempt` (alone, and beside a Codex node, which still runs) |
| US4-S7 | `test_the_lease_is_admitted_before_each_attempt_and_released_after_it_however_it_ends` (a failing attempt, then a passing one; the schedule is admit, key, release, admit, key, release), `test_two_antigravity_nodes_hold_the_hosts_lease_one_at_a_time` |
| US4-S8 | `test_an_epic_with_no_antigravity_persona_never_touches_the_lease` (Claude Code and Codex nodes; neither activity is scheduled, and the marker is absent from both the consultations the workflow made and the history it recorded) |
| US4-S9 | `test_a_codex_node_runs_while_an_antigravity_node_waits_for_the_lease` |

Two further tests hold properties the scenarios need: every payload field
defaults and the activities run the lease
(`test_the_activities_run_the_lease_and_every_payload_field_defaults`), and a
damaged `active-lease.json` is no lease and never fails every admission
(`test_a_damaged_lease_file_is_no_lease_and_never_wedges_admission`, 4 cases).

## The tests have teeth

Each row removes one behaviour and runs the new module against it. The tree is
restored after each.

| Behaviour removed | Result |
| --- | --- |
| The release activity is never called | 4 failed |
| A lease is taken on a used-up limit | 2 failed |
| A kill is ignored before admission | 1 failed |
| No wait before asking again | 6 failed |
| The limit is always waited for six hours | 2 failed |
| The expiry is read outside the lease file reader | 3 of 4 damaged-file cases failed |
| An Antigravity persona may take the epic's Codex owner | 1 failed |
| Both persona guards removed, so every persona takes the lease path | 2 failed |

With the marker forced off, the way an older history replays, an Antigravity node
ran its attempt with no lease activity scheduled.

## What the unedited suites prove

| Suite | What its passing shows |
| --- | --- |
| `tests/test_interpreter.py` | Every epic without an Antigravity persona runs the schedule it ran before |
| `tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py`, `tests/test_252_us5_owner_busy_backoff.py`, `tests/test_159_us2_codex_owner.py`, `tests/test_180_us2_owner_bracket.py` | Codex owner admission, its busy backoff, and the bracket's release and retention are unchanged |
| `tests/test_worker.py` | Every activity the workflow invokes is registered |
| `tests/test_temporal_payload_shape.py` | Every field of the lease's records has a default |
| `tests/test_workgraph_sweep.py` | The new module reads no exit status and adds no `Termination` member |
| `tests/test_final_sweep.py` | No enforcement word is spelled under `factory/`, and its imports are on the approved roster |

## The declared gate

`ergane.yaml` declares `uv run python -m scripts.ci_evidence.parallel_gate --repo
. --timeout 3600`. It was run unchanged, twice, on the same committed tree
`bc2f977`:

```
run 1: {"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant'"]}
       E       AssertionError: collector left a live child
run 2: {"status": "PASS", "errors": []}
```

Both runs bound to `checkout_sha bc2f977d1222996a929e931659365e35b4694930`.

The first run failed on one test in a file this story does not touch, a wall-clock
test that starts a real sleeping process. That run overlapped with the
development command, which was started at the same time on the same four CPUs.
The test passed alone afterwards (1 passed in 2.08s). The second run was made
alone, with nothing else of this attempt on the machine, and passed. That is one
failure and one pass of the same gate on the same revision; the cause of the first
is not shown here to be anything more specific than a timing race under load.

## Two departures from the plan's US4 design

**An Antigravity persona takes no Codex owner.** The plan has
`_acquire_codex_owner` run as today and its answer replaced by the lease's. An
Antigravity persona always runs on the subscription route, so under an epic that
carries an explicit Codex owner it would be granted that owner and the grant
would then be dropped with no release. Such a grant blocks every later Codex
attempt on the host. `_acquire_codex_owner` now returns before anything else for
an Antigravity persona. Claude Code and Codex personas do not reach that line.
`test_an_antigravity_node_never_takes_the_epics_codex_owner` fails without it,
and the four Codex owner suites pass with it (48 passed).

**A refusal ends the node, not the epic.** The plan has the workflow raise
`ApplicationError(refusal, type=GRAPH_INVALID, non_retryable=True)`. That is what
it does. The node's own error handler ends that node as KILLED with the refusal
as its reason, charges no attempt and holds no lease, and the other nodes of the
epic continue. This is recorded because an `agy` that is logged out ends every
Antigravity node of an epic that way, until someone logs in on the worker host.
