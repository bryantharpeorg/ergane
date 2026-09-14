# Tasks: a revision selects only its own launches

For spec 188, read the whole trio and the named standards document before implementation. Work
test-first. Do not change stored schemas, mutate retained evidence, widen packet
export, or add a new dependency.

## Phase 1: User Story 1 — A requested revision excludes other executions

- [ ] T001 [US1] (US1-S1, US1-S2) Add a failing public-function regression using a real temporary
      journal with at least three launches sharing exact target/epic/node but
      carrying distinct outcomes and per-invocation tested revisions. Prove the
      pre-fix reader returns launches outside the requested revision.
- [ ] T002 [US1] (US1-S3) Extend the regression so two launches legitimately matching by
      the existing outcome/evaluation paths are returned in journal order and
      `latest_launch` is the last filtered launch; another invocation's
      evaluation must not select its neighbor.
- [ ] T003 [US1] (US1-S4, US1-S5) Exercise the real `attestation show --revision` parser/handler and
      assert exact invocation identities, typed absent-revision refusal,
      unchanged no-revision ambiguity, and byte-identical journal contents before
      and after the read.
- [ ] T004 [US1] In `show_subject`, select one launch sequence from the already
      filtered `selected` list when a revision is present and from
      `selected_launches` otherwise; serialize and derive `latest_launch` only
      from that sequence. Preserve the existing matching predicate.
- [ ] T005 [US1] Run the new controls, existing 181-US4 target-isolation controls,
      attestation CLI/archive tests, and the full 134/167/181 focused matrix.
      Commit compact real red/green evidence without live journal contents or
      private paths.
- [ ] T006 [US1] Run the declared full gate, confirm the complete judge input is
      below 65,536 bytes, and retain exact gate/judge evidence for normal queue
      landing and operator post-landing qualification.

## Operator release qualification after landing

- [ ] T007 Repeat the retained 181/US4 `show --revision` probe at exact landed
      source; independently count matching invocation IDs and confirm no other
      execution is returned before resolving the finding or attesting spec 167.
