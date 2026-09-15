# US2 claim matrix

| Scenario | Evidence |
| --- | --- |
| US2-S1 verified delta | `docs/releases/0.6.0.md` summarizes client-neutral operator/Codex routing, portable skills, audit packets, resilience, compatibility behavior, and package upgrade commands; `tests/test_release_notes.py::test_notes_summarize_the_verified_delta_and_upgrade_path` passes. |
| US2-S2 support boundary | Notes and onboarding state the absent Docker/container support, absent 0.6.0 image/Compose asset, and deferred 178/179 work; `tests/test_release_notes.py::test_support_boundary_is_explicit_and_deferral_is_named` passes. |
| US2-S3 onboarding reconciliation | README and operator setup retain the package commands and label the v0.5.0 on-ramp; current CLI example is 0.6.0; `tests/test_release_notes.py::test_current_onboarding_examples_and_commands_are_reconciled` passes. |
| US2-S4 public scan | Changed links and commands resolve, and the canonical public bytes have no matching private credential, account, host path, image, Compose, or unsupported claim; `tests/test_release_notes.py::test_changed_links_and_documented_commands_resolve` and `test_public_bytes_have_no_private_or_unsupported_release_claims` pass. |

Focused regression: `tests/test_release_notes.py` 7/7 passed.
Docs/onboarding regression: 199 passed, 0 failed.
Full declared gate: 6948 passed, 58 skipped.
Final candidate diff: below the 65,536-byte judge-input refusal.
