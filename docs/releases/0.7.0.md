# Ergane 0.7.0

Ergane 0.7.0 is the first release from 0.6.0. It is a speed and stability
release: the required `test` check now runs in parallel across eight balanced
hosted partitions, and sandboxed builder and gate processes keep their temporary
files on private disk instead of RAM.

## Upgrade

If you installed the published package, upgrade in place:

```bash
uv tool upgrade ergane-cli
```

For a new installation, follow [operator setup](../getting-started.md) and the
[installation reference](../cli/install.md).

## What changed since 0.6.0

- **Parallel CI.** The required `test` check runs every collected test exactly
  once across eight hosted partitions. Each partition proves complete execution,
  and an aggregate step checks the whole set (218–221, 234, 236–238).
  Planning-only pull requests take a short planning lane instead of the full suite
  (228, 229), and the required check records the opened pull request's identity
  and keeps failure evidence (230).
- **Balanced shards.** The heaviest test modules are scheduled per test rather
  than as whole files. Hosted timing hints are regenerated from a real run by a
  documented command. On the run it was measured against, the slowest partition
  took 27.5 minutes; the balanced plan predicts about 12.3. The first two
  push runs after it landed took 15.1 and 16.4 minutes end to end, against
  21.6 and 31.2 just before (251).
- **Sandbox temp on private disk.** Bubblewrap builder and gate sandboxes put
  `/tmp` on private, owned disk storage with a defined cleanup lifecycle, instead
  of a tmpfs held in RAM (235).
- **Faster local gate.** The factory's local handoff gate runs on a reviewed
  per-host profile (`local-4`, `local-8` or `local-12`, chosen with
  `ERGANE_LOCAL_PROFILE`) and packs its lanes by hosted timings. At `local-12` on
  a 20-core host it passed in about 9.6 minutes, against 29 to 40 minutes at
  `local-4` (253).
- **Verification evidence.** Validator optimizations keep evidence fresh (219),
  delta preflight keeps refinement coverage complete (223), and delivery
  accounting keeps timing and cost (224).
- **Runtime and operator foundations.** Builder and scorer readiness checks
  (195), refinement that reconciles instructions, tests and shared ownership
  (198), reusable runtime bindings and readiness evidence (201), durable batch
  records and quiet observation (202), and scoped context storage (205).
- **Fixes.** Findings notes accept benign task names while still refusing
  credential tokens (240). `ergane build status` reads are bounded, and transport
  failures are reported instead of hanging (246).

## Deferred to 0.8

The two-week stability plan becomes the 0.8 plan. Generated CI activation (233),
the remaining recovery-pilot admission work (239) and the 0.7 qualification
programme (222) are deferred (D-069).

## Support boundary

Docker/container support is not included in 0.7.0. No 0.7.0 GHCR image or
Compose release asset is published. Docker/container operation is not qualified.
Deferred specs 178 and 179 own container repair and lifecycle qualification for a
future release.
