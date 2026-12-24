# `ergane spec`

> work with specs: list, validate, derive, new, landed

Everything that happens to a spec before an epic exists. Five verbs, none of
which dispatch anything — `spec` compiles and inspects; `build` and `roadmap`
dispatch.

```
ergane spec list      [<specs-root>] [--json]
ergane spec validate  <spec-dir> [--target-repo PATH] [--specs-root DIR] [--json]
ergane spec derive    <spec-dir> --target-repo PATH [--specs-root DIR] [-o FILE] [--delta] [--json]
ergane spec new       <slug> --target-repo PATH [--specs-root DIR] [--title TEXT] [--fixes KEY]...
ergane spec landed    <spec-dir> [--default-branch BRANCH] [--no-fetch] [--json]
```

---

## `ergane spec list`

Every spec's state and what blocks each one.

| argument | default | meaning |
| --- | --- | --- |
| `<specs_root>` | `specs` | the specs root to scan |
| `--json` | | print the roadmap and readiness documents instead of the table |

The table is the answer to "what is in the corpus and what could move". For
what the floor is doing *right now*, including running epics, use
[`ergane status`](status.md) instead — it is a superset.

---

## `ergane spec validate`

Run every registered check over one spec directory, and refuse if any of them
refuses.

| argument | default | meaning |
| --- | --- | --- |
| `<spec_dir>` | — | the feature directory holding `spec.md` |
| `--target-repo` | `/srv/factory/targets/short-links` | worker-host path to the target repo |
| `--specs-root` | `specs` | where the worker finds feature specs |
| `--json` | | print a JSON report instead of the human summary |

**Mind the `--target-repo` default.** It is a path that does not exist on most
hosts. Layers that read the target repository skip themselves and say so rather
than refusing, but you are then validating with fewer layers than you think.
When the answer matters, pass it:

```bash
ergane spec validate specs/072-a-stale-anchor-fails-validate-not-the-attempt \
  --target-repo "$PWD"
```

### What the output means

`spec validate` also reads an optional `## Refinement Record` in `plan.md`.
Legacy trios without it get one skipped note and keep their existing
eligibility; an opted-in record is checked for story coverage, safe existing
references, declared write ownership, unresolved questions and the literal
development/handoff/independent/release boundaries. The read-only checker does
not execute declarations and does not approve semantics.

Most layers read the files in the target checkout. `landing_reachability` asks a
different question: is each cited file on the branch the work will be built from?
A `path:NN` citation of a file that is in the checkout but not on the declared
landing branch is refused in a `draft` or `ready` spec. A file that is only named,
without a line number, is an advisory in whichever document names it, because the
story may be there to create it. Land the file first, run `git fetch` if it has
landed since, or re-author the plan. The layer reads `origin/<landing_branch>` as
the clone last saw it and never fetches. It is "not checked" when the target is
not a git repository, has no readable manifest, or holds no such ref. Documents
under the specs root are left out, because they land with the spec, and so are
files git ignores, because they are in no commit.

An edit to a story that has already landed is named by an advisory from the
`landed_drift` layer. Changing the story's scenarios, the requirements it
implements or its work-graph declaration (`persona` aside) reopens it: the next
dispatch builds it again on a base that already contains its work, where no diff
can satisfy it. The advisory gives the landing commit, which part changed and the
two ways out: put the new work under a new story number, or restore the landed
text. It is asked of `draft` and `ready` specs whose work graph compiles, and it
reads the target repository as it stands, without fetching.

The command speaks in three registers, and they are not interchangeable:

| register | prefix | reaches the exit code |
| --- | --- | --- |
| refusal | `ergane spec validate — refusal: [layer] …` | **yes**, exit 1 |
| advisory | `ergane spec validate — advisory: [layer] …` | no |
| noted, not a refusal | `ergane spec validate — noted, not a refusal: …` | no |
| layer not checked | `ergane spec validate — layer 'x' not checked: …` | no |

A spec that prints advisories and notes still exits 0. "Not checked" is the one
to read carefully — it means a layer had no input, not that it passed. A
document nobody opened has no findings, and treating that as a clean bill of
health is how a check comes to be trusted for something it never did.

When `--target-repo` is a checkout that lacks commits its landing branch has, a
note says how many. Anchors were then checked against older code, so pull and run
it again. It reads the branch as last fetched, and `--json` does not carry it.

A `**Status**:` line in the body that opens with a state word other than the
frontmatter's `state` is an advisory on the `frontmatter` layer. The roadmap
reads only the frontmatter, so delete the line or make it agree.

A clean run ends with the all-pass sentence and, beneath it, a report of exactly
what the judge will be shown for each node: the diff, the criteria (each story's
own scenarios), and the declared gates. The report ends with warnings that never
reach the exit code: a Then clause that rests only on the test its scenario
promises, and one that gives an approximate figure ("about 5 minutes", "toward
~2m40s"), which a judge can read as a limit.

That report also carries warnings, which never fail the run. One names a
Then-clause that says how a quoted build or test command has to turn out, such as
"`cargo doc --no-deps` is clean", when no declared gate's command names it and the
scenario points at nothing the diff would carry. A command that is only named, as
in "the hook runs `python3 -I brief.py`", is text the diff shows and is left
alone. Runners and flags are looked past, so a gate running `uv run pytest`
answers for `python -m pytest tests/x.py`. A gate that runs a script hides what
the script runs: if that includes the command, leave the clause as it is.
Otherwise the judge never sees the command's result, so add it to a gate in the
manifest or restate the clause.

---

## `ergane spec derive`

Compile a spec into a work graph — the artifact `build start` and the roadmap
dispatch from.

| argument | default | meaning |
| --- | --- | --- |
| `<spec_dir>` | — | the feature directory holding `spec.md` |
| `--target-repo` | **required** | worker-host path to the repository the epic builds in |
| `--specs-root` | `specs` | where the worker finds feature specs |
| `-o`, `--output` | `<spec-dir>/workgraph.json` | write the artifact here instead |
| `--delta` | | derive only the work that remains against the landed baseline |
| `--json` | | print the compiled graph as JSON instead of the artifact path |

`--delta` is what you want for a partially-landed spec: it reads the landing
baseline and emits only the stories still outstanding.

The baseline is read from the landing branch, so the spec you derive from has to
be the branch's too. When this copy changes a story that has already landed, and
the branch does not hold the same text of it, `--delta` refuses, names the story
and its landing commit, and writes nothing: it would rebuild landed work from a
text dispatch will not accept.
If the checkout is behind, update it. If the edit is new, landing it lets the
delta through, and each story it touches is then built again on a base that
already holds its work; put work that is new in a new story, and restore the
landed text. An amendment the branch does hold reopens its story, and the output
says which part changed. The roadmap parks a spec for the same reason, in the same
words.

**Re-derive the delta at dispatch time, never reuse an older remainder file.**
The baseline moves every time something lands, and a stale remainder re-runs
stories that are already in git.

`--json` is also the fastest way to see the graph's shape without opening the
artifact — chain depth is what governs how long an epic takes, not story count:

```bash
ergane spec derive specs/<dir> --target-repo "$PWD" --json | jq '.graph.nodes[] | {id, depends_on_merged}'
```

---

## `ergane spec new`

Scaffold a numbered spec directory under the specs root.

| argument | default | meaning |
| --- | --- | --- |
| `<slug>` | — | the feature slug for the new spec |
| `--target-repo` | **required** | worker-host path to the repository the epic builds in |
| `--specs-root` | `specs` | where the new spec directory is created |
| `--title` | the slug | human-readable title for the worked story |
| `--fixes` | none | finding key the spec fixes; repeatable |

The number is assigned, not chosen. `--fixes` records the ledger keys this spec
is meant to close; `ergane spec validate` checks those declarations against the
findings store, and `ergane findings triage` reads them back.

The scaffold contains sentinels marking the blanks an author must fill.
`ergane spec derive` refuses while any remain, and `validate` reports them on
the "noted, not a refusal" channel with a count. A blank is the `ERGANE-TODO:`
token at the start of a line, or anywhere on a task line (`- [ ]`). In
backticks, in a fenced example or in the middle of a prose sentence the token is
a mention, not a blank.

---

## `ergane spec landed`

Which of a spec's stories are in git, story by story, by ancestry and content
rather than by anyone's claim.

| argument | default | meaning |
| --- | --- | --- |
| `<spec_dir>` | — | the feature directory holding `spec.md` |
| `--default-branch` | read from the manifest, else `main` | branch to scan for landing attributions |
| `--no-fetch` | fetch first | read the landing branch as this clone last fetched it |
| `--json` | | print the landed facts as JSON instead of the human view |

For each story with no landing it prints the pull request title and the
`Rescue:` trailer that a landing made by hand must carry. Either one is enough
for the landing to be read later. The title is
`<epic>/<node>: <STORY> - <story title>`; the trailer goes in a commit message
on the branch, because a squash merge can drop the pull request's description.

A story that has landed before is not in that list, and landing it again after an
amendment reopened it needs the trailer or the bare title `<epic>/<node>: <STORY>`.
A title that says more never moves an existing landing, so `--delta` would build
the story again.

If the landing branch cannot be read (the fetch failed, the branch does not
exist, the clone is shallow), the command says so, lists every story as
`unconfirmed` and exits 3. Unconfirmed is not unlanded: no rescue is suggested,
because a story that landed unseen would be landed twice. With `--json` the
reason is the `degraded` field, which is `null` when the read succeeded. When
only the remote is unreachable, `--no-fetch` answers from what the clone already
holds.

**The trap that has cost the most time here:** the default branch is *not*
necessarily where the factory lands. When a repository's factory lands on a
buildout branch and `main` moves only on an operator promotion, the default
under-reports between promotions:

```bash
ergane spec landed specs/<dir> --default-branch ergane-buildout
```

Pass `--default-branch` whenever the answer matters. A merged pull request is a
claim; this command reads the branch, which is the fact.

## See also

- [`ergane build`](build.md) — `build ship` runs validate and derive for you and
  then pauses for confirmation before dispatching
- [`ergane status`](status.md) — the corpus plus everything running
- [`ergane roadmap`](roadmap.md) — dispatches ready specs without a `build start`
