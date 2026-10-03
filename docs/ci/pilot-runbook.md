# Protected pilot runbook

This runbook rehearses bounded authority and failure containment. It does not
execute a real pilot, activate a workflow, submit a merge, or roll back a
protected branch. Every such action remains an explicit Operator action under
normal protection.

## Authority packet

Build the packet before admission. It is valid only when its schema is
`ergane.ci-evidence.pilot-authority/1` and every field is closed and bounded:

- Exact protected target: repository, `ergane.yaml`'s declared
  `landing_branch` (`ergane-buildout` for this checkout), and `protected: true`.
- Exact change identities: baseline, candidate, and predeclared rollback
  SHA-256 digests. The rollback must not equal the candidate.
- Separate Operator approval: `approved`, named approver, and the same UTC
  expiry as the pilot window. Missing, pending, stale, or expired authority
  refuses new admission.
- Protection snapshot: workflow digest, required `test` check, and serial
  push protection.
- Frozen cohort: at least five one-to-one baseline/candidate successful-landing
  pairs, with the observation minimum equal to the complete cohort size.
- Bounded observation: finite maximum attempts, minimum five pairs, and the
  fixed 3600-second queue-response allowance. A packet cannot widen it.
- Hash-bound inert activation review produced by
  `scripts.ci_evidence.prepare_activation.prepare`. The review packet is
  evidence, not execution or pilot authority.
- Predeclared stop conditions: truthful aggregate, unchanged coverage, exact
  revision, and the same queue limit.

Before admitting work, run from the explicit candidate checkout:

```bash
python -m scripts.ci_evidence.pilot_preflight authorize \
  --packet PILOT_PACKET --now NOW_UTC
```

The command reads bounded JSON inputs and emits `AUTHORIZED` with exit 0 only
while authority is current. Any refusal exits 2 and permits no admission.

## Integration evidence

A PR-head result cannot substitute for native merge-group evidence. Run:

```bash
python -m scripts.ci_evidence.pilot_preflight integration \
  --packet PILOT_PACKET --merge-group-result MERGE_GROUP_RESULT --now NOW_UTC
```

The result must name the `merge_group` event, the packet's base and candidate
revisions, the observed speculative revision, its exit code, and its evidence
paths. A passing result only opens bounded evidence collection. A combined
failure emits `SAFETY_STOP` with exit 1, preserves the named evidence, and
requires the predeclared rollback through normal protection.

## Failure containment

Finite-attempt accounting is part of admission. Record every admitted attempt
before it starts, including failed, retried, or rebuilt pilot work; recovery
and repeated failures consume the same `max_attempts` allowance. An
exhausted allowance stops new pilot admission, preserves all completed and
failed evidence, and requires normal protected restoration. No unchanged
failed work is retried or re-enqueued automatically.

Run containment immediately for a false-green aggregate, coverage loss, wrong
revision, missing collector artifact, PR-head substitution, or a queue response
over 60 minutes:

```bash
python -m scripts.ci_evidence.pilot_preflight containment \
  --packet PILOT_PACKET --observation FAILURE_OBSERVATION
```

`SAFETY_STOP` exits 1, stops new pilot admission, and preserves every named
evidence path. It requests the predeclared rollback as a normal protected
change. If that rollback check fails, hold the queue and request a separately
approved repair; never bypass protection. The protocol never retries or
re-enqueues unchanged failed work automatically.

## End of window

Collect the accepted producer reports and matching manifest, run
`scripts.ci_evidence.evaluate_pilot`, and bind its exact decision and report
hashes in a window-evidence document. Run:

```bash
python -m scripts.ci_evidence.pilot_preflight observation \
  --packet PILOT_PACKET --decision PILOT_DECISION \
  --evidence WINDOW_EVIDENCE --now NOW_UTC
```

The evaluator recomputes the accepted US1 decision from the bounded baseline,
candidate, and matching inputs. It requires all three exact boundaries:
900 seconds, 0.70, and 1.20. Missing evidence, a hash mismatch, an unreproduced
decision, an incomplete cohort, or unmet thresholds emits `HOLD` with exit 1,
stops admission, preserves evidence, and requires normal protected restoration.

At or after expiry, a complete passing packet only emits
`KEEP_ACTIVE_REQUESTED`. It cannot renew authority, promote, tag, publish, or
reuse the expired approval. The Operator must make a separate keep-active
decision and issue a new packet before any additional pilot work.
