from __future__ import annotations

import json

import litellm
import structlog

from mnemosine.models.extraction import ExtractionOutput
from mnemosine.models.graph import LLMConfig

logger = structlog.get_logger()

_EXTRACTION_SYSTEM_PROMPT = """\
Sei un sistema di estrazione di informazioni strutturate.
Usa l'ontologia seguente per identificare entità e relazioni nel testo.

<ontology>
{ontology_yaml}
</ontology>

{existing_entities_block}

Restituisci SOLO un oggetto JSON valido con questa struttura:
{{
  "entities": [
    {{"id": "class_slug", "name": "Nome", "class": "ClassName",
      "text_span": "testo originale", "properties": {{}}}}
  ],
  "relations": [
    {{"relation": "relName", "from_id": "id1", "to_id": "id2"}}
  ]
}}
"""


class LLMClient:
    """Wrapper around LiteLLM for extraction and embedding calls."""

    def __init__(self, config: LLMConfig) -> None:
        self._config = config

    async def extract(
        self,
        text: str,
        ontology_yaml: str,
        existing_entities: list[dict[str, object]],
    ) -> ExtractionOutput:
        """Extract entities and relations from text using the configured LLM.

        Retries up to 3 times if the response is not valid JSON or fails validation.
        Returns an empty ExtractionOutput if all retries fail.

        Args:
            text: The input text to extract from.
            ontology_yaml: YAML string of the ontology to guide extraction.
            existing_entities: Previously extracted entities for context/deduplication.

        Returns:
            Parsed ExtractionOutput with entities and relations.
        """
        existing_block = ""
        if existing_entities:
            lines = "\n".join(
                f"- {e.get('id')} ({e.get('class_', e.get('class', ''))}) → {e.get('name')}"
                for e in existing_entities
            )
            existing_block = (
                f"<existing_entities>\n{lines}\n</existing_entities>\n"
                "Riusa questi id se riconosci la stessa entità nel testo."
            )

        system = _EXTRACTION_SYSTEM_PROMPT.format(
            ontology_yaml=ontology_yaml,
            existing_entities_block=existing_block,
        )

        cfg = self._config.extraction
        for attempt in range(3):
            try:
                response = await litellm.acompletion(
                    model=cfg.model,
                    api_key=cfg.api_key,
                    api_base=cfg.base_url,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": text},
                    ],
                    response_format={"type": "json_object"},
                )
                raw = response.choices[0].message.content
                data = json.loads(raw)
                return ExtractionOutput.model_validate(data)
            except Exception as exc:
                logger.warning("extraction.retry", attempt=attempt, error=str(exc))
                if attempt == 2:
                    logger.error("extraction.failed", error=str(exc))
                    return ExtractionOutput(entities=[], relations=[])
        return ExtractionOutput(entities=[], relations=[])

    async def embed(self, text: str) -> list[float]:
        """Compute an embedding vector for the given text.

        Args:
            text: Text to embed.

        Returns:
            Embedding as a list of floats.
        """
        cfg = self._config.embedding
        response = await litellm.aembedding(
            model=cfg.model,
            api_key=cfg.api_key,
            api_base=cfg.base_url,
            input=[text],
            encoding_format="float",
        )
        item = response.data[0]
        if isinstance(item, dict):
            result: list[float] = item["embedding"]
        else:
            result = item.embedding
        return result
