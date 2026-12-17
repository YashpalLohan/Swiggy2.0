from app.logic.cart import build_cart, split_rupees
from app.logic.intents import fallback_parse, parse_intent, parse_intent_async
from app.logic.ranking import rank_restaurants, proposal_analysis
from app.logic.pools import Pool, PoolEngine, PoolStatus
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.main import app, pool_engine, payments, tracking_state, table_bookings
from app.adapters.live import LiveMcpAdapter, McpCallError
from app.logic.dineout import search_restaurants as search_dineout, book_table as reserve_table
import asyncio
import json
from pathlib import Path
from app.seed import RESTAURANTS, SQUAD


def members():
    return [m.model_dump() for m in SQUAD.members]


def test_fallback_parser_extracts_price_diet_and_food():
    parsed = fallback_parse("Jain paneer wrap, not spicy, under ₹190", "veg")
    assert parsed.diet == "jain"
    assert parsed.maxPrice == 190
    assert "paneer" in parsed.mustHave
    assert parsed.spice == "mild"


def test_hinglish_parser_fixtures_cover_english_hindi_and_mixed_phrases():
    fixtures=json.loads((Path(__file__).parent/"fixtures"/"hinglish_intents.json").read_text(encoding="utf-8"))
    assert len(fixtures)>=30
    for fixture in fixtures:
        parsed=fallback_parse(fixture["text"])
        for field in ("diet","maxPrice","spice","mood"):
            if field in fixture:
                assert getattr(parsed,field)==fixture[field], f"{fixture['label']}: {field}"
        for field in ("avoid","mustHave","cuisines"):
            if field in fixture:
                actual=getattr(parsed,field)
                assert set(fixture[field]).issubset(actual), f"{fixture['label']}: {field} got {actual}"


def test_intent_preview_is_rule_based_and_member_can_correct_chips():
    client=TestClient(app)
    preview=client.post("/api/intents/preview",json={"text":"spicy veg under 150"}).json()["intent"]
    assert preview["diet"]=="veg" and preview["maxPrice"]==150 and preview["spice"]=="hot"
    result=client.post("/api/intents",json={"memberId":"m1","text":"spicy veg under 150","overrides":{**preview,"spice":"mild","maxPrice":140}})
    assert result.status_code==200
    assert result.json()["parsedIntent"]["spice"]=="mild" and result.json()["parsedIntent"]["maxPrice"]==140


def test_parser_retries_once_then_falls_back():
    attempts = []
    def invalid(text, attempt):
        attempts.append(attempt)
        return {"wrong": True}
    assert parse_intent("crispy dosa under 150", llm=invalid).maxPrice == 150
    assert attempts == [0, 1]


def test_async_structured_parser_retries_once_then_validates():
    attempts=[]
    async def provider(text,attempt):
        attempts.append(attempt)
        if attempt==0:
            return {"bad":"shape"}
        return {"cuisines":["south Indian"],"diet":"veg","maxPrice":150,"spice":"mild","avoid":[],"mustHave":["dosa"],"mood":"comfort"}
    result=asyncio.run(parse_intent_async("mild dosa under 150",llm=provider))
    assert result.diet=="veg" and result.maxPrice==150 and attempts==[0,1]


def test_ranking_returns_top_three_and_excludes_unsatisfied_diet():
    ranked = rank_restaurants(RESTAURANTS, members())
    assert ranked and len(ranked) <= 3
    impossible = [{**members()[0], "parsedIntent": {**members()[0]["parsedIntent"], "diet": "jain"}}]
    assert rank_restaurants([RESTAURANTS[0]], impossible) == []


def test_proposal_explains_weighted_score_and_diet_hard_filter():
    result=proposal_analysis(RESTAURANTS,members())
    assert result["proposals"]
    breakdown=result["proposals"][0]["breakdown"]
    assert round(sum(item["weight"] for item in breakdown.values()),2)==1
    assert round(sum(item["points"] for item in breakdown.values()),4)==result["proposals"][0]["score"]
    impossible=[{**members()[0],"parsedIntent":{**members()[0]["parsedIntent"],"diet":"jain"}}]
    filtered=proposal_analysis([RESTAURANTS[0]],impossible)
    assert not filtered["proposals"] and "diet constraint" in filtered["hardFilterResults"][0]["reason"]


def test_cart_comparison_reconciles_solo_and_pooled_fee_totals():
    client=TestClient(app)
    response=client.post("/api/cart",json={"restaurantId":"r1","members":members()})
    assert response.status_code==200
    cart=response.json(); comparison=cart["comparison"]
    assert comparison["pooled"]["total"]==cart["total"]
    assert comparison["solo"]["total"]==cart["subtotal"]+4*(35+5)
    assert comparison["savingsTotal"]==comparison["solo"]["total"]-comparison["pooled"]["total"]
    assert comparison["pooled"]["riderTrips"]==1 and comparison["solo"]["riderTrips"]==4


def test_cart_is_deterministic_and_fee_split_sums_exactly():
    cart = build_cart(RESTAURANTS[0], members(), 17)
    assert cart["fees"] == 17
    assert sum(x["feeShare"] for x in cart["items"]) == 17
    assert cart == build_cart(RESTAURANTS[0], members(), 17)
    assert split_rupees(3, [1, 1, 1]) == [1, 1, 1]
    with_platform = build_cart(RESTAURANTS[0], members(), 17, 5)
    assert with_platform["deliveryFee"] == 17
    assert with_platform["platformFee"] == 5
    assert with_platform["fees"] == sum(item["feeShare"] for item in with_platform["items"]) == 22


def test_pool_state_machine_locks_on_window_close_and_places_once():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    pool = Pool("p1", "r1", "gate-b", now, now + timedelta(minutes=15))
    pool.join({"squadId": "s1"}, now)
    assert pool.status == PoolStatus.OPEN
    assert pool.advance(now + timedelta(minutes=16)) == PoolStatus.LOCKED
    pool.place()
    assert pool.status == PoolStatus.PLACED


def test_pool_groups_same_restaurant_and_gate_and_splits_savings():
    engine = PoolEngine(solo_fee=35, pooled_fee=20)
    first = engine.open_or_get("r1", "gate-b", {"squadId":"s1"})
    second = engine.open_or_get("r1", "gate-b", {"squadId":"s2"})
    assert first.id == second.id
    assert first.savings == 50
    separate = engine.open_or_get("r2", "gate-b", {"squadId":"s3"})
    assert separate.id != first.id


def test_payment_collection_unlocks_checkout_only_after_everyone_pays():
    pool_engine.pools.clear()
    payments.clear()
    client = TestClient(app)
    squad_members = [m.model_dump() for m in SQUAD.members]
    created = client.post("/api/pools", json={"restaurantId":"r1", "gateId":"gate-b", "squadId":"squad-42", "cart":{"total":700}, "members":squad_members})
    assert created.status_code == 200
    pool_id = created.json()["pool"]["id"]
    assert created.json()["pool"]["savings"] == 120
    assert client.post(f"/api/pools/{pool_id}/checkout").status_code == 409
    for member in squad_members:
        assert client.post(f"/api/pools/{pool_id}/payments", json={"memberId":member["id"]}).status_code == 200
    assert client.post(f"/api/pools/{pool_id}/close-window").json()["pool"]["status"] == "locked"
    assert client.post(f"/api/pools/{pool_id}/checkout").json()["pool"]["status"] == "placed"


def test_live_adapter_uses_discovered_schema_and_structured_result(monkeypatch, tmp_path):
    live = LiveMcpAdapter(schema_dir=tmp_path)
    live.tools["food"]["search_restaurants"] = {"name":"search_restaurants", "inputSchema":{
        "type":"object", "properties":{"query":{"type":"string"}}, "required":["query"]}}
    async def fake_request(server, method, params=None):
        assert server == "food" and method == "tools/call"
        return {"structuredContent":{"restaurants":[{"id":"rest-1"}]}}
    monkeypatch.setattr(live, "_request", fake_request)
    result = asyncio.run(live.call_capability("food", "search_restaurants", {"query":"dosa"}))
    assert result["restaurants"][0]["id"] == "rest-1"
    try:
        asyncio.run(live.call_capability("food", "search_restaurants", {"wrong":"arg"}))
        assert False, "invalid schema arguments must fail before network calls"
    except McpCallError as error:
        assert error.status == 422


def test_dineout_filters_by_party_size_and_per_head_budget():
    matches = search_dineout("North Indian", party_size=4, budget=500)
    assert matches and all(r["capacity"] >= 4 and r["perHeadEstimate"] <= 500 for r in matches)


def test_squad_table_requires_explicit_confirmation():
    try:
        reserve_table("d4", "d4-19:00", 4, 500, False)
        assert False, "table booking must require explicit confirmation"
    except ValueError as error:
        assert "Explicit confirmation" in str(error)


def test_squad_table_booking_and_mock_tracking_journey():
    client = TestClient(app)
    tables = client.get("/api/dineout/restaurants", params={"q":"North Indian", "party_size":4, "budget":500}).json()
    assert [table["id"] for table in tables] == ["d4"]
    slots = client.get("/api/dineout/d4/slots", params={"date":"2026-12-17", "party_size":4}).json()["slots"]
    assert slots[0]["slotId"] == "d4-19:00"
    assert client.post("/api/dineout/book", json={"confirmed":False}).status_code == 409
    booked = client.post("/api/dineout/book", json={"confirmed":True,"restaurantId":"d4","slotId":"d4-19:00","partySize":4,"budget":500})
    assert booked.status_code == 200 and booked.json()["status"] == "confirmed"

    pool_engine.pools.clear(); payments.clear(); tracking_state.clear(); table_bookings.clear()
    members_data = [m.model_dump() for m in SQUAD.members]
    created = client.post("/api/pools", json={"restaurantId":"r1","gateId":"gate-b","squadId":"squad-42","cart":{"total":700},"members":members_data}).json()
    pool_id = created["pool"]["id"]
    for member in members_data:
        client.post(f"/api/pools/{pool_id}/payments", json={"memberId":member["id"]})
    client.post(f"/api/pools/{pool_id}/close-window")
    assert client.post(f"/api/pools/{pool_id}/checkout").status_code == 200
    assert client.get(f"/api/tracking/{pool_id}").json()["status"] == "confirmed"
    for _ in range(4):
        tracked = client.post(f"/api/tracking/{pool_id}/time-lapse").json()
    assert tracked["status"] == "delivered"


def test_ops_metrics_include_simulation_note_and_assumptions():
    metrics = TestClient(app).get("/api/ops/metrics").json()
    assert metrics["simulatedPoolEngine"] is True
    assert metrics["assumptions"]["soloDeliveryFee"] == 35
    assert metrics["poolRate"] >= 0
    assert metrics["heatmap"] and metrics["heatmap"][0]["hours"]


def test_impact_defaults_come_from_assumptions_config():
    defaults=TestClient(app).get("/api/impact/defaults").json()
    assert defaults["activeStudents"]==12000
    assert defaults["soloDeliveryFee"]==35
    assert defaults["pooledDeliveryFee"]==20
    assert defaults["riderCostPerDrop"]==45
