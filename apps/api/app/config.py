import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


class Settings:
    mcp_mode: str = os.getenv("MCP_MODE", "mock")
    allow_real_orders: bool = os.getenv("ALLOW_REAL_ORDERS", "false").lower() == "true"
    solo_delivery_fee: int = int(os.getenv("SOLO_DELIVERY_FEE", "35"))
    pooled_delivery_fee: int = int(os.getenv("POOLED_DELIVERY_FEE", "20"))
    platform_fee: int = int(os.getenv("PLATFORM_FEE", "5"))
    rider_cost_per_drop: int = int(os.getenv("RIDER_COST_PER_DROP", "45"))
    avg_basket: int = int(os.getenv("AVG_BASKET", "250"))
    mcp_access_token: str = os.getenv("MCP_ACCESS_TOKEN", "")
    mcp_redirect_uri: str = os.getenv("MCP_REDIRECT_URI", "http://localhost:8000/api/mcp/auth/callback")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./swiggy_squad.db")
    llm_provider: str = os.getenv("LLM_PROVIDER", "")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")


settings = Settings()
