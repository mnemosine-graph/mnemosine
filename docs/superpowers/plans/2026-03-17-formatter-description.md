# Formatter `_description` Bug Fix Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make text, markdown, and DOT formatters include `entity.properties["_description"]` in their output, matching the behaviour of the JSON formatter.

**Architecture:** `_description` is stored in `entity.properties["_description"]` after `_enrich_incomplete_entities` runs (reads from AGE). The JSON formatter already outputs all properties. The other three formatters only use `entity.name` and `entity.class_`, so the description is silently dropped. The fix is in the three formatter files — no changes to models, pipeline, or tests infrastructure.

**Tech Stack:** Python 3.12, pytest

---

## Chunk 1: All three formatter fixes

### Task 1: TextFormatter — include `_description`

**Files:**
- Modify: `mnemosine/retrieval/formatters/text_fmt.py`
- Test: `tests/unit/test_formatters.py`

The description (if present) appears as an indented line directly below the entity name line:
```
Entities:
  - Mario (Person)
      Description: Italian plumber.
  - Luigi (Person)
```
If `_description` is absent (empty string or missing key), the line is omitted entirely.

- [ ] **Step 1: Write the failing test** — add to `tests/unit/test_formatters.py`:

```python
def test_text_formatter_includes_description() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1", name="Mario", class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("text", subgraph)
    assert "Description: Italian plumber." in result
    assert result.count("Description:") == 1  # Luigi has no description — no line emitted
```

- [ ] **Step 2: Run to verify it fails**

```bash
uv run pytest tests/unit/test_formatters.py::test_text_formatter_includes_description -v
```
Expected: FAIL — description line not in output.

- [ ] **Step 3: Implement**

Replace the entity loop in `mnemosine/retrieval/formatters/text_fmt.py`:

```python
    def format(self, subgraph: Subgraph) -> str:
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
```

- [ ] **Step 4: Run to verify it passes**

```bash
uv run pytest tests/unit/test_formatters.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/retrieval/formatters/text_fmt.py tests/unit/test_formatters.py
git commit -m "fix(formatter): include _description in text formatter output"
```

---

### Task 2: MarkdownFormatter — include `_description`

**Files:**
- Modify: `mnemosine/retrieval/formatters/markdown_fmt.py`
- Test: `tests/unit/test_formatters.py`

The Entities table gains a fourth column `Description`. Entities without a description show an empty cell.

Expected output:
```markdown
## Entities
| ID | Name | Class | Description |
|---|---|---|---|
| e1 | Mario | Person | Italian plumber. |
| e2 | Luigi | Person |  |
```

- [ ] **Step 1: Write the failing test** — add to `tests/unit/test_formatters.py`:

```python
def test_markdown_formatter_includes_description() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1", name="Mario", class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("markdown", subgraph)
    assert "Description" in result
    assert "Italian plumber." in result
```

- [ ] **Step 2: Run to verify it fails**

```bash
uv run pytest tests/unit/test_formatters.py::test_markdown_formatter_includes_description -v
```
Expected: FAIL.

- [ ] **Step 3: Implement**

Full replacement of `format` in `mnemosine/retrieval/formatters/markdown_fmt.py`:

```python
    def format(self, subgraph: Subgraph) -> str:
        lines = ["## Entities", "| ID | Name | Class | Description |", "|---|---|---|---|"]
        for e in subgraph.entities:
            desc = e.properties.get("_description", "")
            lines.append(f"| {e.id} | {e.name} | {e.class_} | {desc} |")
        lines += ["", "## Relations", "| From | Relation | To |", "|---|---|---|"]
        for r in subgraph.relations:
            lines.append(f"| {r.from_id} | {r.relation} | {r.to_id} |")
        return "\n".join(lines)
```

- [ ] **Step 4: Run to verify it passes**

```bash
uv run pytest tests/unit/test_formatters.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/retrieval/formatters/markdown_fmt.py tests/unit/test_formatters.py
git commit -m "fix(formatter): include _description in markdown formatter output"
```

---

### Task 3: DotFormatter — include `_description` as second label line

**Files:**
- Modify: `mnemosine/retrieval/formatters/dot_fmt.py`
- Test: `tests/unit/test_formatters.py`

The node label becomes a two-line string when description is present:
```dot
"e1" [label="Mario (Person)\nItalian plumber."];
```
When description is absent, the label stays as before: `"Mario (Person)"`. Quotes and backslashes in the description are escaped to avoid breaking DOT syntax.

- [ ] **Step 1: Write the failing test** — add to `tests/unit/test_formatters.py`:

```python
def test_dot_formatter_includes_description_in_label() -> None:
    subgraph = Subgraph(
        entities=[
            SubgraphEntity(
                id="e1", name="Mario", class_="Person",
                properties={"_description": "Italian plumber."},
            ),
            SubgraphEntity(id="e2", name="Luigi", class_="Person", properties={}),
        ],
        relations=[],
    )
    result = formatter_registry.format("dot", subgraph)
    assert 'label="Mario (Person)\\nItalian plumber."' in result
    # Luigi has no description — label must not have a trailing \n
    assert 'label="Luigi (Person)"' in result
```

- [ ] **Step 2: Run to verify it fails**

```bash
uv run pytest tests/unit/test_formatters.py::test_dot_formatter_includes_description_in_label -v
```
Expected: FAIL.

- [ ] **Step 3: Implement**

Full replacement of `format` in `mnemosine/retrieval/formatters/dot_fmt.py`:

```python
    def format(self, subgraph: Subgraph) -> str:
        lines = ["digraph mnemosine {", "  rankdir=LR;"]
        for e in subgraph.entities:
            name = e.name.replace('"', '\\"')
            label = f"{name} ({e.class_})"
            desc = e.properties.get("_description")
            if desc:
                desc_escaped = str(desc).replace("\\", "\\\\").replace('"', '\\"')
                label = f"{label}\\n{desc_escaped}"
            lines.append(f'  "{e.id}" [label="{label}"];')
        for r in subgraph.relations:
            lines.append(f'  "{r.from_id}" -> "{r.to_id}" [label="{r.relation}"];')
        lines.append("}")
        return "\n".join(lines)
```

- [ ] **Step 4: Run to verify it passes**

```bash
uv run pytest tests/unit/test_formatters.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Lint + type check**

```bash
uv run task lint
```
Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add mnemosine/retrieval/formatters/dot_fmt.py tests/unit/test_formatters.py
git commit -m "fix(formatter): include _description as second label line in DOT formatter"
```
