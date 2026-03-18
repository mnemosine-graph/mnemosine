# Mnemosine Phase 1 — Auth & BYOK Design

**Data:** 2026-03-18
**Stato:** Approvato

---

## 1. Contesto e obiettivo

Aggiungere autenticazione utenti self-service e un free tier BYOK (Bring Your Own API Key) a Mnemosine, trasformandolo in un prodotto SaaS multi-utente.

**Scope di questo documento:** autenticazione utenti + BYOK free tier. La landing page è trattata separatamente.

**Non in scope:** org/team, billing, managed LLM.

---

## 2. Modello utente

- Un utente = un account personale. Nessun concetto di organizzazione o team.
- I graph appartengono all'utente che li ha creati (`owner_id`).
- Le API key appartengono all'utente che le ha create (`owner_id`).
- Il meccanismo esistente di API key + role binding gestisce l'ACL per condividere accesso ai graph tra utenti — nessuna modifica necessaria.

---

## 3. Autenticazione

### 3.1 Provider OAuth

- **Google** e **GitHub** come unici provider.
- Nessuna gestione di password — autenticazione delegata interamente ai provider.

### 3.2 Sessione — JWT stateless

- Dopo il callback OAuth, il backend emette un **JWT firmato** (`user_id`, scadenza 7 giorni).
- Nessun refresh token in v1 — alla scadenza l'utente ri-effettua il login OAuth (flusso trasparente nel browser se la sessione Google/GitHub è ancora attiva).
- L'Admin UI salva il JWT in `localStorage` e lo invia su ogni richiesta come `Authorization: Bearer <token>`.
- Se il server risponde `401`, l'Admin UI cancella il token e fa redirect a `/login`.

**Trasferimento token dopo callback OAuth:**
Il backend non mette il JWT direttamente nell'URL (rischio di esposizione in log e browser history). Flusso sicuro:
1. Il backend emette un **one-time code** a breve scadenza (30s), lo salva in Redis, lo passa nell'URL di redirect: `/dashboard?otp=<code>`.
2. L'Admin UI, al mount, fa `POST /auth/token { "otp": "<code>" }` → riceve il JWT nella response body.
3. Il JWT viene salvato in `localStorage`. Il codice OTP è monouso e scade dopo 30s.

**CSRF:** FastAPI-Users gestisce il parametro `state` OAuth automaticamente — i callback senza `state` valido vengono rifiutati.

### 3.3 Libreria

**FastAPI-Users** — gestisce OAuth, tabelle `users` e `oauth_accounts`, emissione JWT. Tutto self-hosted nel PostgreSQL esistente.

### 3.4 Architettura — Hybrid (due personas)

| Persona | Metodo auth | Accesso |
|---|---|---|
| Operatore piattaforma | `X-Master-Key` (env var) | Tutto, nessun filtro (invariato) |
| Utente SaaS | `Authorization: Bearer <JWT>` | Solo le proprie risorse |
| Agente / integrazione | `X-Api-Key` + role binding | Singolo graph (invariato) |

Il master key rimane per deploy self-hosted e operazioni di piattaforma. Nessun breaking change.

---

## 4. Schema DB — Migration 006

Tutte le tabelle nel schema `mnemosine_mgmt`.

### 4.1 Nuova tabella `users`

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.users (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email        TEXT UNIQUE NOT NULL,
    display_name TEXT,
    avatar_url   TEXT,
    is_active    BOOLEAN NOT NULL DEFAULT true,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 4.2 Nuova tabella `oauth_accounts`

Gestita da FastAPI-Users. Schema allineato al modello ORM di default di FastAPI-Users (includere tutti i campi per evitare mismatch).

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.oauth_accounts (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    oauth_name    TEXT NOT NULL,       -- "google" | "github"
    account_id    TEXT NOT NULL,       -- ID presso il provider
    access_token  TEXT NOT NULL,
    expires_at    INTEGER,             -- Unix timestamp, nullable se il provider non lo espone
    refresh_token TEXT,                -- nullable (Google lo fornisce, GitHub no)
    UNIQUE (oauth_name, account_id)
);
```

### 4.3 Modifiche a tabelle esistenti

```sql
-- I graph appartengono a un utente
ALTER TABLE mnemosine_mgmt.graphs
    ADD COLUMN owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE SET NULL;

-- Le API key appartengono a un utente
ALTER TABLE mnemosine_mgmt.api_keys
    ADD COLUMN owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE;
```

Graph e API key esistenti avranno `owner_id = NULL` — visibili solo via master key, comportamento invariato.

### 4.4 Nuova tabella `user_limits`

Quote per utente, popolate alla registrazione con i valori della config.

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_limits (
    user_id                        UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    tier                           TEXT NOT NULL DEFAULT 'free',
    max_graphs                     INTEGER NOT NULL DEFAULT 3,
    max_api_keys                   INTEGER NOT NULL DEFAULT 5,
    max_ingestion_jobs_per_month   INTEGER NOT NULL DEFAULT 50
);
```

---

## 5. Auth flow

### 5.1 Primo login

1. L'utente clicca "Login con Google" nell'Admin UI.
2. Browser → `GET /auth/google` → redirect a Google (con parametro `state` gestito da FastAPI-Users).
3. Google → callback `GET /auth/google/callback?code=…&state=…`.
4. FastAPI verifica `state`, scambia il `code` per access token, fetcha il profilo utente.
5. Upsert in `users` + `oauth_accounts`. Se utente nuovo: inserisce `user_limits` con i default della config.
6. Genera un **one-time code** (UUID), lo salva in Redis con TTL 30s, fa redirect a `/dashboard?otp=<code>`.
7. Admin UI fa `POST /auth/token { "otp": "<code>" }` → riceve `{ "access_token": "<JWT>" }`.
8. JWT salvato in `localStorage`. OTP invalidato (monouso).

### 5.2 Richieste autenticate

```
Authorization: Bearer <JWT>
```

FastAPI verifica la firma → estrae `user_id` → filtra le risorse per `owner_id` → controlla limiti dove necessario.

### 5.3 Scoping

Con JWT l'utente vede e gestisce **solo le proprie risorse**:

- `GET /graphs` → `WHERE owner_id = user_id`
- `GET /api-keys` → `WHERE owner_id = user_id`
- `POST /graphs` → imposta `owner_id`, controlla `max_graphs`
- `POST /api-keys` → imposta `owner_id`, controlla `max_api_keys`
- `POST /graphs/{id}/ingest` → controlla `max_ingestion_jobs_per_month` (vedi §5.4)

### 5.4 Conteggio job mensili

`ingestion_jobs_this_month` è calcolato on-the-fly alla creazione di ogni job — non è un contatore persistito:

```sql
SELECT COUNT(*) FROM mnemosine_mgmt.ingestion_jobs ij
JOIN mnemosine_mgmt.graphs g ON ij.graph_id = g.id
WHERE g.owner_id = :user_id
  AND date_trunc('month', ij.created_at) = date_trunc('month', now())
```

Se il conteggio ≥ `max_ingestion_jobs_per_month` → `429 Too Many Requests`. Il contatore si azzera automaticamente al cambio mese. La query è eseguita all'interno della transaction di creazione job per evitare race condition su burst simultanei.

---

## 6. Nuovi endpoint API

### 6.1 Auth (pubblici)

```
GET   /auth/google              → redirect a Google OAuth
GET   /auth/google/callback     → verifica state, emette OTP, redirect Admin UI
GET   /auth/github              → redirect a GitHub OAuth
GET   /auth/github/callback     → verifica state, emette OTP, redirect Admin UI
POST  /auth/token               → scambia OTP monouso → JWT (body: { "otp": "..." })
```

### 6.2 Utente autenticato

```
GET    /me     → profilo + utilizzo limiti correnti
DELETE /me     → cancella account e tutte le risorse associate
```

**Response `GET /me`:**

```json
{
  "id": "uuid",
  "email": "user@example.com",
  "display_name": "Mario Rossi",
  "avatar_url": "https://...",
  "tier": "free",
  "limits": {
    "max_graphs": 3,
    "graphs_used": 1,
    "max_ingestion_jobs_per_month": 50,
    "ingestion_jobs_this_month": 7,
    "max_api_keys": 5,
    "api_keys_used": 2
  }
}
```

### 6.3 Errore limite superato

```
HTTP 429 Too Many Requests
{ "error": "limit_exceeded", "limit": "max_graphs", "max": 3 }
```

### 6.4 Semantica `DELETE /me`

La cancellazione è **asincrona** — avviata come Celery task per gestire la pulizia AGE + pgvector:

1. L'account utente viene immediatamente marcato `is_active = false` (impedisce nuovi login e richieste).
2. Un Celery task esegue:
   - Revoca dei job Celery in-flight per i graph dell'utente (via `app.control.revoke`).
   - Drop dei named graph AGE per ogni `graph_id` dell'utente.
   - Delete dei record `node_embeddings` per ogni `graph_id`.
   - Delete cascade DB: `graphs` → `ingestion_jobs`, `ontologies`, `role_bindings`, `api_keys` (via FK).
   - Delete `users` row → cascade a `oauth_accounts`, `user_limits`.
3. Response immediata: `202 Accepted { "message": "Account deletion in progress" }`.

---

## 7. Configurazione

Nuove variabili in `mnemosine/config.py` (pydantic-settings):

```python
# OAuth providers
google_client_id: str = ""
google_client_secret: str = ""
github_client_id: str = ""
github_client_secret: str = ""

# JWT — obbligatorio (generare con: openssl rand -hex 32)
jwt_secret: str  # REQUIRED, nessun default

# JWT expiry
jwt_expiry_seconds: int = 604800  # 7 giorni

# Free tier limits (default configurabili)
free_tier_max_graphs: int = 3
free_tier_max_api_keys: int = 5
free_tier_max_ingestion_jobs_per_month: int = 50
```

`jwt_secret` è **sempre obbligatorio** (nessun default). Se non si usa auth utenti, si può impostare un valore qualsiasi — non verrà usato finché nessun provider OAuth è configurato.

Validazione a startup via `model_validator`: se almeno un `*_client_id` è non-vuoto, allora `google_client_secret` / `github_client_secret` corrispondenti devono essere non-vuoti.

`user_limits` viene popolata con i valori della config al momento della registrazione. Modifiche future ai default non si propagano agli utenti esistenti — override manuale via master key se necessario.

---

## 8. Modifiche Admin UI

### 8.1 Nuove route

- `/login` — pagina login con bottoni "Continua con Google" e "Continua con GitHub"
- `/me` — pagina account con profilo e barre di utilizzo limiti

### 8.2 Auth guard

Tutte le route esistenti diventano protette: se non c'è JWT valido in `localStorage`, redirect a `/login`.

### 8.3 Navbar

Avatar + display name in alto a destra. Menu dropdown: link a `/me` + logout (cancella token, redirect a `/login`).

### 8.4 Client API

Il client HTTP dell'Admin UI aggiunge `Authorization: Bearer <token>` a ogni richiesta. Su risposta `401`, pulizia token e redirect a `/login`.

### 8.5 Flusso post-login

Al ritorno dal callback OAuth, l'Admin UI:
1. Legge `?otp=` dalla query string.
2. Fa `POST /auth/token { "otp": "..." }`.
3. Salva il JWT in `localStorage`, fa redirect a `/dashboard`.

---

## 9. BYOK — Configurazione LLM per utente

### 9.1 Modello

Ogni utente può impostare una **configurazione LLM di default** (extraction + embedding provider). I nuovi graph ereditano questi default automaticamente. L'override per-graph resta possibile passando `llm_config` esplicitamente al momento della creazione del graph.

La struttura è la stessa già usata in `graphs.llm_config`:

```json
{
  "extraction": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "api_key": "sk-..."
  },
  "embedding": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "text-embedding-3-small",
    "api_key": "sk-..."
  }
}
```

Le API key LLM sono cifrate a riposo (stessa logica già applicata a `graphs.llm_config`).

### 9.2 Schema DB — aggiunta a Migration 006

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_llm_config (
    user_id    UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    llm_config JSONB NOT NULL,   -- LLMConfig cifrata, stesso formato di graphs.llm_config
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 9.3 Endpoint

Tutti protetti da JWT (`Authorization: Bearer <JWT>`):

```
GET    /me/llm-config    → legge la config LLM corrente dell'utente
PUT    /me/llm-config    → imposta / aggiorna la config LLM (body: LLMConfig completo)
DELETE /me/llm-config    → rimuove la config LLM dell'utente
```

**Response `GET /me/llm-config`** — le API key sono mascherate nella response (mai esposte in chiaro):

```json
{
  "extraction": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "api_key": "sk-...****"
  },
  "embedding": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "text-embedding-3-small",
    "api_key": "sk-...****"
  }
}
```

Se non è stata impostata alcuna config → `404 Not Found`.

### 9.4 Flusso creazione graph

`POST /graphs` con JWT:

1. Se il body include `llm_config` → usata direttamente (override per-graph, comportamento invariato).
2. Se il body **non** include `llm_config` → si legge `user_llm_config` dell'utente e si usa come default.
3. Se il body non include `llm_config` **e** l'utente non ha un default impostato → `400 Bad Request`:
   ```json
   { "error": "llm_config_required", "message": "Set a default LLM config via PUT /me/llm-config or provide llm_config in the request body." }
   ```

La `llm_config` effettivamente salvata nel graph è sempre una copia — modifiche successive ai default utente non si propagano ai graph esistenti.

### 9.5 Admin UI — sezione BYOK

Nella pagina `/me`, sotto il profilo e i limiti, aggiungere una sezione **"LLM Provider"**:

- Form con i campi per extraction e embedding (provider, base_url, model, api_key)
- API key mostrate mascherate dopo il salvataggio
- Bottone "Salva" → `PUT /me/llm-config`
- Bottone "Rimuovi" → `DELETE /me/llm-config`
- Messaggio esplicativo: "Questa configurazione viene usata automaticamente quando crei un nuovo graph. Puoi sovrascriverla per singolo graph."

---

## 10. Dipendenze da aggiungere

```
fastapi-users[sqlalchemy]   # OAuth + JWT + user management
httpx-oauth                 # client OAuth (dipendenza di fastapi-users)
```

Redis è già presente nello stack (Celery broker) — usato anche per gli OTP.

---

## 11. Testing

Segue TDD — test prima dell'implementazione.

**Casi chiave:**

- **Upsert idempotente:** login ripetuto con lo stesso account OAuth non crea un secondo utente — aggiorna `access_token` in `oauth_accounts`.
- **Scoping:** un utente con JWT non vede graph con `owner_id` diverso o `NULL`.
- **Limite graphs:** al `max_graphs`-esimo graph consentito la creazione riesce; al `max_graphs + 1` torna `429`.
- **Limite job mensili:** al job `max_ingestion_jobs_per_month + 1` del mese corrente torna `429`; a inizio mese successivo la creazione torna consentita.
- **OTP monouso:** il secondo uso dello stesso OTP torna `401`.
- **OTP scaduto:** OTP usato dopo 30s torna `401`.
- **DELETE /me:** dopo cancellazione asincrona, il JWT dell'utente cancellato ritorna `401`; i graph AGE e i record pgvector sono rimossi.
- **BYOK — ereditarietà:** graph creato senza `llm_config` esplicito eredita la config utente; graph creato con `llm_config` esplicito usa quella, ignorando i default.
- **BYOK — assenza default:** `POST /graphs` senza `llm_config` e senza default utente ritorna `400` con `error: llm_config_required`.
- **BYOK — API key mascherate:** `GET /me/llm-config` non espone mai la API key in chiaro — solo ultimi 4 caratteri visibili.
- **BYOK — copia al graph:** modifica successiva a `PUT /me/llm-config` non modifica la `llm_config` di un graph già creato.
- **Unit:** mock OAuth callback, verifica enforcement limiti, verifica `model_validator` config.
- **Integration:** flusso completo con provider OAuth mockati (VCR cassette).

---

## 12. Fuori scope

- Org / team
- Billing e piani a pagamento
- Email di benvenuto / verifica email
- Revoca JWT anticipata (token blacklist)
- Refresh token / silent re-auth
- Admin UI per gestione utenti da parte dell'operatore
