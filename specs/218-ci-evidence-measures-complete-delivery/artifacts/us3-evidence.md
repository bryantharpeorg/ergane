# US3 evidence

Revision: `8dc87038731e31461eba969c761f33a94554105f`  
Tree: `0ceaa44b62cccd348715e4e9b2d9904ba2da34e6`

The validator corpus enumerated at `HEAD` contains **206** direct
`specs/<dir>/spec.md` members.  The committed scenario-1 test profiles that
actual corpus in a subprocess, asserts that fresh enumeration equals the
206-member list, and captures the actual `git rev-parse HEAD` value as
checkout/source identity.  The run also observes `_check_frontmatter` and
`read_roadmap` 206 times each.

## Commands and exact bounded output

- Final focused command:
  `uv run pytest -q tests/test_218_profile_validator.py tests/test_089_validate_checks_fixes.py tests/test_102_unprovable_criteria.py tests/test_133_us4_corpus_parity.py`
  - Output: `23 passed, 9 warnings in 415.29s (0:06:55)`; exit `0`.
  - The 131.39s scenario-1 call is the committed full-corpus profile.
  - Slowest preserved controls: 110.78s/102 corpus, 110.06s/133 parity,
    62.24s/089 fixes.
- Declared handoff gate: `uv run pytest -q`
  - Output: `7464 passed, 58 skipped, 21 warnings in 989.76s (0:16:29)`;
    exit `0`.
- Declared independent pipeline: `declared_pipeline` remains mandatory and is
  outside this node.

The focused run and full handoff gate were both green.  Full raw output stays
outside the judged diff; only the terminal summary is retained here.
The four new US3 files total 47,769 bytes, below the 64 KiB story diff bound.

## Contract evidence

- The committed scenario-1 test runs the real validator over all 206 direct
  `specs/<dir>/spec.md` members.  Its export names `_check_frontmatter` and
  `read_roadmap` with 206 calls, cumulative/primed calls and positive cumulative
  times; the actual corpus size and member list are asserted.
- Corpus enumeration is fresh; the scenario-2 test includes an unchanged
  repetition and a newly minted member.
- Raw `Path.read_text` cost and YAML `safe_load` cost are separate counters and
  separate monotonic cost totals.
- The profile binds command argv, revision, target/specs roots, repository and
  run identity, unavailable fields, Python/platform/environment identity and
  source hashes.
- Process durations use `time.perf_counter`; UTC timestamps are cross-process
  identity only and never test durations.
- Phase outcome pass/fail counts count refusing members, not refusal messages, so
  every unconditional checked layer remains bounded by 206.  Conditional skipped
  layers remain visible with their reasons.
- The baseline report requires five authentic hosted observations with exact
  profile hashes and delivery identity matches, a sealed delivery cohort, and
  candidate observations.  It reports all outcomes, median/range, queue
  intervals, unknown intervals, retries/rebuild count and one-time cost
  separately.
- The report keeps `measured_savings` unset, labels the 30--40 minute estimate
  not measured, and forbids a savings claim from fixture evidence.

## Source artifact hashes

```text
71eacd999dea78f4ff73d30d9205e90ccfb4e16738e03b30b3aba404e0ebbdfd  docs/ci/measurement.md
b36f1ebb3c3f703ae77e448bdac843380c636e2ae474fc37eccd099b24303ca5  scripts/ci_evidence/profile_validator.py
2f0894ef65121634dcdd87c79110b13300d86073f1d7be1c6b2f4d3ea0fd5649  tests/test_218_profile_validator.py
```

Future Operator qualification still requires the selected actual revision and
authentic hosted observations.  This evidence does not grant landing,
activation, optimization selection or publication authority.
