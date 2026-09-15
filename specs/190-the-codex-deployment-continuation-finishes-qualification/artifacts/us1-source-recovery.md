# US1 source recovery

Included from PR 593: `7a9b774`, `c489421`, `4c84b7b`, `7cd00ef`,
`b13ac37`, and `fe17d0c`. Reapplied as the exact production/test delta
`04d104d..a6a5c54` after semantic reconciliation with US2.

Excluded from replay: salvage metadata `01e3e23018267b6e8e3801342d3a763ba5c6a6db`,
US2 merge `dd0250077523fdb5d753278dc4c78256d4c95705` (US2 is landed in
this tree), and empty salvage
`a6a5c547010861df4ffa1ba7d481976e06931f78`. Story numbers and execution
records are unchanged.

## Red/green control

Red, `TEMPORAL_ADDRESS=127.0.0.1:1`: focused lifecycle test failed at
`factory/cli/nouns/__init__.py::_open_client` with
`ConnectionRefused`; 1 failed.

Green, same closed address: lifecycle test injects `open_epics=()`
and records no `_open_client` attempt; 1 passed. Production's open-state
refusal remains covered by the existing supervision lifecycle tests.

Focused matrix, same closed address: 42 passed across deployment,
credential, staging, owner denial, and uninstall controls.

Full declared gate, same closed address: 6,865 passed, 58 skipped.
