from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter
from mnemosine.retrieval.formatters.registry import formatter_registry


@formatter_registry.register("dot")
class DotFormatter(SubgraphFormatter):
    """Serializes the subgraph as Graphviz DOT syntax."""

    def format(self, subgraph: Subgraph) -> str:
        """Serialize the subgraph to Graphviz DOT notation.

        Args:
            subgraph: The subgraph to serialize.

        Returns:
            DOT string representation of the graph.
        """
        lines = ["digraph mnemosine {", "  rankdir=LR;"]
        for e in subgraph.entities:
            label = e.name.replace('"', '\\"')
            lines.append(f'  "{e.id}" [label="{label} ({e.class_})"];')
        for r in subgraph.relations:
            lines.append(f'  "{r.from_id}" -> "{r.to_id}" [label="{r.relation}"];')
        lines.append("}")
        return "\n".join(lines)
