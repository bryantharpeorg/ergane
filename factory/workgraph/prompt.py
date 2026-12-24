"""What one attempt is told, and what it is never told (FR-006, R9).

This is the one place the factory writes *to* an agent, and it is pure by
construction: text in, prompt out, no filesystem and no registry. Every read the
prompt depends on happens on the other side of the activity boundary
(`load_prompt_sources`), which is what makes the assembly unit-testable in the
literal sense FR-006 asks for — and what makes it deterministic, so SC-001's
replay guarantee extends to the prompt a replayed attempt is handed.

Four rules do the work here:

- **Nothing is summarized, paraphrased, or truncated.** The story's section, the
  whole plan and the task slice arrive exactly as they were authored, and prior
  failure evidence arrives byte-for-byte (002 FR-006) — a retry shown a summary
  of a traceback has been handed a description of the bug instead of the bug,
  and the tails are the whole reason a second attempt is worth spending.
  Bounding prompt size is the operator's authoring concern (story-sized slices),
  never a silent transform in here. The one exception is the plan's Refinement
  Record, which is cut to the node's own story's entry as that entry's own lines,
  never re-serialized or summarized, and refused loudly when it cannot be (D-084).

- **The slice is the scope fence.** A node is given its own story's tasks and no
  others. Carrying the whole `tasks.md` would invite an attempt to work a
  sibling's slice inside a worktree that is not the sibling's — precisely the
  failure that unlocking edges on PASS exists to prevent.

- **A missing input is a loud failure, never an omitted section.** The assembler
  invents no context: a story with no findable task slice, or a requirement key
  the spec does not declare, raises `PromptAssemblyError` naming the offender,
  which fails the dispatch before a key is issued.

- **The two loops are named as what they are** (FR-012). The inner ralph
  contract is advisory fast feedback; the outer 002 ladder is the verdict. An
  agent that reads its own green gates as a pass is reading the prompt wrong, so
  the prompt says so in as many words.

- **The gate boundary's one surprise is stated as a line to run** (101). The
  gate's `HOME` is a tmpfs the attempt never saw, so what an agent installed
  under it is gone by gate time — a fact no agent can observe from inside its
  own attempt, and one whose half-stated version is worse than silence
  (`_GATE_BOUNDARY`).

The prompt carries no credential, no proxy URL and no worker path: the agent's
world is its worktree plus the environment the adapter built for it
(contracts/adapter.md). The branch name appears because the agent is standing on
it; nothing above the worktree does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence

from factory.mergequeue.models import CheckFailure, ObservedOutcome, QueueOutcome
from factory.usage.models import Termination
from factory.verify.criteria import HEADER_RE, item_end, mask_fences, section_end
from factory.verify.models import (
    DiffSizeRefusal,
    GateResult,
    GateStatus,
    GeneratedFiles,
    HygieneViolation,
    OutputCheck,
    VerificationResult,
)
from factory.verify.remediation import screen_feedback
from factory.workgraph.models import (
    STANDARDS_SOURCE_LANDING,
    STANDARDS_SOURCE_PINNED,
    StandardsResolution,
    WorkNode,
)
from factory.workgraph.story_record import narrow_to_story
from factory.workgraph.worktree import branch_name


#: The three authored documents a prompt is assembled from, under
#: `<specs_root>/<feature>/`. Named here because the assembler's refusals name
#: them: a caller that catches one is told which file to send the operator to
#: without re-deriving it from the message text (044 FR-001).
SPEC_DOCUMENT = "spec.md"
PLAN_DOCUMENT = "plan.md"
TASKS_DOCUMENT = "tasks.md"


class PromptAssemblyError(ValueError):
    """An input the assembler refuses to work around, and which one it was.

    Raised before dispatch, so the epic spends nothing on an attempt that would
    have been told to implement a story it was never shown. The message names
    the node and the missing requirement or story, because the fix is an edit to
    one line of one authored document.

    `document` names that document. It is structured rather than left implicit
    in the prose because a caller that reports this refusal early — 044's
    offline validate layer, and the roadmap preflight behind it — must send the
    operator to a file, and sniffing the file out of the sentence would be a
    second grammar to keep in step with this one.
    """

    def __init__(self, message: str, *, document: str) -> None:
        super().__init__(message)
        self.document = document


@dataclass(frozen=True)
class AttemptEvidence:
    """One prior attempt's wreckage, as the next attempt is shown it.

    `termination` and `result` are the two halves of what went wrong and they
    answer different questions: an attempt that hit its deadline left different
    wreckage than one that ran to the end and failed its gates. `result` is None
    only when an attempt ended before verification could record anything — the
    block then says so rather than implying a clean run. `usage_window_spent` is
    why, when the reason was the provider account and not the work.
    """

    termination: Termination
    result: VerificationResult | None = None
    usage_window_spent: bool = False


@dataclass(frozen=True)
class LandingEvidence:
    """One queue rejection, as the recovery attempt is shown it (US2, plan.md § US2).

    The classified `outcome` (CHECKS_FAILED or CONFLICT), the queue history in
    order, and — for a conflict — the conflicted file list the debugger persona
    must resolve (FR-006). The history is reproduced verbatim, the same discipline
    002's prior-attempt evidence already applies: an agent re-driven on a summary
    of what the queue rejected would debug the summary, not the rejection.

    US2: `failing_checks` carries the per-check evidence (name, run URL, log
    tail, note) for a `CHECKS_FAILED` recovery. Default `()` keeps CONFLICT and
    pre-spec histories untouched.

    US3: `base_unmoved` is True when the recovery sync merged in nothing (the
    target head had not moved). The recovery prompt then states that the base
    was not stale, refuting the stale-base hypothesis (FR-013). Default
    `False` keeps pre-spec and moved-base histories unchanged.
    """

    outcome: QueueOutcome
    queue_history: tuple[ObservedOutcome, ...]
    conflicted_files: tuple[str, ...] = ()
    failing_checks: tuple[CheckFailure, ...] = ()
    base_unmoved: bool = False


@dataclass(frozen=True)
class OperatorAnswer:
    """The operator's reply to a question the node asked (008-US2, FR-003).

    The question the agent asked under `## OPERATOR QUESTION` and the answer the
    operator typed back, carried together so the next attempt reads the exchange
    as a whole. Both travel verbatim — the same discipline 002's prior-attempt
    evidence applies — and both ride a dedicated section distinct from the
    verification-evidence section: the answer is the operator's voice, not a
    gate tail or judge feedback, and a reply that is not the operator's (a guess
    the agent might paste in) is what FR-012's hole is fenced against.

    `unanswered` marks questions that expired instead. There is no answer text
    then, and the section says that nobody answered, so a later attempt does not
    ask the same thing again. It carries no question id: the launch resumes nothing.
    """

    question_text: str
    answer_text: str
    question_id: str = ""
    unanswered: bool = False


@dataclass(frozen=True)
class OutputCeiling:
    """What the factory will measure a returned change against (269-US1).

    The three facts the factory's own output check reads: the frozen base ref
    the change is measured from, the write scope the assembler honours, and the
    ceiling in bytes. A builder is told these instead of being handed a command
    it cannot run — on Ergane it ran its own unfinished copy of the factory, and
    on any other target there was nothing to run at all (spec 269).

    The ceiling is the same number the old command carried: the granted output
    bytes when a complete-input grant is admitted, otherwise the request's
    ordinary refusal bytes. Nothing here measures anything; the factory's native
    check does that, after the attempt returns. `generated_paths` is what that
    check does not count (D-139).
    """

    base_ref: str
    write_scope: str
    limit_bytes: int
    generated_paths: tuple[str, ...] = ()


# --- the fixed sections -------------------------------------------------------

_ROLE = """## Role and scope

You are one node of the software factory's epic `{epic_id}`. Your node is
`{node_id}`: it implements user story {story_key} of that epic, and nothing else.

You are running inside a git worktree checked out on branch
`{branch}`. The worktree and the branch are yours alone — no other node writes
to them, and you write nowhere else. Work only the task slice below; a sibling
story's tasks belong to a sibling node, in a worktree that is not this one."""

_INNER_LOOP = """## The inner loop (advisory)

This is how to make progress with fast feedback. It is advice about method, not
the verdict on your work:

1. Work the tasks in your slice in the order they are written; do not skip ahead
   and do not start work the slice does not name.
2. Test first — write the failing test before the code that makes it pass.
3. Read the plan's check and checkpoint contract before editing. Use focused
   development checks while editing, and run the story's development command
   when the slice is ready. Do not run the complete declared gates yourself:
   the factory runs them on your worktree as soon as you stop, and a failure
   comes back to your next attempt with its tail. A task that tells you to run
   the declared gates is satisfied by that run.
4. Rerun relevant checks after subsequent changes or failures. After a relevant
   edit or failure, a previously green check no longer covers the current state.
5. Follow any checkpoint/commit contract declared by the plan. Absent one, make
   useful incremental checkpoints — especially before risky or long work —
   without inventing a fixed commit count.
6. Stop when the slice is done, or when it is blocked and you cannot proceed —
   and say which.

Focused checks mean fast feedback, not verification. Green gates here mean you
have fast feedback, not that you are finished."""

_OUTER_LOOP = """## The outer loop (authoritative)

Verification runs after you stop, and it is independent of you: the
deterministic gates are run again, the worktree diff is checked for real output,
and a judge scores that diff against this story's acceptance scenarios, which
were snapshotted before you started. That verdict is the only one that counts.
Your own assessment of success carries no weight, and nothing you write in your
final message is read as a result.

Required handoff gates and required merge-group checks remain outside your
control, and judge evidence dependencies remain unchanged: a builder's report
of success cannot substitute for a verdict.

Do not weaken tests, skip gates, or narrow acceptance criteria to reach a green
run. A diff that passes by deleting the check fails the outer loop.

Only call something measured if you ran it in this attempt, and commit the
command and the output that shows it with the claim. Your sandbox does not have
every command this story may mention. If one is missing, write
"not run: <command> is not available here" where the claim would go, and do not
copy expected output from the plan as if you had seen it.

Before you commit pasted output, replace host names, user names, home paths and
private network addresses in it with placeholders such as `<host>`, and leave the
rest as it was printed."""

#: 101 FR-001/FR-002/FR-003: what the gate boundary does not carry across, and
#: the two lines that make a toolchain dependency survive it.
#:
#: **Executable, never explanatory.** The measurement behind that constraint is
#: not close. An agent given no guidance at all found the complete fix in three
#: attempts. An agent given the mechanism stated correctly but incompletely put
#: the variable where the text said, stopped searching, and failed 3/3 with the
#: browser physically present in its worktree — because the tool re-reads that
#: variable from the environment on every invocation, and the gate's environment
#: is not the attempt's. Guidance that names the mechanism and leaves the remedy
#: to be derived replaces the agent's search with a wrong anchor that looks
#: authoritative, so a paragraph here is measurably worse than silence. Hence
#: two commands with both halves shown, and hence the length: this is an
#: instruction read on the way past, not background.
#:
#: **Both halves or neither.** The install alone leaves the dependency in the
#: worktree and invisible to the tool; the variable alone points at nothing.
#: That is why the gate command carries the same assignment — and why the
#: example prefixes the declared command rather than replacing it, which would
#: be an agent editing its own gate.
#:
#: Playwright is one worked instance of the shape, not the shape itself: "put it
#: under the worktree, name the path in front of the gate command" is what
#: generalises, and it holds for every package world because the worktree is the
#: only thing that crosses. It deliberately names no manifest key — a node that
#: adds a key the worker's installed parser does not know is refused at
#: `CONFIG_ERROR` in 0.0s before any gate runs (`factory.yaml:38-42`), so advice
#: to declare one would trade this failure for a worse one.
#:
#: The gate command lives in the file `resolve_manifest_path` reads: `ergane.yaml`,
#: or the retired `factory.yaml` where that is the only one. The example names the
#: first, because an edit to an ignored file is the 3/3 failure over again, and
#: the text after it covers the second, because a new manifest beside an old one
#: replaces every gate the old one declares.
#:
#: That file also decides what grades the node, and the output check refuses a
#: story that changes it undeclared (`diffcheck.manifest_violations`). So the
#: section ends by saying when step 2 is the operator's: a builder told only how to
#: make the edit would follow the recipe into a refusal.
#:
#: A git-ignored directory is what keeps the two invariants apart: an ignored
#: path is not in the judge's diff and does not read as a gate that dirtied the
#: worktree (084), while still being there when the gate runs.
_GATE_BOUNDARY = """## What does not survive to gate time

Your gates are run again after you stop, in a sandbox whose `HOME` is a fresh
tmpfs — a different `HOME` from the one you are working in now, empty, and
without the variables you exported. Only the worktree persists across that
boundary, so a toolchain that installed itself under `HOME` during your attempt
(a browser, an SDK, a global package store) is not there when the gate runs.

Install it under the worktree instead, and name that path in front of the gate
command too, because the tool re-reads the variable on every invocation:

```bash
# 1. into the worktree, git-ignored so it stays out of the diff
echo '/.cache/' >> .gitignore
PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright" npx playwright install chromium

# 2. the same variable in front of the gate command, in ergane.yaml:
#    smoke: "PLAYWRIGHT_BROWSERS_PATH=$PWD/.cache/ms-playwright npx playwright test"
```

Both steps or neither: the install alone leaves the dependency present in the
worktree and invisible to the tool. If this repository has only `factory.yaml`,
edit that one; do not add `ergane.yaml` beside it, because then only the new file
is read.

That file decides what grades your work, so a diff that changes it is refused
unless your story declares it: its `writes` in the plan's Refinement Record list
the file or, in a plan with no record, the spec, plan or tasks name it. If yours
does not, leave the file alone and ask under `## OPERATOR QUESTION` with the exact
line the gate needs. The operator lands it."""

_OUTPUT_PREFLIGHT = """## Exact output preflight

Run the factory's exact read-only output-size and hygiene check once your
development command passes, and run it again immediately before return:

```bash
{command}
```

Do not substitute a raw `git diff`, change its pinned inputs, drop required
tests or negative controls, or raise the ceiling to make it pass. A refusal is
feedback to reopen the story's decomposition or correct its measurement. Keep
full logs outside the judged patch and remove only duplicated scaffolding or
verbose committed evidence that is not part of the required behavior."""

_OUTPUT_CEILING = """## Output size

After you return, the factory measures your assembled change itself, before it
is judged: the change from base `{base_ref}`, write scope `{write_scope}`,
through its own hygiene check, against a ceiling of {limit_bytes} bytes
({limit_kib} KiB). A change above the ceiling is refused. That measurement is
the only one that counts. You are not given the factory's CLI, and you must not
look for one: not on `PATH`, in a host cache, in a deployment tree, in another
checkout, nor, when this repository is Ergane itself, in this worktree's own
copy.

Size the work to fit comfortably below the ceiling. Commit your work first, then
`git diff {base_ref} | wc -c`
gives an estimate, not the measurement, and it always reads low: it leaves out
untracked files, and the factory adds a list of changed files (about one line per
file). Leave at least a few KiB of room. Never remove a required test or negative
control to make room: reduce duplicated scaffolding and verbose committed
evidence first, and keep full logs outside the judged patch. If the work cannot
fit comfortably, ask the operator (below) rather than trimming."""

#: Said only where the landing branch declares some (D-139), or a builder would
#: trim its work to make room for a lockfile that costs nothing.
_NOT_COUNTED = """This repository declares the files matching these patterns generated by a tool:

{patterns}

What you change in them is not counted, so leave them out of your estimate too.
The judge is told only how many of their lines changed: a criterion has to be
shown by your other files."""

_OPERATOR_QUESTION = """## If you are blocked, ask the operator

If you hit a fork in the road you cannot resolve on your own — a design choice
the spec does not settle, a dependency the constitution has not approved, a
constraint you cannot satisfy and cannot safely relax — you may ask the operator
one kind of question, in one place, and the bar is high.

Whichever way you ask, the question names the fork you are at, the options you
considered, and your lean. Write it without Markdown headings: under the marker
below, a heading ends the question, and what follows it is lost. It is for a
genuinely blocking fork only: not a check you could run yourself, not a doubt the
spec or plan already answers, and not a preference. Ask only when proceeding
without the answer would be wrong; otherwise keep working.

Ask through the ferry first. Your process and context stay alive while the
answer travels, so you pay seconds of resumed work rather than a fresh dispatch
and a cold re-read of the worktree. Write the question to
`$ATTEMPT_ARCHIVE/ferry/question.tmp`, then rename it to
`$ATTEMPT_ARCHIVE/ferry/question`, because the monitor loop sends that file to
the operator as soon as it has text. Only the `ferry/` directory reaches the
host. Anything else you write under `$ATTEMPT_ARCHIVE` is lost, and salvage
would commit a file you left in the worktree. The operator's reply arrives as
`$ATTEMPT_ARCHIVE/ferry/answer`. The ferry carries one question per attempt.

Wait at most {window_minutes} minutes in all, in a command that blocks rather
than by checking on each turn:
`timeout 290 sh -c 'until [ -s "$ATTEMPT_ARCHIVE/ferry/answer" ]; do sleep 5; done'`.
If your shell tool limits how long a command may run, or how long it waits for
output, let it wait for the whole command: where the tool you wait with takes
`yield_time_ms`, pass 300000. If it hands control back before the command ends,
wait on that same command again instead of starting a new one, because each return
costs you a turn. Run the command again until the answer is there or the window is
spent. If you have work that the answer cannot change, do that instead, and look
for the file between its steps.

If the window is spent with no answer, use the marker, so a question never
becomes a hang. In your final message, write a level-2 heading, exactly
`## OPERATOR QUESTION`, and under it the same question, word for word: the factory
then knows it for the one the operator already has. The marker ends this attempt,
and the answer reaches the next one. Ask a different question with the marker only
when the ferry's answer has arrived, because it closes a question that is still
waiting. A marker is not a verdict and never passes your node: the work you
committed is salvaged either way, and the gates and judge are not consulted for a
question because there is nothing to grade."""

#: How long an agent waits for a ferried answer before it falls back to the
#: marker, which costs a fresh attempt (D-134).
FERRY_WINDOW_MINUTES = 30

_STANDARDS = """## Standards

Read `{standards}` in this worktree before you write code, and obey it.
It is the target repository's standing instruction to every node that touches
it."""

#: 118 FR-009: appended when the attempt's standards were resolved from the
#: landing branch. The resolved document travels with the prompt — the worktree's
#: copy is pinned at first dispatch and may predate a correction the operator
#: landed mid-epic, so the copy the agent can act on is the one in the prompt.
#: The worktree read stays first because the file is the canonical location;
#: the quote is what makes the record auditable (trap 8) and what carries a
#: correction a pinned tree cannot.
_STANDARDS_LANDED_NOTE = (
    "\n\nStandards source: `landing-branch` — resolved from the landing branch "
    "at this attempt's preparation, so the text quoted below is the version now "
    "in force. If it differs from the worktree's copy, obey this one:"
)

#: 118 FR-009, fallback arm: appended when the landing branch could not be read
#: and the pinned tree's copy was used. The reason travels verbatim — the next
#: person debugging a stale-guidance failure is exactly where this spec's
#: author was (trap 8).
_STANDARDS_PINNED_NOTE = (
    "\n\nStandards source: `pinned-tree` — the landing branch's copy could not "
    "be read ({detail}), so this attempt was given the pinned tree's copy, "
    "quoted below:"
)

_STORY_PREAMBLE = (
    "The story you implement and the functional requirements it is verified\n"
    "against, exactly as the specification declares them:"
)

_PLAN_PREAMBLE = (
    "The epic's implementation plan, whole — the context every node of this\n"
    "epic shares:"
)

#: 271 / D-084: the plan section's preamble when the Refinement Record was cut
#: to the node's own entry. `_PLAN_PREAMBLE` stays as it was, byte for byte.
_PLAN_PREAMBLE_STORY_RECORD = (
    "The epic's implementation plan, whole except its Refinement Record, which\n"
    "carries only your story's entry, {story_key}. Every other story's entry is\n"
    "left out by design (D-084):"
)

_SLICE_PREAMBLE = (
    "Your tasks, verbatim from the epic's `tasks.md`. This is your entire scope:"
)

_EVIDENCE_PREAMBLE = (
    "Earlier attempts at this node did not pass. Their evidence is reproduced\n"
    "verbatim, oldest first — the last block is the attempt just made. Read it\n"
    "as what actually happened, not as a summary of it:"
)

_NO_EVIDENCE_RECORDED = (
    "No verification evidence was recorded for this attempt: it ended before "
    "verification ran."
)

#: An attempt the provider account stopped. Its work is sound as far as anybody
#: knows, and an agent told only that it did not pass would doubt it or redo it.
_USAGE_WINDOW_STOP = (
    "This attempt did not fail. The provider account's usage window ran out and "
    "stopped it before it was finished, so nothing was graded and it was not "
    "charged. Whatever it had done is committed in this worktree. Read that work "
    "and carry on from it."
)

_LANDING_PREAMBLE = (
    "Your branch was rejected by the merge queue after its last verification. "
    "This is why the queue refused it, reproduced verbatim from the queue "
    "history — read it as what actually happened, not as a summary of it:"
)

#: US3: appended when the sync merged in nothing — the stale-base hypothesis is
#: refuted, so the agent should read the failure as its own content.
_BASE_UNMOVED_NOTICE = (
    "The sync merged in nothing: the target head had not moved, so the base "
    "was not stale. The failure lives in this branch's own content."
)

#: 008-US2: the operator's answer to the question your previous attempt asked,
#: reproduced verbatim. The question is quoted first (what you asked), then the
#: answer (what the operator decided). Neither is summarized — the operator's
#: wording is the decision, the way a gate tail is the failure (FR-003).
_ANSWER_PREAMBLE = (
    "You asked the operator a question on your previous attempt, and the "
    "operator answered. Both are reproduced verbatim — the question you "
    "asked, then the answer the operator gave. Read the answer as the "
    "operator's decision and proceed on it."
)

#: The same section for questions that expired. Not "you asked": the ladder may have
#: handed the story to another persona. The last part is there because
#: other sections tell a builder to ask before it does certain things (edit a frozen
#: file, for one), and "go on without an answer" must not read as leave to do them.
_UNANSWERED_PREAMBLE = (
    "Work on this story stopped earlier to ask the operator what is quoted below. "
    "Nobody answered in time, so the factory counted each attempt that asked as a "
    "failed one. Verbatim:"
)

_UNANSWERED_NEXT = (
    "Do not ask it again: another question that nobody answers costs another "
    "attempt. Where another part of this prompt tells you to ask under "
    "`## OPERATOR QUESTION` about the same thing, as the prior attempt evidence "
    "may, follow this section instead. Settle it yourself on your best reading of "
    "the story, the plan and the standards, do the work, and state the assumption "
    "you made in your final message.\n\n"
    "Silence is not permission. If the question was whether you may do something "
    "that these instructions or the standards tell you to ask about first, do not "
    "do it. If it was about something that no change of yours could satisfy, do "
    "not build against that. Either way, do the rest of the story without it, and "
    "say in your final message what you left out and why."
)

_NOTHING_FAILED_LOUDLY = (
    "No failing gate output and no judge feedback were recorded for this "
    "attempt."
)

#: Closes the evidence when a gate of the last verified attempt ran and failed. A
#: retry that could not reproduce such a failure called it a fault of the host,
#: returned the tree unchanged, and spent its attempt on the same failure. The gate
#: sets a git identity (`BwrapGateExecutor._identity_env`) that no builder can see
#: from its own sandbox, so the text carries a line that sets the same things, for
#: the reason `_GATE_BOUNDARY` does: a described mechanism is worse than silence.
#: The line starts from an empty environment because the gate drops every name
#: outside `SCRUBBED_ENV_ALLOWLIST`: a variable the builder exported would make the
#: test pass here and leave it failing there. It puts back `PATH`, `LANG` and the uv
#: cache, which both sandboxes have; a declared cache's variable is in both too, but
#: only the manifest knows its name. `tests/test_prompt.py` runs the line and
#: compares it with the gate.
#:
#: A test the story has nothing to do with may be one that comes and goes. There the
#: text says to leave it and stop, because the next gate run settles it, and a test
#: that keeps failing reaches the operator when the ladder runs out
#: (`ladder.next_action`). It says not to ask: a question stops the whole epic until
#: it is answered or expires, and an expired one costs the node the attempt.
#:
#: Only for `FAIL`. After a gate that never started, a manifest that would not
#: parse or a gate that wrote into the worktree, this would be the wrong advice.
_GATE_FAILURE_NOT_SEEN_HERE = """### If the gate failure does not happen here

The gate ran in the factory's own sandbox, not in this one. There `HOME` is empty,
nothing you exported exists, and the git identity variables are set, which outrank
any `git config user.name`. Run the failing test, not the whole gate, the same way:

```bash
env -i PATH="$PATH" ${LANG:+LANG="$LANG"} ${UV_CACHE_DIR:+UV_CACHE_DIR="$UV_CACHE_DIR"} \\
  HOME="$(mktemp -d)" \\
  GIT_AUTHOR_NAME="Ergane Gate" GIT_AUTHOR_EMAIL=gate@ergane.local \\
  GIT_COMMITTER_NAME="Ergane Gate" GIT_COMMITTER_EMAIL=gate@ergane.local \\
  bash -c '<the failing test>'
```

The gate also sets each variable the manifest already names under `caches:`. If
there is one, add it to the line as `NAME="$NAME"`.

If this story added or changed the failing test, or changed anything that test
runs, a failure that does not happen here is still this node's to fix, not a fault
of the host to set aside. Look for what differs between the two, and change the
code or the test so that it passes in both. Do not return the tree unchanged: the
same gate runs on the same code again, and that spends this attempt. If it cannot
be made to pass in both, ask under `## OPERATOR QUESTION`.

If this story did neither, and the test passes with the line above, it may be a
test that fails only some of the time. When it failed in more than one attempt
above, first look again for a way your change could cause it. If there is none, do
not edit the test and do not ask about it. Finish what is left of the story, name
the test and what you ran in your final message, and stop. The factory runs the
gates again, and a test that keeps failing reaches the operator without your
asking."""

#: 045-US3: why an output-check failure comes with neither a failing gate nor
#: judge feedback beside it. `judge_required` skips the judge the moment this
#: check fails, by design — so an attempt shown only gates and judge feedback
#: was shown nothing at all, which is what `_NOTHING_FAILED_LOUDLY` used to say
#: to four consecutive attempts failing on a byte-identical `has_diff: false`.
_OUTPUT_CHECK_PREAMBLE = (
    "The output check refused this attempt before the judge was asked, which is "
    "why no judge feedback follows. What it recorded is the whole reason the "
    "attempt failed:"
)

#: FR-004's failure: the node produced nothing, and a green suite over an
#: untouched worktree says so in no other way.
_NO_DIFF_AGAINST_BASE = (
    "There is no diff against the base ref: nothing was committed to the node "
    "branch and nothing was left uncommitted in the worktree. Whatever this "
    "attempt did, none of it is in the tree the factory reads."
)

#: The read scope's failure (R7): its proof of work is a declared artifact.
_ARTIFACTS_MISSING = (
    "The declared artifacts are missing or empty. Every path this node was "
    "expected to produce:"
)

#: 045 FR-001's failure, rendered as the list of what to remove. The rule beside
#: each path is the actionable half: "which rule refused this?" is the question
#: the next attempt has to answer before it can shrink its diff. A rule may ask
#: for something else: a file with an unresolved conflict stays in the diff.
_HYGIENE_REFUSED = (
    "The diff carries paths it may not carry, so it was refused rather than "
    "judged. Every offending path, with the rule that refused it — take these "
    "out of the diff, or do what the rule beside the path says:"
)

#: 045 FR-003's failure. Named files rather than a bare total, because "your
#: diff is 2.1 MB" starts a hunt that "`.ergane/homes/chat.json` is 1.4 MB"
#: ends. The wording stays clear of this component's forbidden vocabulary
#: (`tests/test_final_sweep.py`, D-021): a diff too large for one prompt is a
#: judgeability limit, and nothing here is a spending control.
_SIZE_REFUSED = (
    "The diff is larger than the judge may be shown, so it was refused unread "
    "rather than judged on an abridged copy. Its total, the limit it ran past, "
    "the commit it was measured from, and the files that account for most of it, "
    "biggest first:"
)

#: The reachable residue: `decide_passed` refuses a write scope the persona
#: registry never defined, and records nothing else about it. Silence there
#: would be this story's own defect one branch further in.
_OUTPUT_CHECK_UNEXPLAINED = (
    "The check recorded no reason of a shape this prompt knows how to quote, "
    "which usually means the node ran under a write scope the persona registry "
    "does not define. The record itself is in the verification store for this "
    "attempt."
)

#: 084 FR-007. What a `DIRTIED_WORKTREE` gate has to be told about, and why the
#: paths come with it. The gate exited 0, so its own tail says the run was fine
#: and reads as evidence that nothing went wrong; the refusal is entirely in a
#: set of paths that lived only on `GateResult.worktree_writes` until this
#: story rendered them. The wording points at the gate command rather than at
#: the code the gate measured, because that is where the fix is — an agent
#: shown a green log under a red verdict will otherwise go looking in its own
#: work. It deliberately does not mention declaring the writes in a manifest:
#: the config gate parses a node's manifest with the worker's installed parser
#: rather than the worktree's, so advice to declare a key an older worker does
#: not know turns one refusal into a `CONFIG_ERROR` in 0.0s before any gate
#: runs (`factory.yaml:38-42` records 020/US1 dying four times to prove it).
_GATE_WROTE_INTO_THE_WORKTREE = (
    "changed the node worktree while it ran, and the judge's patch is assembled "
    "from that worktree afterwards — so this gate edited the evidence it was "
    "scored on, which is why it did not pass despite its exit code. The gate "
    "command needs fixing, not the code it measured. Edit it only if your story "
    "declares the gate manifest, and otherwise ask for the change under "
    "`## OPERATOR QUESTION`. Every path it wrote:"
)

#: Said under the judge's quoted feedback when it reports a criterion no diff can
#: meet. The quote alone left the builder to spend its remaining attempts on a
#: decision only the operator can make, while a question costs none. Conditional
#: twice over: the report is recognised by its wording, which an ordinary failure
#: can share, and the judge can be wrong about what is possible.
_CRITERION_MAY_BE_UNSATISFIABLE = (
    "The judge reported a criterion it believes cannot be satisfied as written. "
    "If you agree that no change you could make would satisfy it, do not build "
    "another attempt against it: ask under `## OPERATOR QUESTION`, naming the "
    "criterion. If you can satisfy it, do so."
)

# --- section headings ---------------------------------------------------------

_STORY_HEADING = "## Story"
_PLAN_HEADING = "## Plan"
_SLICE_HEADING = "## Your task slice"
_FROZEN_HEADING = "## Frozen contract files"
_EVIDENCE_HEADING = "## Prior attempt evidence"
_LANDING_HEADING = "## Landing rejection"
#: 008-US2: the dedicated section an operator's answer renders under (FR-003).
#: Distinct from `_EVIDENCE_HEADING` (the ladder's verdict) and from the agent's
#: own `## OPERATOR QUESTION` marker — the answer is neither the agent's question
#: nor the gates' verdict, so it has its own heading.
_ANSWER_HEADING = "## Operator answer"
#: What it renders under when the question expired: no answer may seem to follow.
_UNANSWERED_HEADING = "## A question nobody answered"

# --- requirement keys ---------------------------------------------------------

#: A story key as the deriver mints it (`US1`); the number is what a heading
#: names, in the spec and in `tasks.md` alike.
_STORY_KEY_RE = re.compile(r"^US(\d+)$")

_FR_KEY_RE = re.compile(r"^FR-\d+$")


def _standards_source_section(
    node: WorkNode, resolution: StandardsResolution
) -> str:
    """The source record, and the text itself (118 FR-008/FR-009).

    One paragraph naming the arm the resolution travelled by — the archived
    prompt is the record of what an attempt was actually told, and this is
    what makes the standards half of it auditable (trap 8). On either arm the
    resolved document is quoted verbatim beneath the note: on the landing
    branch it is the correction a pinned tree cannot hold, on the fallback it
    is what was actually read, and the quote of a pinned copy is the same bytes
    the agent finds on disk either way.

    Rendering off the record's own `source` keeps the two arms exhaustive: an
    unknown source is refused rather than silently dropped.
    """
    if resolution.source == STANDARDS_SOURCE_LANDING:
        return _STANDARDS_LANDED_NOTE + f"\n\n{_quote(resolution.text)}"
    if resolution.source == STANDARDS_SOURCE_PINNED:
        return _STANDARDS_PINNED_NOTE.format(detail=resolution.detail) + (
            f"\n\n{_quote(resolution.text)}"
        )
    raise PromptAssemblyError(
        f"node '{node.id}': standards resolution names unknown source "
        f"{resolution.source!r}",
        document=SPEC_DOCUMENT,
    )


#: Any run of backticks, so a quoted gate tail can be fenced by something longer
#: than anything inside it — the tail travels verbatim or not at all.
_BACKTICKS_RE = re.compile(r"`+")


def build_attempt_prompt(
    *,
    node: WorkNode,
    epic_id: str,
    spec_text: str,
    plan_text: str,
    tasks_text: str,
    standards: str | None = None,
    standards_resolution: StandardsResolution | None = None,
    prior_attempts: Sequence[AttemptEvidence] = (),
    landing_evidence: LandingEvidence | None = None,
    operator_answer: OperatorAnswer | None = None,
    output_check_command: str | None = None,
    output_ceiling: OutputCeiling | None = None,
    frozen_files: Mapping[str, str] | None = None,
    story_record_only: bool = False,
) -> str:
    """Assemble one attempt's prompt (contracts/prompt-assembly.md § Prompt shape).

    Pure: the four texts, the optional standards *path* (not the document — the
    agent reads that in its own worktree, where `prepare_worktree` has already
    confirmed it exists), the optional standards *resolution* the dispatch path
    resolved before calling (118 US3: which copy the agent is being pointed at,
    and where it came from, already read — never fetched here), and the prior
    attempts already in workflow state are the whole input. Same inputs, same
    bytes.

    `standards_resolution` names the source the standards text came from
    (FR-009): the section notes `landing-branch` or `pinned-tree` — with the
    fallback's own reason quoted — so the archived prompt is an auditable
    record of what an attempt was told and why that version. A None resolution
    assembles the standards section exactly as it stood before 118, unchanged
    byte for byte.

    `landing_evidence` is the US2 recovery input: a queue rejection quoted into
    the attempt's prompt so the re-driven node is shown the outcome, the queue
    history and (for a conflict) the conflicted file list verbatim. Absent on a
    first dispatch, so an untouched graph assembles byte-identical prompts.

    `operator_answer` is 008-US2's return path: the question the previous
    attempt asked and the operator's verbatim answer, rendered under a
    dedicated section distinct from the verification-evidence section (FR-003).
    A question that expired (and re-entered the ladder as a FAIL) renders no
    answer section. It renders one quoting the question and saying that nobody
    answered it, which closes the prompt, after the evidence. Absent when no
    question led to this attempt, and after an expiry in a history recorded before
    the workflow carried one.

    `output_check_command` is the dispatch-pinned invocation of the same output
    check the factory will apply. It is absent from offline prompt validation,
    which has no prepared base ref, and present on real attempts so the agent
    and factory measure identical inputs before the expensive handoff suite and
    again before return.

    From 269 it renders only for histories recorded before this spec: a builder
    has no factory CLI to run — on Ergane it ran its own unfinished copy, and
    on any other target there was nothing to run — so the command was a
    instruction to dig for one. `output_ceiling` replaces it with the three
    facts the factory's own check will read (the frozen base ref, the write
    scope and the ceiling in bytes), and says the factory measures natively
    after the attempt returns. The ceiling carried is the same value the old
    command carried: the granted output bytes when a complete-input grant is
    admitted, otherwise the request's ordinary refusal bytes. `output_ceiling`
    wins when both are given, and a prompt given neither renders exactly the
    bytes it rendered before 269.

    `story_record_only` narrows the plan's Refinement Record to the node's own
    story's entry (271, D-084): every other story's entry is removed as its own
    lines and the preamble says so. A plan with no record, or one whose record
    holds only this story, renders the bytes it renders with the flag off, which
    is the default and what a history recorded before 271 is handed.

    Raises `PromptAssemblyError` when the spec declares no section for one of the
    node's `requirement_keys`, or when `tasks.md` has no phase naming the node's
    story — the dispatch fails there, before a key is issued. With
    `story_record_only` it also raises, naming `plan.md` and the story, when the
    record cannot be narrowed; it never falls back to the whole record.
    """
    if standards_resolution is not None and not standards:
        raise PromptAssemblyError(
            f"node '{node.id}': a standards resolution arrived but the repo "
            "declares no standards path; the resolution has nothing to attach to",
            document=SPEC_DOCUMENT,
        )

    sections = _requirement_sections(node, spec_text)
    slice_text = _task_slice(node, tasks_text)
    plan = plan_text
    if story_record_only:
        try:
            plan = narrow_to_story(plan_text, node.story_key)
        except ValueError as error:
            raise PromptAssemblyError(
                f"node '{node.id}': the Refinement Record cannot be narrowed to "
                f"{node.story_key}: {error}",
                document=PLAN_DOCUMENT,
            ) from error
    plan_preamble = (
        _PLAN_PREAMBLE
        if plan == plan_text
        else _PLAN_PREAMBLE_STORY_RECORD.format(story_key=node.story_key)
    )

    parts = [
        _ROLE.format(
            epic_id=epic_id,
            node_id=node.id,
            story_key=node.story_key,
            branch=branch_name(epic_id, node.id),
        ),
        _INNER_LOOP,
        _OUTER_LOOP,
        # Unconditional (101 FR-003): the tmpfs `HOME` is a property of the gate
        # boundary, not of what a repository declares, so it sits in the fixed
        # sections beside the two loops rather than behind any input. There is
        # no manifest here to make it conditional on, and that is deliberate.
        _GATE_BOUNDARY,
    ]
    if output_ceiling is not None:
        parts.append(
            _OUTPUT_CEILING.format(
                base_ref=output_ceiling.base_ref,
                write_scope=output_ceiling.write_scope,
                limit_bytes=output_ceiling.limit_bytes,
                limit_kib=output_ceiling.limit_bytes // 1024,
            )
        )
        if output_ceiling.generated_paths:
            patterns = "\n".join(f"- `{glob}`" for glob in output_ceiling.generated_paths)
            parts.append(_NOT_COUNTED.format(patterns=patterns))
    elif output_check_command is not None:
        parts.append(_OUTPUT_PREFLIGHT.format(command=output_check_command))
    parts.append(_OPERATOR_QUESTION.format(window_minutes=FERRY_WINDOW_MINUTES))
    if standards:
        parts.append(_STANDARDS.format(standards=standards))
        if standards_resolution is not None:
            parts.append(_standards_source_section(node, standards_resolution))
    parts.append("\n\n".join([_STORY_HEADING, _STORY_PREAMBLE, *sections]))
    parts.append("\n\n".join([_PLAN_HEADING, plan_preamble, plan.strip()]))
    parts.append("\n\n".join([_SLICE_HEADING, _SLICE_PREAMBLE, slice_text]))
    if frozen_files:
        listing = "\n".join(
            f"- `{path}` — landed by `{frozen_files[path]}`"
            for path in sorted(frozen_files)
        )
        parts.append(
            _FROZEN_HEADING + "\n\n"
            "These files are landed by a contract story that other stories build\n"
            "against in parallel. Build against them; do not edit them.\n\n"
            + listing + "\n\n"
            "If one of them must change for your story to work, stop and ask under\n"
            "`## OPERATOR QUESTION`, naming the file and the change. An attempt that\n"
            "edits one is refused."
        )
    if landing_evidence is not None:
        parts.append(_landing_section(landing_evidence))
    if operator_answer is not None and not operator_answer.unanswered:
        parts.append(_answer_section(operator_answer))
    if prior_attempts:
        parts.append(_evidence_section(prior_attempts))
    # After the evidence, which can tell a builder to ask the operator: that advice
    # may be what led to the question nobody answered, and must not be the last word.
    if operator_answer is not None and operator_answer.unanswered:
        parts.append(_unanswered_section(operator_answer))

    return "\n\n".join(parts) + "\n"


# --- the spec's own words (verbatim) ------------------------------------------


def _requirement_sections(node: WorkNode, spec_text: str) -> list[str]:
    """Each of the node's requirement keys as the spec wrote it, in node order.

    `requirement_keys` is the fence, fixed at derivation and identical to what
    the judge will later score against: the story plus the FRs it implements,
    and no sibling's business.
    """
    lines = spec_text.splitlines()
    in_code = mask_fences(lines)

    sections: list[str] = []
    seen: set[str] = set()
    for key in [node.story_key, *node.requirement_keys]:
        if key in seen:
            continue
        seen.add(key)
        sections.append(_requirement_text(node, key, lines, in_code))
    return sections


def _requirement_text(
    node: WorkNode, key: str, lines: Sequence[str], in_code: Sequence[bool]
) -> str:
    """One requirement's source text, or a refusal naming the key."""
    story = _STORY_KEY_RE.match(key)
    if story:
        text = _first_section(lines, in_code, _names_story(story.group(1)))
        if text is None:
            raise PromptAssemblyError(
                f"node '{node.id}': the specification declares no section for "
                f"user story {key}; an attempt cannot be told to implement a "
                "story it is not shown",
                document=SPEC_DOCUMENT,
            )
        return text

    if _FR_KEY_RE.match(key):
        text = _bullet(lines, in_code, key)
        if text is None:
            raise PromptAssemblyError(
                f"node '{node.id}': the specification declares no requirement "
                f"{key}, which this node was dispatched to implement",
                document=SPEC_DOCUMENT,
            )
        return text

    raise PromptAssemblyError(
        f"node '{node.id}': requirement key {key!r} is neither a user story "
        "(US<n>) nor a functional requirement (FR-<n>)",
        document=SPEC_DOCUMENT,
    )


def _names_story(number: str) -> Callable[[str], bool]:
    """Does this heading's text name user story `number`?

    Matched on the number the heading states, never on position: the spec's
    `### User Story 3 - ...` and `tasks.md`'s `## Phase 4: User Story 3 - ...`
    are the same story, and deleting a story renumbers neither.
    """
    pattern = re.compile(rf"\bUser Story\s+{number}(?!\d)")
    return lambda heading: pattern.search(heading) is not None


def _first_section_bounds(
    lines: Sequence[str], in_code: Sequence[bool], names: Callable[[str], bool]
) -> tuple[int, int] | None:
    """Where the first section whose heading `names` accepts starts and stops.

    Half-open, in line indices: `[start, end)`, `start` being the heading line
    itself. The section runs to the next heading at the same level or shallower,
    and the scan is fence-masked: a heading quoted inside a fenced block — the
    tasks template quotes its own — is text *about* a section, so it neither
    opens one nor ends the one it sits inside.

    Bounds rather than text, because two callers need two different things out
    of one scan. The assembler wants the words; 044's slice-coverage lint wants
    to know which lines of the whole document fell inside a slice and which fell
    outside every one. Cutting the text and then searching for it again would be
    a second answer to "where does this section stop", which is the duplication
    044 FR-004 exists to forbid.
    """
    for index, line in enumerate(lines):
        if in_code[index]:
            continue
        header = HEADER_RE.match(line)
        if header is None or not names(header.group(2)):
            continue
        return index, section_end(lines, in_code, index, level=len(header.group(1)))
    return None


def _first_section(
    lines: Sequence[str], in_code: Sequence[bool], names: Callable[[str], bool]
) -> str | None:
    """The first section whose heading `names` accepts, verbatim, or None."""
    bounds = _first_section_bounds(lines, in_code, names)
    if bounds is None:
        return None
    start, end = bounds
    return "\n".join(lines[start:end]).strip()


def _bullet(lines: Sequence[str], in_code: Sequence[bool], key: str) -> str | None:
    """One `- **FR-###**: ...` bullet with everything indented under it, verbatim.

    Verbatim rather than the criteria parser's normalized body: this text is
    quoted to the agent, and re-wrapping a requirement is the smallest possible
    version of paraphrasing one.
    """
    opener = re.compile(rf"^-\s+\*\*{re.escape(key)}\*\*:")
    for index, line in enumerate(lines):
        if in_code[index] or not opener.match(line):
            continue
        return "\n".join(lines[index : item_end(lines, index, len(lines))]).rstrip()
    return None


# --- the task slice (R9) ------------------------------------------------------


def task_slice_bounds(node: WorkNode, tasks_text: str) -> tuple[int, int]:
    """Which lines of `tasks.md` this node's slice is cut from, or a refusal.

    Half-open line indices into `tasks_text.splitlines()`, `start` being the
    phase heading itself. Public because the slice's *extent* is a fact about
    dispatch that a check running before dispatch needs: 044's slice-coverage
    lint answers "does this task line reach an agent, and which one" by asking
    where every slice begins and ends, and the only answer that cannot drift
    from dispatch is the one dispatch itself computes (044 FR-004).

    Raises `PromptAssemblyError` in exactly the two cases `_task_slice` does,
    with the same words — it is the same call.
    """
    story = _STORY_KEY_RE.match(node.story_key)
    if story is None:
        raise PromptAssemblyError(
            f"node '{node.id}': story key {node.story_key!r} is not a user story "
            "key (US<n>), so no task slice can be found for it",
            document=TASKS_DOCUMENT,
        )

    lines = tasks_text.splitlines()
    bounds = _first_section_bounds(
        lines, mask_fences(lines), _names_story(story.group(1))
    )
    if bounds is None:
        raise PromptAssemblyError(
            f"node '{node.id}': tasks.md declares no phase naming user story "
            f"{node.story_key}, so this node has no task slice to work (FR-006)",
            document=TASKS_DOCUMENT,
        )
    return bounds


def _task_slice(node: WorkNode, tasks_text: str) -> str:
    """The phase section of `tasks.md` whose heading names this node's story.

    The one input the grammar cannot make structural — a spec author can write a
    story and forget its phase — so it is the one input with an explicit failure
    rule: no findable slice, no dispatch.
    """
    start, end = task_slice_bounds(node, tasks_text)
    return "\n".join(tasks_text.splitlines()[start:end]).strip()


# --- landing rejection evidence (US2) -----------------------------------------


def _landing_section(evidence: LandingEvidence) -> str:
    """The recovery attempt's landing-rejection section (plan.md § US2).

    Names the classified outcome, then quotes the queue history in order, and —
    for a conflict — the conflicted file list the debugger persona must resolve
    (FR-006). History entries are rendered one per line; nothing is summarized or
    paraphrased (002's verbatim discipline, applied to the queue's word).

    US2: for `CHECKS_FAILED`, each failing check is quoted with its run URL and
    the verbatim fetched tail, or with the note that the log was unavailable.
    """
    blocks: list[str] = [_LANDING_HEADING, _LANDING_PREAMBLE]
    history = "\n".join(
        f"- {entry.at} {entry.outcome.value}" for entry in evidence.queue_history
    )
    blocks.append(f"Outcome: `{evidence.outcome.value}`\n\nQueue history:\n{history}")
    if evidence.failing_checks:
        check_blocks: list[str] = []
        for check in evidence.failing_checks:
            lines = [f"- **{check.name}**: {check.url}"]
            if check.log_tail:
                lines.append("  Failing log tail:")
                lines.extend(f"    {line}" for line in check.log_tail.splitlines())
            if check.note:
                lines.append(f"  {check.note}")
            check_blocks.append("\n".join(lines))
        blocks.append(
            "Failing required checks (name, run URL, and verbatim log tail):\n"
            + "\n".join(check_blocks)
        )
    if evidence.conflicted_files:
        files = "\n".join(f"- {name}" for name in evidence.conflicted_files)
        blocks.append(
            f"Conflicted files (resolve these conflict markers):\n{files}"
        )
    if evidence.base_unmoved:
        blocks.append(_BASE_UNMOVED_NOTICE)
    return "\n\n".join(blocks)


# --- operator answer (008-US2 FR-003) -----------------------------------------


def _answer_section(answer: OperatorAnswer) -> str:
    """The re-dispatch's operator-answer section (spec FR-003).

    The question the previous attempt asked and the operator's verbatim answer,
    under a heading distinct from the verification-evidence section. Both texts
    travel verbatim — the question is what the agent itself wrote, the answer is
    the operator's decision, and the agent must proceed on it (008 FR-010).
    """
    return "\n\n".join(
        [
            _ANSWER_HEADING,
            _ANSWER_PREAMBLE,
            f"Question:\n\n{_quote(answer.question_text)}",
            f"Answer:\n\n{_quote(answer.answer_text)}",
        ]
    )


def _unanswered_section(answer: OperatorAnswer) -> str:
    """What the attempt after an expired question is told: no answer, and go on."""
    return "\n\n".join(
        [
            _UNANSWERED_HEADING,
            _UNANSWERED_PREAMBLE,
            _quote(answer.question_text),
            _UNANSWERED_NEXT,
        ]
    )


# --- prior failure evidence (002 FR-006) --------------------------------------


def _evidence_section(prior_attempts: Sequence[AttemptEvidence]) -> str:
    blocks = [
        _attempt_block(position, evidence)
        for position, evidence in enumerate(prior_attempts, start=1)
    ]
    # Not simply the last entry: one with no result is a launch that never reached
    # an agent (`_LaunchFailed`), so the failure before it is still unanswered.
    verified = [e.result for e in prior_attempts if e.result is not None]
    if verified and any(
        gate.status is GateStatus.FAIL for gate in verified[-1].gate_results
    ):
        blocks.append(_GATE_FAILURE_NOT_SEEN_HERE)
    return "\n\n".join([_EVIDENCE_HEADING, _EVIDENCE_PREAMBLE, *blocks])


def _attempt_block(position: int, evidence: AttemptEvidence) -> str:
    """One prior attempt: how it ended, what failed, and what the judge said.

    Failing gates only — a green gate's output is noise in a prompt whose whole
    job is to say what went wrong — and every tail is fenced by a run of
    backticks longer than any inside it, so quoting cannot swallow the quote.

    A gate that dirtied the worktree gets a second block beside its tail (084
    FR-007), because its tail cannot explain it: the command exited 0 and its
    output says so. The block sits inside the same loop and beside the same
    gate, so an attempt whose two gates each wrote different paths attributes
    each set to the command that wrote it — the whole point of attributing
    `worktree_writes` to a gate in the first place. It renders off the record's
    own field, so a gate that wrote nothing gains nothing: an empty fence under
    a heading is the noise this docstring's first sentence refuses.
    """
    result = evidence.result
    attempt = position if result is None else result.attempt

    head = f"### Attempt {attempt} — terminated `{evidence.termination.value}`"
    if evidence.usage_window_spent:
        return f"{head}\n\n{_USAGE_WINDOW_STOP}"
    if result is None:
        return f"{head}\n\n{_NO_EVIDENCE_RECORDED}"

    parts = [f"{head}, verdict {result.verdict.value}"]
    for gate in result.gate_results:
        if gate.status is GateStatus.PASS:
            continue
        exited = "no exit code" if gate.exit_code is None else f"exit {gate.exit_code}"
        parts.append(
            f"Gate `{gate.name}` (`{gate.command}`) — {gate.status.value}, "
            f"{exited}:\n\n{_quote(gate.output_tail)}"
        )
        if gate.worktree_writes:
            parts.append(_gate_writes_block(gate))

    # Between the gates and the judge, because that is the order verification
    # produced it in (`workflow.py`: gates → check_output → judge_required).
    if not result.output_check.passed:
        parts.append(_output_check_block(result.output_check))

    judge = result.judge
    if judge is not None and judge.feedback.strip():
        # The one transform this module makes to evidence, and it is narrower
        # than it looks (102 US3, FR-009): a sentence proposing the acceptance
        # criteria be changed is withheld and replaced by the notice that says
        # so, and everything else — including the judge reporting that a
        # criterion cannot be satisfied at all — arrives byte-for-byte. A
        # remediation an agent is told to follow is a remediation an agent will
        # follow, and the criteria are the one thing it may not touch. The
        # withheld text is on the verdict still, for the operator's surfaces.
        screened = screen_feedback(judge.feedback)
        parts.append(f"Judge — {judge.outcome.value}:\n\n{_quote(screened.carried)}")
        if screened.unsatisfiable_reports:
            parts.append(_CRITERION_MAY_BE_UNSATISFIABLE)

    if len(parts) == 1:
        parts.append(_NOTHING_FAILED_LOUDLY)
    return "\n\n".join(parts)


def _gate_writes_block(gate: GateResult) -> str:
    """What one gate wrote into the node worktree, quoted (084 FR-007).

    The gate is named again beside its command rather than left implied by
    position: two gates of one attempt can each carry writes, and "which
    command do I fix?" is the first question the next attempt has to answer.
    The paths are quoted the way a gate tail is — one per line, inside a fence —
    because a path is an instruction and a count is only a description.
    Straight off `gate.worktree_writes`, never re-derived here: the tree that
    was measured is gone by the time this renders, and a second opinion about
    it could only be a worse one.
    """
    listing = "\n".join(gate.worktree_writes)
    unnamed = gate.writes_counted - len(gate.worktree_writes)
    if unnamed:
        listing += f"\n({unnamed} more path(s), not listed)"
    return (
        f"Gate `{gate.name}` (`{gate.command}`) {_GATE_WROTE_INTO_THE_WORKTREE}"
        f"\n\n{_quote(listing)}"
    )


def _output_check_block(check: OutputCheck) -> str:
    """What the output check refused, quoted rather than described (045 FR-005).

    The check is the only decider whenever it fails — `judge_required` skips the
    judge, correctly, so there is no second opinion to render — and before this
    block existed that made a failed check the one verdict the next attempt was
    never told. `033-ergane-install/us2` failed four times on a byte-identical
    `has_diff: false` and read "No failing gate output and no judge feedback
    were recorded" each time.

    Every recorded shape renders, and each renders its own evidence: an empty
    diff, missing artifacts, US1's offending paths with the rules that refused
    them, US2's total-limit-and-files. They compose rather than exclude, because
    `check_output` can record more than one of them for the same attempt and a
    block that stopped at the first would send the next attempt back for the
    second.

    Values come out of the record, never out of this module's constants — the
    limit especially. A refusal stored under a cap that has since moved has to
    be read under the cap it was refused by, which is why `DiffSizeRefusal`
    carries one at all.
    """
    reasons: list[str] = []

    if not check.has_diff:
        reasons.append(_NO_DIFF_AGAINST_BASE)

    if check.artifacts_present is False:
        declared = "\n".join(check.expected_artifacts) or "(none declared)"
        reasons.append(f"{_ARTIFACTS_MISSING}\n\n{_quote(declared)}")

    if check.hygiene_violations:
        reasons.append(
            f"{_HYGIENE_REFUSED}\n\n{_quote(_hygiene_listing(check.hygiene_violations))}"
        )

    if check.size_refusal is not None:
        reasons.append(
            f"{_SIZE_REFUSED}\n\n"
            f"{_quote(_size_listing(check.size_refusal, check.generated))}"
        )

    if not reasons:
        reasons.append(_OUTPUT_CHECK_UNEXPLAINED)

    head = f"Output check — FAILED, write scope `{check.write_scope}`:"
    return "\n\n".join([head, _OUTPUT_CHECK_PREAMBLE, *reasons])


def _hygiene_listing(violations: Sequence[HygieneViolation]) -> str:
    """One line per refused path, in the order the check recorded them."""
    return "\n".join(
        f"{violation.path} — {violation.rule}" for violation in violations
    )


def _size_listing(refusal: DiffSizeRefusal, generated: GeneratedFiles | None = None) -> str:
    """The refusal's own numbers: how far over, from which commit, and what spent it.

    Bytes, the unit the cap is in — a file of forty very long lines can cost
    more of the budget than one of four hundred short ones, and a figure in the
    wrong unit sends the next attempt after the wrong file.
    """
    lines = [
        f"total: {refusal.total_bytes} bytes",
        f"limit: {refusal.limit_bytes} bytes",
        f"measured from base: {refusal.base_sha or 'not recorded'}",
    ]
    if refusal.largest_files:
        lines.append("largest files:")
        lines.extend(
            f"  {entry.path}: {entry.size_bytes} bytes"
            for entry in refusal.largest_files
        )
    if generated is not None:
        lines.append(
            f"not counted: {generated.total_bytes} bytes in {generated.files} "
            "generated file(s), largest:"
        )
        lines.extend(
            f"  {entry.path}: {entry.size_bytes} bytes"
            for entry in generated.largest_files
        )
    return "\n".join(lines)


def _quote(text: str) -> str:
    """Fence `text` without altering a byte of it."""
    longest = max((len(run) for run in _BACKTICKS_RE.findall(text)), default=0)
    fence = "`" * max(3, longest + 1)
    body = text if text.endswith("\n") else text + "\n"
    return f"{fence}text\n{body}{fence}"
