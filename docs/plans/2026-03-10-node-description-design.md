# Design: Campo `_description` per indicizzazione semantica dei nodi

**Data:** 2026-03-10
**Stato:** Approvato

## Problema

Attualmente i nodi vengono indicizzati semanticamente tramite `"{name} {property_values}"`. Questo produce embedding di qualità variabile: il nome da solo è spesso ambiguo e le proprietà dipendono dall'ontologia. Non esiste un campo dedicato alla rappresentazione semantica dell'entità.

## Soluzione

Aggiungere un campo `_description` a ogni nodo, generato dall'LLM durante l'estrazione, che fornisce una descrizione contestuale dell'entità in 1-2 frasi. Questo campo diventa l'unico testo usato per generare gli embedding.

## Modifiche

### 1. Estrazione (prompt LLM)

Il prompt di estrazione viene aggiornato per richiedere un campo `description` su ogni entità. La description deve essere una frase concisa che descrive l'entità nel contesto del testo sorgente, indipendentemente dall'ontologia.

`ExtractionEntity` aggiornato:

```python
class ExtractionEntity(BaseModel):
    id: str
    name: str
    class_: str = Field(alias="class")
    text_span: str
    description: str          # descrizione semantica generata dall'LLM
    properties: dict[str, object]
```

### 2. Storage

**AGE:** la description viene salvata come proprietà `_description` del nodo (prefisso underscore per distinguerla dalle proprietà ontologiche).

**pgvector:** nuova colonna `description TEXT NOT NULL` nella tabella `mnemosine_mgmt.node_embeddings`. Nuova migration `002_add_node_description.sql`.

### 3. Embedding

Il testo embeddato cambia da `"{name} {property_values}"` a `"{_description}"`. L'LLM ha il controllo completo sulla rappresentazione semantica.

### 4. Entity Resolution

Nessuna modifica strutturale. Il resolver beneficia automaticamente di embedding più ricchi per il matching semantico (cosine >= 0.92).

### 5. Retrieval

Nessuna modifica strutturale. Il seeder continua a fare vector search con embedding migliorati. I formatter possono opzionalmente mostrare la `_description`.

## File coinvolti

| Area | File |
|------|------|
| Modello estrazione | `mnemosine/models/extraction.py` |
| Prompt LLM | `mnemosine/llm/client.py` |
| Writer ingestion | `mnemosine/ingestion/writer.py` |
| Vector DB | `mnemosine/db/vector.py` |
| Migration | `mnemosine/db/migrations/002_add_node_description.sql` |
| AGE storage | `mnemosine/db/age.py` |
| Pipeline ingestion | `mnemosine/ingestion/pipeline.py` |
| Resolver | `mnemosine/ingestion/resolver.py` |
