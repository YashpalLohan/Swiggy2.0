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
    campus_active_students: int = int(os.getenv("CAMPUS_ACTIVE_STUDENTS", "12000"))
    squad_share_pct: int = int(os.getenv("SQUAD_SHARE_PCT", "35"))
    solo_orders_per_student: float = float(os.getenv("SOLO_ORDERS_PER_STUDENT", "2.0"))
    squad_orders_per_student: float = float(os.getenv("SQUAD_ORDERS_PER_STUDENT", "3.0"))
    pool_rate_pct: int = int(os.getenv("POOL_RATE_PCT", "65"))
    avg_orders_per_pooled_drop: int = int(os.getenv("AVG_ORDERS_PER_POOLED_DROP", "3"))
    swiggy_take_rate_pct: float = float(os.getenv("SWIGGY_TAKE_RATE_PCT", "18"))
    dineout_bookings_per_squad: float = float(os.getenv("DINEOUT_BOOKINGS_PER_SQUAD", "0.6"))
    pilot_campuses: int = int(os.getenv("PILOT_CAMPUSES", "3"))
    pilot_cost_per_campus: int = int(os.getenv("PILOT_COST_PER_CAMPUS", "250000"))
    minimum_pool_orders: int = int(os.getenv("MINIMUM_POOL_ORDERS", "2"))
    mcp_access_token: str = os.getenv("MCP_ACCESS_TOKEN", "")
    mcp_redirect_uri: str = os.getenv("MCP_REDIRECT_URI", "http://localhost:8000/api/mcp/auth/callback")
    database_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:////tmp/swiggy_squad.db" if os.getenv("VERCEL") == "1" else "sqlite:///./swiggy_squad.db",
    )
    llm_provider: str = os.getenv("LLM_PROVIDER", "")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    web_origins: str = os.getenv("WEB_ORIGINS", "http://localhost:3000")


settings = Settings()
