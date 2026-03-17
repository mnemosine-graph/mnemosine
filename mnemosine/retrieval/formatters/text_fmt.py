from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter
from mnemosine.retrieval.formatters.registry import formatter_registry


@formatter_registry.register("text")
class TextFormatter(SubgraphFormatter):
    """Serializes the subgraph as human-readable triple statements."""

    def format(self, subgraph: Subgraph) -> str:
        """Serialize the subgraph as plain-text entity/relation triples.

        Args:
            subgraph: The subgraph to serialize.

        Returns:
            Human-readable text with entities and relation triples.
        """
        id_to_name = {e.id: e.name for e in subgraph.entities}
        lines = ["Entities:"]
        for e in subgraph.entities:
            lines.append(f"  - {e.name} ({e.class_})")
            desc = e.properties.get("_description")
            if desc:
                lines.append(f"      Description: {desc}")
        lines.append("\nRelations:")
        for r in subgraph.relations:
            src = id_to_name.get(r.from_id, r.from_id)
            dst = id_to_name.get(r.to_id, r.to_id)
            lines.append(f"  - {src} --[{r.relation}]--> {dst}")
        return "\n".join(lines)
