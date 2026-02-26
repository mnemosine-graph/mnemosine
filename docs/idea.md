# mnemosine

Mnemosine è un software per la creazione ed interrogazioen di un knowledge graph. 

- E' una applicazione che si utilizza via API.
- Ha un set di api dedicato all'ingestion di contenuti, fornendo un ontologia nel formato @ontology-format.md mnemosine estrarrà tramite un LLM le entità e le relazioni dai contenuti in base ad una ontologia fornita nel formato descritto da @ontology-format.md 
- l'output dell'estrazione sarà in un formato json simile a @output.json le inserirà in un graph database ed i campi descrittivi indicizzati su un vector database.
- Il graph database e' POstgresSQL con le estensioni AGE e vector (pgvector).
- LLM usato per l'estrazioen deve essere configurabile.
- Le API di interrogazioen devono implementare diverse tecniche di retrieval come descritto in @GraphRAG Retrieval Techniques.md



  