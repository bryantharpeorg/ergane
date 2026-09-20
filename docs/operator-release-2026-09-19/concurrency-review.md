# 0.7 concurrency and interface review

The operator accepted splitting specs where it improves real parallelism (D47).
The release retains 10 feature areas, all 58 stories, all 239 acceptance scenarios
and all 346 tasks. Seventeen new spec numbers, 201–217, isolate existing work;
they do not add features. Spec 200 remains deferred. New spec-local story numbers
and every original identity are recorded in [story-allocation.md](story-allocation.md).
These were unlanded planning stories; no landed identifier was reassigned.

## Why the former whole-feature chain was too restrictive

| Independent producer | Later consumer / integration | Boundary retained |
| --- | --- | --- |
| 198 refinement and 201 runtime receipts | 195 actual launch checks | Different source owners; both roots can begin. |
| 202 batch records/observation, 205 context/Hindsight, 209 review candidate/transport, 217 qualification inputs | Their later feature consumers | They need 201's bindings, not a fully implemented supervisor/recovery stack. |
| 204 bounded event journal and native capture | 124 workflow events and isolated webhooks | 204 consumes the actual observation record interface; 124 waits for the real host workflow. |
| 206 native ownership and terminal consumption | 192 native bindings, retention pause and child delegation | One actual owner exists before either terminal consumption or native consumers are connected. |
| 207 progress projection, rules and uncertainty clock | 193 live detector integration | Rules and clock each consume the projection's closed types; the clock does not import or modify rule implementation. |
| 208 policy and shared holds | 210 factory recovery; 211 exact channel replies | The retained-review data contract comes from 209. Recovery starts dark until final runtime integration. |
| 212 qualified provider status | 213 bounded interpretation; 197 outage switching | 213 checks real eligibility/holds and rejects unavailable launch; it does not depend on later sticky switching implementation. |
| 210 recovery and 193 detector integration | 214 factual answers and guidance | Shared adapter/workflow writes are ordered 210 before 193; 214 joins actual detection, evidence and reply producers. |
| 215 Operator-agent recovery and 214 guidance/answers | 196 final host recovery integration | Both complete before registration/activation; no second owner. |
| 194 pending review caller integration | 216 review controls and activation | 194 extends already registered verifier activities. Only 216 adds any required worker registration after 196's worker changes. |
| 217 frozen evidence packet | 199 final qualification consumers | Preparation can land early; real combined case/pilot evaluation waits for every implementation package. |

All former within-spec merged prerequisites remain in local graphs or become
whole-spec landed prerequisites, except the deliberate 207 clock/rule separation.
No synthetic fixture is treated as an implemented production consumer. Foundation
packages own actual modules and test their real API; integration stories then
prove the assembled callers. Contracts can describe future composition without
importing or activating an absent implementation.

## Shared writers and real capacity

The actual task-aware deriver adds no hidden contention edges. A cross-package
check of declared runtime/document write paths and directory prefixes reports
no unordered shared writers. The semantic review also retains the manifest,
worker, workflow, native owner, verifier store and decision-channel ordering.
Path matching supplements this review; recheck any new shared file before dispatch.

The manifest inspected in the planning tree declares two active epics and two
nodes per epic. The handoff must verify those actual installed limits and provider
constraints. A started epic occupies its slot through its final story landing;
waiting or review work cannot manufacture another epic slot in this schedule.
The roadmap remains the sole factory scheduler, and no runtime setting was changed.

## Timeline model and practical estimate

The validated longest-path-priority schedule uses 28 equal-duration story rounds
at two active epics × two stories each, versus 47 in the earlier serial package:
40.4% fewer modeled rounds. It respects every merged dependency, uses every story
once and stays within both capacity limits. The dependency-only lower bound is
27 rounds; 28 is a feasible schedule, not a proved global optimum.

24 of 28 rounds have multiple epics working. Builder counts are: four rounds
with one builder, 20 with two, two with three, and two with four. At three active
epics and two stories each the schedule reaches 27. At one epic and two stories,
the finer packaging takes 52 rounds; using only one epic slot loses the benefit.

Budget **25–35% less elapsed build time**. This is engineering judgment, not a
measured throughput claim. Unequal story lengths, review waits, rework, merge
queue latency, provider contention and approved worker refreshes can reduce the
savings. Four builders are a ceiling, not a promise of four continuously active
builders. If the old plan took 10 days, the budget comparison is 6.5–7.5 days;
that example does not predict this release's start or finish date.

## Landing and activation

201/195 receipt support and 209 review storage/transport may land disabled.
162/124 establish host and event integration.206/192 establish the real native
owner and capabilities.207/193 provide qualified evidence.208 owns the prospective
standards amendment and hold policy; current standards remain unchanged during
planning.210/211/212/213/214/215 and197 fill in the guarded consumers.196 joins
and registers the completed recovery/interpretation stack.194 implements all
pending-review callers;216 joins those callers with196 and195 and activates the
new required-review dispatch contract only on compatible workers/readers.
199 evaluates the completed system and separately authorized pilot.

Every worker refresh still requires the operator's approval, including an idle
floor. Do not change imported factory code during an attempt. Preserve legacy
payload replay, independent holds, exact candidate/evidence identity, frozen
builder/judge routes and all D01–D46 behavior. The monitor handoff is a prepared
launch prompt; creating this plan has not started that monitor or the release.
