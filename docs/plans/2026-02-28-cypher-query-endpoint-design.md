# Endpoint Cypher Query Read-Only — Design

**Data:** 2026-02-28
**Stato:** Approvato

---

## Obiettivo

Aggiungere un endpoint che permetta query Cypher libere su un knowledge graph, limitandole a operazioni di sola lettura. L'utente fornisce solo il Cypher interno (MATCH/RETURN), il sistema genera automaticamente il wrapper SQL per Apache AGE.

---

## API

```
POST /graphs/{graph_id}/query/cypher
Header: X-API-Key (require_permission("read"))
```

### Request

```json
{
  "cypher": "MATCH (n:Person)-[r]->(m) WHERE n.name = 'Mario' RETURN n, r, m LIMIT 20",
  "output_format": "json"
}
```

- `cypher` (str, required): query Cypher contenente almeno una clausola RETURN.
- `output_format` (str, default `"json"`): formato di output. Valori supportati: `json`, `text`.

### Response (output_format=json)

```json
{
  "rows": [
    {"n": {"id": "person_mario", "name": "Mario"}, "r": {"type": "knows"}, "m": {"id": "org_acme"}},
  ],
  "columns": ["n", "r", "m"],
  "count": 1
}
```

### Response (output_format=text)

```json
{
  "rows": [],
  "columns": ["n", "r", "m"],
  "count": 1,
  "formatted": "n                    | r              | m\n---------------------|----------------|---\n{id: person_mario..} | {type: knows}  | ..."
}
```

---

## Validazione read-only (keyword blocklist)

Prima dell'esecuzione, il Cypher viene validato per bloccare operazioni di scrittura.

### Keyword bloccate

```
CREATE, MERGE, SET, DELETE, DETACH, REMOVE, DROP, CALL
```

### Logica di validazione

1. Normalizza il Cypher rimuovendo stringhe letterali (contenuto tra apici singoli/doppi) per evitare falsi positivi su valori come `"DELETE this file"`.
2. Cerca le keyword come token interi (word boundary, `\b`) case-insensitive.
3. Match trovato → `422 Unprocessable Entity` con messaggio che indica la keyword bloccata.
4. Rifiuta `RETURN *` (impossibile determinare le colonne).
5. Rifiuta query senza `RETURN` (inutili per un endpoint di lettura).

---

## Parser RETURN clause

Il parser estrae i nomi delle colonne dall'ultimo `RETURN` della query Cypher per generare la dichiarazione AGE `AS (col1 agtype, col2 agtype, ...)`.

### Regole di estrazione nome colonna

| Espressione RETURN | Nome colonna |
|---|---|
| `n` | `n` |
| `n.id` | `id` |
| `count(n) AS cnt` | `cnt` |
| `n.name AS nome` | `nome` |
| `type(r)` | `col_0` (funzione senza alias → fallback) |

### Logica

1. Trova l'ultimo `RETURN` (case-insensitive, fuori da stringhe letterali).
2. Splitta per `,` rispettando le parentesi (per non rompere espressioni come `count(n, m)`).
3. Per ogni item:
   - Se ha `AS alias` → usa `alias`.
   - Se è un identificatore semplice (`n`) → usa quello.
   - Se è property access (`n.prop`) → usa `prop`.
   - Altrimenti → `col_N` (fallback indicizzato).
4. Se il parsing fallisce → `422` con messaggio descrittivo.

Il parser è una funzione pura, facilmente testabile in unit test.

---

## Integrazione AGE

Il Cypher validato viene wrappato nel template SQL per AGE:

```sql
SELECT * FROM cypher('graph_{id}', $$ {cypher} $$) AS (col1 agtype, col2 agtype, ...)
```

Eseguito tramite `age_execute()` esistente (psycopg2, thread pool executor). I valori agtype nelle righe vengono deserializzati in oggetti Python (dict/list/scalari) via `json.loads`.

---

## Formatter opzionale

Per `output_format` diverso da `json`, le righe vengono convertite in stringa con un formatter minimale dedicato (non il registry dei subgraph formatter, che aspetta un oggetto `Subgraph`).

In v1 supportiamo:
- `json` (default): response strutturata con `rows`, `columns`, `count`.
- `text`: tabella ASCII nella chiave `formatted`.

Altri formati (`markdown`, `dot`) non hanno senso per righe Cypher arbitrarie e restituiscono `422`.

---

## File coinvolti

| File | Azione |
|---|---|
| `mnemosine/models/query.py` | Nuovi modelli `CypherQueryRequest`, `CypherQueryResponse` |
| `mnemosine/api/routers/query.py` | Nuovo endpoint `POST /{graph_id}/query/cypher` |
| `mnemosine/retrieval/cypher.py` | **Nuovo file**: validatore, parser RETURN, executor |
| `mnemosine/exceptions.py` | Nuova `CypherValidationError` |
| `tests/unit/test_cypher.py` | Unit test per validatore e parser |

---

## Decisioni esplicite

- **Solo keyword blocklist** per la sicurezza read-only (niente transaction rollback o DB role separato in v1).
- **Parser regex** per il RETURN clause (Approccio A: nomi semantici con fallback `col_N`).
- **Nessun supporto** per `RETURN *` o query senza `RETURN`.
- **Formatter dedicato** per output text, separato dal registry dei subgraph formatter.
