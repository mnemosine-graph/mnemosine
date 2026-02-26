from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class SubgraphEntity:
    """A node in the retrieved subgraph."""

    id: str
    name: str
    class_: str
    properties: dict[str, object]


@dataclass
class SubgraphRelation:
    """A directed edge in the retrieved subgraph."""

    relation: str
    from_id: str
    to_id: str


@dataclass
class Subgraph:
    """A subgraph returned by a retrieval strategy."""

    entities: list[SubgraphEntity] = field(default_factory=list)
    relations: list[SubgraphRelation] = field(default_factory=list)


class SubgraphFormatter(ABC):
    """Base class for all subgraph formatters."""

    @abstractmethod
    def format(self, subgraph: Subgraph) -> str | dict[str, object]:
        """Serialize the subgraph into the target format.

        Args:
            subgraph: The subgraph to serialize.

        Returns:
            Serialized representation (string or dict depending on format).
        """
