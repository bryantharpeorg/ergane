# Documentation audit and maintenance

This refresh reviews development source **`91213ff31f055e04372cbd5d7c43786312b3637a`**
on **26 September 2026**. The source revision is the implementation baseline,
not a claim about a deployed worker or the contents of the v0.6.0 package.
[Release notes](releases/README.md) own published support.

## What was audited

The baseline has 1,031 tracked Markdown, text, and HTML paths. The
[per-document inventory](audit/inventory.json) adds the new guides, license,
and source documentation surfaces. Structured contracts, compiled graphs, SQL
schemas, raw qualification evidence, visual sources and compatibility aliases
are also indexed. Each document record carries its classification,
audience, authority, source revision, canonical source, issue references,
missing-coverage disposition, intended action, and validation scope.
The [coverage matrix](audit/coverage.json) maps user capabilities to canonical
guides and records the issues addressed or retained. The
[history index](history.md) makes dated evidence and proposals discoverable.

This is an exhaustive path and structural inventory, with source-based semantic
review of current guidance and supported integration contracts. It does not
claim to re-run every historical experiment or revalidate every line of a landed
spec. Historical evidence, proposals, deliberate negative fixtures, and active
instructions are classified and retained under their own authority.

The [local-draft inventory](audit/local-drafts.json) is separate. It records
paths and fingerprints, not private document bodies. The pinned engineering
overview and its assets were reviewed and incorporated; other local drafts were
preserved in their original checkout. Generated worktrees, caches and runtime
state are outside the documentation corpus.

Source documentation includes module/class/function docstrings, manifest and
persona comments, script guides, workflow configuration, and confinement
artifacts. The inventory enumerates their files and documented symbols. Public
integration contracts are explained in [extensions](extensions.md); a documented
internal Python symbol is not automatically a supported external API.

## Corrections and missing coverage

| Area | Result |
| --- | --- |
| Entry and navigation | README, audience paths, support matrix, and current/history separation; previously isolated readiness, CI, evidence, and client guides are linked. |
| Architecture | Four workflow types, concurrency, runner/route/backend separation, sandbox limits, current verification/landing behavior, versioned workers, and state ownership. |
| Commands | Full generated parser reference; new skills/attestation pages; missing why/ingest sections; corrected reset, kill, init/onboard, environment, and derive output effects. |
| Configuration | Loadable examples and source-based host, persona, manifest, path, policy, readiness, and supervision reference. |
| Authoring and operation | Worked spec trio, refinement guidance, inspection/recovery procedures, identity/evidence/retention guide. |
| Development and releases | Offline/live testing boundaries, adapter contracts, packaging and actual publication behavior, qualification/upgrade limits. |
| Visuals | Reviewed Markdown, editable figures and renderer, portable HTML, shared date/revision metadata, and generated-source drift checks. |
| Governance | Concrete proposed amendments, kept separate from the active constitution, operator instructions, skills, and templates. |

Every registered issue has a disposition in the coverage matrix. “Corrected”
means corrected in documentation; it does not imply a runtime implementation was
changed. Unchanged current pages were reviewed and linked where their account of
the selected source remained useful. There is no requirement to manufacture a
textual edit in an already-correct file.

## Remaining limits and separately scoped work

- **Findings reads can write.** `findings list` passes through a writable store
  wrapper that can initialize storage and reconcile promoted findings. Its
  reference now says so. A strictly read-only implementation remains a product
  change; no live findings commands or ledger applications were used in this audit.
- **Environment diagnostics are partial.** `env` is a fixed subset with legacy
  labels, not a generated inventory of every consumed variable. The reference
  documents that boundary instead of promising complete diagnostics.
- **Machine-output contracts vary.** Missing-state paths in build-attempt and
  roadmap JSON output can emit prose. Direct usage can report unavailable
  measurement with exit 0, and attestation finalization can return a failed
  status with exit 0. The noun guides document these cases; harmonizing the
  implementation is separate work.
- **Legacy gate helper.** `scripts/gate-commit` still reads `factory.yaml`
  directly. With both manifests present, its command can differ from the active
  `ergane.yaml` gates. [Hook documentation](../scripts/hooks/README.md) explains
  the limitation. No helper/runtime correction is hidden in this refresh.
- **Normative and descriptive conflicts.** The constitution retains old
  environment, attribution and judge-evidence statements alongside later narrow
  exceptions. [Proposed amendments](instruction-amendments.md) identify exact
  changes and preserve the existing policy until separately reviewed.
- **Source comments can lag executable behavior.** For example, the control-plane
  comment says direct mode is refused, while `_read_llm` accepts it. Guides follow
  the loader and distinguish schema acceptance from execution qualification.
  Source-comment corrections that touch worker-loaded files remain separately
  identified rather than changing production code here.
- **Persona registry replay depends on external bytes.** `_read_registry` runs
  inside workflow code while constructing the per-run snapshot. The same read
  can repeat during replay. Guides now distinguish normal snapshot use from
  replay safety; a worker code pin does not freeze the selected registry file.
  Moving the read behind a recorded activity is separate implementation work.
- **Restore and container qualification are incomplete.** No whole-host recovery
  guarantee or 0.6.0 container lifecycle is established by these docs. Data
  ownership and backup requirements are documented without inventing a tested
  restore procedure.
- **One baseline spec lacks companion files.** Budget-enforcement spec 004 is
  declared deferred and has no plan/tasks. Preserve that explicit deferral;
  finish the trio only if the work is reactivated. The inventory records this
  without creating new implementation scope or changing readiness.
- **External documentation ownership.** Dashboard implementation belongs to its
  own repository. External source links are retained; this change does not
  claim to update that application's manual or validate remote URLs by network.
- **Live procedures were not exercised.** Dispatch, provider calls, deployment,
  backups/restores, upgrades, integration with real forges, and publication need
  their own qualification. Parser acceptance is not a successful live run.

## Validation

[Validation evidence](audit/validation.json) records the checks run for this
working tree: **477 tests passed**, with zero audit errors across **52 current
guides and 59 complete fenced CLI examples**. The inventory includes **1,049
documents, 248 source documentation files, and 169 structured assets/aliases**.
CLI and overview generation checks also pass. The documentation suite checks:

- Each discovered CLI noun has a guide and navigation entry; generated tables
  match every parser node, option, choice, default and mutual-exclusion group.
- Current local links, headings and images resolve. Historical reports and
  intentionally invalid fixtures are outside current-behavior checks.
- Complete fenced Ergane examples parse, including path arguments, values and
  multiline commands. Shell redirections/pipelines are not passed to argparse;
  no example handler is executed. Existing page guards continue to cover their
  inline-command contracts. This is not a general shell-program verifier.
- The four complete configuration examples load through actual parsers. The
  complete spec trio passes validation in a temporary Git target.
- The portable overview's inputs and output match their hashes, generated HTML
  is current, runtime assets are embedded, and HTML IDs are unique.
- Existing README/setup, operator instructions, on-ramp, gateway, client workflow,
  release, and applicable packaged-skill guards remain intact.

The check tooling does not fetch, load the operator's environment helper, open
production stores, or execute command handlers. Normal test fixtures can write
isolated temporary files and Git history.

## Maintain the audit

From the repository root, after editing the canonical pages:

```bash
uv run python scripts/docs_cli_reference.py --check
uv run python scripts/docs_audit.py
uv run pytest -q tests/test_documentation_reference.py
```

Regenerate the command reference with `python scripts/docs_cli_reference.py`.
Regenerate the inventory and history index with
`python scripts/docs_audit.py --write`. The optional `--draft-root` reads local
untracked document metadata from a separately named checkout; omit it to retain
the recorded draft snapshot. Neither mode alters standards or runtime state.

Update the source revision and capability/issue mapping in the coverage file
when undertaking a new source review. Refresh claims before changing the date;
a new date or hash alone is not verification. Re-render visuals through their
[editing instructions](engineering-overview/README.md). Add new current guides
to the coverage file so the link and command checks include them.
