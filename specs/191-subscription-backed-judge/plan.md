# Plan: subscription-backed independent judge

Keep the existing `run_judge` interface and add one explicit backend behind its
completion seam. Reuse `build_prompt`, `parse_verdict`, contradiction handling
and the scoring journal; do not write a second judge or call it a gateway model.

1. Prove a failing end-to-end library test with a real synthetic Codex process.
2. Add bounded Codex scoring with a constructed environment, ChatGPT-only login,
   disabled tools, isolated working directory, strict JSONL completion checks,
   output bounds and cancellation cleanup. Use only stdlib dependencies.
3. Freeze judge reasoning/timeout in persona resolution, route native workflow
   scoring and keyless attribution explicitly, and version new workflow commands.
4. Test refusal paths, criteria completeness, no-key behavior, activity evidence,
   gateway compatibility and workflow dispatch. Run the full declared test gate.
5. Review both standards and specification against base80cad368b389e5013dd2d3743b65283ad64621a0.
   Land through the normal Ergane queue before the idle worker is upgraded.

## Traps

- Changing `judge.agent` alone does not affect the current HTTP-only scorer.
- A CLI login probe is not a code review and a process exit0 is not a verdict.
- No raw CLI stderr, reasoning transcript or credential file enters evidence.
- Subscription UNAVAILABLE must not inherit the old gates-only PASS behavior.
- Codex 0.154's exact pre-turn disabled-Code-Mode-host notice reports the
  intentional tool denial. Recognize only that exact startup notice, never an
  arbitrary error or a mid-turn tool event. Do not enable tools to silence it.
- A fixed feature-denial list is not proof for an arbitrary model. Require the
  selected bundled model to expose only Code Mode, keep its host disabled, and
  refuse unsupported model/effort pairs before the scoring turn.
- A cancellable subprocess is insufficient if Temporal cannot deliver the
  cancellation. Heartbeat the native activity, set its workflow timeout, and
  prove the real epic kill path reaps the scorer.
- Existing private execution/landing policy is not permission to widen builders.
- The live worker is untouched until exact candidate tests/review/landing pass;
  recheck that no attempts run before any supported deployment transition.
