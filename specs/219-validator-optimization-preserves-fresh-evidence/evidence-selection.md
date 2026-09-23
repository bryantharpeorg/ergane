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
