---
name: ergane-brief
description: Print the whole operator brief with each section's size, read-only, from any provider with a shell. Use to inspect the brief and what its SessionStart strings would inject.
---

Run the landed brief from the operator checkout:

```bash
cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null
```

Use `ERGANE_OPERATOR_CHECKOUT` when set. When it is not set, replace
`/path/to/ergane` with the operator checkout. The `s=… &&` guard makes a
failed `git show` fail the command instead of running an empty program.

Print the size table unchanged: everything through the `| Total` row,
including the part sizes and fitting report above it. Then show the whole
brief at full length when the tool output allows it.

When the output is longer than the tool shows, give Bryan the same command
above to run himself (in Claude Code, prefix it with `!`). Say that the
displayed output is incomplete. Change no row and no file because of it;
`--sizes` prints every line without writing anything.
