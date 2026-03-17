from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter
from mnemosine.retrieval.formatters.registry import formatter_registry


@formatter_registry.register("markdown")
class MarkdownFormatter(SubgraphFormatter):
    """Serializes the subgraph as Markdown tables."""

    def format(self, subgraph: Subgraph) -> str:
        """Serialize the subgraph as GitHub-flavored Markdown tables.

        Args:
            subgraph: The subgraph to serialize.

        Returns:
            Markdown string with entities and relations tables.
        """
        lines = ["## Entities", "| ID | Name | Class | Description |", "|---|---|---|---|"]
        for e in subgraph.entities:
            desc = e.properties.get("_description", "")
            lines.append(f"| {e.id} | {e.name} | {e.class_} | {desc} |")
        lines += ["", "## Relations", "| From | Relation | To |", "|---|---|---|"]
        for r in subgraph.relations:
            lines.append(f"| {r.from_id} | {r.relation} | {r.to_id} |")
        return "\n".join(lines)
