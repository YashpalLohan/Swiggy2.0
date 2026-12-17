from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters.mock import MockMcpAdapter
from .config import settings
from .logic.cart import build_cart
from .logic.intents import parse_intent
from .logic.ranking import rank_restaurants
from .seed import RESTAURANTS, SQUAD
from fastapi import HTTPException
from pydantic import BaseModel

app = FastAPI(title="Swiggy Squad API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])
adapter = MockMcpAdapter()


class IntentRequest(BaseModel):
    memberId: str
    text: str


class ProposalRequest(BaseModel):
    members: list[dict]


class CartRequest(BaseModel):
    restaurantId: str
    members: list[dict]


@app.get("/health")
async def health():
    return {"status": "ok", "adapter": settings.mcp_mode}


@app.get("/api/seed")
async def seed():
    return await adapter.get_seed_data()


@app.get("/api/restaurants")
async def restaurants(q: str = ""):
    return await adapter.search_restaurants(q)


@app.post("/api/intents")
async def submit_intent(body: IntentRequest):
    member = next((m for m in SQUAD.members if m.id == body.memberId), None)
    if member is None:
        raise HTTPException(404, "Squad member not found")
    parsed = parse_intent(body.text, member.diet)
    return {"memberId": body.memberId, "intentText": body.text, "parsedIntent": parsed.model_dump(), "status": "intent_submitted"}


@app.post("/api/proposal")
async def proposal(body: ProposalRequest):
    return {"proposals": rank_restaurants(RESTAURANTS, body.members)}


@app.post("/api/cart")
async def cart(body: CartRequest):
    restaurant = next((r for r in RESTAURANTS if r["id"] == body.restaurantId), None)
    if restaurant is None:
        raise HTTPException(404, "Restaurant not found")
    try:
        return build_cart(restaurant, body.members, settings.pooled_delivery_fee)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
