# Protected pilot runbook

US3 rehearses bounded pilot authority; it does not activate or execute a pilot.
The default target is the `factory.yaml`-declared `ergane-buildout` protected
branch, and every run must use a separately approved packet with that exact
target, baseline/candidate/rollback hashes, frozen cohort, protection snapshot,
observation bounds, and UTC expiry. No packet authorizes a different branch or
an unprotected target.

1. Freeze the packet for the exact approved target and window. The packet
   declares at least five one-to-one baseline/candidate pairs, successful
   landings only, a finite maximum attempt count, at least five successful
   observations, and a 3600-second merge-queue response bound.
2. Validate the packet before admission:
   `python -m scripts.ci_evidence.pilot_preflight authorize --packet PACKET --now NOW`.
   Missing fields, a non-approved separate Operator approval, and expired
   authority refuse with exit 2. Expiry is inclusive only until the exact
   expiration instant.
3. Confirm speculative evidence:
   `... integration --merge-group-result RESULT ...`. A PR-head result is not
   substitute evidence. A combined merge-group failure produces
   `SAFETY_STOP`.
4. On a false-green aggregate, any coverage loss, wrong revision, missing
   collector artifact, or queue response over 60 minutes, run the containment
   command, stop admission immediately, retain every named evidence path, and
   submit only the predeclared rollback. Submit it through the normal protected
   change to `ergane-buildout`; a failed rollback gate holds the queue and
   requires separately approved repair. Never bypass protection,
   retry the unchanged failed work, or re-enqueue it automatically.
5. At expiry, run the committed pilot evaluator and feed its actual decision to:
   `... observation --decision DECISION --evidence EVIDENCE ...`. HOLD restores
   serial verification through normal protection. A complete passing packet only
   requests an explicit Operator keep-active decision for a new packet; it never
   renews authority, promotes, tags, publishes, or reuses the expired approval.

All outputs are fixtures and evidence, never mutation commands. This runbook
defers real-hosted pilot qualification and retention decisions to the Operator.
