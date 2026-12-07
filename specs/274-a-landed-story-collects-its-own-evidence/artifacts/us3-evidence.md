# US3 evidence: a landed story collects its CI evidence

Output pasted from the runs, not described. `ergane` was not run at any point
(D-081); the intake verb is driven through `_intake_command` with an
`argparse.Namespace` (trap 14). The size figures below are raw `git diff`
estimates, never the factory's measurement.

## 1. The control, failing on the unchanged base (T014)

`tests/test_274_us3_a_landed_story_collects_its_evidence.py` was written first
and run at base `b7035f3`, before any production file was edited:

```
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py
tests/test_274_us3_a_landed_story_collects_its_evidence.py:22: in <module>
    from factory.attestation.intake import IntakeRule, IntakeUnfinished, collect_landed_evidence
E   ModuleNotFoundError: No module named 'factory.attestation.intake'
ERROR tests/test_274_us3_a_landed_story_collects_its_evidence.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.08s ===============================
```

The same base, asked directly for each symbol the story adds:

```
ModuleNotFoundError: No module named 'factory.attestation.intake'
AttributeError: module 'factory.verify.models' has no attribute 'IntakeRule'
AttributeError: module 'factory.activities.attestation_activities' has no attribute 'collect_landed_evidence'. Did you mean: 'collect_packet_evidence'?
```

And the base's manifest reader on a `packet:` that declares `intake:`:

```
factory.verify.factory_yaml.FactoryConfigError: ergane.yaml: [packet] PacketPolicy.__init__() got an unexpected keyword argument 'intake'
```
