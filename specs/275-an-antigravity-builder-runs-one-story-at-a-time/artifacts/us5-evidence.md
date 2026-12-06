# 275-US5 evidence: readiness knows Antigravity is installed and logged in

Base: `e318bace00d8f36ccb8006fe91831ab8d76ba61d`. Every run below was made in
this worktree, with no real `agy`, bus or keyring (trap 14): recorded `agy usage`
envelopes and a stand-in executable written into `tmp_path`.

## The failing tests first (T018)

`tests/test_275_us5_readiness_knows_antigravity.py`, run against the base's
`factory/supervision/worker_readiness.py` with no `factory/supervision/antigravity.py`
present:

```
$ uv run pytest -q tests/test_275_us5_readiness_knows_antigravity.py
ImportError: cannot import name 'antigravity' from 'factory.supervision'
1 error in 0.09s
```

An import error stops collection, so it says nothing about the freeze and the
check. To see those fail for the reason the story exists, the module's import
of `antigravity` was replaced in a scratch copy by a stand-in that raises, and
the tests were run again on the same base:

```
28 failed in 0.23s
E   AssertionError: assert ['antigravity', 'uv'] == ['agy', 'uv', 'xdg-dbus-proxy']
E   AttributeError: no attribute 'read_agy_version' / 'read_antigravity_limits'
E   AssertionError: factory.supervision.antigravity is absent
```

The first line is US5-S3 on the base: an Antigravity node required an
executable named for the runner itself, and nothing asked whether `agy` was
logged in. The scratch copy was then discarded; the committed module holds the
real import.

## The development command (T021)

US5's development command from the plan, with the six existing modules it
names unedited (`git diff --quiet` on all six, after the run):

```
$ uv run pytest -q tests/test_275_us5_readiness_knows_antigravity.py tests/test_claude_subscription_builder_readiness.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_195_us4_builder_boundary.py tests/test_195_us8_executable_identity.py tests/test_201_us3_readiness_checks.py tests/test_final_sweep.py
959 passed in 12.48s
```

959 is the new module's 30 tests and 929 from the six unedited modules.

| Scenario | Tests that hold it |
| --- | --- |
| US5-S1 | `test_a_success_envelope_keeps_each_gemini_bucket_and_ignores_the_other_groups`, `test_the_reader_runs_agy_usage_as_json_and_parses_its_stdout` |
| US5-S2 | `test_a_bad_envelope_is_a_refusal_with_the_login_advice` (3 cases), `test_a_failed_or_silent_agy_is_a_refusal` (non-zero exit, no answer in time), `test_a_missing_agy_is_a_refusal`, `test_the_reader_waits_no_longer_than_thirty_seconds_by_default` |
| US5-S3 | `test_an_antigravity_node_requires_agy_and_the_bus_proxy` |
| US5-S4 | `test_a_graph_with_no_antigravity_node_freezes_what_it_did_before` (Claude Code, Codex and both together), and the comparison below |
| US5-S5 | `test_an_old_agy_fails_the_check_and_names_the_version` (4 versions), `test_a_new_enough_agy_that_is_logged_in_passes` (3 versions, 1.5.25 itself included), `test_a_refused_limits_read_fails_the_check_and_names_the_refusal`, `test_a_missing_version_fails_the_check`, `test_a_graph_without_the_runner_runs_no_antigravity_check`, `test_the_missing_bus_proxy_is_a_missing_required_tool` |

## Graphs without an Antigravity node freeze exactly what they did (US5-S4)

The plan's tests compare the frozen tools against values written in the test.
To compare against the base itself, one script froze the same five graphs twice:
once with the base's `factory/supervision/worker_readiness.py` in place, once
with this story's. Each dict was compared whole, not only `required_tools`.

```
(no nodes)                      identical   old=['uv']                                     new=['uv']
claude-code                     identical   old=['claude-code', 'uv']                      new=['claude-code', 'uv']
codex                           identical   old=['codex', 'uv']                            new=['codex', 'uv']
claude-code-codex-opencode      identical   old=['claude-code', 'codex', 'opencode', 'uv']  new=['claude-code', 'codex', 'opencode', 'uv']
antigravity-codex               DIFFERS     old=['antigravity', 'codex', 'uv']              new=['agy', 'codex', 'uv', 'xdg-dbus-proxy']
```

The last row is US5-S3. The four rows above it are US5-S4.

## What each preserved suite proves (FR-018)

| Suite | What its passing shows |
| --- | --- |
| `tests/test_claude_subscription_builder_readiness.py` | The Claude Code and Codex owner check is unchanged. |
| `tests/test_a_rung_on_another_runner_passes_builder_readiness.py` | A rung on another runner still passes readiness, and both dispatch paths still freeze. |
| `tests/test_195_us4_builder_boundary.py` | Frozen builder requirements and the builder boundary are unchanged for existing runners. |
| `tests/test_195_us8_executable_identity.py` | Executable identities are observed as before. |
| `tests/test_201_us3_readiness_checks.py` | The runner role table is unchanged. |
| `tests/test_final_sweep.py` | No enforcement word is spelled under `factory/`. |

Also run, because they read the readiness module or walk every `factory/`
module, though the plan does not name them: 783 passed across
`tests/test_195_us7_activity_execution.py`, `test_195_us5_scorer_boundary.py`,
`test_195_us9_deployment_identity.py`, `test_201_us2_receipt.py`,
`test_201_us2_receipt_fixtures.py`, `test_201_us2_receipt_storage.py`,
`test_201_us2_receipt_provenance.py`, `test_201_us4_receipt_readback.py`,
`test_252_us2_ordinary_dispatch_takes_worker_owner.py`,
`test_252_us4_worker_owner_handback.py`, `test_builder_launch_allowance.py`,
`test_builder_reasoning_effort.py`, `test_238_complete_review_input.py`,
`test_forge_manifest.py`, `test_forge_seam.py`, `test_ergane_cli.py`,
`test_landing_dials_reach_the_epic.py`, `test_scheduled_epics_carry_the_dials.py`,
`test_supervision_units.py` and `test_temporal_payload_shape.py`.

`tests/test_251_balanced_shards.py` and `tests/test_workgraph_sweep.py` passed
too (150 passed). That matters because US1's evidence records a new test module
dropping the hosted timing coverage below its floor. It did not recur with this
module in the tree.

## A refusal that quotes `agy` loses its advice

US5-S2 asks for a refusal that names what was seen **and** tells the operator
to log in. The first version of the reader quoted up to 120 characters of `agy`'s
output in the refusal. A readiness receipt replaces a reason that looks
credential-bearing (`token`, `credential`, `api key`, `password`,
`authorization`, `bearer`) with `[REDACTED CREDENTIAL EVIDENCE]`. `agy` holds a
login, so an expired-login message plausibly contains one of those words. The
refusal would then have reached the operator with no advice at all, in the one
case the story exists for.

The reader now names the kind of wrong answer, and never repeats `agy`'s own
text: `reported status 'ERROR'`, `printed no JSON`, `printed no JSON object`,
`printed no command.data.groups`, `exited <code>`, `gave no answer within <n>
seconds`, `could not start <executable>`.

`test_a_refusal_keeps_the_advice_through_the_receipt` drives the real path: the
stand-in `agy` prints the text, `read_antigravity_limits` refuses, the builder
check records it, and the receipt's own `_normalize_check` has the last word.
Against the final code:

```
$ uv run pytest -q tests/test_275_us5_readiness_knows_antigravity.py -k keeps_the_advice
3 passed, 27 deselected in 0.10s
```

Control. With the quoting put back in a scratch copy of the reader, the same
command gives `2 failed, 1 passed`:

```
E   AssertionError: credential-bearing reason is unavailable
E   assert 'run `agy` once interactively on the worker host to log in' in 'credential-bearing reason is unavailable'
```

The third case passes either way: its output is a valid `ERROR` envelope, which
is reported by status and was never quoted. The scratch copy was discarded.

## The declared gate

The unchanged gate, `uv run python -m scripts.ci_evidence.parallel_gate --repo
. --timeout 3600`, run on the final tree `ad51b1a`, with no edit during any
run. **It has not passed: three runs, and the failing tests differ between
them.** Each record holds 9786 passed and 56 skipped.

| Run (UTC) | Load average when it ended | Failed calls |
| --- | --- | --- |
| first | not noted | 1: `test_256_us2_…::test_failed_read_during_unconfirmed_enqueue_never_sends_a_blind_retry` (`KILLED == MERGED`) |
| 21:25 to 21:38 | 21 | 3: that test again, and `test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop` (`FileNotFoundError: …/listing-eof`) and `::test_matching_tag_rehearsal_denies_external_children_and_does_not_publish` |
| 21:42 to 22:02 | 3.7 | 3: `test_256_us1_…::test_retry_restarts_the_bound_without_resending_work` (a second page), and `test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials` and `::test_matching_tag_rehearsal_denies_external_children_and_does_not_publish` (both `assert 141 == 0`) |

```
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'call-failed:tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work', 'call-failed:tests/test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials', 'call-failed:tests/test_release_path.py::test_matching_tag_rehearsal_denies_external_children_and_does_not_publish']"]}
```

That line is the third run. The three modules of the table's last two rows, run alone on the final tree
after the third run:

```
$ uv run pytest -q tests/test_release_path.py tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
50 passed in 15.05s
```

What is known, and what is not:

- The three modules do not import `factory.supervision.worker_readiness`
  or `factory.supervision.antigravity`, and none is in this story's write
  list. No test was edited to make it pass.
- These tests fail in the gate and pass alone, and which ones fail changes
  from one run to the next. That is consistent with a shared host under
  load, not with a change to the code they run.
- The gate was run once on an export of the base `e318bac` (`git archive`
  into a new repository). **That is not a base measurement.** The export
  has no history, so 348 tests fail there (65 calls and 283 setups), and the
  most common error is `the advertised default branch refs/heads/master does
  not contain baseline …`. One fact from it does hold: the two
  `test_release_path` tests of the third run failed in it as well, with the
  same `141`.
- Whether the `test_256` failures also happen on the base under the same
  load is not known.

## Design choices the plan left open

- **Check status.** A version below 1.5.25 is `mismatch`; a refused limits read,
  and a `agy --version` that prints no version, are `unavailable`. Both stop
  the attempt the same way: `builder_readiness_refusal` blocks on either.
- **An old version is reported alone.** When the version is too old the reason
  names that version even if the limits read also refused; the binary is
  replaced first.
- **An unreadable fraction is used up.** A Gemini bucket whose
  `remaining_fraction` is missing or not a number reads as `0.0`, so
  `used_up_bucket` returns it. An unreadable bucket can never admit an attempt.
- **No Gemini bucket is not a refusal.** A `SUCCESS` envelope whose groups hold
  no Gemini bucket returns empty buckets and no refusal. A `SUCCESS` envelope
  with no `command.data.groups` at all is a refusal.
