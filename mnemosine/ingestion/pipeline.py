from __future__ import annotations

import asyncio
import json

import structlog
from celery import Celery

from mnemosine.config import settings
from mnemosine.db.age import merge_edge, merge_entity
from mnemosine.db.postgres import close_pool, execute, fetch_one
from mnemosine.db.vector import upsert_embedding, vector_search
from mnemosine.exceptions import OntologyNotFoundError
from mnemosine.ingestion.chunker import chunk_text
from mnemosine.ingestion.resolver import resolve_entities
from mnemosine.llm.client import LLMClient
from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput
from mnemosine.models.graph import LLMConfig

logger = structlog.get_logger()

celery_app = Celery(
    "mnemosine",
    broker=settings.redis_url,
    backend=settings.redis_url,
)


async def run_ingestion(
    graph_id: str,
    text: str,
    llm_config_dict: dict[str, object],
    metadata: dict[str, list[str]] | None = None,
) -> dict[str, int]:
    """Run the full ingestion pipeline for a piece of text.

    Chunks the text, extracts entities/relations via LLM (with entity seeding),
    resolves against existing entities, and writes to AGE + pgvector.

    Args:
        graph_id: UUID string of the target knowledge graph.
        text: Raw text content to ingest.
        llm_config_dict: LLMConfig serialised as a dict.
        metadata: Optional metadata to attach to all extracted entities.
            Values must already be normalized to list[str].

    Returns:
        Dict with 'entities_created' and 'relations_created' counts.
    """
    llm_config = LLMConfig.model_validate(llm_config_dict)
    client = LLMClient(llm_config)

    ontology_row = await fetch_one(
        "SELECT yaml_content FROM mnemosine_mgmt.ontologies WHERE graph_id = $1",
        graph_id,
    )
    if ontology_row is None:
        raise OntologyNotFoundError(f"No ontology found for graph {graph_id}")
    ontology_yaml: str = str(ontology_row["yaml_content"])

    chunks = chunk_text(text)
    total_entities = 0
    total_relations = 0

    for chunk in chunks:
        chunk_embedding = await client.embed(chunk.text)

        nearby = await vector_search(graph_id, chunk_embedding, top_k=20)
        existing: list[ExtractionEntity] = [
            ExtractionEntity.model_validate(
                {
                    "id": str(r["entity_id"]),
                    "name": str(r["entity_name"]),
                    "class": str(r["entity_class"]),
                    "text_span": "",
                    "description": "",
                    "properties": {},
                }
            )
            for r in nearby
        ]

        extracted = await client.extract(
            text=chunk.text,
            ontology_yaml=ontology_yaml,
            existing_entities=[{"id": e.id, "class_": e.class_, "name": e.name} for e in existing],
        )

        resolved = resolve_entities(extracted.entities, existing)
        resolved_output = ExtractionOutput(entities=resolved, relations=extracted.relations)

        embeddings: dict[str, list[float]] = {}
        for entity in resolved_output.entities:
            embeddings[entity.id] = await client.embed(entity.description)

        for entity in resolved_output.entities:
            props: dict[str, object] = {
                "id": entity.id,
                "name": entity.name,
                "_description": entity.description,
                **entity.properties,
                **(metadata or {}),
            }
            await merge_entity(graph_id, entity.id, entity.class_, props)
            total_entities += 1
            if entity.id in embeddings:
                await upsert_embedding(
                    graph_id,
                    entity.id,
                    entity.name,
                    entity.class_,
                    entity.description,
                    embeddings[entity.id],
                    metadata=metadata or {},
                )

        for relation in resolved_output.relations:
            await merge_edge(graph_id, relation.from_id, relation.to_id, relation.relation)
            total_relations += 1

    return {"entities_created": total_entities, "relations_created": total_relations}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)  # type: ignore[misc, unused-ignore]
def ingest_task(
    self: object,
    graph_id: str,
    text: str,
    llm_config_dict: dict[str, object],
    job_id: str,
    metadata: dict[str, list[str]] | None = None,
) -> None:
    """Celery task: run ingestion and update job status in the DB."""

    async def _run() -> None:
        try:
            await execute(
                "UPDATE mnemosine_mgmt.ingestion_jobs SET status='running' WHERE id=$1",
                job_id,
            )
            try:
                result = await run_ingestion(graph_id, text, llm_config_dict, metadata)
                await execute(
                    """UPDATE mnemosine_mgmt.ingestion_jobs
                       SET status='completed', completed_at=now(), result=$1
                       WHERE id=$2""",
                    json.dumps(result),
                    job_id,
                )
            except Exception as exc:
                await execute(
                    """UPDATE mnemosine_mgmt.ingestion_jobs
                       SET status='failed', completed_at=now(), error=$1
                       WHERE id=$2""",
                    str(exc),
                    job_id,
                )
                raise
        finally:
            await close_pool()

    asyncio.run(_run())
