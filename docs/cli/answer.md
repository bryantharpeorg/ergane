# `ergane answer`

> answer an operator question by its correlation id

```
ergane answer <correlation-id> <text> [--as WHO]
```

| argument | default | meaning |
| --- | --- | --- |
| `<correlation_id>` | — | the id the delivery quoted |
| `<text>` | — | the answer, carried into the next attempt **verbatim** |
| `--as` | `unknown` | who is answering, spelled as `escalation.authorized_responders` spells them |

## When to use this rather than `build answer`

Use `ergane answer` when the question reached you **over a transport** — a chat
message, a notification — and that delivery quoted a correlation id, or when
[`ergane questions list`](questions.md) printed one. You do not need to know which
epic it came from; the id resolves it.

Use [`ergane build answer <epic-id>`](build.md) when you are already looking at
an epic and want to see its pending questions listed.

Use [`ergane build resolve`](build.md) for an **escalation**, which is a fixed
choice rather than free text. Answering an escalation with prose does not
resolve it.

## `--as`

Only needed where `escalation.authorized_responders` is configured. Spell the
identity exactly as that list spells it; an unrecognised responder is not a
partial match.

## The text is carried verbatim

Whatever you type reaches the next attempt as-is. It is not summarised,
reformatted or interpreted on the way. Write it as an instruction to the agent
that will read it, including whatever context the agent lacks — it can see its
own worktree and its brief, and not your terminal.

An unanswered question holds the whole epic for its window, and then the attempt
that asked it counts as a failed one. The next attempt is told that nobody
answered and goes on without you; once the node's attempts are spent, an
escalation pages you. Answering is cheaper than ignoring.

## See also

- [`ergane questions list`](questions.md) — every open question, with its id
- [`ergane build answer`](build.md) — list and answer one epic's questions
- [`ergane escalations list`](escalations.md) — the fixed-choice channel
