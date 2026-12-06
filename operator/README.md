# Operator tooling

These files are for the operator seat: a session working *on* the factory, not
a node working inside it. A dispatched implementer node is bound by its prompt
and the standards file `ergane.yaml` names. Nothing here applies to it.

- `bounds.yaml` lists what an operator session may do without asking. Everything
  else is an ask. Bryan owns the file, and changes to it land as PRs he approves.
  The copy on `ergane-buildout` is the one that binds.
- `session-brief.py` builds a brief from live sources: the seat, the floor, the
  bounds, open asks, peer drops, PRs, findings, specs and the away-log. It hands
  the brief to a Claude Code session when the session starts, resumes, clears or
  compacts. Every source it uses is a read.

## What stays outside git

The operator packet, the away-log and the plate-solver seat's drops stay in
`~/ergane-ops`, or in `$ERGANE_OPS_DIR` if that is set. They are state that
changes every turn. The brief reads them and never writes them.

## Hooking it up

The hook is set up per host, in the operator checkout's
`.claude/settings.local.json`, which git ignores. It runs the copy of the script
that is on the landing branch, so the branch the checkout is on changes neither
the script nor the bounds:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume|clear|compact",
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-brief.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\"",
            "timeout": 45,
            "statusMessage": "Building the Ergane operator brief"
          }
        ]
      }
    ]
  }
}
```

The local `origin/ergane-buildout` ref decides which version runs. A landed
change to either file reaches new sessions only after the next fetch.

To see the brief by hand:

```bash
python3 operator/session-brief.py --text < /dev/null
```

## Limits

- Nothing watches the floor while no operator session is open.
- The bounds hold only as far as the model follows them. They do not stop a
  tool call.
- The hook exists only for Claude Code. A Codex operator gets no brief.
