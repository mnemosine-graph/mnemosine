from __future__ import annotations

from collections.abc import Callable

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


class FormatterRegistry:
    """Registry for subgraph formatters. Supports decorator-based registration."""

    def __init__(self) -> None:
        self._formatters: dict[str, SubgraphFormatter] = {}

    def register(
        self, name: str
    ) -> Callable[[type[SubgraphFormatter]], type[SubgraphFormatter]]:
        """Class decorator that registers a formatter under the given name.

        Args:
            name: The format identifier (e.g. 'json', 'dot').

        Returns:
            Decorator function.
        """

        def decorator(cls: type[SubgraphFormatter]) -> type[SubgraphFormatter]:
            self._formatters[name] = cls()
            return cls

        return decorator

    def format(self, name: str, subgraph: Subgraph) -> str | dict[str, object]:
        """Format a subgraph using the named formatter.

        Args:
            name: Formatter name.
            subgraph: Subgraph to format.

        Returns:
            Formatted representation.

        Raises:
            ValueError: If the formatter name is not registered.
        """
        if name not in self._formatters:
            raise ValueError(
                f"Unknown formatter: {name}. Available: {self.list_formats()}"
            )
        return self._formatters[name].format(subgraph)

    def list_formats(self) -> list[str]:
        """Return list of registered format names."""
        return list(self._formatters.keys())


formatter_registry = FormatterRegistry()

# Import built-ins to trigger registration
from mnemosine.retrieval.formatters import (  # noqa: E402, F401
    dot_fmt,
    json_fmt,
    markdown_fmt,
    text_fmt,
)
