from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

_CANNED_EXTRACTION = json.dumps(
    {
        "entities": [
            {
                "id": "patient_1",
                "name": "Mario Rossi",
                "class": "Patient",
                "text_span": "Mario Rossi",
                "properties": {},
            }
        ],
        "relations": [],
    }
)

_EMBEDDING = [0.1] * 1536


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "id": "mock-completion",
            "object": "chat.completion",
            "model": "mock",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": _CANNED_EXTRACTION},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }
    )


@app.post("/v1/embeddings")
async def embeddings(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "object": "list",
            "model": "mock",
            "data": [{"object": "embedding", "index": 0, "embedding": _EMBEDDING}],
            "usage": {"prompt_tokens": 0, "total_tokens": 0},
        }
    )
