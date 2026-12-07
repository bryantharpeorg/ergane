# Attestation packet operations

An attestation packet is a private, immutable ZIP archive containing a
machine-readable `manifest.json`, a readable `report.md`, a digest of the
manifest, and exact retained report bytes under `attachments/`. The local CLI
runs report content, starts an inbound listener, or uploads nowhere. It does
read a landed story's CI evidence: `attestation intake` asks the target's forge
for the runs that tested the change and for the artifacts a `packet.intake`
rule matches, through the forge and for nothing else. Publication to your
existing private CI artifact store is a separate CI step that you configure.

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

## Intake after landing

With packets on, a story's CI evidence can be collected by Ergane itself, with
no seat writing to the journal. Declare ordered `packet.intake` rules in the
target's manifest; each names one artifact, the files to take from it, and the
category to file them under:

```yaml
packet:
  enabled: true
  intake:
    - {artifact: attestation-rustfmt, files: "*.json", category: code_quality}
    - {artifact: "attestation-*", files: "*.json", category: integration}
    - {artifact: sbom, files: "*.cdx.json", category: sbom}
```

A rule is exactly those three keys, each a non-blank string, and its category
must be one Ergane knows and, when `categories` is set, one the packet selects.
The first rule whose `artifact` matches an artifact owns it; an artifact no
rule matches is never downloaded.

Intake runs for each story that ends `MERGED` when its epic ends, before the
epic packet, and never for a killed epic. For every run that tested the landed
change on its proposal and on its landing it attaches:

- the run's verdict, as `integration`;
- the files of a matched artifact whose path matches the rule's `files`, under
  the rule's category.

A run that is still going makes intake retry for about thirty minutes. A story
whose runs did not all succeed, whose change cannot be found on both sides, or
whose matched artifact has expired is refused and nothing is attached for it.
A file that is a link, that resolves outside its download folder, or that is
larger than `max_attachment_bytes` is skipped and reported. Intake then exports
a successor of the story's packet; repeating it changes nothing.

Back-fill stories landed before intake was deployed, or a killed epic's merged
stories, with the same run:

```bash
ergane attestation intake specs/069-x --root /secure/evidence --target-repo /srv/target [--target TARGET] [--story us3]
```

It reads the target's landing branch without fetching and prints one line per
landed story; it fails when any story was refused. `--target` is the target
string the journal recorded; it defaults to the resolved `--target-repo`.

Intake can only read what the forge still keeps. Plate-solver's CI keeps its
quality report for 30 days and its other artifacts for 90, so back-fill a
story within those windows of its landing; after them intake refuses it.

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
