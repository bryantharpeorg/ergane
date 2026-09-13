# US6 evidence

## Focused integration and CLI controls

Command: `uv run pytest -q tests/test_attestation_attachments.py tests/test_attestation_ci_examples.py tests/test_attestation_policy.py tests/test_attestation_archive.py tests/test_attestation_cli.py tests/test_attestation_rollup.py tests/test_attestation_lifecycle.py tests/test_attestation_identity.py tests/test_attestation_usage.py`

Result: `57 passed, 2 warnings in 26.64s`.

The executable parser exercises covered `attestation attach`, policy-driven
strict export to a selected private path, offline verification, and explicit
spec rollup selection. The attachment tests proved all five selected
categories, distinct branch/merge-group relationships, refusal of mismatched
identity and conflicting bytes, idempotent repeated delivery, concurrent
survival, and unchanged prior packet bytes.

## Declared gate

Command: `uv run pytest -q`

Result: `6707 passed, 58 skipped, 16 warnings in 705.59s (0:11:45)`.

## Diff size

Command: `git diff 752cb595ec07120e4f61b2bcede4357e611dc61d..HEAD | wc -c`

Result: `49630` bytes, below the `65536`-byte ceiling. `git diff --shortstat`
reported `10 files changed, 872 insertions(+), 6 deletions(-)`.
