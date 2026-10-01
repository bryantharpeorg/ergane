# US1 routing evidence

## Frozen policy inputs

- Base: `5c091d3941255376d7bbbb85573c3951ad7b6038`.
- Predecessor policy SHA-256: `457bfaa142550f0899d5bd4b6d1378c210c5adb7d1ac1d129fd4dfdffedc5330`.
- Corrected policy SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Corrected selector SHA-256: `a3479c9dc60ca19cab07abfaabc2768ccac82e8efd0d35e7bc144442fe366b4c`.
- `sha256sum scripts/ci_evidence/test-lanes.json` produced both values; the corrected value came from this worktree immediately after the bounded routing edit.

Both fixture lanes used the selector's real CLI:

```bash
PATH="$PWD/.venv/bin:$PATH" uv run python scripts/ci_evidence/test_lanes.py select \
  --repo "$repo" --event-json "$event" --base "$base" --head "$head" --output "$selection"
```

Each lane initialized a disposable Git repository with the copied policy and one
documents anchor, committed that base, then applied one complete story patch. The
event contained the pull-request base/head pair and the matching policy SHA-256;
the selector output was outside the fixture repository. All three boolean values
below were actual selector output, not an independent calculation. The tree SHAs
are the disposable candidate trees, recorded so selection content can be reproduced.

| Case | Candidate tree | Expected V/C/A | Before V/C/A | After V/C/A | After selected families |
| --- | --- | --- | --- | --- | --- |
| reviewed source/tests/docs | `3e6d523096dfe01a1268b4e52fec72f71dcedb17` | F/F/F | T/T/T | F/F/F | `[]` |
| shared init/models/litellm | `f38538dfe80a41e8797ffb18f80a4470870ddf00` | T/F/F | T/T/T | T/F/F | `219-full-corpus-members`, `089-real-corpus`, `102-real-corpus`, `133-real-corpus-parity` |
| specs evidence | `89a7734359cd16f2c01150e9f75ec0aa67e19cd2` | T/F/F | T/T/F | T/F/F | `219-full-corpus-members`, `089-real-corpus`, `102-real-corpus`, `133-real-corpus-parity` |
| image | `5a6f5292de7bc6248a5558ca2b83a4a454e10173` | F/T/F | F/T/F | F/T/F | `container-real-images` |
| image plus specs | `0ba3f1c7f9e6e568af59aa168e59c1de9373972b` | T/T/F | T/T/F | T/T/F | four validator families plus `container-real-images` |
| governing plus unknown | `071727177af771ad195d19b3735952a4fc3d64ce` | T/T/T | T/T/T | T/T/T | all six unchanged families |

V is `run_validator_corpus`, C is `run_container_image`, and A is
`run_all_extended`. `reviewed source/tests/docs` changed one module in each of the
three reviewed packages, one new direct test, and the strategy document. Its
before policy therefore fell closed because that direct test was unclassified;
the corrected policy selected routine only. Every extended family definition,
marker and measured metadata is byte-for-byte unchanged in this story's policy
diff. There is no timing observation in this evidence; hosted median, delivery
and runner-minute thresholds remain work for 221, not claims here.

## Identity and inventory controls

The focused suite contained these actual selector negative controls:
`missing-commit`, `ambiguous-event`, `stale-policy`, malformed event,
`wrong-checkout`, dirty tracked source and untracked source. Each selection kept
`run_all_extended`, validator and container true with the required reason. A
real stale-policy CLI run on a routine path reported:

- reason: `event policy digest is absent or stale`
- `run_all_extended`: true
- selected families: all six

`inventory` used the existing collector on a small real Git checkout with one
new direct routine test and exactly one representative member from each of the six
unchanged extended families. It reconciled fresh complete/routine/extended/
validator/container marker selections and each selected/deselected envelope as an
exact complement. One small real routine collection executed
`tests/test_new_direct.py::test_new_direct`. Direct calls to the existing
classifier refused duplicate exact identities and an undeclared extended node.
Renaming a governing input into a direct-looking routine path supplied both old
and new names and stayed complete; renaming it into a nested directory stayed
complete. Deleting a shared model and adding an ordinary routine sibling stayed
validator-only.

## Gate results

Focused development controls used:

```bash
uv run pytest -q tests/test_228_pr_test_routing.py tests/test_219_test_lanes.py tests/test_220_partition_inventory.py
```

Their local result was `137 passed in 96.86s`. The unchanged declared full gate
used:

```bash
uv run pytest -q
```

passed locally after the complete policy/selector controls with
`8210 passed, 58 skipped, 25 warnings in 1435.89s`; the subsequent edit confined
to this evidence file did not touch source, tests, fixtures or policy. Those are
local complete-suite durations only. Neither is staged-route time, hosted PR latency, a
delivery ratio, runner-minutes, or evidence for 221.
