from __future__ import annotations

import uuid
from typing import Literal

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import validate_master_key
from mnemosine.db.postgres import execute, fetch_all

router = APIRouter(prefix="/role-bindings", tags=["role-bindings"])

RoleType = Literal["reader", "writer", "admin"]


class CreateRoleBindingRequest(BaseModel):
    api_key: str
    graph_id: str
    role: RoleType


@router.get("", dependencies=[Depends(validate_master_key)])
async def list_role_bindings(
    api_key: str | None = None,
    graph_id: str | None = None,
) -> list[dict[str, object]]:
    """List role bindings, optionally filtered by api_key or graph_id."""
    conditions: list[str] = []
    params: list[object] = []
    if api_key:
        params.append(api_key)
        conditions.append(f"api_key = ${len(params)}")
    if graph_id:
        params.append(graph_id)
        conditions.append(f"graph_id = ${len(params)}")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await fetch_all(
        f"SELECT id, api_key, graph_id, role, created_at "  # noqa: S608
        f"FROM mnemosine_mgmt.role_bindings {where} ORDER BY created_at DESC",
        *params,
    )
    return [dict(r) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_role_binding(body: CreateRoleBindingRequest) -> dict[str, object]:
    """Bind an API key to a role for a specific graph."""
    binding_id = str(uuid.uuid4())
    try:
        await execute(
            "INSERT INTO mnemosine_mgmt.role_bindings (id, api_key, graph_id, role) "
            "VALUES ($1, $2, $3, $4)",
            binding_id,
            body.api_key,
            body.graph_id,
            body.role,
        )
    except asyncpg.UniqueViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="Binding already exists",
        ) from exc
    return {
        "id": binding_id,
        "api_key": body.api_key,
        "graph_id": body.graph_id,
        "role": body.role,
    }


@router.delete("/{binding_id}", status_code=204, dependencies=[Depends(validate_master_key)])
async def delete_role_binding(binding_id: str) -> None:
    """Remove a role binding by ID."""
    await execute("DELETE FROM mnemosine_mgmt.role_bindings WHERE id=$1", binding_id)
