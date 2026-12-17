from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters.mock import MockMcpAdapter
from .config import settings
from .logic.cart import build_cart
from .logic.llm import parse_from_environment
from .logic.ranking import rank_restaurants, proposal_analysis
from .seed import CAMPUS, RESTAURANTS, SQUAD
from .logic.pools import PoolEngine
from .adapters.live import LiveMcpAdapter, McpCallError, SERVER_URLS
from .adapters.oauth import SwiggyOAuth
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from contextlib import asynccontextmanager
from .logic.dineout import search_restaurants as mock_dineout_search, book_table as mock_book_table
from .db import init_db, log_event, read_events, clear_events
from datetime import datetime, timezone
from uuid import uuid4
import time
import asyncio
import json
from pydantic import BaseModel
from fastapi.responses import StreamingResponse

adapter = MockMcpAdapter()
live_adapter = LiveMcpAdapter(settings.mcp_access_token)
oauth = SwiggyOAuth(settings.mcp_redirect_uri)
active_mode = "mock"
active_adapter = adapter
pool_engine = PoolEngine(settings.solo_delivery_fee, settings.pooled_delivery_fee)
payments: dict[str, dict[str, bool]] = {}
tracking_state: dict[str, dict[str, float]] = {}
table_bookings: list[dict] = []
mock_calls: list[dict] = []
pool_demo_queue: dict[str, list[dict]] = {}


def log_mock_call(server: str, tool: str, started: float, ok: bool = True, error: str | None = None):
    record={"id":str(uuid4()),"server":server,"tool":tool,"latencyMs":round((time.perf_counter()-started)*1000),
            "ok":ok,"timestamp":datetime.now(timezone.utc).isoformat()}
    if error:
        record["error"]=error
    mock_calls.append(record)
    del mock_calls[:-100]


@asynccontextmanager
async def lifespan(app: FastAPI):
    global active_mode, active_adapter
    init_db()
    if not read_events("seed"):
        log_event("seed", SQUAD.id, {"campus":CAMPUS.model_dump(),"squad":SQUAD.model_dump()})
    if settings.mcp_mode.lower() == "live":
        active_mode, active_adapter = "live", live_adapter
        if live_adapter.token:
            try:
                await live_adapter.discover_all()
            except McpCallError:
                # Keep the API available so the UI can offer re-auth or mock fallback.
                pass
    yield


app = FastAPI(title="Swiggy Squad API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])


class IntentRequest(BaseModel):
    memberId: str
    text: str
    overrides: dict | None = None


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
    demoMode: bool = False

class PaymentRequest(BaseModel):
    memberId: str
    paid: bool = True


@app.get("/health")
async def health():
    return {"status": "ok", "adapter": active_mode}


@app.get("/api/seed")
async def seed():
    started=time.perf_counter()
    result=await adapter.get_seed_data()
    log_mock_call("food","mock.get_seed_data",started)
    return result


@app.get("/api/restaurants")
async def restaurants(q: str = ""):
    started=time.perf_counter()
    try:
        result=await active_adapter.search_restaurants(q)
        if active_mode=="mock": log_mock_call("food","mock.search_restaurants",started)
        return result
    except McpCallError as exc:
        raise HTTPException(exc.status, {"message":str(exc), "retryWithMock":exc.retry_with_mock, "needsAuth":exc.status==401}) from exc


@app.get("/api/mcp/status")
async def mcp_status():
    calls=sorted([*live_adapter.calls,*mock_calls],key=lambda row:row["timestamp"])
    return {"mode":active_mode, "servers":list(SERVER_URLS), "tools":live_adapter.public_tools(), "calls":calls[-100:],
            "authenticated":bool(live_adapter.token), "schemasDiscovered":{k:bool(v) for k,v in live_adapter.tools.items()}}


@app.post("/api/mcp/discover")
async def mcp_discover():
    try:
        tools=await live_adapter.discover_all()
        return {"tools":tools, "calls":live_adapter.calls}
    except McpCallError as exc:
        raise HTTPException(exc.status, {"message":str(exc), "retryWithMock":exc.retry_with_mock, "needsAuth":exc.status==401}) from exc


@app.post("/api/mcp/mock")
async def use_mock():
    global active_mode, active_adapter
    active_mode, active_adapter = "mock", adapter
    return {"mode":active_mode}


@app.post("/api/mcp/live")
async def use_live():
    global active_mode, active_adapter
    active_mode, active_adapter = "live", live_adapter
    return {"mode":active_mode}


@app.post("/api/mcp/auth/start")
async def start_auth():
    try:
        return {"authorizeUrl":await oauth.begin()}
    except Exception as exc:
        raise HTTPException(502, "Could not start Swiggy OAuth. Check your local redirect URI allowlisting.") from exc


@app.get("/api/mcp/auth/callback")
async def auth_callback(code: str, state: str):
    global active_mode, active_adapter
    try:
        live_adapter.set_token(await oauth.finish(code, state))
        await live_adapter.discover_all()
        active_mode, active_adapter = "live", live_adapter
        return RedirectResponse("http://localhost:3000/?mcp=connected")
    except Exception as exc:
        return RedirectResponse("http://localhost:3000/?mcp=error")


READ_ONLY_TOOLS = {"food":{"search_restaurants", "get_restaurant_menu", "get_addresses", "get_food_cart"},
                   "dineout":{"search_restaurants_dineout", "get_restaurant_details", "get_available_slots"},
                   "instamart":set()}


@app.post("/api/mcp/read")
async def mcp_read(body: dict):
    server, tool_name, arguments = body.get("server"), body.get("tool"), body.get("arguments", {})
    if server not in READ_ONLY_TOOLS or tool_name not in READ_ONLY_TOOLS[server]:
        raise HTTPException(403, "Only discovered read-only tools are enabled in this milestone")
    try:
        return await live_adapter.call_capability(server, tool_name, arguments)
    except McpCallError as exc:
        raise HTTPException(exc.status, {"message":str(exc), "retryWithMock":exc.retry_with_mock, "needsAuth":exc.status==401}) from exc


@app.post("/api/intents")
async def submit_intent(body: IntentRequest):
    member = next((m for m in SQUAD.members if m.id == body.memberId), None)
    if member is None:
        raise HTTPException(404, "Squad member not found")
    parsed = await parse_from_environment(body.text, member.diet)
    if body.overrides:
        parsed = type(parsed).model_validate({**parsed.model_dump(), **body.overrides})
    return {"memberId": body.memberId, "intentText": body.text, "parsedIntent": parsed.model_dump(), "status": "intent_submitted"}


@app.post("/api/intents/preview")
async def preview_intent(body: dict):
    from .logic.intents import fallback_parse
    return {"intent":fallback_parse(str(body.get("text", "")), str(body.get("diet", "veg"))).model_dump()}


@app.post("/api/proposal")
async def proposal(body: ProposalRequest):
    started=time.perf_counter()
    if active_mode=="mock": log_mock_call("food","mock.search_restaurants",started)
    result=proposal_analysis(RESTAURANTS, body.members)
    result["dataSource"]="mock.search_restaurants" if active_mode=="mock" else "local mock catalog (live proposal mapping unavailable)"
    return result


@app.post("/api/cart")
async def cart(body: CartRequest):
    started=time.perf_counter()
    restaurant = next((r for r in RESTAURANTS if r["id"] == body.restaurantId), None)
    if restaurant is None:
        raise HTTPException(404, "Restaurant not found")
    try:
        result=build_cart(restaurant, body.members, settings.pooled_delivery_fee, settings.platform_fee)
        solo_delivery_total=len(body.members)*settings.solo_delivery_fee
        solo_platform_total=len(body.members)*settings.platform_fee
        result["comparison"]={
            "solo":{"deliveryFeePerStudent":settings.solo_delivery_fee,"platformFeePerStudent":settings.platform_fee,
                    "total":result["subtotal"]+solo_delivery_total+solo_platform_total,
                    "perStudentTotals":[line["subtotal"]+settings.solo_delivery_fee+settings.platform_fee for line in result["items"]],
                    "expectedGateWaitMinutes":0,"riderTrips":len(body.members)},
            "pooled":{"deliveryFeePerStudent":round(settings.pooled_delivery_fee/max(1,len(body.members))),
                      "platformFeePerStudent":round(settings.platform_fee/max(1,len(body.members))),
                      "total":result["total"],"perStudentTotals":[line["total"] for line in result["items"]],
                      "expectedGateWaitMinutes":SQUAD.windowMinutes,"riderTrips":1},
            "savingsTotal":result["subtotal"]+solo_delivery_total+solo_platform_total-result["total"]}
        if active_mode=="mock":
            log_mock_call("food","mock.get_restaurant_menu",started)
            log_mock_call("food","mock.update_food_cart",started)
        return result
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def pool_view(pool):
    remaining = max(0, int((pool.window_end - datetime.now(timezone.utc)).total_seconds()))
    return {"id": pool.id, "restaurantId": pool.restaurant_id, "gateId": pool.gate_id,
            "windowStart": pool.window_start.isoformat(), "windowEnd": pool.window_end.isoformat(),
            "secondsRemaining": remaining, "status": pool.status.value, "orders": pool.orders,
            "savings": pool.savings,
            "savingsPerStudent": round(pool.savings / max(1, sum(o.get("memberCount", 1) for o in pool.orders))),
            "soloFee": settings.solo_delivery_fee, "pooledFee": settings.pooled_delivery_fee,"platformFee":settings.platform_fee}


@app.post("/api/pools")
async def create_pool(body: PoolRequest):
    order = {"squadId": body.squadId, "squadName": SQUAD.name, "memberCount": len(body.members), "cart": body.cart}
    try:
        pool = pool_engine.open_or_get(body.restaurantId, body.gateId, order)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    payments.setdefault(pool.id, {m["id"]: False for m in body.members})
    if body.demoMode:
        pool_demo_queue[pool.id]=[
            {"squadId":"demo-north-hall","squadName":"North Hall · Floor 2","memberCount":3,"cart":{"restaurantId":body.restaurantId,"total":520}},
            {"squadId":"demo-design-club","squadName":"Design Club","memberCount":5,"cart":{"restaurantId":body.restaurantId,"total":890}},
        ]
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments[pool.id]}


@app.get("/api/pools/{pool_id}")
async def get_pool(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.advance()
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.get("/api/pools/{pool_id}/stream")
async def pool_stream(pool_id: str):
    async def updates():
        while True:
            pool=pool_engine.get(pool_id)
            if pool is None:
                yield "event: error\ndata: {\"message\":\"Pool not found\"}\n\n"
                break
            pool.advance()
            payload={"pool":pool_view(pool),"payments":payments.get(pool_id,{})}
            yield f"event: pool\ndata: {json.dumps(payload)}\n\n"
            if pool.status.value in {"placed","delivered"}:
                break
            await asyncio.sleep(1)
    return StreamingResponse(updates(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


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
    log_event("payment", f"{pool_id}:{body.memberId}", {"poolId":pool_id,"memberId":body.memberId,"paid":body.paid})
    return {"pool": pool_view(pool), "payments": member_payments}


@app.post("/api/pools/{pool_id}/time-lapse")
async def time_lapse(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    queue=pool_demo_queue.get(pool_id, [])
    if queue and pool.status.value=="open":
        try:
            pool.join(queue.pop(0), max_size=pool_engine.max_size)
        except ValueError:
            pass
    pool.window_end -= timedelta(minutes=5)
    pool.advance()
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/close-window")
async def close_pool_window(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.window_end = datetime.now(timezone.utc)
    pool.advance()
    log_event("pool", pool.id, pool_view(pool))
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
    tracking_state[pool_id] = {"started":time.monotonic(), "offset":0.0}
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments[pool_id], "confirmation": "Simulated checkout complete"}


TRACK_STEPS = [
    ("confirmed", "Order confirmed", 28),
    ("preparing", "The kitchen is preparing your squad order", 20),
    ("picked_up", "Rider picked up the order", 12),
    ("nearby", "Your rider is near Gate B", 4),
    ("delivered", "Delivered to Gate B", 0),
]


def tracking_view(pool_id: str):
    state = tracking_state.setdefault(pool_id, {"started":time.monotonic(), "offset":0.0})
    elapsed = time.monotonic() - state["started"] + state["offset"]
    index = min(len(TRACK_STEPS)-1, int(elapsed // 8))
    status, label, eta = TRACK_STEPS[index]
    return {"poolId":pool_id, "status":status, "label":label, "etaMinutes":eta,
            "gate":"Gate B · Library Road", "riderName":"Ravi", "riderPhone":"•••• 2841",
            "timeline":[{"status":s,"label":t,"complete":i<=index} for i,(s,t,_) in enumerate(TRACK_STEPS)]}


@app.get("/api/tracking/{pool_id}")
async def get_tracking(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None or pool.status.value not in {"placed", "delivered"}:
        raise HTTPException(409, "Tracking begins after the pool checkout is confirmed")
    view = tracking_view(pool_id)
    if view["status"] == "delivered":
        pool.status = type(pool.status).DELIVERED
        log_event("delivery", pool_id, view)
    return view


@app.get("/api/tracking/{pool_id}/stream")
async def tracking_stream(pool_id: str):
    pool=pool_engine.get(pool_id)
    if pool is None or pool.status.value not in {"placed","delivered"}:
        raise HTTPException(409,"Tracking begins after checkout confirmation")
    async def updates():
        while True:
            view=tracking_view(pool_id)
            yield f"event: tracking\ndata: {json.dumps(view)}\n\n"
            if view["status"]=="delivered":
                pool.status=type(pool.status).DELIVERED
                log_event("delivery",pool_id,view)
                break
            await asyncio.sleep(2)
    return StreamingResponse(updates(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


@app.post("/api/tracking/{pool_id}/time-lapse")
async def tracking_time_lapse(pool_id: str):
    if pool_engine.get(pool_id) is None:
        raise HTTPException(404, "Pool not found")
    state = tracking_state.setdefault(pool_id, {"started":time.monotonic(), "offset":0.0})
    state["offset"] += 8
    view = tracking_view(pool_id)
    log_event("delivery", pool_id, view)
    return view


@app.get("/api/dineout/restaurants")
async def dineout_restaurants(q: str = "", party_size: int = 4, budget: int = 500):
    if active_mode == "live":
        try:
            result = await live_adapter.call_capability("dineout", "search_restaurants_dineout", {
                "query": q or "North Indian", "latitude":12.9341, "longitude":77.6102})
            restaurants = result.get("restaurants", []) if isinstance(result, dict) else []
            def estimate(row):
                raw = str(row.get("costForTwo", "0"))
                digits = "".join(c for c in raw if c.isdigit())
                return int(digits or 0) // 2
            return [row for row in restaurants if not estimate(row) or estimate(row) <= budget]
        except McpCallError as exc:
            raise HTTPException(exc.status, {"message":str(exc),"retryWithMock":exc.retry_with_mock,"needsAuth":exc.status==401}) from exc
    started=time.perf_counter()
    results=mock_dineout_search(q, party_size, budget)
    log_mock_call("dineout","mock.search_restaurants_dineout",started)
    return results


@app.get("/api/dineout/{restaurant_id}/slots")
async def dineout_slots(restaurant_id: str, date: str, party_size: int = 4):
    if active_mode == "live":
        try:
            return await live_adapter.call_capability("dineout", "get_available_slots", {
                "restaurantId":restaurant_id,"date":date,"latitude":12.9341,"longitude":77.6102})
        except McpCallError as exc:
            raise HTTPException(exc.status, {"message":str(exc),"retryWithMock":exc.retry_with_mock,"needsAuth":exc.status==401}) from exc
    from .logic.dineout import TIMES, RESTAURANTS
    restaurant = next((r for r in RESTAURANTS if r["id"]==restaurant_id), None)
    if restaurant is None:
        raise HTTPException(404, "Restaurant not found")
    if restaurant["capacity"] < party_size:
        return {"slots":[]}
    started=time.perf_counter()
    result={"restaurantId":restaurant_id,"date":date,"slots":[{"slotId":f"{restaurant_id}-{t}","time":t,"available":restaurant["capacity"]} for t in TIMES]}
    log_mock_call("dineout","mock.get_available_slots",started)
    return result


@app.post("/api/dineout/book")
async def dineout_book(body: dict):
    if not body.get("confirmed"):
        raise HTTPException(409,"Confirm the restaurant, time and party size before booking")
    if active_mode == "live":
        if not settings.allow_real_orders:
            raise HTTPException(403,"Live table booking is disabled. Set ALLOW_REAL_ORDERS=true to enable after review.")
        try:
            return await live_adapter.call_capability("dineout","book_table",body.get("arguments",{}))
        except McpCallError as exc:
            raise HTTPException(exc.status,{"message":str(exc),"retryWithMock":exc.retry_with_mock,"needsAuth":exc.status==401}) from exc
    try:
        started=time.perf_counter()
        booking=mock_book_table(body["restaurantId"],body["slotId"],int(body["partySize"]),int(body["budget"]),True)
        log_mock_call("dineout","mock.book_table",started)
        table_bookings.append(booking)
        log_event("table_booking", booking["id"], booking)
        return booking
    except (ValueError, KeyError) as exc:
        raise HTTPException(422,str(exc)) from exc


@app.get("/api/ops/metrics")
async def ops_metrics():
    pool_events=read_events("pool")
    delivery_events=read_events("delivery")
    latest={}
    for event in pool_events:
        latest[event["entityId"]]=event["payload"]
    delivered_ids={event["entityId"] for event in delivery_events if event["payload"].get("status")=="delivered"}
    delivered=[latest[pid] for pid in delivered_ids if pid in latest]
    if delivered:
        members=sum(sum(order.get("memberCount",1) for order in p.get("orders",[])) for p in delivered)
        metrics={"poolRate":100,"avgFeeSaved":round(sum(p.get("savingsPerStudent",0) for p in delivered)/len(delivered)),
                 "costPerDeliveredOrder":settings.rider_cost_per_drop,"ordersPerStudent":round(len(delivered)/max(1,members),2),
                 "deliveredOrders":len(delivered),"source":"recorded demo events"}
    else:
        metrics={"poolRate":74,"avgFeeSaved":31,"costPerDeliveredOrder":45,"ordersPerStudent":1.4,
                 "deliveredOrders":0,"source":"illustrative demo baseline"}
    hours=["18:00","19:00","20:00","21:00"]
    gates=["Gate A","Gate B","Gate C"]
    heat=[{"gate":gate,"hours":[{"hour":hour,"orders":(index+1)*(gindex+1) if gate=="Gate B" else max(0,2-gindex) if hour=="19:00" else 0} for index,hour in enumerate(hours)]} for gindex,gate in enumerate(gates)]
    return {**metrics,"heatmap":heat,"assumptions":{"soloDeliveryFee":settings.solo_delivery_fee,"pooledDeliveryFee":settings.pooled_delivery_fee,
            "platformFee":settings.platform_fee,"riderCostPerDrop":settings.rider_cost_per_drop,"avgBasket":settings.avg_basket},
            "simulatedPoolEngine":True,"recentEvents":read_events()[-20:]}


@app.get("/api/impact/defaults")
async def impact_defaults():
    return {"activeStudents":settings.campus_active_students,"squadSharePct":settings.squad_share_pct,
            "soloOrdersPerStudent":settings.solo_orders_per_student,"squadOrdersPerStudent":settings.squad_orders_per_student,
            "poolRatePct":settings.pool_rate_pct,"avgOrdersPerPooledDrop":settings.avg_orders_per_pooled_drop,
            "avgBasket":settings.avg_basket,"soloDeliveryFee":settings.solo_delivery_fee,
            "pooledDeliveryFee":settings.pooled_delivery_fee,"riderCostPerDrop":settings.rider_cost_per_drop,
            "swiggyTakeRatePct":settings.swiggy_take_rate_pct,"dineoutBookingsPerSquad":settings.dineout_bookings_per_squad,
            "pilotCampuses":settings.pilot_campuses,"pilotCostPerCampus":settings.pilot_cost_per_campus}


@app.post("/api/demo/reset")
async def reset_demo():
    global active_mode, active_adapter
    pool_engine.pools.clear(); payments.clear(); tracking_state.clear(); table_bookings.clear(); mock_calls.clear(); pool_demo_queue.clear()
    clear_events()
    log_event("seed", SQUAD.id, {"campus":CAMPUS.model_dump(),"squad":SQUAD.model_dump()})
    active_mode, active_adapter = "mock", adapter
    return await adapter.get_seed_data()
