# Attestation packet operations

An attestation packet is a private, immutable ZIP archive containing a
machine-readable `manifest.json`, a readable `report.md`, a digest of the
manifest, and exact retained report bytes under `attachments/`. The CLI runs
no report content, starts no inbound listener, and uploads nowhere. It reads
one thing from outside the evidence root: the CI evidence of a landed story,
which `ergane attestation intake` fetches through the target's forge.
Publication to your existing private CI artifact store is a separate CI step
that you configure.

## Local setup

Use a local evidence root that you own. It is owner-only when the CLI creates
packet directories. The journal is `attestation.db`; story packets are written
under `attestation/packets/<target>/<epic>/<node>`.

```yaml
# ergane.yaml in the target repository
packet:
  enabled: true
  categories: [integration]
  require_complete: true
  max_attachment_bytes: 4096
  max_total_attachment_bytes: 8192
  retention: preserve
```

`categories` controls which report kinds `attestation attach` accepts. Add the
other supported categories — `uat`, `security`, `code_quality`, `sbom`, and
`coverage` — when your delivery process needs them. `require_complete` makes
`attestation export` strict and refuses when a selected category has no
accepted attachment. `max_attachment_bytes`
and `max_total_attachment_bytes` are finite bounds. `retention: preserve` is
the default; `days:<positive-integer>` records a retention intent instead of
performing a blanket cleanup. Recovery reads retained evidence; it does not
rerun coding, judging, landing, or reports.

## Attach a local CI or audit report

All identity fields are explicit. The tested commit is accepted only when it
matches the subject snapshot or carries one of the declared relationships to
attempted or landed content. A branch-green result remains labeled `branch`
and is never presented as native merge-group qualification.

```bash
ergane attestation attach \
  --root /secure/evidence \
  --policy ./ergane.yaml \
  --subject team/repo:167/US1 \
  --subject-revision spec-rev-1 \
  --tested-revision attempted-branch \
  --run-id ci-run-1 \
  --delivery-id branch-report \
  --producer fixture-ci \
  --submitter ci-bot \
  --claimed-status pass \
  --content-digest 9353cfa4812aefac4f819486348b3d182fe03062fca3d60f9a6e31df5e97cf1d \
  --category integration \
  --relationship branch \
  --attempted-revision spec-rev-1 \
  --file ./integration-report.txt
```

The digest is of the local bytes. The CLI verifies it before storing a
transactional copy. Repeat the same delivery ID and bytes and the call is a
no-op; the same ID with different bytes is refused. Distinct concurrent
deliveries are serialized and all survive, linked as successor event revisions.
Mismatched target or subject revision, unknown subject, unselected category,
invalid relationship, and oversize evidence are refused.

Use `merge_group` with `--attempted-revision` for native merge-group testing,
`landed` or `post_landing` with `--landed-revision` for later evidence, and the
category `uat`, `security`, `code_quality`, `sbom`, or `coverage` as
appropriate. Producers and submitters are claims, not authenticated identity.

## Export and publish

```bash
ergane attestation export \
  --root /secure/evidence \
  --subject team/repo:167/US1 \
  --output /secure/team-artifacts/US1-packet.zip \
  --policy ./ergane.yaml
```

With `require_complete: true`, a missing selector, missing attachment, or
oversize item is refused before publication. You can also pass `--strict`
explicitly. The resulting archive has a stable content revision; a new
attachment creates a successor packet and leaves the previous archive bytes
unchanged.

Upload is your CI's own step and destination. For example, after export, a CI
job can upload `/secure/team-artifacts/US1-packet.zip` to an existing private
artifact store under the run's naming policy. The command above names the
downloadable file; it does not choose a public default.

## Intake after landing

A story that lands through the merge queue is tested twice: on its own branch
and on the landed revision. Intake attaches what tested each landed story, so
no one writes that evidence by hand. It reads the runs through the forge the
target declares and attaches only what the forge reports.

A target opts in by declaring ordered `intake` rules under `packet`. Each rule
names a run artifact, the files inside it, and the category they are attached
under:

```yaml
packet:
  enabled: true
  categories: [integration, code_quality, sbom]
  intake:
    - artifact: attestation-rustfmt
      files: "*.json"
      category: code_quality
    - artifact: attestation-*
      files: "*.json"
      category: integration
    - artifact: sbom
      files: "*.cdx.json"
      category: sbom
```

- `artifact` is a glob matched against the artifact's name. The first rule that
  matches an artifact decides; an artifact no rule matches is never downloaded.
- `files` is a pattern on a file's path inside the artifact.
- `category` must be one Ergane knows, and one `categories` selects when that
  list is not empty.

A malformed list is refused when the manifest loads, under a
`packet_intake_` rule naming the cause.

### When intake runs

When the last landing of an epic ends, each story that merged gets its intake
once, in graph order, before the epic packet. For the newest run of each
workflow on each side, intake attaches:

- the run's verdict document, as `integration`;
- every file a rule matches, under the rule's category.

Proposal-side evidence is recorded as `branch` evidence, tested at the commit
the run's reports name. Landing-side evidence is recorded as `merge_group`
evidence, tested at the landed revision.

A link, a file that resolves outside its download folder, and a file larger
than `max_attachment_bytes` are skipped and reported. The rest are attached.

Intake attaches nothing for a story whose runs did not all succeed, where a
side has no run, or where a matched artifact has expired. The refusal is
recorded under the story's evidence packet. While a run is still going, intake
waits and asks again for about thirty minutes. Intake never changes a story's
state or an epic's outcome. Running it again is safe: every delivery is a
no-op, and the re-exported packet keeps its revision.

A target that turns packets off, or declares no intake rules, ends its epics
exactly as before and never reaches intake.

### Back-fill stories landed earlier

Intake reaches epics that end after the worker runs this change. For stories
that landed before, back-fill them with:

```bash
ergane attestation intake specs/069-x \
  --root /secure/evidence \
  --target-repo /srv/factory/targets/library
```

The command reads the landing branch without fetching, runs intake for each
landed story of the spec, and prints one line per story. `--story` narrows it
to one story and can be repeated. `--target` records a target string other
than the repository's path, which is what an epic records by default. It fails
when any story was refused.

### Retention windows

Intake can attach only what the forge still keeps:

- A run's artifacts are kept for the forge's artifact retention period. Once
  one expires, a rule that matches it makes intake refuse that story, and a
  later back-fill cannot recover the file. Back-fill soon after landing.
- A run's verdict is read from the run's own record, not from an artifact, so
  it outlasts the run's artifacts. How long the forge keeps that record is the
  forge's to say; once it is gone, intake refuses that story as having no run.

Packet `retention` (`preserve`, or `days:<n>`) records how long a packet's
evidence is meant to be kept. It does not extend what the forge keeps.

## Spec rollup on landing

When the roadmap sees a spec land — its child finished and every story's
landing merged — and the target's manifest turned packets on for that
dispatch, the roadmap rolls the spec up once, in the same run. The rollup
reads the journal's launches, the story packets already on disk, and the
landing branch's history. It fetches nothing, and a target whose packets are
off gets nothing written.

The archive is written under the evidence root, at
`attestation/packets/<target>/<spec>/_spec/`, and is named by the digest of its
own bytes. Running the rollup again with the same evidence writes nothing new.

The rollup holds one revision of the spec: the newest, being the spec revision
of the epic run that recorded a launch most recently. Executions of an older
spec revision are listed in the manifest as excluded, and a story whose
launches all belong to them is reported missing, so the rollup says it is
incomplete rather than leaving the story out without a word.

A rollup that cannot be built — no journal, no launch for the spec — is
reported through the roadmap's failure channel. The landing itself stands.

To roll up any spec yourself, with the evidence root and the target clone:

```bash
ergane attestation rollup \
  --spec specs/069-x \
  --target-repo /srv/factory/targets/library \
  --root /secure/evidence
```

`--spec` takes the spec's folder, with or without the `specs/` prefix, and
builds the rollup's input from the evidence root; the command prints the
archive, its revision and whether it is complete. `--target` records a target
other than the repository's path. `--input` and `--spec` are alternatives:
exactly one is required.

## Story and spec rollup

`attestation show` selects an explicit subject and optional revision; ambiguity
is refused. JSON is the default rendering. Pass `--format text` on the same
`show` verb for plain-text readback. Readiness receipts are selected through the
same launch revision, canonical target, invocation, and delivery identity; an
absent receipt table or launch delivery identity is reported as unavailable and
is never initialized by a read. A malformed stored receipt refuses the read.
Readback is evidence, not authorization, and cached receipts do not authorize a
new action.

`attestation export` writes one story packet. A spec rollup is
built from explicit execution rows with pinned target, spec name, revision, and
fingerprint:

```bash
ergane attestation rollup \
  --input ./spec-executions.json \
  --output /secure/team-artifacts/spec-rollup.zip \
  --target team/repo \
  --spec-name spec \
  --spec-revision spec-rev-1 \
  --spec-fingerprint 0000000000000000000000000000000000000000000000000000000000000000
```

The rollup manifest names selected story revisions, selection policy,
predecessor content, included and excluded executions, and usage completeness.
When later UAT creates a successor story packet, refresh the rollup explicitly
and select the new revision. The old nested packet and its predecessor record
remain; they are not overwritten.

## Completeness, unknown values, and recovery

Attachment bytes are treated as opaque evidence. The packet reports their
digest and metadata; it does not interpret their contents or turn a claimed
status into an Ergane verdict. Usage evidence carries source-specific
completeness. Unknown token, request, cache, or spend fields stay unknown in
the rollup; they are never treated as zero. A missing packet or story revision
is a named gap, not invented evidence.

Lifecycle packets are collected while ephemeral evidence is still retained and
published after teardown and the terminal outcome. A failed publication remains
pending or failed. `attestation finalize --root /secure/evidence --packet-id
<id>` retries from that retained evidence. If pre-cleanup evidence is absent,
the packet names the irrecoverable gap rather than fabricating it.

## Privacy and offline verification

Packet directories are owner-only by default. Gate artifacts and attachments
are checked for containment, regular-file type, aliases, size, and digest.
Raw CLI transcripts and homes are excluded. Text rendering escapes active
markup and redacts obvious private paths and credentials; opaque evidence is
labeled opaque and is not redacted, so choose attachment contents deliberately.

Verify an archive offline, without extracting, executing, or contacting the
factory:

```bash
ergane attestation verify /secure/team-artifacts/US1-packet.zip --strict
```

Verification checks schema, names, bounds, required entries, per-entry SHA-256
digests, manifest digest, content digest, nested story packets, and completeness.
It does not certify the software or authenticate the producer.
