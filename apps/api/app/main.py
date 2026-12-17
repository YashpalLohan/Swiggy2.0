from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters.mock import MockMcpAdapter
from .config import settings
from .logic.cart import build_cart
from .logic.intents import parse_intent
from .logic.ranking import rank_restaurants
from .seed import RESTAURANTS, SQUAD
from .logic.pools import PoolEngine
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from pydantic import BaseModel

app = FastAPI(title="Swiggy Squad API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])
adapter = MockMcpAdapter()
pool_engine = PoolEngine(settings.solo_delivery_fee, settings.pooled_delivery_fee)
payments: dict[str, dict[str, bool]] = {}


class IntentRequest(BaseModel):
    memberId: str
    text: str


class ProposalRequest(BaseModel):
    members: list[dict]


class CartRequest(BaseModel):
    restaurantId: str
    members: list[dict]

class PoolRequest(BaseModel):
    restaurantId: str
    gateId: str
    squadId: str
    cart: dict
    members: list[dict]

class PaymentRequest(BaseModel):
    memberId: str
    paid: bool = True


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


def pool_view(pool):
    remaining = max(0, int((pool.window_end - datetime.now(timezone.utc)).total_seconds()))
    return {"id": pool.id, "restaurantId": pool.restaurant_id, "gateId": pool.gate_id,
            "windowStart": pool.window_start.isoformat(), "windowEnd": pool.window_end.isoformat(),
            "secondsRemaining": remaining, "status": pool.status.value, "orders": pool.orders,
            "savings": pool.savings,
            "savingsPerStudent": round(pool.savings / max(1, sum(o.get("memberCount", 1) for o in pool.orders))),
            "soloFee": settings.solo_delivery_fee, "pooledFee": settings.pooled_delivery_fee}


@app.post("/api/pools")
async def create_pool(body: PoolRequest):
    order = {"squadId": body.squadId, "squadName": SQUAD.name, "memberCount": len(body.members), "cart": body.cart}
    try:
        pool = pool_engine.open_or_get(body.restaurantId, body.gateId, order)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    payments.setdefault(pool.id, {m["id"]: False for m in body.members})
    return {"pool": pool_view(pool), "payments": payments[pool.id]}


@app.get("/api/pools/{pool_id}")
async def get_pool(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.advance()
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/payments")
async def update_payment(pool_id: str, body: PaymentRequest):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    if pool.status.value != "open":
        raise HTTPException(409, "Payment collection is closed")
    member_payments = payments.setdefault(pool_id, {})
    if body.memberId not in member_payments:
        raise HTTPException(404, "Squad member not found")
    member_payments[body.memberId] = body.paid
    return {"pool": pool_view(pool), "payments": member_payments}


@app.post("/api/pools/{pool_id}/time-lapse")
async def time_lapse(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.window_end -= timedelta(minutes=5)
    pool.advance()
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/close-window")
async def close_pool_window(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.window_end = datetime.now(timezone.utc)
    pool.advance()
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/checkout")
async def confirm_checkout(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    if not payments.get(pool_id) or not all(payments[pool_id].values()):
        raise HTTPException(409, "Collect all squad payments before checkout")
    try:
        pool.place()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"pool": pool_view(pool), "payments": payments[pool_id], "confirmation": "Simulated checkout complete"}
