from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter
from mnemosine.retrieval.formatters.registry import formatter_registry


@formatter_registry.register("json")
class JsonFormatter(SubgraphFormatter):
    """Serializes the subgraph as a structured dict."""

    def format(self, subgraph: Subgraph) -> dict[str, object]:
        """Serialize the subgraph to a JSON-compatible dict.

        Args:
            subgraph: The subgraph to serialize.

        Returns:
            Dict with 'entities' and 'relations' lists.
        """
        return {
            "entities": [
                {"id": e.id, "name": e.name, "class": e.class_, "properties": e.properties}
                for e in subgraph.entities
            ],
            "relations": [
                {"relation": r.relation, "from_id": r.from_id, "to_id": r.to_id}
                for r in subgraph.relations
            ],
        }
