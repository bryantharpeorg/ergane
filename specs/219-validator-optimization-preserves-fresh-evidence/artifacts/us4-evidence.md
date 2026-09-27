# US4 evidence

Post-US3: `339c9dcd93b01a2edbf11b3f41072ec964584786`; two 244-case
runs passed without skips in 626.984/625.393s; timings/provenance in policy.
Focused: 63 passed/71.40s, then gh RED/GREEN; six guard removals detected.

Recorded candidate `fc4a799267971c086d3bd124b05d418387829d35`, factory bwrap:
7,975 passed, 57 expected skips, 1247.86s, pytest exit 0; verifier PASS.
Raw phase/JUnit/terminal/hash reconciliation: PASS.
Inventory: 8,032 = 7,766 routine + 217 extended + 49 live, disjoint/complete.
Phase seconds: routine 794.285, extended 450.124, live 0.070.
Expected skips: 49 live, six Docker-unavailable, two old-gh field-vocabulary.

Commands: `test_lanes.py inventory`; unfiltered `uv run pytest -q -p
scripts.ci_evidence.test_lanes --test-lanes-results OUT/results.json
--junitxml OUT/junit.xml`; `test_lanes.py verify` with all exact identities.
Proof (candidate/tree, policy, raw hashes):
`/home/admin/ergane-ops/0.7/219-us4-recorder-bwrap-fc4a7992/proof.json`
SHA-256 `463f4d268331f4ae9211eaf3862aa2f040bccd4c6486a06c70eee610de5aaa6a`.
Only this note changes afterward. Final candidate requires the unchanged
`uv run pytest -q` gate (1800s), judge and native checks.
