# Mnemosine — Roadmap & Backlog

## Phase 0 — Bug fix & short-term improvements

- [ ] Metadata ingestion → properties dei nodi estratti (i metadata passati in `POST /ingest` devono diventare properties delle entità)
- [ ] Filtro per properties nelle query (es. `"options": { "filters": { "source": "doc-123" } }`)
- [ ] Admin UI Dashboard con statistiche del grafo (entities count, relations count, job history)
- [ ] Formatter non-JSON non riportano le properties delle entity — fix o comportamento intenzionale documentato
- [ ] Autocomplete Cypher incompleto e con overflow UI
- [ ] Raffinare la logica di merge delle entity

## Phase 1 — Content & integrations

- [ ] Ingestion multi-formato: PDF, Word (.docx), Markdown, HTML
- [ ] Nodo custom n8n per ingestion e query

## Phase 2 — SaaS foundation

- [ ] Autenticazione utenti (multi-tenant, org/team)
- [ ] Bring Your Own API Key — free tier
- [ ] Landing page + docs pubbliche

## Phase 3 — Agent Integration Layer

> Design: `docs/plans/2026-03-15-saas-features-design.md` §2

- [ ] MCP server ufficiale (tool: ingest, query, job_status, list_graphs)
- [ ] Python SDK `mnemosine-py` (`AsyncMnemosinClient`, retry, type hints)
- [ ] LangChain tool (`MnemosineTool` per `AgentExecutor`)
- [ ] API key con scope granulari (`read` / `write` / `admin`)
- [ ] Webhooks (`job.completed`, `job.failed`, `review.requested`) con HMAC signature

## Phase 4 — Extraction Quality & Human Review

> Design: `docs/plans/2026-03-15-saas-features-design.md` §3–4

- [ ] Ontology Playground — `POST /ontology/test` + UI (test senza side effect, diff view)
- [ ] Confidence scores — `_confidence` su entità/edge, filtro in query
- [ ] Human Review Queue — coda item sotto soglia, API approve/reject/edit, UI

## Phase 5 — Query Observability

> Design: `docs/plans/2026-03-15-saas-features-design.md` §5

- [ ] Query log (query text, strategy, latenza, token, entities)
- [ ] Answer feedback endpoint (`good` / `bad` + commento)
- [ ] Stats API `GET /graphs/{graph_id}/stats` + dashboard admin UI

## Phase 6 — Payments & billing

- [ ] Payment integration (Stripe)
- [ ] Subscription management
- [ ] Billing & invoicing
- [ ] Tax compliance
- [ ] Reporting & analytics clienti

## Phase 7 — Managed LLM (fase 2)

- [ ] Token-based billing (Mnemosine assorbe costi LLM e ribalta sul cliente)
- [ ] No BYOK richiesto — modelli gestiti dalla piattaforma
- [ ] Usage dashboard con costo per graph/per operazione

## Backlog (non schedulato)

- [ ] LlamaIndex reader (`MnemosinReader` → `Document`)
- [ ] Ontology template marketplace (community-driven)
- [ ] Graph versioning / snapshot e rollback
- [ ] Source connectors: Notion, Confluence, Google Drive
- [ ] Scheduled re-ingestion / sync automatico da sorgenti
- [ ] Cross-graph query e entity linking
- [ ] Export: Neo4j, RDF/OWL, CSV
- [ ] White-label / embeddable graph explorer widget
