# `ergane init`

Join a repository: write or preserve its declarations, register its path, and
reconcile the associated roadmap schedule when prerequisites permit.

```text
ergane init [<path>] [--check] [--wire] [--non-interactive]
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `<path>` | `.` | path inside the repository to initialize |
| `--check` | false | inspect readiness without writing |
| `--wire` | false | also configure GitHub landing rules and scaffold their workflow |
| `--non-interactive` | false | use safe defaults; refuse answers requiring explicit consent |

When implicit upward discovery finds a repository above the invocation
directory, interactive init asks before enrolling it. Non-interactive init
refuses that ambiguity; pass the repository root explicitly.

## Effects and output

Initialization can write `ergane.yaml`, `.gitignore`, `.ergane/`, a missing
standards document and the specs directory. A valid existing manifest is offered
for preservation; rewriting a manifest does not preserve its comments/layout.
The command also records the repository in the engine registry, reconciles its
roadmap schedule, and, where an experimental container project exists,
regenerates its mounts and reconciles it. These are effects of ordinary init,
not only `--wire`.

It prints what was kept/written, registration, schedule and wiring dispositions,
suggested git commands, and readiness. **It commits nothing.** Registration does
not wait for a commit, but dispatch must see the committed declarations in the
target tree. A successful scaffold/registration can exit 0 with a failing final
readiness report; inspect the report or run `--check` for the readiness exit code.

## Check and wire

`--check` reads repository and service readiness; it creates no scaffold,
registry entry or schedule. It is read-only, but can contact services.

`--wire` writes the CI workflow and configures GitHub's merge queue/protection
for the declared landing branch. Required checks match queue-bound gates;
manifest v2 `boundary_only_gates` are intentionally excluded from that set.
This changes shared infrastructure. The merge-group check tests the speculative
merge; a green pull-request check alone does not establish it.

`init` names partial failures instead of undoing successful earlier steps. Fix
the reported prerequisite and re-run deliberately; registry rebuild is for
recovering stale registry paths, not an extra registration step after every init.

## See also

- [Configuration](../configuration.md) — manifests, standards, schedules and precedence
- [`repo onboard`](repo.md) — read-only target fitness assessment
- [`install`](install.md) — host control-plane setup
- [`repo forget`](repo.md) — remove registration and schedule
