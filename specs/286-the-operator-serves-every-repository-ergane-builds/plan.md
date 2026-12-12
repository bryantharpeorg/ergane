# Plan: The operator serves every repository Ergane builds

## Reviewed source

Drafted at `34933f75` against spec 285's draft, then re-anchored on
2026-12-11 at `aed6c755eee26a897d5cd73ced547b9ffae611e5`, the
`origin/ergane-buildout` revision that carries all seven of spec 285's stories
(US1 `dad49679` to US7 `aed6c755`). Specs 280, 281 and 282 are landed, and
285 was marked landed at `3fd56b36f541dc2e646ec553f699fc3c693f9152` (#1004),
which changed only 285's `spec.md` frontmatter, so no anchor moved. Between the two revisions only `operator/rows.py`,
`operator/session-brief.py`, `operator/session-hook.py`,
`operator/skills/ergane-brief/SKILL.md`, `operator/README.md`, 285's test
modules, four earlier operator tests and one paragraph of D-097 changed among
the paths this spec cites; every `factory/` anchor below is unchanged. On
2026-12-11 it was re-anchored again, at
`11ac0c349bb640aba24deefcda51bc50d78e81fc` (#1010, spec 287 marked landed),
after #1005 (D-098, constitution 2.22.0) and spec 287's two stories (US1
`9fb6090c`, US2 `36e4c024`). Between `3fd56b36` and `11ac0c34`, among the
paths this spec cites, only `operator/turns.py`, `operator/turn.md`,
`operator/README.md`'s last sentence,
`operator/systemd/ergane-operator-wake.service`,
`tests/test_280_us3_the_brief_shows_the_wake.py`,
`tests/test_282_us2_a_turns_tools_are_closed.py` and
`tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py` changed, and only the
`turns.py` anchors from `TurnWake.candidates` on moved. Recheck every anchor by
symbol at your assignment base; the line numbers are hints.

**Today's code this spec changes**

`operator/rows.py`
- `OPS` (`operator/rows.py:24`), `DEFAULT_DB` (`operator/rows.py:25`), `ID_PATTERN` (`operator/rows.py:29`), `SILENT_VERBS` (`operator/rows.py:34`), `ROWS_SCHEMA_VERSION` (`operator/rows.py:35`), 2, and `ROWS_SCHEMA` (`operator/rows.py:36`)
- `operator/rows.py:135` — `open_rows`, which runs `ROWS_SCHEMA` statement by statement inside the command's `BEGIN IMMEDIATE`, inserts the version on a fresh file, updates `[(1,)]` to 2, and raises `SchemaMismatch` (`expected 2; 1 migrates`) on anything else
- `operator/rows.py:176` — `append_log`, which writes `rows <verb> <id>: <summary>` cut to fit 400 characters, then 285's `suffix`: ` (at <time>)` for `--at` and ` [session <id>]` for `--session`
- `operator/rows.py:270` — `parser`, which gives every verb `--db`, `--away-log`, `--by` and `--session` (required for `SILENT_VERBS`), every verb but `import-packet` and the four `SILENT_VERBS` `--id`, `ask`, `grant` and `work` `--at`, and `grant` and `work` `--done-when`; each subparser has `allow_abbrev=False`
- `operator/rows.py:345` — `find`, `operator/rows.py:350` — `new_id` and `operator/rows.py:355` — `require_state`
- `operator/rows.py:364` — `record_lifecycle`, 285's per-row `row_lifecycle` upsert, and `operator/rows.py:480` — `record_session`, the four `SILENT_VERBS`
- `operator/rows.py:379` — `record_grant`, which closes `--ask`, supersedes grants, and refuses a new grant while any active grant, of any repository, has the same action; `import_packet` calls it too
- `operator/rows.py:528` — `write_row`, the per-verb writes
- `operator/rows.py:661` — `import_packet`, and `operator/rows.py:730` — `main`, which refuses path flags inside a turn, commits, then appends the away-log line for every verb but the four `SILENT_VERBS`

`operator/session-brief.py`
- `CHECKOUT` (`operator/session-brief.py:41`), `Path(".")` until `main` sets it, `WAKE_DB` (`operator/session-brief.py:45`), `PEER_DROPS` (`operator/session-brief.py:49`), `LANDING_BRANCH` (`operator/session-brief.py:51`), `LANDING_REF` (`operator/session-brief.py:52`) and `BOUNDS` (`operator/session-brief.py:53`)
- `operator/session-brief.py:125` — `run`, which runs every command with `cwd=CHECKOUT` under the brief's 35-second deadline, and takes no `cwd`
- `operator/session-brief.py:179` — `bounds`, which reads `origin/ergane-buildout:operator/bounds.yaml` in `CHECKOUT`, says when the checkout's copy differs, falls back to that copy when the read fails, and drops lines that begin `#`
- `operator/session-brief.py:193` — `floor`, which lists every running `EscalationWorkflow` and workflow on the host, and whose tip line names `ergane-buildout` and `main`
- `operator/session-brief.py:229` — `wake_daemon`, which counts every `deadline` and `needs_judgment` event for 285's `+ N more events` line, and `operator/session-brief.py:282` — `wake_lines`
- `operator/session-brief.py:318` — `pull_requests`, `operator/session-brief.py:335` — `findings`, `operator/session-brief.py:355` — `specs` and `operator/session-brief.py:371` — `peer_drops`
- `operator/session-brief.py:395` — `rows_reader`, read-only
- `operator/session-brief.py:435` — `asks_section`, `operator/session-brief.py:512` — `grants_section`, `operator/session-brief.py:582` — `queue_section` and `operator/session-brief.py:613` — `work_section`
- `operator/session-brief.py:534` — `pending_due`, the brief's copy of the due rule
- `operator/session-brief.py:1149` — `checkout_from`, and `operator/session-brief.py:1164` — `main`, which injects only when 285's `member` accepts the hook and titles the brief `# Ergane operator brief, <time>`

`operator/wake.py`
- `LANDING_BRANCH` (`operator/wake.py:46`), `SCHEMA_VERSION` (`operator/wake.py:51`), 1, and `SCHEMA` (`operator/wake.py:53`), whose `events.target` is `CHECK (target IN ('ergane', 'unknown'))`
- `WOULD` (`operator/wake.py:85`), which labels every `deadline` event `start a deadline turn`, and `operator/wake.py:316` — `event`, which records `would` as `WOULD[class_]`; US4 changes neither (decision 6 of 2026-12-11, as Bryan answered it on 2026-12-12)
- `operator/wake.py:104` — `open_db`, which refuses every version but 1
- `operator/wake.py:243` — `CliSources.remote_url`, and `operator/wake.py:306` — `normalize_remote`, which reduces every form of a remote to `host/owner/repo`
- `operator/wake.py:377` — `classify`, which records a target's events unless it is `other`, counts `other` as `skipped_other`, and gives `landing_tip_moved` the target `ergane`
- `operator/wake.py:488` — `resolve_targets`, which calls an epic `ergane` when its `target_repo`'s origin is the checkout's, `other` when it is not, `unknown` when either cannot be read
- `operator/wake.py:514` — `wake`, one `BEGIN IMMEDIATE` transaction around the snapshot and its events, each inserted with `INSERT OR IGNORE`, so an event keeps the wake that first recorded it however many wakes see it again; a wake stores its snapshot only when it differs from the last `ok` wake's

`operator/turns.py`
- `CHECKOUT` (`operator/turns.py:24`); `FRESH_S` and `MAX_TURNS_PER_CLAIM` (`operator/turns.py:33`), 3600 and 2; and `WAITING` (`operator/turns.py:37`), which maps the three event kinds that wait on the operator, `escalation_pending`, `question_new` and `question_near_expiry`, to the snapshot table that lists their subjects while they wait
- `operator/turns.py:114` — `when_event`, and `operator/turns.py:141` — `due_rows`, which never looks at an event's target
- `operator/turns.py:179` — `TurnWake`; `operator/turns.py:234` — `TurnWake.reap`, which reads `systemctl --user is-active` exit 3 or, since 287, exit 4 as a unit no longer running, and copies a turn's transcript from `self.transcripts`; `operator/turns.py:286` — `TurnWake.candidates`, which reads only `deadline` and `needs_judgment` events whose wake was taken in the last `FRESH_S` seconds, oldest first, skips one whose claim has an outcome or a live lease or that has had `MAX_TURNS_PER_CLAIM` turns not noted `never started`, skips a `WAITING` kind whose subject is not in the latest stored snapshot, and holds every non-escalation event whose target is not `ergane`; `operator/turns.py:430` — `TurnWake.start_turn`, which renders `{tree}`, `{checkout}` and `{ops}` into the settings' raw text, then, since 287, renders `operator/turn.md` with the same three in a loop of its own into `<ops>/turns/<turn_id>/turn.md`, passes that file to `--append-system-prompt-file`, and runs the unit in `self.checkout`
- `operator/turns.py:497` — `act_on`, which derives the transcripts folder from the checkout, then, with `deadline` on, starts a deadline turn for every `deadline`-class candidate with no hold, and, with `judgment` on, holds each `needs_judgment` candidate with `ordinary_hold`'s reason or starts an ordinary turn for it; 287 did not change it, and US5 leaves its code as it is

`operator/act.py`
- `CHECKOUT` (`operator/act.py:32`) and `QUEUE_BOUND` (`operator/act.py:37`)
- `operator/act.py:44` — `run`, every command with `cwd=CHECKOUT`, evaluating `scripts/ergane-env.sh` there when asked
- `operator/act.py:118` — `event_target`, and `operator/act.py:159` — `check_target`, which refuses an epic that is not Ergane's
- `operator/act.py:218` — `floor_action`, whose press rule is coded from Ergane's `escalation_buttons` scope: RETRY while offered, KILL only when it is not
- `operator/act.py:249` — `observe`, and `operator/act.py:269` — `defer`, which refuses an escalation that offers RETRY or KILL because the bounds answer it
- `operator/act.py:326` — `run_row`, which reads `operator/bounds.yaml` at `ergane-buildout` through `gh api` and the `ergane-buildout` tip for `@landing_tip`, for any queued row

`operator/turn-settings.json` holds three placeholders, `{tree}`, `{checkout}`
and `{ops}`; `Read(/{checkout}/**)` is its one checkout read; it allows only
`rows.py ask`, `work` and `close-work` among the rows verbs; and its brief hook
is `python3 -I {tree}/operator/session-brief.py --checkout {checkout}`. 287
left it unchanged.

`operator/turn.md` is 287's template: 3,470 characters with 12 `{tree}`s,
4,934 when rendered with a 128-character tree path, under 282's bound of 6000.
Its only `python3 -I {tree}/operator/...` code spans are its 12 full commands,
one to a list item, and its prose names each command by its verb, as "the
`ask` command".

`operator/STATELESS-DESIGN.md` scopes the design to Ergane ("plate-solver stays
with its own seat"; "non-Ergane events are skipped").

**The CLI pieces this spec reuses**
- `factory/cli/init.py:271` — `resolve_repo_root`, which refuses a folder outside git and a linked worktree, and `factory/cli/init.py:1134` — `init_command`, which writes the scaffold, registers the repository and reconciles its roadmap schedule (`factory/cli/init.py:1489` — `_schedule`)
- `factory/verify/factory_yaml.py:1412` — `resolve_manifest_path`, and `factory/verify/factory_yaml.py:1457` — `load_factory_config`, which gives `landing_branch`
- `factory/registry.py:159` — `resolve_state_home`, `factory/registry.py:254` — `Registry` (its `for_path`), and `factory/registry.py:375` — `load_registry`
- `factory/cli/skills.py:828` — `install`, `factory/cli/skills.py:236` — `skills_teardown`, `factory/cli/skills.py:277` — `survey_skills_teardown` and `factory/cli/skills.py:711` — `_atomic_write_bytes`: a manifest of what was written, with digests, removal of unchanged owned entries only, and atomic writes. `_atomic_write_bytes`'s temporary is written with `write_bytes`, so its mode is the umask's: it neither keeps the target's mode nor makes a new file `0600`, and US6 writes its own (US6's design)
- `factory/cli/nouns/skills.py:25` — `add_parser`, the shape of a noun with verbs
- `SKILL_TEARDOWN` (`factory/cli/uninstall.py:138`), `factory/cli/uninstall.py:206` — `Step`, and `STEPS` (`factory/cli/uninstall.py:1030`), teardown's ordered table of seven steps
- `factory/cli/uninstall.py:741` — `_survey_state`, `factory/cli/uninstall.py:795` — `_state_removal_subjects` and `factory/cli/uninstall.py:829` — `_perform_state`: `clear state --purge` keeps a retained skill manifest, carried as `retained_skill_manifest` from the skill step, and removes everything else under the state home
- `factory/operator/context_store.py:79` — `ContextStore`, spec 205's store, which nothing outside `factory/operator/` imports

**The diff check US9 extends**
- `DIFF_SCOPES` (`factory/verify/diffcheck.py:128`), the worktree and docs scopes, whose proof of work is the diff
- `factory/verify/diffcheck.py:180` — `check_output`, which, for a diff scope, extends `violations` with `dispatched_spec_violations` and `frozen_contract_violations` after `hygiene_violations`, and hands them to `decide_passed`, so any violation fails the attempt before the judge
- `factory/verify/diffcheck.py:341` — `hygiene_violations`, `factory/verify/diffcheck.py:372` — `dispatched_spec_violations` and `factory/verify/diffcheck.py:393` — `frozen_contract_violations`, each returning a `HygieneViolation(path=..., rule=...)` for every path it refuses
- `factory/verify/diffcheck.py:476` — `_changed_paths`, the uncommitted paths and then `git diff <base> --name-only`, so a committed rename lists only its new path

**The packaging US10 extends**
- `pyproject.toml`'s `[tool.hatch.build.targets.wheel.force-include]`, which maps the skills, the persona example, the container profiles and the default floor into `factory/`, and `[tool.hatch.build.targets.sdist]`'s `include`, which carries every file the wheel force-includes
- `factory/cli/skills.py:545` — `_packaged_payload`, which reads `factory/skills/` beside the installed package and otherwise the source tree beside the package's parent, the editable install's layout
- `factory/supervision/deploy.py:670` — `_remove_checkout`, which removes a retired deployment's tree with `git worktree remove`

**The deployment US12 extends**
- `factory/supervision/deploy.py:326` — `_deploy`, which, inside the deploy lock, freezes the build, syncs and starts it, awaits its registration, calls `_set_current` unless the build is already current, then runs `_sweep`. It freezes from `layout.install_root`, the checkout whose `factory` package is running.
- `factory/cli/nouns/worker.py:79` — `_deploy`, the `ergane worker deploy` verb, which passes `resolve_layout()`, so a deploy freezes from, and runs the code of, the package of the `ergane` that runs it
- `factory/cli/skills.py:720` — `_atomic_replace_symlink`, which makes a temporary link named with the pid beside the path, `os.replace`s it over the path, and removes the temporary link in a `finally`; `factory/cli/skills.py` imports only the standard library at module scope
- `factory/supervision/deploy.py:299` — `deploy`, the engine's entry, which takes the deploy lock; `factory/supervision/deploy.py:457` — `_set_current`, which raises `OperatorError` (`factory/cli/errors.py:30`), saying a re-run converges, when Temporal refuses; and `factory/supervision/deploy.py:80` — `DeploymentsUnavailable`, the fake directory's refusal
- `factory/supervision/deploy.py:536` — `sweep`, the probe's entry, which takes the same lock and calls `_sweep`
- `factory/supervision/deploy.py:168` — `reapable`, the pure reap decision, which spares `snapshot.current`, and `factory/supervision/deploy.py:563` — `_sweep`, which reads the snapshot and each version's open work and calls it
- `factory/supervision/deploy.py:605` — `_reap`, which stops a build's unit, removes `deployment_tree(build_id)` through `_remove_checkout` and its wrapper folder by `rmdir`, and deletes the server's record; nothing in it lists `deployments/`
- `factory/supervision/units.py:173` — `deployed_instances`, which names an instance for every folder entry under `deployments_dir`, following links, for `factory/supervision/units.py:1220` — `uninstall`
- `factory/supervision/units.py:214` — `InstallLayout`, with `factory/supervision/units.py:273` — `deployments_dir` and `factory/supervision/units.py:280` — `deployment_tree`, and `DEPLOYMENT_TREE_DIRNAME` (`factory/supervision/units.py:153`)
- `factory/supervision/units.py:311` — `resolve_layout`, which reads no declaration to give `deployments_dir`
- `operator/wake-current.sh`, which builds the wake's tree from Temporal's current version, not from any link

**Spec 285's landed pieces this spec builds on.**
- Rows schema 2 and its tables `row_lifecycle`, `sessions` and `prompts`; the verbs `keep`, `prompt`, `seen`, `session-end` and `reconcile`; `--session`, `--at` and `--done-when`; `SILENT_VERBS` (all in `operator/rows.py`, above).
- `operator/session-hook.py`: `operator/session-hook.py:111` — `main`, whose argparse declares `--checkout` with `required=True` and `--rows-file`, and returns 0 on any argparse exit, so a missing `--checkout` prints argparse's usage error on stderr and exits 0; `operator/session-hook.py:35` — `load_rows`, which reads `--rows-file` or runs `git show origin/ergane-buildout:operator/rows.py` in the checkout; `operator/session-hook.py:43` — `member`, which takes the hook input and a checkout; `operator/session-hook.py:61` — `call_rows`, which runs the loaded `rows.py`'s `main` in-process with `--by session-hook`; and `operator/session-hook.py:80` — `stop_reason`, whose reconcile command is `cd <checkout> && s="$(git show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s" reconcile --session <id> --through <number> --by "<your name>"`. Membership is decided before `rows.py` is loaded, and the hook learns the database path only from the loaded `rows.py` (`DEFAULT_DB`).
- In the brief: `operator/session-brief.py:121` — `clock`, `operator/session-brief.py:1156` — `member` (the hook's `cwd` resolved equal to `CHECKOUT`, or `hook_event_name` with `CLAUDE_PROJECT_DIR` naming it), `Item` (`operator/session-brief.py:96`) and `operator/session-brief.py:99` — `Rows`, `PARTS` (`operator/session-brief.py:68`) for `--part head|rows|summaries`, `operator/session-brief.py:855` — `fit_brief`, `operator/session-brief.py:944` — `measure_brief`, `operator/session-brief.py:660` — `prompts_section` (`## Unreconciled prompts`), `operator/session-brief.py:993` — `attention_lines`, `operator/session-brief.py:1071` — `hook_header`, whose part 2 and part 3 headers say `# Ergane operator brief, part 2 of 3: open rows` and `... part 3 of 3: live summaries`, `operator/session-brief.py:1090` — `print_sizes`, whose first line is `# Ergane operator brief sizes, <time>`, the `all:` commands `ALL_WORKFLOWS` (`operator/session-brief.py:79`) to `ALL_SPECS` (`operator/session-brief.py:83`), and `operator/session-brief.py:409` — `lifecycle_join`, which joins `row_lifecycle` only when that table exists. `main` adds the attention lines to the title twice: through `hook_header` for the injected head or whole string, and in its own `full_title`, which `measure_brief`, `--sizes` and the written file use. `main`'s `systemMessage` begins `Ergane operator brief loaded`.
- The brief's two ephemeral files, `BRIEF_NAME = "brief.md"` (`operator/session-brief.py:62`) and `ROWS_NAME = "brief-rows.md"` (`operator/session-brief.py:63`), read by `main`, `print_sizes` and `fit_brief`'s no-spill fallback. `operator/session-brief.py:724` — `brief_dirs` names two per-user temporary folders, `$XDG_RUNTIME_DIR/ergane-brief` (only for an absolute runtime path) and `/tmp/ergane-brief-<uid>`, and `operator/session-brief.py:784` — `write_brief_file` writes into the first usable one through a temporary `.<name>.<pid>.tmp`. `operator/session-brief.py:816` — `cleanup_brief_files` runs in both folders after the hook output is flushed, never for the summaries part, and removes only a regular file that `BRIEF_FILE_PATTERN` (`operator/session-brief.py:67`) `fullmatch`es, older than 24 hours, other than the file just written. Nothing is written inside a turn, or with `--text` or `--sizes`.
- The notices' fallback command, `operator/session-brief.py:844` — `sizes_command`, `cd <checkout> && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null`, the one function behind every `--sizes` command a notice prints: when a part does not fit, when no folder is usable, when a write fails, inside a turn and with `--text`, all through `fit_brief`.
- The done checks: `operator/session-brief.py:493` — `done_checks`, which caches each condition by its canonical JSON in `DONE_CACHE` (`operator/session-brief.py:89`), reset by each `main`, and counts any exception as a condition not read; `operator/session-brief.py:466` — `done_condition`, which reads an `epic` condition through Temporal with `env_script=True`, a `pr` condition with `gh pr view <N>` and a `spec` condition with `git show origin/ergane-buildout:specs/<D>/spec.md`; each through `operator/session-brief.py:453` — `done_read`, which calls `run`.
- `operator/skills/ergane-brief/SKILL.md`, which runs `cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null`, so it works from any folder. Around that command it holds an intro line, `Run the landed brief from the operator checkout:`; a sentence telling the agent to use `ERGANE_OPERATOR_CHECKOUT` when set; 285's sentence telling it, when the variable is not set, to replace `/path/to/ergane` with the operator checkout; and a sentence saying the `s=… &&` guard makes a failed `git show` fail the command.
- `operator/README.md`'s `## Rows` says `Rows schema 2 adds lifecycle, sessions and prompts tables`, and 285 added `## Session hooks` directly after `## Hooking it up`.
- The test modules `tests/test_285_us1_rows_keep_their_time_session_and_review.py` to `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`.

285 landed without the hook's `--store-text` switch, so no prompt text is ever
stored, and with the brief's two candidate folders. This spec depends on
neither.

**Spec 287 has landed** (Bryan, 2026-12-11: it lands before this one), and
this trio is re-anchored on it (trap 1).
`287-a-turn-can-act-and-the-wake-reaps-it` fixed three things. Two are in the
turns. `turn.md` named each verb bare, which the turn allowlist's full
`python3 -I <tree>/operator/...` rules deny, so 287 rewrote it with its 12
full commands and renders it for each turn. And `TurnWake.reap` raised on
`systemctl is-active`'s exit 4, which a collected turn unit gives, so 287
reads it as a unit no longer running. The third is not a turn's: the wake's
own oneshot unit, `operator/systemd/ergane-operator-wake.service`, whose
`RuntimeMaxSec=90` systemd ignores for `Type=oneshot`, became
`TimeoutStartSec=90`, and `operator/README.md`'s last sentence says so. A
turn's own `RuntimeMaxSec` holds, since its `systemd-run` unit is
`Type=simple`. 287's render of `turn.md` is its own: the settings stay
rendered exactly as 282 renders them, and the two do not share a `render`
(287's plan, US2 design), so US5 changes the settings' rendering without
touching `turn.md`'s. 287 left `operator/turn-settings.json`, `act_on`, the
lanes and the limits unchanged. Where 287 and this spec meet:
`operator/turns.py` (287's `TurnWake.reap` and `TurnWake.start_turn`), which
US4 and US5 write; `operator/turn.md` and `operator/turn-settings.json`,
which US5 writes; `tests/test_282_us2_a_turns_tools_are_closed.py`, whose
prompt test 287 edited and whose settings tests US5 edits; and 287's two test
modules, which US4 and US5 preserve. No story changes the README's sentence
on the wake's limit, and `operator/STATELESS-DESIGN.md` keeps its two lines
naming `RuntimeMaxSec`, which 287 left and US6's note does not touch.

**Tests that pin what this spec changes.** This is the exact list, found with
`git grep` of the two schema versions, the teardown step count (`/7` and
`of 7`), the step table and the turn template's placeholders, restricted to
`tests/`, re-run at `aed6c755` over 285's modules too and at `11ac0c34` over
287's; 285's own pins are under "Spec 285's test modules" below. Trap 8 holds
each story to both lists.
- **US1**: `tests/test_281_us1_asks_grants_and_work_are_rows.py:95` — `test_an_ask_is_an_open_row` asserts the rows version, and `tests/test_281_us1_asks_grants_and_work_are_rows.py:324` — `test_schema_version_mismatch_refuses_without_schema_changes` writes an unknown one. 285 moved them to 2 and 3; US1 moves them to 3 and 4.
- The re-run's other new hits only insert a version into a fixture database the brief reads read-only, and pass unedited: `tests/test_285_us5_stale_and_done_items_come_first.py:51` — `database` writes version 1 or 2, and `tests/test_285_us6_unreconciled_sessions_are_listed.py:285` — `test_no_database_schema_one_and_empty_schema_two_are_read_only` writes version 1.
- **US4**: `tests/test_280_us1_a_wake_records_the_floor.py:272` — `test_the_first_wake_creates_the_database_and_the_schema_once` asserts wake version 1 and refuses 2.
- **US5**: `tests/test_282_us2_a_turns_tools_are_closed.py:27` — `test_the_template_renders_as_json`, `tests/test_282_us2_a_turns_tools_are_closed.py:50` — `test_every_bash_rule_is_a_fixed_prefix_and_forbidden_tools_are_denied` and `tests/test_282_us2_a_turns_tools_are_closed.py:74` — `test_only_the_brief_session_start_hook_and_three_placeholders_exist`, with the module's `rendered_settings` helper, pin the template's allow list, deny list, three placeholders and brief command. Spec 287's pins on `turn.md` and a started turn's settings stay as they are, and pass unedited: `tests/test_282_us2_a_turns_tools_are_closed.py:95` — `test_the_prompt_carries_the_seven_points_in_order_within_6000_characters` holds 282's seven points and 287's phrases, and `tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:117` — `test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator` and the module's other tests hold exactly 12 full commands, each matching one `Bash(<prefix> *)` allow rule and no deny rule, every `Bash` rule of that shape, no `act.py` or `rows.py` verb named outside a full command, the rendered `turn.md` written from three replacements, and 6000 characters with a 128-character tree path. US5's two denials have that shape and match none of the 12, and its two sentences name commands by verb. And `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:492` — `test_candidates_filter_targets_age_pending_and_finished_or_live_claims` pins the 3600-second window on escalations: its `old` escalation, recorded 3601 seconds before and still in the latest stored snapshot, must start no turn, which US5's waiting-event rule (Bryan, 2026-12-12) reverses; US5 replaces its two aged events with a kind that keeps the window. A read of every `age=` in the 280 to 287 tests finds no other event recorded more than 3600 seconds before a wake acts.
- **US8**: `tests/test_teardown_owns_the_ordering.py:252` — `test_the_step_table_declares_the_order_the_spec_does`, `tests/test_teardown_owns_the_ordering.py:274` — `test_teardown_performs_its_steps_in_the_declared_order`, `tests/test_teardown_owns_the_ordering.py:316` — `test_check_reaches_no_acting_half`, `tests/test_teardown_owns_the_ordering.py:390` — `test_a_step_with_nothing_to_do_says_so_by_name`, `tests/test_teardown_owns_the_ordering.py:441` — `test_a_refused_step_stops_the_verb_and_names_what_was_done` (`step 4 of 7`) and `tests/test_teardown_owns_the_ordering.py:472` — `test_dispatch_with_no_owner_is_a_refusal_not_a_skipped_step` (`step 1 of 7`); `tests/test_087_us4_skills_teardown.py:198` — `test_wide_uninstall_purge_preserves_only_needed_skill_evidence` and `tests/test_087_us4_skills_teardown.py:242` — `test_check_drives_real_skill_and_state_surveys_without_performs` (`5/7 skill teardown`, `6/7 clear state`); and `tests/test_teardown_container_step.py:406` — `test_the_engine_comes_down_before_the_units_and_before_the_state_goes` (`3/7` and `4/7`).
- **US2, US3, US6, US7, US9, US10 and US11**: no landed test outside 285's modules pins a value they change; trap 34 and trap 35 name the source and namespace shapes 280 to 285's tests read, which US2, US3, US4 and US11 keep. `git grep` of `bounds.yaml`, `hygiene_violations` and `force-include` in `tests/` finds tests that read the bounds file, read single force-include keys or assert other paths' violations, and none whose value changes. `tests/test_operator_bounds.py:50` — `test_the_landed_copy_run_without_a_file_needs_the_checkout_named` runs the brief as `-c` source with neither `--checkout` nor `--repo` and asserts exit 2 naming `--checkout`; US11 keeps that refusal, so the test holds unedited.
- **US12**: none. `git grep` of `deployments_dir`, `deployed_instances` and `reapable` in `tests/` finds `tests/test_worker_deploy.py`, `tests/test_worker_reap.py`, `tests/test_the_unversioned_unit_retires.py` and `tests/test_supervision_units.py`. Each builds its layout under `tmp_path` with no link, calls `reapable` without the new keyword, or asserts only that a refused deploy left no deployments folder, so each passes unedited.

Three tests read a constant rather than pin a value, and follow it unedited:
`tests/test_281_us1_asks_grants_and_work_are_rows.py` and
`tests/test_281_us2_a_queued_action_is_claimed_once.py` insert
`wake.SCHEMA_VERSION`, and `tests/test_087_us4_skills_teardown.py` iterates
`STEPS`.

**Spec 285's test modules.** Read at `aed6c755`; each is in its story's
Refinement Record entry with the disposition below.
- US1 replaces, in `tests/test_285_us1_rows_keep_their_time_session_and_review.py`, only these version assertions: `tests/test_285_us1_rows_keep_their_time_session_and_review.py:163` — `test_first_write_migrates_only_version_and_adds_new_tables_and_rows` asserts version 3, `ROWS_SCHEMA_VERSION` 3, and a table set that adds `operator_repos` and `repo_scope` beside 285's three; `tests/test_285_us1_rows_keep_their_time_session_and_review.py:197` — `test_other_versions_refuse_without_changes` refuses `(4,)` where it refused `(3,)`, and its message assertion names 3 as expected and 1 and 2 as migrating, in place of `expected 2` and `1 migrates`; `tests/test_285_us1_rows_keep_their_time_session_and_review.py:208` — `test_fresh_schema_and_missing_version_create_version_2` and `tests/test_285_us1_rows_keep_their_time_session_and_review.py:423` — `test_file_and_isolated_source_migrate_schema_1_identically` assert version 3. Every row, time, session, `done_when`, `keep` and away-log assertion stays, and `ROWS_SCHEMA` still starts with the module's `SCHEMA_1_DDL`. It preserves `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py`: `prompt`, `seen`, `session-end` and `reconcile` behave as 285 left them when `--repo` is not given, and `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py:613` — `test_readme_documents_three_hooks_and_metadata_without_universal_log_claim` still finds `schema 2` and every verb in backticks in the README's `## Rows`. It also preserves `tests/test_285_us3_every_open_row_has_one_line.py`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py` and `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`, which read `ROWS_SCHEMA` from `rows.py`'s source (trap 36).
- US2 replaces, in `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`, only the names of the files the brief writes, `brief.md`, `brief-rows.md` and their temporaries, which become `brief.ergane.md`, `brief-rows.ergane.md`, `.brief.ergane.md.<pid>.tmp` and `.brief-rows.ergane.md.<pid>.tmp`: in `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:85` — `test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:167` — `test_whole_moves_summaries_in_order_after_ids_and_keeps_bounds`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:199` — `test_fallback_is_exact_and_ignores_tmpdir`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:269` — `test_failed_atomic_write_names_error_and_counts_and_preserves_other_entries` (its existing file and its pre-made temporary, which must carry the name the brief now writes for the collision it tests), `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:442` — `test_cleanup_only_removes_expired_regular_brief_names_in_both_folders` (the written name and file), `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:503` — `test_read_only_modes_do_not_open_create_write_or_remove_brief_folders`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:624` — `test_public_runtime_equal_to_fallback_root_still_requires_private_runtime_parent`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:648` — `test_files_never_include_the_hook_session` and `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:659` — `test_a_written_folder_is_opened_once_and_all_file_io_uses_its_descriptor`. The fixtures that hold 285's unslugged names, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:410` — `old_files` and the `leave it` files in `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:223` — `test_both_unusable_folders_are_unchanged_and_report_reasons`, stay: the widened cleanup still removes the first, and nothing writes the second. In `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py` it replaces only the file names in `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:101` — `test_sizes_prints_the_table_then_every_line_without_files` (the `brief-rows.md` path in the report; its old `brief.md` fixture stays), `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:173` — `test_full_output_equals_the_neutral_file_the_whole_hook_writes`, `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:217` — `test_sizes_reports_moved_summaries_and_oversized_fixed_sections`, and the README phrases `brief.md` and `brief-rows.md` in `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:293` — `test_readme_documents_parts_files_knobs_inspection_and_operator_install`, which become `brief.<slug>.md` and `brief-rows.<slug>.md`. In `tests/test_285_us6_unreconciled_sessions_are_listed.py` it replaces only the written file's name in `tests/test_285_us6_unreconciled_sessions_are_listed.py:313` — `test_session_line_fits_and_overflow_files_use_no_session_or_hook_process`. It preserves `tests/test_285_us3_every_open_row_has_one_line.py` with no `--repo`, and `tests/test_285_us5_stale_and_done_items_come_first.py`, whose done checks for `ergane` read as 285 left them, through `tests/test_285_us5_stale_and_done_items_come_first.py:166` — `completion_stub`, a `run` stub that takes no `cwd`.
- US3 preserves `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py`, `tests/test_285_us3_every_open_row_has_one_line.py`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`, `tests/test_285_us5_stale_and_done_items_come_first.py`, `tests/test_285_us6_unreconciled_sessions_are_listed.py` and `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`, as US2 left them.
- US4 preserves `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`, whose `wake_database` runs `wake_daemon` on an `events` table with no `target` column (US4's design), and `tests/test_285_us3_every_open_row_has_one_line.py`, `tests/test_285_us5_stale_and_done_items_come_first.py`, `tests/test_285_us6_unreconciled_sessions_are_listed.py` and `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`, which reach `pending_due` through `queue_section` or `main`.
- US11 replaces, in `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:269` — `test_skill_names_the_guarded_provider_neutral_command_and_output_contract`, only `assert COMMAND in skill`, which asserts the command US11's design gives through a constant of its own, and the phrases `replace /path/to/ergane with the operator checkout` and `When it is not set` (with their backticks), which become phrases of the `--checkout` sentence US11's design gives. The module's `COMMAND` constant stays 285's: `test_readme_documents_parts_files_knobs_inspection_and_operator_install` asserts it in the README, which no story changes there, and the same skill test runs it to prove a failed `git show` fails. It preserves 285's brief and hook modules: with `ERGANE_OPERATOR_EXE` unset and a checkout, or `HAS_CHECKOUT` at its default where a test calls `fit_brief` without `main`, every command they print is 285's.
- Every other 285 module passes unedited under every story (trap 9).

## Measured facts

Measured on tharpebox on 2026-12-09, read-only:

- `/home/tharpeboxadmin/code/ergane/.claude/settings.local.json` holds
  `permissions` and one `SessionStart` entry: matcher
  `startup|resume|clear|compact`, timeout 45, command `cd
  /home/tharpeboxadmin/code/ergane && s="$(git show
  origin/ergane-buildout:operator/session-brief.py)" && exec
  /home/tharpeboxadmin/miniconda/bin/python3 -I -c "$s" --checkout "$PWD"`.
  285's Operator step will replace it with six hand-written entries. No other
  settings file holds a hook: `~/.claude/settings.json` has no `hooks` key,
  there is no `~/.codex/hooks.json`, and plate-solver's `.claude` has no
  settings file. One installed plugin's hooks do run in every session; see the
  plugin facts below.
- That file is ignored by git only through the user's global excludes,
  `~/.config/git/ignore` (`**/.claude/settings.local.json`). plate-solver's
  own `.gitignore` ignores `.claude/` whole.
- **Visibility.** `gh api repos/bryantharpeorg/plate-solver --jq .visibility`
  gives `public`, and plate-solver's `.gitignore` calls it "this public repo".
  The same read of `bryantharpeorg/ergane` gives `private`.
- plate-solver's manifest declares `landing_branch: main`; its origin is
  `https://github.com/bryantharpeorg/plate-solver.git`. Ergane's manifest
  declares `landing_branch: ergane-buildout`.
- `~/ergane-ops/plate-solver/` holds the seat's `operator-packet.json`, whose
  `authorizations` hold 7 approved and 7 awaiting approval, a 757,698-byte
  `README.md`, 25 `successor-prompt*.md` handoffs and 10 drops for the Ergane
  operator. It has no bounds file, away-log or `operator.db`. The packet's
  standing away-mode approval lets the seat press RETRY only; KILL, KILL_EPIC
  and PAUSE_EPIC stay Bryan's.
- `sqlite3 -readonly ~/ergane-ops/operator/operator.db`: rows schema 1; asks
  16 open, 11 granted, 1 withdrawn; grants 4 active, 9 spent; work 5 open, 2
  done; no queued rows, claims or wake tables. Three rows are the Ergane
  operator's own work about the plate-solver seat: ask `ps_074_us5_stall`,
  grant `ps_074_us5_reply_and_finding`, work `ps_074_us5_reply`.
- `uv run ergane repo list` lists only `plate-solver`, at
  `/home/tharpeboxadmin/code/plate-solver`, from
  `~/.local/state/ergane/repos.json`. Ergane's dispatch scripts build a clone
  under `~/ergane-ops/0.7/`.
- `uv run ergane spec list /home/tharpeboxadmin/code/plate-solver/specs`, run
  in the Ergane checkout, lists plate-solver's specs. None of them reaches
  `landed` on its `origin/main`: `git grep -h "^state:" origin/main --
  'specs/*/spec.md'` in plate-solver gives 59 `state: ready` and nothing else,
  so a 285 `spec` done condition, true only at `landed`, never comes true
  there.
- `pyproject.toml`'s wheel packages `factory` and force-includes the skills,
  the persona example, the container profiles and the default floor: no
  `operator/` file. `ergane` is not on `PATH`; `python3` is
  `/home/tharpeboxadmin/miniconda/bin/python3`.
- **Every `ergane` on this host is an editable install.**
  `~/code/ergane/.venv`'s `ergane_cli-0.8.0.dist-info/direct_url.json` reads
  `{"url":"file:///home/tharpeboxadmin/code/ergane","dir_info":{"editable":true}}`,
  so it runs that checkout's working tree: today branch
  `operator/an-attempt-is-handed-only-its-own-record` at `7ca5a6e8`, with three
  uncommitted files and no `operator/` folder. The deployed worker's venv is
  editable on `~/.local/state/ergane/supervision/deployments/6dd8847f/tree`,
  the only deployment folder present, because `_remove_checkout` removes a
  retired deployment's tree. A uv tool `ergane-cli` 0.6.0 is recorded with its
  entry point at `~/.local/bin/ergane`, which does not exist.
- **The deployed build, read on 2026-12-10.** Its
  `.venv/lib/python3.12/site-packages/ergane_cli-0.9.0.dist-info/direct_url.json`
  reads
  `{"url":"file:///home/tharpeboxadmin/.local/state/ergane/supervision/deployments/6dd8847f/tree","dir_info":{"editable":true}}`:
  the real build folder, so no link could appear in it. Its `.venv/bin/ergane`
  starts
  `#!/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/6dd8847f/tree/.venv/bin/python`,
  so running it through a link still runs that build's own interpreter.
  `deployments/` holds `6dd8847f` only and no `current`; both folders are mode
  `0775`. The probe unit runs `ergane-run.sh factory.supervision.probe`, whose
  default root and interpreter are `/home/tharpeboxadmin/code/ergane` and its
  `.venv/bin/python3`, so the probe's sweep runs the operator checkout's code; each
  `ergane-worker@<build>.service` runs its own `deployments/<build>/tree`.
- **How the Operator deploys.** With the current worker's CLI, not with `uv
  run ergane` from `~/code/ergane`: the 12-09 deploy of `6dd8847f` ran
  `deployments/85a57c66/tree/.venv/bin/ergane worker deploy` with its full
  sha, as the operator session recorded it. A deploy therefore runs the code
  of the build that was current before it. `~/code/ergane`, at `7ca5a6e8`,
  does not contain `6dd8847f`.
- **Bounds and the environment.** Ergane's `operator/bounds.yaml` names
  `~/ergane-ops`, in `observe`'s scope, and `~/.cache`, in a candidate, and
  holds no `$`. No `ERGANE_*` variable is set in this operator session's
  environment, and `systemctl --user show-environment` holds none either.
  `turns.py` passes `--setenv ERGANE_OPS_DIR=<ops>` and `ERGANE_TURN_DIR` to
  every turn (`operator/turns.py:475`), and `HOME` comes from the user
  manager. `rows.py` and the brief default `ERGANE_OPS_DIR` to `~/ergane-ops`
  (`OPS`, `operator/rows.py:24`).
- **The diff check.** `dispatched_spec_violations` landed with 137 US1
  (`a5154742`, 17,445 bytes) and `frozen_contract_violations` with 272 US5
  (`3f641ab9`, 50,723 bytes). Neither, and no other rule, names
  `operator/bounds.yaml`.
- **Claude Code plugins**, read with `--help` and from `~/.claude/plugins`,
  with nothing installed by this refinement: Claude Code 2.1.330's `claude plugin install` takes `-s
  user|project|local`; `claude plugin marketplace add <path>` takes `--scope
  user|project|local`; `claude plugin uninstall -s <scope>` removes one. An
  installed plugin is copied to `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`,
  listed with its scope in `~/.claude/plugins/installed_plugins.json`, and
  turned on by `enabledPlugins` in that scope's settings file. Official plugins
  on this host declare `SessionStart`, `UserPromptSubmit` and `Stop` hooks in
  `hooks/hooks.json`, with commands under `${CLAUDE_PLUGIN_ROOT}`; none declares
  `SessionEnd`. One plugin is installed: `impeccable@impeccable` 4.0.2, at user
  scope, listed in `installed_plugins.json` and enabled by `enabledPlugins` in
  `~/.claude/settings.json`. Its `hooks/hooks.json` declares `PostToolUse` and
  `Stop`, so a plugin's `Stop` hook already runs in every session on this host.
  codex-cli 0.160.0 is installed and reads its own hooks file.

## What already exists, and what it saves

Before designing anything, each component was looked for in the tree and on
the host.

| Need | Existing piece | Used? | What it saves |
| --- | --- | --- | --- |
| Rows with a repository | `rows.py`, its one transaction and its version rule (285 adds the migrate-in-place rule) | Extended | A second store, a second writer and a second migration path. Two tables and two verbs instead. |
| A durable name for each repository | The registry (`load_registry`, `Registry.for_path`) | Yes, for every repository but Ergane | The slug rule and a name that survives a renamed folder. Ergane is not in this host's registry and its registered path would be the build target, so its slug is the reserved `ergane`, tied to the Ergane checkout by install. |
| Each repository's landing branch | `resolve_manifest_path` and `load_factory_config` | Yes | Parsing YAML from standard-library scripts, which cannot. Install reads it and stores it in the row. |
| Target resolution | `resolve_targets` and `normalize_remote` in the wake | Extended | A second origin matcher. |
| The brief, the hook, the parts, the ephemeral files | 285's brief and `session-hook.py` | Extended with `--repo` and slugged file names | A brief per repository. |
| Refusing a linked worktree | `resolve_repo_root` | Yes, for the target, and for the Ergane checkout the install manifest records | A second worktree check. |
| Refusing a path in a node's diff | `check_output`'s violation list, beside `dispatched_spec_violations` and `frozen_contract_violations` | Extended by one function (US9) | A second gate and verdict path: the refusal fails the attempt before the judge through `decide_passed` and reaches the retry prompt, as theirs do, in every target. |
| Shipping files in the wheel, and finding them in an editable install | `pyproject.toml`'s force-include and sdist include, and `_packaged_payload`'s fallback | Their pattern (US10) | A loader per layout. |
| Writing hooks, and removing them | `ergane skills install` and its teardown: a manifest of digests, removal of unchanged owned entries, atomic writes, a teardown step, a manifest `clear state` retains | Its pattern, `_atomic_write_bytes`'s shape with the mode set, and the retained-manifest rule | The ownership model. 087 US2 to US4 took 106 KB to build it. |
| Writing hooks through Claude Code itself | A Claude Code plugin installed at local scope | No (decision 10) | It would replace the settings merge, the digest manifest, `entry_states`, most of US7 and US8's survey and perform. Its limits are under decision 10. |
| A path that outlives a deploy | None: nothing on disk names the current build, and `operator/wake-current.sh` asks Temporal each time | Built (US12): one link, one keyword on `reapable`, one filter in `deployed_instances` | A second reap decision, and an install after every deploy (question 11's option (d)). |
| Joining a repository | `ergane init` | Not changed (decision 4) | |
| Host teardown | `ergane uninstall`'s ordered `STEPS` | One more row | A second teardown path. |
| Session and context storage | Spec 205's `ContextStore` | No | See below. |

**Why not spec 205's store.** Spec 285 did not reuse it because it imports the
`factory` package, while every `operator/` script is standard library only and
runs as `-c` source from `git show`, and because nothing on this host wires it.
Under decision 3 the CLI runs packaged copies, still as `-I -c` source, so the
scripts stay standard library only and both reasons hold. A third appears: its
model is captured messages and context revisions per operator and project,
with protected-content exclusion, and it holds no ask, grant, queued action,
claim, work row or wake event. Its
`projects` table is a per-project identity like `operator_repos`, but adopting
it would mean replacing `rows.py`, not extending it.

## Terms

- **Operator repository**: a repository the operator serves. One
  `operator_repos` row: a slug, the absolute checkout its sessions run in, its
  landing branch, and whether it is active.
- **The Ergane checkout**: the checkout in which the brief's floor, findings
  and specs reads run `scripts/ergane-env.sh` and `uv run ergane`, and the
  `ergane` repository's own checkout. It is what `--checkout` names. Under the
  draft's design for decision 3 it no longer supplies the session scripts, and
  a host may have none.
- **The packaged copy**: the brief, the session hook and `rows.py` as the
  installed package carries them, `factory/operator-scripts/` in a wheel or
  `operator/` beside the package in an editable install, run by `ergane
  operator run` (US10).
- **The link**: `deployments/current` in the supervision state home, a
  symlink US12's deploy points at the build it made current. Its `ergane`,
  `deployments/current/tree/.venv/bin/ergane`, is `InstallLayout.current_ergane`
  and the only editable `ergane` install records (question 11).
- **A placeholder**: `${HOME}` or `${ERGANE_OPS_DIR}` in a bounds file,
  filled from the reading process's environment. Bryan's pick named
  placeholders "like ${ERGANE_OPS_DIR}"; the set and its rules are the
  draft's (US2).
- **The home repository**: `ergane`, always served from the Ergane checkout on
  `ergane-buildout`. Every row and session with no `repo_scope` row is its,
  because everything written before this spec was the Ergane operator's. No
  other repository may use the slug, and it is never closed. An `ergane` row,
  once install writes one, records the Ergane checkout for `status`; no reader
  takes the checkout or branch from it.
- **The repository checkout**: the operator repository's own checkout. For
  `ergane` it is the Ergane checkout.
- **Row ids are host-wide.** An ask, grant or work id names one row across
  every repository, as today: `rows.py` refuses an id any repository already
  uses. No slug is added to an id.

## Dispatch

Twelve stories. The preferred assembled change is 65,536 bytes, and the refusal
is above 98,304 (constitution Principle VIII). Each estimate is code, tests and
evidence, set against landed stories, measured with `git show --format= <sha>
| wc -c`: 281 US1 (rows.py from nothing) 53,542; 281 US2 (two verbs and
claims) 39,547; 281 US3 (row sections) 37,066; 280 US1 (the wake) 44,926; 280
US3 39,385; 282 US1 (act.py from nothing) 58,472; 282 US2 32,625; 282 US3
(turns.py lanes from nothing) 61,295; 282 US4 (run-row and the due rule, in
both act.py and turns.py) 46,321; 087 US2 (skills install) 38,203; 087 US3
(skills status) 29,644; 087 US4 (skills teardown, its uninstall step and the
retained manifest) 38,083.

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 rows schema 3, `repo`, `--repo`, per-repository grants | 42 to 50 KB | 281 US2, plus the turn rule, two version-test changes and the grant scan |
| US2 a repository's brief and its files | 46 to 56 KB | 280 US3 and 281 US3, plus the file names, the done-check folders, the `--sizes` commands, the placeholder rule and three 285 modules' file-name replacements, less the skill, which moved to US11 |
| US3 rows and sessions per repository | 32 to 40 KB | 282 US2 |
| US4 the wake's events per repository | 38 to 46 KB | 280 US1, less its sources |
| US5 turns per repository | 48 to 62 KB | 282 US4, which changed the same two modules, plus `act.py`'s copy of the placeholder rule, the deadline-lane and lane-switch assertions for another repository's events (3 to 4 KB; `act_on` itself does not change), and the waiting-event rule, US5-S7's cases and one 282 test's replacement (4 to 6 KB); 282 US1 and US3 are upper bounds, each built its module whole. It may approach the preferred bound, and is not split (Bryan, 2026-12-11) |
| US6 `ergane operator install` | 50 to 65 KB | 087 US2, plus seven refusal causes, the editable check and its real-payload tests, and three docs with the README's real-turn sentence; it may cross the preferred bound, and is not split (Bryan, 2026-12-11) |
| US7 `uninstall` and `status` | 28 to 36 KB | 087 US3 |
| US8 the teardown step and the kept manifest | 35 to 43 KB | 087 US4 |
| US9 the bounds gate | 12 to 18 KB | 137 US1 (17,445), which added `dispatched_spec_violations` and its tests |
| US10 the packaged scripts and `ergane operator run` | 22 to 30 KB | 087 US3 (29,644): a verb, its module and docs; plus one wheel build |
| US11 the brief and the hook without a checkout | 24 to 32 KB | 282 US2 (32,625), plus one 285 assertion's replacement |
| US12 the deploy's `current` link | 14 to 18 KB | 137 US1 (17,445): one function beside an existing rule, and its tests |

US6 is the largest. Its code is about 16 to 20 KB (the checks 7 with the
editable check, the writes 4, `entry_states` and digests 3, the manifest 2),
its tests 25 to 32 KB with the exit-2 stub, the editable cases and the real
`editable_source` runs, its three docs 6.5 to 9 KB with the README's
real-turn sentence and its deadline-lane sentence and their assertions
(about 0.9 KB), its evidence 3 to 4 KB.
Uninstall and status were split out as US7 to keep US6 near the preferred
65,536; with check 4 its upper estimate is at that bound, which only warns,
and a builder who measures more carries on (trap 22). The packaged scripts were split into US10, which depends on
nothing, and US11, which changes the brief and the hook after US4, so that US6
waits only for US1 to US3, US10 and US12, the last two depending on nothing:
the longest chain is six stories, US1, US2,
US3, US6, US7 and US8, where one US10 made it eight. Story size is Bryan's
decision of 2026-12-11: no split. Builders run on: a builder whose diff
passes 65,536 bytes carries on and records the diff size it measured in its
evidence (trap 22), and the factory still refuses any diff above 98,304 bytes
(`diff_refusal_bytes` in `ergane.yaml`). A story stalls only when the factory
refuses it above 98,304 bytes, or when it fails two attempts for its size;
only then is it split, and Bryan is asked before it is dispatched again. This
is Bryan's owner exception to Principle VIII's comfortable-fit rule, under
which a story's work fits comfortably before dispatch and refinement reopens
when it grows substantially (decision 5 of 2026-12-11); spec.md's Assumptions
carries it, as the constitution's Governance section asks.

- **US1**, **US9**, **US10** and **US12** start first. US9 touches only the
  diff check, US10 only the package, its verb and its docs, and US12 only the
  deploy, the layout and the worker page; none depends on anything.
- **US2** starts once US1 is merged: it reads `operator_repos`.
- **US3** starts once US2 is merged: it changes US2's brief.
- **US4** starts once US3 is merged: it changes the brief's Wake section and
  due rule.
- **US5** starts once US4 is merged: it changes `turns.py` after US4.
- **US11** starts once US2, US3, US4 and US10 are merged: it changes the
  brief and the hook after them, and its skill runs US10's verb.
- **US6** starts once US1, US2, US3, US10 and US12 are merged, beside US4,
  US5 and US11: it writes hooks that run US10's `operator run` with US2's
  `--repo` brief and US3's repository-aware hook, checks the executable against
  US12's `InstallLayout.current_ergane`, and writes `operator/README.md` after
  US1 and US2. Its hooks need US11 only to run on a host with no Ergane
  checkout, and no Operator step installs before every story has landed.
- **US7** starts once US6 is merged, and **US8** once US7 is.

285 and 287 are landed, and both are in `depends_on_landed`; this trio was
re-anchored on 287's landed files at `11ac0c34` (Reviewed source, trap 1).
Flip the spec to ready only after it is re-anchored again at the flip's base
(trap 1). No story writes outside its declared writes.

## US1 design

**Schema 3.** `ROWS_SCHEMA_VERSION` becomes 3. `ROWS_SCHEMA` keeps every schema-1
and schema-2 statement byte for byte and appends, inside its one string literal
(trap 36):

```sql
CREATE TABLE IF NOT EXISTS operator_repos (
    slug TEXT PRIMARY KEY,
    checkout TEXT NOT NULL,
    landing_branch TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active', 'closed')),
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL,
    closed_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS operator_repos_active_checkout
    ON operator_repos (checkout) WHERE state = 'active';
CREATE TABLE IF NOT EXISTS repo_scope (
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'grant', 'work', 'session')),
    row_id TEXT NOT NULL,
    repo TEXT NOT NULL,
    PRIMARY KEY (kind, row_id)
);
```

A queued row has no `repo_scope` row: it is its grant's. A claim has none: it is
its event's or its queued row's. `repo_scope.repo` is not a foreign key, so
closing a repository never touches a row. Ids stay primary keys of their own
tables, so they stay host-wide.

**The migration.** In `open_rows`, after `ROWS_SCHEMA` has run in the open
transaction: no version row, insert 3; `[(1,)]` or `[(2,)]`, update to 3;
`[(3,)]`, nothing; anything else, `SchemaMismatch`, naming the version found and
saying 3 is expected and 1 and 2 migrate. A refused command rolls the migration
back with it. 285's `open_rows` already has this shape for `[(1,)]`: US1 widens
that branch to `[(2,)]` and changes the expected version and the message.

**`repo --id SLUG --checkout PATH --landing-branch BRANCH`.** `SLUG` matches
`ID_PATTERN`. `PATH` must be absolute and `BRANCH` must match
`[A-Za-z0-9._/-]{1,100}` (exit 2). `PATH` must also fullmatch
`(/[A-Za-z0-9._-]+)+` with no part `.` or `..`, so it holds no quote, space,
glob or other character a turn's settings could read as syntax, and no
doubled or trailing `/`; and it must be neither `/`, which that pattern
already refuses, nor `HOME` nor a folder above it, `HOME` being
`os.path.normpath` of the environment's `HOME` and compared as text, with
`HOME` unset or empty refusing every `PATH` (exit 2). This text rule is
defence in depth, not the gate. The gate is the origin match: a turn starts
only for an event whose target the wake matched by comparing an epic's
origin with a checkout's `git remote get-url origin` (US4), so a folder that
is not a git checkout with that origin never gets a turn, and US5's
substitution inside the parsed settings keeps any value from changing their
structure. The rule only keeps `/`, `HOME` and the folders above it, which a
turn's `Read(/<checkout>/**)` would open whole, and any character a settings
rule could read as syntax, out of `operator_repos` in the first place. It inserts an active row, or updates an
existing row's checkout and branch and makes it active with `closed_at`
cleared. When the active row already holds that checkout and branch it writes
nothing, appends no away-log line and exits 0. Another active row with the
same checkout is refused (exit 1); the unique index enforces it too. The
away-log summary is `<checkout> lands on <branch>`. `rows.py` reads no file and
runs no command to check the path, and accepts `--id ergane`: install alone
ties `ergane` to the Ergane checkout (US6).

**`close-repo --id SLUG`.** Sets `state` closed and `closed_at`. An unknown or
closed repository is refused (exit 1), and so is `ergane`, with `the home
repository is never closed`. No other row changes.

**Which repository a write is for.** One function, `resolve_repo(conn, args)`.

*Inside a turn* (`ERGANE_TURN_DIR` set), the repository is
`ERGANE_OPERATOR_REPO`, or `ergane` when it is unset, for new and existing rows
alike:
- `ERGANE_OPERATOR_REPO` must be `ergane` or an active row's slug (exit 1).
- `--repo` naming another repository exits 2 and writes nothing, as the path
  flags are refused.
- A verb on an existing row of another repository exits 1: `<kind> <id>
  belongs to <repo>`. So a home turn's `close-work` cannot close plate-solver's
  work row, and a plate-solver turn's cannot close Ergane's.

*Outside a turn*, in this order:
1. `--repo`, which must be `ergane` or an active row's slug (exit 1).
2. Else `ERGANE_OPERATOR_REPO`, under the same rule.
3. Else the repository `repo_scope` records for `--session`, when given and
   recorded.
4. Else unresolved.

A new ask, grant or work row takes the resolved repository; unresolved, it takes
`ergane` when no active row names any other repository, and is otherwise
refused with exit 2: `name the repository with --repo, or pass --session`. A
verb on an existing row (`answer`, `close-grant`, `close-work`, `keep`, a `work`
update) compares the row's repository, from `repo_scope` or `ergane`, with the
resolved one, and refuses a difference with exit 1. Unresolved, it acts on the
row's.

`--repo` is accepted by `ask`, `answer`, `grant`, `close-grant`, `work`,
`close-work`, `queue`, `import-packet` and 285's `keep`, `prompt`, `seen`,
`session-end` and `reconcile`. `repo` and `close-repo` take the slug as `--id`,
and `claim`, `finish` and `expire` key on a queued row or event whose
repository is already fixed, so none of the five takes `--repo`.

**Grants.** `grant --ask A` with nothing resolved takes A's repository; a
resolved one that differs from A's, or from a `--supersedes` grant's, is refused
(exit 1). The same-action rule becomes per repository: `record_grant`'s scan
reads only the active grants of the new grant's repository, unscoped ones
counting as `ergane`'s. So an active Ergane grant never blocks a plate-solver
grant with the same action, and a second Ergane one still needs `--supersedes`.
`import_packet` also calls `record_grant`; its grants are unscoped, so its scan
reads `ergane`'s.

**Queued rows.** Under decision 9 only `ergane`'s grants are queued:
`queue --grant G` is refused with exit 1 when G's repository is not `ergane`,
with `queued actions run only for ergane; <repo>'s turns observe and ask`, and
so is a named repository other than `ergane`. This is decision 9's
consequence. A queued row of another repository could never run: the queue
lane would start an ordinary turn for it, `act.py run-row` would refuse it, the
reap would make it due again, and after two turns, each holding the one
ordinary turn and counting against the hourly limit, it would fail; an
interactive `run-row` refuses it too (US5). A later decision that lets
another repository's turns run queued rows would narrow this refusal to a
`--when` holding `landing_tip_moved`, which only `ergane`'s landing tip
satisfies (US4).

**Scope rows.** Every new ask, grant and work row gets its `repo_scope` row,
`ergane` included, in the command's transaction. `import-packet` writes no
`repo_scope` row and refuses, with exit 2, any `--repo` or
`ERGANE_OPERATOR_REPO` other than `ergane`.

**Sessions.** `prompt`, `seen` and `session-end` with `--repo` upsert
`('session', <session>, <repo>)`. `reconcile` ignores repositories. A write's
`--session` lends its session's repository only through step 3 above, so 285's
Stop reason and session line need no change.

**The away-log.** The log is one file for every repository, so `append_log`
adds ` (<slug>)` after the id when the row's repository is not `ergane`: `rows
ask ps_x (plate-solver): <question>`. Every `ergane` line is 285's exactly.
`repo` and `close-repo` lines already carry the slug as their id. The slug goes
in the line's body, before the 400-character cut; 285's `suffix`, ` (at
<time>)` and ` [session <id>]`, stays last, as `append_log` places it. The four
`SILENT_VERBS` append no line, as 285 left them.

**Turns.** `repo` and `close-repo` join `main`'s turn refusal, with exit 2 and
no write, and the path-flag refusal covers them like every other verb.

**The README.** US1 adds `repo`, `close-repo` and `--repo` to `operator/README.md`'s
`## Rows`, says the rows are schema 3, and adds these sentences word for word:
- `` A row with no repository is Ergane's, and a new row is refused when more than one repository could own it. ``
- `Ask, grant and work ids are host-wide: one id names one row across every repository.`
- `` Once another repository is active, an ask, grant or work row written outside a turn names its repository with `--repo` or `--session`. ``

It keeps 285's sentence that rows schema 2 adds the lifecycle, sessions and
prompts tables, because `test_285_us2`'s README test reads `schema 2` in that
section.

## US2 design

**Choosing the repository.** `main` takes `--repo SLUG` and `--repo-dir DIR`.
`repo_row(slug)` reads one active `operator_repos` row read-only, with the
connection `rows_reader` opens.
- `--repo ergane`, or neither option: `ergane`, with checkout `CHECKOUT` and
  branch `LANDING_BRANCH`, whatever an `ergane` row says. This is spec 285's
  brief exactly, except for the file names below (trap 9).
- `--repo S`: S's active row.
- `--repo-dir D`: the active row whose checkout is D or the nearest folder
  above D; otherwise `ergane`. That covers D inside `CHECKOUT`, an Ergane
  worktree outside it, a closed repository's checkout and `/`, so the skill
  works from any folder, as 285 promises.
- `--repo S` with no active row for S: as a hook, one stderr line,
  `session-brief: <slug> is not an active operator repository; ergane operator
  install adds one`, nothing on stdout, exit 0; with `--text` or `--sizes`,
  the same line and exit 2.

`main` sets three globals beside `CHECKOUT`: `REPO`, `REPO_CHECKOUT` and
`REPO_BRANCH`. It reads `--repo` and `--repo-dir` from `sys.argv`, as it reads
`--part` and `--checkout`; 285's brief has no argparse. Their module defaults
serve `ergane` from whatever `CHECKOUT` holds: `REPO` is `ergane`, and
`REPO_CHECKOUT` and `REPO_BRANCH` read as `CHECKOUT` and `LANDING_BRANCH` until
`main` sets them. 285's tests set `CHECKOUT` in the exec'd namespace and call
`member` and the section functions without `main` (trap 34).

**Membership.** 285's `member(hook)` compares with `REPO_CHECKOUT` instead of
`CHECKOUT`: a `cwd` equal to it, or `hook_event_name` with
`CLAUDE_PROJECT_DIR` naming it.

**Where each read runs.** `run` takes `cwd`, defaulting to `CHECKOUT`. The
brief passes `cwd` only when the repository's checkout is not `CHECKOUT`, the
rule the `cd` prefix follows, so every `ergane` call to `run` is 285's call,
keyword for keyword, and a 285 test's stub of `run` that takes no `cwd` keeps
working: `test_285_us5`'s `completion_stub` takes `(argv, timeout,
env_script=False)` only. `done_checks` counts any exception as a condition not
read, which would otherwise hide the cause. A done read goes `done_checks`,
`done_condition`, `done_read`, `run`, so `done_read` forwards the folder under
the same rule. `DONE_CACHE` keys a condition by its JSON alone, and each `main`
resets it; a run serves one repository, so it never mixes them, but a test that
builds two repositories' sections in one namespace resets it between them.
- In `REPO_CHECKOUT`: the Bounds `git show`, the Floor's tip `gh api` and its
  `git branch`, `git rev-parse` and `git status`, Open PRs' `gh pr list`, and
  285's done checks
  of a `pr` condition (`gh pr view <N>`) and a `spec` condition, read as `git
  show origin/<REPO_BRANCH>:specs/<D>/spec.md`. Otherwise a plate-solver row
  waiting on its PR 12 would be marked done by Ergane's merged PR 12. An `epic`
  condition still reads Temporal in `CHECKOUT`, because workflow ids are
  host-wide. A `spec` condition on a plate-solver row can never come true
  today: plate-solver's specs on `origin/main` never reach `landed` (Measured
  facts). The read fails safe, never marking the row done, so such a row only
  turns stale; plate-solver rows wait on `pr` or `epic` conditions instead.
- In `CHECKOUT`: the Floor's workers, escalations and workflows (with
  `scripts/ergane-env.sh`), Findings, and Specs, which runs `uv
  run --quiet ergane spec list <REPO_CHECKOUT>/specs` for a repository other
  than `ergane` and `... spec list specs` for `ergane`.

**What changes in each section.**
- Title: `# <name> operator brief, ...`, `<name>` being `Ergane` for `ergane` and
  the slug otherwise. 285 prints that name in four places, and each follows
  this rule: the title `main` builds, `hook_header`'s part 2 and part 3
  headers, `print_sizes`' first line and `main`'s `systemMessage`. For
  `ergane` each is 285's text.
- Bounds (decision 2): every repository's own `operator/bounds.yaml`. For
  `ergane`, 285's read, unchanged: `origin/ergane-buildout` in `CHECKOUT`. For
  another repository, `git show origin/<REPO_BRANCH>:operator/bounds.yaml` in
  `REPO_CHECKOUT`, with no working-copy fallback, under 285's origin line with
  its branch, `As landed on origin/<REPO_BRANCH>. Bryan's file; never edit it.
  Propose changes as asks.`; when the read fails, `unavailable:` with its
  reason. A bounds file on a PR branch, or in a working copy other than
  Ergane's, is never shown as the bounds.
- Placeholders, for every repository, `ergane` included, the draft's design
  under decision 2: `filled_bounds(text)` runs on the whole file text,
  comments included, before anything else reads it, the comment filter
  included. Every `$` must begin `${NAME}` with `NAME` one of
  `BOUND_PLACEHOLDERS = ("HOME", "ERGANE_OPS_DIR")`. When the text holds any
  placeholder, `HOME` must be set and not empty, checked before any
  fallback, so neither copy ever builds a path from a missing `HOME`. Then
  `${HOME}` is replaced by `HOME`, and `${ERGANE_OPS_DIR}` by
  `ERGANE_OPS_DIR`, or by `HOME + "/ergane-ops"` when it is unset or empty,
  the default `rows.py` and the brief already use (`OPS`, whose `or` treats
  empty as unset). Otherwise the section is
  `unavailable:` with the first cause, one of `unknown placeholder ${X}`,
  `HOME is not set` and `a $ that begins no placeholder`, and the intro's line
  already tells the session to treat every action as an ask. The order is
  fixed, and both copies follow it: every `$` is read in text order, and the
  first that begins no placeholder or names one outside `BOUND_PLACEHOLDERS`
  is the cause; only when every `$` begins `${HOME}` or `${ERGANE_OPS_DIR}` is
  `HOME` checked, so with `HOME` unset `$5 ${HOME}` is `a $ that begins no
  placeholder` and `${FOO}` is `unknown placeholder ${FOO}`. Both variables
  reach turns: `HOME` from the user manager and `ERGANE_OPS_DIR` from
  `turns.py`. A file with no `$`, such as Ergane's today, shows exactly
  as 285 shows it. For `ergane`, `bounds` also fills the checkout's copy by
  this rule before comparing it with the filled landed text (Bryan,
  2026-12-11), so `This checkout's copy differs; the landed one binds.`
  appears only when the two filled texts differ: a copy that still holds the
  literal paths the landed placeholders fill to does not differ, and a copy
  the rule finds unavailable differs from a landed text it fills. The rule
  never searches the rest of the text for a host path: Bryan's own pull
  request is that review.
- The recommended mechanism, in both copies (trap 10), is the standard
  library's `string.Template`, subclassed as `BoundsTemplate` with `flags = 0`
  and a `pattern` whose `escaped` and `named` groups never match (`(?!)`),
  whose `braced` group is `\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)\}`, and whose
  `invalid` group takes every other `$`. So `$$`, a bare `$HOME`, `${}` and
  `${X-Y}` are each `a $ that begins no placeholder`, and `${NAME}` with a name
  outside `BOUND_PLACEHOLDERS` is `unknown placeholder ${NAME}`.
  `pattern.finditer` yields every `$` in text order, `braced` naming a
  placeholder and `invalid` marking a `$` that begins none, which finds the
  first cause and whether the text holds any placeholder; once the rules pass,
  `substitute(HOME=..., ERGANE_OPS_DIR=...)` fills the two names. It needs
  nothing newer than a subclass's own `pattern` and `flags`, which Python 3
  has long had, so it works under whichever `python3 -I` runs the scripts,
  the system's included, and it saves a hand-written scanner in each copy.
- Floor: for another repository, the worker, escalation and running-workflow
  lines are labelled `(host-wide)`, because they list every repository's; the
  tip line is `- <REPO_BRANCH> tip on GitHub: <sha8>`, with `; main: <sha8>
  (promotion is Bryan's)` only when `REPO_BRANCH` is not `main`.
- Findings: for another repository, its count line is labelled `(host-wide)`,
  because `ergane findings list` reads the one ledger every repository
  shares.
- Every `all:` command: when `REPO_CHECKOUT` is not `CHECKOUT`, it begins `cd
  <folder> && `, `<folder>` being where it runs: `CHECKOUT` for workflows,
  findings and specs, `REPO_CHECKOUT` for pull requests. For `ergane` each is
  285's text exactly.
- Peer drops: built only when `REPO_CHECKOUT` is `CHECKOUT`. It is the Ergane
  operator's channel from the plate-solver seat. `main` keeps its
  `section("Peer drops ...` call and leaves the part out of `parts`, as 285
  leaves out `Unreconciled prompts` inside a turn (trap 34).

**The ephemeral files.** 285's two names become functions of `REPO`, for every
repository, `ergane` included: `brief.<slug>.md` and `brief-rows.<slug>.md`,
with temporaries `.brief.<slug>.md.<n>.tmp` and `.brief-rows.<slug>.md.<n>.tmp`.
`BRIEF_NAME` and `ROWS_NAME` are read in `main`, `print_sizes` and
`fit_brief`'s no-spill fallback, and `write_brief_file` makes the temporary's
name from the file's.
The dot is the separator because a kind name holds none, so `brief.<a>.md` and
`brief-rows.<b>.md` never name one file; `brief-<slug>.md` would collide with
`brief-rows-<x>.md` for a slug beginning `rows-`. The notices and `--sizes`
name the slugged file. Every `--sizes` command the brief prints for a
repository other than `ergane`, in the written-file, failed-write, no-folder,
in-turn and `--text` notices alike, carries `--repo <slug>` before `--sizes`,
so the fallback a session follows prints its own repository's brief. Every
notice prints it through `sizes_command`, so that is the one change. 285's
cleanup pattern, `BRIEF_FILE_PATTERN`, keeps its two alternatives, matched with
`fullmatch`, each with an optional slug:
`(brief|brief-rows)(\.[a-z0-9][a-z0-9_.-]{0,63})?\.md|\.(brief|brief-rows)(\.[a-z0-9][a-z0-9_.-]{0,63})?\.md\.[0-9]+\.tmp`.
It matches exactly the names the brief writes, slugged or 285's, so it also
removes a file 285 left under an unslugged name once it is 24 hours old, and
nothing else. Everything else is 285's: the folders, the modes, the 24-hour rule, and
never writing inside a turn. A session in one repository therefore never reads
another repository's rows file, and the file stays ephemeral, in a temporary
folder, read only by its session.

**The README.** Where 285's `operator/README.md` names `brief.md` and
`brief-rows.md`, US2 names them `brief.<slug>.md` and `brief-rows.<slug>.md`,
`brief.ergane.md` for the home repository, and changes nothing else in that
section.

**Fixtures for another repository's rows.** US3 makes every row with no
`repo_scope` row `ergane`'s, and may not edit US2's module (trap 8). So every
row a US2 test expects in a brief for a repository other than `ergane`, such
as the asks that overflow plate-solver's hook in US2-S9 and the work row of
US2-S6, is written with `rows.py` and `--repo <slug>`, or given its
`repo_scope` row in the same fixture. Never seed such a row by SQL alone, as
`test_285_us4`'s `seed_asks` does: after US3 it would be Ergane's, and the
test would fail. The same holds the other way. US3 drops another
repository's rows from Ergane's brief and adds its other-repositories line
under each brief's title, so:
- the Ergane brief and Bounds section US2-S3 and US2-S4 pin are built from a
  database holding only Ergane's rows, with no `repo_scope` row naming another
  repository and no other repository's open ask;
- in US2-S9 each repository's overflowing rows are written for that
  repository, so each brief overflows from its own rows;
- wherever another repository has an open ask, a US2 test asserts nothing that
  line would shift: it asserts no line's position under either title, no
  size, and no count of rows that fit; a notice's text may be asserted.

**Pinned text.** A brief pinned in a test holds paths under `tmp_path`: the
checkout in `sizes_command`'s `cd`, `WAKE_DB` in the Wake section, and
`PEER_DROPS` in Peer drops, which US2 keeps for `ergane`. The gate runs
pytest under its own `TMPDIR` (`scripts/ci_evidence/parallel_gate.py`), so
the pinned text writes each such folder as a token the test fills with its
own `tmp_path` at run time, and a constant that passes in the builder's
worktree also passes at the gate.

The skill's command changes in US11, which runs it through `ergane operator
run`.

## US3 design

**One clause.** `repo_scope_clause(conn, kind, key_column)` returns the SQL
fragment and parameter that select rows of `REPO`: `COALESCE((SELECT repo FROM
repo_scope WHERE kind = ? AND row_id = <key_column>), 'ergane') = ?`. With no
`repo_scope` table (a schema-1 or schema-2 database), every row is `ergane`'s.
It takes the section's connection to check for the table, as 285's
`lifecycle_join(conn, kind, id_column)` checks for `row_lifecycle`, and 285's
row queries already alias each table `r`, so `<key_column>` is `r.ask_id`,
`r.grant_id` or `r.work_id`. Each row section keeps its one read-only
connection (trap 34).
- `asks_section`, `grants_section` and `work_section` add it to their
  queries, so the count lines count only `REPO`'s rows.
- `queue_section` selects queued rows by their grant's repository, still
  through its one connection.
- `prompts_section` selects sessions by `('session', session_id)`.

**Other repositories.** `other_repos_line()` counts the open asks of `ergane`
and of every active repository, leaving out `REPO`, reading `operator_repos`,
`repo_scope` and `asks` read-only. When any has one, the brief adds one line under its title, among
the lines `fit_brief` measures. 285 puts the lines under the title in two
places, and this one goes beside `attention_lines` in both: `hook_header`, for
the whole brief and the head part, and `main`'s `full_title`, which
`measure_brief`, `--sizes` and the written file use. The line reads:
`` Other repositories' open asks: plate-solver 7. Each repository's brief lists its own; --sizes --repo <slug> prints one. ``
Repositories are in slug order. A closed repository is not counted.
`ergane`'s count includes its unscoped asks, so a plate-solver session sees
every open Ergane ask, the 16 written before this spec included. No line when
none has an open ask.

**The hook.** `operator/session-hook.py` takes `--repo SLUG`. It reads the
repository's active row read-only, as the brief does, `ergane` always meaning
`--checkout`, and acts only when the input's `cwd` is that checkout or the
input names `hook_event_name` with `CLAUDE_PROJECT_DIR` naming it: 285's
`member(hook, checkout)` already takes the checkout, so it is given the
repository's. 285's hook decides membership before it loads `rows.py`, and
learns the database path only from the loaded `rows.py`'s `DEFAULT_DB`; so, as
the brief does, it reads the row from the path it computes itself, `rows.py`'s
`OPS` rule, on a `mode=ro` connection with a literal `SELECT` (trap 35), and a
session outside the repository still loads nothing. A slug with
no active row other than `ergane` records nothing, prints nothing and exits 0.
Every `prompt`, `seen` and `session-end` it runs passes `--repo <slug>`. Its
Stop reason is 285's text, unchanged: the reconcile command it names runs in the
Ergane checkout, and a row the session writes with `--session` takes the
session's repository (US1).

## US4 design

**Wake schema 2.** `SCHEMA_VERSION` becomes 2, and `SCHEMA`'s `events.target`
becomes `TEXT NOT NULL CHECK (target <> '' AND target <> 'other')`. Its columns
and their order do not change. `open_db`:
- no version row: create, insert 2;
- `[(1,)]`: in the open transaction, create `events_v2` with the new
  definition, `INSERT INTO events_v2 SELECT * FROM events`, drop `events`,
  rename `events_v2` to `events`, set the version to 2, commit;
- `[(2,)]`: nothing;
- anything else: `SchemaMismatch`, unchanged.
SQLite records a renamed table's `CREATE` statement with its name quoted, so
tests compare `events` by `PRAGMA table_info`, not by its `sql` text (trap 7).

**Targets.** `wake` reads the active `operator_repos` rows in its transaction,
when the table exists, and passes them to `resolve_targets(sources, base,
current, repos=())`. Each repository's checkout origin is read once with
`sources.remote_url` and normalized. An epic's origin is matched in this order:
1. the operator checkout's origin: `ergane`;
2. the origin of exactly one active repository's checkout: that slug;
3. an origin two active repositories' checkouts share: `unknown`;
4. any other readable origin: `other`;
5. an unreadable one: `unknown`.

An `ergane` row is never read here: the operator checkout is the home
repository's checkout. With no repository rows this is today's function
exactly. `classify` does not change: it already records every target but
`other`, and `landing_tip_moved`'s target stays `ergane`, the only landing tip
the wake reads.

**The `would` label.** `event()` and `WOULD` do not change. Under decision 6
of 2026-12-11, as Bryan answered it on 2026-12-12, US5 starts another active
repository's `deadline`-class event on the deadline lane, as it starts
Ergane's, so `WOULD[class_]`, `start a deadline turn`, is already its label,
whatever its target. Every recorded event's `would` is 280's. The brief's
`wake_lines` prints the recorded label.

**The due rule.** `row_repo(conn, kind, row_id)` in `turns.py` returns a row's
repository: a grant's or a work row's from `repo_scope`, `ergane` when there is
none or no table; a queued row's is its grant's. `due_rows` counts an event for
a queued row only when the event's `target` is the row's repository or
`unknown`. `unknown` stays eligible for every repository because the wake
records an epic as `unknown` whenever an origin read fails, and a one-shot
`epic_completed` missed that way is never repeated; the condition still names
one epic, so a wrong repository cannot match it. With every event `ergane` or
`unknown`, this is today's rule for Ergane's rows. The brief's `pending_due`
applies the same test with its own SQL (it runs as `-c` source and cannot
import `turns.py`). A `landing_tip_moved` event, always `ergane`, makes only
Ergane's rows due. Under decision 9 no queued row of another repository
exists (US1 refuses one), so US4's tests insert one with SQL: the rule is what
keeps a later change to decision 9 from needing a second change here.

**The Wake section.** `wake_lines` lists and counts only events whose target is
`REPO` or `unknown`. So does `wake_daemon`'s total, the count of `deadline` and
`needs_judgment` events behind 285's `+ N more events` line. With every event
`ergane` or `unknown`, Ergane's section is unchanged.
`tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:560` — `wake_database` builds an `events` table with no `target` column and runs `wake_daemon` on it, so both filters apply only when `events` has a `target` column, as 285's `lifecycle_join` joins only when `row_lifecycle` exists. A wake database always has the column, and that module passes unedited (trap 9).

## US5 design

**Which repository a turn is for.** An event is its target's; a queued row is
its grant's, through `row_repo`. An `unknown` event's turn is an `ergane` turn
in every respect: its `{repo}` is `ergane` and its `{repo_checkout}` the Ergane
checkout, its unit runs in `self.checkout` with no `ERGANE_OPERATOR_REPO`, its
prompt has no `Repository:` line, and it is reaped from `self.transcripts`,
so its argv and rendered settings are exactly what an `ergane` turn's are for
that event. Without this, an `unknown` escalation's turn would get `--repo
unknown`: its brief would inject nothing, and `act.py` and `rows.py` would
refuse it, since `unknown` names no active repository. `ergane` and `unknown`
are served from `self.checkout`, as today. Any other slug is served from its
`operator_repos` row.

**Candidates.** In `TurnWake.candidates`, read once per wake:
- an event of `ergane`, or of an active repository, is a candidate, as an
  `ergane` event is today; a queued row is a candidate as today, and under
  decision 9 it is always `ergane`'s (US1);
- an event of a repository whose row is closed is held with `held: repository
  <slug> is not active`, and so is an event whose target is a slug with no
  `operator_repos` row, escalations included. The wake records no such event
  (US4 counts an origin with no active row as `skipped_other`, and no verb
  deletes a row), but an event written by hand can name one, and FR-017
  starts no turn for it;
- an `unknown` target keeps today's rule, so an `unknown` escalation goes to an
  `ergane` turn, built as above.
No repository's bounds are read before a turn starts: under decision 9
another repository's turn acts on nothing its bounds would govern. The lanes,
the one ordinary turn at a time, the hourly limits and the usage ceiling are
spec 282's, unchanged and shared by every repository (decision 8).

**How long an event stays a candidate** (Bryan, 2026-12-12: B, in his answer
to `design_286_repo_namespaces`). Today `candidates` reads only events whose
wake was taken in the last `FRESH_S` seconds, and the wake inserts each event
with `INSERT OR IGNORE` (Reviewed source), so an event keeps the wake that
first recorded it. An escalation or question held for over an hour, behind
the ordinary lane's hold or with its lane off, ages out while it still waits;
Ergane's own questions included. The rule:
- An event of a kind `WAITING` names, `escalation_pending`, `question_new` or
  `question_near_expiry`, is read whatever its wake's age, and stays a
  candidate for as long as its subject is in the latest stored snapshot's
  table for that kind: the check `candidates` already makes, from the last
  `ok` wake that stored a snapshot. Every `deadline`-class kind is such a
  kind.
- Every other kind keeps the `FRESH_S` window as spec 282 left it: the
  `needs_judgment` node and epic events, `node_killed`, `node_failed`,
  `epic_killed`, `epic_paused`, `epic_ended_unreadable` and the other
  `epic_ended_` kinds. The snapshot says nothing about whether such a fact
  still needs judgment, so nothing could end its wait.
- In the query, `w.taken_at>=?` becomes `(w.taken_at>=? OR e.kind IN (...))`,
  the kinds taken from `WAITING`'s keys, with the class filter and the order,
  `ORDER BY w.taken_at, e.rowid`, unchanged. The snapshot check moves ahead of
  the claim read and the turn count, which, like it, only skip an event, so
  the result is the same and an event that no longer waits costs no further
  read.

Nothing lets a still-waiting event start turns forever. It is skipped once its
claim records an outcome, which the reap of a handled turn or of its second
unhandled one writes; while a turn's lease is live; and once it has had
`MAX_TURNS_PER_CLAIM`, 2, turns not noted `never started`. A turn that never
started spends no attempt, as spec 282 left it, but its claim's lease, 12 or
35 minutes, must lapse before another starts, so a failing launcher retries at
most once a lease while the event waits, as it does within the hour today.
And the event leaves the snapshot once its workflow ends. Until then an
`unknown`-target question or a closed repository's escalation is held again
on every wake for the whole wait, where 282 stopped after an hour.
One consequence: turning a lane on starts turns for every escalation or
question of that lane's class still waiting, however old, each at most twice once started (a launcher that fails
retries once a lease while the event waits),
where today it reaches only those recorded in the last hour; the deadline
lane has no limit on how many it starts in one wake (spec 282).

**The lanes** (Bryan, 2026-12-12: decision 6 of 2026-12-11, as he answered
it). `act_on` gives every candidate the pass for its class, whatever its
repository, and its code does not change; only what `candidates` yields does:
- **The deadline pass** starts a deadline turn for every `deadline`-class
  candidate, as spec 282's does, and so now also for an active repository's
  escalation or near-expiry question, exactly as for Ergane's: as soon as a
  wake sees it, with no `ordinary_hold`, so no running ordinary turn, hourly
  limit or usage reading holds it, with the deadline lane's 12-minute lease,
  `RuntimeMaxSec=600` and `Lane: deadline.` line, at most
  `MAX_TURNS_PER_CLAIM` turns for the event, and none while the `deadline`
  lane switch is off. Its turn runs in its repository (below). What that turn
  may do does not change: `act.py` refuses it `press`, `answer` and `run-row`
  (decision 9), and `turn.md`'s first new sentence tells it to ask and defer.
- **The ordinary pass** holds or starts every `needs_judgment` candidate, an
  active repository's included, through `ordinary_hold`, while `judgment` is
  on, as spec 282's does.
- `ordinary_hold` runs only for an ordinary candidate, so a wake with only
  `deadline` on reads no usage, whatever repository its deadline events
  belong to, as 282's
  `test_a_fresh_deadline_claims_then_starts_a_bounded_unit` asserts for
  `ergane`.

**Starting the turn.** `start_turn` renders the settings template with five
placeholders: `{tree}`, `{checkout}` (the Ergane checkout, as today), `{ops}`,
`{repo}` and `{repo_checkout}`. 287's render of `turn.md`, its own loop with
`{tree}`, `{checkout}` and `{ops}` into `<ops>/turns/<turn_id>/turn.md`, and
the `--append-system-prompt-file` element that names that file stay as 287
left them: the two renders share no code (287's plan, US2 design), and
`turn.md` gains no placeholder. For a repository other than `ergane`, an
`unknown` event's turn being an `ergane` turn (above), it also:
- runs the unit with `--working-directory <its checkout>`;
- adds `--setenv ERGANE_OPERATOR_REPO=<slug>` after `ERGANE_TURN_DIR`;
- ends the prompt, inside its 2,000 characters, with `Repository: <slug>
  (<checkout>).`.

An `ergane` turn's argv and prompt are exactly as spec 287 left them: 282's,
with the turn's rendered `turn.md` as `--append-system-prompt-file`.

`start_turn` renders the settings inside the parsed template, not its text:
the landed `start_turn` (282's settings render, which 287 left as it was)
replaces each placeholder in the file's raw text and then runs
`json.loads`, so a checkout from `operator_repos` holding a `"` could close a
string and add an allow rule. It runs `json.loads` on the file first, replaces
each `{name}` inside every string of the parsed object, and writes
`json.dumps` of the result, as today, so no value can change the settings'
structure. For 282's values, which hold no character that JSON escapes, the
rendered file is the same, and `rows.py repo` refuses such a checkout in the
first place (US1).

**Reaping.** `reap` reads a turn's repository from its `claim_id` as
`start_turn` does: a claimed event's `target`, or a claimed queued row's grant's
repository through `row_repo`. `ergane` and `unknown`
copy from `self.transcripts`, as today, with 282's folder rule unchanged. Any
other slug copies from `HOME/.claude/projects/<name>` of its `operator_repos`
row, `<name>` being its checkout with every character outside `[A-Za-z0-9]`
replaced by `-`, as Claude Code names the folder (`/srv/plate.solver` becomes
`-srv-plate-solver`), read whether the row is active or closed, so a repository
closed while its turn ran is still reaped. The `turns` table gains no column.
287's `is-active` check at the top of `reap`, which reads exit 3 or 4 as a
unit no longer running, is unchanged.

**The template.** `operator/turn-settings.json`:
- `Read(/{checkout}/**)` becomes `Read(/{repo_checkout}/**)`;
- the brief hook becomes `python3 -I {tree}/operator/session-brief.py --repo
  {repo} --checkout {checkout}`, so that, for `ergane`, the command still ends
  with the checkout;
- the deny list adds `Bash(python3 -I {tree}/operator/rows.py repo *)` and
  `Bash(python3 -I {tree}/operator/rows.py close-repo *)`.
Nothing else changes. `operator/turn.md` gains these two sentences word for
word:
- `` A turn for another repository, a deadline turn included, runs in its checkout, records its rows there, and observes and asks: act.py does not press, answer or run a queued row for it, so record an ask with the `ask` command for what you would have done and run the `defer` command for your escalation or question with the ask id as its reason. ``
- `` When the brief shows the bounds as unavailable, act on nothing, a deadline turn included: do not press, answer or run a queued row; record an ask with the `ask` command for what you would have done, run the `defer` command for your event with the ask id as its reason, and stop if act.py refuses it. ``

**Where they go.** The two sentences are one new paragraph, in this order,
placed directly after the paragraph that begins `**An ordinary turn**` and
ends `with the ask id as its reason.` (lines 45 to 48 of `operator/turn.md` at
`11ac0c34`), and directly before the line `You never record a grant.`, with
one blank line on each side, wrapped at the file's width like its other
paragraphs. There both follow the deadline and ordinary paragraphs they
override, and 282's seven points keep their order: the new paragraph holds
none of them, and
`tests/test_282_us2_a_turns_tools_are_closed.py:95` — `test_the_prompt_carries_the_seven_points_in_order_within_6000_characters`
finds each by its first occurrence. US5's test compares each sentence with
the file's whitespace collapsed, as that test does.

They follow 287's rule for `turn.md`. A full command appears only in its
list, so the sentences name the `ask` and `defer` commands by verb, as 287's
own prose does: 287's
`tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:117` — `test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator`
counts exactly 12 full commands, and its
`tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:103` — `test_every_script_verb_is_preceded_by_the_whole_deployed_command`
refuses any `act.py` or `rows.py` verb named in another form (`act.py does`
and `act.py refuses` name no verb). Together the sentences add 645
characters as one paragraph with its blank line, so `turn.md` is 4,115
characters, and 5,579 rendered with 287's 128-character tree path, 421 under
287's bound of 6000 (287's plan, "The length bound").

The first matters more since Bryan's answer of 2026-12-12: another
repository's escalation or near-expiry question now starts a deadline turn,
which the file tells to press or answer first. `act.py` refuses it both
(decision 9), so the sentence sends it to the ask and the deferral instead,
which `act.py defer` records for another repository's escalation even when
it offers RETRY (below); without it the turn's refused press leaves the event
unhandled, and a second turn repeats it.

The second applies the draft's unavailable-bounds rule to a turn, whose brief
shows unavailable bounds the way a session's does, and it overrides the file's
"presses or answers first" for that case. For an `ergane` turn, `act.py defer`
refuses an escalation that offers RETRY or KILL, so such an escalation is left
to expire: silence is
a decision Bryan may make. In code, only `run-row` checks the bounds file
(below).

**`act.py`.** `REPO = os.environ.get("ERGANE_OPERATOR_REPO") or "ergane"`.
- `ergane`: every path is 282's, with two additions. `run_row` refuses a
  queued row whose grant's repository is not `ergane`, with exit 1: `queued
  row <id> belongs to <repo>`. And after decoding the landed bounds it reads,
  it applies its own copy of the brief's `filled_bounds` (trap 10) to the
  whole decoded text, comments included, before scanning
  `allowed_unattended`; an unavailable result is `Refused("landed
  bounds unavailable: <cause>")`, exit 1, before any row runs. `press` and
  `answer` read no bounds file, as 282 left them: their rules are coded
  (`act.py`'s docstring), so a file with an unfilled placeholder cannot widen
  them, and the brief and `turn.md` stop a session or turn from acting. Escalations and questions of another repository were
  already refused by `check_target` ("the epic is not Ergane's").
- Another repository: `act.py` reads its row read-only from `--db`, refusing a
  slug with no active row (exit 1). `press`, `answer` and `run-row` exit 1 with
  `turns for <slug> observe and ask` before they read the store or run
  anything. `defer` keeps 282's reason check and skips its `the bounds answer
  this escalation: press it` refusal, since nothing may press it. The one
  refusal it adds beyond act.py's refusal of a slug with no active row (exit 1)
  is of an id whose recorded target it cannot read
  as `<slug>`: an escalation whose `escalation_pending` event names another
  target, an escalation with no such event, and an id the store holds as
  neither an escalation nor a question, each refused with its cause. A
  question is deferred with no target check. `status`, `pending` and `show` read as
  before. Its away-log lines carry ` (<slug>)` after the id, as `rows.py`'s
  do, because the log is shared.
- Every `act.py` read stays in the Ergane checkout: `ergane build status` with
  `scripts/ergane-env.sh`, the store, the worker read. No `act.py` read moves to
  a repository's checkout under decision 9.

The coded press and answer rules mirror Ergane's own bounds (D-095). Another
repository's bounds are prose that `act.py` cannot check, and plate-solver's
standing approval is already narrower than Ergane's coded rule (RETRY only), so
another repository's turns observe and ask until its bounds can be checked in
code (decision 9).

## US6 design

**The verbs.** US10 declares the `operator` noun with `run`. US6 adds
`install` to its `add_parser`; US7 adds `uninstall` and `status`. The three
verbs live in `factory/cli/operator_hooks.py`.

**`ergane operator install <path> --by NAME`.** Every governing value is named
on the command line, read from its declaration, or is the executable install
runs from; none comes from `PATH` or the folder's name. Install needs no Ergane
checkout: Bryan's pick says a wheel-only host works, and the draft takes that
to mean install too. It checks everything before it writes anything, in this
order, and exits 1 naming the first cause:
1. The repository root, by `resolve_repo_root`, which refuses a folder outside
   git and a linked worktree.
2. Its manifest, by `resolve_manifest_path` and `load_factory_config`, which
   give its landing branch. No manifest: `join it with ergane init first`.
3. The slug: the registry's entry for the root
   (`load_registry().for_path(root)`), which must match `rows.py`'s
   `ID_PATTERN`. With no entry, `ergane`. A slug of `ergane`, from the registry
   or by default, needs `git -C <root> cat-file -e origin/<landing
   branch>:operator/rows.py` to exit 0: the repository that carries the
   operator is the home repository. An unregistered root that fails it gets
   `register it with ergane init first`, and a registered one `ergane is the
   slug of the repository that carries the operator`. An `ergane` install is
   also refused when the install manifest already records another root as
   `ergane`: `ergane is already installed at <root>; uninstall it there
   first`. So a second clone of Ergane never moves the `ergane` row, and the
   manifest names one Ergane checkout.
4. The executable: US10's `running_executable()`, which must be an absolute
   path to a regular, executable file named `ergane`; otherwise `run install
   with the ergane executable the hooks should run`. A symlink such as
   `~/.local/bin/ergane` is recorded as the link, so a reinstall behind it
   keeps the hooks working. When this `ergane` is an editable install, it
   must also be the deployed one, reached through US12's link (Bryan's answer
   to question 11):
   - `editable_source()`, in `operator_hooks.py`, reads
     `importlib.metadata.distribution("ergane-cli").read_text("direct_url.json")`,
     looking `distribution` up on the `importlib.metadata` module when it
     runs, so a test can stub it with `monkeypatch.setattr`.
     No file, or one whose `dir_info.editable` is not true, is not editable,
     and it returns `None`. A file that is not a JSON object, or no
     `ergane-cli` distribution, is refused: `cannot tell how this ergane is
     installed: <cause>`. Otherwise it returns the path of the file's
     `file://` URL. Check 4's own tests run it on stubbed payloads; every
     other install test patches it (traps 21 and 33).
   - For an editable source, with `layout = resolve_layout()`,
     `running_executable()` must equal `layout.current_ergane`, compared as
     paths with symlinks kept, and the source, resolved, must equal
     `(layout.current_link / DEPLOYMENT_TREE_DIRNAME).resolve()`. Otherwise:
     `this ergane is an editable install of <source>; run install through
     <layout.current_ergane>, which follows every worker deploy`. No link, a
     link naming another build, the operator checkout's `.venv/bin/ergane`
     and a build's own `deployments/<build-id>/tree/.venv/bin/ergane` all get
     that message.
   - The source never names the link, because uv records the folder it
     synced, `deployments/<build-id>/tree` (Measured facts, trap 29). So the
     path compared with the link is the executable's, and the source is
     compared with what the link resolves to.
   - A host with no worker has no link, so only a non-editable `ergane`
     installs there, such as one `uv tool install` put at a stable path.
5. The packaged scripts: US10's `operator_scripts_root()` must find all three;
   otherwise its message, `this ergane carries no operator scripts at <path>`.
6. `.claude/settings.local.json` must be ignored: `git -C <root> check-ignore -q
   .claude/settings.local.json` exits 0.
7. The settings file, if it exists, must be a regular file, not a symlink,
   holding a JSON object, with no matcher group that runs the brief or the
   hook, meaning a command naming `operator/session-brief.py`,
   `operator/session-hook.py`, `operator run session-brief` or `operator run
   session-hook`, and that is neither current nor changed for an entry the
   manifest records: a group install does not own. 285's six hand-written
   entries are such groups, which is why the plate-solver move removes them
   first.

**The Ergane checkout the hooks name.** For `ergane`, the root. For another
repository, the root the install manifest records for its `ergane` repository,
when it has one and `resolve_repo_root` still accepts it; otherwise none, and
install prints `no Ergane checkout is installed on this host; <slug>'s brief
will show its floor, findings and specs as unavailable`. Nothing is read from
the `ergane` row (Terms). What that checkout still serves is listed under
US11.

Then it writes, in this order:
1. The row, through US10's `run_script("rows", ...)` with `repo --id <slug>
   --checkout <root> --landing-branch <branch> --by <name>`, its output
   captured. A nonzero exit is refused with its last stderr line, and nothing
   else is written. An unchanged row writes nothing (US1).
2. The settings file, atomically, with every key, entry and their order kept,
   its mode kept (a new file is `0600`), and six matcher groups appended, each
   under its event in `hooks`. With `X` the executable and `E` the Ergane
   checkout, each passed through `shlex.quote`, and `C` being ` --checkout E`
   when the hooks name one and empty otherwise:
   - three under `SessionStart`, one for each `<part>` of `head`, `rows` and
     `summaries`: `{"matcher": "startup|resume|clear|compact|fork", "hooks":
     [{"type": "command", "command": "X operator run session-brief<C> --repo
     <slug> --part <part> || exit 1", "timeout": 45, "statusMessage":
     "Building the <slug> operator brief (<part>)"}]}`;
   - one each under `UserPromptSubmit`, `Stop` and `SessionEnd`: `{"hooks":
     [{"type": "command", "command": "X operator run session-hook<C> --repo
     <slug> || exit 1", "timeout": 20}]}`.
   No `cd`, no `git show` and no interpreter: `operator run` supplies the
   packaged copy and the CLI's own interpreter, and passes the hook's stdin
   through. ` || exit 1` is there because Claude Code reads exit 2 as a
   blocking error, which erases a `UserPromptSubmit` prompt and refuses a
   `Stop`, and spec 285 holds the hook to never exiting 2. An `ergane` whose
   tree has no `operator` noun, or that rejects an argument, exits 2 from
   argparse before any script runs; the suffix turns that, and any other
   failure, into a non-blocking 1. A successful run keeps its 0 and its
   output.
3. The manifest, `resolve_state_home() / "ergane" / "operator" /
   "hooks.json"`, atomically: `{"version": 1, "repos": {<root>: {"slug",
   "settings", "created_file", "executable", "ergane_checkout",
   "landing_branch", "entries": [{"event", "part", "digest", "group"}]}}}`,
   each digest the SHA-256 of the group's canonical JSON (`sort_keys`, compact
   separators), `part` null for the three session-hook entries, and
   `ergane_checkout` null when the hooks name none.

**The atomic write.** Both writes, and US7's, go through
`operator_hooks.py`'s own `_atomic_write(path, data)`, in the shape of
`_atomic_write_bytes` but setting the mode itself, since that helper's
temporary takes the umask's mode (Reviewed source). It creates the temporary
beside the file with `os.open(..., os.O_WRONLY | os.O_CREAT | os.O_EXCL,
0o600)`, `os.fchmod`s it to the existing file's mode, or `0o600` for a new
file, writes `data`, and `os.replace`s it over the file, removing the
temporary in a `finally`. So the umask decides no mode US6-S4 or trap 32
asserts.

**`entry_states(record, settings)`** classifies each recorded entry:
- **current**: a group under its event has canonical JSON matching its digest;
- **changed**: not current, and a group under its event that is not current
  for any other recorded entry runs its script, `--repo <slug>` and, for a
  `SessionStart` entry, `--part <part>`;
- **missing**: otherwise.
Matching the part and leaving out groups current for another entry means a
`SessionStart` part deleted by hand is missing, not changed because its two
siblings still match.

**Install again.** With the same values every entry is current and the row
unchanged, so nothing is written. Run through another executable, or once the
manifest records another Ergane checkout, it replaces only current groups,
appends missing ones, and keeps and names changed ones. The row's landing
branch is a copy of the manifest's at install; running install again
re-records it after a manifest changes it. A repository installed before the
Ergane checkout was keeps hooks with no `--checkout` until install runs for it
again.

**When a change reaches a host.** The hooks run the scripts packaged with the
recorded executable, and install and uninstall run that CLI's `rows.py`, whose
first write migrates the live `operator.db` (US1). Under Bryan's answer to
question 11, install records an editable `ergane` only as
`deployments/current/tree/.venv/bin/ergane` (check 4). That path names US12's
link, so each `ergane worker deploy` changes what every hook runs, and the
reaper never removes the build it names. A non-editable `ergane` changes when
it is reinstalled. Check 4 refuses the two editable alternatives: the operator
checkout's `ergane`, which would run its working tree, landed or not, and a
build's own `deployments/<build-id>/tree/.venv/bin/ergane`, which stops
working when a later deploy's sweep removes that build. Uninstall has no such
check; the Operator runs it through the same link.

**No session open.** Claude Code writes permission rules into the same
`.claude/settings.local.json`, and an atomic replace would lose one written
between install's read and its rename. Install is documented as run with no
Claude Code session open in that repository.

**Codex.** Nothing under `.codex` is read or written (decision 5).

**The docs.**
- `docs/cli/operator.md`, which US10 creates: install, the six entries, the
  refusals, the manifest, the no-session rule, when a change reaches a host,
  and that running install, through
  `deployments/current/tree/.venv/bin/ergane` on a host with a worker, is an
  Operator step.
- `operator/README.md`: a `## Repositories` section after `## Hooking it up`
  and the `## Session hooks` section 285 put directly after it, so the two
  hook sections stay together, with these sentences word for word:
  - `Each repository Ergane builds can have the same operator: its rows in the one operator.db, its own bounds, its own brief and session hooks, and the wake's events and bounded turns.`
  - `` `ergane operator install` records a repository and writes hooks that run the installed CLI's packaged scripts into the repository's untracked `.claude/settings.local.json`; `docs/cli/operator.md` says how they are removed. ``
  - `` Each repository's bounds are its own `operator/bounds.yaml`, as landed on its landing branch: Bryan owns each one, a path in it is `${HOME}` or `${ERGANE_OPS_DIR}`, both of which reach turns, and the factory refuses any node diff that changes it. ``
  - `` The hooks run the session scripts packaged with the ergane executable install recorded, which `ergane operator status` names: install accepts an editable ergane only as `deployments/current/tree/.venv/bin/ergane`, the deployed worker's, so a change reaches the hooks with each `ergane worker deploy`, or, for a non-editable ergane, when it is reinstalled. ``
  - `Running the install, and moving a repository's operator from a seat to rows, are Operator steps on Bryan's word.`
- `operator/README.md`, in `## Turns`, directly after the sentence that ends
  `the real-turn release check of the template's denials and brief hook.`
  (`operator/README.md`, lines 89 and 90 at `11ac0c34`), one sentence word for
  word (Bryan, 2026-12-11):
  `That check proves that a turn's allowed commands get through, not only that its denied ones are blocked.`
- `operator/README.md`, in `## Turns`, directly after the sentence
  `Deadline turns have a 10-minute hard limit and bypass usage and concurrency caps.`
  (`operator/README.md`, lines 96 and 97 at `11ac0c34`), one sentence word for
  word (Bryan, 2026-12-12, decision 6 of 2026-12-11 as he answered it, with
  decision 9), so that the lane list's `deadline` line, which says a deadline
  turn presses or answers, is not the whole story:
  `An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, but that turn presses, answers and runs nothing: it records an ask and defers its event.`
  No other line of `## Turns` changes, so the phrases
  `test_readme_names_the_files_and_reserves_lane_installation_for_the_operator`
  asserts there hold.
- `operator/STATELESS-DESIGN.md`: one note under its title, word for word:
  `` Spec 286 extends this design to every repository Ergane builds; where this page scopes it to Ergane, or says other repositories' events are skipped, it describes the design before 286. ``

## US7 design

**`remove_entries(record, settings_path)`** is the one removal both uninstall and
teardown (US8) run. It classifies the record's entries with `entry_states`,
removes every current group, keeps and names every changed one, drops every
missing one, removes an event list or `hooks` object it emptied, writes the
file with US6's `_atomic_write`, its mode kept, removes the file when `created_file` is
true and what is left is `{}`, and returns the changed entries it kept.

**`ergane operator uninstall <path> --by NAME`.** For a repository the manifest
names:
1. For a repository other than `ergane`, it runs `rows.py close-repo --id
   <slug> --by <name>` through US10's `run_script`, the packaged copy of the
   CLI running uninstall, its output captured. An already closed or unknown repository is reported and is not a
   failure. Any other nonzero exit stops the verb before it writes. `ergane` is
   not closed: the home repository is always served.
2. It runs `remove_entries`.
3. It rewrites the manifest with only the changed entries, removing the
   repository when none is left.
Closing comes first: a closed repository's brief and hook do nothing (US2,
US3), so a failure after it leaves no hook acting. A repository the manifest
does not name gets `nothing to remove for <path>` and exit 0. It is run with no
Claude Code session open in that repository, as install is.

**`ergane operator status`.** One line for each manifest repository: `<slug>
<path> entries: <n> current, <n> changed, <n> missing; row: active|closed|absent;
executable: <path> present|missing`, the executable being the one the manifest
records, missing when it is no longer a file, as after a redeploy removes a
deployment tree, the row read read-only from `operator.db` at the path `rows.py` uses
(`$ERGANE_OPS_DIR/operator/operator.db`, else `~/ergane-ops/operator/operator.db`).
It writes nothing. With no manifest: `no repository has operator hooks; ergane
operator install adds them`.

**The docs.** `docs/cli/operator.md` gains uninstall and status, with this
sentence word for word: `` `ergane operator uninstall` closes the repository, then removes exactly the entries install wrote and nobody has edited since; an edited entry is kept and named. ``

## US8 design

`factory/cli/uninstall.py` adds `OPERATOR_HOOK_TEARDOWN = "operator hook
teardown"` and a `Step` for it directly before the `SKILL_TEARDOWN` step, so
the table holds eight.
- **Survey**: `survey_operator_hooks_teardown()` reads the manifest and
  classifies each entry with `entry_states`, changing nothing: the groups it
  would remove and the changed ones it would keep.
- **Perform**: `operator_hooks_teardown()` runs `remove_entries` for every
  manifest repository, rewrites the manifest with what it kept, and names
  `operator.db` as kept. It runs no `rows.py`: closing a repository is a row
  change on Bryan's word, and teardown may be removing the CLI that carries
  it.
- A manifest that cannot be read or parsed refuses the step, so no later step
  acts. So does a recorded settings file that is now a symlink or holds
  anything but a JSON object: the survey names the file, and teardown never
  writes through a link it did not make.
- With no manifest the step has nothing to do and says `nothing to do: no
  operator hook manifest at <path>`, so
  `test_a_step_with_nothing_to_do_says_so_by_name` reads `5/8 operator hook
  teardown: nothing to do:`.
- **The kept manifest.** When kept entries remain, the step carries the
  manifest's path to `clear state` as `retained_operator_manifest`, beside
  `retained_skill_manifest`: `TeardownRequest` and `StepSurvey` gain the field,
  `factory/cli/uninstall.py:1138` — `run_teardown` copies it from the step's
  survey into the request, as it copies `retained_skill_manifest`, so
  `clear state` receives it,
  `_survey_state` and `_perform_state` keep it under `--purge` and name it as
  kept with `_WHY_OPERATOR_OWNERSHIP` (`modified operator hook entries remain;
  this is the retained ownership evidence`), and `_state_removal_subjects`
  prunes around both. Without it, `--purge` would delete the only record of the
  kept entries, and install would then refuse those entries as unowned.
- `docs/cli/uninstall.md` lists eight steps and the kept manifest.

## US9 design

`factory/verify/diffcheck.py` gains, beside `dispatched_spec_violations` and
`frozen_contract_violations`:
- `OPERATOR_BOUNDS_PATH = "operator/bounds.yaml"`;
- `OPERATOR_BOUNDS_RULE = "operator bounds: a node never changes
  operator/bounds.yaml; its owner changes it in their own pull request. If your
  story needs a bound changed, ask under ## OPERATOR QUESTION"`;
- `operator_bounds_violations(paths)`, which returns one
  `HygieneViolation(path=path, rule=OPERATOR_BOUNDS_RULE)` for each path in
  `dict.fromkeys(paths)` equal to `OPERATOR_BOUNDS_PATH`.

**Its own read.** `_changed_paths` reads the committed half with `git diff
<base> --name-only`, and rename detection is on by default, so a committed
`git mv operator/bounds.yaml <elsewhere>` lists only the new path. The rule
therefore reads the committed half again for its one path, with rename
detection off: `_git(worktree, "diff", "--no-renames", "--name-only", "-z",
base_ref or "HEAD", "--", OPERATOR_BOUNDS_PATH)`. `check_output` gains, in its
diff-scope block after the frozen-contract line:
- that read, whose non-empty entries, `extra`, join `changed` for this rule
  only;
- `violations.extend(operator_bounds_violations(changed + extra))`;
- when the read returns `None`, `raise WorktreeMissingError`, as
  `hygiene_violations` and `judge_input` do when git cannot answer them. A git
  failure is an infrastructure failure: the activity maps it to
  `WORKTREE_MISSING` and the workflow retries it, where a violation would
  charge it to the agent's attempt budget and hand the agent a rule it cannot
  act on.
The read runs only when `judge_input` does, a diff scope with a diff to weigh:
with no diff there is nothing for the rule to refuse, and an empty diff
already fails on `has_diff`, so a missing base or an unborn `HEAD`, which
`_changed_paths` tolerates on purpose, raises nothing new there.
`_changed_paths` and every other rule's input are unchanged. The uncommitted
half needs no second read: `_status_paths` keeps both ends of a rename.

That is the whole gate. A violation already fails the attempt before the judge
through `decide_passed`, is recorded on the `OutputCheck`, and reaches the
retry prompt, as the dispatched-spec refusal does. No manifest key, persona
field or caller changes, and no target opts in or out: every attempt's diff
goes through `check_output`, so the rule holds in every repository Ergane
builds, Ergane included. A read-scope node has no diff to land, so it gets no
bounds violation, as it gets no other hygiene violation.
- Only the root path is refused. `operator/repos/<x>/bounds.yaml`,
  `docs/operator/bounds.yaml` and `operator/bounds.yaml.example` are not.
- An edit, an addition, a deletion and a rename onto or away from the path,
  committed or not, are refused.
- `dispatched_spec_violations` has the same rename blind spot today: a
  committed rename of a dispatched spec's `plan.md` lists only its new path.
  It is outside this spec; it is a finding for the Operator to report.
- It binds from the worker deploy that carries it (trap 25).

## US10 design

**The package.** `pyproject.toml`:
- `[tool.hatch.build.targets.wheel.force-include]` gains `"operator/rows.py" =
  "factory/operator-scripts/rows.py"`, and the same for `session-brief.py` and
  `session-hook.py`. The folder's name holds a hyphen so that nothing can
  import it as a package: it is data, as `factory/skills/` is.
- `[tool.hatch.build.targets.sdist]`'s `include` gains `"/operator/rows.py"`,
  `"/operator/session-brief.py"` and `"/operator/session-hook.py"`, because the
  sdist carries every file the wheel force-includes.
- Nothing maps `operator/bounds.yaml` or any other `operator/` file. A
  packaged copy of one repository's bounds is no repository's bounds, and the
  wake, the turns and `act.py` run from the deployed worker's tree.

**`factory/cli/operator_run.py`.**
- `SCRIPTS = ("rows", "session-brief", "session-hook")`.
- `operator_scripts_root()`: `Path(factory.__file__).parent /
  "operator-scripts"` when it is a folder, as in a wheel; else
  `Path(factory.__file__).parent.parent / "operator"` when that is a folder, as
  in an editable install, whose package sits in its source tree, the fallback
  `_packaged_payload` uses for skills; else it raises with `this ergane carries
  no operator scripts at <path>`, naming both paths.
- `running_executable()`: `Path(sys.argv[0]).absolute()`, symlinks kept.
  Tests patch it (trap 21).
- `run_script(name, args, *, runner=subprocess.run, capture=False)`: reads
  `<root>/<name>.py` and runs `[sys.executable, "-I", "-c", source, *args]`
  with the CLI's environment plus `ERGANE_OPERATOR_EXE=<running_executable()>`,
  stdin inherited, and output captured only when `capture` is true. For
  `session-hook` with no `--rows-file` among `args`, it appends `--rows-file
  <root>/rows.py`, so the hook loads the packaged `rows.py` instead of a `git
  show`. Running the source with `-c`, not the file by path, keeps 285's rule
  that no script has `__file__` or its folder on `sys.path` (trap 10). It
  returns the completed process; install (US6) and uninstall (US7) capture.
- The verb, `ergane operator run <script> [args...]`: the arguments are
  `argparse.REMAINDER`, stdin, stdout and stderr are inherited, and it exits
  with the script's status. A name outside `SCRIPTS` exits 1, checked by the
  verb rather than by argparse `choices`, which would exit 2; a package with
  no scripts exits 1 with the root's message.

**The noun.** `factory/cli/nouns/operator.py` declares `NOUN =
Noun(name="operator", summary="run the packaged operator scripts, or wire a
repository to them", order=46, add_parser=add_parser)`, its `add_parser`
registering its verbs in its own module as `factory/cli/nouns/skills.py`
does, with one verb, `run`. US6 and US7 add theirs.

**The docs.** US10 creates `docs/cli/operator.md` with `run` and this sentence
word for word: `` `ergane operator run` runs the brief, the session hook or
`rows.py` packaged with this ergane, so a host needs no Ergane checkout to run
a repository's hooks. `` `docs/cli/README.md` gains the noun's line in its
list.

## US11 design

**With no Ergane checkout.** `checkout_from` is unchanged: `--checkout`, else
the checkout above `__file__`, else none. Run as `-c` source there is no
`__file__`, so a packaged run has an Ergane checkout only when its command
names one. 285's `CHECKOUT` holds `Path(".")` until `main` sets it, and `run`,
`bounds`'s local copy, `open_brief_dir` (which refuses a brief folder under
it) and `sizes_command` read it; with no checkout that default never stands
for one, and each of those readers is either not reached or skips it.
- The brief with none serves only a repository other than `ergane` that
  `--repo` names or `--repo-dir` finds. Its Floor keeps the tip, branch, checkout and
  Wake lines, read in `REPO_CHECKOUT` and `operator.db`; its worker, escalation
  and workflow lines, Findings and Specs read `unavailable: no Ergane
  checkout`; an `epic` done condition is not read, which `done_checks` already
  counts as not read; Peer drops is not built; and `run` is never called with
  `env_script=True` or with `uv`. With `--repo ergane`, with `--repo-dir`
  falling back to `ergane`, or with neither option, it exits 2 with 285's
  message, so `tests/test_operator_bounds.py`'s refusal test holds.
- The hook with none acts for a repository other than `ergane` with an active
  row, loading `rows.py` from `--rows-file`. For `ergane`, or with no `--repo`,
  it behaves as 285 left it without `--checkout`: 285's argparse declares
  `--checkout` with `required=True` and `main` returns 0 on any argparse exit,
  so the hook prints argparse's usage error naming `--checkout` on stderr and
  exits 0. US11 makes the option optional and keeps that refusal for those
  cases. A test of it asserts exit 0 and that nothing is recorded, never
  argparse's wording (constitution Principle II, D-098).

**What still needs an Ergane checkout**, and keeps it: the brief's floor,
findings and specs reads, which evaluate its `scripts/ergane-env.sh` and run
`uv run ergane` there; the `ergane` repository, whose checkout it is; the wake
and the turns, which run from the deployed worker's tree and use
`ERGANE_OPERATOR_CHECKOUT` (`CHECKOUT`, `operator/turns.py:24`) for the turn's
working folder, its `{checkout}` and its transcripts; and every `act.py` read
(US5). None of these moves into the package.

**The printed commands.** With `ERGANE_OPERATOR_EXE` set, so under `ergane
operator run`:
- every `--sizes` command the brief's notices print, 285's fallback with US2's
  `--repo`, is `<exe> operator run session-brief`, then ` --checkout
  <checkout>` when the brief has one, US2's ` --repo <slug>` for another
  repository, and ` --sizes < /dev/null`, ending as 285's `sizes_command`
  does, which is the one function to change;
- the hook's Stop reason names its `rows.py` command as `<exe> operator run
  rows` followed by the arguments 285's text gives the script, with no
  `--checkout`, which `rows.py reconcile` does not take, the rest of the reason
  unchanged. In `stop_reason` that replaces the whole `cd <checkout> && s="$(git
  show origin/ergane-buildout:operator/rows.py)" && python3 -I -c "$s"` prefix,
  which exists only to run the landed copy, before `reconcile --session <id>
  --through <number> --by "<your name>"`.
`<exe>` passes through `shlex.quote`. With it unset and a checkout, each
command is 285's text, with US2's `--repo`, exactly, so 285's modules and
US2's pass unedited. With it unset and no checkout (`checkout_from` returned
none), each names the installed command, `ergane`, where `<exe>` stands above,
with no `cd <checkout>`, so the brief's is
`ergane operator run session-brief --repo <slug> --sizes < /dev/null` and
the Stop reason's begins `ergane operator run rows reconcile` (Bryan,
2026-12-11).

The signal is named. In the brief it is a module global, `HAS_CHECKOUT =
True`, meaning the run has a checkout; `main` sets it to whether
`checkout_from` returned one, beside `CHECKOUT`, and `sizes_command` reads it,
as the no-checkout branches above do. The default matters: 285's tests set
`CHECKOUT` and call `fit_brief`, whose notices call `sizes_command`, without
`main` (trap 34), and with it they get 285's text. The hook has no
`checkout_from`: it has no checkout when it is given no `--checkout`, and
`stop_reason` reads its `checkout` argument, `None` then.

**The skill.** `operator/skills/ergane-brief/SKILL.md`'s command becomes
`ergane operator run session-brief
${ERGANE_OPERATOR_CHECKOUT:+--checkout "$ERGANE_OPERATOR_CHECKOUT"} --repo-dir
"$PWD" --sizes < /dev/null`, followed by one sentence, word for word: `` Where
`ergane` is not on `PATH`, run the executable this repository's hooks run;
`ergane operator status` names it. ``

285's sentence telling the agent to replace `/path/to/ergane` names nothing
in the new command, so it is replaced by this one, word for word: `` When
`ERGANE_OPERATOR_CHECKOUT` is unset and this host has an Ergane checkout, add
`--checkout <that checkout>` before `--repo-dir`: in the Ergane checkout it is
the folder you are in, and in another repository it is the folder the
`--checkout` in its `SessionStart` hook command names, in
`.claude/settings.local.json`. Without it, the Ergane brief refuses with a
message naming `--checkout`, and another repository's brief shows its floor,
findings and specs as unavailable. `` The skill does not default the checkout
itself: `--repo-dir` falls back to `ergane` from any folder outside an
operator repository's checkout, `/` included, so the brief cannot tell an
Ergane checkout from any other folder, and a guessed one would read the floor
through the wrong tree. Where 285's skill worked, in the Ergane checkout with
the variable unset, the refusal is not silent: it names `--checkout`, and the
sentence says which folder to pass.

285's intro line, `Run the landed brief from the operator checkout:`, and its
sentence on the `s=… &&` guard describe the `git show` command, so each is
reworded to describe the new one (Bryan, 2026-12-11), neither kept nor
dropped. The intro line becomes, word for word: `` Run the brief packaged
with the installed `ergane`, from the folder you are in: `` The guard sentence
becomes, word for word: `` `ergane operator run` runs the brief packaged with
that `ergane`, with no `git show` of its source, and fails the command when
that `ergane` carries no brief, naming the folders it looked in; an `ergane`
too old to have `operator run` fails it with argparse's `invalid choice`. ``
Only an `ergane` that carries US10 names the folders: an older one has no
`operator` noun. Everything else in the skill stays as 285 left it. US11-S3's
test asserts the sentence as the skill's own text; no test runs an `ergane`
without `operator run` or matches argparse's wording (constitution Principle
II, D-098).

## US12 design

**Why a story.** Bryan answered question 11 "A". Every `ergane` on this host
is editable, a deployment's own path ends when a later deploy's sweep removes
its build, and nothing on disk names the build the last deploy made current
(Measured facts). US12 makes that path and keeps the reaper off its build.
US6's check 4 records it.

**The link, in `factory/supervision/units.py`.**
- `CURRENT_LINK_NAME = "current"`, beside `DEPLOYMENT_TREE_DIRNAME`.
- `InstallLayout.current_link` and `InstallLayout.current_ergane` are
  properties, like `deployments_dir`, so check 4 compares them without a call.
- `InstallLayout.current_link`: `self.deployments_dir / CURRENT_LINK_NAME`.
- `InstallLayout.current_ergane`:
  `self.current_link / DEPLOYMENT_TREE_DIRNAME / ".venv/bin/ergane"`. It names
  the link and is never resolved: a hook that runs it runs whichever build the
  link names when the hook starts, through that build's own console script,
  whose first line names that build's interpreter (Measured facts).
- `deployed_instances` names an instance only for an entry that is a folder
  and not a symlink. `Path.is_dir()` follows a link, so without this, host
  teardown would run
  `systemctl --user disable --now ergane-worker@current.service` and report
  it stopped and disabled (trap 31). A temporary link left by a crash is
  skipped the same way.

**Pointing it, in `factory/supervision/deploy.py`.**
- `_point_current(layout, build_id)` calls
  `_atomic_replace_symlink(layout.current_link, build_id)` from
  `factory/cli/skills.py`, which names its temporary link
  `.current.ergane-install-<pid>.tmp`, renames it over `current`, and removes
  it in a `finally`. The target is `build_id`, relative, which keeps the link
  valid however the state home is reached. A rename over a link is atomic on
  one filesystem, so a hook starting mid-deploy runs the old build or the new
  one.
- It catches `OSError` around that call and raises `OperatorError`:
  `<build_id> is current, but <link> could not be pointed at it (<error>);
  move <link> aside if it is not a link, then re-run ergane worker deploy
  <build_id>`. A real folder at `current`, which a rename cannot replace with
  a link, fails this way on every run until it is moved. The build stays
  current, and the link keeps naming the previous build, which the reaper
  spares, so nothing the hooks run is removed.
- `_deploy` calls it once the build is current: after `_set_current`, or at
  once when the build is already current, and before `_sweep`. Pointing it
  before `set-current` would run hooks on a build Temporal has not accepted,
  and pointing it after the sweep would spare the replaced build for one more
  sweep. A build that never registers, or that Temporal refuses to make
  current, leaves the link as it was.
- An already-current build is pointed too, so re-running a deploy converges
  the link. That is how this host gets its first link. A deploy runs the code
  of the `ergane` that runs it, and the Operator deploys with the current
  worker's CLI (Measured facts), so the deploy that makes a build B carrying
  US12 current runs code from before US12 and makes no link. Once B is
  current, B's own
  `deployments/<B>/tree/.venv/bin/ergane worker deploy <B's full sha>` only
  points the link, B being already current (US12-S1, trap 30). From then on,
  every deploy runs through `deployments/current/tree/.venv/bin/ergane`, not
  the current worker's CLI: after a manual rollback to a build from before
  US12, that CLI would run code that neither points the link nor spares its
  build, and its deploy's sweep would reap the linked build.

**Sparing it.**
- `linked_build(layout)`: `Path(os.readlink(layout.current_link)).name` when
  the link is a symlink, else `None`.
- `reapable(snapshot, *, open_work, units, linked=None)` also leaves out
  `state.build_id == linked`, beside its `snapshot.current` control. It stays
  pure, and with `linked` `None` it returns today's result.
- `_sweep` passes `linked=linked_build(layout)`. `_reap`, `_remove_checkout`
  and `sweep` are unchanged: they remove `deployment_tree(build_id)` and its
  wrapper folder by `rmdir`, and never list `deployments/`, so the link itself
  is never removed.

**Divergence.** After a manual `set-current-version` rollback to build R,
Temporal's current version is R and the link still names D, the last deployed
build. The sweep spares both, the hooks keep running D, and the next
`ergane worker deploy`, when the deploy runs code carrying US12, re-points the
link. The wake and the turns follow
Temporal's current version through `operator/wake-current.sh`, so they run R
meanwhile; US12 leaves that launcher alone. The probe's sweep is the only one
that can see the link and Temporal's current version disagree, since a
deploy whose code carries US12 runs its sweep just after it points the link,
and the probe runs
`~/code/ergane`'s code. So the linked build is spared after a manual rollback
only while that checkout is at or after US12, for as long as any hooks run
through the link (trap 30). A link whose build was removed by hand
dangles: every hook exits 1 (trap 28) and `ergane operator status` shows the
executable missing, until the next deploy.

**The docs.** `docs/cli/worker.md`, under `ergane worker deploy`, gains this
sentence word for word: `` Once the version is current, the deploy points `deployments/current` at it, a link the reaper never removes, and the build it names is never reaped, so `deployments/current/tree/.venv/bin/ergane` runs the last build a deploy made current. ``

## The plate-solver move

Bryan's own goal for this spec. Every step is an Operator step on his word, and
none is a story. No story reads, writes or acts on `~/code/plate-solver`, its
floor or `~/ergane-ops/plate-solver`.

On 2026-12-12 Bryan held plate-solver's move onto rows until the follow-up
spec 289 lands (his answer to `design_286_repo_namespaces`, under "Bryan's
answers"). So steps 1 to 3, the gate and Ergane's half, follow this spec's
landing, and steps 4 to 8, plate-solver's half, follow 289's. Until then
plate-solver keeps its packet seat, its packet and the installed
`ergane-operator-handoff` skill, and is not installed: no operator repository
but `ergane` exists, so no hook, brief, wake event or turn of this spec
serves plate-solver, and its seat runs as it does today. This spec still
ships everything that installs a second repository; only plate-solver's use
of it waits.

1. **The gate.** Once US9 has landed, the worker is redeployed at or after its
   merge, so that from then on no factory node diff can change either
   repository's `operator/bounds.yaml`. The gate covers the data file only: a
   node building Ergane can still change the code that reads it, such as
   `BOUNDS`, `BOUND_PLACEHOLDERS`, `act.py`'s parse and `turn.md`, which the
   judge and the merge queue review as they review any change.
2. **Ergane's bounds.** This step waits until US2 and US5 have landed, the
   Ergane checkout has fetched them, and the worker has been redeployed at or
   after both merges: until then a session's brief, a turn's brief or `act.py
   run-row` that predates them reads the placeholders unfilled, and the brief
   shows `${…}` as the bounds. Then Bryan converts Ergane's
   `operator/bounds.yaml` to placeholders in his own pull request: `~/ergane-ops` becomes
   `${ERGANE_OPS_DIR}` and `~/.cache` becomes `${HOME}/.cache`. No `ERGANE_*`
   variable is set in this host's operator sessions (Measured facts), so
   `${ERGANE_OPS_DIR}` fills with `HOME/ergane-ops`, the scripts' own default,
   which is this host's ops folder; turns set it themselves. No environment
   change is needed.
3. **Ergane first.** Once every story of this spec has landed, and a deploy
   of a build that carries every story of this spec has pointed
   `deployments/current` at it (US12's release step, trap 30), the Operator
   takes a fresh `operator.db` backup, as US1's release step does. With no Claude Code session open in
   the Ergane checkout, it removes the six hand-written entries 285's Operator
   step put in `/home/tharpeboxadmin/code/ergane/.claude/settings.local.json`,
   and runs
   `<ergane> operator install /home/tharpeboxadmin/code/ergane --by <name>`,
   `<ergane>` being
   `/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane`
   (Bryan's answer to question 11), so `ergane` exists as a row and in the
   install manifest before any other repository does.

Steps 4 to 8 wait until spec 289 has landed (Bryan, 2026-12-12), and run in
this order on his word.

4. **plate-solver's bounds.** Bryan writes plate-solver's first
   `operator/bounds.yaml`, in the form spec 289's checks read, and lands it
   through his own pull request in plate-solver's repository, on `main`
   (decision 2). Its paths are placeholders, so nothing about this host enters
   that public repository. The Operator may draft it as an ask from the
   packet's standing approvals, whose away-mode approval presses RETRY only.
   Until it lands, plate-solver's brief shows its bounds as unavailable, so
   every action is an ask.
5. **plate-solver.** With no session open in plate-solver, the Operator runs
   the same command as step 3, through the same executable, for
   `/home/tharpeboxadmin/code/plate-solver`. Its hooks name the Ergane checkout
   the install manifest records.
6. **Its rows.** plate-solver's operator moves off its packet seat onto rows:
   the plate-solver seat records its packet's open asks, active
   grants and open work as rows with `--repo plate-solver` and 285's `--at`,
   giving a work row a `pr` or `epic` done condition, never `spec`,
   curated by hand as the Ergane rows were on 2026-12-09, never with
   `import-packet`. Ids are host-wide, so an id already used in `operator.db`
   is recorded with a `ps_` prefix. The three `ps_074_us5_*` rows stay Ergane's:
   they are the Ergane operator's own work about the seat. The packet,
   `~/ergane-ops/plate-solver/operator-packet.json`, is frozen: the move reads
   it and never writes it, and no further successor prompt is written.
7. **Turns.** Once the host's lanes are on, plate-solver's turns run in its
   checkout (US5): its escalations and near-expiry questions start deadline
   turns as Ergane's do, and none while the `deadline` lane switch is off,
   and an escalation or question stays a candidate while it waits. What its
   turns may do, and the turn limits it gets inside the shared usage
   ceiling, are spec 289's; under this spec alone they would observe and ask
   (decision 9) and share the host's limits (decision 8).
8. **The handoff skill.** In the same session, immediately after step 6, so
   that the skill cannot write the frozen packet in between, the Operator
   retires the installed `ergane-operator-handoff` skill, under
   `~/.agents/skills` and linked from `~/.claude/skills`, which is kept only
   for plate-solver's seat. This step replaces spec 285's pending release step
   (285's US7, `Retire or rewrite the installed ergane-operator-handoff
   skill`): the skill is retired, not rewritten. Until this step, that 285
   step stays pending and the skill stays installed.

Steps 6 and 8 retire plate-solver's seat (Bryan, 2026-12-11): a session runs
them with Bryan's go once spec 289 has landed (Bryan, 2026-12-12), not when
this spec lands, and nothing touches plate-solver's floor during either
build.

## Writes

- **US1**: `operator/rows.py`; `operator/README.md`; `tests/test_286_us1_every_row_belongs_to_one_repository.py`; `tests/test_281_us1_asks_grants_and_work_are_rows.py`; `tests/test_285_us1_rows_keep_their_time_session_and_review.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us1-evidence.md`
- **US2**: `operator/session-brief.py`; `operator/README.md`; `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py`; `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py`; `tests/test_285_us6_unreconciled_sessions_are_listed.py`; `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us2-evidence.md`
- **US3**: `operator/session-brief.py`; `operator/session-hook.py`; `tests/test_286_us3_each_repository_sees_its_own_rows.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us3-evidence.md`
- **US4**: `operator/wake.py`; `operator/turns.py`; `operator/session-brief.py`; `tests/test_286_us4_the_wake_records_each_repository.py`; `tests/test_280_us1_a_wake_records_the_floor.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us4-evidence.md`
- **US5**: `operator/turns.py`; `operator/act.py`; `operator/turn-settings.json`; `operator/turn.md`; `tests/test_286_us5_turns_run_in_their_repository.py`; `tests/test_282_us2_a_turns_tools_are_closed.py`; `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us5-evidence.md`
- **US6**: `factory/cli/operator_hooks.py`; `factory/cli/nouns/operator.py`; `docs/cli/operator.md`; `operator/README.md`; `operator/STATELESS-DESIGN.md`; `tests/test_286_us6_ergane_operator_installs_a_repository.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us6-evidence.md`
- **US7**: `factory/cli/operator_hooks.py`; `factory/cli/nouns/operator.py`; `docs/cli/operator.md`; `tests/test_286_us7_operator_uninstall_and_status.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us7-evidence.md`
- **US8**: `factory/cli/uninstall.py`; `factory/cli/operator_hooks.py`; `docs/cli/uninstall.md`; `tests/test_286_us8_uninstall_removes_operator_hooks.py`; `tests/test_teardown_owns_the_ordering.py`; `tests/test_087_us4_skills_teardown.py`; `tests/test_teardown_container_step.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us8-evidence.md`

- **US9**: `factory/verify/diffcheck.py`; `tests/test_286_us9_a_node_cannot_change_operator_bounds.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us9-evidence.md`
- **US10**: `pyproject.toml`; `factory/cli/operator_run.py`; `factory/cli/nouns/operator.py`; `docs/cli/operator.md`; `docs/cli/README.md`; `tests/test_286_us10_the_operator_scripts_ship_in_the_package.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us10-evidence.md`
- **US11**: `operator/session-brief.py`; `operator/session-hook.py`; `operator/skills/ergane-brief/SKILL.md`; `tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py`; `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us11-evidence.md`
- **US12**: `factory/supervision/deploy.py`; `factory/supervision/units.py`; `docs/cli/worker.md`; `tests/test_286_us12_a_deploy_keeps_a_current_link.py`; `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us12-evidence.md`

Any other path needs refinement first. No story writes `operator/bounds.yaml`,
`CLAUDE.md`, any `.claude/` or `.agents/` file, `factory/cli/init.py`,
`factory/cli/repo.py`, `factory/registry.py` or `factory/cli/skills.py`.

## Named traps

1. **Re-anchor right before the flip.** This spec was drafted against 285's
   plan, not its code. A spec drafted against another spec's plan has needed a
   full review against that spec's landed code before: 282's four plan-based
   passes missed what a review against 281's code found. That review ran on
   2026-12-11 at `aed6c755`, once all seven of 285's stories were in: it
   re-read every 285 name under "Reviewed source" in the landed code, confirmed
   that `test_285_us5`'s `completion_stub` stubs `run` with no `cwd` keyword,
   so US2's rule of passing `cwd` only for another repository is
   load-bearing, moved each module under "Spec 285's test modules" into its
   story's Refinement Record entry, re-ran the `git grep` behind "Tests that
   pin what this spec changes" over 285's modules, remapped every anchor from
   `34933f75` to `aed6c755`, and found the pins traps 34 and 35 name, a
   third 285 module that pins the brief's file names
   (`tests/test_285_us6_unreconciled_sessions_are_listed.py`, now a US2
   write), the README's `schema 2` sentence (US1) and a 285 wake fixture
   with no `target` column (US4).
   285 was marked landed at `3fd56b36` (#1004), a frontmatter-only change, and
   this trio was rebased onto it with no anchor moving.

   The re-anchor on spec 287 ran on 2026-12-11 at `11ac0c34` (#1010, 287
   marked landed), after #1005 had taken D-098 for the constitution's
   Principle II (2.22.0). It re-read every file 287 changed:
   `operator/turns.py` (`TurnWake.reap`, which reads exit 4 as a unit no
   longer running, and `TurnWake.start_turn`, which renders `turn.md` in a
   render of its own beside the settings, while the settings stay rendered as
   282 renders them), `operator/turn.md`, `operator/turn-settings.json` (287
   left it unchanged), `operator/systemd/ergane-operator-wake.service`,
   `operator/README.md`'s last sentence, and the tests
   `tests/test_280_us3_the_brief_shows_the_wake.py`,
   `tests/test_282_us2_a_turns_tools_are_closed.py`,
   `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`,
   `tests/test_282_us4_a_queued_action_runs_once.py` (unchanged by 287, whose
   record preserves it, and then cited by US5's design for decision 6's
   2026-12-11 form, which Bryan's answer of 2026-12-12 replaced),
   `tests/test_287_us1_the_wake_reaps_a_collected_turn.py` and
   `tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py`. It moved
   the three `turns.py` anchors and the `--setenv` line that shifted. It
   rebased onto 287's landed state every claim that 282's template, argv or
   tests are unedited: US5-S4, FR-018, US5's design, the Refinement Record's
   282 lines, trap 9, trap 13, T031 and T033. It put US5's two `turn.md`
   sentences in 287's form, naming each command by verb within 287's
   6000-character bound. It added 287's two modules to US4's and US5's
   records, `tests/test_287_us1_the_wake_reaps_a_collected_turn.py`, which
   reads the README's sentence on the wake's limit, to the records of US1, US2
   and US6, which write the README, and 287 to `depends_on_landed`. It took
   D-099 for this spec's
   decision and set `EXPECTED_CORPUS_SIZE` to 257, this spec included.

   A fix pass on 2026-12-12, at the same base, applied Bryan's two answers of
   that morning ("Bryan's answers of 2026-12-12"). It read `act_on`,
   `TurnWake.candidates`, `WAITING`, `FRESH_S` and the wake's `INSERT OR
   IGNORE` in the landed `turns.py` and `wake.py`, and every `age=` in the 280
   to 287 tests, and moved `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py`
   into US5's writes with one replaced test.
   Before the flip:
   - remap every anchor in this trio from `11ac0c34` to the flip's base, and
     re-read any 285 or 287 name whose file changed since;
   - re-run that `git grep` and add every new hit, and re-read every test
     that writes an event recorded more than 3600 seconds before a wake acts
     (US5's waiting-event rule);
   - re-take the `docs/decisions.md` tail, the decision number and
     `EXPECTED_CORPUS_SIZE`, which other spec PRs move;
   - run `ergane spec validate` immediately before the flip, not at the end of
     the refinement pass: a landing between the two silently invalidates
     anchors.
2. **Rename no test.** A module's hosted timing hint is keyed by its test node
   ids. Change a test's body and keep its name, with a one-line comment saying
   what it checks since 286. Do not refresh `scripts/ci_evidence/hosted-timings.json`.
3. **Run pytest with the temp-folder recipe.** Leftover pytest folders have
   exhausted `/tmp`'s inodes four times. Run every pytest command as `mkdir -p
   .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p
   no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" <modules>`.
   Each story ends at its development command; the factory runs the declared
   gate after you stop (D-090).
4. **Never touch real state.** Every test sets, for itself and every subprocess:
   `ERGANE_OPS_DIR`, `ERGANE_STATE_HOME`, `XDG_STATE_HOME`, `XDG_RUNTIME_DIR` and
   `HOME` under `tmp_path`. No test opens the live `operator.db`, the real
   state home or registry, a real brief folder, `~/.claude`, the Ergane
   checkout's `.claude/`, `~/code/plate-solver` or `~/ergane-ops`. Migrating
   the live file is the Operator's release step.
5. **git's configuration (US6 to US8).** On this host `~/.config/git/ignore`
   ignores `**/.claude/settings.local.json`, so a fixture that relies on it
   passes here and fails on CI, and a fixture meant to be unignored reads as
   ignored here. Every git subprocess in those tests runs with
   `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` set to an empty file,
   `XDG_CONFIG_HOME` under `tmp_path`, and `GIT_AUTHOR_NAME`,
   `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME` and `GIT_COMMITTER_EMAIL` set, since
   with the global configuration emptied a fixture's `git commit` has no
   identity. Each fixture writes its own `.gitignore`.
6. **Old schemas have one source each (US1, US3, US4).** Before editing
   `rows.py`, paste `ROWS_SCHEMA` from your base, which is 285's schema 2, into
   US1's module as `SCHEMA_2_DDL`, byte for byte, and build schema-1 databases
   from 285's `SCHEMA_1_DDL`, loading 285's US1 module by path. US4 pastes the
   wake's `SCHEMA` from its base as `WAKE_SCHEMA_1_DDL` in its own module.
7. **Add tables, never columns.** No earlier `rows.py` table changes. The wake's
   `events` rebuild keeps every column and its order; compare it with `PRAGMA
   table_info`, because SQLite quotes a renamed table's name in its stored
   `CREATE` statement.
8. **The pinned tests are listed; edit only those.** "Tests that pin what this
   spec changes" names, story by story, every test that pins a value a story
   changes, and "Spec 285's test modules" adds 285's. Change only the tests
   your story's list names, and only the assertions it names. If a test outside
   the list fails because of your change, stop and ask; do not edit it.
9. **The defaults are spec 285's behaviour.** With no `--repo`, no
   `ERGANE_OPERATOR_REPO`, no `ERGANE_OPERATOR_EXE` and no `operator_repos`
   table, `rows.py`, the brief, the hook, the wake, the turns and `act.py`
   behave exactly as 280 to 285 and 287 left them, except for the brief's file
   names (US2), a bounds file that holds a `$` (US2, US5), and an escalation
   or question recorded more than an hour ago that still waits, which is a
   candidate (US5, Bryan, 2026-12-12). Every 280 to 285 and 287 module passes
   unedited except the ones a story's lists name, and an `ergane` turn's argv,
   prompt, rendered `turn.md` and rendered settings satisfy
   `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py` as spec 287 left
   it, but for the one candidates test US5 replaces, and 287's two modules,
   unedited.
10. **Standard library only, as `-c` source.** `rows.py`, the brief, the hook,
    the wake, `turns.py` and `act.py` import only the standard library and
    never import each other: the brief keeps its own `pending_due` and its own
    reading of `operator_repos`. `ergane operator run` keeps this: it runs each
    script as `-I -c` source, so none gains `__file__` or its folder on
    `sys.path`. The placeholder rule therefore has two copies, the brief's
    `filled_bounds` and `act.py`'s, and a US5 test holds them to the same
    answers.
11. **`ergane` is the home repository.** It is the slug of every unscoped row
    and of the Ergane checkout alone, and it is never closed. A test that
    installs a fixture repository names it anything but `ergane` unless the
    test is about `ergane`.
12. **285's strings stay exact for `ergane`.** With `ERGANE_OPERATOR_EXE`
    unset, the `all:` commands, the title,
    the Stop reason, the session line and every `ergane` away-log line are
    asserted word for word by 285's modules. Only a repository other than
    `ergane` gets the `cd <folder> && ` prefix, the `(host-wide)` labels, a slug
    in its away-log lines, or another title.
13. **The turn template is a security boundary (US5).** Change only what US5's
    design names. Every other allow and deny rule stays, as does every 282
    assertion the lists do not name, 287's phrases in 282's prompt test among
    them. 287's render of `turn.md` and every check 287's modules make of it
    stay too: exactly 12 full commands, each matching one allow rule and no
    deny rule, no `act.py` or `rows.py` verb named outside a full command, and
    at most 6000 characters rendered with a 128-character tree path.
14. **Clock and live sources (US2 to US5).** Fix the brief's clock through
    285's `clock`. Stub every live read through `run`, recording the argv and
    the folder: a builder does not run the factory's CLI against live sources
    (D-081).
15. **Temporary folder names.** `_ergane_residue`
    (`tests/test_ergane_install_closing_step.py:326`) flags a temp folder whose
    name holds `ergane` and that holds `specs/`. Name the fake Ergane checkout
    `tools-checkout`, and never create a `specs/` folder in a test.
16. **Settings writes keep everything else (US6 to US8).** Read the file as
    JSON, append or remove only matcher groups, keep every other key, entry and
    their order and the file's mode, refuse a symlink, write atomically, and
    never write a file git does not ignore. The docs say install, uninstall and
    teardown run with no Claude Code session open in the repository.
17. **plate-solver is a name in fixtures only.** Its slug may appear in tests;
    its checkout is always under `tmp_path`, and the registry that names it is
    the test's own, under its `ERGANE_STATE_HOME`.
18. **The judge sees only the diff (D-037).** Write
    `specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/usN-evidence.md`
    with the failing control on your unchanged base, the development command's
    passing run with the new tests by name, and `git diff --stat`. Paste no
    whole brief or settings file: give sizes and at most 20 lines.
19. **Every Then clause is a test.** Ergane's one gate is pytest. No scenario
    asks for a command run on a real host; each is asserted in the story's own
    module, so the gate proves it.
20. **Say limit, not cap.** `CONTEXT.md` reserves "cap", "budget" and "quota"
    for identifiers and strings.
21. **The CLI in tests (US6 to US8, US10).** Call `factory.cli.main.main([...])`
    or the module's functions in-process. Patch `running_executable` to return
    an executable file named `ergane` under `tmp_path`, and `editable_source`
    to return `None`, except in check 4's tests, which run the real function
    on stubbed `direct_url.json` payloads (trap 33). The packaged copy is
    the worktree's own `operator/`, found through `operator_scripts_root`'s
    editable-install fallback, and `run_script` runs it under
    `sys.executable`, so install and uninstall run the real scripts. The fake
    Ergane checkout, `tools-checkout`, is a real git repository with a
    valid `ergane.yaml` declaring `landing_branch: ergane-buildout`, and whose
    `refs/remotes/origin/ergane-buildout` commit holds `operator/rows.py`,
    which is what makes install name it `ergane`. Without the manifest, check
    2 refuses it; with one that does not declare the branch, its landing
    branch is `main` (`_read_landing_branch` in
    `factory/verify/factory_yaml.py`), so check 3 reads `origin/main`.
22. **Measure, don't compress.** If your diff passes 65,536 bytes, carry on: do
    not stop, and do not ask. Record the diff size you measured in your
    evidence, such as `git diff <base> | wc -c`, as an estimate; the factory's
    own check is the measurement (D-081), and it still refuses any diff above
    98,304 bytes (`diff_refusal_bytes` in `ergane.yaml`). Never shorten
    docstrings or prose to fit. No story is split in advance (Bryan,
    2026-12-11): one is split only if it stalls. A story stalls only when the
    factory refuses it above 98,304 bytes, or when it fails two attempts for
    its size; only then is it split, and Bryan is asked before it is
    dispatched again. This is Bryan's owner exception to Principle VIII's
    comfortable-fit rule (decision 5 of 2026-12-11; spec.md, Assumptions).
23. **Edit nothing while a gate runs.** The parallel gate snapshots each
    worker's checkout as it starts. Finish every edit, evidence included,
    before you run anything long.
24. **Ids are host-wide in fixtures too.** A fixture with rows of two
    repositories gives every row a distinct id; reusing one is a refusal, not a
    second row.
25. **The bounds gate binds from a worker deploy (US9).** `check_output` runs in
    the deployed worker, so no node diff is refused for touching
    `operator/bounds.yaml` until the worker is redeployed at or after US9's
    merge. No story's diff touches the file; a test that needs one builds it
    in a temporary repository.
26. **Placeholders come from the process, not the host (US2, US5, US11).**
    Each test sets `HOME` and `ERGANE_OPS_DIR` with `monkeypatch`, or deletes
    one to test the unset case. None relies on this
    host's values, and none writes a bounds file outside `tmp_path`.
27. **Build the wheel once (US10).** One test builds one wheel from a `git
    checkout-index` copy, as `tests/test_release_path.py` does, and lists it.
    Every other US10 test uses the editable layout or a fake installed layout
    under `tmp_path`.
28. **A hook command never exits 2 (US6).** Claude Code reads a hook's exit 2
    as a blocking error. Every command install writes ends ` || exit 1`, and
    US6's test runs each with `sh -c` against a stub `ergane` that exits 2.
29. **`direct_url.json` never names the link (US6, US12).** uv records an
    editable install's source as the real folder it synced,
    `file:///…/deployments/6dd8847f/tree` on this host, and the console
    script's first line names that build's own interpreter (Measured facts).
    A check that looks for `deployments/current` in the source refuses every
    install. Compare the executable's path, symlinks kept, with
    `current_ergane`, and the resolved source with the tree the link resolves
    to.
30. **Whose code a deploy and the probe run (US12).** A deploy runs the code
    of the `ergane` that runs it: the verb passes `resolve_layout()`, whose
    `install_root` is the running package's tree. The Operator deploys with
    the current worker's CLI (Measured facts), so the first deploy of a build
    that carries US12 runs code from before US12 and makes no link; the next
    deploy, run by that build's own CLI, makes it. The probe's sweep runs
    `~/code/ergane`'s code through `ergane-run.sh`, `7ca5a6e8` today. So the
    build the link names is spared after a manual rollback only while that
    checkout is at or after US12: a standing condition for as long as any
    hooks run through the link, not a one-time step. Its companion for
    deploys: once the link exists, every deploy runs through
    `deployments/current/tree/.venv/bin/ergane`, never the current worker's
    CLI, which after a manual rollback may predate US12. A test proves the
    code, not the host; the release steps say which `ergane` deploys.
31. **`deployments/` gains an entry that is not a build (US12).**
    `deployed_instances` takes every folder entry, and `Path.is_dir()` follows
    a link, so the link would read as a build named `current`. Skip symlinks
    there. `operator/wake-current.sh` builds its path from Temporal's version,
    and the reaper from `deployment_tree(build_id)`, so neither lists the
    folder; check any other reader that `git grep deployments_dir` finds at
    your base.
32. **Assert no mode the umask decides (US6, US12).** The worker runs with
    `UMask=0002`, so what a story's worktree checks out, and what `mkdir`
    makes, is group-writable there and not on a developer's machine or in
    GitHub CI; 281 US2 and 283 US1 failed their local gates on an exact
    `0o755`. Set any mode a fixture needs with `chmod`, and assert only bits
    the code sets itself, such as a new settings file's `0600`. A symlink's
    own mode is `0777` on Linux: assert its target, never its mode.
33. **Every `ergane` a builder or the Operator holds is editable (US6 to US8,
    US12).** A story's worktree venv, and `~/code/ergane/.venv`, install
    `ergane-cli` editable from their own trees, so the real
    `editable_source()` refuses install in every test and from
    `uv run ergane`. Patch it in every test that installs, except check 4's,
    which stub `importlib.metadata.distribution` instead and run it (trap 21).
    No Operator step runs install with `uv run ergane`; each runs
    `/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane`.
34. **The brief's source and namespace are read by tests (US2, US3, US4,
    US11).** Three shapes hold:
    - `main`'s source text. `tests/test_281_us3_the_brief_reads_rows.py:69` — `test_main_lists_the_four_sections_after_bounds_and_before_peer_drops`, `tests/test_280_us3_the_brief_shows_the_wake.py:207` — `test_the_section_is_after_floor_and_takes_no_path_from_the_file` and `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:212` — `test_the_brief_adds_turns_after_counts_under_the_original_title` find these literal calls, in this order: `section("Floor", floor)`, `section("Wake daemon (dry-run)", wake_daemon)`, `section(f"Bounds`, `section("Open asks", asks_section)`, `section("Grants", grants_section)`, `section("Queued actions", queue_section)`, `section("Work in progress", work_section)` and `section("Peer drops`. Keep each call as it is: the section functions read the repository from module globals `main` sets, as they read `CHECKOUT`, and a section is left out by filtering `parts`, as 285 leaves out `Unreconciled prompts` inside a turn.
    - The namespace. 285's modules exec the brief, set `CHECKOUT` and stub `floor`, `bounds` and the other live sections with zero-argument lambdas, then call `member`, `asks_section(db, now)` and the other sections without `main`. Keep every section function's signature, and let the new globals default to serving `ergane` from whatever `CHECKOUT` holds (US2's design), or `tests/test_285_us3_every_open_row_has_one_line.py:294` — `test_membership_resolves_paths_and_defaults_to_the_working_directory` and `test_285_us5`'s `completion_stub`, which takes no `cwd`, fail.
    - One connection. `tests/test_285_us3_every_open_row_has_one_line.py:227` — `test_every_row_section_uses_one_read_only_connection` counts the read-only connections each row section opens: exactly one. The repository filter and any table check run on that connection.
35. **The hook's source is read by a test (US3, US11).** `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py:591` — `test_hook_source_is_standard_library_and_only_rows_main_writes` parses `session-hook.py`: imports from the standard library only; every `.execute(...)` takes a literal string that begins `SELECT`; no `write_text`, `write_bytes`, `mkdir`, `unlink` or `replace` call; `mode=ro` present; no `__file__`; no `--store-text`. US3's read of the repository row is a literal `SELECT` on a `mode=ro` connection, and nothing the hook adds writes except through the loaded `rows.py`'s `main`.
36. **`ROWS_SCHEMA` stays one string literal (US1).** `tests/test_285_us3_every_open_row_has_one_line.py:62` — `db`, `tests/test_285_us4_the_brief_fits_the_hook_and_warns.py:53` — `seed_asks` and `tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:54` — `seed_rows` parse `operator/rows.py` and run `ast.literal_eval` on the value of the module-level `ROWS_SCHEMA` assignment, then `executescript` it. Keep `ROWS_SCHEMA = """…"""` one assignment of one string literal, and append schema 3's statements inside it: a concatenation, an f-string, a second assignment or a schema built by a function fails all three modules. US1's development command runs them.

## Bryan's answers

Bryan answered questions 1 to 10 on 2026-12-09 by picking options, and
question 11, which the draft raised after them, on 2026-12-10. Each keeps
the question, the draft's default, the reason and the alternative as the plan
put them, and adds his pick: the option's label verbatim, and, where he picked
an option other than the default, its full text and any words he wrote. Under
"The draft's design under this answer" is what this draft builds on his pick;
it is the draft's, not his words.

1. **One database, or one per repository?** (US1, US3, US4, US5)
   Default: one `operator.db`, with each row's repository in `repo_scope` and
   ids host-wide. Reason: one wake reads the whole floor once and writes one
   database; the `turns` table that enforces the turn limits is one table, and
   the `claims` table serializes one host's actions. Separate files would need
   one wake per file, each reading the whole floor, or one wake writing several
   files, and turn limits kept in a host file anyway. Alternative:
   `operator/<slug>/operator.db` per repository. Rows need no repository key
   and ids cannot collide, and removing a repository's state is one file; the
   wake and turns would keep a host database for wakes, events, turns and
   claims.
   **Answer:** he picked "One shared (draft default)".
2. **Where do another repository's bounds live, and who owns them?** (US2)
   Facts: plate-solver's repository is public, and the Ergane repository is
   private. Ergane's own bounds name host paths, the seat model, the floor and
   the escalation policy, and "any other repo that ergane builds" may be public
   or someone else's.
   Default: in the Ergane repository, at `operator/repos/<slug>/bounds.yaml`,
   landed on `ergane-buildout` through a PR Bryan approves, and owned by him.
   Ergane's own stay at `operator/bounds.yaml`. Reason: nothing about this host
   or its floor enters a public repository; the file is still versioned and
   reviewed; and the brief reads it with the same `git show` in the same
   checkout as Ergane's.
   Alternatives:
   - `operator/bounds.yaml` in the repository itself, at its landing branch:
     versioned beside the code it governs, but public for plate-solver.
   - `$ERGANE_OPS_DIR/<slug>/bounds.yaml`, outside git: private and needing no
     PR, but not reviewed or versioned.
   **Answer:** he first wrote, in place of picking an option: "minus the
   path getting exposed, B sounds better? Your thoughts? coudl we put the
   actual path in an environment variable/secret/etc?" Asked again, he picked
   "In repo, env paths (Recommended)", whose text was: "operator/bounds.yaml in
   each repo, with no host paths: placeholders like ${ERGANE_OPS_DIR} filled
   from the environment at read time. Plus a gate refusing any factory node
   diff that touches operator/bounds.yaml. The policy text becomes public; it
   holds no secrets."
   **The draft's design under this answer:**
   - Each repository's bounds are its own `operator/bounds.yaml`, read from its
     landing branch (US2).
   - The placeholders are `${HOME}` and `${ERGANE_OPS_DIR}`, the second filled
     with `HOME/ergane-ops`, the scripts' own default, when it is unset or
     empty; both reach turns. An unknown placeholder, a `$` that begins none,
     or, in a file holding any placeholder, an unset or empty `HOME`, checked
     before any fallback, makes the bounds unavailable (US2, US5). Unavailable
     bounds stop `run-row` in code; the brief and `turn.md` tell a session or
     a turn to act on nothing; `press` and `answer` keep spec 282's coded
     rules and read no bounds file.
   - The gate is US9, which reuses the diff check's existing path refusals and
     reads its one path with rename detection off.
   - Converting Ergane's file to placeholders, and plate-solver's first bounds
     pull request in its own public repository, are Operator steps (The
     plate-solver move, steps 2 and 4), not stories; the second waits for
     spec 289 (Bryan, 2026-12-12).
3. **How do the scripts reach a repository with no Ergane checkout?** (US6)
   Default: they don't, in this spec. Hooks run the landed scripts through `git
   show` from an Ergane checkout on the same host, named to install with
   `--ergane-checkout` and run by the interpreter named with `--python`, and
   install refuses where there is none. Reason: everything the operator runs
   needs that checkout today. The wheel ships no `operator/` file, the wake's
   launcher evaluates the checkout's `scripts/ergane-env.sh`, and `ergane` is
   not on `PATH` here. plate-solver, which comes first, sits beside the
   checkout. Running the landed copy keeps the checkout's own branch from
   deciding what runs. Alternative: package `operator/` into the wheel and give
   `ergane operator` a verb that runs the packaged copy, so a wheel-only host
   works. That is one more story, about 30 KB, and on a host with a checkout it
   runs the installed version, not the landed one, unless it still prefers
   `git show`.
   **Answer:** he picked "Ship in the package", whose text was: "Package
   operator/ into the wheel and run it via an `ergane operator` verb, so a
   wheel-only host works. About one more story (~30 KB)."
   **The draft's design under this answer:**
   - The package carries three scripts, the brief, the session hook and
     `rows.py`, under `factory/operator-scripts/`, and `ergane operator run`
     runs them (US10). The wake, the turns and `act.py` stay in the deployed
     worker's tree.
   - The packaged copy runs on every host, Ergane included, so there is one
     code path. The pre-answer plan had left open whether a host with a
     checkout still prefers `git show`; under the answer to question 11 it
     does not.
   - Install records the absolute path of the `ergane` executable it runs
     from, because `ergane` is not on `PATH` here, and needs no Ergane
     checkout: `--ergane-checkout`, `--python` and the refusal without a
     checkout are gone (US6). The brief and the hook run without one (US11).
   - What keeps an Ergane checkout, and why, is under US11's design: the
     brief's floor, findings and specs reads, the `ergane` repository itself,
     the wake and the turns, and `act.py`.
   - A change to the scripts reaches a host when the `ergane` its hooks run
     changes, which under the answer to question 11 is each worker deploy
     for the deployed worker's `ergane`, and a reinstall for a non-editable
     one (US6's design, US12).
4. **`ergane init`, or a separate verb? And uninstall?** (US6, US7, US8)
   Default: a separate `ergane operator install` and `uninstall`; `init` and
   `repo forget` unchanged; `ergane uninstall` removes what install wrote (US8).
   Reason: hooks are host-local settings, while `init` writes committed
   declarations on any host and runs non-interactively in scripts; the bounds
   make changing Claude Code settings an ask, so it should be a verb the
   Operator runs on purpose; and `uninstall` already removes every host
   artifact Ergane wrote, skills included. Alternative: `ergane init
   --operator`.
   **Answer:** he picked "Separate verb (draft default)".
5. **Codex hooks?** (US6)
   Default: none, as 285 left it. A Codex session records rows by running
   `rows.py` with `--repo` or `--session` and prints the brief with `--sizes`.
   Reason: 285 chose this for Ergane, and Codex 0.160's hooks engine has not
   been tried with these scripts. Alternative: install also writes the
   repository's Codex hooks, after a probe of that engine.
   **Answer:** he picked "No Codex hooks (draft default)".
6. **Does a session see other repositories' open asks?** (US3)
   Default: counts only, one line under the title with the command that prints
   each repository's brief. Reason: Bryan answers asks from whichever session he
   is in, so he should know another repository is waiting, but its rows would
   spend this session's context on a floor its bounds do not cover, and
   writing another repository's row needs an explicit `--repo`. Alternatives:
   every repository's rows in every brief; or nothing.
   **Answer:** he picked "Counts only (draft default)".
7. **The plate-solver move.** (US6)
   Default: the steps and order under "The plate-solver move": its bounds
   first, as an Ergane PR; Ergane installed before plate-solver, after the six 285 entries are
   removed; the seat recording its own rows by hand with their original times,
   renaming a colliding id with a `ps_` prefix; then its packet frozen.
   Reason: a repository with no bounds acts on nothing, and hand-curated rows
   avoided `import-packet` making spent approvals active for Ergane.
   Alternative: the Ergane operator records plate-solver's rows from its
   packet, or plate-solver is installed before its bounds land.
   **Answer:** he picked "Seat moves itself (draft default)".
   **The draft's design under this answer:** with decision 2, plate-solver's
   bounds land in its own repository, and the move gains the gate's deploy and
   Ergane's placeholder conversion as its first two steps. Since 2026-12-12
   the move's plate-solver half, from its bounds file on, waits until spec 289
   lands (decision 7 of 2026-12-11, as amended that day).
8. **Do lanes and turn limits apply across repositories?** (US5)
   Default: one set, shared. The lanes Bryan enables, the one ordinary turn at
   a time, the hourly limits and the usage ceiling are spec 282's, and every
   repository's candidates compete for them, oldest first. Reason: the usage
   ceiling is the subscription's, one per account (D-095), and one ordinary
   turn at a time keeps one host's actions serialized; under decision 9
   another repository's turns only observe and ask. Enabling a lane for Ergane
   therefore starts plate-solver turns too, once plate-solver is installed.
   Alternatives: a per-repository switch, so a repository's turns start only
   after Bryan enables them for it (a column and a verb in US1, a check in
   US5); or per-repository limits inside the shared ceiling.
   **Answer:** he picked "One shared set (draft default)".
   **Replaced by spec 289** (Bryan, 2026-12-12, his answer to
   `design_286_repo_namespaces`): the follow-up spec 289 gives each
   repository its own turn limits inside the shared usage ceiling, in place
   of this decision's shared limits; the usage ceiling itself stays one per
   account. This spec builds this decision as picked.
9. **What may another repository's turns do?** (US1, US5)
   Default: observe and ask. `act.py` refuses `press`, `answer` and `run-row`
   for any repository but `ergane`; its turns read, record asks and work, and
   defer. As a consequence `rows.py queue` refuses another repository's grant
   (US1), since no turn and no session could run the row. Reason: `act.py`'s
   press and answer rules are coded from Ergane's own bounds (RETRY while
   offered, otherwise node-only KILL; interpretation answers only), and a
   bound's scope is prose that code cannot check. plate-solver's standing
   approval is narrower than that coded rule (RETRY only), so acting on it
   would let a turn KILL a node Bryan has kept for himself. Alternative:
   machine-checkable bound actions, such as `escalation_retry`,
   `escalation_kill_node`, `answer_spec_interpretation_questions` and
   `run_granted_queued_row`, that `act.py` checks in each repository's landed
   bounds before acting. That changes the bounds format Bryan writes, adds a
   bounds read to `act.py` and a bounds gate to `candidates`, lets `rows.py
   queue` accept another repository's grant again (refusing only a
   `landing_tip_moved` condition), and adds about 8 to 12 KB to US5.
   **Answer:** he picked "Observe and ask (draft default)".
   **Lifted by spec 289** (Bryan, 2026-12-12, his answer to
   `design_286_repo_namespaces`): the follow-up spec 289 makes `act.py`
   check each repository's machine-checkable actions against that
   repository's own `operator/bounds.yaml`, as this question's alternative
   describes. This spec builds this decision as picked: only Ergane's turns
   press, answer or run a queued row.
10. **Merged settings entries, or a Claude Code plugin at local scope?** (US6, US7, US8)
    Default: merged entries, as drafted. Reason: it is the mechanism this host
    already runs (the brief's hand-written entry); its ownership record is the
    pattern `ergane skills` ships and teardown already handles; and the plugin
    route rests on two facts nobody has checked here: whether a plugin's
    `SessionEnd` hook runs, and whether a plugin's `SessionStart` output
    reaches the session as the settings entry's does. A plugin's `Stop` hook is
    known to run here, because the installed `impeccable@impeccable` declares
    one; no installed plugin declares `SessionStart` or `SessionEnd`, and
    checking them means installing one, a change to Claude Code settings the
    bounds make an ask.
    Alternative: generate an `ergane-operator` plugin per host into the state
    home, with the six hooks in its `hooks/hooks.json` finding the repository
    with `--repo-dir "$CLAUDE_PROJECT_DIR"`, which `session-hook.py` would also
    need (US3 gives it `--repo` only), register it with `claude plugin
    marketplace add <dir> --scope local` and install it with `claude plugin
    install -s local` in each repository.
    - Gains: Claude Code writes its own `enabledPlugins` key, so the settings
      merge, the digest manifest, `entry_states`, hand-edit handling, the
      mode, symlink and open-session care, most of US7, and US8's survey and
      perform all go. US6 to US8 would become about one story of 35 to 45 KB.
    - Limits: Claude Code only, as now (decision 5); the plugin must carry this
      host's Ergane checkout and interpreter, so it is generated per host, and
      changing either means `claude plugin update`; its hooks run from a cached copy; install,
      uninstall and `ergane uninstall` would shell out to the `claude` CLI, so a
      host without it could not be torn down by teardown; and the marketplace
      is one more registration to remove.
    **Answer:** he picked "Merged settings (draft default)".
11. **Which `ergane` runs every installed repository's hooks, and install's
    and uninstall's `rows.py`?** (US6, US12) It is not part of Bryan's answer
    to question 3; the draft raised it after his answers.
    Facts (Measured facts): the draft records the `ergane` install runs from,
    and every `ergane` on this host is an editable install of a git tree.
    `~/code/ergane/.venv`'s runs the operator checkout's working tree, today an
    operator branch at `7ca5a6e8` with three uncommitted files and no
    `operator/` folder, so `ergane operator run` does not exist there. The
    deployed worker's runs
    `~/.local/state/ergane/supervision/deployments/<build-id>/tree`, which a
    later worker deploy removes (`_remove_checkout`). The
    recorded uv tool `ergane-cli` is 0.6.0, and its `~/.local/bin/ergane`
    entry point is gone. The choice reaches every installed repository,
    plate-solver included, since the plate-solver move installs both through
    one executable, and it decides which `rows.py` migrates the live
    `operator.db`, because install and uninstall run that CLI's packaged copy
    and its first write migrates the file (US1). From the operator checkout's
    `ergane`, unlanded code would run every hook and migrate the database; from
    a deployment's own path, every hook fails once a redeploy removes it.
    `ergane operator status` shows that as a missing executable, and the
    ` || exit 1` suffix US6 writes keeps it from blocking a session.
    Options:
    - **(a) Draft default, the Operator's recommendation: a stable `current`
      link.** `ergane worker deploy` keeps a link, `deployments/current`, to
      the deployed build's folder, replaced atomically (a temporary link
      renamed over it) once a deploy succeeds. Install is run through
      `deployments/current/tree/.venv/bin/ergane` and records that path, so the
      hooks and install's `rows.py` run the deployed, landed tree and follow
      every deploy, and never name a deleted path. The reaper, `_sweep` and
      `_reap` (`factory/supervision/deploy.py:563` and
      `factory/supervision/deploy.py:605`), never lists `deployments/`, so it
      never removes the link itself; it removes trees through `reapable`
      (`factory/supervision/deploy.py:168`), which spares Temporal's current
      version. The link and that version can diverge, for example after a
      manual `set-current-version` rollback, and the reaper would then take
      the tree the link names. So `reapable` also spares the build the link
      names, and hooks keep running that tree until the next `ergane worker
      deploy` re-points the link. On every host, install refuses an editable
      `ergane`, read from its `direct_url.json`, unless its path runs through
      `deployments/current`, so it never records the operator checkout's
      `.venv/bin/ergane`. This adds one small story, about 10 to 15 KB, in
      `factory/supervision/deploy.py` and its tests, and one install check in
      US6.
    - **(b) A released, non-editable `ergane` at a stable path**, installed
      from the release wheel with `uv tool install`, such as
      `~/.local/bin/ergane`, and install run through it. No story changes;
      operator fixes reach the hooks only with a release.
    - **(c) Keep 285's landed `git show` copy for the Ergane checkout.** Its
      hooks run `git show origin/ergane-buildout:operator/<script>` as today,
      and US6 gains a branch for `ergane`. This leaves plate-solver's hooks,
      and install's `rows.py`, on an editable executable here, so it does not
      settle the question for plate-solver.
    - **(d) Run install again after every worker deploy**, through the new
      deployment's own `ergane`, by hand or from `ergane worker deploy`. Landed
      code, but a deploy that skips it leaves every hook failing until it runs,
      and the automatic form is one more story.
    The stories as drafted build what every option shares: install records the
    executable it runs from. (a) adds the deploy story and the install check,
    (c) changes US6, and (b) and (d) are Operator steps.
    **Answer:** on 2026-12-10 he answered "A", that is, option (a), the
    draft's default.
    **The draft's design under this answer:**
    - The deploy story is US12: the link, pointed by an atomic rename after
      `set-current` and before the sweep; `reapable`'s `linked` keyword; and
      `deployed_instances` skipping the link. Its design is under US12.
    - The install check is US6's check 4. It reads editability from
      `direct_url.json` and requires the executable's path to run through
      the link, as the option says, and also requires the recorded source
      to be the tree the link names. The source is never the link itself,
      because uv records the build's real tree (trap 29), so it is compared
      with what the link resolves to.
    - The option says the reaper never lists `deployments/`. `_sweep` and
      `_reap` do not, but host teardown's `deployed_instances` does, and
      would read the link as a build named `current`, so US12 makes it skip
      links (trap 31).
    - A deploy runs the code of the `ergane` that runs it, so the first link
      comes from a deploy run by a build that carries US12, once that build
      is current. The probe's sweep runs `~/code/ergane`'s code, and spares
      the linked build after a manual rollback only while that checkout is
      at or after US12 (trap 30). The plate-solver move and the release
      steps say so.
    - Uninstall carries no check; the Operator runs it through the link.

**Bryan's decisions of 2026-12-11.** After the draft's review he settled
eight points, and between 7:17 and 7:19 PM the two questions decisions 5 and
6 had left open. Each is his, not the draft's, and is applied where it names.
Decision 6 records his answer of 2026-12-12, which replaced its 2026-12-11
form, and decision 7 records that day's change to when it runs:
1. With no checkout (`checkout_from` returned none; for the hook, no
   `--checkout`) and `ERGANE_OPERATOR_EXE` unset, the brief's `--sizes`
   command and the Stop reason name the installed `ergane` command with no
   `cd <checkout>` (FR-031, US11-S2, US11's design).
2. `bounds` fills the placeholders in both the landed text and the checkout's
   copy, then compares them, so `This checkout's copy differs` shows only when
   the two really differ (FR-008, US2-S4, US2's design).
3. The skill's two sentences that described the `git show` command US11
   replaces are reworded to describe the new command, neither kept nor
   dropped (FR-011, US11-S3, US11's design).
4. Confirmed as drafted: a plate-solver brief names its repository in all four
   brief headings (US2's design), and the README's `## Repositories` section
   goes after `## Session hooks` (US6's design).
5. Story size: no split. Builders run on, and a story is split only if it
   stalls (Dispatch, trap 22). Trap 22 no longer stops a story at 65,536
   bytes (Bryan, later on 2026-12-11, in place of the stop and the Operator's
   "continue" this decision first carried): a builder whose diff passes
   65,536 bytes carries on and records the diff size it measured in its
   evidence, and the factory still refuses any diff above 98,304 bytes
   (`diff_refusal_bytes`). A story stalls only when the factory refuses it
   above 98,304 bytes, or when it fails two attempts for its size; only then
   is it split, and Bryan is asked before it is dispatched again. This is
   Bryan's owner exception to Principle VIII's comfortable-fit rule, under
   which a story's work fits comfortably before dispatch and refinement
   reopens when it grows substantially. spec.md's Assumptions section carries
   it, as the constitution's Governance section asks.
6. Another repository's deadline-class events, such as a plate-solver
   escalation or near-expiry question. Bryan answered ask
   `design_286_other_repo_escalations` on 2026-12-12 at 5:42 AM, in his words,
   "1. A". Option (A), as the ask put it: "other repos'
   escalations/near-expiry questions run in the deadline pass under
   deadline-lane rules (no ordinary caps, no usage read, bounded by
   MAX_TURNS_PER_CLAIM=2 per event), still gated by the deadline switch". The
   ask said that if granted it superseded this decision's 2026-12-11 form,
   which put those events on the ordinary lane under its limits, as ordinary
   candidates; that form is gone. Applied: such an event starts its turn in
   `act_on`'s deadline pass exactly as an `ergane` deadline event does, as
   soon as a wake sees it, under no ordinary hold (not the one ordinary turn
   at a time, not 6 an hour, not 60 a day), with no usage read, with the
   deadline lane's `RuntimeMaxSec`, lease and `Lane: deadline.` line, at most
   two turns that started for the event (a turn that never started is not
   counted, as spec 282 left it), and none while the `deadline` lane switch is off.
   What its turns may do is unchanged: decision 9 holds in this spec (FR-017,
   FR-019, US5-S1, US5-S4, US5's design).
7. plate-solver's retirement is an Operator step, not a story: its operator
   moves off its packet seat onto rows, the packet frozen and never written,
   and the `ergane-operator-handoff` skill, kept only for plate-solver, is
   retired (The plate-solver move, steps 6 and 8). On 2026-12-12 Bryan held it
   until spec 289 lands (his second answer below): after this spec lands,
   plate-solver keeps its packet seat and the skill. The user-level "wrong
   folder, start in <path>" notice is not part of this spec: it is a separate
   follow-up spec.
8. A separate small wake-fix spec, 287, lands before this one, and this spec
   is re-anchored on it (Reviewed source, Dispatch, trap 1). Done: 287 was
   marked landed at `11ac0c34`, and this trio was re-anchored on it the same
   day.

**Bryan's answers of 2026-12-12.** At 5:42 AM he answered the two asks the
reviewed draft had left open, in his words: "1. A" and "2. B. Go ahead and
draft the follow up spec as soon as you can". The first is decision 6 above.
The second answered ask `design_286_repo_namespaces`, which set out what
treating every repository as Ergane is treated would take, and whose option
(b), the Operator's recommendation, read: "land 286 with A+B, then a focused
follow-up spec; hold plate-solver's move onto rows until it lands." Each is
his, and is applied where it names:
1. **B: a waiting event stays a candidate.** The first ask's (B), which option
   (b) names, read: "an event stays a candidate while it is still waiting in
   the latest snapshot, not only for an hour after first seen". Applied: an
   event of a kind `WAITING` names (an escalation or a question) stays a
   candidate for as long as its subject is in the latest stored snapshot,
   however long ago its first wake was; every other kind keeps `FRESH_S`, and
   `MAX_TURNS_PER_CLAIM`, claims and leases still bound every event's turns.
   US5 replaces the one 282 test that pinned the window on an escalation
   (FR-017, US5-S7, US5's design, the Refinement Record).
2. **The follow-up spec is 289.** It makes `act.py` check each repository's
   machine-checkable actions against that repository's own
   `operator/bounds.yaml`, lifting decision 9, and gives each repository its
   own turn limits inside the shared usage ceiling, replacing decision 8's
   shared limits; the usage ceiling stays one per account. This spec builds
   decisions 8 and 9 as picked (spec.md, Out of scope; decisions 8 and 9
   above).
3. **plate-solver's move waits for 289.** After this spec lands, plate-solver
   keeps its packet seat and the `ergane-operator-handoff` skill, and is not
   installed; its move onto rows, from its bounds file to the skill's
   retirement, runs after 289 lands (decision 7 above; The plate-solver move,
   steps 4 to 8; the release steps of US2, US3, US5, US6 and US11). This spec
   still ships the machinery that installs a second repository.

## Refinement Record

```yaml
version: 1
reviewed_revision: 11ac0c349bb640aba24deefcda51bc50d78e81fc
stories:
  US1:
    tests:
    - path: tests/test_286_us1_every_row_belongs_to_one_repository.py
      status: new
      disposition: add
      assertion: Schema-1 and schema-2 databases built from SCHEMA_1_DDL and SCHEMA_2_DDL, with rows in every table and the wake's tables, migrate on the first write to version 3 with operator_repos, repo_scope and operator_repos_active_checkout added and every earlier CREATE statement and row other than the version row unchanged, and version 4 exits 3 unchanged; repo records, updates and reopens a repository with its away-log line, writes nothing and appends no line when unchanged, refuses a second active row for one checkout with exit 1, and with exit 2 a relative checkout, a checkout holding a character outside A-Z, a-z, 0-9, ., _, - and / or a . or .. part, the checkout /, HOME, a folder above HOME, any checkout while HOME is unset or empty, and an empty branch; close-repo closes it, keeps every scoped row, and refuses unknown, closed and ergane; outside a turn a new ask, grant or work row is ergane's when no other repository is active, is refused with exit 2 when one is and nothing names a repository, takes --repo, ERGANE_OPERATOR_REPO or its session's repository in that order, --repo or ERGANE_OPERATOR_REPO naming no active repository exits 1, and an id another repository uses exits 1; answer, close-grant, close-work, keep and a work update refuse a named repository other than the row's with exit 1 and act on the row's when none is named; grant --ask takes the ask's repository and refuses a different one, as do --supersedes and queue --grant; an active ergane grant does not block a plate-solver grant with its action and does block a second ergane one; queue refuses a plate-solver grant and a named repository other than ergane; prompt with --repo records the session's scope and reconcile ignores it; inside a turn with ERGANE_OPERATOR_REPO unset and plate-solver active, ask is ergane's and close-work on a plate-solver row exits 1, with it set to plate-solver ask is plate-solver's, close-work on an ergane row exits 1 and --repo ergane exits 2, a slug with no active row exits 1, repo and close-repo exit 2, and repo, close-repo and --repo refuse --db and --away-log in every spelling and abbreviation with exit 2 and no write, asserting rows.py's own refusal for a full spelling and never argparse's wording (constitution Principle II, D-098); import-packet writes no scope row and refuses another repository; a plate-solver row's away-log line carries (plate-solver) and ergane's are unchanged; the file and the python3 -I -c copy migrate alike and import only the standard library.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-099
    - path: tests/test_281_us1_asks_grants_and_work_are_rows.py
      status: existing
      disposition: replace
      assertion: test_an_ask_is_an_open_row asserts rows version 3 and ROWS_SCHEMA_VERSION 3, and test_schema_version_mismatch_refuses_without_schema_changes uses version 4 as the unknown version; every other test, the whole-row comparisons included, is unchanged.
      decision: spec.md FR-001
    - path: tests/test_285_us1_rows_keep_their_time_session_and_review.py
      status: existing
      disposition: replace
      assertion: test_first_write_migrates_only_version_and_adds_new_tables_and_rows asserts rows version 3, ROWS_SCHEMA_VERSION 3 and a table set with operator_repos and repo_scope beside 285's three; test_other_versions_refuse_without_changes refuses version 4 where it refused 3 and its message names 3 as expected and 1 and 2 as migrating; test_fresh_schema_and_missing_version_create_version_2 and test_file_and_isolated_source_migrate_schema_1_identically assert version 3; every row, time, session, done_when, keep and away-log assertion is unchanged, and ROWS_SCHEMA still starts with SCHEMA_1_DDL.
      decision: spec.md FR-001; docs/decisions.md D-099
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: prompt, seen, session-end and reconcile behave as 285 left them when no --repo is given, and the README's Rows section still says schema 2 and names every verb in backticks.
      decision: spec.md FR-005
    - path: tests/test_281_us2_a_queued_action_is_claimed_once.py
      status: existing
      disposition: preserve
      assertion: Queue, claim, finish and expire behave as before on a schema-3 database, the wake event claimed through the wake's own schema.
      decision: spec.md FR-003
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: act.py's real rows.py writes, exit statuses and away-log failure are unchanged on a database built from wake.SCHEMA and the schema-3 ROWS_SCHEMA.
      decision: spec.md FR-003
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: Inside a turn every rows.py verb still refuses --db and --away-log in any spelling, and the allowed work verbs still write with no ERGANE_OPERATOR_REPO and no other repository active.
      decision: spec.md FR-004
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The README's Rows sentences and its example ask hold, the example still writing with no other repository active.
      decision: spec.md FR-003
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: The README sentences it asserts are unchanged by the Rows additions.
      decision: spec.md FR-001
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: The README still says a wake is stopped after 90 seconds by TimeoutStartSec=90 and that a oneshot service ignores RuntimeMaxSec, with the Rows additions.
      decision: spec.md FR-006
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: existing
      disposition: preserve
      assertion: Its db fixture still reads ROWS_SCHEMA with ast.literal_eval as one module-level string literal and builds a schema-3 database from it (trap 36).
      decision: spec.md FR-001
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: preserve
      assertion: seed_asks still reads ROWS_SCHEMA with ast.literal_eval as one module-level string literal and builds a schema-3 database from it (trap 36).
      decision: spec.md FR-001
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: preserve
      assertion: seed_rows still reads ROWS_SCHEMA with ast.literal_eval as one module-level string literal and builds a schema-3 database from it (trap 36).
      decision: spec.md FR-001
    preserved_behavior:
    - Every schema-1 and schema-2 table's definition and rows are unchanged by the migration and every later write.
    - With no --repo, no ERGANE_OPERATOR_REPO and no other active repository, every verb's arguments, exit statuses, refusals and away-log line are exactly 285's.
    - import-packet maps the packet exactly as before.
    - rows.py imports only the standard library and runs as -c source.
    - 285's US1 module changes only in the version and table-set assertions the plan lists under Spec 285's test modules, and its US2 module passes unedited.
    - operator/README.md's Rows section keeps 285's schema 2 sentence beside the schema 3 one.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Before the fetch that brings US1, with no Claude Code session open in the Ergane checkout so no hook writes, back up ~/ergane-ops/operator/operator.db with sqlite3 .backup into a scratch file. If any turn lane is enabled, redeploy the worker at US1''s merge commit before that fetch, because the first hook after it migrates the live file to schema 3 and an older deployed rows.py refuses a schema-3 database with exit 3. After the fetch, run one rows.py write with --db against a copy of the backup and compare every earlier table with the backup.'
      - 'release owner: Operator, on Bryan''s word, only to go back. Schema 3 only adds tables, so after restoring a schema-2 rows.py the downgrade is sqlite3 ~/ergane-ops/operator/operator.db "UPDATE rows_schema_version SET version = 2"; the two new tables stay and schema 2 ignores them.'
    writes:
    - operator/rows.py
    - operator/README.md
    - tests/test_286_us1_every_row_belongs_to_one_repository.py
    - tests/test_281_us1_asks_grants_and_work_are_rows.py
    - tests/test_285_us1_rows_keep_their_time_session_and_review.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/README.md
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US2
      disposition: merge_order
      reason: US2 renames the brief files in the README after US1's Rows changes are merged.
    - path: operator/README.md
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US6
      disposition: merge_order
      reason: US6 adds the Repositories section after US1's Rows changes are merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
      status: new
      disposition: add
      assertion: With plate-solver active at P on main and the Ergane checkout E, --checkout E --repo plate-solver injects a brief titled plate-solver for a cwd of P, or a folder in P with hook_event_name and CLAUDE_PROJECT_DIR naming P, and nothing for E or a folder in P with no hook event; a slug with no active row injects nothing, exits 0 and names ergane operator install on stderr, and exits 2 under --sizes; with no --repo or --repo ergane the brief is 285's for E but for the slugged file names; Bounds is read with git show origin/main:operator/bounds.yaml in P, says As landed on origin/main., and is unavailable when that read fails even with a working copy in P; for plate-solver and ergane alike the HOME and ERGANE_OPS_DIR placeholders are filled from the environment over the whole text, comments included, ERGANE_OPS_DIR with HOME/ergane-ops when unset or empty, while any other placeholder or a bare $ makes the section unavailable naming it, and any placeholder with HOME unset or empty makes it unavailable before any fallback, and an ergane file with no $ shows as 285 shows it; for ergane the checkout's copy is filled by the same rule before it is compared with the filled landed text, so This checkout's copy differs appears only when the two filled texts differ, a copy holding the literal paths the landed placeholders fill to and a copy byte-identical to a landed text holding ${ERGANE_OPS_DIR} showing no difference, and a copy holding ${NOSUCH}, which the rule cannot fill, showing it; plate-solver's brief names plate-solver in all four places 285 prints Ergane, main's title (# plate-solver operator brief, <time>), hook_header's part 2 and part 3 headers (# plate-solver operator brief, part 2 of 3 and part 3 of 3), print_sizes' first line (# plate-solver operator brief sizes, <time>) and main's systemMessage (plate-solver operator brief loaded (<n> chars)), and ergane's four are 285's; the Floor reads workers, escalations and workflows in E with the env script and labels them host-wide, the main tip in P with no second branch, and the checkout lines in P; Open PRs reads in P, Specs runs uv run --quiet ergane spec list P/specs in E, Findings in E, every all command begins with cd and the folder it runs in, and there is no Peer drops section, while ergane's commands and sections are 285's exactly; --repo-dir picks the repository whose checkout is the folder or the nearest above it and falls back to ergane inside E, in an Ergane worktree outside E and at /; --sizes --repo plate-solver from any folder prints plate-solver's brief and writes nothing; plate-solver's and ergane's runs in one brief folder write brief.<slug>.md and brief-rows.<slug>.md, name their own file in each notice, never touch each other's file younger than 24 hours, and the cleanup, a fullmatch of the plan's two alternatives, removes slugged and unslugged brief files older than 24 hours and nothing else; every --sizes command in plate-solver's written-file and no-folder notices carries --repo plate-solver and Ergane's carry none; a plate-solver work row done when its PR 12 merges is read with gh pr view 12 in P and is not marked done when only Ergane's PR 12 is merged, and a spec condition is read at origin/main in P and is not done while that spec is not landed; cwd is passed to run only for plate-solver; Findings is labelled host-wide in plate-solver's brief; operator/README.md names brief.<slug>.md and brief-rows.<slug>.md; every run is in-process with stubbed sources recording argv and folder and a fixed clock.
      decision: spec.md FR-007 to FR-010; docs/decisions.md D-099
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The section order and the README's Rows sentences hold.
      decision: spec.md FR-007
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The brief injects nothing for a cwd at tmp_path with no hook event, as the file and as the landed copy with --checkout.
      decision: spec.md FR-007
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The landed brief's first heading is Operators and it reads no ownership, and the README sentences it asserts hold.
      decision: spec.md FR-007
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: Ergane's Wake section and the README sentences it asserts are unchanged.
      decision: spec.md FR-007
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: The README still says a wake is stopped after 90 seconds by TimeoutStartSec=90 and that a oneshot service ignores RuntimeMaxSec, with the brief files renamed.
      decision: spec.md FR-010
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: replace
      assertion: The nine tests the plan lists under Spec 285's test modules name brief.ergane.md, brief-rows.ergane.md and their slugged temporaries where they named the files the brief writes, the failed-write test's existing file and pre-made temporary included; old_files and the unusable-folder fixtures keep 285's unslugged names, which the widened cleanup still removes or leaves; every other assertion is unchanged.
      decision: spec.md FR-010; docs/decisions.md D-099
    - path: tests/test_285_us6_unreconciled_sessions_are_listed.py
      status: existing
      disposition: replace
      assertion: test_session_line_fits_and_overflow_files_use_no_session_or_hook_process expects brief-rows.ergane.md or brief.ergane.md as the one written file; every other assertion is unchanged.
      decision: spec.md FR-010; docs/decisions.md D-099
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: replace
      assertion: test_sizes_prints_the_table_then_every_line_without_files, test_full_output_equals_the_neutral_file_the_whole_hook_writes and test_sizes_reports_moved_summaries_and_oversized_fixed_sections name brief.ergane.md or brief-rows.ergane.md where they named the written file, and test_readme_documents_parts_files_knobs_inspection_and_operator_install reads brief.<slug>.md and brief-rows.<slug>.md where it read brief.md and brief-rows.md; the skill test and every other assertion are unchanged.
      decision: spec.md FR-010; docs/decisions.md D-099
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: existing
      disposition: preserve
      assertion: With no --repo every row section, membership, the one read-only connection per section and the live summaries are 285's, the section functions called directly in a namespace that sets only CHECKOUT.
      decision: spec.md FR-007
    - path: tests/test_285_us5_stale_and_done_items_come_first.py
      status: existing
      disposition: preserve
      assertion: Done checks for ergane rows read as 285 left them, through a run stub that takes no cwd keyword, and stale and kept rows lead as before.
      decision: spec.md FR-009
    preserved_behavior:
    - With no --repo and no --repo-dir the brief, its parts and --sizes are 285's except for the slugged file names.
    - The brief opens operator.db read-only, writes only its two slugged files in 285's temporary folders, and removes only brief files older than 24 hours there.
    - 285's US4, US6 and US7 modules change only in the file-name assertions the plan lists under Spec 285's test modules, and its US3 and US5 modules pass unedited.
    - main's section calls, every section function's signature and the one read-only connection per row section are 285's (trap 34).
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_operator_bounds.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After the fetch that brings US2 and before any install, run the landed brief with --checkout <Ergane checkout> --text and check it is 285''s; then, once plate-solver is installed, which waits until spec 289 lands (The plate-solver move), run --sizes --repo plate-solver and check its title, bounds origin, tip line and Specs count against plate-solver''s own spec list.'
    writes:
    - operator/session-brief.py
    - operator/README.md
    - tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
    - tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
    - tests/test_285_us6_unreconciled_sessions_are_listed.py
    - tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US3
      disposition: merge_order
      reason: US3 filters the row sections by repository after US2's repository selection is merged.
    - path: operator/README.md
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US6
      disposition: merge_order
      reason: US6 adds the Repositories section after US2's file names are merged.
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US11
      disposition: merge_order
      reason: US11 replaces the skill command assertion after US2's file-name replacement is merged.
    open_questions: []
  US3:
    tests:
    - path: tests/test_286_us3_each_repository_sees_its_own_rows.py
      status: new
      disposition: add
      assertion: With rows scoped to ergane, plate-solver and none, plate-solver's queued row inserted with SQL, each repository's Open asks, Grants, Queued actions (by grant) and Work in progress list and count only its own, the unscoped ones in Ergane's; Unreconciled prompts lists only its own sessions; the other-repositories line names, in every brief but that repository's own, ergane's open-ask count with its unscoped asks included and each other active repository's, in slug order, leaves closed ones out, and is absent when none has one; session-hook.py with --repo plate-solver and cwd P records prompt, seen and session-end with --repo plate-solver and the session's scope, records nothing for a cwd of E or a slug with no active row, and with no --repo is 285's; its Stop reason is 285's text exactly, and an ask written with the session's --session and no --repo belongs to plate-solver; every run is in-process and as python3 -I -c source with an explicit environment and a fixed clock.
      decision: spec.md FR-012 and FR-013; docs/decisions.md D-099
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: queue_section still labels due rows through exactly one read-only connection.
      decision: spec.md FR-012
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: With no --repo the hook records, reminds and ends exactly as 285 left it, its Stop reason is 285's text, and its source still uses only literal SELECT reads on a mode=ro connection and writes only through the loaded rows.py's main.
      decision: spec.md FR-013
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: existing
      disposition: preserve
      assertion: With only unscoped rows every row section lists and counts what 285's did, each through one read-only connection.
      decision: spec.md FR-012
    - path: tests/test_285_us6_unreconciled_sessions_are_listed.py
      status: existing
      disposition: preserve
      assertion: With only unscoped sessions Unreconciled prompts lists what 285's did, and the overflow files carry the names US2 gave them.
      decision: spec.md FR-012
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: preserve
      assertion: With only unscoped rows and no other repository the row sections, the title lines fit_brief measures and the overflow files are as US2 left them, with no other-repositories line.
      decision: spec.md FR-012
    - path: tests/test_285_us5_stale_and_done_items_come_first.py
      status: existing
      disposition: preserve
      assertion: On its fixture databases, schema 1 with no repo_scope table and the current ROWS_SCHEMA with an empty one, every row is ergane's and the filtered asks, grants and work sections list, order and mark stale and done rows as 285's did.
      decision: spec.md FR-012
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: preserve
      assertion: With only unscoped rows the whole brief, its title and --sizes are as US2 left them, with no other-repositories line.
      decision: spec.md FR-012
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: main still lists the four row sections after Bounds and before Peer drops (trap 34), and with only unscoped rows each row section lists and counts what 285's did.
      decision: spec.md FR-012
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: main's Floor, Wake daemon and Bounds section calls keep their order (trap 34), and Ergane's Wake section is unchanged.
      decision: spec.md FR-012
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: main still holds its Wake daemon section call (trap 34), and the Turns line still follows the counts under the original title.
      decision: spec.md FR-012
    preserved_behavior:
    - The brief never writes operator.db.
    - tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py passes unedited.
    - session-hook.py writes only through the loaded rows.py and never exits 2.
    - 285's US2, US3 and US6 modules pass as US2 left them (traps 34 and 35).
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Once US6''s install has run for the Ergane checkout, in one Ergane session submit a prompt and see its prompts row and its session scoped to ergane. Once plate-solver is installed, which waits until spec 289 lands (The plate-solver move), in one plate-solver session submit a prompt and see its prompts row and session scope under plate-solver; record one ask with --session and see it in plate-solver''s brief and counted in Ergane''s other-repositories line.'
    writes:
    - operator/session-brief.py
    - operator/session-hook.py
    - tests/test_286_us3_each_repository_sees_its_own_rows.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/session-brief.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US4
      disposition: merge_order
      reason: US4 filters the Wake section and the due rule after US3's row filters are merged.
    - path: operator/session-hook.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US11
      disposition: merge_order
      reason: US11 gives the hook its no-checkout branch and printed commands after US3's --repo is merged.
    open_questions: []
  US4:
    tests:
    - path: tests/test_286_us4_the_wake_records_each_repository.py
      status: new
      disposition: add
      assertion: A wake database built from WAKE_SCHEMA_1_DDL with wakes and events migrates on the next open to version 2 with every events row and PRAGMA table_info column unchanged and target accepting a slug, and version 3 raises SchemaMismatch unchanged; with plate-solver active at a checkout whose origin is the https form, an epic whose target_repo origin is the scp form records target plate-solver, the operator checkout's origin records ergane, a closed repository's or one with no operator_repos row is counted as skipped_other, an origin two active checkouts share records unknown, and an unreadable origin is unknown; a deadline-class event records would as start a deadline turn whether its target is plate-solver, ergane or unknown, event() and WOULD being unchanged; with no operator_repos table every target and count is 280's; landing_tip_moved is ergane's; a queued row of a plate-solver grant, inserted with SQL because US1 refuses one under decision 9, waiting on an epic is due in turns.due_rows and the brief's pending_due on a plate-solver or unknown event and never on an ergane one or landing_tip_moved, and an ergane row is due on ergane and unknown events; each repository's Wake section lists and counts only its own and unknown events.
      decision: spec.md FR-014 to FR-016; docs/decisions.md D-099
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: replace
      assertion: test_the_first_wake_creates_the_database_and_the_schema_once asserts schema_version 2 and SCHEMA_VERSION 2 and writes 3 as the unknown version; its table set, its unchanged-sql-on-second-wake check and every other test are unchanged.
      decision: spec.md FR-014
    - path: tests/test_280_us2_a_change_becomes_an_event.py
      status: existing
      disposition: preserve
      assertion: Classification, targets, counts and recorded events are 280's when no operator_repos table exists.
      decision: spec.md FR-015
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: Ergane's Wake section is unchanged when every event is ergane's or unknown.
      decision: spec.md FR-016
    - path: tests/test_281_us1_asks_grants_and_work_are_rows.py
      status: existing
      disposition: preserve
      assertion: Tests that build the wake's tables from wake.SCHEMA and insert an ergane event still pass at wake schema 2.
      decision: spec.md FR-014
    - path: tests/test_281_us2_a_queued_action_is_claimed_once.py
      status: existing
      disposition: preserve
      assertion: A wake event built from wake.SCHEMA is claimed, reclaimed and finished as before.
      decision: spec.md FR-014
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Lanes, candidates, reaping and limits are as specs 282 and 287 left them for ergane events.
      decision: spec.md FR-016
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: Unscoped queued rows are due on ergane and unknown events exactly as before, and the ten unknown forms are never due.
      decision: spec.md FR-016
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: preserve
      assertion: wake_daemon on its wake_database fixture, whose events table has no target column, keeps its status lines, lists the newest events and counts every unlisted one, as US2 left the module.
      decision: spec.md FR-016
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: existing
      disposition: preserve
      assertion: queue_section, which calls the brief's pending_due, still labels and counts queued rows through one read-only connection, as US3 left it.
      decision: spec.md FR-016
    - path: tests/test_285_us5_stale_and_done_items_come_first.py
      status: existing
      disposition: preserve
      assertion: main, through queue_section and pending_due on a database with no wake tables, still orders and marks stale and done rows as US3 left it.
      decision: spec.md FR-016
    - path: tests/test_285_us6_unreconciled_sessions_are_listed.py
      status: existing
      disposition: preserve
      assertion: main, through queue_section and pending_due on a database with no wake tables, still lists unreconciled sessions as US3 left it.
      decision: spec.md FR-016
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: preserve
      assertion: queue_section and the whole brief, which reach pending_due, print as US3 left them.
      decision: spec.md FR-016
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: queue_section, which calls pending_due, keeps its holder, lease and expiry lines, and main's section calls keep their order (trap 34).
      decision: spec.md FR-016
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: The reap still reads is-active exit 4 as a unit no longer running, a turn with no result is killed, exit 1 still raises, and the wake service's start timeout and README sentence hold.
      decision: spec.md FR-016
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: A started turn's rendered turn.md, its 12 full commands and its settings are as spec 287 left them.
      decision: spec.md FR-016
    preserved_behavior:
    - The wake reads only and writes nothing but its database.
    - With no operator_repos table every wake result is 280's.
    - tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py and tests/test_286_us3_each_repository_sees_its_own_rows.py pass unedited.
    - An events table with no target column is filtered by nothing, as 285 reads it.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us4_the_wake_records_each_repository.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_281_us3_the_brief_reads_rows.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The wake''s timer is not installed on tharpebox, so no live wake database exists to migrate. Before installing it, redeploy the worker at or after US4''s merge, because an older deployed wake refuses a schema-2 database; after one wake, check with sqlite3 -readonly that schema_version is 2.'
    writes:
    - operator/wake.py
    - operator/turns.py
    - operator/session-brief.py
    - tests/test_286_us4_the_wake_records_each_repository.py
    - tests/test_280_us1_a_wake_records_the_floor.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/turns.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US5
      disposition: merge_order
      reason: US5 makes candidates, start_turn and reap repository-aware after US4's row_repo and due rule are merged.
    - path: operator/session-brief.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US11
      disposition: merge_order
      reason: US11 gives the brief its no-checkout branch and printed commands after US4's Wake section is merged.
    open_questions: []
  US5:
    tests:
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: new
      disposition: add
      assertion: With only the deadline lane switch on, a deadline event of ergane and one of active plate-solver each start a deadline turn in act_on's deadline pass, the plate-solver one on the same lane terms as 282 starts the ergane one, its turns row lane deadline, its systemd-run argv RuntimeMaxSec=600, its claim --lease-min 12 and its prompt opening with the Lane line naming deadline, and no usage is read; with the deadline and judgment switches on and an ordinary ergane turn running, or six ordinary turns started in the last hour, a plate-solver deadline event still starts its deadline turn with no usage read while a plate-solver node_failed event is held, its hold reason naming the running ordinary turn or the limit of 6 an hour; with judgment on and deadline off no plate-solver deadline event starts a turn; a closed repository's event and one whose slug has no operator_repos row are each held as not active; an ergane and a plate-solver escalation recorded by a wake more than 3600 seconds before and still in the latest stored snapshot each start a deadline turn with only deadline on, an ergane question recorded that long ago and still waiting starts an ordinary turn with judgment on and usage under the ceiling, none of them starts a turn once its subject is gone from the latest stored snapshot or once two turns not noted never started have run for it, and a node_failed event recorded more than 3600 seconds before starts no turn and is not held; no bounds are read before any turn and an unknown escalation goes to an ergane turn whose argv and rendered settings are what an ergane turn's are for that event, running in E with no ERGANE_OPERATOR_REPO, no Repository line and the brief run with --repo ergane; a turn for a plate-solver row inserted with SQL whose checkout holds a double quote renders settings whose allow and deny lists are the template's with only the values substituted; a plate-solver turn's settings allow Read of its checkout and run the brief with --repo plate-solver --checkout E, its unit runs in its checkout with ERGANE_OPERATOR_REPO=plate-solver, its prompt ends with the Repository line within 2,000 characters, and reaping copies its transcript from its checkout's Claude projects folder under HOME, read from the claimed event and named with every character outside A-Z, a-z and 0-9 replaced by -, so a checkout holding a dot is found, also after the repository is closed; an ergane turn's argv and prompt are as spec 287 left them; act.py with ERGANE_OPERATOR_REPO=plate-solver exits 1 on press, answer and run-row before any store read or runner call, defers a plate-solver escalation that offers RETRY, keeps 282's reason check, refuses to defer another repository's escalation, an escalation with no escalation_pending event and an id the store holds as neither an escalation nor a question, reads status, pending and show as before, writes its away-log lines with (plate-solver) after the id, and refuses a slug with no active row; unset, act.py is 282's except that run-row refuses a queued row of a plate-solver grant, inserted with SQL; a turn for such a row, inserted with SQL, runs in P and is reaped from P's folder through row_repo; run-row for an ergane row exits 1 with landed bounds unavailable and runs nothing when the landed bounds hold an unknown placeholder, a bare $, HOME empty, or ERGANE_OPS_DIR with HOME empty and ERGANE_OPS_DIR unset, in the body or only in a comment, and runs as 282's with ERGANE_OPS_DIR set, unset or empty and HOME set; act.py's and the brief's placeholder rules agree on every listed text; press and answer read no bounds file; turn.md holds the plan's two sentences word for word, compared with whitespace collapsed, as one paragraph between the ordinary-turn paragraph and the grant sentence, the first telling another repository's turn, a deadline turn included, to ask and defer, both naming the ask and defer commands by verb.
      decision: spec.md FR-017 to FR-019; docs/decisions.md D-099
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: replace
      assertion: rendered_settings fills tree, checkout, ops, repo and repo_checkout; test_the_template_renders_as_json expects Read of repo_checkout in place of Read of checkout; test_every_bash_rule_is_a_fixed_prefix_and_forbidden_tools_are_denied adds rows.py repo and close-repo to the denied set; test_only_the_brief_session_start_hook_and_three_placeholders_exist expects the five placeholders and the command python3 -I {tree}/operator/session-brief.py --repo {repo} --checkout {checkout}; every other test is as spec 287 left it, its prompt test's seven points and 287's phrases included.
      decision: spec.md FR-018; docs/decisions.md D-099
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: replace
      assertion: test_candidates_filter_targets_age_pending_and_finished_or_live_claims makes its old and fresh_boundary events node_failed needs_judgment events of ergane, recorded 3601 and 3600 seconds before, in place of escalations, and runs its last act with the deadline and judgment lanes in place of deadline alone, so it still proves the 3600-second window, which since 286 binds only a kind with no WAITING entry; the old event starts no turn and has no hold, and the last act starts exactly the unknown escalation's and fresh_boundary's turns; the test keeps its name with a one-line comment (trap 2), and every other line of it, the NOW, REPO, Rig, load and stamp names that 282 US4's and 287's two modules import, and every other test are as spec 287 left them, an ergane turn's systemd-run argv, its --append-system-prompt-file naming the turn's rendered turn.md, its prompt, rendered Read of the checkout and brief command ending with the checkout, the lanes, limits and reaping included.
      decision: spec.md FR-017 and FR-018; docs/decisions.md D-099
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: An ergane turn whose unit's is-active exits 4 is reaped as 287 reaps it, its transcript from the Ergane checkout's folder; exit 1 still raises and leaves the row running.
      decision: spec.md FR-018
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: An ergane turn's turn.md is still rendered with tree, checkout and ops alone and passed to --append-system-prompt-file; with the two new sentences and the two new denials its 12 full commands each match one allow rule and no deny rule, every Bash rule keeps the Bash(<prefix> *) shape, no act.py or rows.py verb is named outside a full command, and the template and its rendering with a 128-character tree path are at most 6000 characters.
      decision: spec.md FR-018 and FR-019
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: With ERGANE_OPERATOR_REPO unset, press, answer, defer, status and run-row read and refuse exactly as before.
      decision: spec.md FR-019
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: run-row's bound check, run-once marker and @landing_tip are unchanged for Ergane's rows.
      decision: spec.md FR-019
    preserved_behavior:
    - act_on's two passes, the lanes, the one ordinary turn, the hourly limits and the usage ceiling keep 282's code and are shared; an active repository's deadline-class event takes the deadline pass and lane exactly as an ergane one does, gated by the deadline lane switch alone, because candidates now yields it.
    - ordinary_hold is 282's and runs only for an ordinary candidate, so a wake with only the deadline switch on reads no usage, whatever repository its deadline events belong to, as test_282_us3's test_a_fresh_deadline_claims_then_starts_a_bounded_unit asserts for ergane.
    - An event of a kind with no WAITING entry stays a candidate only for FRESH_S after the wake that first recorded it, as 282 left it; claims, leases and MAX_TURNS_PER_CLAIM bound every event's turns as before.
    - act_on runs only after an ok wake (wake.py main), so the latest stored snapshot is the floor that wake read, as test_282_us3's test_main_records_the_same_wake_then_acts pins; rule B relies on it.
    - Every allow and deny rule of the template other than the two placeholder changes and two denials is unchanged.
    - start_turn's own render of turn.md, spec 287's, and its --append-system-prompt-file element are unchanged; only the settings' rendering moves inside the parsed template.
    - tests/test_286_us4_the_wake_records_each_repository.py passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us5_turns_run_in_their_repository.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_286_us4_the_wake_records_each_repository.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Lanes stay off until he enables them. No repository but ergane is installed before spec 289 lands (The plate-solver move), so this spec''s check of a real turn is Ergane''s: once a lane is on, read one real ergane turn''s folder and check that it ran in the Ergane checkout with no ERGANE_OPERATOR_REPO, and that its rendered settings run the brief with --repo ergane. The same check of a real plate-solver turn, that it ran in plate-solver''s checkout with ERGANE_OPERATOR_REPO set, follows plate-solver''s install after 289 lands, and checks what it did against what 289 allows.'
    writes:
    - operator/turns.py
    - operator/act.py
    - operator/turn-settings.json
    - operator/turn.md
    - tests/test_286_us5_turns_run_in_their_repository.py
    - tests/test_282_us2_a_turns_tools_are_closed.py
    - tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US6:
    tests:
    - path: tests/test_286_us6_ergane_operator_installs_a_repository.py
      status: new
      disposition: add
      assertion: Against a temporary target registered as plate-solver in the test's own registry, with a manifest on main and its own .gitignore, and a tools-checkout with an ergane.yaml declaring ergane-buildout as its landing branch, whose origin/ergane-buildout holds operator/rows.py, with git's global and system configuration isolated, a commit identity set and running_executable patched to a file named ergane under tmp_path and editable_source patched to None, installing the tools-checkout records ergane on ergane-buildout with --checkout naming it in all six commands, and a second clone installed as ergane is refused while the manifest records the first, as is a registry entry named ergane whose landing branch lacks operator/rows.py; installing the target then records plate-solver through the packaged rows.py, appends exactly the six groups with the plan's commands, each running that executable's operator run with --checkout naming the tools-checkout and ending || exit 1, each exiting 1 when run with sh -c against a stub ergane that exits 2, keeps every other key, entry and the file's mode, and writes a manifest with the executable, the Ergane checkout and each group's part and digest; with no ergane repository in the manifest the commands carry no --checkout and install prints the unavailable-sections line; each refusal cause, including an unregistered target whose landing branch lacks operator/rows.py, a relative path or a file not named ergane as the executable, a package with no operator scripts, a symlinked settings file and an operator group the manifest records neither as current nor as changed, exits 1 and changes no settings file, manifest or row; a second install with the same values writes nothing and appends no away-log line; another executable replaces only current groups and keeps a hand-edited one; entry_states calls a hand-deleted SessionStart part missing and a hand-edited one changed; nothing under .codex, .agents or HOME/.claude changes; with editable_source unpatched and importlib.metadata.distribution stubbed, the real editable_source returns None for no direct_url.json and for {"url":"file:///x","dir_info":{}} and the build's tree for this host's editable payload shape; with a fake build folder in resolve_layout().deployments_dir under the test's state home and deployments/current naming it, install run as the link's ergane with that build's editable payload installs and records that path, while an editable payload naming a checkout such as tmp_path/code/ergane run from its .venv/bin/ergane, the build's payload run from the build's own path, no link, or the link naming another build exits 1 naming deployments/current/tree/.venv/bin/ergane and changes nothing; a payload that is not editable installs from any absolute path; and a direct_url.json that is not a JSON object or no ergane-cli distribution exits 1; docs/cli/operator.md documents install, its six entries, refusals, manifest, the no-session rule and when a change reaches a host, operator/README.md has the Repositories section with the five sentences word for word, the change sentence naming the link, and its Turns section the plan's real-turn sentence word for word directly after the real-turn release check sentence and the plan's deadline-lane sentence word for word directly after the sentence on deadline turns' hard limit, and operator/STATELESS-DESIGN.md carries the plan's note word for word.
      decision: spec.md FR-020 to FR-022 and FR-032; docs/decisions.md D-099
    - path: tests/test_ergane_cli.py
      status: existing
      disposition: preserve
      assertion: Noun discovery, the bare listing and help still work with the operator noun present.
      decision: spec.md FR-020
    - path: tests/test_087_us2_skills_install.py
      status: existing
      disposition: preserve
      assertion: Skills install is unchanged, and the operator install writes nothing under the skill roots.
      decision: spec.md FR-020
    - path: tests/test_operator_instructions.py
      status: existing
      disposition: preserve
      assertion: CLAUDE.md still names only commands that resolve and paths that exist.
      decision: spec.md FR-022
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: The README's Rows sentences and example hold with the Repositories section added.
      decision: spec.md FR-022
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: The README sentences it asserts hold, its Turns phrases included, with the Repositories section, the real-turn sentence and the deadline-lane sentence added.
      decision: spec.md FR-022
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: The README sentences it asserts hold with the Repositories section added.
      decision: spec.md FR-022
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: existing
      disposition: preserve
      assertion: The README still says a wake is stopped after 90 seconds by TimeoutStartSec=90 and that a oneshot service ignores RuntimeMaxSec, with the Repositories section, the real-turn sentence and the deadline-lane sentence added.
      decision: spec.md FR-022
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: The README's Session hooks section, split at the next heading, still holds its sentences and its JSON example with the Repositories section added after it, and the Rows section still says schema 2.
      decision: spec.md FR-022
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: preserve
      assertion: The README's Hooking it up section and its three SessionStart entries, Session hooks before The brief's size, and that section's phrases hold with the Repositories section added.
      decision: spec.md FR-022
    preserved_behavior:
    - ergane init, ergane repo and ergane skills are unchanged.
    - No story writes a settings file on this host; install writes one only when an Operator runs it.
    - tests/test_286_us3_each_repository_sees_its_own_rows.py and tests/test_286_us10_the_operator_scripts_ship_in_the_package.py pass unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_286_us10_the_operator_scripts_ship_in_the_package.py tests/test_ergane_cli.py tests/test_087_us2_skills_install.py tests/test_operator_instructions.py tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word, once every story of this spec has landed and a deploy of a build that carries every story has pointed deployments/current at it (US12''s release step). With no Claude Code session open in the Ergane checkout: remove the six hand-written entries 285''s Operator step put in /home/tharpeboxadmin/code/ergane/.claude/settings.local.json, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane operator install /home/tharpeboxadmin/code/ergane --by <name>, then start a session there and check the three brief parts and the session hooks run, and that ergane operator status shows the executable present.'
      - 'release owner: Operator, on Bryan''s word, and only after spec 289 has landed (Bryan, 2026-12-12; until then plate-solver keeps its packet seat and the ergane-operator-handoff skill, and is not installed) and plate-solver''s operator/bounds.yaml has landed on its main through Bryan''s own pull request. With no session open in plate-solver, run the same install for /home/tharpeboxadmin/code/plate-solver, start a plate-solver session and check its brief and its bounds; then the plate-solver seat records its packet''s open asks, active grants and open work by hand with --repo plate-solver and their original --at times, never import-packet, renaming a colliding id with a ps_ prefix, from the packet, which is frozen and never written; then, in the same session and at once, retire the installed ergane-operator-handoff skill, kept only for plate-solver, in place of 285 US7''s release step that retires or rewrites it.'
    writes:
    - factory/cli/operator_hooks.py
    - factory/cli/nouns/operator.py
    - docs/cli/operator.md
    - operator/README.md
    - operator/STATELESS-DESIGN.md
    - tests/test_286_us6_ergane_operator_installs_a_repository.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us6-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/cli/operator_hooks.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US7
      disposition: merge_order
      reason: US7 adds uninstall, status and remove_entries after US6's manifest and entry_states are merged.
    - path: factory/cli/nouns/operator.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US7
      disposition: merge_order
      reason: US7 adds the uninstall and status verbs after US6's install is merged.
    - path: docs/cli/operator.md
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US7
      disposition: merge_order
      reason: US7 documents uninstall and status after US6's install page is merged.
    open_questions: []
  US7:
    tests:
    - path: tests/test_286_us7_operator_uninstall_and_status.py
      status: new
      disposition: add
      assertion: After installs made with US6's functions in the same isolated fixtures, uninstall closes plate-solver through the packaged rows.py before any write, removes current groups, keeps and names a hand-edited one, drops a hand-deleted SessionStart part from the manifest as missing, removes a file it created that is left empty, keeps the file's mode, and keeps only changed entries in the manifest, and a second uninstall has nothing to remove; uninstalling the tools-checkout removes its entries and leaves ergane active; a rows.py refusal other than closed or unknown stops it before any write; status prints each repository's slug, path, entry states, row state and recorded executable, present or missing, and writes nothing, and says no repository has hooks when there is no manifest; docs/cli/operator.md documents uninstall and status with the plan's sentence word for word.
      decision: spec.md FR-023 and FR-024; docs/decisions.md D-099
    - path: tests/test_ergane_cli.py
      status: existing
      disposition: preserve
      assertion: Noun discovery and help still work with the operator noun's three verbs.
      decision: spec.md FR-024
    preserved_behavior:
    - Install behaves as US6 left it.
    - tests/test_286_us6_ergane_operator_installs_a_repository.py passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us7_operator_uninstall_and_status.py tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_ergane_cli.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Once US12''s release step, at or after US7''s merge, has pointed deployments/current, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane operator status, never uv run ergane, which runs ~/code/ergane''s working tree whatever a fetch brings, and check each installed repository shows six current entries and an active row; never run uninstall without Bryan''s word.'
    writes:
    - factory/cli/operator_hooks.py
    - factory/cli/nouns/operator.py
    - docs/cli/operator.md
    - tests/test_286_us7_operator_uninstall_and_status.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us7-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/cli/operator_hooks.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US8
      disposition: merge_order
      reason: US8 adds the teardown survey and perform after US7's remove_entries is merged.
    open_questions: []
  US8:
    tests:
    - path: tests/test_286_us8_uninstall_removes_operator_hooks.py
      status: new
      disposition: add
      assertion: The step table holds eight steps with operator hook teardown directly before skill teardown; a real run against an isolated state home with two installed repositories, one hand-edited entry among them, removes every current group, keeps and names the edited one, names operator.db as kept and runs no rows.py; --check lists what it would remove and changes nothing; an unreadable manifest, or a recorded settings file that is a symlink or holds no JSON object, refuses the step naming it and no later step acts; with no manifest the step says nothing to do; --purge keeps the operator manifest that records the kept entry and names it as kept; docs/cli/uninstall.md lists the eight steps in order and the kept manifest.
      decision: spec.md FR-025 and FR-026; docs/decisions.md D-099
    - path: tests/test_teardown_owns_the_ordering.py
      status: existing
      disposition: replace
      assertion: test_the_step_table_declares_the_order_the_spec_does, test_teardown_performs_its_steps_in_the_declared_order, test_check_reaches_no_acting_half and test_a_step_with_nothing_to_do_says_so_by_name list eight steps with operator hook teardown before skill teardown and x/8 numbering, the last reading 5/8 operator hook teardown followed by nothing to do when there is no manifest; test_a_refused_step_stops_the_verb_and_names_what_was_done asserts teardown stopped at step 4 of 8 and test_dispatch_with_no_owner_is_a_refusal_not_a_skipped_step asserts teardown stopped at step 1 of 8, each with its step name unchanged; every other test is unchanged.
      decision: spec.md FR-025; docs/decisions.md D-099
    - path: tests/test_087_us4_skills_teardown.py
      status: existing
      disposition: replace
      assertion: test_wide_uninstall_purge_preserves_only_needed_skill_evidence and test_check_drives_real_skill_and_state_surveys_without_performs assert 6/8 skill teardown before 7/8 clear state; every other assertion is unchanged.
      decision: spec.md FR-025
    - path: tests/test_teardown_container_step.py
      status: existing
      disposition: replace
      assertion: test_the_engine_comes_down_before_the_units_and_before_the_state_goes asserts 3/8 stop the engine container and 4/8 stop and remove units, the engine and unit steps keeping their places before the inserted step; every other test is unchanged.
      decision: spec.md FR-025
    - path: tests/test_teardown_names_what_it_kept.py
      status: existing
      disposition: preserve
      assertion: The state home and the config are kept or purged as before when no operator manifest is retained.
      decision: spec.md FR-026
    preserved_behavior:
    - Every other teardown step, its order relative to the others and its refusals are unchanged.
    - operator.db is never touched by teardown.
    - A retained skill manifest is kept under --purge exactly as before.
    - tests/test_286_us7_operator_uninstall_and_status.py passes unedited.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us8_uninstall_removes_operator_hooks.py tests/test_teardown_owns_the_ordering.py tests/test_087_us4_skills_teardown.py tests/test_teardown_container_step.py tests/test_teardown_names_what_it_kept.py tests/test_286_us7_operator_uninstall_and_status.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Once US12''s release step, at or after US8''s merge, has pointed deployments/current, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane uninstall --check on tharpebox, never uv run ergane, which runs ~/code/ergane''s working tree whatever a fetch brings, and check that the operator hook step lists exactly the entries ergane operator status reports as current; never run teardown itself without Bryan''s word.'
    writes:
    - factory/cli/uninstall.py
    - factory/cli/operator_hooks.py
    - docs/cli/uninstall.md
    - tests/test_286_us8_uninstall_removes_operator_hooks.py
    - tests/test_teardown_owns_the_ordering.py
    - tests/test_087_us4_skills_teardown.py
    - tests/test_teardown_container_step.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us8-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US9:
    tests:
    - path: tests/test_286_us9_a_node_cannot_change_operator_bounds.py
      status: new
      disposition: add
      assertion: In temporary git repositories with an isolated git configuration, check_output refuses with passed false and one hygiene violation for operator/bounds.yaml, whose rule begins operator bounds and says a node never changes the file, when a worktree-scope or docs-scope diff adds, edits or deletes it, committed or uncommitted, with no dispatched_spec_dir and no frozen_files, and in a repository whose manifest lands on main; operator/repos/x/bounds.yaml, docs/operator/bounds.yaml and operator/bounds.yaml.example are not refused by it; a read-scope node records no bounds violation; a diff touching a dispatched spec's plan.md and operator/bounds.yaml records both violations; a committed git mv of operator/bounds.yaml to operator/old-bounds.yaml is refused through the rule's own --no-renames read though _changed_paths lists only the new path, a committed rename onto the path and an uncommitted rename either way are refused, and a failed read of the rule's diff, stubbed through _git, raises WorktreeMissingError and records no violation.
      decision: spec.md FR-027; docs/decisions.md D-099
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: Every hygiene, size and artifact verdict is unchanged for diffs that do not touch operator/bounds.yaml.
      decision: spec.md FR-027
    - path: tests/test_272_us5_contract_files_are_frozen.py
      status: existing
      disposition: preserve
      assertion: The frozen-contract refusal and its rule text are unchanged.
      decision: spec.md FR-027
    preserved_behavior:
    - check_output's signature, callers and every other violation are unchanged.
    - A read-scope node's check reads no hygiene rule, as before.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us9_a_node_cannot_change_operator_bounds.py tests/test_diffcheck.py tests/test_272_us5_contract_files_are_frozen.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word. Redeploy the worker at or after US9''s merge commit, because the diff check runs in the deployed worker; until then no node diff is refused for touching operator/bounds.yaml.'
    writes:
    - factory/verify/diffcheck.py
    - tests/test_286_us9_a_node_cannot_change_operator_bounds.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us9-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US10:
    tests:
    - path: tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
      status: new
      disposition: add
      assertion: pyproject.toml's wheel force-include maps operator/rows.py, operator/session-brief.py and operator/session-hook.py to factory/operator-scripts/, its sdist include names the same three files, and neither names operator/bounds.yaml; one wheel built from a git checkout-index copy holds the three under factory/operator-scripts/ and no bounds.yaml; operator_scripts_root finds factory/operator-scripts in a fake installed layout and operator/ beside the package in the editable layout, and names both paths when neither exists; ergane operator run rows runs sys.executable -I -c with that file's source and the given arguments, passes stdin through, sets ERGANE_OPERATOR_EXE to the patched running executable and exits with the script's status, and exits 1 for another script name and for a package with no scripts; run session-hook adds the packaged rows.py as --rows-file only when none is given; docs/cli/operator.md and docs/cli/README.md document run, the first with the plan's sentence word for word.
      decision: spec.md FR-028 and FR-029; docs/decisions.md D-099
    - path: tests/test_ergane_cli.py
      status: existing
      disposition: preserve
      assertion: Noun discovery, the bare listing and help still work with the operator noun present.
      decision: spec.md FR-029
    - path: tests/test_installed_layout.py
      status: existing
      disposition: preserve
      assertion: The persona registry still ships inside the package and no build residue is packaged.
      decision: spec.md FR-028
    - path: tests/test_release_path.py
      status: existing
      disposition: preserve
      assertion: The release wheel still builds from the tree with its force-includes.
      decision: spec.md FR-028
    preserved_behavior:
    - No operator/ script changes; the wake, the turns and act.py still run from the deployed worker's tree, and nothing else under operator/ is packaged.
    - Every other noun and the CLI's discovery are unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us10_the_operator_scripts_ship_in_the_package.py tests/test_ergane_cli.py tests/test_installed_layout.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After the fetch that brings US10, build a wheel in a scratch folder and list factory/operator-scripts/ in it. Once US12''s release step, at or after US10''s merge, has pointed deployments/current, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane operator run rows --help and check it prints rows.py''s help.'
    writes:
    - pyproject.toml
    - factory/cli/operator_run.py
    - factory/cli/nouns/operator.py
    - docs/cli/operator.md
    - docs/cli/README.md
    - tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us10-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/cli/nouns/operator.py
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US6
      disposition: merge_order
      reason: US6 adds install to the noun US10 declares.
    - path: docs/cli/operator.md
      other_spec: 286-the-operator-serves-every-repository-ergane-builds
      other_story: US6
      disposition: merge_order
      reason: US6 documents install on the page US10 creates.
    open_questions: []
  US11:
    tests:
    - path: tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
      status: new
      disposition: add
      assertion: The brief with no --checkout and --repo plate-solver, or --repo-dir naming a folder in P, shows the Floor's worker, escalation and workflow lines, Findings and Specs as unavailable, builds every other section from P and operator.db, and runs no env script and no uv; with --repo ergane, --repo-dir falling back to ergane, or neither option it exits 2 as 285 left it; the hook with no --checkout and --repo plate-solver records the prompt, the stop and the end through its --rows-file; with ERGANE_OPERATOR_EXE set every --sizes command in the brief's notices names the executable's operator run session-brief, with --checkout only when the run had one, and the Stop reason's rows command names its operator run rows with no --checkout, with it unset and a checkout each is 285's text with US2's --repo, also from fit_brief called without main with HAS_CHECKOUT at its default, and with it unset and no checkout (checkout_from returned none; for the hook, no --checkout) each names ergane operator run with no cd; the skill runs ergane operator run session-brief with ${ERGANE_OPERATOR_CHECKOUT:+--checkout ...}, --repo-dir and --sizes, and carries the plan's four sentences word for word (the PATH sentence, the --checkout sentence in place of 285's /path/to/ergane one, and the two sentences describing the new command in place of 285's intro line and guard sentence, neither of which remains); every run is in-process with stubbed sources, a recording runner and a fixed clock.
      decision: spec.md FR-011, FR-030 and FR-031; docs/decisions.md D-099
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The landed copy run with no --checkout and no --repo still exits 2 naming --checkout, and the bounds file still parses with every section.
      decision: spec.md FR-030
    - path: tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
      status: existing
      disposition: replace
      assertion: test_skill_names_the_guarded_provider_neutral_command_and_output_contract asserts the skill carries US11's command, through a constant of its own, and the phrases of US11's --checkout sentence in place of replace /path/to/ergane with the operator checkout and When it is not set; the module's COMMAND constant, the README assertion that uses it, the failed git show run and every other assertion are unchanged.
      decision: spec.md FR-011; docs/decisions.md D-099
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: With ERGANE_OPERATOR_EXE unset and --checkout given, the Stop reason is 285's text, cd and git show included, and the hook's source keeps the shape it reads.
      decision: spec.md FR-031
    - path: tests/test_285_us4_the_brief_fits_the_hook_and_warns.py
      status: existing
      disposition: preserve
      assertion: With ERGANE_OPERATOR_EXE unset and a checkout, or HAS_CHECKOUT at its default where the test calls fit_brief without main, every notice's --sizes command is 285's, ending --sizes < /dev/null.
      decision: spec.md FR-031
    - path: tests/test_285_us3_every_open_row_has_one_line.py
      status: existing
      disposition: preserve
      assertion: With --checkout given, membership, the row sections and the live summaries are as US2 and US3 left them, in a namespace that sets only CHECKOUT.
      decision: spec.md FR-030
    - path: tests/test_285_us5_stale_and_done_items_come_first.py
      status: existing
      disposition: preserve
      assertion: With --checkout given, done checks for ergane rows read as 285 left them, through a run stub that takes no cwd keyword.
      decision: spec.md FR-030
    - path: tests/test_285_us6_unreconciled_sessions_are_listed.py
      status: existing
      disposition: preserve
      assertion: With --checkout given and ERGANE_OPERATOR_EXE unset, the hook records and the Unreconciled prompts section lists sessions as US2 and US3 left them.
      decision: spec.md FR-031
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: preserve
      assertion: main's section calls keep their order (trap 34), and the landed source still builds the row sections with no file.
      decision: spec.md FR-030
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: preserve
      assertion: main's Floor, Wake daemon and Bounds section calls keep their order (trap 34), and the Wake section takes no path from the file.
      decision: spec.md FR-030
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: main still holds its Wake daemon section call (trap 34), and the Turns line still follows the counts.
      decision: spec.md FR-030
    preserved_behavior:
    - With ERGANE_OPERATOR_EXE unset and a checkout, the brief and the hook print and do exactly what US2 to US4 left them doing.
    - tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py, tests/test_286_us3_each_repository_sees_its_own_rows.py and tests/test_286_us4_the_wake_records_each_repository.py pass unedited.
    - 285's US7 module changes only in the skill assertions the plan lists under Spec 285's test modules, and its brief and hook modules pass as US2 to US4 left them.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py tests/test_operator_bounds.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_286_us4_the_wake_records_each_repository.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After the fetch that brings US11, and once US12''s release step, at or after US11''s merge, has pointed deployments/current, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane operator run session-brief --checkout /home/tharpeboxadmin/code/ergane --sizes and check it prints the Ergane brief, and the same with --repo plate-solver and no --checkout once plate-solver is installed, which waits until spec 289 lands (The plate-solver move).'
    writes:
    - operator/session-brief.py
    - operator/session-hook.py
    - operator/skills/ergane-brief/SKILL.md
    - tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
    - tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us11-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US12:
    tests:
    - path: tests/test_286_us12_a_deploy_keeps_a_current_link.py
      status: new
      disposition: add
      assertion: With tests/test_worker_deploy.py's fake host, fake Temporal deployment directory and layout fixture, imported and not edited, a deploy whose version registers leaves deployments/current a symlink whose target is the relative build id, pointed after set-current and before the tail's sweep, and InstallLayout.current_ergane is deployments/current/tree/.venv/bin/ergane; deploying the already-current revision again keeps the link naming it, and makes one where none was; a version that never registers, or whose set-current is refused, leaves the link absent or naming the previous build; a deployments/current that is a real folder makes the deploy exit 1 naming the link and saying to move it aside, while the version stays current and no .current.* entry is left; with the link naming D, Temporal's current R, and D and O drained with no open work, reapable and a sweep take O only, and with no link reapable returns today's result; deployed_instances names two build folders' instances and not the link; no assertion reads a mode; and docs/cli/worker.md carries the plan's sentence word for word.
      decision: spec.md FR-033 and FR-034; docs/decisions.md D-099
    - path: tests/test_worker_deploy.py
      status: existing
      disposition: preserve
      assertion: Every deploy, refusal, convergence, report and tail-sweep test passes unedited, and each refusal still leaves no deployments folder.
      decision: spec.md FR-033
    - path: tests/test_worker_reap.py
      status: existing
      disposition: preserve
      assertion: reapable called without linked, and every sweep and reap result, are unchanged.
      decision: spec.md FR-034
    - path: tests/test_the_unversioned_unit_retires.py
      status: existing
      disposition: preserve
      assertion: Teardown disables every deployed instance, and none on a host that never deployed.
      decision: spec.md FR-034
    - path: tests/test_supervision_units.py
      status: existing
      disposition: preserve
      assertion: The layout's roots and every generated unit are unchanged.
      decision: spec.md FR-034
    - path: tests/test_codex_gateway_setup_docs.py
      status: existing
      disposition: preserve
      assertion: Every link in docs/cli/worker.md still resolves.
      decision: spec.md FR-034
    preserved_behavior:
    - ergane worker deploy's refusals, registration wait, report and lock are unchanged, and a refusal still moves nothing.
    - operator/wake-current.sh still builds the wake's tree from Temporal's current version.
    - _reap, _remove_checkout and sweep are unchanged and never remove the link.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us12_a_deploy_keeps_a_current_link.py tests/test_worker_deploy.py tests/test_worker_reap.py tests/test_the_unversioned_unit_retires.py tests/test_supervision_units.py tests/test_codex_gateway_setup_docs.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s word, after US12 has landed. A deploy runs the code of the ergane that runs it, and the Operator deploys with the current worker''s CLI, so the deploy that makes a build B carrying US12 current makes no link (trap 30). Once B is current, run /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/<B>/tree/.venv/bin/ergane worker deploy <B''s full sha>, which only points the link, and from then on run every deploy through /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane, never the current worker''s CLI, which after a manual rollback may predate US12; then check that ls -l /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current names B and that /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/current/tree/.venv/bin/ergane --help runs. While any hooks run through the link, keep /home/tharpeboxadmin/code/ergane at or after US12, because the probe''s sweep runs its code and only code carrying US12 spares the linked build after a manual rollback.'
    writes:
    - factory/supervision/deploy.py
    - factory/supervision/units.py
    - docs/cli/worker.md
    - tests/test_286_us12_a_deploy_keeps_a_current_link.py
    - specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/us12-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
