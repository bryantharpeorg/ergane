# US1 recovery — development only

Base `c26e98fb9340945a6326f8cb003fc5f75ccab744`; planning694 accepted; original7f return preserved.
Gate-allowlist environment, accepted Python and candidate PYTHONPATH:

```text
python -m pytest -q --tb=short tests/test_220_partition_inventory.py tests/test_184_declared_release_headroom.py tests/test_185_required_ci_headroom.py tests/test_gates.py
112 passed, 1 warning in 30.74s; exit 0
```

2026-09-27 10:40 UTC source-stable proof (command, hashes, raw-log attribution):
`/home/admin/ergane-ops/0.7/220-us1-review/accepted-694.json`,
SHA256 `68bdc0f82fca78280dbd8d60a58ac5367b16154c6469b047c8f97a117bf0fe9d`.

All failures/controls retained externally. Full gate, judge and implementation
landing remain; no hosted qualification, actual corpus split or activation.
