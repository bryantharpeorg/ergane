# `ergane questions`

> what agents have asked and nobody has answered

```
ergane questions list [--json]
```

Every question an agent is parked on, across every epic, soonest deadline first.
`list` is the only verb and it takes no question id, so a permission rule can
allow `ergane questions` and with it the read alone. The verbs that answer are
[`ergane answer`](answer.md) and [`ergane build answer`](build.md).

```
$ ergane questions list
aaaa11112222  014-goto/us2  attempt 1  expires 2026-08-30T22:51:10Z (in 3h12m)
  Which spelling does the header use?
```

`--json` prints a list of documents with `question_id`, `epic_id`, `node_id`,
`attempt`, `question`, `sent_at`, `expires_at`, `note` and `seconds_left`, which
is negative once the deadline has passed.

## Where the answer comes from

The list starts from the workflows waiting on a question, as
[`ergane escalations list`](escalations.md) does. A row left pending in the store
with nothing waiting on it is not shown.

The text and the deadline come from the [verification store](env.md). A question
whose row is not in the store this command read is still listed, by its id alone,
with a `note` naming the store. An agent is waiting either way: set
`ERGANE_VERIFICATION_DB_PATH` to the store the worker writes and read it again.

## See also

- [`ergane answer`](answer.md) — answer by question id
- [`ergane build answer`](build.md) — one epic's questions
- [`ergane escalations list`](escalations.md) — the fixed-choice channel
