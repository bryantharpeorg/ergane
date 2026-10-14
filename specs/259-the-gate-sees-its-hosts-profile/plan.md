# Plan: The gate sees its host's profile

## Reviewed source

Reviewed at `252adaaa` on `ergane-buildout` (247 and 255 landed). The line
numbers are hints; resolve every anchor by its symbol at your assignment base.
257 (R7) also writes `factory/verify/gates.py`. The Operator dispatches this
spec first and re-anchors 257 after it lands.

- `SCRUBBED_ENV_ALLOWLIST` (`factory/verify/gates.py:132`): the eleven names a gate may inherit, and the comment that states the list's rule.
- `factory/verify/gates.py:366` — `scrubbed_env` (unchanged: builds the env from the list and treats an exported-empty value as absent)
- `factory/verify/gates.py:445` — `SubprocessGateExecutor` (launches `bash -c` with `env=dict(invocation.env)`)
- `factory/verify/gates.py:558` — `BwrapGateExecutor` (launches bwrap with `env=dict(invocation.env)`, and its argv has no `--clearenv`, so the scrubbed env passes through to the gate)
- `factory/verify/gates.py:1267` — `run_gates` (calls `scrubbed_env()` once and hands it to every invocation)
- `scripts/ci_evidence/execution_profiles.py:25` — `local_profile` (the consumer: reads `ERGANE_LOCAL_PROFILE`, defaults to local-4, refuses an unknown name or an oversized width)
- `scripts/ci_evidence/execution_profiles.py:12` — `profile` (raises `unapproved execution profile: ...` for an unknown name)
- `tests/test_gates.py:521` — `test_a_gate_subprocess_never_sees_the_factorys_credentials` (the pattern to copy: `node_worktree("env-probe")`, a real gate subprocess, and its own report)
- `tests/test_gates.py:138` — `probe_values` (parses the probe's `NAME=[value]` lines)
- `tests/test_gates.py:491` — `test_scrubbing_is_an_allowlist` (keeps passing unedited)
- `FACTORY_CREDENTIALS` (`tests/test_gates.py:81`)
- `tests/test_us5_gates.py:327` — `_build_nested_worktree_repo` (a real nested worktree with `runtime: bwrap` and a one-gate manifest)
- `BWRAP_PRESENT` (`tests/test_us5_gates.py:46`): the skip guard to copy for the bwrap scenario.
- `tests/test_253_local_gate_width.py:108` — `test_bad_declaration_refuses_before_collection_or_execution` (253's refusal, which keeps passing unedited)
- `PASSTHROUGH_ENV` (`factory/workgraph/adapter.py:140`): the agent boundary's separate list, out of scope and left unchanged.

## US1 design

Add `"ERGANE_LOCAL_PROFILE"` to `SCRUBBED_ENV_ALLOWLIST`, at the end of the
tuple, with a comment of two or three lines. The comment must say why it
belongs on a list whose rule is "anything a gate needs belongs in the repo's
own command". The profile is a fact about the host, which a repository's
command cannot know (D-070). Its value is a closed set of reviewed names that
`execution_profiles.profile` refuses when unknown, so it carries no secret.

Change nothing else in `factory/`. Both gate executors already pass
`invocation.env` to their child, and bwrap passes it through, so the one entry
reaches every factory gate.

Prove it from inside the gate, in a new `tests/test_259_gate_sees_host_profile.py`:

- **Scenario 1.** `node_worktree("env-probe")` with `monkeypatch.setenv` for
  `ERGANE_LOCAL_PROFILE=local-8` and `LITELLM_MASTER_KEY`, then
  `run_gates(worktree)`. The probe's `declare -x` listing must contain
  `ERGANE_LOCAL_PROFILE="local-8"` and no key. Copy the credential assertions
  from the existing test.
- **Scenario 2.** `_build_nested_worktree_repo` with a gate command that
  prints `profile=[${ERGANE_LOCAL_PROFILE-<unset>}]
  key=[${LITELLM_MASTER_KEY-<unset>}]`, run through `BwrapGateExecutor()`,
  under the `BWRAP_PRESENT` skip guard. Import those helpers from
  `tests.test_us5_gates`; don't copy them.
- **Scenarios 3 and 4.** A gate command that runs
  `"{sys.executable}" -c "..."` with `sys.path` pointed at the repository
  root. It calls
  `execution_profiles.local_profile(usable_cpus=16)` and prints the resolved
  name and worker count.
  - Run it with `local-12` (expect `local-12 12`), with the variable unset
    and with it exported empty (both expect `local-4 4`), and with `local-99`.
  - For `local-99`, expect a failing gate whose output carries
    `unapproved execution profile: 'local-99'`.
  - Pass the CPU count explicitly. Hosted runners have 2 CPUs, so a real
    count would refuse local-8 and local-12 for the wrong reason.
- **Scenario 5.** Pin the whole tuple: the eleven names, in order, plus
  `ERGANE_LOCAL_PROFILE`. Assert that no name in `FACTORY_CREDENTIALS` is in
  it, and that `scrubbed_env` of a hostile mapping that also holds the profile
  keeps exactly the allowlisted names.

**Writes**:
- `factory/verify/gates.py`
- `tests/test_259_gate_sees_host_profile.py`
- `specs/259-the-gate-sees-its-hosts-profile/artifacts/us1-evidence.md`

Any other path requires refinement. In particular, don't edit
`tests/fixtures/target_repo/gates/env-probe.sh`, `tests/test_gates.py` or
`tests/test_us5_gates.py`. Their existing tests must pass unedited.

**Development**: `uv run pytest -q tests/test_259_gate_sees_host_profile.py tests/test_gates.py tests/test_us5_gates.py tests/test_253_local_gate_width.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, the judge and the protected speculative merge.

## Named traps

1. **This list is a credential boundary.**
   - Add exactly one name. No pattern, no `ERGANE_*` prefix, and no other
     variable you find convenient.
   - Every git subprocess that uses `scrubbed_env()` will see this name too
     (`factory/workgraph/worktree.py`, `factory/verify/git_evidence.py`,
     `factory/cli/uninstall.py`). That is acceptable for a closed set of
     names. Don't touch those call sites.
2. **Hosted CI has 2 CPUs and may have no bwrap.**
   - Never call `local_profile()` for local-8 or local-12 without passing
     `usable_cpus=`.
   - The bwrap scenario must skip cleanly with a named reason. It runs for
     real on the factory host, which has `/usr/bin/bwrap`.
3. **Never launch a wide `parallel_gate` from a test.**
   - The gates in these tests print or resolve a name. They don't run the
     suite.
   - Twelve real lanes peak at about 19 GB on a factory host.
4. **Set the environment with `monkeypatch`.** `scrubbed_env()` reads this
   process's environment, and a leaked `ERGANE_LOCAL_PROFILE` would change the
   resolved width of every later test in the run.
5. **Your own full gate runs local-4 and is slow.**
   - Inside the agent boundary, the pre-handoff `parallel_gate` sees no
     profile. That is out of scope here. It takes about 40 minutes.
   - On 2026-10-13 one builder's full self-gate hung starting Temporal's dev
     server, which needs a network the agent boundary doesn't have.
   - Before handoff, run the focused development set. The factory's declared
     gate is the authority. Don't edit any harness to make your own full run
     work.
6. **The judge sees only the diff and the criteria.** Paste the passing
   focused run into the evidence file, including the bwrap scenario's PASS or
   its named skip.
   - The landed fix is proven on the floor later, by an Operator check that is
     not acceptance: the first factory gate after the worker is redeployed
     records `execution_profile` local-12 in its `plan.json`.
   - Don't claim that reading in your evidence.

## Refinement Record

```yaml
version: 1
reviewed_revision: 252adaaa7576b37fbfdc14a5cb57eb08074ca464
stories:
  US1:
    tests:
    - path: tests/test_259_gate_sees_host_profile.py
      status: new
      disposition: add
      assertion: A gate's own command sees the declared ERGANE_LOCAL_PROFILE under the subprocess and bwrap executors, resolves it with local_profile (default local-4 when unset or empty, refusal when unknown), and the allowlist is exactly the old eleven names plus this one with no credential.
      decision: spec.md FR-001 to FR-003
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Credentials and unlisted canaries never reach a gate subprocess; scrubbing is an allowlist.
      decision: spec.md FR-002
    - path: tests/test_us5_gates.py
      status: existing
      disposition: preserve
      assertion: The bwrap gate boundary still runs nested-worktree gates with its own identity and writes.
      decision: spec.md FR-001
    - path: tests/test_253_local_gate_width.py
      status: existing
      disposition: preserve
      assertion: An unknown or oversized declaration refuses before collection or execution.
      decision: spec.md FR-003
    preserved_behavior:
    - A gate never sees a factory credential or any name outside the allowlist.
    - An unset or exported-empty profile leaves the gate at local-4.
    - Neither executor's argv nor the agent boundary's environment changes.
    checks:
      development:
      - uv run pytest -q tests/test_259_gate_sees_host_profile.py tests/test_gates.py tests/test_us5_gates.py tests/test_253_local_gate_width.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed at the landed commit for gates to see the profile, then the first factory gate''s plan.json is read for local-12'
    writes:
    - factory/verify/gates.py
    - tests/test_259_gate_sees_host_profile.py
    - specs/259-the-gate-sees-its-hosts-profile/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
