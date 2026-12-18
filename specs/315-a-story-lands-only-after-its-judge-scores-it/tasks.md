# Tasks: A story lands only after its judge scores it

Two stories. Each story's development command is in `plan.md`, under its
Refinement Record entry, and already carries the temp-folder recipe (plan trap
12). Do not run `ergane`, `claude` or `codex` at any point, not even `--help`
(plan trap 11). Do not edit `docs/decisions.md`,
`.specify/memory/constitution.md` or `tests/test_190_us3_governance.py` (plan
trap 7). Each story ends at its development command, and the factory runs the
declared gates after you stop.

## Phase 1: User Story 1 - The judge's key is issued for the judge the epic resolved

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Write the failing tests first in `tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py`, as `plan.md` gives them: the real key and scoring activities against `FakeLiteLLM` and `FakeJudgeProxy`, and every registry, journal and ledger path under `tmp_path` (plan traps 6 and 8). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us1-evidence.md` (plan trap 13).
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] (FR-001) In `factory/workgraph/workflow.py`'s `EpicWorkflow._scoring_job`, send the scored persona's agent and effective route in the key request, with no patch marker, as `plan.md` gives it. Change no other field and no existing marker (plan trap 1).
- [ ] T003 [US1-S4] (FR-002) In `factory/activities/usage_activities.py`'s `_is_subscription_persona`, read the fallback registry through `with_target_personas` for the request's target, and change nothing in the branch that reads the request's own fields.
- [ ] T004 [US1-S5] (FR-003, FR-004) Add `permanent` to `JudgeUnavailableError` in `factory/verify/judge_transport.py`; in `factory/verify/judge.py`'s `run_judge`, refuse an empty or blank key on the gateway branch before `_complete`, inside the existing `try`; in `factory/activities/verify_activities.py`'s `run_judge` activity, mark the error non-retryable when it is permanent, and change its docstring's retry sentence to say so. Assert Ergane's own reason only (plan trap 5).
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Run the development command. Paste the green run's `pytest -q` summary and `git status --short` into `specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us1-evidence.md`, keeping the file to about 4 KB (plan trap 13). Then stop.

## Phase 2: User Story 2 - A judge that cannot score holds the story and pages the operator

- [ ] T006 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] [US2-S8] [US2-S9] Write the failing tests first in `tests/test_315_us2_an_unjudged_story_is_held.py`, as `plan.md` gives them, subclassing the precedent worlds and replacing activities through `activities()` rather than changing the worlds (plan trap 8). Run the development command on your unchanged base with `--tb=line`, and paste only its summary and failing test ids into `specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us2-evidence.md` (plan trap 13).
- [ ] T007 [US2-S9] (FR-005) In `factory/verify/models.py`'s `compose_result`, add `judge_unavailable_blocks` and change only the unavailable term of `judge_accepts`, as `plan.md` gives it; rewrite the module docstring's first invariant and the unreachable-judge paragraph of `compose_result`'s docstring to D-124's rule.
- [ ] T008 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] (FR-006 to FR-011) In `factory/workgraph/workflow.py`: in `_verify`, initialise `outage_holds`, read the marker `judge-outage-holds-the-attempt` in the judge block, fold the compose-and-record tail into `settle`, and record the FAIL row before a hold; add `hold` to `_verify` and pass `hold=True` only from the ladder's call in `_run_node`; add `_hold_for_the_judge` and `_judge_hold_summary`; add `rescore` to `_judge` and `_scoring_job` with the `:rescore<n>` suffix; add `_apply_ending_answer`, use it at the ladder's answer site without changing that site's behaviour, and consume `judge_hold_answer` in `_run_node` after the ladder ordinal, all as `plan.md` gives them. In `factory/workgraph/models.py`, add `judge_hold_answer` to `NodeRecord`. Hold nothing for a complete-input pipeline (plan traps 1, 2, 3 and 10).
- [ ] T009 [US2-S8] (FR-012) In `factory/notify/messages.py`'s `resolution_notice`, name the record's default in the expiry footer, as `plan.md` gives it, and change nothing else in the module.
- [ ] T010 [US2-S1] (FR-013) Rewrite the docstrings `plan.md` names in `factory/workgraph/workflow.py`, `factory/verify/judge.py` and `factory/activities/verify_activities.py`, and the sentences it names in `docs/architecture.md` and `docs/subscription-judge.md`.
- [ ] T011 [US2-S1] [US2-S4] [US2-S5] Replace, keeping each name, the tests `plan.md` lists under "The tests this story replaces", including `world_for`'s two pass-through keywords, and nothing else in those modules (plan traps 4 and 9).
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] [US2-S8] [US2-S9] Run the development command, and not the whole suite (plan trap 9). Paste the green run's `pytest -q` summary and `git status --short` into `specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us2-evidence.md` (plan trap 13). Then stop.
