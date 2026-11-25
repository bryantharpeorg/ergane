"""272 / D-086: the contract files each story builds against unchanged."""

from factory.workgraph.models import WorkGraph, WorkNode


def frozen_contract_files(graph: WorkGraph, node_id: str) -> dict[str, str]:
    """Map consumed contract paths to their story keys for a descendant.

    All artifacts consumed from a contract count, including those named by
    other consumers. If two ancestor contracts freeze the same path, the
    earliest-declared contract owns it. Legacy graphs have no contract nodes
    and return nothing, as do contracts themselves for their own files.

    Untyped workflow entry points can reconstruct the graph with nested node
    mappings. Read those with the same defaults as typed graph nodes.
    """
    declared = [WorkNode(**node) if isinstance(node, dict) else node for node in graph.nodes]
    nodes = {node.id: node for node in declared}
    ancestors: set[str] = set()
    pending = [node_id]
    while pending:
        current = nodes[pending.pop()]
        for parent in [*current.depends_on, *current.depends_on_merged]:
            if parent != node_id and parent not in ancestors:
                ancestors.add(parent)
                pending.append(parent)

    frozen: dict[str, str] = {}
    for contract in declared:
        if contract.kind != "contract" or contract.id not in ancestors:
            continue
        for consumer in declared:
            for artifact in consumer.consumes.get(contract.id, ()):
                frozen.setdefault(artifact.split("::", 1)[0], contract.story_key)
    return frozen
