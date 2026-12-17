from typing import Any

from .base import McpAdapter
from ..seed import CAMPUS, MCP_CALLS, RESTAURANTS, SQUAD


class MockMcpAdapter(McpAdapter):
    async def get_seed_data(self) -> dict[str, Any]:
        return {"campus": CAMPUS.model_dump(), "squad": SQUAD.model_dump(), "restaurants": RESTAURANTS, "mcpCalls": MCP_CALLS}

    async def search_restaurants(self, query: str = "") -> list[dict[str, Any]]:
        q = query.strip().casefold()
        if not q:
            return RESTAURANTS
        return [r for r in RESTAURANTS if q in r["name"].casefold() or any(q in c for c in r["cuisines"])]
