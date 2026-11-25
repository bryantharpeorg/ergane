"""272-US2: exact DAG width, longest chains and advisory contract readings.

Width uses Dilworth's theorem over transitive reachability: the size of a
largest antichain is the node count minus a maximum bipartite matching.
Declaration order breaks longest-path ties; no scheduling decision reads this.
"""

from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import PurePosixPath
from typing import Mapping, Sequence

from factory.workgraph.contention import _UNIVERSAL_DOCUMENTS, slice_files
from factory.workgraph.models import WorkGraph


@dataclass(frozen=True)
class ContractHint:
    file: str
    stories: tuple[str, ...]
    longest_chain: int
    with_contract: int


@dataclass(frozen=True)
class GraphShape:
    stories: int
    width: int
    longest_chain: tuple[str, ...]
    fan_out: float = 0.0
    contract_hints: tuple[ContractHint, ...] = ()


def shape_of_nodes(
    order: Sequence[str], parents: Mapping[str, Sequence[str]]
) -> GraphShape:
    """Read the shape of the supplied nodes, in their declaration order.

    Parents outside this node set contribute no edge: a status document can
    hold only the remainder of a graph. Cycles among supplied nodes refuse.
    """
    ids = set(order)
    waiting = {node: [p for p in parents.get(node, ()) if p in ids] for node in order}
    try:
        topological = tuple(TopologicalSorter(waiting).static_order())
    except CycleError as error:
        raise ValueError(f"work graph has a cycle: {' → '.join(error.args[1])}") from error

    ancestors: dict[str, set[str]] = {}
    children: dict[str, list[str]] = {node: [] for node in order}
    for node in topological:
        ancestors[node] = set(waiting[node])
        for parent in waiting[node]:
            ancestors[node].update(ancestors[parent])
    for node in order:
        for parent in waiting[node]:
            children[parent].append(node)

    # Kuhn augmenting paths on the reachability relation, visiting both sides
    # in declaration order. Matching only direct edges would miss comparability.
    reachable = {node: [v for v in order if node in ancestors[v]] for node in order}
    matched: dict[str, str] = {}

    def augment(node: str, seen: set[str]) -> bool:
        for dependent in reachable[node]:
            if dependent in seen:
                continue
            seen.add(dependent)
            if dependent not in matched or augment(matched[dependent], seen):
                matched[dependent] = node
                return True
        return False

    matching = sum(augment(node, set()) for node in order)
    lengths: dict[str, int] = {}
    for node in reversed(topological):
        lengths[node] = 1 + max((lengths[v] for v in children[node]), default=0)
    chain: list[str] = []
    if order:
        current = max(order, key=lengths.__getitem__)
        while True:
            chain.append(current)
            if lengths[current] == 1:
                break
            current = next(v for v in children[current] if lengths[v] == lengths[current] - 1)
    return GraphShape(
        stories=len(order), width=len(order) - matching,
        longest_chain=tuple(chain),
        fan_out=round(len(order) / len(chain), 2) if chain else 0.0,
    )


def graph_shape(graph: WorkGraph, *, tasks_text: str | None = None) -> GraphShape:
    """Read both edge kinds, including inferred edges, and name story keys."""
    order = [node.id for node in graph.nodes]
    keys = {node.id: node.story_key for node in graph.nodes}
    parents = {node.id: [*node.depends_on, *node.depends_on_merged] for node in graph.nodes}
    shape = shape_of_nodes(order, parents)
    hints = () if tasks_text is None else _contract_hints(graph, tasks_text, parents, shape)
    return GraphShape(
        shape.stories, shape.width, tuple(keys[node] for node in shape.longest_chain),
        shape.fan_out, hints,
    )


def _contract_hints(
    graph: WorkGraph,
    tasks_text: str,
    parents: Mapping[str, Sequence[str]],
    shape: GraphShape,
) -> tuple[ContractHint, ...]:
    files = slice_files(graph, tasks_text=tasks_text)
    shared: dict[str, list[str]] = {}
    keys = {node.id: node.story_key for node in graph.nodes}
    for node in graph.nodes:
        for path in files.get(node.id, ()):
            if PurePosixPath(path).name not in _UNIVERSAL_DOCUMENTS:
                shared.setdefault(path, []).append(node.id)
    inferred = {(edge.node_id, edge.depends_on_merged) for edge in graph.inferred_edges}
    contract = "<contract>"
    while contract in keys:
        contract = f"<{contract}>"
    hints = []
    for path, stories in sorted(shared.items()):
        if len(stories) < 3:
            continue
        members = set(stories)
        revised = {
            node.id: [parent for parent in parents[node.id]
                      if node.id not in members or parent not in members
                      or (node.id, parent) in inferred]
            + ([contract] if node.id in members else [])
            for node in graph.nodes
        }
        revised[contract] = []
        after = shape_of_nodes([contract, *keys], revised)
        before_length, after_length = len(shape.longest_chain), len(after.longest_chain)
        if before_length - after_length >= 2:
            hints.append(ContractHint(path, tuple(keys[node] for node in stories), before_length, after_length))
    return tuple(hints)


def shape_sentence(shape: GraphShape) -> str:
    if not shape.stories:
        return "0 stories"
    noun = "story" if shape.stories == 1 else "stories"
    return (
        f"{shape.stories} {noun}, width {shape.width}, longest chain "
        f"{len(shape.longest_chain)} ({' → '.join(shape.longest_chain)}), "
        f"fan-out {shape.fan_out}"
    )


def hint_sentence(hint: ContractHint) -> str:
    return (
        f"{', '.join(hint.stories)} all name {hint.file} and wait on each other "
        f"in a chain of {hint.longest_chain}; one contract story for it would "
        f"make the longest chain {hint.with_contract}"
    )
