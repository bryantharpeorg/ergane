# `ergane escalations`

> what is waiting on you

```
ergane escalations list [--json]
ergane escalations show <escalation-id>
```

Read the escalations a human still has to answer, **sourced from the workflows
holding them open** rather than from the store. That is the important property:
the answer is what is actually blocking right now, not what was written down at
the time.

```
$ ergane escalations list
no open escalations
```

Each open escalation prints its deadline with the time that is left of it:
`expires 2026-08-30T22:51:10Z (in 59m)`, or `(passed 4m ago)` once the window
has closed.

A second line says what may be pressed, that the node waits for the answer, and
what the workflow does if nobody gives one:

```
2075b1560dcc  101-example/us2  expires 2026-08-30T22:51:10Z (in 59m)  101-example/us2: KILL / PAUSE_EPIC / KILL_EPIC?
  choices: KILL, PAUSE_EPIC, KILL_EPIC; the node waits for the answer, and silence applies KILL
```

Read that last word: it is not the same on every page. Most apply `KILL`. A page whose
cause is the host rather than the work, such as a dead credential or a gate that cannot
start, applies `PAUSE_EPIC`. A page about a judge that did not answer applies `RETRY`
first. A worker from before this line existed does not report the silence, and the line
then leaves it out.

`--json` prints them as a document instead of the human view. Each item carries
`seconds_left`: whole seconds, negative once the deadline has passed, `null` when
the deadline is not a readable instant. It also carries `choices` and
`default_choice`, the silence of the line above.

## Reading one in the terminal

`show` prints one escalation in the words of the page that was sent: what failed,
and what each offered choice does to the node, to the nodes waiting on it and to
the epic. The page's line about which retry limit ended the node is not stored, so
it is missing here. The last line says whether an answer is recorded, and which
store that was read from.

It reads the verification store rather than the workflow, so a row with no answer
is not proof that something is still waiting: `list` is. It writes nothing. Exit 1
means the id is not on record, or there is no store where it looked.

## What an escalation is

A node has exhausted its retry ladder and the workflow has stopped to ask a
human which way to go. It offers a **fixed set of choices** — that is the
difference from an operator *question*, which takes free text and is answered
with [`ergane build answer`](build.md) or [`ergane answer`](answer.md).

Record a choice with:

```bash
ergane build resolve <epic-id> <escalation-id> <choice>
```

## Silence is a legitimate answer

Escalations expire, and expiry is part of the contract rather than a failure of
it. An escalation left unanswered ends the way the workflow says it ends, which
is a decision the operator is entitled to make by doing nothing.

Nothing decides for you while the page is open: the node is held for the whole window.
Three things close a page before that, and none of them is an answer. Stopping the epic
ends every page it holds. A pull request that merges has settled its own page. And a page
that could not be delivered, because the notifier is down for example, applies its silence
at once: waiting out the window for a message nobody received decides the same thing later.

This matters most for anything acting on an operator's behalf: an automated
actor that presses a button because a deadline is approaching has substituted
its judgement for the operator's silence, and the measured record on this
factory is that verified work is lost in the landing path by confident automated
actors far more often than by agents writing bad code.

## The page on your phone

A Telegram page loses its buttons when its escalation is over, however it ended.
A press edits its own page at once. For the other endings (the hour ran out,
`ergane build resolve` answered it, or its epic was stopped) the bridge looks once
a minute and rewrites the page to say what happened.

Three kinds of page keep their buttons: one sent before the store kept message
ids (schema 15), one Telegram refuses to edit, and every page while the bridge has
no `TELEGRAM_CHAT_ID`. The bridge's log names the last two. Pressing such a page
changes nothing.

If the bridge's log says Temporal knows no workflow for a page whose hour is still
running, the bridge is probably connected to another namespace than the worker, and
no press can get through. The page keeps its buttons, so a press works once the
bridge's address and namespace are put right.

## Reading the offered choices

The set of choices an escalation offers is itself information — it is the
workflow telling you what it still has budget for. A retry that is *not* offered
is a retry the ladder cannot afford, and choosing to end a node is a different
decision when there was a retry available than when there was not.

**A retry does not pick up what you landed for it.** The next attempt works on the
tree the last one left, so a fix merged since the node started does not reach it.
The standards document is the exception: every attempt reads it from the landing
branch. A recovery cycle, which a retry buys after the queue rejected a *landing*,
merges the landing branch first. A retry on a page about a forge outage, a refused
push or a tree the queue already rejected merges nothing: it tries the same landing
again. A changed spec needs a [`reset`](build.md#steering) and a new dispatch.

Read the time left before pressing anything with a deadline on it, and read it
again if you have been away from the listing. An escalation's remaining window
is measured from when it opened, not from when you started looking at it.

## See also

- [`ergane questions list`](questions.md) — the same reading of the free-text channel
- [`ergane build resolve`](build.md) — record the choice
- [`ergane build answer`](build.md) — the free-text channel, for questions rather than escalations
- [`ergane answer`](answer.md) — answer by correlation id, over any transport
