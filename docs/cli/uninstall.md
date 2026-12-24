# `ergane uninstall`

> take Ergane off this host, in the order that is safe

```
ergane uninstall [--check] [--purge] [--scrub-refs]
```

| flag | meaning |
| --- | --- |
| `--check` | print the plan a real run would follow and exit; **writes, removes, stops and signals nothing** |
| `--purge` | also empty Ergane's state home, lock-file siblings included, and whatever else the engine container's project directory holds |
| `--scrub-refs` | also remove the `factory/<epic>/<node>` branches, their archives under `archive/factory/`, and the refs under `refs/salvage/` that teardown otherwise only counts and names |

## The order is the feature

Teardown runs in a declared order, naming each step as it completes:

1. pause dispatch
2. forget repositories
3. stop the engine container
4. stop and remove units
5. operator hook teardown
6. skill teardown
7. clear state
8. account for the git refs

**A step with nothing to do says so.** **A step that refuses stops the verb
before the next one acts.** That second property is why the order matters: a
refusal at step 3 means the later steps have not run, so the host is in a
known state rather than a partial one.

## Run `--check` first

It prints exactly the plan a real run would follow, and touches nothing. There
is no reason not to.

## What is kept unless you ask

**The control-plane config and the secrets beside it are kept either way** —
`--purge` does not remove them. Uninstalling Ergane is not the same as
discarding your gateway credentials, and conflating the two would make
reinstalling an interview instead of a no-op.

**Repository files are kept.** `ergane.yaml`, the `.gitignore` line and
`.ergane/` are committed content in someone's repository; removing them is git
work, done deliberately. See [`ergane repo forget`](repo.md).

**Git refs are counted and named, not removed**, unless `--scrub-refs`. Node
branches, their archives under `archive/factory/`, and `refs/salvage/` refs are
where unlanded work survives an epic that did not finish, and the default is to
tell you they exist rather than to delete them. A node's branch is archived when
the node ends, landed or not, so most of what is counted there has landed. Only
the refs in your clone are counted and removed, never the ones on `origin`. Read the count before passing the flag; [`ergane build salvage`](build.md)
is how to see what is on them.

**Retained skill evidence is the one state-purge exception.** Teardown removes
skill entries whose installed bytes or alias targets still match the ownership
manifest. A modified canonical file or retargeted compatibility alias stays, and
the manifest is rewritten to name only those kept paths. When that record
survives, `--purge` removes neighboring Ergane state but not the manifest or its
parent directories, so a later uninstall can still explain why the operator's
skill entries were kept.

An entry reached through a linked directory, such as a `.agents` you moved and
linked back, is kept the same way: teardown deletes nothing and prunes nothing
on the far side of a link. When the skill manifest itself is behind a link below
the state home, the skill step refuses before any step acts and names the link.
If you moved the state on purpose, set `ERGANE_STATE_HOME` to the directory that
now holds `ergane/`.

**Operator hook teardown removes what install wrote, and keeps the rest.** Its
step removes every unchanged owned hook entry from each installed repository's
`.claude/settings.local.json`, keeps and names an entry edited since install,
and names `operator.db` as kept — teardown removes no rows. When an edited entry
remains, the operator install manifest (`ergane/operator/hooks.json` under the
state home) is rewritten to name only those kept entries, and `--purge` keeps
that manifest and its parent directories, as it keeps a retained skill manifest:
modified operator hook entries remain; this is the retained ownership evidence.
Without it, a later install would refuse the entries teardown left behind as
unowned. With no manifest the step says it has nothing to do, and an unreadable
manifest or a recorded settings file that is a symlink or holds no JSON object
refuses the step before any later one acts.

## Export before you forget

If any repository's engine-side history matters — findings, usage, escalations —
export it first. Those records are engine-side, not repository-side, and
teardown discards them:

```bash
ergane repo forget <slug> --export /path/outside/the/runtime/root
```

## See also

- [`ergane repo forget`](repo.md) — one repository, with an export path
- [`ergane worker uninstall`](worker.md) — the units alone
- [`ergane install`](install.md) — the reverse
