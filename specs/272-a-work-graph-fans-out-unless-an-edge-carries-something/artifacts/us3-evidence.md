# US3 evidence

New scenario tests before implementation, against the unchanged production tree.
Bounded verbatim pytest excerpts; full logs remain outside the patch.

```text
$ uv run pytest -q tests/test_272_us3_slice_contention_advises.py --tb=short
_______________________ test_s1_manifest_modes[-advise] ________________________
tests/test_272_us3_slice_contention_advises.py:84: in test_s1_manifest_modes
    assert parse_factory_config(text).slice_contention == expected
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   AttributeError: 'FactoryConfig' object has no attribute 'slice_contention'
_____________________ test_s1_manifest_modes[order-order] ______________________
tests/test_272_us3_slice_contention_advises.py:84: in test_s1_manifest_modes
    assert parse_factory_config(text).slice_contention == expected
           ^^^^^^^^^^^^^^^^^^^^^^^^^^
factory/verify/factory_yaml.py:251: in parse_factory_config
    _reject_unknown_keys(document, source, version)
factory/verify/factory_yaml.py:438: in _reject_unknown_keys
    raise FactoryConfigError(
E   factory.verify.factory_yaml.FactoryConfigError: ergane.yaml: [unknown_key] declares 'slice_contention' at the top level; schema v2 knows only 'version', 'runtime', 'gates', 'timeouts', 'standards', 'landing_branch', 'roadm
=========================== short test summary info ============================
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[-advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[order-order]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[advise-advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[sometimes]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[null]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[[]]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[{}]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[true]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[3]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s2_s3_default_advice_has_no_edge_and_reports_the_pair
FAILED tests/test_272_us3_slice_contention_advises.py::test_s4_advice_reports_the_would_be_cycle
FAILED tests/test_272_us3_slice_contention_advises.py::test_s5_order_preserves_069_edges_messages_and_refusals[US1:\n  depends_on: [US2]\n  implements: [FR-001, FR-002]\nUS2:\n  depends_on: [US3]\n  implements: [FR-003]\nUS3:\n  depends_on: []\n  implements: [FR-004]\n]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s6_waiver_silences_its_pair
FAILED tests/test_272_us3_slice_contention_advises.py::test_s7_delta_and_real_roadmap_compile_the_declared_mode[order]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s7_delta_and_real_roadmap_compile_the_declared_mode[advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[True-False]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[True-True]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s9_library_default_is_still_order_and_invalid_modes_refuse
FAILED tests/test_272_us3_slice_contention_advises.py::test_s10_packaged_fixture_uses_a_declared_merge_edge
FAILED tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[False-order]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[False-advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[True-order]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[True-advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s12_frontmatter_decides_without_readable_manifest[order]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s12_frontmatter_decides_without_readable_manifest[advise]
FAILED tests/test_272_us3_slice_contention_advises.py::test_s13_frontmatter_grammar_and_invalid_values_are_not_cached
FAILED tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[[]]
FAILED tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[slice_contention: sometimes]
FAILED tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[slice_contention: []
FAILED tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[null]
========================= 30 failed, 8 passed in 1.40s =========================

```

Development run after implementation (verbatim scenario outcomes and suite total):

```text
$ uv run pytest -q tests/test_272_us3_slice_contention_advises.py tests/test_colliding_slices_are_ordered.py tests/test_derive.py tests/test_delta.py tests/test_factory_yaml.py tests/test_120_rewrite_carries_forward.py tests/test_133_us3_validate_spec_composition.py tests/test_198_us2_refinement_record.py tests/test_198_us3_refinement_delivery.py tests/test_roadmap_grammar.py tests/test_spec_declares_its_fixes.py tests/test_133_us5_layer_relocation.py tests/test_roadmap_prompt_assembly.py tests/test_final_sweep.py
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[-advise] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[order-order] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_modes[advise-advise] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[sometimes] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[null] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[[]] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[{}] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[true] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_manifest_refuses_other_values[3] PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s1_v1_refuses_the_key PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s2_s3_default_advice_has_no_edge_and_reports_the_pair PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s4_advice_reports_the_would_be_cycle PASSED [  0%]
tests/test_272_us3_slice_contention_advises.py::test_s5_order_preserves_069_edges_messages_and_refusals[US1:\n  depends_on: []\n  implements: [FR-001, FR-002]\nUS2:\n  depends_on: []\n  implements: [FR-003]\nUS3:\n  depends_on: []\n  implements: [FR-004]\n] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s5_order_preserves_069_edges_messages_and_refusals[US1:\n  depends_on: [US2]\n  implements: [FR-001, FR-002]\nUS2:\n  depends_on: [US3]\n  implements: [FR-003]\nUS3:\n  depends_on: []\n  implements: [FR-004]\n] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s6_waiver_silences_its_pair PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s7_delta_and_real_roadmap_compile_the_declared_mode[order] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s7_delta_and_real_roadmap_compile_the_declared_mode[advise] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[False-False] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[False-True] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[True-False] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s8_unreadable_manifest_refuses_only_when_the_mode_decides[True-True] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s9_library_default_is_still_order_and_invalid_modes_refuse PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s10_packaged_fixture_uses_a_declared_merge_edge PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[False-order] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[False-advise] PASSED [  1%]
tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[True-order] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_s11_frontmatter_wins_both_ways[True-advise] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_s12_frontmatter_decides_without_readable_manifest[order] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_s12_frontmatter_decides_without_readable_manifest[advise] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_resolver_names_explicit_manifest_advice_and_legacy_path PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_s13_frontmatter_grammar_and_invalid_values_are_not_cached PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[[]] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[slice_contention: sometimes] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[slice_contention: [] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_bad_frontmatter_cannot_supply_a_mode[null] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_fresh_interpreter_imports[factory.workgraph.contention] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_fresh_interpreter_imports[factory.workgraph.derive] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_fresh_interpreter_imports[factory.workgraph.shape] PASSED [  2%]
tests/test_272_us3_slice_contention_advises.py::test_fresh_interpreter_imports[factory.spec] PASSED [  3%]
============================ 1270 passed in 19.12s =============================
```

S7 drives the real `_derive_from_git` through `DeriveInput` against a scratch git
repository with no landed facts, in both modes. It also subtracts a landed,
disjoint sibling through `derive_delta` and checks the remainder. No spy fallback
was used. The fresh-interpreter tests each import their module first, including
`factory.workgraph.shape` and `factory.spec`.

The five planned existing-test changes are limited to the 069 CLI target manifest,
the carried-key list, the packaged fixture test, the closed-grammar pin and its
every-key spec, and the relocated refusal string. The unedited development suites
above cover 069 ordering, waivers and cycles, default library derivation and delta,
existing manifest fields, refinement dispositions, fixes and roadmap assembly.
All cited symbols were resolved by name at this base. No committed target manifest
or spec under `specs/` declares the new key.

The unchanged handoff gate is `uv run python -m scripts.ci_evidence.parallel_gate
--repo . --timeout 3600`, from `ergane.yaml`. The factory performs its native
output/hygiene measurement independently; no factory output-check CLI was run.
Full gate logs remain outside the judged patch.
