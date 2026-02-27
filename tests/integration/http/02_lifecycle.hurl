# ── 1. Create graph ───────────────────────────────────────────────────────────
POST {{base_url}}/graphs
X-Master-Key: {{master_key}}
Content-Type: application/json
{
  "name": "test-graph",
  "llm_config": {
    "extraction": {
      "provider": "openai",
      "base_url": "http://llm-mock:8080/v1",
      "model": "gpt-4o-mini",
      "api_key": "test"
    },
    "embedding": {
      "provider": "openai",
      "base_url": "http://llm-mock:8080/v1",
      "model": "text-embedding-3-small",
      "api_key": "test"
    }
  }
}
HTTP 201
[Captures]
graph_id: jsonpath "$.graph_id"

# ── 2. Create API key ─────────────────────────────────────────────────────────
POST {{base_url}}/api-keys
X-Master-Key: {{master_key}}
Content-Type: application/json
{"name": "test-key"}
HTTP 201
[Captures]
api_key: jsonpath "$.key"

# ── 3. Bind key to graph as writer ────────────────────────────────────────────
POST {{base_url}}/role-bindings
X-Master-Key: {{master_key}}
Content-Type: application/json
{
  "api_key": "{{api_key}}",
  "graph_id": "{{graph_id}}",
  "role": "writer"
}
HTTP 201

# ── 4. Upload ontology ────────────────────────────────────────────────────────
PUT {{base_url}}/graphs/{{graph_id}}/ontology
X-API-Key: {{api_key}}
Content-Type: application/json
{
  "yaml_content": "meta:\n  name: medical\n  description: test\n  version: '1.0'\n  language: it\nclasses:\n  Patient:\n    description: A patient\n    examples: []\n    properties:\n      - name: id\n        type: string\n        required: true\n      - name: name\n        type: string\n        required: true\nrelations: {}"
}
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"

# ── 5. Ingest text ────────────────────────────────────────────────────────────
POST {{base_url}}/graphs/{{graph_id}}/ingest
X-API-Key: {{api_key}}
Content-Type: application/json
{"text": "Mario Rossi ha una diagnosi di asma bronchiale."}
HTTP 202
[Captures]
job_id: jsonpath "$.job_id"

# ── 6. Poll until job completes (max 30 s) ────────────────────────────────────
GET {{base_url}}/jobs/{{job_id}}
X-API-Key: {{api_key}}
[Options]
retry: 30
retry-interval: 1000
HTTP 200
[Asserts]
jsonpath "$.status" == "completed"

# ── 7. Query the graph ────────────────────────────────────────────────────────
POST {{base_url}}/graphs/{{graph_id}}/query
X-API-Key: {{api_key}}
Content-Type: application/json
{
  "query": "chi e Mario Rossi",
  "strategy": "khop",
  "generate": false,
  "output_format": "json"
}
HTTP 200
[Asserts]
jsonpath "$.subgraph" exists

# ── 8. Delete graph (cleanup) ─────────────────────────────────────────────────
DELETE {{base_url}}/graphs/{{graph_id}}
X-Master-Key: {{master_key}}
HTTP 204
