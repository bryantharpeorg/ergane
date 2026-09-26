# CLI arguments and defaults

Generated from the current `ergane` parser by
[`scripts/docs_cli_reference.py`](../../scripts/docs_cli_reference.py).
Do not edit this page by hand. Run `python scripts/docs_cli_reference.py`
to regenerate, or add `--check` to detect drift without writing.

The tables cover every parser node, positional argument and option.
Defaults are parser defaults: **unset** can trigger configuration or
environment resolution in a handler. The [noun guides](README.md) explain
those effective defaults, output and side effects. Global options precede
the noun. `-h`/`--help` prints help and exits at every level.

Generation imports the parser; it never invokes command handlers, services
or subprocesses. Mutually exclusive options are identified below.

## `ergane`

The operator's front door to the Ergane factory.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--debug` | switch | `False` | print full tracebacks for unexpected errors |
| `--version` | switch | `False` | print version, revision and endpoints without dialing them |

Subcommands: `install`, `skills`, `worker`, `engine`, `uninstall`, `init`, `spec`, `status`, `build`, `escalations`, `answer`, `doctor`, `findings`, `usage`, `repo`, `attestation`, `roadmap`, `env`, `completion`.

## `ergane install`

Interview the operator for the five control-plane subsystems, write ~/.config/ergane/config.toml, and verify what was written. Re-running loads the existing file as defaults.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--verify` | switch | `False` | skip the interview: probe the declared subsystems and report one finding per check |
| `--engine` | container, systemd, none | unset | where the engine runs, instead of being asked: `container` (the engine container), `systemd` (today's path) or `none` (configure only); refused beside --non-interactive and --from-file, which configure only and never reach an engine step |
| `--requirements` | switch | `False` | print the model aliases and key-management endpoints the gateway must serve |
| `--scan` | switch | `False` | read-only discovery: list reachable LLM endpoints and their capabilities |
| `--address` | URL | unset | probe this address instead of the default loopback candidates |
| `--from-file` | PATH | unset | read interview answers from a TOML file instead of stdin; documented defaults fill omitted fields, and fields with no safe default cause a refusal |
| `--non-interactive` | switch | `False` | use documented defaults for every question; fields with no safe default cause a refusal |
| `--lock-timeout` | SECONDS | `30.0` | how long to wait for another `ergane install` to release the config lock before refusing (default: 30) |
| `--target-repo` | PATH | unset | path to the repository the closing demonstration will scaffold against; optional, and only used by the interactive path |


## `ergane skills`

Install the packaged canonical skill tree into the declared operator home, create compatibility aliases, or report filesystem status. Existing paths are preserved and reported; install is the only mutation.

Subcommands: `install`, `status`.

## `ergane skills install`


## `ergane skills status`


## `ergane worker`

Generate systemd user units for the worker and the notify bridge, inside a memory- and task-bounded slice that takes their whole process tree down with them, plus a probe timer that reports degradation out of band and reaps orphaned test servers. Uninstall removes exactly what install wrote.

Subcommands: `install`, `uninstall`, `deploy`, `migrate`.

## `ergane worker install`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--env-command` | ENV_COMMAND | unset | a command emitting `export NAME=value` lines, evaluated at unit start; use it to keep credentials out of the unit files |


## `ergane worker uninstall`


## `ergane worker deploy`

Freeze a commit into a checkout of its own outside this one, give it its own environment, start it as a versioned worker unit beside whatever is running, and make it current. Nothing is restarted, so every attempt in flight finishes on the version it started with.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `revision` | REVISION (optional) | unset | the commit to deploy — sha, tag or branch. Defaults to HEAD, and is refused while the tree is dirty: a deploy ships commits |


## `ergane worker migrate`

Remove `ergane-worker.service`, the in-place-restart worker unit installs before this one wrote. Refused while any epic that predates versioning is still open: stopping that unit takes the agents it is running with it, and whatever survives is adopted onto whichever version is current at its next workflow task, which is not the code it started with. Removes the file only while it still matches what install wrote.


## `ergane engine`

Commands for the container-tier engine. `upgrade` drains the running engine, starts the pinned CLI image, verifies through it, and reaps images older than the previous version.

Subcommands: `upgrade`.

## `ergane engine upgrade`

Stop the running engine container, start the image that matches this CLI version, run the install --verify battery through it, and remove local images older than the previous version. Refused while any epic is in flight unless `--force` is passed, because stopping the engine mid-epic strands the attempt it is running.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--force` | switch | `False` | proceed even when an epic is in flight |


## `ergane uninstall`

Perform teardown in the declared order — pause dispatch, forget repositories, stop the engine container, stop and remove units, clear state, account for the git refs — naming each step as it completes. A step with nothing to do says so; a step that refuses stops the verb before the next one acts. The control-plane config and the secrets beside it are kept on every path, and every surviving path is named as plainly as every removed one.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--check` | switch | `False` | print the plan a real run would follow and exit; writes, removes, stops and signals nothing |
| `--purge` | switch | `False` | also empty Ergane's state home, lock-file siblings included, and whatever else the engine container's project directory holds; the control-plane config and the secrets beside it are kept either way |
| `--scrub-refs` | switch | `False` | also remove the factory/<epic>/<node> branches and the refs under refs/salvage/ that teardown otherwise only counts and names |


## `ergane init`

Interview the operator and write the Ergane declarations (ergane.yaml, .gitignore entry, .ergane/) into the repo. Commits nothing.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `path` | PATH (optional) | `.` | path inside the repository to initialise (default: current directory) |
| `--check` | switch | `False` | judge this repository's readiness and exit; writes nothing |
| `--wire` | switch | `False` | also wire the repo's GitHub side to match the declarations: enable the merge queue on the declared landing branch, require one check per declared gate, and scaffold the workflow that produces them |
| `--non-interactive` | switch | `False` | use documented defaults for every question; fields with no safe default cause a refusal |


## `ergane spec`

Subcommands: `list`, `validate`, `derive`, `new`, `landed`.

## `ergane spec list`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT (optional) | `specs` | the specs root to scan (default: specs) |
| `--json` | switch | `False` | print the roadmap and readiness documents instead of the table |


## `ergane spec validate`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `spec_dir` | SPEC_DIR | required | the feature directory holding spec.md |
| `--target-repo` | TARGET_REPO | `/srv/factory/targets/short-links` | worker-host path to the target repo (default: /srv/factory/targets/short-links) |
| `--specs-root` | SPECS_ROOT | `specs` | where the worker finds feature specs (default: specs) |
| `--json` | switch | `False` | print a JSON report instead of the human summary |


## `ergane spec derive`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `spec_dir` | SPEC_DIR | required | the feature directory holding spec.md |
| `--target-repo` | TARGET_REPO | required | worker-host path to the repository the epic builds in |
| `--specs-root` | SPECS_ROOT | `specs` | where the worker finds feature specs (default: specs) |
| `-o, --output` | OUTPUT | unset | write the artifact here instead of <spec-dir>/workgraph.json |
| `--delta` | switch | `False` | derive only the work that remains against the landed baseline |
| `--json` | switch | `False` | print the compiled graph as JSON instead of the artifact path |


## `ergane spec new`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `slug` | SLUG | required | the feature slug for the new spec |
| `--target-repo` | TARGET_REPO | required | worker-host path to the repository the epic builds in |
| `--specs-root` | SPECS_ROOT | `specs` | where the new spec directory is created (default: specs) |
| `--title` | TITLE | unset | human-readable title for the worked story (default: the slug) |
| `--fixes` | FIXES (repeatable) | `[]` | finding key the spec fixes (repeatable; default: none) |


## `ergane spec landed`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `spec_dir` | SPEC_DIR | required | the feature directory holding spec.md |
| `--default-branch` | DEFAULT_BRANCH | unset | default branch to scan for landing attributions (default: read from manifest, else main) |
| `--json` | switch | `False` | print the landed facts as JSON instead of the human view |


## `ergane status`

The morning question in one screen: the roadmap's disposition, every running epic with its stories, the ready queue with its blockers, the drafts, and each epic's measured attempt wall-times. Reads only; writes, signals and creates nothing.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT (optional) | `specs` | the specs root to read (default: specs) |
| `--json` | switch | `False` | print the whole floor as one document instead of the five sections |


## `ergane build`

Start an epic, read its state, and send workflow signals.

Subcommands: `start`, `ship`, `status`, `credential-status`, `pause`, `resume`, `kill`, `answer`, `resolve`, `reset`, `salvage`, `attempts`, `why`, `complete-node-externally`, `external-completion-count`.

## `ergane build start`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `graph` | GRAPH | required | path to a compiled workgraph.json |
| `--max-concurrent-nodes` | MAX_CONCURRENT_NODES | `1` | how many ready nodes the scheduler may have in flight at once (default: 1) |
| `--promotion-persona` | PERSONA | unset | persona a node is promoted to once its ordinary attempts are spent (default: whatever the target repo's manifest declares, else no promotion rung) |
| `--merge-method` | METHOD | unset | how a passing node's pull request lands (merge, rebase, squash; default: squash) |
| `--landing-poll-interval-s` | SECONDS | unset | how often a landing in the queue is polled (default: 60) |
| `--stall-after-s` | SECONDS | unset | how long a landing may sit queued and unanswered before it classifies as stalled (default: 7200) |
| `--max-recovery-cycles` | N | unset | how many times a rejected landing may be recovered before the node escalates (default: 1) |
| `--max-free-rebases` | N | unset | how many times a landing rejected for a moved base may be rebased and requeued for free (default: 3) |
| `--halt-after-pass` | switch | unset | stop a passing node at PASSED and do not attempt to land; useful for demos and dry runs |


## `ergane build ship`

Run `spec validate` and `spec derive` for one spec, print a summary of the compiled graph, then pause for confirmation before dispatching the epic. With --yes the pause is skipped.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `spec_dir` | SPEC_DIR | required | the feature directory holding spec.md |
| `--target-repo` | TARGET_REPO | required | worker-host path to the repository the epic builds in |
| `--specs-root` | SPECS_ROOT | `specs` | where the worker finds feature specs (default: specs) |
| `-o, --output` | OUTPUT | unset | write the artifact here instead of <spec-dir>/workgraph.json |
| `--delta` | switch | `False` | derive only the work that remains against the landed baseline |
| `--json` | switch | `False` | emit validate/derive output as JSON instead of human prose |
| `--max-concurrent-nodes` | MAX_CONCURRENT_NODES | `1` | how many ready nodes the scheduler may have in flight at once (default: 1) |
| `--promotion-persona` | PERSONA | unset | persona a node is promoted to once its ordinary attempts are spent (default: whatever the target repo's manifest declares, else no promotion rung) |
| `--merge-method` | METHOD | unset | how a passing node's pull request lands (merge, rebase, squash; default: squash) |
| `--landing-poll-interval-s` | SECONDS | unset | how often a landing in the queue is polled (default: 60) |
| `--stall-after-s` | SECONDS | unset | how long a landing may sit queued and unanswered before it classifies as stalled (default: 7200) |
| `--max-recovery-cycles` | N | unset | how many times a rejected landing may be recovered before the node escalates (default: 1) |
| `--max-free-rebases` | N | unset | how many times a landing rejected for a moved base may be rebased and requeued for free (default: 3) |
| `--halt-after-pass` | switch | unset | stop a passing node at PASSED and do not attempt to land; useful for demos and dry runs |
| `--yes` | switch | `False` | skip the interactive confirmation |


## `ergane build status`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `--json` | switch | `False` | print the query result verbatim instead of the human view |


## `ergane build credential-status`

With no selector this is the backward-compatible Claude/subscription status. --runner and --route select an explicit effective route.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--runner` | claude, codex, gateway, none | unset | the runner whose credential readiness to report |
| `--route` | subscription, gateway | unset | the effective route to report (default depends on --runner) |
| `--json` | switch | `False` | emit the status as JSON instead of the human view |


## `ergane build pause`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |


## `ergane build resume`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |


## `ergane build kill`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `--yes` | switch | `False` | skip the interactive confirmation |


## `ergane build answer`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `question_id` | QUESTION_ID (optional) | unset | the question id to answer; omit to list pending questions |
| `text` | TEXT (optional) | unset | the answer text; required when question_id is given |


## `ergane build resolve`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `escalation_id` | ESCALATION_ID (optional) | unset | the escalation id to resolve; omit to list pending escalations |
| `choice` | CHOICE (optional) | unset | the choice to record; required when escalation_id is given |


## `ergane build reset`

Keyed by the epic id, like every other verb that acts on an epic already started. The compiled workgraph.json is resolved from <specs-root>/<epic-id>/workgraph.json rather than read off the workflow, because it cannot be read off the workflow: describe() exposes no input, start sets no memo, and history is gone past retention by the time a reset is wanted. A path to a compiled workgraph.json is still accepted and still means what it did.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name); a path to a compiled workgraph.json is still accepted |
| `--specs-root` | SPECS_ROOT | `specs` | where this epic's compiled graph lives (default: specs) |


## `ergane build salvage`

Read-only. For every node of a compiled graph, report the node's branch and tip, every per-attempt salvage ref (refs/salvage/<epic>/<node>/attempt-<n>-<sha12>), and whether the branch exists off this machine. Needs no Temporal server, which is the point: a terminated epic's workflow is usually gone by the time anyone asks.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `graph` | GRAPH | required | path to a compiled workgraph.json |


## `ergane build attempts`

Read-only. One line per recorded verification: the node, the attempt, the verdict, and how much of the diff the judge was actually shown — abridged with its numbers, whole, or not recorded for rows written before the factory measured it. Reads the evidence store, so it needs no Temporal server: the row outlives the workflow, and the question is usually asked after the execution has aged out.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `--json` | switch | `False` | print the typed verification rows as JSON |


## `ergane build why`

Read-only. For one node — or every terminal node of the epic — print the last verdict, the failing gate with a bounded tail of its output, the judge's feedback where one exists, the queue outcomes the landing recorded, the transcript directory of the latest attempt (composed, never read), and the terminal reason. Joins the verification store with the live epic_status query; the ending is available only while the execution is.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `node_id` | NODE_ID (optional) | unset | the node to explain; omit to report every terminal node of the epic |


## `ergane build complete-node-externally`

Signal that the operator has finished a stuck node by hand. The branch becomes the node's result; the provenance string is recorded in the verification store.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `epic_id` | EPIC_ID | required | the epic id (the spec directory's name) |
| `node_id` | NODE_ID | required | the user-story id the signal is for |
| `branch` | BRANCH | required | the branch the operator's work is on |
| `--provenance` | PROVENANCE | required | who completed the work and how (e.g. 'operator:manual-2026-08-17') |


## `ergane build external-completion-count`

Read the durable count of accepted external completions. Reports the total, the per-spec breakdown, and states that the target is zero. A store that has never recorded a use answers 0 explicitly, not as an empty table.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--json` | switch | `False` | emit the count as JSON |


## `ergane escalations`

Read the escalations a human still has to answer, sourced from the workflows holding them open rather than from the store.

Subcommands: `list`.

## `ergane escalations list`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--json` | switch | `False` | print the escalations as JSON instead of the human view |


## `ergane answer`

Answer a question the factory asked, over any transport; the correlation id is the one the delivery carried. To resolve an escalation — a fixed choice rather than free text — use `ergane build resolve` instead.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `correlation_id` | CORRELATION_ID | required | the id the delivery quoted |
| `text` | TEXT | required | the answer, carried into the next attempt verbatim |
| `--as` | IDENTITY | `unknown` | who is answering, spelled as escalation.authorized_responders spells them; only needed where that list is configured |


## `ergane doctor`

Run every registered probe and file any findings.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |


## `ergane findings`

Report, list, resolve, or promote findings.

Subcommands: `list`, `report`, `resolve`, `promote`, `triage`, `ingest`.

## `ergane findings list`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--severity` | critical, warning, info | unset | filter by severity |
| `--status` | open, promoted, resolved, regressed | unset | filter by status |
| `--json` | switch | `False` | emit JSON |


## `ergane findings report`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--key` | KEY | unset | category/slug identity |
| `--category` | CATEGORY | unset | finding category |
| `--severity` | critical, warning, info | unset | critical\|warning\|info |
| `--summary` | SUMMARY | unset | short description |
| `--refs` | REFS (one or more) | `[]` | file:line reference strings |
| `--notes` | NOTES | unset | extra evidence |
| `--source` | SOURCE | `operator` | reporter source |
| `--batch` | FILE | unset | ingest findings from a JSON batch file (all-or-nothing) |


## `ergane findings resolve`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--key` | KEY | required | finding to resolve |
| `--reason` | REASON | required | why it is resolved |


## `ergane findings promote`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--slug` | SLUG | required | target spec directory name |
| `--keys` | KEYS (one or more) | `[]` | finding keys to promote |
| `--specs-root` | SPECS_ROOT | required | parent directory where the spec directory will be created |
| `--target-repo` | TARGET_REPO | required | target repo path recorded in the compiled workgraph |


## `ergane findings triage`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--specs-root` | SPECS_ROOT | `specs` | the specs corpus to read state and 'fixes:' from (default: specs) |
| `--cold-days` | COLD_DAYS | `14` | a finding seen once and untouched for longer is cold (default: 14) |
| `--json` | switch | `False` | emit JSON |
| `--apply` | switch | `False` | enact the classification: close what a landed spec declared fixed, fold the fragmented classes, annotate the rest |


## `ergane findings ingest`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | unset | path to the findings store (default: resolved runtime root / doctor.db) |
| `--batch` | FILE | required | historical findings JSON batch file |
| `--rehearsal-db` | FILE | unset | destination for the sanitized analysis-only rehearsal |
| `--apply` | switch | `False` | record historical observations in the declared findings store |


## `ergane usage`

Render one rollup from the ledger without writing to it.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--db` | DB | `.factory/ledger.db` | ledger file (default: $ERGANE_LEDGER_PATH or .factory/ledger.db) |
| `--by` | persona, epic, spec-ref, attempt, node | required | rollup dimension |
| `--epic` | EPIC | unset | restrict to one epic |
| `--since` | YYYY-MM-DD | unset | only attempts torn down on or after this day (UTC) |
| `--json` | switch | `False` | emit the machine-readable document instead of the table |


## `ergane repo`

Validate a target repository and manage its runtime state.

Subcommands: `onboard`, `migrate-runtime-root`, `list`, `rebuild`, `forget`.

## `ergane repo onboard`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `target_repo` | TARGET_REPO | required | path to the target repository |
| `--json` | switch | `False` | emit the machine-readable profile |


## `ergane repo migrate-runtime-root`

Move the worker-host runtime root from the legacy .factory/ name to .ergane/. Refuses when any epic is running.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--yes` | switch | `False` | perform the move without prompting (default is a dry run) |


## `ergane repo list`

Render the repo registry: one line per entry with the current status of its committed manifest (valid, invalid or missing).


## `ergane repo rebuild`

The registry is a cache. Rebuilding adopts the repository paths given, prunes entries whose repositories are gone, and leaves live entries untouched. Safe to run at any time.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `repo_path` | REPO_PATH (zero or more) | unset | repository paths to adopt (each must carry a committed manifest) |
| `--lock-timeout` | SECONDS | `30.0` | how long to wait for another writer to release the registry lock before refusing (default: 30) |


## `ergane repo forget`

Delete the repository's roadmap schedule from the control plane and remove its registry entry. The repository's own files - the manifest, the .gitignore line and .ergane/ - are left exactly as they are; removing them is the operator's git work.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `slug` | SLUG | required | the slug the repository is registered under |
| `--clean-runtime` | switch | `False` | also empty the repository's runtime root, once no epic is running; the directory itself stays, because the repo still ignores it |
| `--export` | DIR | unset | first write this repository's engine-side records - findings, usage, escalations - into DIR as one JSONL file per store plus a markdown digest; DIR must lie outside the runtime root |
| `--lock-timeout` | SECONDS | `30.0` | how long to wait for another writer to release the registry lock before refusing (default: 30) |


## `ergane attestation`

Read retained evidence without starting a factory or opening the network.

Subcommands: `show`, `attach`, `export`, `verify`, `status`, `rollup`, `finalize`.

## `ergane attestation show`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--root` | ROOT | required |  |
| `--subject` | SUBJECT | required |  |
| `--revision` | REVISION | unset |  |
| `--format` | json, text | `json` |  |


## `ergane attestation attach`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--root` | ROOT | required |  |
| `--policy` | POLICY | required |  |
| `--subject` | SUBJECT | required |  |
| `--subject-revision` | SUBJECT_REVISION | required |  |
| `--tested-revision` | TESTED_REVISION | required |  |
| `--run-id` | RUN_ID | required |  |
| `--delivery-id` | DELIVERY_ID | required |  |
| `--producer` | PRODUCER | required |  |
| `--submitter` | SUBMITTER | required |  |
| `--claimed-status` | CLAIMED_STATUS | required |  |
| `--content-digest` | CONTENT_DIGEST | required |  |
| `--category` | CATEGORY | required |  |
| `--relationship` | RELATIONSHIP | required |  |
| `--attempted-revision` | ATTEMPTED_REVISION | unset |  |
| `--landed-revision` | LANDED_REVISION | unset |  |
| `--file` | FILE | required |  |


## `ergane attestation export`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--root` | ROOT | required |  |
| `--subject` | SUBJECT | required |  |
| `--output` | OUTPUT | required |  |
| `--selector` | GATE:PATH:DISPATCH:CAPTURE (repeatable) | `[]` |  |
| `--strict` | switch | `False` |  |
| `--policy` | POLICY | unset |  |


## `ergane attestation verify`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `archive` | ARCHIVE | required |  |
| `--strict` | switch | `False` |  |


## `ergane attestation status`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--root` | ROOT | required |  |
| `--target` | TARGET | required |  |
| `--epic` | EPIC | required |  |


## `ergane attestation rollup`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--input` | INPUT | required |  |
| `--output` | OUTPUT | required |  |
| `--target` | TARGET | required |  |
| `--spec-name` | SPEC_NAME | required |  |
| `--spec-revision` | SPEC_REVISION | required |  |
| `--spec-fingerprint` | SPEC_FINGERPRINT | required |  |
| `--selection` | SELECTION (repeatable) | `[]` |  |


## `ergane attestation finalize`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--root` | ROOT | required |  |
| `--packet-id` | PACKET_ID | required |  |


## `ergane roadmap`

Start, signal, and query a roadmap over a specs corpus.

Subcommands: `start`, `pause`, `resume`, `status`, `promote`, `unpark`.

## `ergane roadmap start`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |
| `--target-repo` | TARGET_REPO | required | worker-host path to the target repo clone |
| `--proxy-url` | PROXY_URL | `` | proxy URL for child epic keys (default: $LITELLM_PROXY_URL, else the control-plane config) |
| `--max-concurrent-epics` | MAX_CONCURRENT_EPICS | `1` | concurrent child epics (default: 1) |
| `--max-concurrent-nodes` | MAX_CONCURRENT_NODES | `1` | ready nodes per child epic (default: 1) |
| `--poll-interval-s` | POLL_INTERVAL_S | `30` | child-poll interval in seconds (default: 30) |
| `--idle-rescan-s` | SECONDS | unset | idle rescan interval; omit to drain and exit |
| `--promotion-persona` | PERSONA | unset | persona a node is promoted to once its ordinary attempts are spent (default: whatever the target repo's manifest declares, else no promotion rung) |
| `--merge-method` | METHOD | unset | how a passing node's pull request lands (merge, rebase, squash; default: squash) |
| `--landing-poll-interval-s` | SECONDS | unset | how often a landing in the queue is polled (default: 60) |
| `--stall-after-s` | SECONDS | unset | how long a landing may sit queued and unanswered before it classifies as stalled (default: 7200) |
| `--max-recovery-cycles` | N | unset | how many times a rejected landing may be recovered before the node escalates (default: 1) |
| `--max-free-rebases` | N | unset | how many times a landing rejected for a moved base may be rebased and requeued for free (default: 3) |
| `--halt-after-pass` | switch | unset | stop a passing node at PASSED and do not attempt to land; useful for demos and dry runs |


## `ergane roadmap pause`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |


## `ergane roadmap resume`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |


## `ergane roadmap status`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |
| `--json` | switch | `False` | print the query result verbatim instead of the human view |


## `ergane roadmap promote`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |
| `--spec` | SPEC | required | spec directory name to promote |


## `ergane roadmap unpark`

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `specs_root` | SPECS_ROOT | required | path to the specs corpus |
| `--spec` | SPEC | required | spec directory name to unpark |


## `ergane env`

List every environment variable Ergane reads, whether it is set, and its source.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `--sources` | switch | `False` | report which source won for each resolved value, and the route not taken |


## `ergane completion`

Print a completion script for bash or zsh.

| Argument | Value | Default | Meaning |
| --- | --- | --- | --- |
| `shell` | bash, zsh | required | target shell (bash or zsh) |
