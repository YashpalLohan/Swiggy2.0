from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4


RESTAURANTS = [
    {"id":"d1", "name":"Udupi Upahar", "cuisines":["south Indian","vegetarian"], "rating":4.4, "costForTwo":700, "distanceKm":0.9, "vibe":"Casual · pure veg", "capacity":8},
    {"id":"d2", "name":"Copper Chimney", "cuisines":["north Indian","mughlai"], "rating":4.5, "costForTwo":1200, "distanceKm":1.8, "vibe":"Comfortable · group friendly", "capacity":12},
    {"id":"d3", "name":"The Terrace Social", "cuisines":["continental","north Indian"], "rating":4.2, "costForTwo":1600, "distanceKm":2.1, "vibe":"Rooftop · lively", "capacity":10},
    {"id":"d4", "name":"Biryani Stories", "cuisines":["biryani","north Indian"], "rating":4.3, "costForTwo":900, "distanceKm":1.4, "vibe":"Relaxed · student favourite", "capacity":6},
]
TIMES = ["19:00", "19:30", "20:00", "20:30"]


def search_restaurants(query: str, party_size: int, budget: int) -> list[dict[str, Any]]:
    q = query.casefold().strip()
    results = []
    for restaurant in RESTAURANTS:
        if q and q not in restaurant["name"].casefold() and not any(q in cuisine.casefold() for cuisine in restaurant["cuisines"]):
            continue
        if restaurant["capacity"] < party_size or restaurant["costForTwo"] / 2 > budget:
            continue
        results.append({**restaurant, "perHeadEstimate": restaurant["costForTwo"] // 2,
                        "slots": [{"slotId":f"{restaurant['id']}-{time}", "time":time, "available":restaurant["capacity"]} for time in TIMES]})
    return sorted(results, key=lambda r: (-r["rating"], r["perHeadEstimate"], r["id"]))


def book_table(restaurant_id: str, slot_id: str, party_size: int, budget: int, confirmed: bool) -> dict[str, Any]:
    if not confirmed:
        raise ValueError("Explicit confirmation is required before booking")
    restaurant = next((r for r in RESTAURANTS if r["id"] == restaurant_id), None)
    if restaurant is None:
        raise ValueError("Restaurant not found")
    if restaurant["capacity"] < party_size or restaurant["costForTwo"] / 2 > budget:
        raise ValueError("This restaurant does not fit the party size or per-head budget")
    if slot_id not in {f"{restaurant_id}-{time}" for time in TIMES}:
        raise ValueError("That table slot is no longer available")
    time_text = slot_id.removeprefix(f"{restaurant_id}-")
    return {"id":str(uuid4()), "restaurantId":restaurant_id, "restaurantName":restaurant["name"],
            "slot":time_text, "date":date.today().isoformat(), "partySize":party_size,
            "perHeadBudget":budget, "status":"confirmed", "reference":f"SD-{uuid4().hex[:6].upper()}"}

