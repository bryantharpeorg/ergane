# `ergane skills`

Install or inspect the packaged operator skills and their client entry points.
These are operator aids; installing them does not change a dispatched node's
brief or its factory-owned home.

```text
ergane skills status
ergane skills install
```

Neither verb has additional options. Both print human-readable reports; see the
[complete argument reference](options.md).

## `ergane skills status`

Read packaged resources, destination files and the ownership manifest. Report
package/installed versions, missing or changed entries, compatibility aliases,
and remedies. This is a filesystem observation: it does not establish that a
fresh Codex or Claude session loaded or exercised a skill. It creates nothing.

## `ergane skills install`

Write the canonical skill tree under the explicitly declared operator `HOME`,
at `~/.agents/skills/`, with compatibility aliases under `~/.claude/skills/`.
The installed ownership manifest is under the XDG state home at
`ergane/skills/manifest.json`. Existing unowned or locally changed paths are
preserved and reported as collisions. Unchanged manifest-owned resources can be
upgraded from the package; matching resources are reported as current.

The report names created/upgraded/current paths, preserved collisions and client
availability. Collisions produce exit 1 and may coexist with successfully
installed entries; inspect the report before retrying. Missing package resources
or an unusable ownership manifest are refusals, not a reason to overwrite an
operator's files.

The payload includes `floor-status`, `escalation-triage`, `findings-ingest`,
`away-mode`, `build-metrics`, `spec-html`, and `refine-spec`. Each skill's own
instructions define its scope. Installing one does not authorize dispatch,
escalation answers, findings application or publication.

There is no `skills uninstall` verb. Full [`ergane uninstall`](uninstall.md)
removes unchanged owned entries, preserves modified files/retargeted aliases,
and keeps ownership evidence for anything retained. Inspect its `--check`
report before authorizing teardown.
