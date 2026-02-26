# Mnemosine — CLAUDE.md

Servizio standalone per la creazione e interrogazione di knowledge graph tramite LLM.

**Design doc:** `docs/plans/2026-02-25-mnemosine-design.md`
**Implementation plan:** `docs/plans/2026-02-26-mnemosine-implementation.md`

---

## Stack

- **Python 3.12** — versione minima richiesta
- **FastAPI** — API HTTP
- **Celery + Redis** — task queue per ingestion asincrona
- **PostgreSQL 16 + Apache AGE + pgvector** — graph DB e vector DB
- **LiteLLM** — astrazione provider LLM (OpenAI-compatible + altri)
- **structlog** — logging strutturato
- **uv** — gestione dipendenze e virtualenv
- **Taskfile** — script di sviluppo, build, test

---

## Dipendenze

Usa sempre **uv** per gestire le dipendenze. Mai usare `pip install` direttamente.

```bash
uv add <package>           # aggiunge dipendenza a pyproject.toml
uv add --dev <package>     # aggiunge dipendenza di sviluppo
uv sync                    # sincronizza l'ambiente con pyproject.toml
uv run <comando>           # esegue un comando nell'ambiente virtuale
```

---

## Taskfile

Tutti gli script ricorrenti sono definiti nel `Taskfile.yml`. Comandi principali:

```bash
task dev          # avvia stack Docker Compose in modalità sviluppo
task test         # esegue tutti i test unitari
task test:int     # esegue integration tests (richiede Docker)
task lint         # ruff check + mypy
task format       # ruff format
task fix          # ruff check --fix + ruff format
task build        # build immagine Docker
task migrate      # applica le migration al DB
task worker       # avvia Celery worker in locale
```

---

## Linting e formatting

Usa **ruff** per lint e format, **mypy** per type checking. Entrambi obbligatori.

```bash
task lint    # equivale a: ruff check . && mypy mnemosine/
task fix     # equivale a: ruff check --fix . && ruff format .
```

Configurazione in `pyproject.toml`:
- `[tool.ruff]` per le regole lint
- `[tool.mypy]` per il type checking

Mypy è **bloccante**: errori di tipo devono essere risolti prima di committare.

---

## Pre-commit hooks

Il progetto usa **pre-commit**. Al primo setup:

```bash
uv run pre-commit install
```

Ad ogni commit vengono eseguiti automaticamente:
- `ruff check --fix`
- `ruff format`
- `mypy mnemosine/`

---

## Commit convention

Usa **Conventional Commits**:

```
feat: aggiunge endpoint di query con output_format
fix: corregge merge entità con id duplicato
chore: aggiorna dipendenze
test: aggiunge test per PCST strategy
docs: aggiorna design doc con sezione retrieval
refactor: estrae helper per serializzazione AGE
```

Formato: `<type>(<scope opzionale>): <descrizione breve in italiano o inglese>`

Tipi validi: `feat`, `fix`, `chore`, `test`, `docs`, `refactor`, `perf`, `ci`

---

## Logging

Usa **structlog** per tutti i log, mai `print()` o `logging` standard direttamente.

```python
import structlog
logger = structlog.get_logger()

logger.info("ingestion.started", graph_id=graph_id, job_id=job_id)
logger.error("extraction.failed", chunk_index=i, error=str(e))
```

Il formato del log è controllato dalla variabile d'ambiente `LOG_FORMAT`:
- `LOG_FORMAT=json` — output JSON strutturato (default in produzione/Docker)
- `LOG_FORMAT=console` — output leggibile a schermo (default in sviluppo)

---

## Configurazione e secrets

La configurazione è gestita da **pydantic-settings** in `mnemosine/config.py`.

Le variabili si leggono da:
1. Variabili d'ambiente (priorità massima)
2. File `.env` nella root del progetto (sviluppo locale)

Il file `.env` è **gitignored**. Usa `.env.example` come template.

Variabili principali:

```bash
DATABASE_URL=postgresql://mnemosine:mnemosine@localhost:5432/mnemosine
REDIS_URL=redis://localhost:6379/0
LOG_FORMAT=console   # json | console
```

Le API key LLM non sono variabili globali: sono configurate per-graph nel DB (`mnemosine_mgmt.graphs.llm_config`), crittografate a riposo.

---

## Testing

Framework: **pytest** con **pytest-asyncio** (modalità `auto`).

```bash
task test          # unit tests (nessun Docker richiesto)
task test:int      # integration tests (richiede docker-compose.test.yml up)
```

Convenzioni:
- Unit tests in `tests/unit/` — nessuna dipendenza esterna, tutto mockato
- Integration tests in `tests/integration/` — richiedono PostgreSQL + Redis reali
- I test LLM usano **VCR cassette** (`pytest-recording`) — mai chiamate LLM reali in CI
- Ogni modulo `mnemosine/x/y.py` ha il suo `tests/unit/test_y.py`

Segui sempre **TDD**: scrivi il test prima dell'implementazione.

---

## Struttura del progetto

```
mnemosine/
├── api/            # FastAPI app e routers
├── ingestion/      # pipeline di ingestion (chunker, extractor, resolver, writer)
├── retrieval/      # pipeline di retrieval (strategies, formatters)
│   ├── strategies/ # khop, hybrid, pcst — aggiungere nuove strategy qui
│   └── formatters/ # registry + formatter — aggiungere nuovi formati qui
├── db/             # helpers PostgreSQL, AGE, pgvector
├── llm/            # wrapper LiteLLM
└── models/         # modelli Pydantic condivisi
```

---

## Estensibilità

**Nuova retrieval strategy:**
1. Crea `mnemosine/retrieval/strategies/nome.py` che implementa `RetrievalStrategy`
2. Registrala in `mnemosine/retrieval/pipeline.py` nel dizionario `STRATEGIES`

**Nuovo output formatter:**
1. Crea `mnemosine/retrieval/formatters/nome_fmt.py`
2. Decora la classe con `@formatter_registry.register("nome")`
3. Importa il modulo in `mnemosine/retrieval/formatters/registry.py`

---

## Best practice Python

### Type hints

Annota sempre i parametri e il return type di ogni funzione. Non annotare le variabili locali salvo che il tipo non sia ovvio dal contesto.

```python
# CORRETTO
async def get_seed_entities(
    graph_id: str,
    query_embedding: list[float],
    top_k: int = 10,
) -> list[SubgraphEntity]:
    results = await vector_search(graph_id, query_embedding, top_k)  # tipo ovvio
    return [SubgraphEntity(...) for r in results]

# SBAGLIATO — annotazioni ridondanti sulle variabili locali
async def get_seed_entities(...) -> list[SubgraphEntity]:
    results: list[dict] = await vector_search(...)
    entities: list[SubgraphEntity] = [SubgraphEntity(...) for r in results]
    return entities
```

Usa `from __future__ import annotations` in cima a ogni file per abilitare le forward reference senza virgolette.

Preferisci la sintassi moderna (Python 3.10+):
- `X | Y` invece di `Optional[X]` o `Union[X, Y]`
- `list[str]` invece di `List[str]`
- `dict[str, int]` invece di `Dict[str, int]`

---

### Eccezioni

Il progetto usa una **gerarchia di eccezioni custom** con base `MnemosinError`.

```python
# mnemosine/exceptions.py
class MnemosinError(Exception):
    """Eccezione base del progetto."""

class GraphNotFoundError(MnemosinError): ...
class OntologyNotFoundError(MnemosinError): ...
class ExtractionError(MnemosinError): ...
class RetrievalError(MnemosinError): ...
class FormatterError(MnemosinError): ...
```

Regole:
- Solleva eccezioni specifiche dal dominio, non `ValueError` o `RuntimeError` generici
- I router FastAPI catturano `MnemosinError` e la traducono in `HTTPException`
- Non usare eccezioni per il flusso normale: usa `None` o un result type
- Includi sempre un messaggio descrittivo con i valori rilevanti

```python
# CORRETTO
raise GraphNotFoundError(f"Graph '{graph_id}' not found")

# SBAGLIATO
raise ValueError("not found")
raise Exception("errore")
```

---

### Docstring

Usa **Google style** su tutte le funzioni e metodi pubblici (non preceduti da `_`).

```python
async def run_retrieval(
    graph_id: str,
    request: QueryRequest,
    llm_config_dict: dict,
) -> QueryResponse:
    """Esegue la pipeline di retrieval sul knowledge graph specificato.

    Args:
        graph_id: UUID del knowledge graph da interrogare.
        request: Parametri della query (strategy, options, output_format).
        llm_config_dict: Configurazione LLM del graph serializzata come dict.

    Returns:
        QueryResponse con subgraph formattato e, se richiesta, la risposta generata.

    Raises:
        GraphNotFoundError: Se il graph non esiste.
        FormatterError: Se output_format non è registrato.
    """
```

Non scrivere docstring su:
- Funzioni/metodi privati (prefisso `_`) a meno che la logica non sia complessa
- Proprietà ovvie
- Override di metodi astratti se la firma è autoesplicativa

---

### Struttura del codice

**Imports:** ordine gestito da ruff. Tre blocchi separati da riga vuota:
1. stdlib
2. dipendenze terze parti
3. moduli interni (`mnemosine.*`)

**Funzioni corte:** se una funzione supera ~40 righe, valuta di estrarla.

**Niente magic number:** costanti con nome in `UPPER_SNAKE_CASE` a livello di modulo.

```python
# CORRETTO
DEFAULT_CHUNK_SIZE = 600
DEFAULT_OVERLAP = 60
SIMILARITY_THRESHOLD = 0.92

# SBAGLIATO
chunks = chunk_text(text, 600, 60)
```

**Async fino in fondo:** se una funzione fa I/O, deve essere `async`. Non chiamare codice sincrono bloccante in una coroutine — usa `asyncio.run_in_executor` (già usato per AGE/psycopg2).

**Pydantic per i dati in ingresso, dataclass per i dati interni:**
- Usa `BaseModel` Pydantic per request/response API e per dati che arrivano dall'esterno (LLM, DB)
- Usa `@dataclass` per strutture dati interne pure (es. `Chunk`, `Subgraph`)

---

## Docker

```bash
task dev      # docker compose up --build
task build    # docker compose build
```

Servizi: `api`, `worker`, `redis`, `postgres`

Per i test di integrazione:

```bash
docker compose -f docker-compose.test.yml up -d
task test:int
docker compose -f docker-compose.test.yml down
```
