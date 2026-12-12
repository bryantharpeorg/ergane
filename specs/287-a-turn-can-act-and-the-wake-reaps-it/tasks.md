# Tasks: A turn can act, and the wake reaps it

Two stories. Each story's development command is in `plan.md`, under its
Refinement Record entry, and already carries the temp-folder recipe (plan trap
2). Do not run `ergane`, `systemctl`, `systemd-run` or `claude` at any point,
and never touch `~/ergane-ops` (plan trap 4). Each story ends at its
development command, and the factory runs the declared gates after you stop.

## Phase 1: User Story 1 - The wake reaps a finished turn, and a hung wake is stopped

- [ ] T001 [US1-S1] Write the failing control first in `tests/test_287_us1_the_wake_reaps_a_collected_turn.py`: import `Rig`, `NOW` and `stamp` from `tests.test_282_us3_the_wake_runs_turns_in_two_lanes` and subclass `Rig` so that `systemctl --user is-active` for a unit that is not active answers exit 4 and `inactive` (plan traps 3 and 5). Start an ordinary turn for a `question_new` event, stop it with a result, and act with no lanes. Run the development command on your unchanged base, and paste the failure, which names `systemctl is-active exit 4`, into `specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] (FR-001) In `operator/turns.py`, change only the `is-active` check at the top of `TurnWake.reap` as `plan.md` gives it, with its comment. Change nothing else in `operator/turns.py` (plan trap 6).
- [ ] T003 [US1-S4] (FR-002) In `operator/systemd/ergane-operator-wake.service`, replace `RuntimeMaxSec=90` with `TimeoutStartSec=90`, and change no other line. In `tests/test_280_us3_the_brief_shows_the_wake.py`'s `test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes`, replace only the `runtimemaxsec` assertion as US1's record gives it, keeping the test's name (plan trap 7).
- [ ] T004 [US1-S4] (FR-003) In `operator/README.md`, replace the last sentence of the section on installing the wake as `plan.md` gives it. Change no other line of the README.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Assert every scenario in `tests/test_287_us1_the_wake_reaps_a_collected_turn.py`, as `plan.md` lists them. Lapse a lease with SQL, never by moving `now` (plan trap 5).
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run the development command. Paste the passing run, as `pytest -q` output only, and `git status --short` into `specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us1-evidence.md` (plan trap 8). Then stop.

## Phase 2: User Story 2 - A turn is told each command in the form its allowlist allows

- [ ] T007 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Write the failing control first in `tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py`: with 282 US3's `Rig` imported as in T001 (plan trap 3), act on one fresh deadline event, and assert that the started argv's `--append-system-prompt-file` names `<ops>/turns/<turn_id>/turn.md` and that the file exists. Write the US2-S2 to US2-S4 checks too, on `operator/turn.md` as the test renders it with the rig's paths (plan, US2's test module). Run the development command on your unchanged base, and paste both failures into `specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us2-evidence.md`: the argv's, and the checks' on 282's template, where S2 flags 14 bare names, S3 finds 0 commands and S4's sets differ.
- [ ] T008 [US2-S1] (FR-004) In `operator/turns.py`'s `TurnWake.start_turn`, render `operator/turn.md` in its own loop with the same three replacements as the settings, write it to the turn's directory as `turn.md`, and pass that path to `--append-system-prompt-file`, as `plan.md` gives it. Leave the settings' rendering as it is. Change no other argv element, and nothing else in `operator/turns.py` (plan trap 6).
- [ ] T009 [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] (FR-005, FR-006) Replace `operator/turn.md` with the template in `plan.md`, word for word. Leave `operator/turn-settings.json` as it is (plan trap 9).
- [ ] T010 [US2-S1] [US2-S6] In `tests/test_282_us2_a_turns_tools_are_closed.py`'s `test_the_prompt_carries_the_seven_points_in_order_within_6000_characters`, replace only the six phrases `plan.md` lists. In `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`'s `test_the_unit_uses_the_declared_command_and_rendered_settings`, replace only the `--append-system-prompt-file` element. Keep every test's name and every other assertion (plan trap 7).
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] Assert every scenario in `tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py`, with the checks and the placeholder table in `plan.md`.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] Run the development command. Paste the passing run, as `pytest -q` output only, the rendered `turn.md`'s length, and `git status --short` into `specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us2-evidence.md` (plan trap 8). Then stop.
