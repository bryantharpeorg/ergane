# `ergane attestation`

Inspect retained audit evidence and produce portable packets. These commands
operate on local stores and files; they do not start a factory or fetch evidence
from a network service. A packet records what was observed and claimed. It does
not turn an attachment or successful archive check into a release approval.

| Verb | Result | Effects |
| --- | --- | --- |
| `show` | subject evidence as JSON, or readiness receipts as text | reads retained evidence |
| `status` | JSON packet records for a target and epic | reads the packet journal |
| `attach` | JSON attachment record | writes attachment bytes and metadata to the journal |
| `export` | JSON archive result | writes a ZIP packet |
| `verify` | JSON verified manifest | reads the archive without extracting it |
| `rollup` | JSON archive and resolved spec summary | reads explicit input and writes a ZIP rollup |
| `finalize` | JSON packet record | retries local packet finalization and updates retained state |

Every option and parser default is in the generated
[argument reference](options.md#ergane-attestation). There is no implicit root:
verbs reading a store require `--root`, the directory holding `attestation.db`
and the retained evidence. Subjects and revisions must come from actual records,
not guessed names. A subject uses `TARGET:EPIC/NODE` spelling, with `_epic`
for an epic-level subject where one is recorded.

## Read and verify

```bash
ergane attestation show --root /path/to/evidence --subject SUBJECT
ergane attestation show --root /path/to/evidence --subject SUBJECT --format text
ergane attestation status --root /path/to/evidence --target TARGET --epic EPIC
ergane attestation verify /path/to/packet.zip --strict
```

`show --revision REVISION` selects a retained subject revision. Default output
is JSON; `--format text` renders only readiness receipts, including why they
are unavailable. `status` filters packet rows by exact target and epic.

`verify` accepts an individual packet or spec rollup. It checks structure,
member paths and digests without extraction. `--strict` also requires complete
admissible evidence. A rejected archive exits 1. Integrity verification does
not rerun tests, authenticate a producer's claim, or establish production fitness.

## Attach team evidence

`attach` requires `--root`, `--policy` (a complete Ergane manifest), `--subject`,
`--subject-revision`, `--tested-revision`, `--run-id`, `--delivery-id`,
`--producer`, `--submitter`, `--claimed-status`, `--content-digest`, `--category`,
`--relationship`, and `--file`. The digest is the lowercase SHA-256 of the exact
file bytes. Producer and submitter are recorded identities; claimed status is
an explicit claim, not an independently executed test.

Categories are `integration`, `uat`, `security`, `code_quality`, `sbom`, and
`coverage`. Relationships are `branch`, `merge_group`, `landed`, `post_landing`.
Branch/merge-group records require `--attempted-revision` and a distinct tested
revision. Landed/post-landing records require `--landed-revision`. The declared
packet policy constrains categories and attachment sizes. Review report bytes
for secrets before attaching or sharing them.

## Export and roll up

`export` requires `--root`, `--subject` and `--output`. Repeat
`--selector GATE:PATH:DISPATCH:CAPTURE` to select particular retained gate
artifacts. `--policy` reads packet completeness/category requirements from a
manifest; `require_complete` enables strict export even without `--strict`.
An incomplete export is evidence of missing inputs, not permission to substitute
another revision's results. Preserve the printed completeness/digest metadata
with the archive.

`rollup` requires `--input`, `--output`, `--target`, `--spec-name`,
`--spec-revision`, and `--spec-fingerprint`. Its JSON input contains an
`executions` list. Each execution supplies its spec identity, story revision
records and usage records. Repeat `--selection NODE=REVISION` to resolve story
content explicitly; conflicting content requires a selection. Packet bytes in
story records use `packet_base64`; declared digests are checked. The resolver
keeps selected content, predecessor content and execution usage distinct.
See [the input types](../../factory/attestation/rollup.py) and
[evidence guide](../data-and-evidence.md) before constructing a rollup.

## Finalize retained evidence

`finalize --root ROOT --packet-id ID` retries the recorded packet's finalization.
A completed packet, or an epic-level row, is printed unchanged. Missing ids
refuse. A finalization failure can be recorded and printed with exit 0; inspect
the returned `status` and error, not only the process exit code. This is a local
repair action; it does not rerun a build or recover
unrecorded evidence. Keep the store and archives together until their retention
and export requirements are satisfied.

See [packet policy](../configuration.md#packet-policy) for configuration and
[operations](../operations.md) for the distinction between observation and repair.
