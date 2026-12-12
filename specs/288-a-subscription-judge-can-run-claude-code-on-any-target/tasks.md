# Tasks: A subscription judge can run Claude Code, on any target

Three stories. Each story's development command is in `plan.md`, under its
Refinement Record entry, and already carries the temp-folder recipe (plan trap
13). Do not run `ergane`, `claude` or `codex` at any point, not even `--help`
(plan trap 12). Do not edit `docs/decisions.md`,
`.specify/memory/constitution.md` or `tests/test_190_us3_governance.py` (plan
trap 17). Each story ends at its development command, and the factory runs the
declared gates after you stop.

## Phase 1: User Story 1 - Claude Code judges on the subscription, as closed as Codex

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S10] Write the failing tests first in `tests/test_288_us1_claude_code_judges_on_the_subscription.py`, with the `fake_claude` stub `plan.md` describes (plan traps 5, 12 and 18). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us1-evidence.md` (plan trap 14).
- [ ] T002 [US1-S1] (FR-001) In `factory/config.py`'s `_build_persona`, change the judge's subscription rule as `plan.md` gives it, and nothing else in the file. In `tests/test_codex_judge.py`, replace the one `{"agent": "claude-code"}` case in place with the `antigravity` case and append the `minimal` case at the end of the parametrize, and change nothing else (plan trap 6).
- [ ] T003 [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S8] (FR-002 to FR-008) Write `factory/verify/claude_judge.py` as `plan.md` gives it: the argv exactly, the environment from the allowlist, the token only, the scratch directory and HOME, and the result checks. Import `_invoke_cli` and `_unavailable` from `factory.verify.codex_judge` and leave that module untouched (plan traps 1, 3, 4 and 5).
- [ ] T004 [US1-S7] [US1-S9] (FR-009) In `factory/verify/judge.py`'s `run_judge`, send `claude-code-subscription` to the new transport as `plan.md` gives it, keeping both imports inside the call (plan trap 2).
- [ ] T005 [US1-S10] [US1-S11] (FR-010, FR-011) In `factory/workgraph/workflow.py`, add `_subscription_scoring_backend` and use it in place of the three `codex-subscription` literals in `_judge` and `_score`, adding no patch marker (plan trap 8). In `factory/activities/verify_activities.py`'s `run_judge` activity, heartbeat for both subscription backends (plan trap 9).
- [ ] T006 [US1-S3] (FR-005) In `factory/workgraph/adapter.py`, change only the comment above `CLAUDE_CODE_OAUTH_TOKEN` to say the token also reaches the Claude Code subscription judge. Change no code in the adapter (plan trap 10).
- [ ] T007 [US1-S12] (FR-012) Add the Claude Code section to `docs/subscription-judge.md` and the sentence to `docs/architecture.md` §6.2, as `plan.md` lists. Leave both private-target statements for US2.
- [ ] T008 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] [US1-S11] [US1-S12] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us1-evidence.md`, keeping the file to about 4 KB (plan trap 14). Then stop.

## Phase 2: User Story 2 - A subscription judge scores a target of any visibility

- [ ] T009 [US2-S1] [US2-S2] Write the failing tests first: `tests/test_288_us2_a_subscription_judge_scores_any_target.py` as `plan.md` gives it, importing US1's `fake_claude` and `fake_codex` (plan trap 18), and, in `tests/test_subscription_judge_workflow.py`'s `test_native_workflow_scores_without_a_gateway_key`, delete only the `PUBLIC` refusal branch (plan trap 7). Run the development command on your unchanged base with `--tb=line`, and paste its summary and failing test ids into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us2-evidence.md`.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] (FR-013) In `factory/workgraph/workflow.py`'s `EpicWorkflow.run`, delete the five-line refusal `plan.md` quotes. Touch no patch marker and nothing else (plan trap 8).
- [ ] T011 [US2-S4] (FR-014) Remove the private-target statements from `docs/subscription-judge.md` and `docs/architecture.md` §6.2, as `plan.md` gives them.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us2-evidence.md` (plan trap 14). Then stop.

## Phase 3: User Story 3 - An unavailable subscription judge falls back to the gateway judge, loudly

- [ ] T013 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] [US3-S7] [US3-S8] Write the failing tests first in `tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`, as `plan.md` gives it, importing `fake_claude`, `fake_codex` and `SubscriptionWorld` (plan traps 18 and 20). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us3-evidence.md` (plan trap 14).
- [ ] T014 [US3-S1] (FR-016) In `factory/config.py`'s `_build_persona`, drop the fallback clause from the judge's subscription rule as `plan.md` gives it, and nothing else in the file. In `tests/test_codex_judge.py`, replace the one `{"fallback": "another-model"}` case in place with `{"write_scope": "docs"}`, and change nothing else (plan trap 21).
- [ ] T015 [US3-S3] [US3-S8] (FR-018) In `factory/verify/models.py`, add `fallback_reason` to `JudgeVerdict`; in `factory/verify/store.py`, write it in `_judge_to_dict` and read it in `_judge_from_dict`, as `plan.md` gives them. Touch no store schema (plan trap 19).
- [ ] T016 [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] [US3-S7] (FR-017, FR-018) In `factory/workgraph/workflow.py`, split `EpicWorkflow._judge` into `_judge` and `_scoring_job`, add the fallback branch, and use the per-persona subscription check in `_scoring_job` and `_score`, as `plan.md` gives them. Add no patch marker (plan trap 22).
- [ ] T017 [US3-S9] (FR-019) Describe the fallback in `docs/subscription-judge.md` and `docs/architecture.md` §6.2, as `plan.md` lists.
- [ ] T018 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] [US3-S7] [US3-S8] [US3-S9] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us3-evidence.md` (plan trap 14). Then stop.
