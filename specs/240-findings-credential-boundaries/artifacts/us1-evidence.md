# US1 builder evidence (2026-10-12)

Scope: findings credential boundaries only. Branch:
`factory/240-findings-boundary-fix-03/us1`.
Frozen assignment base: `3f3ec3e3b4360220841af8db272e47bfdd802c20`.
The resumed worktree already contained test-first checkpoint
`c739b1e16b6075ecf0b1ce480ae4356f9fb915db` and implementation checkpoint
`1c1b9fb014ef24b011be27480cf024e5f15cce9b`; original terminal logs
were unavailable, so baseline failures were reproduced without changing files.

Source anchors resolved by symbol: live `_contains_secret`,
`findings_report_command`; retained `_contains_secret`, `_report_command`;
store `report` commits each finding/event transition. The correction preserves
the ASCII body/length grammar, uses a Unicode word-prefix guard, and validates
every parsed batch entry before any report write at both report boundaries.
The registered root CLI and executable module are exercised against owned
`tmp_path` stores; expectation literals are independent of production helpers.
Coverage includes summary/notes/refs, ordinary/short text, punctuation and Unicode,
legacy sanitization, all-valid recurrence/regression, and refused first/last
entries with exact before/after rows/events/occurrences. Historical redaction
preserves benign text, typed metadata and distinct/idempotent observation IDs.
No real credentials were read or used by these probes; tokens are synthetic.

Full logs and raw gate records remain in ignored `.cache/`, outside the patch.

## Baseline reproduction and focused checks

Baseline replay (handlers loaded from the pinned base in an isolated process;
the checked-out production files were never reverted):

```bash
uv run python - <<'PY'
import subprocess
import pytest
from factory.cli import doctor as live
from factory.doctor import cli as legacy
base = '3f3ec3e3b4360220841af8db272e47bfdd802c20'
for module in (legacy, live):
    path = module.__name__.replace('.', '/') + '.py'
    source = subprocess.check_output(['git', 'show', f'{base}:{path}'])
    exec(compile(source, path, 'exec'), vars(module))
raise SystemExit(pytest.main(['-q', 'tests/test_240_maintenance_boundary.py', '-k',
    'report_boundary or sanitization_has_independent_expected_text or refused_batch']))
PY
```

Exit 1; raw summary from `.cache/us1-frozen-base-red.log`:

```text
================= 40 failed, 100 passed, 5 deselected in 1.35s =================
```

Failures include benign task-name acceptance/redaction and six last-entry
credential-refusal cases that leave earlier writes behind. Deselection is confined
to this baseline diagnostic replay; it does not alter focused or full handoff gates.

```bash
uv run pytest -q tests/test_240_maintenance_boundary.py
```

Exit 0; `.cache/us1-focused.log`:

```text
============================= 145 passed in 2.36s ==============================
```

```bash
uv run pytest -q tests/test_ergane_findings.py tests/test_doctor_models.py tests/test_doctor_store.py tests/test_doctor_probes.py tests/test_doctor_readonly.py tests/test_doctor_scaffold.py tests/test_158_us4_historical_findings.py tests/test_runtime_root_findings.py tests/test_122_findings_store_isolation.py
```

Exit 0; `.cache/us1-affected.log`:

```text
======================== 112 passed, 1 warning in 3.11s ========================
```

The warning is the existing `.factory` deprecation from the stale-worktree probe.

## Exact preflight before the unchanged declared gate

The worktree-local entry point was placed on PATH; the required command and
all pinned arguments were unchanged:

```bash
PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 3f3ec3e3b4360220841af8db272e47bfdd802c20 --write-scope worktree --diff-size-limit 98304
```

Exit 0; `.cache/us1-preflight-before-gates.log`:

```text
output: PASS
has_diff: yes
patch_bytes: 14508
limit_bytes: 98304
```

## Unchanged full declared gate

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Exit 0; timed invocation: **1781.257 seconds**. Raw stdout:

```text
parallel gate records: .cache/parallel-55ad417234be4edaa5f4d7a4e34e77c8
{"status": "PASS", "errors": []}
```

Raw per-worker pytest summaries from their owned `record/artifacts/child-output.txt`:

```text
1225 passed, 3 warnings in 1504.87s (0:25:04)
3122 passed, 20 skipped, 10 warnings in 1519.98s (0:25:19)
4175 passed, 26 skipped, 36 warnings in 1635.21s (0:27:15)
274 passed, 12 skipped in 105.21s (0:01:45)
```

The audited union contains all **8854** collected tests: **8796 passed,
58 skipped** under the unchanged skip contracts; no deselection or gate relaxation.
All four outer executors exited 0; the exclusive executor ran after the others.
The audit records `cancelled: false`, `maximum_workers: 4`,
`cpu_budget: [0, 1, 2, 3]`, `errors: []`.

Exact implementation checkpoint tested: `1c1b9fb014ef24b011be27480cf024e5f15cce9b`.
The evidence-only follow-up records that run; outer verification will test the
handoff revision again. Retained identities:

- Run: `cabe0a49be834ea79aafffa6dfa87b5c`.
- Source SHA-256: `336d3654df78afd14893474b9495b9a524a8b7f5b29335238e996438ba7a2122`.
- Lock SHA-256: `399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44`.
- Inventory SHA-256: `4a32deef7d4b0c56ce802eb0a3aa290e680094d29c89997a84c17c852995c32a`.

Full invocation and audit logs:
`.cache/us1-declared-gate.log`, `.cache/us1-declared-gate-result.json`,
and `.cache/parallel-55ad417234be4edaa5f4d7a4e34e77c8/`.

## Usage and later acceptance

Agent tokens/cost are unavailable to this local evidence and remain **unknown**.
The audited local gate records `cost_usd: null`; elapsed time is observed,
not a cost estimate. Original attempt timings/costs remain unavailable here;
no successful or failed attempt is erased or assigned fabricated usage.

Independent `declared_pipeline`, Kimi, protected speculative-merge checks,
landing and factual attestation remain **required and pending**. This node
performed no direct live action. Owned fixtures provide **no pilot credit**,
comparison result, provider qualification or later acceptance.

## Post-gate output and hygiene

The same pinned output command was run after writing this evidence.
Exit 0; `.cache/us1-preflight-after-evidence.log`:

```text
output: PASS
has_diff: yes
patch_bytes: 21115
limit_bytes: 98304
```

The exact check is repeated immediately before return, with its final stdout
retained in `.cache/us1-preflight-final.log`.
