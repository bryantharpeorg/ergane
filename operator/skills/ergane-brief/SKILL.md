---
name: ergane-brief
description: Print the whole operator brief with each section's size, read-only, from any provider with a shell. Use to inspect the brief and what its SessionStart strings would inject.
---

Run the brief packaged with the installed `ergane`, from the folder you are in:

```bash
ergane operator run session-brief ${ERGANE_OPERATOR_CHECKOUT:+--checkout "$ERGANE_OPERATOR_CHECKOUT"} --repo-dir "$PWD" --sizes < /dev/null
```

Where `ergane` is not on `PATH`, run the executable this repository's hooks run;
`ergane operator status` names it.

Use `ERGANE_OPERATOR_CHECKOUT` when set. When `ERGANE_OPERATOR_CHECKOUT` is unset
and this host has an Ergane checkout, add `--checkout <that checkout>` before
`--repo-dir`: in the Ergane checkout it is the folder you are in, and in another
repository it is the folder the `--checkout` in its `SessionStart` hook command
names, in `.claude/settings.local.json`. Without it, the Ergane brief refuses
with a message naming `--checkout`, and another repository's brief shows its
floor, findings and specs as unavailable.

`ergane operator run` runs the brief packaged with that `ergane`, with no
`git show` of its source, and fails the command when that `ergane` carries no
brief, naming the folders it looked in; an `ergane` too old to have
`operator run` fails it with argparse's `invalid choice`.

Print the size table unchanged: everything through the `| Total` row,
including the part sizes and fitting report above it. Then show the whole
brief at full length when the tool output allows it.

When the output is longer than the tool shows, give Bryan the same command
above to run himself (in Claude Code, prefix it with `!`). Say that the
displayed output is incomplete. Change no row and no file because of it;
`--sizes` prints every line without writing anything.
