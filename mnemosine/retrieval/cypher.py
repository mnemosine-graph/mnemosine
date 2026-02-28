from __future__ import annotations

import json
import re

from mnemosine.db.age import age_execute
from mnemosine.exceptions import CypherValidationError
from mnemosine.models.query import CypherQueryResult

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


_RETURN_RE = re.compile(r"\bRETURN\b", re.IGNORECASE)
_TRAILING_CLAUSES_RE = re.compile(r"\b(ORDER\s+BY|SKIP|LIMIT|UNION)\b", re.IGNORECASE)
_AS_RE = re.compile(r"\bAS\s+(\w+)\s*$", re.IGNORECASE)
_IDENTIFIER_RE = re.compile(r"^(\w+)$")
_PROPERTY_RE = re.compile(r"^(\w+)\.(\w+)$")
_DISTINCT_RE = re.compile(r"^\s*DISTINCT\s+", re.IGNORECASE)


def _split_respecting_parens(text: str) -> list[str]:
    """Split text by commas, but ignore commas inside parentheses.

    Args:
        text: The text to split (the part after RETURN, before ORDER BY/LIMIT/etc).

    Returns:
        List of trimmed expression strings.
    """
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for ch in text:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    remainder = "".join(current).strip()
    if remainder:
        parts.append(remainder)
    return parts


def parse_return_columns(cypher: str) -> list[str]:
    """Extract column names from the RETURN clause of a Cypher query.

    Args:
        cypher: Raw Cypher query string (must contain RETURN).

    Returns:
        List of column name strings suitable for the AGE AS declaration.

    Raises:
        CypherValidationError: If no RETURN clause is found.
    """
    stripped = _strip_string_literals(cypher)

    matches = list(_RETURN_RE.finditer(stripped))
    if not matches:
        raise CypherValidationError("Query must contain a RETURN clause")

    last_return = matches[-1]
    after_return = stripped[last_return.end() :]

    trailing = _TRAILING_CLAUSES_RE.search(after_return)
    if trailing:
        after_return = after_return[: trailing.start()]

    after_return = _DISTINCT_RE.sub("", after_return)

    items = _split_respecting_parens(after_return)
    columns: list[str] = []

    for idx, item in enumerate(items):
        item = item.strip()

        as_match = _AS_RE.search(item)
        if as_match:
            columns.append(as_match.group(1))
            continue

        ident_match = _IDENTIFIER_RE.match(item)
        if ident_match:
            columns.append(ident_match.group(1))
            continue

        prop_match = _PROPERTY_RE.match(item)
        if prop_match:
            columns.append(prop_match.group(2))
            continue

        columns.append(f"col_{idx}")

    if not columns:
        raise CypherValidationError("RETURN clause contains no columns")

    return columns


_AGTYPE_SUFFIX_RE = re.compile(r"::(vertex|edge|path)\s*$")


def build_cypher_wrapper(graph_name: str, cypher: str, columns: list[str]) -> str:
    """Build the AGE SQL wrapper for a Cypher query.

    Args:
        graph_name: AGE named graph (e.g. 'graph_abc_123').
        cypher: The raw Cypher query.
        columns: Column names extracted from the RETURN clause.

    Returns:
        Complete SQL string ready for age_execute().
    """
    col_decl = ", ".join(f"{c} agtype" for c in columns)
    return f"SELECT * FROM cypher('{graph_name}', $$ {cypher} $$) AS ({col_decl})"


def format_rows_as_text(rows: list[dict[str, object]], columns: list[str]) -> str:
    """Format query result rows as an ASCII table.

    Args:
        rows: List of row dicts with deserialized values.
        columns: Ordered column names.

    Returns:
        Multi-line string with aligned columns separated by ' | '.
    """
    str_rows = [[str(row.get(c, "")) for c in columns] for row in rows]

    widths = [len(c) for c in columns]
    for sr in str_rows:
        for i, val in enumerate(sr):
            widths[i] = max(widths[i], len(val))

    def _fmt_row(values: list[str]) -> str:
        return " | ".join(v.ljust(w) for v, w in zip(values, widths, strict=True))

    header = _fmt_row(columns)
    separator = "-+-".join("-" * w for w in widths)
    lines = [header, separator, *(_fmt_row(sr) for sr in str_rows)]
    return "\n".join(lines)


def deserialize_agtype_row(row: dict[str, object]) -> dict[str, object]:
    """Deserialize agtype string values in a result row to Python objects.

    Args:
        row: Dict from psycopg2 with string-encoded agtype values.

    Returns:
        Dict with values deserialized via json.loads where possible.
    """
    result: dict[str, object] = {}
    for key, val in row.items():
        if val is None:
            result[key] = None
            continue
        s = str(val)
        s = _AGTYPE_SUFFIX_RE.sub("", s)
        try:
            result[key] = json.loads(s)
        except (json.JSONDecodeError, ValueError):
            result[key] = s
    return result


def _graph_name(graph_id: str) -> str:
    return f"graph_{graph_id.replace('-', '_')}"


async def execute_readonly_cypher(
    graph_id: str,
    cypher: str,
    output_format: str = "json",
) -> CypherQueryResult:
    """Validate, parse, execute a read-only Cypher query, and return results.

    Args:
        graph_id: UUID string of the knowledge graph.
        cypher: Raw Cypher query string from user.
        output_format: 'json' or 'text'.

    Returns:
        Dict with keys 'rows', 'columns', 'count', and optionally 'formatted'.

    Raises:
        CypherValidationError: If the query is not read-only or cannot be parsed.
    """
    validate_cypher_readonly(cypher)
    columns = parse_return_columns(cypher)
    graph_name = _graph_name(graph_id)
    sql = build_cypher_wrapper(graph_name, cypher, columns)

    raw_rows = await age_execute(sql)
    rows = [deserialize_agtype_row(r) for r in raw_rows]

    result: CypherQueryResult = {
        "rows": rows,
        "columns": columns,
        "count": len(rows),
    }

    if output_format == "text":
        result["formatted"] = format_rows_as_text(rows, columns)

    return result
