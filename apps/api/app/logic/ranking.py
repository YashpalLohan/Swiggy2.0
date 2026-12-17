from typing import Any


def _diet_ok(diet: str, item_diets: set[str]) -> bool:
    if diet == "veg":
        return "veg" in item_diets
    if diet == "jain":
        return "jain" in item_diets
    if diet == "egg":
        return bool(item_diets & {"egg", "veg"})
    return bool(item_diets & {"nonveg", "egg", "veg"})


def score_restaurant(restaurant: dict[str, Any], members: list[dict[str, Any]]) -> dict[str, Any] | None:
    menu = restaurant.get("menu", [])
    diets = {item["diet"] for item in menu}
    if any(not _diet_ok(member["parsedIntent"]["diet"], diets) for member in members):
        return None
    cuisine_scores = [float(any(c.lower() in [x.lower() for x in restaurant.get("cuisines", [])] for c in m["parsedIntent"]["cuisines"])) for m in members]
    cuisine = sum(cuisine_scores) / max(1, len(members))
    budget = sum(any(item["price"] <= m["parsedIntent"]["maxPrice"] and _diet_ok(m["parsedIntent"]["diet"], {item["diet"]}) for item in menu) for m in members) / max(1, len(members))
    rating = min(1.0, restaurant.get("rating", 0) / 5)
    eta_fit = max(0.0, 1 - max(0, restaurant.get("etaMinutes", 45) - 20) / 40)
    student_price = max(0.0, min(1.0, 1 - (restaurant.get("priceForTwo", 600) - 250) / 750))
    score = .35*cuisine + .25*budget + .15*rating + .15*eta_fit + .10*student_price
    flags = []
    for member in members:
        has_fit = any(item["price"] <= member["parsedIntent"]["maxPrice"] and _diet_ok(member["parsedIntent"]["diet"], {item["diet"]}) for item in menu)
        if not has_fit:
            flags.append(f"{member['name']} may exceed their budget")
    return {"restaurant": restaurant, "score": round(score, 4), "flags": flags,
            "reason": f"{restaurant['name']} covers every diet, fits {int(budget*100)}% of budgets, and averages {restaurant.get('etaMinutes')} min delivery."}


def rank_restaurants(restaurants: list[dict[str, Any]], members: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    ranked = [result for r in restaurants if (result := score_restaurant(r, members)) is not None]
    return sorted(ranked, key=lambda r: (-r["score"], r["restaurant"]["id"]))[:limit]
