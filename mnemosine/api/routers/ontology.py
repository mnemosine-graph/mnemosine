from __future__ import annotations

import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import require_permission
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.models.ontology import Ontology

router = APIRouter(prefix="/graphs", tags=["ontology"])


class OntologyUploadRequest(BaseModel):
    yaml_content: str


@router.put("/{graph_id}/ontology", dependencies=[Depends(require_permission("write"))])
async def upload_ontology(
    graph_id: str,
    body: OntologyUploadRequest,
) -> dict[str, str]:
    """Upload or replace the ontology for a graph. Requires write permission."""
    try:
        Ontology.from_yaml(body.yaml_content)
    except (ValueError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await execute(
        """INSERT INTO mnemosine_mgmt.ontologies (graph_id, yaml_content, updated_at)
           VALUES ($1, $2, now())
           ON CONFLICT (graph_id) DO UPDATE
           SET yaml_content = EXCLUDED.yaml_content, updated_at = now()""",
        graph_id,
        body.yaml_content,
    )
    return {"status": "ok"}


@router.get("/{graph_id}/ontology", dependencies=[Depends(require_permission("read"))])
async def get_ontology(graph_id: str) -> dict[str, object]:
    """Get the current ontology for a graph. Requires read permission."""
    row = await fetch_one(
        "SELECT yaml_content, updated_at FROM mnemosine_mgmt.ontologies WHERE graph_id=$1",
        graph_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="No ontology found")
    return dict(row)
