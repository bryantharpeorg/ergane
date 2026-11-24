# 142 US2 — evidence: consecutive boundary refusals spend no rung and escalate on their own dial

Produced in the worktree with `uv run python -c` (T025). The history is built the
way the workflow builds it: each record's reason comes from
`uncharged_reason_for` over a gate result whose status is `NEVER_STARTED`, and
`next_action` and `exhausted_bound` are read after each record is appended. The
first line of the output is the module path, which shows the worktree's own
`factory/verify/ladder.py` ran.

```text
module: /home/tharpeboxadmin/code/ergane/.factory/worktrees/142-an-attempt-the-story-never-got-is-not-charged-to-it/us2/factory/verify/ladder.py
config: max_attempts=3 max_boundary_refusals=4
record 1: uncharged_reason='boundary-refused' pre_agent=False ordinary_allowance_spent=0 pre_agent_failures_spent=0 next_action=RETRY
record 2: uncharged_reason='boundary-refused' pre_agent=False ordinary_allowance_spent=0 pre_agent_failures_spent=0 next_action=RETRY
record 3: uncharged_reason='boundary-refused' pre_agent=False ordinary_allowance_spent=0 pre_agent_failures_spent=0 next_action=RETRY
record 4: uncharged_reason='boundary-refused' pre_agent=False ordinary_allowance_spent=0 pre_agent_failures_spent=0 next_action=ESCALATE
exhausted_bound.dial=max_boundary_refusals value=4
exhausted_bound: ladder exhausted: max_boundary_refusals = 4 — 4 consecutive attempts were refused by the gate boundary before any command started, so no gate measured the work and no rung of the ladder ran. The worker host's sandbox cannot start a gate; another attempt is refused the same way until the sandbox backend or the toolchain the gates need is repaired
```

Reading the output: records 1–3 are refusals that retry with the ordinary
allowance still at zero, because no gate measured anything. Record 4 reaches the
declared limit of 4 and escalates. `exhausted_bound` names the new dial and the
boundary, and its remedy is about the host's sandbox, not a credential.
