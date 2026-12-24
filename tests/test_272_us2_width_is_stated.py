"""272-US2: exact graph width, declaration-order chains and operator readings."""

from __future__ import annotations

import itertools
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from factory.cli.main import main
from factory.cli.nouns.build import render_status
from factory.cli.nouns.spec import _render_validation
from factory.spec import validate_spec
from factory.workgraph.derive import derive_workgraph
from factory.workgraph.models import InferredEdge, WorkGraph, WorkNode
from factory.workgraph.shape import (
    ContractHint,
    graph_shape,
    hint_sentence,
    shape_of_nodes,
    shape_sentence,
)
from tests.test_133_us3_validate_spec_composition import (
    _gate_repo,
    _write_trio,
)
from tests.test_colliding_slices_are_ordered import (
    IDENTITY,
    respecified,
    tasks,
    work_graph,
)


def built_graph(parents: dict[str, list[str]], *, merged: bool = False) -> WorkGraph:
    return WorkGraph(
        **IDENTITY,
        nodes=[
            WorkNode(
                id=key.lower(), story_key=key, persona="implementer",
                spec_ref=f"specs/shape/spec.md#{key}", requirement_keys=[key],
                depends_on=[] if merged else [p.lower() for p in waiting],
                depends_on_merged=[p.lower() for p in waiting] if merged else [],
            )
            for key, waiting in parents.items()
        ],
    )


def known_graphs() -> list[WorkGraph]:
    return [
        built_graph({f"US{i}": [] for i in range(1, 6)}),
        built_graph({f"US{i}": [f"US{i-1}"] if i > 1 else [] for i in range(1, 6)}),
        built_graph({f"US{i}": ["US1"] if i > 1 else [] for i in range(1, 6)}, merged=True),
    ]


def test_s1_and_s9_known_shapes_and_fan_out() -> None:
    expected = [
        (5, ("US1",), 5.0),
        (1, ("US1", "US2", "US3", "US4", "US5"), 1.0),
        (4, ("US1", "US2"), 2.5),
    ]
    for graph, (width, chain, ratio) in zip(known_graphs(), expected, strict=True):
        shape = graph_shape(graph)
        assert (shape.stories, shape.width, shape.longest_chain, shape.fan_out) == (
            5, width, chain, ratio,
        )
        assert shape.contract_hints == ()
    # One chain combines pass, merge and inferred edges: all three count.
    graph = built_graph({"US1": [], "US2": ["US1"], "US3": []})
    graph = replace(graph, nodes=[*graph.nodes[:2], replace(
        graph.nodes[2], depends_on_merged=["us2"],
    )], inferred_edges=[InferredEdge("us3", "us2")])
    assert graph_shape(graph).longest_chain == ("US1", "US2", "US3")
    assert graph_shape(graph).width == 1


def brute_width(parents: dict[str, list[str]]) -> int:
    # Independent oracle: follow parents per pair, then enumerate every subset.
    def reaches(start: str, target: str) -> bool:
        pending = list(parents[start])
        seen = set()
        while pending:
            node = pending.pop()
            if node == target:
                return True
            if node not in seen:
                seen.add(node)
                pending.extend(parents[node])
        return False

    return max(
        len(subset)
        for size in range(len(parents) + 1)
        for subset in itertools.combinations(parents, size)
        if all(not reaches(a, b) and not reaches(b, a)
               for a, b in itertools.combinations(subset, 2))
    )


def test_s2_width_is_an_antichain_not_a_depth_or_height_level() -> None:
    graph = built_graph({
        "A": [], "B": ["A"], "C": ["B"], "D": ["C", "Y"],
        "X": ["A"], "Y": [],
    })
    assert graph_shape(graph).width == 3  # B, X, Y; both widest layers are 2.


def test_s2_seeded_dags_agree_with_exhaustive_antichains() -> None:
    rng = random.Random(272)
    for sample in range(300):
        size = 2 + sample % 6
        order = [f"US{i}" for i in range(size)]
        rng.shuffle(order)  # Declaration order need not be topological order.
        parents = {
            node: [previous for previous in order[:i] if rng.random() < 0.35]
            for i, node in enumerate(order)
        }
        declared = dict(sorted(parents.items()))
        assert graph_shape(built_graph(declared)).width == brute_width(parents), parents


def test_s3_longest_chain_ties_use_declaration_order_at_every_step() -> None:
    graph = built_graph({
        "US4": ["US2"], "US3": ["US1"], "US2": ["US1"],
        "US1": [], "US5": ["US3"], "US6": [], "US7": ["US6"],
        "US8": ["US7"],
    })
    for _ in range(10):
        assert graph_shape(graph).longest_chain == ("US1", "US3", "US5")


def test_empty_singleton_rounding_and_cycle_refusal() -> None:
    empty = shape_of_nodes([], {})
    assert (empty.stories, empty.width, empty.longest_chain, empty.fan_out) == (0, 0, (), 0.0)
    assert shape_sentence(empty) == "0 stories"
    assert shape_sentence(graph_shape(built_graph({"US1": []}))) == (
        "1 story, width 1, longest chain 1 (US1), fan-out 1.0"
    )
    shape = graph_shape(built_graph({"A": [], "B": ["A"], "C": ["B"], "D": [], "E": []}))
    assert shape.fan_out == 1.67
    assert shape_sentence(shape) == "5 stories, width 3, longest chain 3 (A → B → C), fan-out 1.67"
    with pytest.raises(ValueError, match="cycle.*us1.*us2|cycle.*us2.*us1"):
        shape_of_nodes(["us1", "us2"], {"us1": ["us2"], "us2": ["us1"]})


SHARED = "factory/x.py"


def contract_spec(*, chained: bool = True) -> str:
    block = work_graph(
        US2="depends_on: []\n  depends_on_merged: [US1]" if chained else "depends_on: []",
        US3="depends_on: []\n  depends_on_merged: [US2]" if chained else "depends_on: []",
    )
    block += "US4:\n  depends_on: []" + ("\n  depends_on_merged: [US3]" if chained else "")
    block += "\n  implements: [FR-004]\n"
    return respecified(block).replace("## Work Graph", (
        "### User Story 4 - Another reader (Priority: P2)\n\n"
        "**Acceptance Scenarios**:\n\n"
        "1. **Given** a link, **When** read, **Then** the test asserts its value.\n\n"
        "## Work Graph"
    ))


def compiled(spec_text: str, tasks_text: str | None = None) -> WorkGraph:
    return derive_workgraph(spec_text, tasks_text=tasks_text, **IDENTITY)


def test_s10_four_declared_stories_suggest_a_contract_per_file_in_path_order() -> None:
    text = tasks({f"US{i}": [SHARED, "factory/a.py"] for i in range(1, 5)})
    graph = compiled(contract_spec(), text)
    shape = graph_shape(graph, tasks_text=text)
    assert shape.contract_hints == (
        ContractHint("factory/a.py", ("US1", "US2", "US3", "US4"), 4, 2),
        ContractHint(SHARED, ("US1", "US2", "US3", "US4"), 4, 2),
    )
    assert hint_sentence(shape.contract_hints[1]) == (
        "US1, US2, US3, US4 all name factory/x.py and wait on each other in a chain of 4; "
        "one contract story for it would make the longest chain 2"
    )
    assert graph_shape(graph).contract_hints == ()


def test_s11_three_stories_parallel_stories_inference_and_universal_documents_do_not_hint() -> None:
    text = tasks({f"US{i}": [SHARED] for i in range(1, 5)})
    three = compiled(respecified(work_graph(
        US2="depends_on: []\n  depends_on_merged: [US1]",
        US3="depends_on: []\n  depends_on_merged: [US2]",
    )))
    assert graph_shape(three, tasks_text=text).contract_hints == ()
    parallel = compiled(contract_spec(chained=False))
    assert graph_shape(parallel, tasks_text=text).contract_hints == ()
    inferred = compiled(contract_spec(chained=False), text)
    assert inferred.inferred_edges
    assert len(graph_shape(inferred).longest_chain) == 4
    assert graph_shape(inferred, tasks_text=text).contract_hints == ()
    documents = tasks({f"US{i}": ["specs/shape/spec.md", "specs/shape/plan.md", "specs/shape/tasks.md"]
                       for i in range(1, 5)})
    graph = compiled(contract_spec(), documents)
    assert graph_shape(graph, tasks_text=documents).contract_hints == ()
    for candidate in (three, parallel, inferred, graph):
        assert graph_shape(candidate).contract_hints == ()


def render(report, spec_dir: Path, *, as_json: bool = False) -> int:
    return _render_validation(report, spec_dir, as_json=as_json, evidence=report.judge_evidence)


def test_s4_validate_keeps_shape_separate_from_findings_and_after_information(tmp_path, capsys) -> None:
    repo = _gate_repo(tmp_path)
    spec_dir = _write_trio(tmp_path / "specs" / "001-shape")
    report = validate_spec(spec_dir, target_repo=str(repo), specs_root=str(spec_dir.parent))
    assert report.verdict == "pass"
    assert report.shape == graph_shape(built_graph({"US1": []}))
    assert not report.findings and not report.information
    assert "shape" not in report.checked
    assert render(report, spec_dir) == 0
    output = capsys.readouterr()
    assert output.out.splitlines()[1] == (
        f"{spec_dir}/spec.md: shape — 1 story, width 1, longest chain 1 (US1), fan-out 1.0"
    )
    assert ": shape —" not in output.err
    assert render(report, spec_dir, as_json=True) == 0
    document = json.loads(capsys.readouterr().out)
    keys = list(document)
    assert keys.index("information") + 1 == keys.index("shape")
    assert keys.index("shape") + 1 == keys.index("judge_evidence")
    assert document["shape"] == {
        "stories": 1, "width": 1, "longest_chain": ["US1"],
        "fan_out": 1.0, "contract_hints": [],
    }


def test_s5_no_shape_when_derivation_fails(tmp_path, capsys) -> None:
    repo = _gate_repo(tmp_path)
    spec_dir = _write_trio(tmp_path / "specs" / "001-shape")
    path = spec_dir / "spec.md"
    path.write_text(path.read_text().replace("depends_on: []", "depends_on: [US9]"))
    report = validate_spec(spec_dir, target_repo=str(repo), specs_root=str(spec_dir.parent))
    assert report.shape is None and report.verdict == "fail"
    assert render(report, spec_dir) == 1
    assert ": shape —" not in capsys.readouterr().out
    assert render(report, spec_dir, as_json=True) == 1
    assert "shape" not in json.loads(capsys.readouterr().out)


def test_s6_derive_states_shape_after_inference_on_stderr_and_json_is_quiet(tmp_path, capsys) -> None:
    repo = _gate_repo(tmp_path)
    manifest = repo / "ergane.yaml"
    manifest.write_text(manifest.read_text() + "slice_contention: order\n")
    spec_dir = _write_trio(tmp_path / "specs" / "001-shape", spec_body=contract_spec(chained=False),
                           tasks=tasks({f"US{i}": [SHARED] for i in range(1, 5)}))
    argv = ["spec", "derive", str(spec_dir), "--target-repo", str(repo)]
    assert main(argv) == 0
    output = capsys.readouterr()
    assert output.out == f"{spec_dir}/workgraph.json\n"
    assert output.err.splitlines()[-1] == (
        "ergane spec derive — shape: 4 stories, width 1, longest chain 4 "
        "(US1 → US2 → US3 → US4), fan-out 1.0"
    )
    assert "inferred" in output.err and "contract hint" not in output.err
    assert main([*argv, "--json"]) == 0
    output = capsys.readouterr()
    assert output.err == "" and "shape" not in json.loads(output.out)


def test_s10_validation_prints_hint_even_with_other_refusals(tmp_path, capsys) -> None:
    repo = _gate_repo(tmp_path)
    text = tasks({f"US{i}": [SHARED] for i in range(1, 5)})
    spec_dir = _write_trio(tmp_path / "specs" / "001-shape",
                           spec_body="---\nstate: imaginary\n---\n" + contract_spec(), tasks=text)
    report = validate_spec(spec_dir, target_repo=str(repo), specs_root=str(spec_dir.parent))
    assert report.shape.contract_hints == (ContractHint(SHARED, ("US1", "US2", "US3", "US4"), 4, 2),)
    assert report.verdict == "fail"  # Invalid frontmatter; graph still compiled.
    assert all(f.layer != "shape" for f in report.findings)
    assert render(report, spec_dir) == 1
    output = capsys.readouterr()
    assert output.out.splitlines()[:2] == [
        f"{spec_dir}/spec.md: shape — 4 stories, width 1, longest chain 4 (US1 → US2 → US3 → US4), fan-out 1.0",
        f"{spec_dir}/spec.md: contract hint — US1, US2, US3, US4 all name factory/x.py and wait on each other "
        "in a chain of 4; one contract story for it would make the longest chain 2",
    ]
    assert render(report, spec_dir, as_json=True) == 1
    assert json.loads(capsys.readouterr().out)["shape"]["contract_hints"] == [{
        "file": SHARED, "stories": ["US1", "US2", "US3", "US4"],
        "longest_chain": 4, "with_contract": 2,
    }]


def status_document() -> dict:
    return {"epic_state": "RUNNING", "nodes": {
        "us1": {"state": "ENQUEUED", "attempt": 1, "branch": "factory/demo/us1", "queue_state": "QUEUED"},
        "us2": {"state": "PENDING", "attempt": 0, "branch": "factory/demo/us2"},
    }}


OLD_STATUS = (
    "epic demo  RUNNING  execution RUNNING\n"
    "ladder dials  unavailable\n"
    "landing dials  unavailable\n"
    "us1  ENQUEUED  attempt 1  factory/demo/us1  queue: QUEUED\n"
    "us2  PENDING   attempt 0  factory/demo/us2"
)


def test_s7_old_status_bytes_and_new_status_shape_in_document_order() -> None:
    document = status_document()
    assert render_status("demo", document, "RUNNING") == OLD_STATUS
    document["nodes"]["us1"].update(depends_on=[], depends_on_merged=[])
    assert render_status("demo", document, "RUNNING") == OLD_STATUS  # Partial upgrade.
    document["nodes"]["us2"].update(depends_on=[], depends_on_merged=["us1"])
    rendered = render_status("demo", document, "RUNNING")
    assert rendered.splitlines()[1] == (
        "shape  2 stories, width 1, longest chain 2 (us1 → us2), fan-out 1.0"
    )
    assert rendered.splitlines()[2:] == OLD_STATUS.splitlines()[1:]


@pytest.mark.parametrize("reruns", [0, 1, 2])
def test_s8_rerun_token_follows_queue_without_changing_zero(reruns) -> None:
    document = status_document()
    document["nodes"]["us1"]["reruns"] = reruns
    rendered = render_status("demo", document, "RUNNING")
    if reruns:
        assert rendered.splitlines()[3].endswith(f"queue: QUEUED  rerun {reruns}")
    else:
        assert rendered == OLD_STATUS


def test_own_spec_shape_is_printed_by_the_validation_renderer(capsys) -> None:
    root = Path(__file__).resolve().parents[1]
    spec_dir = root / "specs/272-a-work-graph-fans-out-unless-an-edge-carries-something"
    report = validate_spec(spec_dir, target_repo=str(root), specs_root=str(root / "specs"))
    assert report.shape is not None
    render(report, spec_dir)
    output = capsys.readouterr()
    (line,) = [line for line in output.out.splitlines() if ": shape —" in line]
    print(line)
