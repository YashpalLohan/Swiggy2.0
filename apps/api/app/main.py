from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .adapters.mock import MockMcpAdapter
from .config import settings
from .logic.cart import build_cart, split_rupees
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
from .analytics import emit_analytics_event
from datetime import datetime, timezone
from uuid import uuid4
import time
import asyncio
import json
import hashlib
from pydantic import BaseModel
from typing import Any
from fastapi.responses import StreamingResponse

adapter = MockMcpAdapter()
live_adapter = LiveMcpAdapter(settings.mcp_access_token)
oauth = SwiggyOAuth(settings.mcp_redirect_uri)
active_mode = "mock"
active_adapter = adapter
pool_engine = PoolEngine(settings.solo_delivery_fee, settings.pooled_delivery_fee, minimum_orders=settings.minimum_pool_orders)
payments: dict[str, dict[str, bool]] = {}
pool_members: dict[str, dict[str, dict]] = {}
tracking_state: dict[str, dict[str, float]] = {}
table_bookings: list[dict] = []
mock_calls: list[dict] = []
pool_demo_queue: dict[str, list[dict]] = {}
handover_state: dict[str, dict[str, bool]] = {}
restaurant_prep: dict[str, dict[str, Any]] = {}
delivered_event_ids: set[str] = set()
checkout_results: dict[str, dict] = {}
unavailable_restaurants: dict[str, str] = {}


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
        emit_analytics_event("squad_created",SQUAD.id,{"campusId":CAMPUS.id,"memberCount":len(SQUAD.members)})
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.web_origins.split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


class HandoverRequest(BaseModel):
    squadId: str
    handedOver: bool = True


class PrepRequest(BaseModel):
    action: str


class ExcludeMemberRequest(BaseModel):
    memberId: str


class RestaurantAvailabilityRequest(BaseModel):
    restaurantId: str
    available: bool
    reason: str = "out_of_stock"


class MemberIntentUpdateRequest(BaseModel):
    memberId: str
    parsedIntent: dict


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
    emit_analytics_event("intent_submitted",body.memberId,{"diet":parsed.diet,"maxPrice":parsed.maxPrice,"mood":parsed.mood})
    return {"memberId": body.memberId, "intentText": body.text, "parsedIntent": parsed.model_dump(), "status": "intent_submitted"}


@app.post("/api/intents/preview")
async def preview_intent(body: dict):
    from .logic.intents import fallback_parse
    return {"intent":fallback_parse(str(body.get("text", "")), str(body.get("diet", "veg"))).model_dump()}


@app.post("/api/proposal")
async def proposal(body: ProposalRequest):
    started=time.perf_counter()
    if active_mode=="mock": log_mock_call("food","mock.search_restaurants",started)
    result=proposal_analysis([restaurant for restaurant in RESTAURANTS if restaurant["id"] not in unavailable_restaurants], body.members)
    for restaurant_id,reason in unavailable_restaurants.items():
        restaurant=next((row for row in RESTAURANTS if row["id"]==restaurant_id),None)
        if restaurant:
            message="Mock marked restaurant closed" if reason=="closed" else "Mock marked restaurant out of stock"
            result["hardFilterResults"].append({"restaurant":restaurant["name"],"reason":message})
    result["availabilityNotice"]=("The agent skipped "+", ".join(next((row["name"] for row in RESTAURANTS if row["id"]==rid),rid) for rid in unavailable_restaurants)+" and ranked the next best squad fit.") if unavailable_restaurants else ""
    emit_analytics_event("proposal_viewed",SQUAD.id,{"memberCount":len(body.members),"proposalCount":len(result["proposals"])})
    result["dataSource"]="mock.search_restaurants" if active_mode=="mock" else "local mock catalog (live proposal mapping unavailable)"
    return result


@app.post("/api/demo/restaurant-availability")
async def set_restaurant_availability(body: RestaurantAvailabilityRequest):
    if body.restaurantId not in {row["id"] for row in RESTAURANTS}:
        raise HTTPException(404,"Restaurant not found")
    if body.available:
        unavailable_restaurants.pop(body.restaurantId,None)
    else:
        unavailable_restaurants[body.restaurantId]=body.reason if body.reason in {"closed","out_of_stock"} else "out_of_stock"
    reason="restaurant closed" if body.reason=="closed" else "item out of stock"
    return {"available":body.available,"reason":reason,"message":("Availability restored." if body.available else f"{reason.capitalize()}; the agent will rank the next best restaurant.")}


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
            "soloFee": settings.solo_delivery_fee, "pooledFee": settings.pooled_delivery_fee,"platformFee":settings.platform_fee,
            "soloFallback":pool.solo_fallback,"notice":(f"Pool closed before {pool.minimum_orders} squads joined. Fees were recomputed for a solo/small drop; members should review their updated shares." if pool.solo_fallback else "")}


def recompute_fallback_fees(pool):
    if not pool.solo_fallback or pool.fallback_recomputed:
        return
    for order in pool.orders:
        cart=order.get("cart",{})
        lines=cart.get("items",[])
        subtotals=[int(line.get("subtotal",line.get("item",{}).get("price",0))) for line in lines]
        shares=split_rupees(settings.solo_delivery_fee+settings.platform_fee,subtotals)
        for line,fee in zip(lines,shares):
            member_id=line.get("memberId")
            line["feeShare"]=fee
            line["total"]=int(line.get("subtotal",0))+fee
            if member_id and member_id in payments.get(pool.id,{}):
                payments[pool.id][member_id]=False
        cart["deliveryFee"]=settings.solo_delivery_fee
        cart["platformFee"]=settings.platform_fee
        cart["fees"]=settings.solo_delivery_fee+settings.platform_fee
        cart["total"]=sum(line.get("total",0) for line in lines) if lines else int(cart.get("subtotal",0))+cart["fees"]
    pool.fallback_recomputed=True


@app.post("/api/pools")
async def create_pool(body: PoolRequest):
    order = {"squadId": body.squadId, "squadName": SQUAD.name, "memberCount": len(body.members), "cart": body.cart}
    try:
        pool = pool_engine.open_or_get(body.restaurantId, body.gateId, order)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    member_payments=payments.setdefault(pool.id,{})
    pool_members.setdefault(pool.id,{})
    for member in body.members:
        member_payments.setdefault(member["id"],False)
        pool_members[pool.id][member["id"]]=member
    recompute_fallback_fees(pool)
    if body.demoMode:
        pool_demo_queue[pool.id]=[
            {"squadId":"demo-north-hall","squadName":"North Hall · Floor 2","memberCount":3,"cart":{"restaurantId":body.restaurantId,"total":520,"items":[{"item":{"name":"Paneer Tikka Rice Bowl"},"quantity":3}]}},
            {"squadId":"demo-design-club","squadName":"Design Club","memberCount":5,"cart":{"restaurantId":body.restaurantId,"total":890,"items":[{"item":{"name":"Chicken Dum Biryani"},"quantity":5}]}},
        ]
    emit_analytics_event("pool_joined",pool.id,{"restaurantId":body.restaurantId,"gateId":body.gateId,"squadId":body.squadId,"orderCount":len(pool.orders)})
    if pool.status.value=="locked":
        emit_analytics_event("pool_locked",pool.id,{"reason":"max_size","orderCount":len(pool.orders)})
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments[pool.id]}


@app.get("/api/pools/{pool_id}")
async def get_pool(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    pool.advance()
    recompute_fallback_fees(pool)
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
            recompute_fallback_fees(pool)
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
    if pool.status.value != "open" and not (pool.status.value=="locked" and pool.solo_fallback):
        raise HTTPException(409, "Payment collection is closed")
    member_payments = payments.setdefault(pool_id, {})
    if body.memberId not in member_payments:
        raise HTTPException(404, "Squad member not found")
    member_payments[body.memberId] = body.paid
    log_event("payment", f"{pool_id}:{body.memberId}", {"poolId":pool_id,"memberId":body.memberId,"paid":body.paid})
    if body.paid:
        emit_analytics_event("payment_collected",pool_id,{"memberId":body.memberId})
    return {"pool": pool_view(pool), "payments": member_payments}


@app.post("/api/pools/{pool_id}/exclude-member")
async def exclude_unpaid_member(pool_id: str, body: ExcludeMemberRequest):
    pool=pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404,"Pool not found")
    if pool.status.value not in {"open","locked"}:
        raise HTTPException(409,"Members can only be excluded before checkout")
    if payments.get(pool_id,{}).get(body.memberId,True):
        raise HTTPException(409,"Only an unpaid member can be excluded")
    order=next((row for row in pool.orders if any(line.get("memberId")==body.memberId for line in row.get("cart",{}).get("items",[]))),None)
    if order is None:
        raise HTTPException(404,"Member is not part of this pool")
    cart=order.get("cart",{}); lines=cart.get("items",[])
    previous={line["memberId"]:line.get("total",line.get("subtotal",0)) for line in lines if line.get("memberId")}
    cart["items"]=[line for line in lines if line.get("memberId")!=body.memberId]
    order["memberCount"]=max(0,order.get("memberCount",1)-1)
    members_map=pool_members.get(pool_id,{})
    members_map.pop(body.memberId,None);payments[pool_id].pop(body.memberId,None)
    remaining=cart["items"]
    if not remaining:
        pool.orders.remove(order)
    else:
        delivery_fee=settings.solo_delivery_fee if pool.solo_fallback else settings.pooled_delivery_fee
        cart["subtotal"]=sum(int(line.get("subtotal",0)) for line in remaining)
        cart["deliveryFee"]=delivery_fee;cart["platformFee"]=settings.platform_fee;cart["fees"]=delivery_fee+settings.platform_fee
        shares=split_rupees(cart["fees"],[int(line.get("subtotal",0)) for line in remaining])
        for line,fee in zip(remaining,shares):
            line["feeShare"]=fee;line["total"]=int(line.get("subtotal",0))+fee
            if line["total"]!=previous.get(line["memberId"]):
                payments[pool_id][line["memberId"]]=False
        cart["total"]=sum(line["total"] for line in remaining)
    log_event("member_excluded",f"{pool_id}:{body.memberId}",{"poolId":pool_id,"memberId":body.memberId})
    return {"pool":pool_view(pool),"payments":payments[pool_id],"members":list(members_map.values()),"notice":"Unpaid member excluded; affected fee shares were recomputed."}


@app.post("/api/pools/{pool_id}/member-intent")
async def update_member_intent(pool_id: str, body: MemberIntentUpdateRequest):
    pool=pool_engine.get(pool_id)
    if pool is None:raise HTTPException(404,"Pool not found")
    if pool.status.value!="open":raise HTTPException(409,"Intents can only change while the pool is open")
    member=pool_members.get(pool_id,{}).get(body.memberId)
    if member is None:raise HTTPException(404,"Member is not part of this pool")
    from .models import Intent
    try:parsed=Intent.model_validate(body.parsedIntent)
    except Exception as exc:raise HTTPException(422,"Updated intent is invalid") from exc
    order=next((row for row in pool.orders if any(line.get("memberId")==body.memberId for line in row.get("cart",{}).get("items",[]))),None)
    if order is None:raise HTTPException(404,"Member order was not found")
    restaurant=next((row for row in RESTAURANTS if row["id"]==pool.restaurant_id),None)
    if restaurant is None:raise HTTPException(404,"Restaurant was not found")
    members_map=pool_members[pool_id]
    old_lines={line["memberId"]:line for line in order["cart"].get("items",[]) if line.get("memberId")}
    updated_member={**member,"parsedIntent":parsed.model_dump()};members_map[body.memberId]=updated_member
    current_members=[members_map[key] for key in old_lines if key in members_map]
    delivery_fee=settings.solo_delivery_fee if pool.solo_fallback else settings.pooled_delivery_fee
    try:revised=build_cart(restaurant,current_members,delivery_fee,settings.platform_fee)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    revised_lines={line["memberId"]:line for line in revised["items"]}
    for member_id,line in revised_lines.items():
        old=old_lines.get(member_id,{})
        if line["total"]!=old.get("total") or line["item"].get("id")!=old.get("item",{}).get("id"):
            payments[pool_id][member_id]=False
    order["cart"]=revised;order["memberCount"]=len(current_members)
    log_event("member_intent_updated",f"{pool_id}:{body.memberId}",{"poolId":pool_id,"memberId":body.memberId})
    return {"pool":pool_view(pool),"payments":payments[pool_id],"members":list(members_map.values()),"cart":revised}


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
    previous_status=pool.status.value
    pool.window_end -= timedelta(minutes=5)
    pool.advance()
    recompute_fallback_fees(pool)
    if previous_status!="locked" and pool.status.value=="locked":
        emit_analytics_event("pool_locked",pool.id,{"reason":"window_elapsed","orderCount":len(pool.orders)})
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/close-window")
async def close_pool_window(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    was_locked=pool.status.value=="locked"
    pool.window_end = datetime.now(timezone.utc)
    pool.advance()
    recompute_fallback_fees(pool)
    if not was_locked and pool.status.value=="locked":
        emit_analytics_event("pool_locked",pool.id,{"reason":"captain_closed_window","orderCount":len(pool.orders)})
    log_event("pool", pool.id, pool_view(pool))
    return {"pool": pool_view(pool), "payments": payments.get(pool_id, {})}


@app.post("/api/pools/{pool_id}/checkout")
async def confirm_checkout(pool_id: str):
    pool = pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    if pool_id in checkout_results:
        return checkout_results[pool_id]
    if not payments.get(pool_id) or not all(payments[pool_id].values()):
        raise HTTPException(409, "Collect all squad payments before checkout")
    try:
        pool.place()
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    tracking_state[pool_id] = {"started":time.monotonic(), "offset":0.0}
    log_event("pool", pool.id, pool_view(pool))
    emit_analytics_event("checkout_confirmed",pool.id,{"orderCount":len(pool.orders),"restaurantId":pool.restaurant_id})
    result={"pool": pool_view(pool), "payments": payments[pool_id], "confirmation": "Simulated checkout complete"}
    checkout_results[pool_id]=result
    return result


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
        if pool_id not in delivered_event_ids:
            emit_analytics_event("order_delivered",pool_id,{"gate":view["gate"],"riderName":view["riderName"]})
            delivered_event_ids.add(pool_id)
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
                if pool_id not in delivered_event_ids:
                    emit_analytics_event("order_delivered",pool_id,{"gate":view["gate"],"riderName":view["riderName"]})
                    delivered_event_ids.add(pool_id)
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
    if view["status"]=="delivered" and pool_id not in delivered_event_ids:
        emit_analytics_event("order_delivered",pool_id,{"gate":view["gate"],"riderName":view["riderName"]})
        delivered_event_ids.add(pool_id)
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
        emit_analytics_event("table_booked",booking["id"],{"restaurantId":booking["restaurantId"],"partySize":booking["partySize"],"perHeadBudget":booking["perHeadBudget"]})
        return booking
    except (ValueError, KeyError) as exc:
        raise HTTPException(422,str(exc)) from exc


def stakeholder_snapshot(gate_id: str = "gate-b") -> dict:
    now=datetime.now(timezone.utc)
    restaurants={row["id"]:row for row in RESTAURANTS}
    batches=[]
    for pool in sorted(pool_engine.pools.values(),key=lambda item:item.window_start):
        pool.advance(now)
        recompute_fallback_fees(pool)
        if pool.gate_id!=gate_id:
            continue
        restaurant=restaurants.get(pool.restaurant_id,{"name":pool.restaurant_id})
        prep=restaurant_prep.setdefault(pool.id,{"status":"awaiting_confirmation","extensionMinutes":0})
        orders=[]
        consolidated={}
        for order in pool.orders:
            squad_id=order["squadId"]
            handovers=handover_state.setdefault(pool.id,{})
            lines=order.get("cart",{}).get("items",[])
            counts={}
            for line in lines:
                item=line.get("item",{})
                item_name=item.get("name",line.get("name","Squad meal"))
                quantity=int(line.get("quantity",1))
                counts[item_name]=counts.get(item_name,0)+quantity
                consolidated[item_name]=consolidated.get(item_name,0)+quantity
            code_source=f"{pool.id}:{squad_id}".encode()
            otp=str(int(hashlib.sha256(code_source).hexdigest()[:8],16)%10000).zfill(4)
            orders.append({"squadId":squad_id,"squadName":order.get("squadName",squad_id),"memberCount":order.get("memberCount",1),
                           "total":order.get("cart",{}).get("total",0),"items":counts,"handoverCode":otp,
                           "handedOver":handovers.get(squad_id,False)})
        target=pool.window_end+timedelta(minutes=10+prep["extensionMinutes"])
        batches.append({"poolId":pool.id,"restaurantId":pool.restaurant_id,"restaurantName":restaurant["name"],
                        "pickupList":[restaurant["name"]],"orderCount":len(pool.orders),"dropPoint":"Gate B · Library Road",
                        "gateMeetingTime":target.isoformat(),"targetPickupTime":(target-timedelta(minutes=10)).isoformat(),
                        "status":pool.status.value,"orders":orders,"packingSlip":[{"item":name,"quantity":count} for name,count in sorted(consolidated.items())],
                        "prep":prep,"savings":pool.savings})
    return {"gateId":gate_id,"batches":batches,"generatedAt":now.isoformat()}


@app.get("/api/stakeholder/batches")
async def stakeholder_batches(gate_id: str = "gate-b"):
    return stakeholder_snapshot(gate_id)


@app.get("/api/stakeholder/stream")
async def stakeholder_stream(gate_id: str = "gate-b"):
    async def updates():
        while True:
            payload=stakeholder_snapshot(gate_id)
            yield f"event: stakeholder\ndata: {json.dumps(payload)}\n\n"
            await asyncio.sleep(2)
    return StreamingResponse(updates(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})


@app.post("/api/stakeholder/{pool_id}/handover")
async def mark_handover(pool_id: str, body: HandoverRequest):
    pool=pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404,"Pool not found")
    if not any(order["squadId"]==body.squadId for order in pool.orders):
        raise HTTPException(404,"Order is not part of this batch")
    handover_state.setdefault(pool_id,{})[body.squadId]=body.handedOver
    log_event("handover",f"{pool_id}:{body.squadId}",{"poolId":pool_id,"squadId":body.squadId,"handedOver":body.handedOver})
    return stakeholder_snapshot(pool.gate_id)


@app.post("/api/stakeholder/{pool_id}/prep")
async def confirm_prep(pool_id: str, body: PrepRequest):
    pool=pool_engine.get(pool_id)
    if pool is None:
        raise HTTPException(404,"Pool not found")
    if body.action not in {"accept","extend"}:
        raise HTTPException(422,"Action must be accept or extend")
    state=restaurant_prep.setdefault(pool_id,{"status":"awaiting_confirmation","extensionMinutes":0})
    state["status"]="confirmed" if body.action=="accept" else "delayed"
    if body.action=="extend":
        state["extensionMinutes"]+=5
    log_event("restaurant_prep",pool_id,{"action":body.action,**state})
    return stakeholder_snapshot(pool.gate_id)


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
    analytics=read_events("analytics")
    analytics_counts={name:0 for name in ("squad_created","intent_submitted","proposal_viewed","pool_joined","pool_locked","payment_collected","checkout_confirmed","order_delivered","table_booked")}
    for event in analytics:
        name=event["payload"].get("event")
        if name in analytics_counts:analytics_counts[name]+=1
    return {**metrics,"heatmap":heat,"assumptions":{"soloDeliveryFee":settings.solo_delivery_fee,"pooledDeliveryFee":settings.pooled_delivery_fee,
            "platformFee":settings.platform_fee,"riderCostPerDrop":settings.rider_cost_per_drop,"avgBasket":settings.avg_basket},
            "simulatedPoolEngine":True,"recentEvents":read_events()[-20:],"analyticsSummary":analytics_counts}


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
    pool_engine.pools.clear(); payments.clear(); pool_members.clear(); checkout_results.clear(); delivered_event_ids.clear(); tracking_state.clear(); table_bookings.clear(); mock_calls.clear(); pool_demo_queue.clear(); handover_state.clear(); restaurant_prep.clear(); unavailable_restaurants.clear()
    clear_events()
    log_event("seed", SQUAD.id, {"campus":CAMPUS.model_dump(),"squad":SQUAD.model_dump()})
    emit_analytics_event("squad_created",SQUAD.id,{"campusId":CAMPUS.id,"memberCount":len(SQUAD.members)})
    active_mode, active_adapter = "mock", adapter
    return await adapter.get_seed_data()
