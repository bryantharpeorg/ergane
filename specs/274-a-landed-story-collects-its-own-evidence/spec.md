---
state: landed
depends_on_landed: []
fixes:
- attestation/landed-work-gets-no-ci-evidence-spec-rollup-or-usage-without-a-seat-writing-the-journal
- attestation/attach-checks-the-subject-revision-against-one-unordered-launch-row
- attestation/a-reattach-with-the-same-bytes-silently-keeps-the-old-metadata
- attestation/a-packets-predecessor-is-the-max-hash-revision-not-the-newest
---

# A landed story collects its own evidence

## Scope and authority

Bryan made this the priority on 2026-12-05. His goal: every landed story of a
target that turns packets on gets a complete attestation packet automatically,
and every finished spec gets a rollup, with no seat writing into Ergane's
journal. He asked for one feature in three parts:

1. **GitHub intake.** After a story lands, Ergane itself fetches the story's
   evidence and attaches it to the story packet. That covers the last PR run
   and the merge-queue run of the target's CI, each gate's attestation JSON,
   the check verdicts, the quality report's summary and the SBOM, mapped to
   the packet categories.
2. **Spec rollup on landing.** When the roadmap sees a spec land, it builds
   the rollup's input and runs the rollup.
3. **Usage.** Story packets read usage from `<root>/usage.db`, a file the
   worker never writes, so their Usage section is always empty.

He ruled that Ergane-side fail-closed is optional, because the target's own
required GitHub check on its SBOM job is the before-landing gate. He filed the
other ten gaps from the same report as ordinary findings at lower priority.
He asked for the plan and the order to be decided with him, and approved
drafting this five-story plan on 2026-12-05 ("Yes, draft it"):
- usage reads the ledger;
- a repeated attach or export is safe;
- intake after landing;
- a roadmap rollup;
- a back-fill command.

**Where this draft departs from that proposal.** It has four stories, not five:
- **Usage joins the repeat-safety story (US1).** Both are small corrections in
  the same two attestation modules, and US3 and US4 depend on both.
- **Reading CI runs through the forge is its own story (US2).** Every call to
  GitHub goes through the forge seam. The seam's operation set is pinned, and
  every `gh` argument list is checked against the real binary. That work is
  separate from the intake logic, and the two together would crowd the diff
  bound.
- **Back-fill is not a separate story.** Each automatic path gets an operator
  verb that runs the same function: `ergane attestation intake` in US3, and
  `ergane attestation rollup --spec` in US4. A separate story would have
  duplicated both paths.
- **Intake runs at epic end, not right after a merge.**
  - A node's task holds its slot until it returns. The scheduler wakes only
    when a task finishes. Plate-solver measured that lag on 2026-12-05 (069
    us8 was dispatched about 8 minutes after us7 merged).
  - The merge-queue run of the target's CI can still be running jobs that
    aren't required when the merge happens.
  - Waiting for those runs inside a node would hold its slot and delay its
    dependents. At epic end they have finished and nothing waits.

D-088 lands with this spec's pull request. It records that Ergane fetches a
landed story's CI evidence through the forge. That reverses the packet guide's
statement that the CLI never fetches a URL.

## What happened

The plate-solver seat turned packets on for plate-solver on 2026-12-05 (#541,
5e2876e9):
- `packet:` is enabled with `require_complete`, over the categories
  integration, code_quality, security and sbom;
- an `sbom` job runs on every pull request and merge group.

The seat then probed Ergane's packet path at worker a291a655 and reported 13
gaps (`~/ergane-ops/plate-solver/probes/attest/REPORT.md`, § Gaps in Ergane).
Three of them make up Bryan's feature:
- `ergane attestation attach` takes one local file, and nothing fetches CI
  evidence;
- nothing produces the rollup's input, which `ergane attestation rollup` reads;
- `_usage_rows` reads `usage.db`.

The seat's glue scripts, `attest_story.py` and `attest_spec.py`, are the
working reference. A dry run against copies of the journal for 069 US9 passed
`attestation verify --strict`. The export refused the packet while the SBOM
was missing, as intended. The scripts write into the worker's live journal
from outside Ergane, which is what this spec replaces.

The Operator re-checked every gap at a291a655. Three more bite as soon as
anything attaches or exports a second time, which intake and back-fill both
do:
- **The launch check.** `attach_attachment` checks the subject revision
  against one launch row chosen with `LIMIT 1` and no `ORDER BY`. 069's stories
  were relaunched three times on 2026-12-05, so each now has several launches.
- **Changed metadata.** A re-attach with the same bytes and changed metadata
  returns the old record without saying so.
- **The predecessor.** A packet's predecessor is the greatest SHA-256 revision
  in its folder, not the newest packet.

A fourth problem sits in the rollup's way. A story packet takes its spec
revision from the subject's first launch in `launch_ordinal` order. That
ordinal restarts in every epic run, so a story relaunched after a spec
amendment can carry the old revision. The rollup's nested-packet check then
refuses it. US1 fixes all four.

## User Scenarios & Testing

### User Story 1 - A packet is right when it is made again (Priority: P1)

As an Operator, I want a story packet's usage, its subject check, its repeat
handling and its predecessor to be right when evidence is attached or a packet
is exported more than once. Then intake and back-fill can run against stories
that were relaunched, and their packets chain.

**Independent Test**: Seed real journals, ledgers and packet folders, and run
the real `attach_attachment`, `export_packet` and the new `latest_launch` and
`packet_chain_head`. Then rerun the existing attestation suites. Only the two
fixtures that seed `usage.db` are renamed.

**Acceptance Scenarios**:

1. **Given** a root holding `attestation.db` and a `ledger.db` with usage for the subject's key alias, **When** `export_packet` runs, **Then** the report's Usage section lists that alias's row. **And** a root holding only `usage.db` yields no usage row from it.
2. **Given** a root with no `ledger.db` and `ERGANE_LEDGER_PATH` naming a ledger elsewhere, **When** `export_packet` runs, **Then** usage is read from that ledger.
3. **Given** a subject launched under spec revision `rev-a` in one epic run and `rev-b` in a later one, **When** `latest_launch` reads it, **Then** it returns the later run's launch, although both launches have `launch_ordinal` 1.
4. **Given** that subject, **When** an attachment names `rev-a`, and another names `rev-b`, **Then** both are accepted. **And** one naming `rev-c` is refused, and the refusal names `rev-a` and `rev-b`. **And** an unknown subject is still refused.
5. **Given** an accepted attachment, **When** the same delivery ID is attached again with the same bytes and the same metadata, **Then** the existing record is returned and nothing is written. **When** it is attached with the same bytes and a different `claimed_status`, `tested_revision`, `category` or `relationship`, **Then** it is refused with "delivery conflict: same delivery ID has different metadata". **When** the bytes differ, **Then** it is refused as today.
6. **Given** that subject with packets exported before and after its relaunch, **When** `export_packet` runs, **Then** the new packet's manifest carries `rev-b` and the later run's fingerprint.
7. **Given** a packet folder holding a chain of three packets whose revisions do not sort in chain order, **When** a fourth packet with new content is exported, **Then** its predecessor is the third packet. **And** `packet_chain_head` of the folder returns the fourth.
8. **Given** a folder whose packets fork into two heads, **When** `packet_chain_head` reads it, **Then** it returns the head ending the longer chain, and the greater revision when the chains are equally long.
9. **Given** an export whose content matches an existing packet, **When** it runs, **Then** it returns that packet's revision and predecessor unchanged and writes no new file.

---

### User Story 2 - The forge reports a landed change's runs and hands over their files (Priority: P1)

As the factory, I want to ask the forge which CI runs tested a landed change,
on its proposal and on its landing, with their jobs and artifacts, and to
download an artifact. Then intake reads CI evidence through the same seam that
lands the change, and nothing outside the forge's own modules speaks GitHub.

**Independent Test**: Drive `GithubForge`'s two new operations through `GhClient`
with a recorded `FakeGh`, run the seam's conformance suite over every
registered forge, run the argv contract test over every new `GhClient` method,
and rerun the existing forge and `gh` suites.

**Acceptance Scenarios**:

1. **Given** a landed commit that is the merge commit of exactly one merged proposal, **When** `landed_change_runs` runs, **Then** it returns that proposal's number, its head revision and the landed revision. **And** for each side it returns the run with the greatest id for each workflow name: on the proposal side among runs for the head revision triggered by the proposal, and on the landing side among runs for the landed revision triggered by the landing group.
2. **Given** each returned run, **When** it is read, **Then** it carries its side, workflow name, run id, attempt, head revision, status, conclusion, every job's name and conclusion, and each artifact's name, size and expiry.
3. **Given** a landed commit that maps to no merged proposal or to more than one, **When** `landed_change_runs` runs, **Then** it raises `ForgeError` naming the commit and the count.
4. **Given** a run id and an artifact name, **When** `download_run_artifact` runs, **Then** the artifact's files are written under the destination folder, and nothing is written outside it.
5. **Given** the seam's conformance suite, **When** it runs for every registered forge, **Then** the fake forge answers both operations from its scripted model.
6. **Given** the seam tests, **When** they run, **Then** `SEAM_OPERATIONS` holds exactly the two new operations beyond today's set. **And** no new operation, record or field is named with a forge-native word.
7. **Given** the argv contract test, **When** it runs, **Then** every new `GhClient` method's arguments are checked against the real `gh`.

---

### User Story 3 - A landed story collects its CI evidence (Priority: P1)

As a target that turns packets on, I want each story that lands to get its
CI evidence attached and its packet re-exported, with no seat involved, and
I want stories that landed earlier to be back-filled by one command.

**Independent Test**: Run `collect_landed_evidence` against a real journal and
the fake forge serving recorded runs and artifact archives. Run a real epic
through the interpreter with the activity stubbed by name. Run the manifest
loader on rule lists. Then rerun the existing packet, lifecycle, worker and
manifest suites unedited.

**Acceptance Scenarios**:

1. **Given** a v2 manifest whose `packet:` declares `intake:` rules `{artifact: "attestation-rustfmt", files: "*.json", category: code_quality}`, `{artifact: "attestation-*", files: "*.json", category: integration}` and `{artifact: sbom, files: "*.cdx.json", category: sbom}`, **When** it loads, **Then** `PacketPolicy.intake` holds the three rules in order.
2. **Given** an `intake:` that is not a list, a rule with a missing, extra or blank key, a category Ergane does not know, or a category outside a non-empty `categories`, **When** the manifest loads, **Then** it raises `FactoryConfigError` naming `packet`, with a `packet_intake_` rule.
3. **Given** a landed story whose runs all succeeded on both sides, **When** `collect_landed_evidence` runs, **Then** each run's verdict document is attached as `integration`. **And** each artifact matched by its first rule has every member matching that rule's `files` attached under that rule's category. **And** an artifact matching no rule is never downloaded.
4. **Given** those attachments, **When** they are read back, **Then** proposal-side evidence is `branch`, with attempted revision the head and tested revision the run's named `tested_sha` or `commit_sha`, or else `proposal-<n>-merge@<head>`. **And** landing-side evidence is `merge_group`, tested at the landed revision. **And** the subject revision is the subject's latest launch's.
5. **Given** a run that has not finished, **When** intake runs, **Then** it raises `IntakeUnfinished` and attaches nothing.
6. **Given** a run that did not succeed, a side with no run, or a matched artifact that has expired, **When** intake runs, **Then** it attaches nothing and returns a refusal naming the cause.
7. **Given** a downloaded file that is a link, that resolves outside its download folder, or that is larger than `max_attachment_bytes`, **When** intake reads it, **Then** the file is skipped and reported. **And** the rest are attached.
8. **Given** a completed intake, **When** it runs again, **Then** every delivery is a no-op, and the re-export returns the same packet revision.
9. **Given** an epic on a target with packets enabled and intake rules declared, **When** its last landing is terminal, **Then** before the epic packet, each MERGED node, in graph order, has `collect_landed_evidence` run once with its merge commit, behind `workflow.patched("landed-evidence-v1")`. **And** an activity failure or refusal changes no node's state and not the epic's outcome.
10. **Given** an epic whose target declares no intake rules, or turns packets off, **When** it ends, **Then** it ends exactly as today and never consults the marker.
11. **Given** `ergane attestation intake specs/069-x --root R --target-repo P`, **When** it runs, **Then** every story landed on the target's landing branch has intake run, as `--story` narrows it, and one line is printed for each. **And** the command fails when any story was refused.

---

### User Story 4 - A landed spec gets its rollup (Priority: P1)

As a target that turns packets on, I want the roadmap to build and export the
spec's rollup when it sees the spec land, and I want an Operator to be able to
build one for any spec with one command.

**Independent Test**: Run `roll_up_spec` against a real journal, real packet
folders and a real target repository with landed stories. Run the roadmap
scheduler with the activity stubbed by name. Then rerun the existing rollup,
CLI and roadmap suites unedited.

**Acceptance Scenarios**:

1. **Given** a spec whose launches span two epic runs, **When** `roll_up_spec` builds its input, **Then** there is one execution for each epic run, carrying that run's spec revision and fingerprint. **And** the rolled-up revision is that of the run holding the most recently recorded launch.
2. **Given** a story landed on the landing branch, **When** the input is built, **Then** it sits under the execution of its latest launch. **And** it lists every packet revision in its folder, selects `packet_chain_head`, carries the fingerprint of its content at the landed commit, and carries its `LandedFact.kind` as provenance. **And** a landed story with no packet is listed `missing`.
3. **Given** usage observations for the spec's invocations, **When** the input is built, **Then** each is listed under its execution with the launch's phase as `builder_or_judge`, and `metrics_complete` is true only when every metric is known.
4. **Given** the built input, **When** `roll_up_spec` exports it, **Then** the archive is written under `<root>/attestation/packets/<target>/<spec>/_spec/`, named by the digest of its bytes, and passes `verify_spec_rollup`. **And** an unchanged re-run writes nothing new. **And** nothing is written relative to the working directory.
5. **Given** a spec whose executions span two spec revisions, **When** it is rolled up, **Then** the earlier execution is listed as excluded, and the rollup reports itself incomplete instead of refusing.
6. **Given** a roadmap run reaping a child whose every node MERGED, **When** that spec turns landed, **Then** `roll_up_landed_spec` runs once for it, behind `workflow.patched("spec-rollup-on-landing-v1")`. **And** its failure leaves `_landed`, the carry-over and continue-as-new unchanged.
7. **Given** a target whose packets are off, **When** `roll_up_landed_spec` runs, **Then** it writes nothing and reports that packets are off.
8. **Given** `ergane attestation rollup --spec specs/069-x --target-repo P --root R`, **When** it runs, **Then** it builds its own input with `roll_up_spec` and prints the archive, revision and completeness. **And** `--input` behaves as today. **And** passing both, or neither, is refused.

### Edge Cases

- **A story relaunched after a spec amendment.** Its packet carries the
  revision of its latest launch (US1). The rollup nests it under that
  execution.
- **A spec amended between executions.** The rollup covers the newest
  revision and lists earlier executions as excluded. Their stories count as
  not included, and the rollup says it is incomplete. Rolling up across spec
  revisions is out of scope.
- **An attested story with no launch.** It is listed `missing` under the
  newest execution.
- **Evidence the forge no longer keeps.** Plate-solver's CI keeps its quality
  report for 30 days and its other artifacts for 90. Intake refuses a story
  whose matched artifacts have expired, and attaches nothing for it.
  Back-fill works only inside those windows.
- **An epic killed before it ends.** Epic-end intake does not run. The
  Operator back-fills its MERGED stories with `ergane attestation intake`.
- **An epic started by hand.** Intake runs at its end like any other. The
  rollup runs only for specs the roadmap reaps, so the Operator runs `ergane
  attestation rollup --spec` for a spec landed outside it.
- **A merge-queue head that is not the landed commit.** The landing side
  finds no run, and intake refuses the story, naming that.

## Functional Requirements

- **FR-001**: A story packet's Usage MUST be read from `<root>/ledger.db`, or, when that file is absent, from the ledger `ERGANE_LEDGER_PATH` or `FACTORY_LEDGER_PATH` names. Nothing MUST read `<root>/usage.db`.
- **FR-002**: `latest_launch(path, target, epic_id, node_id)` MUST return the subject's launch recorded last in the journal, or `None`. It MUST NOT order by `launch_ordinal`.
- **FR-003**: `attach_attachment` MUST accept a subject revision any launch of the subject recorded, and MUST refuse any other, naming the recorded revisions. An unknown subject MUST still be refused.
- **FR-004**: A repeated delivery ID with the same bytes and the same metadata MUST return the existing record. The same bytes with any other metadata MUST be refused as "delivery conflict: same delivery ID has different metadata". Different bytes MUST be refused as today.
- **FR-005**: `export_packet` MUST take the spec revision and fingerprint from `latest_launch`, and MUST name as predecessor `packet_chain_head` of the subject's folder. That is the revision no other packet there names as its predecessor; among several, the one ending the longest chain, then the greatest revision. An export matching an existing packet's content MUST return that packet unchanged.
- **FR-006**: Every existing attestation suite MUST pass. The two that seed `usage.db` without naming a ledger rename it `ledger.db`.
- **FR-007**: The forge seam MUST gain `landed_change_runs(landed_revision) -> LandedChange` and `download_run_artifact(run_id, name, destination) -> None`, which writes the artifact's files under the destination folder and nothing outside it, with the records `LandedChange`, `DeliveryRun` and `RunArtifact` carrying what US2-S1 and US2-S2 name. No operation, record or field may be named with a forge-native word.
- **FR-008**: `GithubForge` MUST answer both through new `GhClient` methods only. It MUST map the landed commit to exactly one merged proposal, else raise `ForgeError`. It MUST choose the greatest run id for each workflow name on each side.
- **FR-009**: `FakeForge` MUST answer both from its model, and the seam's conformance suite MUST cover them for every registered forge.
- **FR-010**: `SEAM_OPERATIONS` MUST gain exactly the two operations, and the argv contract test MUST cover every new `GhClient` method.
- **FR-011**: `packet:` MAY declare `intake:`, an ordered list of `{artifact, files, category}` rules. `PacketPolicy` MUST gain `intake` as its last field, empty by default. A malformed list MUST be refused naming `packet`, under `packet_intake_` rules, as MUST a category outside a non-empty `categories`.
- **FR-012**: `collect_landed_evidence` MUST raise `IntakeUnfinished` while any chosen run has not finished. It MUST attach nothing, and return a refusal naming the cause, when a side has no run, a run did not succeed, or a matched artifact expired.
- **FR-013**: Otherwise it MUST attach each run's verdict document as `integration`, and each member matching the `files` of an artifact's first matching rule under that rule's category. It MUST skip and report files that are links, resolve outside their download folder, or exceed `max_attachment_bytes`. It MUST NOT download an artifact no rule matches.
- **FR-014**: Proposal-side evidence MUST be `branch` and landing-side `merge_group`, with the revisions US3-S4 names. Delivery IDs MUST be derived from side, run id, attempt and member path, so a repeat is a no-op.
- **FR-015**: After attaching, intake MUST re-export the packet without strict mode and record it under a packet id that names the epic run, or `cli` for a back-fill. That makes it a successor of the native packet.
- **FR-016**: The activity `collect_landed_evidence` MUST be registered. `EpicWorkflow` MUST run it at epic end, as US3-S9 and US3-S10 state, with a retry policy that waits about thirty minutes for unfinished runs. A failure or refusal MUST NOT change any node's state or the epic's outcome.
- **FR-017**: `ergane attestation intake <spec-dir> --root --target-repo [--story ...]` MUST run the same function for the spec's landed stories with the Operator's forge. It MUST print one line for each, and fail when any was refused.
- **FR-018**: `docs/attestation-packets.md` MUST describe intake rules, when intake runs, the back-fill verb and the retention windows that bound it. It MUST NOT still say the CLI never fetches a URL.
- **FR-019**: `roll_up_spec` MUST build the rollup's input as US4-S1 to US4-S3 state, from the journal, the packet folders and the landed facts on the target's landing branch, without fetching.
- **FR-020**: It MUST export the rollup into `<root>/attestation/packets/<target>/<spec>/_spec/`, named by the digest of its bytes. An unchanged re-run MUST write nothing new, and nothing MUST be written relative to the working directory.
- **FR-021**: A spec whose executions span spec revisions MUST roll up the newest, listing the others as excluded.
- **FR-022**: The activity `roll_up_landed_spec` MUST be registered. It MUST read the target's packet policy and write nothing when packets are off.
- **FR-023**: `RoadmapWorkflow` MUST run it once when a reaped child turns a spec landed, as US4-S6 states. Its failure MUST NOT change the roadmap's state.
- **FR-024**: `ergane attestation rollup` MUST accept `--spec` with `--target-repo` as an alternative to `--input`, refusing both or neither.
- **FR-025**: `docs/attestation-packets.md` MUST describe the automatic rollup, where it is written, and `rollup --spec`.

## Success Criteria

- **SC-001**: A plate-solver story that lands on a worker running this spec
  gets a newest packet that passes `ergane attestation export --policy
  ergane.yaml` and `ergane attestation verify --strict`, with no seat action.
  When the roadmap reaps the spec's last epic, the spec's rollup is in its
  `_spec/` folder.
- **SC-002**: An epic or roadmap run on a target with packets off, or with no
  intake rules, replays and runs as before. Every existing suite named in the
  plan passes, except the modules this spec names as replaced.

## Out of scope

- **Generating an SBOM.** The target's CI makes it, and intake attaches it.
- **Ergane-side fail-closed.** Bryan ruled it optional on 2026-12-05. The
  target's required GitHub check is the before-landing gate.
- **The other findings filed on 2026-12-05.** These stay open:
  - `require_complete` counts categories, not relationships;
  - native packets carry no gate artifacts;
  - the subject is the absolute checkout path;
  - `attestation show` refuses a story with more than one launch;
  - retention is not enforced.
- **Intake right after a merge.** It runs at epic end, for the reasons under
  Scope and authority.
- **Rolling up across spec revisions.** The rollup keeps its one-revision
  rule.
- **A forge other than GitHub.** Only `GithubForge` and the fake answer the
  new operations.
- **Deploying the change.** It reaches an epic only once the worker runs the
  landing commit. Deploying it is an Operator action on Bryan's word. The
  Operator tells the plate-solver seat when intake is deployed.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-007, FR-008, FR-009, FR-010]
  consumes: {}
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-011, FR-012, FR-013, FR-014, FR-015, FR-016, FR-017, FR-018]
  consumes:
    US1: [factory/attestation/journal.py::latest_launch]
    US2: [factory/mergequeue/forge.py::Forge.landed_change_runs]
  concurrent_with: [US4]
US4:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-019, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025]
  consumes:
    US1: [factory/attestation/archive.py::packet_chain_head]
  concurrent_with: [US3]
```

The graph opts into D-086's grammar, so every story declares what it
consumes. There are four stories, of width 2 and longest chain 2.

- **US1 and US2 run in parallel.** US1 changes only `factory/attestation/`, and
  US2 only `factory/mergequeue/` and the forge test helpers.
- **US3 waits on both.** It calls `latest_launch` and `landed_change_runs`.
- **US4 waits on US1 only.** It selects packets with `packet_chain_head`, and
  runs alongside US3. They share `factory/worker.py`,
  `factory/cli/nouns/attestation.py` and `docs/attestation-packets.md`, in
  separate places, which the plan names. Each declares the other in
  `concurrent_with`, and D-086's rerun settles a collision.
