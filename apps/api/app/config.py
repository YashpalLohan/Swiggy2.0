import os


class Settings:
    mcp_mode: str = os.getenv("MCP_MODE", "mock")
    allow_real_orders: bool = os.getenv("ALLOW_REAL_ORDERS", "false").lower() == "true"
    solo_delivery_fee: int = int(os.getenv("SOLO_DELIVERY_FEE", "35"))
    pooled_delivery_fee: int = int(os.getenv("POOLED_DELIVERY_FEE", "20"))
    rider_cost_per_drop: int = int(os.getenv("RIDER_COST_PER_DROP", "45"))
    avg_basket: int = int(os.getenv("AVG_BASKET", "250"))


settings = Settings()
