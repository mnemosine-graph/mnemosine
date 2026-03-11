from __future__ import annotations

import json

import litellm
import structlog

from mnemosine.models.extraction import ExtractionOutput
from mnemosine.models.graph import LLMConfig

logger = structlog.get_logger()

_EXTRACTION_SYSTEM_PROMPT = """\
You are a helpful assistant that extracts structured information from text.
Use the following ontology to identify entities and relations in the text.

<ontology>
{ontology_yaml}
</ontology>

<existing_entities>
{existing_entities}
</existing_entities>

IMPORTANT: Reuse the ids of existing entities if you recognize the same entity in the text.

Return ONLY a valid JSON object with this structure:

{{
  "entities": [
    {{"id": "slug", "name": "Name", "class": "ClassName",
      "text_span": "original text",
      "description": "A concise 1-2 sentence description of this entity in context.",
      "properties": {{}}}}
  ],
  "relations": [
    {{"relation": "relName", "from_id": "id1", "to_id": "id2"}}
  ]
}}

The "description" field is REQUIRED for every entity. It should be a concise, self-contained
description (1-2 sentences) that captures who/what the entity is and its role in the text.
This description will be used for semantic search, so make it informative and specific.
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
        lines = ""
        if existing_entities:
            lines = "\n".join(
                f"- {e.get('id')} ({e.get('class_', e.get('class', ''))}) → {e.get('name')}"
                for e in existing_entities
            )

        system = _EXTRACTION_SYSTEM_PROMPT.format(
            ontology_yaml=ontology_yaml,
            existing_entities=lines,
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
