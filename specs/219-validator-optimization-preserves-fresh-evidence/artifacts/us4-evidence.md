# US4 evidence

Post-US3 measurements at `339c9dcd93b01a2edbf11b3f41072ec964584786`:
244 cases passed twice, zero skips, 626.984/625.393s. The committed policy
contains the six family timings, ownership, routes and analysis digest.

Focused: 63 lane/release controls passed in 71.40s; the added gh control passed
in 9.86s after RED. Six private guard removals were detected.

Full recorder command: `uv run pytest -q -p scripts.ci_evidence.test_lanes
--test-lanes-results OUT/results.json --junitxml OUT/junit.xml`, followed by
`test_lanes.py verify` with inventory, summary, real status and exact identities.
Run `7168ce57` through the existing factory bwrap boundary: 7,974 passed,
57 skipped, 1247.51s. Verification correctly held one undeclared existing `gh`
version skip; its exact poller node now has a policy entry and a regression
control excluding new sibling tests. Full qualification of that repair is pending.
An earlier host run was aborted for ambient tool discovery; bwrap controls pass.

Raw evidence: `/home/admin/ergane-ops/0.7/219-us4-recorder-bwrap-7168ce57/`.
The unchanged declared gate remains `uv run pytest -q`, timeout 1800s.
