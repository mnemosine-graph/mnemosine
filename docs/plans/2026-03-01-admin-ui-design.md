# Mnemosine Admin UI — Design Document

**Data:** 2026-03-01
**Stato:** Approvato

---

## Obiettivo

Interfaccia amministrativa web per Mnemosine con focus primario sulla visualizzazione interattiva del knowledge graph. Supporta query testuali (con selezione strategy) e query Cypher libere con autocomplete. In futuro si estenderà con funzionalità amministrative (gestione API keys, role bindings, ecc.).

## Stack

| Componente | Tecnologia |
|---|---|
| Framework | React 18 + TypeScript |
| UI Components | Ant Design |
| Graph Visualization | Cytoscape.js (via `react-cytoscapejs`) |
| Cypher Editor | CodeMirror 6 con language mode custom |
| Build Tool | Vite |
| Hosting | Embedded nel repo, build statica servita da FastAPI |

## Architettura

### Struttura directory

```
admin-ui/
├── src/
│   ├── components/
│   │   ├── graph/          # CytoscapeViewer, NodeDetail, EdgeDetail
│   │   ├── query/          # TextQueryPanel, CypherEditor
│   │   └── layout/         # AppLayout, Sidebar, Header
│   ├── pages/
│   │   ├── LoginPage.tsx
│   │   ├── GraphExplorer.tsx    # pagina principale
│   │   └── AdminPage.tsx        # (futuro: keys, bindings)
│   ├── api/                # client HTTP (fetch wrapper, tipi)
│   ├── hooks/              # useGraph, useQuery, useCypher
│   └── App.tsx
├── package.json
├── vite.config.ts
└── tsconfig.json
```

### Integrazione FastAPI

- `app.mount("/admin", StaticFiles(directory="admin-ui/dist"))` con fallback a `index.html` per SPA routing
- Il frontend chiama direttamente `/api/v1/*` (stesso origin, zero CORS)
- Taskfile:
  - `task admin:dev` — Vite dev server con proxy a FastAPI
  - `task admin:build` — `cd admin-ui && npm run build`
- Docker: multi-stage build, step Node per la build frontend, output copiato in `/app/admin-ui/dist/`

## Flusso utente

### Login

- Pagina con campo API key
- Dopo autenticazione, `GET /graphs` popola il selettore graph
- Key salvata in `sessionStorage`, inviata come header `X-API-Key`
- Se master key, mostra menu Admin (futuro)

### Layout GraphExplorer

```
┌─────────────────────────────────────────────────────────┐
│  Header: [Graph selector ▼]  [Logout]                   │
├────────────────────┬────────────────────────────────────┤
│                    │                                     │
│   Query Panel      │       Cytoscape Canvas              │
│   (sinistra)       │       (centro, occupa tutto)        │
│                    │                                     │
│   ┌──────────────┐ │                                     │
│   │ Tab: Text    │ │         ○───○                       │
│   │ Tab: Cypher  │ │        / \ / \                      │
│   ├──────────────┤ │       ○───○───○                     │
│   │ Strategy ▼   │ │                                     │
│   │ Max hops [2] │ │                                     │
│   │ Top K   [10] │ │                                     │
│   │ Format  ▼    │ │                                     │
│   │              │ │                                     │
│   │ [Run Query]  │ │                                     │
│   └──────────────┘ │                                     │
│                    │                                     │
├────────────────────┼────────────────────────────────────┤
│                    │  Detail Drawer (click nodo/edge)    │
│                    │  ┌─────────────────────────────┐   │
│                    │  │ Entity: "Albert Einstein"    │   │
│                    │  │ Class: Person                │   │
│                    │  │ Properties:                  │   │
│                    │  │   birth_year: 1879           │   │
│                    │  │   field: "Physics"           │   │
│                    │  └─────────────────────────────┘   │
└────────────────────┴────────────────────────────────────┘
```

### Flusso query

1. **Query testuale:** utente scrive query → seleziona strategy (khop/hybrid/pcst), max_hops, top_k → Run → `POST /graphs/{id}/query` → risposta con subgraph JSON → rendering Cytoscape
2. **Query Cypher:** utente scrive Cypher con autocomplete → Run → `POST /graphs/{id}/query/cypher` → analisi risultati → se contiene nodi/path → grafo; se solo scalari → tabella Ant Design
3. **Click nodo/edge:** Ant Design Drawer laterale con proprietà dell'elemento selezionato
4. **Zoom/pan:** mouse wheel + drag sul canvas Cytoscape

## Cytoscape Styling

- Nodi colorati per `entity_class` (palette automatica)
- Label nodo = `name`
- Label edge = tipo relazione
- Layout default: `cose` (force-directed), switchabile da dropdown (breadthfirst, circle, concentric)

## CodeMirror Cypher Autocomplete

- **Keyword Cypher:** `MATCH`, `WHERE`, `RETURN`, `WITH`, `ORDER BY`, `LIMIT`, ecc.
- **Entity names e relation types:** caricati da `GET /graphs/{id}/schema`
- **Trigger:** autocomplete dopo `:` (per label nodi) e dopo `[` o `-[` (per relazioni)

## Nuovo endpoint backend

### `GET /graphs/{graph_id}/schema`

Restituisce le label nodi, tipi relazione e proprietà presenti nel grafo. Usato per alimentare l'autocomplete Cypher.

```json
{
  "entity_classes": ["Person", "Organization", "Event"],
  "relation_types": ["WORKS_AT", "FOUNDED", "PARTICIPATED_IN"],
  "properties": {
    "Person": ["name", "birth_year", "field"],
    "Organization": ["name", "founded"]
  }
}
```

Implementazione: query Cypher su AGE per estrarre label distinte e tipi relazione. Cacheable lato frontend.

## Conversione risultati Cypher → grafo visuale

I risultati Cypher possono essere eterogenei. Il frontend ispeziona ogni cella:

- Oggetto con `id`, `label`, `properties` → **nodo**
- Oggetto con `start_id`, `end_id`, `label` → **edge**
- Path → estrai nodi ed edge
- Scalare → **tabella**

Se almeno un nodo è presente, mostra il grafo. Se solo scalari, mostra solo tabella.

## Gestione stato frontend

React context + `useState` per v1 (niente Redux/Zustand):

- `authState`: API key + graph selezionato
- `graphData`: nodi/edge correnti nel canvas
- `selectedElement`: nodo o edge clickato (per il drawer)

Migrazione a Zustand se la complessità cresce in v2+.

## Scope

### v1 (questo design)

- Login con API key
- Graph explorer con query testuale e Cypher
- Visualizzazione grafo interattiva con Cytoscape
- Detail drawer per nodi/edge
- Layout switcher

### Fuori scope (v2+)

- Gestione API keys e role bindings dall'UI
- Editing del grafo (create/delete nodi)
- Monitoring ingestion jobs
- Ontology editor visuale
