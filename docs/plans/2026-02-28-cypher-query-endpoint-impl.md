# Read-Only Cypher Query Endpoint — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a `POST /graphs/{graph_id}/query/cypher` endpoint that accepts raw Cypher (MATCH/RETURN only), validates it's read-only, auto-wraps it for AGE, and returns deserialized rows.

**Architecture:** New module `mnemosine/retrieval/cypher.py` holds all logic (validator, RETURN parser, executor). The endpoint in `query.py` delegates to it. Pydantic models in `models/query.py`. A `CypherValidationError` domain exception gates invalid queries.

**Tech Stack:** FastAPI, psycopg2 (via existing `age_execute`), regex for parsing, Pydantic for request/response models.

**Design doc:** `docs/plans/2026-02-28-cypher-query-endpoint-design.md`

---

### Task 1: Add CypherValidationError exception

**Files:**
- Modify: `mnemosine/exceptions.py`

**Step 1: Add the exception class**

Append after `DatabaseConnectionError`:

```python
class CypherValidationError(MnemosinError): ...
```

**Step 2: Commit**

```bash
git add mnemosine/exceptions.py
git commit -m "feat: add CypherValidationError domain exception"
```

---

### Task 2: Cypher keyword validator — tests

**Files:**
- Create: `tests/unit/test_cypher.py`

**Step 1: Write failing tests for `validate_cypher_readonly`**

```python
from __future__ import annotations

import pytest

from mnemosine.exceptions import CypherValidationError
from mnemosine.retrieval.cypher import validate_cypher_readonly


class TestValidateCypherReadonly:
    """Tests for the read-only keyword blocklist validator."""

    def test_valid_match_return(self) -> None:
        validate_cypher_readonly("MATCH (n) RETURN n")

    def test_valid_with_where_and_limit(self) -> None:
        validate_cypher_readonly(
            "MATCH (n:Person)-[r]->(m) WHERE n.name = 'Mario' RETURN n, r, m LIMIT 10"
        )

    def test_rejects_create(self) -> None:
        with pytest.raises(CypherValidationError, match="CREATE"):
            validate_cypher_readonly("CREATE (n:Person {name: 'Mario'}) RETURN n")

    def test_rejects_merge(self) -> None:
        with pytest.raises(CypherValidationError, match="MERGE"):
            validate_cypher_readonly("MERGE (n:Person {id: 'p1'}) RETURN n")

    def test_rejects_set(self) -> None:
        with pytest.raises(CypherValidationError, match="SET"):
            validate_cypher_readonly("MATCH (n) SET n.name = 'X' RETURN n")

    def test_rejects_delete(self) -> None:
        with pytest.raises(CypherValidationError, match="DELETE"):
            validate_cypher_readonly("MATCH (n) DELETE n")

    def test_rejects_detach(self) -> None:
        with pytest.raises(CypherValidationError, match="DETACH"):
            validate_cypher_readonly("MATCH (n) DETACH DELETE n")

    def test_rejects_remove(self) -> None:
        with pytest.raises(CypherValidationError, match="REMOVE"):
            validate_cypher_readonly("MATCH (n) REMOVE n.name RETURN n")

    def test_rejects_drop(self) -> None:
        with pytest.raises(CypherValidationError, match="DROP"):
            validate_cypher_readonly("DROP GRAPH my_graph")

    def test_rejects_call(self) -> None:
        with pytest.raises(CypherValidationError, match="CALL"):
            validate_cypher_readonly("CALL db.labels() YIELD label RETURN label")

    def test_keyword_inside_string_not_blocked(self) -> None:
        validate_cypher_readonly(
            "MATCH (n) WHERE n.desc = 'DELETE this file' RETURN n"
        )

    def test_keyword_inside_double_quoted_string_not_blocked(self) -> None:
        validate_cypher_readonly(
            'MATCH (n) WHERE n.desc = "MERGE these records" RETURN n'
        )

    def test_rejects_missing_return(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN"):
            validate_cypher_readonly("MATCH (n)-[r]->(m)")

    def test_rejects_return_star(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN \\*"):
            validate_cypher_readonly("MATCH (n) RETURN *")

    def test_case_insensitive_rejection(self) -> None:
        with pytest.raises(CypherValidationError, match="CREATE"):
            validate_cypher_readonly("create (n:Person {name: 'X'}) RETURN n")

    def test_keyword_as_substring_not_blocked(self) -> None:
        validate_cypher_readonly("MATCH (n) WHERE n.dataset = 'foo' RETURN n")
```

**Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cypher.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'mnemosine.retrieval.cypher'`

---

### Task 3: Cypher keyword validator — implementation

**Files:**
- Create: `mnemosine/retrieval/cypher.py`

**Step 1: Implement `validate_cypher_readonly`**

```python
from __future__ import annotations

import re

from mnemosine.exceptions import CypherValidationError

_WRITE_KEYWORDS = ("CREATE", "MERGE", "SET", "DELETE", "DETACH", "REMOVE", "DROP", "CALL")

_STRING_LITERAL_RE = re.compile(r"""'[^']*'|"[^"]*\"""")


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
```

**Step 2: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cypher.py::TestValidateCypherReadonly -v`
Expected: All 16 tests PASS

**Step 3: Commit**

```bash
git add mnemosine/retrieval/cypher.py tests/unit/test_cypher.py
git commit -m "feat: add read-only Cypher keyword validator with tests"
```

---

### Task 4: RETURN clause parser — tests

**Files:**
- Modify: `tests/unit/test_cypher.py`

**Step 1: Write failing tests for `parse_return_columns`**

Append to `tests/unit/test_cypher.py`:

```python
from mnemosine.retrieval.cypher import parse_return_columns


class TestParseReturnColumns:
    """Tests for the RETURN clause column-name parser."""

    def test_single_identifier(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n") == ["n"]

    def test_multiple_identifiers(self) -> None:
        assert parse_return_columns("MATCH (n)-[r]->(m) RETURN n, r, m") == ["n", "r", "m"]

    def test_property_access(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.id, n.name") == ["id", "name"]

    def test_alias_with_as(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.name AS nome") == ["nome"]

    def test_function_with_alias(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN count(n) AS cnt") == ["cnt"]

    def test_function_without_alias_gets_fallback(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN type(r)") == ["col_0"]

    def test_mixed_expressions(self) -> None:
        cols = parse_return_columns(
            "MATCH (n)-[r]->(m) RETURN n, r.weight AS w, type(r), m.name"
        )
        assert cols == ["n", "w", "col_2", "name"]

    def test_case_insensitive_return(self) -> None:
        assert parse_return_columns("match (n) return n") == ["n"]

    def test_case_insensitive_as(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.name as nome") == ["nome"]

    def test_uses_last_return(self) -> None:
        cypher = (
            "MATCH (n) WHERE n.name = 'RETURN value' RETURN n.id"
        )
        assert parse_return_columns(cypher) == ["id"]

    def test_with_limit_and_order(self) -> None:
        cols = parse_return_columns(
            "MATCH (n) RETURN n, n.age ORDER BY n.age LIMIT 5"
        )
        assert cols == ["n", "age"]

    def test_function_with_multiple_args(self) -> None:
        cols = parse_return_columns("MATCH p = (a)-[*]->(b) RETURN coalesce(a.name, a.id) AS label")
        assert cols == ["label"]
```

**Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cypher.py::TestParseReturnColumns -v`
Expected: FAIL — `ImportError: cannot import name 'parse_return_columns'`

---

### Task 5: RETURN clause parser — implementation

**Files:**
- Modify: `mnemosine/retrieval/cypher.py`

**Step 1: Implement `parse_return_columns`**

Add to `mnemosine/retrieval/cypher.py` after the validator:

```python
_RETURN_RE = re.compile(r"\bRETURN\b", re.IGNORECASE)
_TRAILING_CLAUSES_RE = re.compile(
    r"\b(ORDER\s+BY|SKIP|LIMIT|UNION)\b", re.IGNORECASE
)
_AS_RE = re.compile(r"\bAS\s+(\w+)\s*$", re.IGNORECASE)
_IDENTIFIER_RE = re.compile(r"^(\w+)$")
_PROPERTY_RE = re.compile(r"^(\w+)\.(\w+)$")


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

    return columns
```

**Step 2: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cypher.py -v`
Expected: All 28 tests PASS

**Step 3: Commit**

```bash
git add mnemosine/retrieval/cypher.py tests/unit/test_cypher.py
git commit -m "feat: add RETURN clause column parser with tests"
```

---

### Task 6: AGE wrapper builder and row deserializer

**Files:**
- Modify: `mnemosine/retrieval/cypher.py`
- Modify: `tests/unit/test_cypher.py`

**Step 1: Write failing tests**

Append to `tests/unit/test_cypher.py`:

```python
from mnemosine.retrieval.cypher import build_cypher_wrapper, deserialize_agtype_row


class TestBuildCypherWrapper:
    """Tests for AGE SQL wrapper generation."""

    def test_basic_wrapper(self) -> None:
        sql = build_cypher_wrapper("graph_abc", "MATCH (n) RETURN n", ["n"])
        assert "cypher('graph_abc'" in sql
        assert "MATCH (n) RETURN n" in sql
        assert "AS (n agtype)" in sql

    def test_multiple_columns(self) -> None:
        sql = build_cypher_wrapper(
            "graph_abc", "MATCH (n)-[r]->(m) RETURN n, r, m", ["n", "r", "m"]
        )
        assert "AS (n agtype, r agtype, m agtype)" in sql


class TestDeserializeAgtypeRow:
    """Tests for agtype row deserialization."""

    def test_json_object(self) -> None:
        row = {"n": '{"id": "person_1", "name": "Mario"}'}
        result = deserialize_agtype_row(row)
        assert result == {"n": {"id": "person_1", "name": "Mario"}}

    def test_json_string_scalar(self) -> None:
        row = {"name": '"Mario"'}
        result = deserialize_agtype_row(row)
        assert result == {"name": "Mario"}

    def test_json_number(self) -> None:
        row = {"cnt": "42"}
        result = deserialize_agtype_row(row)
        assert result == {"cnt": 42}

    def test_non_json_passthrough(self) -> None:
        row = {"val": "not-json{"}
        result = deserialize_agtype_row(row)
        assert result == {"val": "not-json{"}

    def test_none_value(self) -> None:
        row = {"n": None}
        result = deserialize_agtype_row(row)
        assert result == {"n": None}

    def test_agtype_vertex_suffix(self) -> None:
        row = {"n": '{"id": 1, "label": "Person", "properties": {"name": "Mario"}}::vertex'}
        result = deserialize_agtype_row(row)
        assert result["n"]["label"] == "Person"
```

**Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_cypher.py -k "TestBuildCypherWrapper or TestDeserializeAgtypeRow" -v`
Expected: FAIL — `ImportError`

**Step 3: Implement `build_cypher_wrapper` and `deserialize_agtype_row`**

Add to `mnemosine/retrieval/cypher.py`:

```python
import json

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
```

**Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/unit/test_cypher.py -v`
Expected: All 34 tests PASS

**Step 5: Commit**

```bash
git add mnemosine/retrieval/cypher.py tests/unit/test_cypher.py
git commit -m "feat: add AGE wrapper builder and agtype row deserializer"
```

---

### Task 7: Pydantic request/response models

**Files:**
- Modify: `mnemosine/models/query.py`
- Modify: `tests/unit/test_models.py`

**Step 1: Read current test file for patterns**

Check `tests/unit/test_models.py` to see existing model test patterns.

**Step 2: Write failing tests**

Append to `tests/unit/test_models.py`:

```python
from mnemosine.models.query import CypherQueryRequest, CypherQueryResponse


class TestCypherQueryModels:

    def test_request_defaults(self) -> None:
        req = CypherQueryRequest(cypher="MATCH (n) RETURN n")
        assert req.output_format == "json"

    def test_request_custom_format(self) -> None:
        req = CypherQueryRequest(cypher="MATCH (n) RETURN n", output_format="text")
        assert req.output_format == "text"

    def test_response_minimal(self) -> None:
        resp = CypherQueryResponse(rows=[], columns=["n"], count=0)
        assert resp.formatted is None

    def test_response_with_formatted(self) -> None:
        resp = CypherQueryResponse(
            rows=[{"n": "x"}], columns=["n"], count=1, formatted="n\n---\nx"
        )
        assert resp.formatted is not None
```

**Step 3: Run to verify failure**

Run: `uv run pytest tests/unit/test_models.py::TestCypherQueryModels -v`
Expected: FAIL — `ImportError`

**Step 4: Implement models**

Add to `mnemosine/models/query.py`:

```python
from typing import Any


class CypherQueryRequest(BaseModel):
    cypher: str
    output_format: str = "json"


class CypherQueryResponse(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    count: int
    formatted: str | None = None
```

Note: `Any` is needed here because agtype values can be dicts, lists, strings, ints, floats, or None.

**Step 5: Run tests**

Run: `uv run pytest tests/unit/test_models.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add mnemosine/models/query.py tests/unit/test_models.py
git commit -m "feat: add CypherQueryRequest and CypherQueryResponse models"
```

---

### Task 8: Text table formatter

**Files:**
- Modify: `mnemosine/retrieval/cypher.py`
- Modify: `tests/unit/test_cypher.py`

**Step 1: Write failing tests**

Append to `tests/unit/test_cypher.py`:

```python
from mnemosine.retrieval.cypher import format_rows_as_text


class TestFormatRowsAsText:
    """Tests for the ASCII table formatter."""

    def test_empty_rows(self) -> None:
        result = format_rows_as_text([], ["n", "r"])
        assert "n" in result
        assert "r" in result

    def test_single_row(self) -> None:
        rows = [{"name": "Mario", "age": 30}]
        result = format_rows_as_text(rows, ["name", "age"])
        assert "Mario" in result
        assert "30" in result

    def test_column_headers_present(self) -> None:
        rows = [{"a": 1}]
        result = format_rows_as_text(rows, ["a"])
        lines = result.strip().split("\n")
        assert "a" in lines[0]
```

**Step 2: Run to verify failure**

Run: `uv run pytest tests/unit/test_cypher.py::TestFormatRowsAsText -v`
Expected: FAIL — `ImportError`

**Step 3: Implement `format_rows_as_text`**

Add to `mnemosine/retrieval/cypher.py`:

```python
def format_rows_as_text(rows: list[dict[str, object]], columns: list[str]) -> str:
    """Format query result rows as an ASCII table.

    Args:
        rows: List of row dicts with deserialized values.
        columns: Ordered column names.

    Returns:
        Multi-line string with aligned columns separated by ' | '.
    """
    str_rows = [
        [str(row.get(c, "")) for c in columns]
        for row in rows
    ]

    widths = [len(c) for c in columns]
    for sr in str_rows:
        for i, val in enumerate(sr):
            widths[i] = max(widths[i], len(val))

    def _fmt_row(values: list[str]) -> str:
        return " | ".join(v.ljust(w) for v, w in zip(values, widths))

    header = _fmt_row(columns)
    separator = "-+-".join("-" * w for w in widths)
    lines = [header, separator, *(  _fmt_row(sr) for sr in str_rows)]
    return "\n".join(lines)
```

**Step 4: Run tests**

Run: `uv run pytest tests/unit/test_cypher.py -v`
Expected: All tests PASS

**Step 5: Commit**

```bash
git add mnemosine/retrieval/cypher.py tests/unit/test_cypher.py
git commit -m "feat: add ASCII text table formatter for Cypher rows"
```

---

### Task 9: Cypher execute function

**Files:**
- Modify: `mnemosine/retrieval/cypher.py`

**Step 1: Implement `execute_readonly_cypher`**

This is the top-level orchestrator. Add to `mnemosine/retrieval/cypher.py`:

```python
from mnemosine.db.age import age_execute


def _graph_name(graph_id: str) -> str:
    return f"graph_{graph_id.replace('-', '_')}"


async def execute_readonly_cypher(
    graph_id: str,
    cypher: str,
    output_format: str = "json",
) -> dict[str, object]:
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

    result: dict[str, object] = {
        "rows": rows,
        "columns": columns,
        "count": len(rows),
    }

    if output_format == "text":
        result["formatted"] = format_rows_as_text(rows, columns)

    return result
```

No unit test for this function — it calls `age_execute` which needs a real DB. It will be covered by the integration test in Task 11.

**Step 2: Commit**

```bash
git add mnemosine/retrieval/cypher.py
git commit -m "feat: add execute_readonly_cypher orchestrator function"
```

---

### Task 10: API endpoint

**Files:**
- Modify: `mnemosine/api/routers/query.py`
- Modify: `tests/unit/test_api_routers.py`

**Step 1: Write failing test for the endpoint**

Append to `tests/unit/test_api_routers.py`:

```python
def test_cypher_query_rejects_write_query() -> None:
    with (
        patch("mnemosine.api.deps.fetch_all",
              new_callable=AsyncMock, return_value=[{"role": "reader"}]),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.post(
            "/graphs/test-uuid/query/cypher",
            json={"cypher": "CREATE (n:Person {name: 'X'}) RETURN n"},
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 422
    assert "CREATE" in response.json()["detail"]


def test_cypher_query_requires_api_key() -> None:
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.post(
        "/graphs/test-uuid/query/cypher",
        json={"cypher": "MATCH (n) RETURN n"},
    )
    assert response.status_code in (401, 422)
```

**Step 2: Run to verify failure**

Run: `uv run pytest tests/unit/test_api_routers.py::test_cypher_query_rejects_write_query -v`
Expected: FAIL — 404 (endpoint doesn't exist yet)

**Step 3: Implement the endpoint**

Add to `mnemosine/api/routers/query.py`:

```python
# Add imports at top:
from mnemosine.exceptions import CypherValidationError
from mnemosine.models.query import CypherQueryRequest, CypherQueryResponse
from mnemosine.retrieval.cypher import execute_readonly_cypher
```

Add the endpoint after the existing `list_formats`:

```python
SUPPORTED_CYPHER_FORMATS = {"json", "text"}


@router.post(
    "/{graph_id}/query/cypher",
    response_model=CypherQueryResponse,
    dependencies=[Depends(require_permission("read"))],
)
async def cypher_query(
    graph_id: str,
    body: CypherQueryRequest,
) -> CypherQueryResponse:
    """Execute a read-only Cypher query against a knowledge graph."""
    if body.output_format not in SUPPORTED_CYPHER_FORMATS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unsupported output_format '{body.output_format}' for Cypher queries. "
                f"Supported: {sorted(SUPPORTED_CYPHER_FORMATS)}"
            ),
        )

    try:
        result = await execute_readonly_cypher(
            graph_id=graph_id,
            cypher=body.cypher,
            output_format=body.output_format,
        )
    except CypherValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CypherQueryResponse(**result)
```

**Step 4: Run tests**

Run: `uv run pytest tests/unit/test_api_routers.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add mnemosine/api/routers/query.py tests/unit/test_api_routers.py
git commit -m "feat: add POST /graphs/{graph_id}/query/cypher endpoint"
```

---

### Task 11: Lint and type-check

**Step 1: Run linter**

Run: `task fix`

**Step 2: Run type checker**

Run: `task lint`

Fix any issues that arise (likely: missing `from typing import Any` import, or `json` import at module level).

**Step 3: Commit if there are fixes**

```bash
git add -u
git commit -m "fix: resolve lint and type-check issues"
```

---

### Task 12: Integration test (optional, requires Docker)

**Files:**
- Create: `tests/integration/test_cypher_endpoint.py` (or add to existing integration test file)

This test requires the Docker stack running. If Docker is available:

**Step 1: Write integration test**

The test should:
1. Create a graph via API
2. Ingest a small document to populate it
3. `POST /graphs/{id}/query/cypher` with `MATCH (n) RETURN n LIMIT 5`
4. Assert response has `rows`, `columns`, `count`
5. Assert `count > 0`
6. Try a write query and assert 422

**Step 2: Run**

```bash
docker compose -f docker-compose.test.yml up -d
task test:int
docker compose -f docker-compose.test.yml down
```

**Step 3: Commit**

```bash
git add tests/integration/test_cypher_endpoint.py
git commit -m "test: add integration test for Cypher query endpoint"
```
