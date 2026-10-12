# US1 builder evidence (2026-10-12)

Current assignment: `factory/240-findings-boundary-fix-06/us1`, resumed at
`ebac5b59879f6a1110329f8b532306d7123f050e`. The inherited test-first and
implementation checkpoints below already implement the slice; this attempt
preserved them and reran verification. Fresh results appear in the final section.
The prior attempt's raw logs were not supplied to this worktree. Its recorded
failures, timings and identities below remain historical evidence, not a current
verification result or an independent verdict.

## Retained prior attempt 03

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

The prior attempt named ignored `.cache/` paths for its full logs and raw gate
records, outside the patch; only its committed excerpts are available here.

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

The prior attempt also named `.cache/us1-preflight-final.log` for its required
immediate pre-return repeat; that raw log is unavailable in this assignment.

## Fresh attempt 06 verification

All commands above were rerun on the inherited candidate without changing its
production code or tests. Baseline replay again loaded the pinned-base handlers
only in an isolated process; no checked-out source was reverted. Raw summaries:

```text
# .cache/us1-06-frozen-base-red.log — exit 1 (expected counterexample)
================= 40 failed, 100 passed, 5 deselected in 1.39s =================
# .cache/us1-06-focused.log — exit 0
============================= 145 passed in 2.34s ==============================
# .cache/us1-06-affected.log — exit 0
======================== 112 passed, 1 warning in 3.08s ========================
```

The replay's 40 failures retain both defects: accidental task-name matching
and partial writes when a credential-bearing entry is last. The diagnostic
replay's five deselections never apply to focused tests or the declared gate.
The affected controls include historical analysis-only/application authority,
parser refusals, typed carriers, store lifecycle, redaction and root isolation.
Usage without supported current-attempt evidence stays unknown.

Before the complete declared gate, the unchanged exact command was run:

```bash
PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 3f3ec3e3b4360220841af8db272e47bfdd802c20 --write-scope worktree --diff-size-limit 98304
```

Exit 0; `.cache/us1-06-preflight-before-gates.log`:

```text
output: PASS
has_diff: yes
patch_bytes: 21483
limit_bytes: 98304
```

Complete unchanged declared gate:

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Exit 0; observed elapsed **1784.530 seconds**. Raw stdout from
`.cache/us1-06-declared-gate.log`:

```text
parallel gate records: .cache/parallel-91baced820da45e79d3eb7b9802dc355
{"status": "PASS", "errors": []}
```

Raw per-worker pytest summaries:

```text
1225 passed, 3 warnings in 1504.53s (0:25:04)
3122 passed, 20 skipped, 10 warnings in 1516.03s (0:25:16)
4175 passed, 26 skipped, 36 warnings in 1638.66s (0:27:18)
274 passed, 12 skipped in 104.87s (0:01:44)
```

The fresh aggregate audits all **8854** collected tests: **8796 passed,
58 skipped**, with unchanged skip contracts and no deselection. All four
executors exited 0. Ownership records say `reason: completed`, `remaining: []`,
`test_tmpdir_removed: true`; the exclusive executor followed the other three.
The audit says `cancelled: false`, `maximum_workers: 4`,
`cpu_budget: [0, 1, 2, 3]`, `errors: []`, `cost_usd: null`.

After its pytest summary, worker 2 emitted five Temporal connection-refused
retry diagnostics (two WARN, three ERROR) for local ephemeral ports. These
diagnostics coexist with the passing test/process records; they were not
removed or treated as missing test coverage. One raw line is retained here;
all five remain in `worker-2/record/artifacts/child-output.txt`:

```text
2026-10-12T15:36:38.725939Z ERROR temporalio_client::retry: gRPC call poll_workflow_task_queue retried 48 times error=Status { code: Unavailable, message: "tcp connect error", source: Some(tonic::transport::Error(Transport, ConnectError(ConnectError("tcp connect error", 127.0.0.1:35121, Os { code: 111, kind: ConnectionRefused, message: "Connection refused" })))) }
```

Fresh identities:

- Tested checkpoint: `ebac5b59879f6a1110329f8b532306d7123f050e`.
- Run: `30838c5ab2d4419d9cbf53eb3042c579`.
- Source SHA-256: `754108f92ae5d2ac66f2a55a53da4db7ec8c59d5a37420430856272c9f88c0d6`.
- Lock SHA-256: `399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44`.
- Inventory SHA-256: `4a32deef7d4b0c56ce802eb0a3aa290e680094d29c89997a84c17c852995c32a`.

Fresh raw logs, timed invocation and audited process records remain in ignored
`.cache/us1-06-*.log`, `.cache/us1-06-declared-gate-result.json`, and
`.cache/parallel-91baced820da45e79d3eb7b9802dc355/`, outside the judged patch.
This evidence-only follow-up records the tested candidate; outer verification
will rerun the required checks on the returned revision.

Agent tokens/cost and unprovided intervening attempt results remain **unknown**;
elapsed time is observed and does not supply a cost estimate. Independent
`declared_pipeline`, Kimi, protected speculative-merge verification, landing
and factual attestation remain **required and pending**. No direct live action,
provider probe, comparison/admission activation or pilot credit is claimed.
After writing this record, the same pinned output/hygiene command exited 0.
Raw stdout from `.cache/us1-06-preflight-after-evidence.log`, measured before
this excerpt was added:

```text
output: PASS
has_diff: yes
patch_bytes: 26789
limit_bytes: 98304
```

The command is repeated immediately before return; final stdout is retained in
`.cache/us1-06-preflight-final.log`. This check does not replace later acceptance.
