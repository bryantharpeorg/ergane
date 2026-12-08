---
state: landed
depends_on_landed: []
---

# An Antigravity builder runs one story at a time

## Scope and authority

Bryan asked for this on 2026-12-06: add Google's Antigravity CLI (`agy`) as a
third builder runner, beside Claude Code and Codex, with "similar single lease
like codex has ideally". His reason for one lease: "Think they ban you for
doing multiple". His direction for the build: "Assume it'll be built by glm 5.4
and judged by opus like normal". So every story is written for a GLM 5.4
builder, with named traps instead of hints, and each story is small.

The spec adds one runner, `antigravity`, on one route, `subscription`. A
persona that names it runs Google's own `agy` binary headless in the node's
worktree, inside the same bwrap sandbox every builder gets. Ergane never reads,
copies or refreshes the Antigravity login, and never speaks to Google's servers
itself. At most one `agy` attempt runs on a host at once. Personas on this
runner name Gemini models only.

## What was measured

The Operator probed `agy` on the worker host on 2026-12-06. It was 1.0.16, and
`agy update` brought it to 1.5.25. Every fact below is from that probe, not
from memory.

**The login.**
- `agy` keeps no login file. With `HOME` set to an empty folder, and with
  `DBUS_SESSION_BUS_ADDRESS` and `XDG_RUNTIME_DIR` unset, `agy -p` still
  authenticated. Under `strace` it read no credential file from the real home,
  and connected to one socket: the session bus at `/run/user/<uid>/bus`, which
  serves the desktop keyring. It finds that socket without either variable.
- Inside bwrap with no bus, `agy -p` printed "Authentication required. Please
  visit the URL to log in:" and a Google sign-in URL on stderr. It then printed
  a `result` with `status: ERROR` and error "authentication failed or timed
  out", and **exited 0**.
- Inside bwrap with the real bus socket bound at `/run/user/<uid>/bus`, it
  authenticated and ran to `SUCCESS`.
- Inside bwrap with only an `xdg-dbus-proxy` socket bound there, started with
  `--filter --talk=org.freedesktop.secrets`, it also authenticated and ran to
  `SUCCESS`. So the keyring service is the only bus name `agy` needs.
  `xdg-dbus-proxy` is installed at `/usr/bin/xdg-dbus-proxy`.
- `xdg-dbus-proxy` could not bind a socket whose absolute path was longer than
  Linux's 108-byte limit for a Unix socket address. It reported "Address already
  in use". Started in the socket's folder with a bare file name, it worked.
- The keyring answers only while it is unlocked, which a desktop login does. A
  worker host rebooted with nobody logged in to the desktop cannot run `agy`.

**The launch.**
- An empty `HOME` works. `agy` builds its own state tree,
  `$HOME/.gemini/antigravity-cli/`, on first run.
- `agy -p= --input-format stream-json --output-format stream-json` reads one
  NDJSON line per turn from stdin, shaped
  `{"event":"user","message":{"content":"<text>"}}`, and ends when stdin closes.
  A 160,080-byte prompt delivered this way ran to `SUCCESS`. That is more than
  Linux's 131,072-byte limit on one argv string, so the prompt must never travel
  as an argument. A line with no `event` field is an `ERROR` result with exit 1.
- `--model gemini-4-neon --effort high` ran to `SUCCESS` outside bwrap. Inside
  bwrap without DNS, the same flags were refused: "--effort is not supported for
  model". With DNS bound, they ran. Ergane's sandbox already binds the resolver
  for every builder.
- Without `--model`, `agy` inside bwrap refused to start: "plan model not
  specified". Ergane always passes `--model`.

**The output.**
- stdout carries one `init` event (`cwd`, `model`, `permission_mode`,
  `tools`), then `step_update` events, then one `result` event.
- A `step_update` carries `step_index`, `state`, `step_type` (`user_input`,
  `agent_response`, `tool` or `checkpoint`) and its own `usage`.
- The `result` carries `conversation_id`, `status`, `response`,
  `duration_seconds`, `num_turns`, `usage`, and on failure `error`. `usage`
  holds `input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`
  and `total_tokens`. `status` is one of `SUCCESS`, `ERROR`, `CANCELED`,
  `INTERRUPTED`, `INVALID`, `WAITING` or `RUNNING`.

**The limits.**
- `agy usage --output-format json` spends no turn and no tokens. Its
  `command.data.groups` holds "Gemini Models", with buckets `gemini-weekly` and
  `gemini-5h`, and "Claude and GPT models", with buckets `3p-weekly` and
  `3p-5h`. Each bucket carries `id`, `window`, `remaining_fraction` and
  `reset_time`. A logged-out `agy` cannot answer it.
- About 100,000 tokens of probes, mostly on `gemini-4-neon`, took both Gemini
  buckets from 100% to 98%. A Codex builder attempt on Ergane reads about 4.8
  million prompt tokens, most of them cached. How Google counts cached reads
  against these limits is not known. A used-up bucket is therefore a normal
  event, and it must not cost an attempt.

**Not measured.** A probe that let `agy` write a file with
`--dangerously-skip-permissions` was refused by the Operator session's safety
classifier, so it did not run. The headless docs say the flag sets
`permission_mode` to `always-proceed`. Without it, `init` reported
`request-review`. The qualification run after deploy measures it.

## Google's terms

Google's Antigravity Additional Terms, read on 2026-12-06 at
<https://antigravity.google/terms>, permit "using the Antigravity CLI in
headless mode" and "calling it as a tool or subagent from another harness".
They forbid:
- using Antigravity's credentials, "such as OAuth tokens", in software outside
  the official runtime;
- using the harness as a raw model proxy;
- sharing or pooling an entitlement across users.

They say nothing about concurrent sessions. The one lease is Bryan's prudence,
not a term. This spec runs the unmodified binary and reads no token.

## User Scenarios & Testing

### User Story 1 - A persona can name the Antigravity runner (Priority: P1)

As the Operator, I want a persona to declare `agent: antigravity` with
`route: subscription`, a Gemini model and an effort level, and to have Ergane
accept it and build the exact launch for it. Then an Antigravity builder can be
configured and checked before any attempt runs.

**Independent Test**: Load registries that declare Antigravity personas, ask
`adapter_for` for the runner, and build the argv, environment and home for an
attempt without launching anything. Then rerun the registry, adapter and
environment suites unedited.

**Acceptance Scenarios**:

1. **Given** a registry whose persona declares `agent: antigravity`, `route: subscription`, `model: gemini-4-neon` and `reasoning_effort: high`, **When** it loads, **Then** the persona loads, and its effective route is `subscription`.
2. **Given** an Antigravity persona with `route: gateway`, or with no `route`, **When** the registry loads, **Then** it is refused, and the refusal names `antigravity` and `subscription`.
3. **Given** an Antigravity persona whose model does not start with `gemini-`, **When** the registry loads, **Then** it is refused, and the refusal names the model.
4. **Given** an Antigravity persona whose effort is not one of `low`, `medium`, `high`, `xhigh` or `max`, **When** the registry loads, **Then** it is refused.
5. **Given** `adapter_for("antigravity")`, **When** it is called, **Then** it returns an `AntigravityAdapter` whose `name` is `antigravity` and whose `executable` is `agy`.
6. **Given** an Antigravity attempt, **When** its argv is built, **Then** it is exactly `agy -p= --input-format stream-json --output-format stream-json --model <model> --dangerously-skip-permissions --disable-slash-commands --print-timeout 0s`, with `--effort <level>` straight after the model when the persona declares one. **And** the prompt is not in it.
7. **Given** an Antigravity attempt, **When** its environment is built, **Then** it holds `HOME` and the pass-through variables, and no `CLAUDE_CODE_OAUTH_TOKEN`, no Anthropic variable, no gateway key and no `CODEX_HOME`. **And** a Claude Code subscription attempt still receives `CLAUDE_CODE_OAUTH_TOKEN` exactly as before.
8. **Given** an Antigravity attempt, **When** its home is seeded, **Then** the home holds the git identity every runner gets and no credential file.

---

### User Story 2 - An Antigravity attempt runs and leaves its evidence (Priority: P1)

As the factory, I want an Antigravity attempt to get its prompt on stdin, run
to its end, and leave a transcript, a classified outcome and its token usage.
Then the gates, the judge and the ledger treat it like any other builder's
attempt.

**Independent Test**: Launch a stand-in `agy` (`tests/stub_agy.py`) through
the real adapter and shared attempt policy, on the host backend, scripted to
emit the measured event shapes. Then rerun the adapter, Codex evidence and
usage suites unedited.

**Acceptance Scenarios**:

1. **Given** an attempt, **When** it launches, **Then** the child receives exactly one stdin line, `{"event":"user","message":{"content":"<prompt>"}}`, and then end of input.
2. **Given** a prompt larger than 131,072 bytes, **When** the attempt launches, **Then** the child receives the whole prompt.
3. **Given** a child that writes events to stdout and text to stderr, **When** the attempt ends, **Then** stdout is archived as `antigravity-events.jsonl` and stderr as `antigravity-stderr.log`, no `codex-events.jsonl` or `codex-stderr.log` is written, and the `result` event's `response` is written to `stdout.log`.
4. **Given** a stream holding a `step_update` whose `step_type` is `agent_response` or `tool`, **When** the policy asks whether a turn happened, **Then** the answer is yes. **And** a stream with only `init`, or only `user_input` steps, answers no.
5. **Given** a child that exits 0 after a `result` whose `status` is `SUCCESS`, **When** the attempt ends, **Then** its termination is `COMPLETED`. **Given** a child that exits 0 after a `result` whose `status` is anything else, or with no `result` at all, **Then** its termination is not `COMPLETED`.
6. **Given** a child that writes "Authentication required." to stderr, emits a `result` with `status: ERROR`, and exits 0, **When** the attempt ends, **Then** its termination is `AUTH_FAILURE`.
7. **Given** a `result` with `usage`, **When** the attempt's usage is archived, **Then** the usage document records `input_tokens` as prompt tokens, `output_tokens` plus `thinking_tokens` as completion tokens and `cache_read_tokens` as cache-read tokens, with `source` `antigravity`, `status` `complete`, and the `conversation_id`. **And** a stream with no `result` gives `status` `unknown`, never zeros.
8. **Given** every existing Claude Code and Codex attempt suite, **When** it runs, **Then** it passes unedited.

---

### User Story 3 - The sandbox reaches the keyring and nothing else on the bus (Priority: P1)

As Bryan, I want a sandboxed Antigravity attempt to reach the desktop keyring
through a proxy that passes only the keyring service. Then `agy` can log in
from inside bwrap, and the builder still cannot talk to anything else on my
session bus, such as the user service manager that runs the worker.

**Independent Test**: Build the bwrap argv for Antigravity and other attempts,
and run the proxy lifecycle with a stand-in proxy executable. Then rerun the
sandbox mount-set suites unedited.

**Acceptance Scenarios**:

1. **Given** a sandboxed Antigravity attempt, **When** it launches, **Then** Ergane first starts `xdg-dbus-proxy unix:path=<host bus> <socket name> --filter --talk=org.freedesktop.secrets`, in a folder of the attempt's own, with a bare socket file name. It waits until the socket exists, and binds it read-only at `/run/user/<uid>/bus` in the sandbox.
2. **Given** that attempt, **When** the child ends, however it ends, **Then** the proxy is stopped and its socket file is removed.
3. **Given** a proxy that does not create its socket within 10 seconds, or no `xdg-dbus-proxy` on `PATH`, **When** the attempt launches, **Then** `agy` is never started, and the attempt fails with a reason that names `xdg-dbus-proxy`.
4. **Given** a Claude Code or Codex attempt, **When** its bwrap argv is built, **Then** it is exactly what it was before this spec, with no bus bind.
5. **Given** an Antigravity attempt on the host backend, **When** it launches, **Then** no proxy is started.
6. **Given** the host's bus address, **When** the proxy is started, **Then** it is read from `DBUS_SESSION_BUS_ADDRESS` when that names a `unix:path=`, else `/run/user/<uid>/bus`.

---

### User Story 4 - One Antigravity attempt at a time, and none on a used-up limit (Priority: P1)

As Bryan, I want at most one `agy` attempt running on a host at any moment,
whatever the node concurrency, and no attempt started while a Gemini limit is
used up. Then one Google account never runs two unattended sessions at once,
and a used-up limit costs a wait, not an attempt.

**Independent Test**: Run the lease activities against a temporary state home,
and drive the epic workflow with them stubbed by name, with two Antigravity
nodes and one Codex node. Then rerun the Codex owner and interpreter suites
unedited.

**Acceptance Scenarios**:

1. **Given** no Antigravity lease held, **When** `admit_antigravity_lease` runs, **Then** it writes the host's lease with a new lease id, the epic, the node and an expiry, and returns the lease.
2. **Given** a lease held and not expired, **When** another admission runs, **Then** it returns busy with a retry delay, and writes nothing.
3. **Given** a lease past its expiry, **When** an admission runs, **Then** it replaces the lease, returns the new one, and appends the replaced holder to the lease journal.
4. **Given** a lease, **When** `release_antigravity_lease` runs with its lease id, **Then** the lease is removed. **And** a release naming another lease id removes nothing.
5. **Given** a Gemini bucket whose `remaining_fraction` is 0, **When** an admission runs, **Then** it takes no lease and returns the bucket's id and `reset_time`.
6. **Given** an Antigravity node, **When** its attempt is about to be charged, **Then** the workflow admits the lease first. On busy it waits with backoff and retries. On a used-up limit it waits until the reset time, or six hours if that is sooner, and retries. Neither wait charges an attempt, and a kill ends either wait.
7. **Given** an admitted attempt, **When** it ends, however it ends, **Then** the workflow releases the lease.
8. **Given** an epic with no Antigravity persona, **When** it runs, **Then** it never calls either lease activity, and never consults the `antigravity-lease-v1` patch marker.
9. **Given** a Codex node and an Antigravity node, **When** both are ready, **Then** neither waits for the other's lease.

---

### User Story 5 - Readiness knows Antigravity is installed and logged in (Priority: P1)

As the Operator, I want worker readiness to confirm `agy` is installed, new
enough and logged in, and the bus proxy is installed, before an Antigravity
story runs. Then an expired login stops a story with a reason instead of
burning attempts.

**Independent Test**: Run the limits reader against recorded `agy usage`
outputs through a stand-in executable, and freeze and check builder
requirements for graphs with and without Antigravity nodes. Then rerun the
readiness suites unedited.

**Acceptance Scenarios**:

1. **Given** `agy usage --output-format json` printing a `SUCCESS` envelope, **When** `read_antigravity_limits` runs, **Then** it returns each Gemini bucket's `id`, `window`, `remaining_fraction` and `reset_time`, and ignores the other groups.
2. **Given** an envelope whose `status` is not `SUCCESS`, output that is not JSON, a non-zero exit, or no answer within 30 seconds, **When** it runs, **Then** it returns a refusal saying to run `agy` once interactively on the worker host, and naming what it saw.
3. **Given** a graph with an Antigravity node, **When** builder requirements are frozen, **Then** `required_tools` holds `agy` and `xdg-dbus-proxy`, not `antigravity`.
4. **Given** a graph with no Antigravity node, **When** builder requirements are frozen, **Then** they are exactly what they were before this spec.
5. **Given** a builder check for a graph with an Antigravity node, **When** `agy --version` reports a version below 1.5.25, or `read_antigravity_limits` refuses, **Then** the check fails, and names the version or the refusal.

### Edge Cases

- `agy` updates itself. Readiness reads the version at each check, so a
  downgrade below 1.5.25 stops the next story.
- `agy` reads `.agents/skills`, `.agents/plugins` and `codeium.yaml` from the
  worktree and its parent folders. Builders on every runner already see the
  worktree's `.agents/` tree, so nothing changes there.
- The 5-hour bucket refills while the weekly bucket is still used up. The
  weekly bucket still holds the attempt.
- The worker host reboots and nobody logs in to the desktop. The keyring stays
  locked, readiness fails, and the story waits for the Operator.

## Functional Requirements

- **FR-001**: The persona registry MUST accept `agent: antigravity` only with `route: subscription`, a model starting with `gemini-`, no fallback, and an optional effort from `low`, `medium`, `high`, `xhigh`, `max`.
- **FR-002**: `adapter_for("antigravity")` MUST return `AntigravityAdapter`, whose executable is `agy` and whose argv is the one US1-S6 names.
- **FR-003**: Only a Claude Code subscription attempt MUST receive `CLAUDE_CODE_OAUTH_TOKEN`. An Antigravity attempt MUST receive no Claude, gateway or Codex variable.
- **FR-004**: An Antigravity attempt's home MUST hold the git identity and no credential.
- **FR-005**: The prompt MUST be delivered as one stream-json `user` line on stdin, and stdin MUST then be closed.
- **FR-006**: An Antigravity attempt's stdout and stderr MUST be archived under their own names, and the `result`'s `response` MUST be written to `stdout.log`.
- **FR-007**: A turn MUST count as happened if and only if the stream holds a `step_update` whose `step_type` is `agent_response` or `tool`.
- **FR-008**: An Antigravity attempt that exits 0 without a `SUCCESS` result MUST NOT be `COMPLETED`, and one whose stderr holds "Authentication required" MUST be an `AUTH_FAILURE`.
- **FR-009**: The `result`'s usage MUST become the attempt's usage document. A missing result MUST be unknown usage, never zero.
- **FR-010**: A sandboxed Antigravity attempt MUST reach the session bus only through a per-attempt `xdg-dbus-proxy` that passes `org.freedesktop.secrets` alone, started before and stopped after the child.
- **FR-011**: Another runner's sandbox, and an attempt on the host backend, MUST NOT get a bus bind or a proxy.
- **FR-012**: At most one Antigravity attempt MUST hold the host's lease. An admission while it is held MUST be busy, and a lease past its expiry MUST be replaced and journaled.
- **FR-013**: An admission MUST take no lease while a Gemini bucket is used up, and MUST report the bucket and its reset time.
- **FR-014**: The workflow MUST admit the lease before charging an Antigravity attempt, MUST wait without charging on busy or a used-up limit, and MUST release the lease when the attempt ends.
- **FR-015**: An epic with no Antigravity persona MUST NOT call the lease activities or consult `antigravity-lease-v1`.
- **FR-016**: `read_antigravity_limits` MUST read the Gemini buckets from `agy usage --output-format json`, or refuse with a reason.
- **FR-017**: Builder requirements MUST name `agy` and `xdg-dbus-proxy` for an Antigravity runner, and the builder check MUST refuse an `agy` older than 1.5.25 or a refused limits read.
- **FR-018**: Every existing runner, persona, sandbox, lease and readiness check MUST behave as before.

## Success Criteria

- **SC-001**: A registry with an `antigravity-implementer` persona loads, and worker readiness passes on the worker host with the real `agy`.
- **SC-002**: After deploy, one real Ergane story runs on `antigravity-implementer` inside bwrap to a verdict, with its usage in the ledger and its transcript archived.
- **SC-003**: With node concurrency at 2 and two Antigravity nodes ready, the host never shows two `agy` children of the worker at once.
- **SC-004**: Every existing suite the plan lists passes unedited, except the modules the Refinement Record marks `replace`.

## Out of scope

- A gateway route, an API key, or `GEMINI_API_KEY`. Google's docs limit a
  bring-your-own key to local models.
- Claude or GPT models through Antigravity. Ergane runs those on its own
  runners.
- More than one Google account, or rotating between accounts.
- Antigravity as the judge.
- `agy acp`, remote agents, and `agy`'s own sandbox.
- `ergane build credential-status` and its `--runner` choices.
- Adding `antigravity-implementer` to the worker host's registry. That is a
  persona change at deploy, on Bryan's word.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007, FR-008, FR-009]
  consumes:
    US1: [factory/workgraph/adapter.py::AntigravityAdapter]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-010, FR-011]
  consumes:
    US2: [factory/workgraph/adapter.py::AntigravityAdapter]
US5:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-016, FR-017, FR-018]
  consumes:
    US1: [factory/config.py::ANTIGRAVITY_AGENT]
US4:
  depends_on: []
  depends_on_merged: [US5]
  implements: [FR-012, FR-013, FR-014, FR-015]
  consumes:
    US5: [factory/supervision/antigravity.py::read_antigravity_limits]
```
