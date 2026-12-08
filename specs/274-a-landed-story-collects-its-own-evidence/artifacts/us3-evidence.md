# US3 evidence

Initial control on the unchanged implementation (only the test was added):

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_landed_story_attaches_rule_matched_json FAILED [100%]
_________________ test_landed_story_attaches_rule_matched_json _________________
    def test_landed_story_attaches_rule_matched_json(tmp_path: Path) -> None:
        forge = evidence_world(tmp_path)
>       from factory.attestation.intake import collect_landed_evidence
E       ModuleNotFoundError: No module named 'factory.attestation.intake'
tests/test_274_us3_a_landed_story_collects_its_evidence.py:29: ModuleNotFoundError
============================== 1 failed in 0.40s ===============================
```

Source citations are resolved by symbol; line numbers have moved at this base.
The factory's output check and complete declared gates are left to its native
handoff run, per D-081 and the implementer inner-loop instructions. No factory
CLI is invoked.
