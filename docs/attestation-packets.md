# Attestation packet operations

An attestation packet is a private, immutable ZIP archive containing a
machine-readable `manifest.json`, a readable `report.md`, a digest of the
manifest, and exact retained report bytes under `attachments/`. Intake reads
CI runs, jobs and selected artifact files through the target's forge. The CLI
does not run report content, start an inbound listener, or upload anywhere.
Publication to your existing private CI artifact store is a
separate CI step that you configure.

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
accepted attachment. When the policy also declares [intake](#intake-after-landing)
rules and lists `integration`, both relationships that intake promises must be
covered: `branch` evidence alone does not stand in for the merge queue's
`merge_group` run, so an export made before the story lands is refused.
`max_attachment_bytes`
and `max_total_attachment_bytes` are finite bounds. `retention: preserve` is
the default. `days:<positive-integer>` is a note for the people who look after
the evidence: Ergane writes it on each attachment and never acts on it, so
nothing is deleted when the days have passed (D-135). Recovery reads retained
evidence; it does not rerun coding, judging, landing, or reports.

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

Targets opt in with an ordered list of artifact and member patterns:

```yaml
packet:
  enabled: true
  categories: [integration, code_quality, sbom]
  intake:
    - {artifact: attestation-rustfmt, files: "*.json", category: code_quality}
    - {artifact: "attestation-*", files: "*.json", category: integration}
    - {artifact: sbom, files: "*.cdx.json", category: sbom}
```

Each rule has exactly `artifact`, `files` and `category`, all non-blank strings.
Artifact names use case-sensitive shell globs; member paths use POSIX path
patterns. The first matching artifact rule wins. Categories must be supported
and, when `categories` is non-empty, selected there. Unmatched artifacts are
never downloaded. Links, paths outside the download folder and files larger
than `max_attachment_bytes` are skipped and reported.

At epic end, after every landing is terminal and before the epic packet is
exported, intake runs once for each merged story in graph order. It waits
about thirty minutes for unfinished CI runs. A missing side, failed run or
expired matched artifact refuses intake without attaching evidence. Failures
leave the story and epic outcomes unchanged. Targets with packets off or no
intake rules keep their existing completion path.

Run verdict documents are `integration` evidence when that category is selected.
Proposal evidence is labeled `branch`, using a tested merge revision from JSON
when present, otherwise `proposal-<number>-merge@<head>`; landing evidence is
`merge_group` at the landed revision. The subject uses its latest launch's spec
revision. Intake re-exports without strict completeness and records a successor
of the native story packet under the epic run's identity. Repeated deliveries
are no-ops and unchanged evidence returns the same packet revision.

Back-fill earlier landings with the Operator's forge credentials:

```bash
ergane attestation intake specs/069-x \
  --root /secure/evidence \
  --target-repo /srv/factory/targets/library
```

`--story US1` is repeatable. `--target` supplies the recorded journal target
when it differs from the resolved clone path. Intake reads the declared landing
branch without fetching git refs, prints one line per selected landed story,
and fails if any story is refused. Its CI reads and downloads use the forge.

Back-fill is bounded by the forge's run and artifact retention windows: on
GitHub, run logs and artifacts default to 90 days, with repository settings
allowing 1–90 days for public repositories and 1–400 days for private ones,
subject to organization policy. Per-artifact retention can be shorter; deleted
runs or expired artifacts cannot be recovered by this command. Run back-fill
while both sides' evidence still exists. The local `retention` setting changes
nothing in CI storage, and its `days:<n>` form is only a note (D-135).

## Export and publish

```bash
ergane attestation export \
  --root /secure/evidence \
  --subject team/repo:167/US1 \
  --output /secure/team-artifacts/US1-packet.zip \
  --policy ./ergane.yaml
```

With `require_complete: true`, a selected artifact or a required attachment that
is missing or oversize is refused before publication. You can also pass `--strict`
explicitly. The resulting archive has a stable content revision; a new
attachment creates a successor packet and leaves the previous archive bytes
unchanged.

### Gate artifacts

When the target's manifest declares `artifacts:`, a story packet carries the
files the gates produced, byte for byte, under `attachments/`: the ones the
finalized attempt's own verdict lists, or the newest verified attempt's when a
packet is made later by intake or by `export`. An `opaque` artifact is never
taken this way; name it with `--selector GATE:PATH:DISPATCH:CAPTURE`, which also
replaces the automatic selection with exactly what you name.

A gate keeps at most 64 KiB of one artifact, so a larger report is recorded as
`oversized` and its bytes are gone. An artifact that is missing, oversized or
unsafe stays listed under `completeness` as not included, and the export reports
`"complete": false`. Strict completeness is about what was asked for: it refuses
when an artifact you named with `--selector`, a category or relationship the
policy requires, or an attached report is absent. A gap in the automatic
selection carries `"required": false` and is refused neither by a strict export
nor by `attestation verify --strict`, for the packet or for a rollup that nests it.

The bytes are read from `artifacts/` beside the journal or under the factory
root the gates write to. The verdicts are read from `verification.db` beside the
journal, from `ERGANE_VERIFICATION_DB_PATH` or the worker's own default, or from
the factory root, whichever holds the story's newest run. When none does, the
packet lists the missing verdict as such a gap. An export made out of reach of
those stores keeps the artifacts that the story's newest packet already carries
from the same run.

Artifact bytes are never redacted, and the manifest labels them `unredacted`.
Declare a type other than `opaque` only for a report you are content to publish
as written: a coverage report can name absolute paths.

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
is refused, and the refusal lists every `--revision` value that would be
accepted: a launch's outcome, or the revision a judge evaluation tested. A
packet revision, which `attestation status` prints, is neither.
JSON is the default rendering. Pass `--format text` on the same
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
the rollup; they are never treated as zero. A gateway launch contributes one
usage record per request; a launch on a subscription contributes one in all,
with the tokens its runner reported and no price, so a rollup that includes one
lists its tokens and still reports incomplete totals. A missing packet or story revision
is a named gap, not invented evidence.

Lifecycle packets are collected while ephemeral evidence is still retained and
published after teardown and the terminal outcome. A failed publication remains
pending or failed. `attestation finalize --root /secure/evidence --packet-id
<id>` retries from that retained evidence. If pre-cleanup evidence is absent,
the packet names the irrecoverable gap rather than fabricating it.

## Privacy and offline verification

Packet directories are owner-only by default. Gate artifacts and attachments
are checked for containment, regular-file type, aliases, size, and digest.
Raw CLI transcripts and homes are excluded. A packet or rollup names a target
that is a checkout path by its folder name only, so `/srv/factory/targets/library`
appears as `library`; the commands above still take the full target. Archives
are immutable: one written before this rule still holds the full path, and so
does a rollup that nests it. Export the story again, and then the rollup, before
publishing either. Text rendering escapes active
markup and redacts obvious private paths and credentials in `report.md` only.
Nothing under `attachments/` is redacted, so choose its contents deliberately.

Verify an archive offline, without extracting, executing, or contacting the
factory:

```bash
ergane attestation verify /secure/team-artifacts/US1-packet.zip --strict
```

Verification checks schema, names, bounds, required entries, per-entry SHA-256
digests, manifest digest, content digest, nested story packets, and completeness.
It does not certify the software or authenticate the producer.
