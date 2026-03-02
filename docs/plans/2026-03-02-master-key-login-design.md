# Master Key Login — Admin UI Design

**Data:** 2026-03-02
**Stato:** approvato

---

## Problema

Il login dell'admin UI accetta solo API key (`X-API-Key`). La master key (`X-Master-Key`) non è supportata come credenziale di accesso, pur essendo necessaria per le operazioni admin (gestione API key, role bindings) e per accedere all'UI senza dover prima creare una API key con i permessi giusti.

## Obiettivo

Consentire il login con master key dall'admin UI, con accesso completo a tutti i grafi e alle operazioni admin.

---

## Design

### Frontend

**`LoginPage.tsx`**
Aggiunge un controllo `Segmented` (Ant Design) con due opzioni: `API Key` e `Master Key`. Il placeholder del campo input cambia di conseguenza. La logica di submit rimane invariata — passa la chiave e il tipo al callback `onLogin`.

**`useAuth.tsx`**
`AuthState` si estende con `authType: "api_key" | "master_key"`. Salvato in `sessionStorage` insieme alla chiave. Il context espone `authType`.

**`client.ts`**
`ApiClient` accetta `authType` in costruzione. Se `"master_key"`, ogni request usa l'header `X-Master-Key`; altrimenti `X-API-Key` (comportamento attuale invariato).

### Backend

**`mnemosine/api/deps.py`**
`check_permission` (e qualsiasi dipendenza che valida l'accesso per graph) riceve opzionalmente anche l'header `X-Master-Key`. Se presente e valido, il controllo role bindings viene bypassato e viene restituito accesso completo. Il path di validazione API key normale rimane invariato.

Nessun nuovo endpoint, nessuna migration DB.

---

## File coinvolti

| File | Modifica |
|------|----------|
| `admin-ui/src/pages/LoginPage.tsx` | Aggiunge toggle Segmented API Key / Master Key |
| `admin-ui/src/hooks/useAuth.tsx` | Aggiunge `authType` allo stato e sessionStorage |
| `admin-ui/src/api/client.ts` | Invia header corretto in base a `authType` |
| `mnemosine/api/deps.py` | Bypass role binding check se X-Master-Key valida |

---

## Non incluso

- Persistenza del login tra sessioni (già gestita via sessionStorage, invariato)
- Nuovo endpoint di autenticazione / JWT
- Cambi al DB o alle migration
