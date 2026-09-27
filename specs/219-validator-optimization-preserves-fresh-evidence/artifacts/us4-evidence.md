# US4 evidence

Post-US3 `339c9dcd93b0`: two 244-case runs passed without skips in
626.984/625.393s; family provenance/timings are in policy.
Focused: 63 passed/71.40s; gh RED/GREEN; six guard removals detected.

Historical recorder `fc4a7992`, factory bwrap: 7,975 passed, 57 expected
skips, 1247.86s, exit 0; verifier and raw reconciliation PASS.
8,032 nodes = 7,766 routine + 217 extended + 49 live, disjoint/complete.
Skips: 49 live, six Docker-unavailable, two old-gh field-vocabulary.
Proof: `/home/admin/ergane-ops/0.7/219-us4-recorder-bwrap-fc4a7992/proof.json`
SHA-256 `463f4d268331f4ae9211eaf3862aa2f040bccd4c6486a06c70eee610de5aaa6a`.

Workflow repair: allowed job-env context; actionlint 1.7.12 RED/GREEN;
13 workflow/release checks pass. Final-candidate recorder evidence:
`/home/admin/ergane-ops/0.7/219-us4-workflow-repair-recorder/proof.json`.
Commands: `test_lanes.py inventory`; unfiltered pytest with lane recorder
and JUnit; `test_lanes.py verify`. Unchanged `uv run pytest -q` gate
(1800s), exact-candidate judge and native checks remain required.
