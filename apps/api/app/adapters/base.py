from abc import ABC, abstractmethod
from typing import Any


class McpAdapter(ABC):
    """Boundary for food and dining providers; M1 supplies deterministic mock data."""

    @abstractmethod
    async def get_seed_data(self) -> dict[str, Any]: ...

    @abstractmethod
    async def search_restaurants(self, query: str = "") -> list[dict[str, Any]]: ...
