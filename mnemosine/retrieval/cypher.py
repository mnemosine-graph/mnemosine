from __future__ import annotations

import re

from mnemosine.exceptions import CypherValidationError

_WRITE_KEYWORDS = ("CREATE", "MERGE", "SET", "DETACH", "DELETE", "REMOVE", "DROP", "CALL")

_STRING_LITERAL_RE = re.compile(r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*\"""")


def _strip_string_literals(cypher: str) -> str:
    """Replace string literals with empty strings to avoid false-positive keyword matches."""
    return _STRING_LITERAL_RE.sub("''", cypher)


def validate_cypher_readonly(cypher: str) -> None:
    """Validate that a Cypher query contains no write operations.

    Args:
        cypher: Raw Cypher query string.

    Raises:
        CypherValidationError: If the query contains write keywords, RETURN *, or no RETURN.
    """
    stripped = _strip_string_literals(cypher)

    for kw in _WRITE_KEYWORDS:
        if re.search(rf"\b{kw}\b", stripped, re.IGNORECASE):
            raise CypherValidationError(
                f"Write operation '{kw}' is not allowed in read-only queries"
            )

    if not re.search(r"\bRETURN\b", stripped, re.IGNORECASE):
        raise CypherValidationError("Query must contain a RETURN clause")

    if re.search(r"\bRETURN\s*\*", stripped, re.IGNORECASE):
        raise CypherValidationError("RETURN * is not supported — specify columns explicitly")
