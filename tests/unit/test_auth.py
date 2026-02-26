from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from mnemosine.api.deps import validate_api_key


@pytest.mark.asyncio
async def test_valid_api_key_returns_graph_id() -> None:
    with patch("mnemosine.api.deps.fetch_one", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = {"graph_id": "uuid-123"}
        result = await validate_api_key("valid-key")
    assert result == "uuid-123"


@pytest.mark.asyncio
async def test_invalid_api_key_raises_401() -> None:
    with patch("mnemosine.api.deps.fetch_one", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = None
        with pytest.raises(HTTPException) as exc_info:
            await validate_api_key("bad-key")
    assert exc_info.value.status_code == 401
