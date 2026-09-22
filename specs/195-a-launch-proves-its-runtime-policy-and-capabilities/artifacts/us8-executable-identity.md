# US8 executable identity evidence

## Source and commands

- Source revision: `08a3e1b7105212ec69858dec6e8646a9fd1e6758`.
- Command: `uv run pytest tests/test_195_us8_executable_identity.py -q`.
- Focused result: `8 passed in 0.22s`.
- Command:
  `env -i HOME=/tmp/us8-empty-home PATH=/usr/bin:/bin
  "$PWD/.venv/bin/python" -m pytest
  tests/test_195_us8_executable_identity.py -q`.
- Isolated-HOME result: `8 passed in 0.22s`.
- Command:
  `fresh_home=$(mktemp -d /tmp/us8-fresh-home-XXXXXX) &&
  env HOME="$fresh_home" PATH="$PATH" uv run pytest
  tests/test_195_us8_executable_identity.py -q`.
- Fresh-HOME focused result: `8 passed in 0.21s`.
- Command: `uv run pytest tests/test_195_us8_executable_identity.py
  tests/test_195_us4_builder_boundary.py
  tests/test_195_us7_activity_execution.py -q`.
- Combined US4/US7/US8 result: `25 passed in 0.76s`.
- Command: `uv run pytest -q`.
- Full gate result: `7416 passed, 58 skipped, 21 warnings in 844.73s
  (0:14:04)`. The logged Temporal client retries after the suite are teardown
  noise from test-owned servers; no deterministic test failed.
- Command:
  `fresh_home=$(mktemp -d /tmp/us8-fresh-home-XXXXXX) &&
  env HOME="$fresh_home" PATH="$PATH" uv run pytest -q`.
- Fresh-HOME full gate result: `7416 passed, 58 skipped, 21 warnings in
  841.41s (0:14:01)`. Before this result, the same fresh-HOME reproduction
  exposed two pre-existing gate failures outside US8: one target-repo fixture
  consulted ambient git identity, and one roadmap test asserted immediately
  after a fixed 1-second activity race. The fixture now uses the shared
  isolated git environment, and the amended-spec test polls its workflow status
  for the completed drift observation; both focused files then pass together.

## Observation and projection

The shared filesystem observer now probes each required tool once per
delivery. A successful observation is projected by the named strict serializer
into exactly `name`, `resolved_path`, `size`, and `mtime_ns`. The projection
requires a concrete `Path`, matching tool name, and primitive integer size and
mtime; it emits a string containing only those four JSON-safe fields.

The fixture creates a real temporary `tool-under-test` executable and a real
controlled `codex` executable in the same temporary directory. The observed
consumer calls the shared local identity once per tool; the same test also runs
with `PATH` reduced to `/usr/bin:/bin` and a fresh empty `HOME`. It proves
exactly one probe for each tool and validates all four projected values against
the temporary file's actual resolved path, size, and nanosecond modification
time.

## Activity boundary

The satisfied regression exercises the actual `run_agent_attempt` with
non-null requirements, the concrete SDK 1.31 activity identity, and a fake
adapter. It records one valid receipt whose checks are satisfied and whose
execution run id is `run-123`; the adapter is reached exactly once. The
regression refuses a usage-client call, proving it makes no provider/model
call.

## Negative controls

- An unsupported identity tuple refuses with `unsupported executable identity`
  before generic JSON encoding.
- A tool that is absent produces the existing missing-tool mismatch after one
  probe and is not represented as a mixed observation.
- A replacement observed in a later delivery yields a fresh projected size.
- A tool removed after the sole observation remains represented by that
  observation, proving the observer does not combine filesystem states.
- A control restoring raw `json.dumps` on the concrete identity fails the
  actual activity boundary with `Path is not JSON serializable` before the
  adapter runs, leaves the adapter count at zero, and records no receipt.

## Candidate size

`git diff 08a3e1b --no-ext-diff | wc -c` reported `19650` bytes, including the
implementation, tests, gate repairs, and this artifact. It is below the
65,536-byte refusal bound.
