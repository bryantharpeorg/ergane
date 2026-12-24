# `ergane questions`

> what agents have asked and nobody has answered

```
ergane questions list [--json]
```

Every question an agent is waiting on, across every epic, soonest deadline first.
`list` is the only verb and it takes no question id, so a permission rule can
allow `ergane questions` and with it the read alone. Answer one with
[`ergane answer`](answer.md), which takes the id printed here.

```
$ ergane questions list
aaaa11112222  014-goto/us2  attempt 1  expires 2026-08-30T22:51:10Z (in 3h12m)
  Which spelling does the header use?
```

`--json` prints a list of documents with `question_id`, `epic_id`, `node_id`,
`attempt`, `question`, `sent_at`, `expires_at`, `note` and `seconds_left`, which
is negative once the deadline has passed.

## Where the answer comes from

An agent asks in one of two ways, and each is found its own way.

- **It ended its attempt on the question.** A workflow waits for the answer until
  the deadline. The list starts from those workflows, as
  [`ergane escalations list`](escalations.md) does, and takes the text and the
  deadline from the [verification store](env.md). A question whose row is not in
  the store this command read is still listed, by its id alone, with a `note`
  naming the store.
- **It asked in flight and is still working.** No workflow waits; the store's row
  is the only record. It is listed while its epic is running and its node is on
  the attempt that asked, with a `note` saying so. The agent sets its own limit,
  usually a few minutes, so do not plan by the printed deadline. An epic that
  cannot be asked where its node is keeps its questions on the list.

A row left pending with nothing waiting on it is not shown.

Without a store that can be read, a question asked in flight cannot be seen. The
command then prints whatever the workflows are waiting on and fails: exit 1 when
there is no store at the path, exit 3 when there is one it cannot read. It does
not print `no open questions`, and with nothing to list `--json` prints nothing.
Set `ERGANE_VERIFICATION_DB_PATH` to the store the worker writes and read it
again. An empty answer names the store it was read from; with `--json` that goes
to stderr, and only when the store was not declared.

## See also

- [`ergane answer`](answer.md) — answer by question id
- [`ergane build answer`](build.md) — one epic's questions
- [`ergane escalations list`](escalations.md) — the fixed-choice channel
