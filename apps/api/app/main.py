from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters.mock import MockMcpAdapter
from .config import settings

app = FastAPI(title="Swiggy Squad API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])
adapter = MockMcpAdapter()


@app.get("/health")
async def health():
    return {"status": "ok", "adapter": settings.mcp_mode}


@app.get("/api/seed")
async def seed():
    return await adapter.get_seed_data()


@app.get("/api/restaurants")
async def restaurants(q: str = ""):
    return await adapter.search_restaurants(q)
