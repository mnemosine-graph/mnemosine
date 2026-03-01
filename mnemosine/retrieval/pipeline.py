from __future__ import annotations

import json

import litellm
import structlog

from mnemosine.db.age import fetch_nodes_by_ids
from mnemosine.llm.client import LLMClient
from mnemosine.models.graph import LLMConfig
from mnemosine.models.query import QueryRequest, QueryResponse
from mnemosine.retrieval.formatters.base import Subgraph
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.seeder import get_seed_entities
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.strategies.hybrid import HybridStrategy
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.pcst import PCSTStrategy

logger = structlog.get_logger()


async def _enrich_incomplete_entities(graph_id: str, subgraph: Subgraph) -> None:
    """Fetch class_ and properties from AGE for entities that still have empty data.

    Entities produced by vector search (isolated seeds, hybrid extras) arrive with
    class_='' and properties={} because the vector store does not hold that data.
    This step queries AGE to fill in the missing fields in-place.

    Args:
        graph_id: UUID of the knowledge graph.
        subgraph: Subgraph to enrich in place.
    """
    incomplete_ids = [e.id for e in subgraph.entities if not e.class_ or not e.properties]
    if not incomplete_ids:
        return

    rows = await fetch_nodes_by_ids(graph_id, incomplete_ids)
    entity_map = {e.id: e for e in subgraph.entities}

    for row in rows:
        raw = row.get("n")
        if raw is None:
            continue
        try:
            data: dict[str, object] = json.loads(str(raw))
        except (json.JSONDecodeError, TypeError):
            continue

        props = data.get("properties")
        if isinstance(props, dict):
            eid = str(props.get("id", ""))
            other_props = {k: v for k, v in props.items() if k not in ("id", "name")}
        else:
            eid = str(data.get("id", ""))
            other_props = {k: v for k, v in data.items() if k not in ("id", "name", "label")}

        entity = entity_map.get(eid)
        if entity is None:
            continue
        if not entity.class_:
            entity.class_ = str(data.get("label", ""))
        if not entity.properties:
            entity.properties = other_props


def _get_strategy(name: str) -> type[RetrievalStrategy]:
    strategies: dict[str, type[RetrievalStrategy]] = {
        "khop": KHopStrategy,
        "hybrid": HybridStrategy,
        "pcst": PCSTStrategy,
    }
    return strategies.get(name, HybridStrategy)


async def run_retrieval(
    graph_id: str,
    request: QueryRequest,
    llm_config_dict: dict[str, object],
) -> QueryResponse:
    """Execute the full retrieval pipeline for a query.

    Steps: embed query → seed entities → strategy → format → (optionally) generate answer.

    Args:
        graph_id: UUID string of the knowledge graph.
        request: Query parameters including strategy, options, and output format.
        llm_config_dict: LLMConfig serialised as a dict.

    Returns:
        QueryResponse with formatted subgraph and optional generated answer.
    """
    llm_config = LLMConfig.model_validate(llm_config_dict)
    client = LLMClient(llm_config)

    query_embedding = await client.embed(request.query)
    seeds = await get_seed_entities(graph_id, query_embedding, top_k=request.options.top_k)

    strategy_cls = _get_strategy(request.strategy)
    strategy = strategy_cls()
    subgraph: Subgraph = await strategy.retrieve(
        graph_id=graph_id,
        seed_entities=seeds,
        max_hops=request.options.max_hops,
        query_embedding=query_embedding,
        top_k=request.options.top_k,
    )
    await _enrich_incomplete_entities(graph_id, subgraph)

    formatted = formatter_registry.format(request.output_format, subgraph)

    answer: str | None = None
    if request.generate:
        subgraph_text = formatted if isinstance(formatted, str) else str(formatted)
        prompt = (
            f"Usa il seguente knowledge graph per rispondere alla domanda.\n\n"
            f"Knowledge graph:\n{subgraph_text}\n\n"
            f"Domanda: {request.query}"
        )
        cfg = llm_config.extraction
        completion = await litellm.acompletion(
            model=cfg.model,
            api_key=cfg.api_key,
            api_base=cfg.base_url,
            messages=[{"role": "user", "content": prompt}],
        )
        answer = str(completion.choices[0].message.content)

    logger.info(
        "retrieval.done",
        graph_id=graph_id,
        strategy=request.strategy,
        entities=len(subgraph.entities),
    )

    return QueryResponse(
        answer=answer,
        subgraph=formatted,
        sources=[e.id for e in subgraph.entities],
    )
