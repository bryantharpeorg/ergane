# Selected repair and evidence gate

Selected during refinement at remote buildout
`6f6ce13150e91f921eff953bc37226275b829e0e`: bounded reuse of successfully
parsed plain frontmatter mappings, **after fresh enumeration and current byte
reads**, inside the existing `_parse_frontmatter` path. No roadmap, finding,
exception, source file, layer result or validation verdict is cached.

The bounded source probe in
`../../docs/ci-q07-refinement-2026-09-22/evidence/frontmatter-probe.json`
reconstructed the complete pinned 201-spec corpus in a disposable directory and
ran five `_check_frontmatter` operations, without a suite or hosted run.
It recorded 1,005 `_parse_frontmatter` / `yaml.safe_load` calls: 3.382 seconds
cumulative out of 3.492 seconds total; file reads accounted for about 0.016
seconds in the outer read_text frame. Nested pstats frames overlap and must
not be summed. This supports the narrow parsing seam. It is a refinement probe,
not CI-A qualification, an unprofiled performance baseline or a delivery claim.

## Implementation seam

- `factory/roadmap/models.py:261` — `_parse_frontmatter`: reuse only successful
  plain mappings with string keys and scalar/string-list values compatible with
  the existing frontmatter schema. Other mappings, unsupported structures and
  parse exceptions take the original parser every time. Keep path-specific
  diagnostics outside reusable data and preserve dictionary/list ordering.
- `factory/roadmap/models.py:297` — `_shape_entry`: still run for every current
  spec; do not cache its path-bearing entries or findings.
- `factory/roadmap/models.py:375` — `_cross_validate`: still run against each
  freshly assembled whole corpus, retaining dangling/cycle checks and order.
- `factory/spec/layers.py:121` — `_check_frontmatter`: preserve every invocation,
  selected-spec error attribution and OSError handling. It needs no behavior
  change; a small adapter change is allowed only if proved necessary by tests.

Use a private bounded cache of at most 1,024 entries and at most 8 MiB retained
UTF-8 key/value payload. Bypass caching a block over 64 KiB or non-plain value
structure; do not reject input that the old parser accepts. Key current full
frontmatter bytes, declared corpus namespace and parser semantics. Preserve
mutable-result isolation by reconstruction/copying; cache hits must not expose
stored dicts/lists. Eviction may change performance only. Keep fresh entire-file
reads so body changes reach every other layer.

Preserve existing monkeypatch seams and uncached reference execution. A replaced
reader/parser/loader or altered loader semantics must take fresh behavior, not
reuse prior parsed data. Test loader replacement and mutation, concurrent calls,
same-size/restored-mtime edits, valid-to-invalid changes, cross-root identity,
mutable-return isolation and corpus add/remove/rename. Never bind a captured
function in a way that defeats existing patch controls. No persisted cache or
new package is needed. Exact old/new diagnostics, errors and call order outside
the private pure parser optimization remain the acceptance contract.

## Required CI-A evidence before dispatch

CI-A must land and provide its complete attributable profile and baseline packet.
The Operator checks that this selected seam remains supported at the dispatch
revision and binds the packet hash in dispatch provenance. That is an explicit
prerequisite, not permission to omit CI-A because this small probe exists.
No product choice is unresolved. If actual prerequisites invalidate the seam or
show no useful benefit, hold dispatch and re-refine the unstarted work; never
change an already-compiled epic or widen the repair to unrelated layers.

## Accepted CI-A binding — 2026-09-24

The Operator accepted CI-A at exact attested buildout
`b9f0438194d86842f4477c1a6a326b62b24d0e34`; 218-US3 landed as
`576caee00dc32d4092f06de3105379cddf532126`. Its committed evidence artifact
has SHA-256 `6393667eecde51b3da01efe0628be014ea4002582cff324f3e652237784beee6`.
Three sequential full-corpus profiles at that exact buildout used the same
206-member corpus digest
`14ba00d47368c91287240b9a7252bc6e6dd8c724ef47418367273280bb377e3d`.

| Profile SHA-256 | Raw reads | YAML parses | Raw-read seconds | YAML-parse seconds | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| `86a0fc7347a5ef20c44919d134158f6e706954e10294d73663d986cfece5662c` | 48,247 | 43,633 | 0.924 | 152.910 | 177.889 |
| `e4865090496e420c02414a461fa6c4749d529a342885599ddc4f3e0bd54ad296` | 48,247 | 43,633 | 0.948 | 149.602 | 174.506 |
| `ada8169712a33fd2f8343c4860fca13d366ae6841c61e4dbac2796bf01853cb5` | 48,247 | 43,633 | 0.922 | 150.596 | 175.594 |

Every run observed 206 `read_roadmap` calls and 206 `_check_frontmatter` calls.
YAML-parse time ranged 149.602–152.910 seconds (median 150.596); total elapsed
ranged 174.506–177.889 seconds (median 175.594). Source hashes remained the
landed 218 values: measurement protocol `71eacd999dea78f4ff73d30d9205e90ccfb4e16738e03b30b3aba404e0ebbdfd`,
profiler `b36f1ebb3c3f703ae77e448bdac843380c636e2ae474fc37eccd099b24303ca5`,
and profiler tests `2f0894ef65121634dcdd87c79110b13300d86073f1d7be1c6b2f4d3ea0fd5649`.

This confirms the already-selected bounded pure-frontmatter parse seam: parsing
is the stable dominant measured cost while fresh entire-file reads remain a
small, mandatory boundary. It does not authorize a verdict cache, stale corpus,
changed diagnostics, or a wider repair. These are attributable Operator-local
selection profiles, not hosted delivery observations; they make no candidate
savings, pilot-threshold, or release-qualification claim. The private packet
manifest is `/home/admin/ergane-ops/0.7/219-evidence-selection-20260924/selection-evidence.json`.
