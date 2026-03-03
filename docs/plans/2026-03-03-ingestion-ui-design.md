# Ingestion UI & Job Monitoring — Design Doc

**Date:** 2026-03-03
**Spec:** `specs/features/admin-ui/ingestion-and-job-monitoring.feature`

---

## Overview

Aggiungere all'admin UI la possibilità di ingerire file di testo in un graph e monitorare lo stato dei job di ingestion. Introduce React Router per la navigazione tra pagine.

---

## Routing e navigazione

**React Router v7** con `BrowserRouter`.

| Route | Pagina | Descrizione |
|---|---|---|
| `/` | redirect → `/retrieval` | |
| `/retrieval` | `GraphExplorer` | Pagina attuale (query testo + Cypher + visualizzazione) |
| `/ingestion` | `IngestionPage` | Nuova pagina (tabella job + upload file) |

**Navigazione:** Segmented control o menu nella header di `AppLayout`, accanto al graph selector. La voce "Ingestion" è visibile solo se l'utente ha permesso write sul graph selezionato.

**Permessi client-side:** Determinati tramite il nuovo endpoint `GET /graphs/{graph_id}/info` che ritorna il ruolo dell'utente sul graph. Master key → ruolo `master`.

---

## Endpoint `GET /graphs/{graph_id}/info`

Sostituisce `GET /graphs/{graph_id}/schema`. Ritorna:

```json
{
  "role": "writer",
  "entity_classes": ["Person", "Organization", ...],
  "relation_types": ["WORKS_FOR", "LOCATED_IN", ...],
  "properties": { "Person": ["name", "age"], ... }
}
```

- `role`: `reader` | `writer` | `admin` | `master`
- Il resto è identico alla response attuale di `/schema`
- Richiede: read permission

---

## Endpoint `GET /graphs/{graph_id}/jobs`

Nuovo endpoint per listare i job di ingestion di un graph.

- Ordinamento: `created_at` desc
- Richiede: write permission
- Response: array di job objects (stessa struttura di `GET /jobs/{job_id}`)

---

## Endpoint `POST /graphs/{graph_id}/ingest` — modifica a multipart

Il body passa da JSON a **multipart form**:

- `file`: UploadFile (il file uploadato)
- `metadata`: JSON string opzionale

Il backend:
1. Valida estensione (.txt, .md) e che il file non sia vuoto
2. Legge il contenuto testuale
3. Passa il testo alla pipeline di ingestion esistente

Questo prepara la strada per file binari (PDF, ecc.) in futuro senza cambiare l'interfaccia.

---

## Pagina Ingestion (frontend)

**Layout:** Full-width, contenuto centrato con max-width ~1200px.

### Componenti

**Tabella job** (Ant Design `Table`):
- Colonne: File name, Status (tag colorato), Created at, Completed at, Result (entity/relation count), Actions
- Ordinamento default: più recenti in cima
- Azione "Retry" visibile solo su job `failed`
- Polling automatico ogni ~5s per aggiornare gli stati dei job in corso
- Banner di errore sopra la tabella se il polling fallisce

**Modale upload** (Ant Design `Modal` + `Upload.Dragger`):
- Area drag-and-drop + file selector
- Accetta solo `.txt` e `.md`
- Validazione client-side: tipo file + dimensione > 0 bytes → errore inline nella modale
- Bottone "Submit" che manda ogni file come multipart a `POST /graphs/{graph_id}/ingest`
- Risultati parziali: job partiti con successo vanno in tabella, errori mostrati nella modale
- Un job per file

---

## File coinvolti

### Nuovi file frontend
- `admin-ui/src/pages/IngestionPage.tsx` — tabella job + bottone add file
- `admin-ui/src/components/ingestion/UploadModal.tsx` — modale drag-and-drop con validazione

### Modifiche frontend
- `admin-ui/src/App.tsx` — aggiunta React Router, route /retrieval e /ingestion
- `admin-ui/src/components/layout/AppLayout.tsx` — navigazione tra pagine nella header
- `admin-ui/src/api/client.ts` — nuovi metodi: `getGraphInfo()`, `listJobs()`, `ingest()` (multipart)
- `admin-ui/src/api/types.ts` — nuovi tipi per info response, job, ingest

### Modifiche backend
- `mnemosine/api/routers/schema.py` → rinominato/modificato per `GET /graphs/{graph_id}/info`
- `mnemosine/api/routers/ingest.py` — body da JSON a multipart + nuovo `GET /graphs/{graph_id}/jobs`
- `mnemosine/api/main.py` — aggiornamento mount router se rinominato
- Modelli response aggiornati dove necessario

### Dipendenze
- `react-router-dom` (frontend, nuova)
- Nessuna nuova dipendenza backend
