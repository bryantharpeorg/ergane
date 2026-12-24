"""272-US1: opted-in edges name landed artifacts; legacy graphs stay valid."""

import json
from pathlib import Path

import pytest
import yaml

from factory.cli.nouns.build import load_workgraph as build_load_workgraph
from factory.doctor.models import Finding, Severity, Status
from factory.doctor.scaffold import (
    _build_spec_md,
    _build_spec_md_from_slots,
    _story_slots,
)
from factory.workgraph.cli import load_workgraph as legacy_load_workgraph
from factory.workgraph.derive import (
    DerivationError,
    _work_graph_block,
    derive_workgraph,
)
from tests.test_colliding_slices_are_ordered import (
    IDENTITY,
    node,
    respecified,
    tasks,
    work_graph,
)


ROOT = Path(__file__).resolve().parents[1]
NEW_RULES = {
    "consumes", "pass_edge", "edge_unnamed", "consumes_unwritten", "contract", "kind",
}


def opted_in(**declarations: str) -> str:
    """One variation against three independent stories that consume nothing."""
    return work_graph(**{
        story: declarations.get(story, "depends_on: []\n  consumes: {}")
        for story in ("US1", "US2", "US3")
    })


def derive(block: str, *, tasks_text: str | None = None):
    return derive_workgraph(respecified(block), tasks_text=tasks_text, **IDENTITY)


def refused(block: str, pairs: list[tuple[str, str]], *, tasks_text=None):
    with pytest.raises(DerivationError) as caught:
        derive(block, tasks_text=tasks_text)
    assert [(item.rule, item.story) for item in caught.value.rejections] == pairs
    return str(caught.value)


@pytest.mark.parametrize("with_tasks", [False, True])
def test_s1_every_legacy_spec_keeps_its_grammar_and_defaults(with_tasks):
    swept = 0
    graphs = []
    for path in sorted((ROOT / "specs").glob("*/spec.md")):
        text = path.read_text(encoding="utf-8")
        try:
            block = _work_graph_block(text)
        except DerivationError:
            continue
        if any(isinstance(body, dict) and {"consumes", "kind"} & body.keys()
               for body in block.values()):
            continue
        swept += 1
        task_path = path.with_name("tasks.md")
        task_text = task_path.read_text(encoding="utf-8") if with_tasks and task_path.exists() else None
        try:
            graphs.append(derive_workgraph(text, tasks_text=task_text, **IDENTITY))
        except DerivationError as error:
            assert not NEW_RULES & {item.rule for item in error.rejections}, path
    assert swept >= 200
    assert graphs
    for graph in graphs:
        assert all(item.consumes == {} and item.kind is None for item in graph.nodes)


@pytest.mark.parametrize("tasks_text", [None, tasks({"US1": ["factory/x.py::Widget"]})],
                         ids=["without_tasks", "with_tasks"])
def test_s2_named_merge_edge_compiles_and_lowercases_consumes(tasks_text):
    graph = derive(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
                           "  consumes: {US1: ['factory/x.py::Widget']}"),
                   tasks_text=tasks_text)
    assert node(graph, "us2").consumes == {"us1": ["factory/x.py::Widget"]}
    assert node(graph, "us2").depends_on_merged == ["us1"]
    assert node(graph, "us1").consumes == {}
    assert all(item.kind is None for item in graph.nodes)


def test_s3_unnamed_merge_edge_names_both_ways_out():
    message = refused(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
                              "  consumes: {}"), [("edge_unnamed", "US2")])
    assert "US1" in message and "US2" in message
    assert "consumes" in message and "artifact" in message
    assert "remove the edge" in message and "parallel" in message


@pytest.mark.parametrize("consumes", ["{}", "{US1: ['factory/x.py::Widget']}"])
def test_s4_pass_edge_puts_no_code_in_the_base(consumes):
    pairs = [("pass_edge", "US2")]
    if consumes != "{}":
        pairs.append(("consumes", "US2"))
    message = refused(opted_in(US2=f"depends_on: [US1]\n  consumes: {consumes}"), pairs)
    assert "US1" in message and "US2" in message
    assert "puts none of" in message and "code" in message and "base" in message
    assert "depends_on_merged" in message and "consumes" in message
    assert "remove the edge" in message and "parallel" in message


def test_s5_partial_opt_in_names_the_story_that_omits_consumes():
    message = refused(work_graph(US1="depends_on: []\n  consumes: {}",
                                 US2="depends_on: []\n  consumes: {}"),
                      [("consumes", "US3")])
    assert "US3 declares no consumes" in message
    assert "consumes: {}" in message
    # A kind key alone opts in, even before any story names consumes.
    refused(work_graph(US1="depends_on: []\n  kind: contract"),
            [("consumes", "US1"), ("consumes", "US2"), ("consumes", "US3"),
             ("contract", "US1")])
    # A consumed contract must declare consumes itself, too.
    refused(opted_in(US1="depends_on: []\n  kind: contract",
                     US2="depends_on: []\n  depends_on_merged: [US1]\n"
                         "  consumes: {US1: ['factory/x.py::Widget']}"),
            [("consumes", "US1")])


def consumer(consumes, *, parents="[US1]"):
    value = yaml.safe_dump(consumes, default_flow_style=True).removesuffix("...\n").strip()
    return opted_in(US2=f"depends_on: []\n  depends_on_merged: {parents}\n  consumes: {value}")


@pytest.mark.parametrize("value", [
    None, [], "US1", 1, {1: ["factory/x.py"]},
    {"US1": []}, {"US1": "factory/x.py"}, {"US1": None},
    {"US1": [1]}, {"US1": [None]}, {"US1": [{}]}, {"US1": [""]},
    {"US1": [" "]},
])
def test_s6_bad_consumes_shapes_are_refused_by_name(value):
    message = refused(consumer(value), [("consumes", "US2")])
    assert "consumes" in message
    assert "got" in message or "invalid artifact" in message


@pytest.mark.parametrize("artifact", [
    "Dockerfile", "./x.py", "docs/", "/abs/x.py", "../x.py", "factory/../x.py",
    "factory/x.py factory/y.py", "factory/x.py::", "factory/x.py::2Widget",
    "factory/x.py::Widget()", "factory/x.py::Widget::method", "factory/x.py::two words",
])
def test_s6_bad_artifact_paths_and_symbols_are_refused_by_name(artifact):
    message = refused(consumer({"US1": [artifact]}), [("consumes", "US2")])
    assert artifact in message


@pytest.mark.parametrize("parent", ["US3", "US99", "us1", ""])
def test_s6_consumes_keys_must_be_the_declarations_merge_edges(parent):
    message = refused(consumer({"US1": ["factory/x.py"], parent: ["factory/y.py"]}),
                      [("consumes", "US2")])
    assert repr(parent) in message and "depends_on_merged" in message


def test_existing_edge_rules_run_before_consumption_rules():
    # Unknown edges and overlap are each diagnosed once, by their existing rule.
    refused(consumer({"US99": ["factory/x.py"]}, parents="[US99]"),
            [("depends_on_merged", "US2")])
    refused(consumer({"US2": ["factory/x.py"]}, parents="[US2]"),
            [("depends_on_merged", "US2")])
    refused(opted_in(US2="depends_on: [US1]\n  depends_on_merged: [US1]\n"
                         "  consumes: {US1: ['factory/x.py']}"),
            [("depends_on_merged", "US2")])
    refused(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n  consumes: {}",
                     US3="depends_on: []\n  depends_on_merged: [US2, US1]\n  consumes: {}"),
            [("edge_unnamed", "US2"), ("edge_unnamed", "US3")])
    message = refused(opted_in(US3="depends_on: [US1, US2]\n  consumes: {}"),
                      [("pass_edge", "US3")])
    assert "US1" in message and "US2" in message


@pytest.mark.parametrize("parent_slice", [
    ["factory/other.py::Widget"], ["factory/x.py::Other"], [],
])
def test_s7_artifact_must_be_named_in_its_parents_slice(parent_slice):
    block = consumer({"US1": ["factory/x.py::Widget"]})
    # Naming it only in the consumer or another story is insufficient.
    text = tasks({"US1": parent_slice, "US2": ["factory/x.py::Widget"],
                  "US3": ["factory/x.py::Widget"]})
    message = refused(block, [("consumes_unwritten", "US2")], tasks_text=text)
    assert all(word in message for word in ("US1", "US2", "factory/x.py", "Widget"))
    assert node(derive(block), "us2").consumes == {"us1": ["factory/x.py::Widget"]}


def test_s7_written_artifacts_compile_and_unfindable_parent_slices_are_skipped():
    artifacts = ["factory/x.py::Widget.method", "factory/types.py"]
    block = consumer({"US1": artifacts})
    for text in (tasks({"US1": ["factory/x.py Widget.method", "factory/types.py"]}),
                 tasks({"US2": ["factory/consumer.py"]})):
        assert node(derive(block, tasks_text=text), "us2").consumes == {"us1": artifacts}
    # All failures are collected before contention adds any inferred edges.
    refused(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
                         "  consumes: {US1: ['factory/x.py::Widget']}",
                     US3="depends_on: []\n  depends_on_merged: [US1]\n"
                         "  consumes: {US1: ['factory/y.py::Other']}"),
            [("consumes_unwritten", "US2"), ("consumes_unwritten", "US3")],
            tasks_text=tasks({"US1": ["factory/unrelated.py"]}))


@pytest.mark.parametrize("kind", [None, "", "implementation", 1, True, [], {}])
def test_s8_only_contract_is_a_kind(kind):
    value = yaml.safe_dump(kind, default_flow_style=True).removesuffix("...\n").strip()
    message = refused(opted_in(US1=f"depends_on: []\n  consumes: {{}}\n  kind: {value}"),
                      [("kind", "US1")])
    assert "contract" in message


def test_s8_contracts_need_consumers_and_every_consumed_artifact_needs_a_symbol():
    contract = "depends_on: []\n  consumes: {}\n  kind: contract"
    message = refused(opted_in(US1=contract), [("contract", "US1")])
    assert "nothing consumes US1" in message
    message = refused(opted_in(US1=contract,
                               US2="depends_on: []\n  depends_on_merged: [US1]\n"
                                   "  consumes: {US1: ['factory/x.py::Widget', 'factory/y.py']}"),
                      [("contract", "US2")])
    assert all(word in message for word in ("US1", "US2", "factory/y.py", "symbol"))
    block = opted_in(US1=contract,
                     US2="depends_on: []\n  depends_on_merged: [US1]\n"
                         "  consumes: {US1: ['factory/x.py::Widget']}")
    graph = derive(block, tasks_text=tasks({"US1": ["factory/x.py Widget"]}))
    assert node(graph, "us1").kind == "contract"
    assert node(graph, "us2").kind is None


def test_s9_pre_272_artifact_loads_through_both_loaders(tmp_path):
    document = {
        **IDENTITY, "specs_root": str(tmp_path / "specs"), "target_repo": str(tmp_path),
        "nodes": [{
            "id": "us1", "story_key": "US1", "persona": "implementer",
            "spec_ref": "042-short-links:US1", "requirement_keys": ["US1", "FR-001"],
            "depends_on": [], "depends_on_merged": [], "timeout_override_s": 42,
        }],
    }
    path = tmp_path / "workgraph.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    graphs = [loader(path) for loader in (legacy_load_workgraph, build_load_workgraph)]
    assert graphs[0] == graphs[1]
    for graph in graphs:
        assert graph.epic_id == document["epic_id"]
        compiled = node(graph, "us1")
        assert compiled.consumes == {} and compiled.kind is None
        assert compiled.timeout_override_s == 42
        assert compiled.requirement_keys == ["US1", "FR-001"]
    assert path.read_text(encoding="utf-8") == json.dumps(document)


def test_s10_both_scaffolds_teach_parallel_stories_and_derive():
    slots = _story_slots("A feature", anchor="factory/x.py:1", demonstration=False)
    findings = [Finding(
        key=f"test/finding-{n}", category="test", severity=Severity.WARNING,
        status=Status.OPEN, summary=f"Finding {n}", refs=[], notes=None,
        source="test", occurrences=1, first_seen="", last_seen="",
        promoted_spec=None, resolved_at=None, resolution=None,
    ) for n in (1, 2)]
    specs = [
        _build_spec_md_from_slots("feature", slots, fixes=[], demonstration=False),
        _build_spec_md("feature", findings, "specs", "/target"),
    ]
    advice = (
        "Leave stories parallel unless one consumes what another lands, and name it in "
        "`consumes`. A file two stories share is no reason to order them (D-086)."
    )
    for text in specs:
        lines = text.splitlines()
        heading = lines.index("## Work Graph")
        assert lines[heading + 1:heading + 4] == ["", advice, ""]
        block = _work_graph_block(text)
        assert text.count("  consumes: {}") == len(block)
        assert all(body["consumes"] == {} for body in block.values())
        for task_text in (None, tasks({story: [] for story in block})):
            graph = derive_workgraph(text, tasks_text=task_text, **IDENTITY)
            assert len(graph.nodes) == len(block)
            assert all(item.consumes == {} and item.kind is None for item in graph.nodes)


def test_s11_architecture_and_vocabulary_explain_the_contract():
    architecture = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    section = architecture.split("### 3.1 ", 1)[1].split("### 3.2 ", 1)[0]
    assert all(term in section for term in (
        "opts in", "every story", "consumes", "merge-edge", "depends_on_merged",
        "pass-edge", "kind: contract", "D-086", "## OPERATOR QUESTION",
        "none of whose stories have landed", "fingerprint", "--delta",
    ))
    assert "contract story's files are frozen" in " ".join(section.split())
    context = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    previous = context.index("**Merge-edge**")
    for term in ("Consumed artifact", "Contract story", "Rerun"):
        entry = context.index(f"**{term}**:")
        assert previous < entry < context.index("**Base pin**")
        body = context[entry:].split("\n\n", 1)[0]
        assert "_Avoid_:" in body and "D-086" not in body
        previous = entry


# --- the pass-edge a spec that has not opted in still compiles --------------------
#
# D-086 refuses a pass-edge only in a spec that names what its edges carry. A spec
# that does not opt in keeps its grammar, so 073's shape still compiles: a story
# that needs its predecessor's code, waiting only on that predecessor's verdict.
# Validation says so, and refuses nothing (bug bash 2026-12-23).


def edge_advice(tmp_path, block: str, *, state: str | None = None):
    from factory.spec import validate_spec

    spec_dir = tmp_path / "specs" / "073-an-edge"
    spec_dir.mkdir(parents=True)
    frontmatter = "" if state is None else f"---\nstate: {state}\n---\n\n"
    (spec_dir / "spec.md").write_text(frontmatter + respecified(block), encoding="utf-8")
    (spec_dir / "plan.md").write_text("# Plan\n\nOne reader.\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(tasks({
        "US1": ["factory/one.py"], "US2": ["factory/two.py"], "US3": ["factory/three.py"],
    }), encoding="utf-8")
    report = validate_spec(
        spec_dir, target_repo=str(ROOT), specs_root=str(spec_dir.parent)
    )
    return report, [item for item in report.findings if item.layer == "workgraph"]


def test_a_pass_edge_in_a_spec_that_did_not_opt_in_is_advised(tmp_path):
    report, advice = edge_advice(tmp_path, work_graph(
        US1="depends_on: []", US2="depends_on: [US1]", US3="depends_on: []",
    ))
    assert report.verdict == "pass", report.refusals
    assert [item.severity for item in advice] == ["advisory"]
    message = advice[0].message
    assert message.startswith("US2 waits on US1 with a pass-edge")
    assert "will not contain US1's code" in message
    assert "`depends_on_merged`" in message
    # The edge is part of what `--delta` compares, so a landed waiter keeps it.
    assert "has not landed" in message and "`--delta`" in message


@pytest.mark.parametrize("state,said", [("ready", 1), ("deferred", 1), ("landed", 0)])
def test_a_landed_spec_is_not_told_to_change_its_edges(tmp_path, state, said):
    """073 keeps its landed pass-edge on purpose: editing it would reopen the story."""
    _report, advice = edge_advice(tmp_path, work_graph(
        US1="depends_on: []", US2="depends_on: [US1]", US3="depends_on: []",
    ), state=state)
    assert len(advice) == said


@pytest.mark.parametrize("block", [
    work_graph(US1="depends_on: []", US2="depends_on: []\n  depends_on_merged: [US1]",
               US3="depends_on: []"),
    # US1 has already merged by the time US3 is cut, whatever US3's own edge says.
    work_graph(US1="depends_on: []", US2="depends_on: []\n  depends_on_merged: [US1]",
               US3="depends_on: [US1]\n  depends_on_merged: [US2]"),
], ids=["merge-edge", "merged-upstream"])
def test_an_edge_whose_parent_has_merged_is_not_advised(tmp_path, block):
    _report, advice = edge_advice(tmp_path, block)
    assert advice == []


def test_an_opted_in_pass_edge_is_refused_and_not_also_advised(tmp_path):
    report, findings = edge_advice(tmp_path, opted_in(US2="depends_on: [US1]\n  consumes: {}"))
    assert report.verdict == "fail"
    assert [item.severity for item in findings] == ["refusal"]
    assert "[pass_edge]" in findings[0].message


def test_the_architecture_example_waits_on_a_merge():
    """The example an author copies must not be the shape that builds without the code."""
    architecture = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    section = architecture.split("### 3.1 ", 1)[1].split("### 3.2 ", 1)[0]
    example = yaml.safe_load(section.split("```yaml\n", 1)[1].split("```", 1)[0])
    assert example["US2"]["depends_on"] == []
    assert example["US2"]["depends_on_merged"] == ["US1"]
    assert list(example["US2"]["consumes"]) == ["US1"]
    assert example["US1"]["consumes"] == {}
