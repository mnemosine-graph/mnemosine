# Formato YAML per la Definizione di Ontologie di Dominio

Questo documento descrive il formato standard per definire ontologie da usare come contesto per l'estrazione di entità e relazioni da testi tramite LLM.

---

## Struttura generale

Un file di ontologia è un documento YAML con tre sezioni di primo livello:

```yaml
meta:
  # metadati dell'ontologia

classes:
  # definizione delle classi (tipi di entità)

relations:
  # definizione delle relazioni tra classi
```

---

## Sezione `meta`

Contiene informazioni descrittive sull'ontologia. Tutti i campi sono obbligatori.

```yaml
meta:
  name: string          # nome breve dell'ontologia (es. "medical", "legal")
  description: string   # descrizione del dominio coperto
  version: string       # versione nel formato semver (es. "1.0.0")
  language: string      # lingua attesa nei testi (es. "it", "en")
```

**Esempio:**

```yaml
meta:
  name: medical
  description: "Ontologia per l'estrazione di entità da referti e cartelle cliniche in italiano"
  version: "1.0.0"
  language: it
```

---

## Sezione `classes`

Definisce le classi dell'ontologia, ovvero i tipi di entità che l'LLM deve riconoscere ed estrarre dal testo.

Ogni classe è una chiave della mappa `classes`, con nome in **PascalCase**.

```yaml
classes:
  NomeClasse:
    description: string       # [obbligatorio] cosa rappresenta questa classe
    examples:                 # [facoltativo, raccomandato] come appare nel testo
      - string
    properties:               # [obbligatorio] attributi dell'entità estratta
      - name: id              # [riservato, obbligatorio] identificativo univoco dell'istanza
        type: string          #   generato dall'LLM in estrazione con il pattern nomeClasse_slug_nome
        required: true        #   es. "patient_mario_rossi" — usato nelle relazioni per referenziare le entità
      - name: name            # [riservato, obbligatorio] etichetta leggibile nel grafo
        type: string          #   tipicamente il valore più rappresentativo dell'entità
        required: true        #   es. "Mario Rossi", "Asma bronchiale"
      - name: string          # altre proprietà di dominio in snake_case
        type: string
        required: boolean
        description: string   # [facoltativo]
        example: string       # [facoltativo]
```

### Tipi supportati per le proprietà

| Tipo | Descrizione | Esempio di valore |
|---|---|---|
| `string` | Testo libero | `"Mario Rossi"` |
| `integer` | Numero intero | `42` |
| `float` | Numero decimale | `3.14` |
| `boolean` | Vero/falso | `true` |
| `date` | Data (ISO 8601) | `"2024-03-15"` |
| `datetime` | Data e ora (ISO 8601) | `"2024-03-15T10:30:00"` |
| `enum[v1, v2, ...]` | Valore da una lista fissa | `"mild"` |

### Esempio di classe

```yaml
classes:
  Patient:
    description: "Persona che riceve cure o è oggetto di un referto medico"
    examples:
      - "il paziente"
      - "la paziente"
      - "il soggetto"
      - "la signora Rossi"
    properties:
      - name: id
        type: string
        required: true
        example: "patient_mario_rossi"
      - name: name
        type: string
        required: true
        example: "Mario Rossi"
      - name: full_name
        type: string
        required: false
        description: "Nome e cognome del paziente"
        example: "Mario Rossi"
      - name: age
        type: integer
        required: false
        example: "45"
      - name: gender
        type: enum[male, female, unknown]
        required: false
```

---

## Sezione `relations`

Definisce le relazioni binarie tra classi. Ogni relazione descrive un legame semantico tra un'entità di partenza (`domain`) e una di arrivo (`range`).

Ogni relazione è una chiave della mappa `relations`, con nome in **camelCase**.

```yaml
relations:
  nomeRelazione:
    description: string     # [obbligatorio] cosa significa questa relazione
    domain:                 # [obbligatorio] classi di partenza (una o più, devono esistere in `classes`)
      - string
    range:                  # [obbligatorio] classi di arrivo (una o più, devono esistere in `classes`)
      - string
    examples:               # [facoltativo, raccomandato] espressioni linguistiche che segnalano la relazione
      - string
```

### Esempio di relazione

```yaml
relations:
  hasDiagnosis:
    description: "Collega un paziente alla diagnosi ricevuta"
    domain:
      - Patient
    range:
      - Diagnosis
    examples:
      - "è stato diagnosticato con"
      - "presenta"
      - "soffre di"
      - "diagnosi di"

  treatedWith:
    description: "Collega una diagnosi al trattamento farmacologico usato"
    domain:
      - Diagnosis
    range:
      - Drug
    examples:
      - "trattato con"
      - "in terapia con"
      - "si prescrive"
```

---

## Esempio completo

```yaml
meta:
  name: medical
  description: "Ontologia per l'estrazione di entità da referti clinici in italiano"
  version: "1.0.0"
  language: it

classes:
  Patient:
    description: "Persona che riceve cure o è oggetto di un referto medico"
    examples:
      - "il paziente"
      - "la signora"
      - "il soggetto"
    properties:
      - name: id
        type: string
        required: true
        example: "patient_mario_rossi"
      - name: name
        type: string
        required: true
        example: "Mario Rossi"
      - name: full_name
        type: string
        required: false
        example: "Mario Rossi"
      - name: age
        type: integer
        required: false
      - name: gender
        type: enum[male, female, unknown]
        required: false

  Diagnosis:
    description: "Condizione medica o patologia identificata nel paziente"
    examples:
      - "diagnosi di"
      - "affetto da"
      - "quadro di"
    properties:
      - name: id
        type: string
        required: true
        example: "diagnosis_asma_bronchiale"
      - name: name
        type: string
        required: true
        example: "Asma bronchiale"
      - name: icd_code
        type: string
        required: false
        description: "Codice ICD-10 se presente nel testo"
        example: "J45"
      - name: label
        type: string
        required: true
        example: "asma bronchiale"
      - name: severity
        type: enum[mild, moderate, severe, unknown]
        required: false

  Drug:
    description: "Farmaco o principio attivo menzionato nel testo"
    examples:
      - "in terapia con"
      - "assumendo"
      - "si prescrive"
    properties:
      - name: id
        type: string
        required: true
        example: "drug_amoxicillina"
      - name: name
        type: string
        required: true
        example: "Amoxicillina"
      - name: dosage
        type: string
        required: true
        example: "Amoxicillina"
      - name: dosage
        type: string
        required: false
        example: "500mg"
      - name: frequency
        type: string
        required: false
        example: "2 volte al giorno"

relations:
  hasDiagnosis:
    description: "Collega un paziente alla sua diagnosi"
    domain:
      - Patient
    range:
      - Diagnosis
    examples:
      - "è stato diagnosticato con"
      - "presenta"
      - "soffre di"

  isPrescribed:
    description: "Collega un paziente a un farmaco prescritto"
    domain:
      - Patient
    range:
      - Drug
    examples:
      - "in terapia con"
      - "assume"
      - "gli è stato prescritto"

  treatedWith:
    description: "Collega una diagnosi al farmaco usato per trattarla"
    domain:
      - Diagnosis
    range:
      - Drug
    examples:
      - "trattato con"
      - "terapia di riferimento"
```

---

## Regole e convenzioni

- I nomi delle classi sono in **PascalCase** (`Patient`, `DrugPrescription`).
- I nomi delle relazioni sono in **camelCase** (`hasDiagnosis`, `worksFor`).
- I nomi delle proprietà sono in **snake_case** (`full_name`, `icd_code`).
- I valori di `domain` e `range` in `relations` devono essere array e contenere solo chiavi esistenti in `classes`. Usare array anche quando la classe è una sola, per consistenza.
- Ogni classe deve dichiarare `id` e `name` come prime due proprietà dentro `properties`, prima di qualsiasi attributo di dominio. Sono proprietà riservate: `id` è l'identificativo univoco generato dall'LLM in estrazione (pattern `nomeClasse_slug_nome`, es. `patient_mario_rossi`), usato nelle relazioni per referenziare le istanze; `name` è l'etichetta leggibile che identifica l'entità nel grafo (es. "Mario Rossi", "Asma bronchiale").
- Aggiungere sempre almeno 2–3 `examples` per classe e relazione: migliorano significativamente la qualità dell'estrazione.
- La `description` deve essere in linguaggio naturale, non tecnico: viene letta direttamente dall'LLM.

---

## Come usare l'ontologia in un prompt

L'ontologia va inserita nel prompt di sistema come contesto, insieme alle istruzioni di estrazione. Esempio di struttura prompt:

```
Sei un sistema di estrazione di informazioni. 
Usa l'ontologia seguente per identificare entità e relazioni nel testo fornito.

<ontology>
[contenuto del file YAML]
</ontology>

Restituisci il risultato in JSON con questa struttura:
{
  "entities": [
    {
      "id": "patient_mario_rossi",
      "name": "Mario Rossi",
      "class": "NomeClasse",
      "text_span": "testo originale come appare nel documento",
      "properties": { ... }
    }
  ],
  "relations": [
    { "relation": "nomeRelazione", "from_id": "patient_mario_rossi", "to_id": "diagnosis_asma_bronchiale" }
  ]
}
```