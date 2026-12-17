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
    breakdown = {
        "cuisineOverlap":{"fraction":round(cuisine,4),"weight":.35,"points":round(.35*cuisine,4)},
        "budgetFit":{"fraction":round(budget,4),"weight":.25,"points":round(.25*budget,4)},
        "rating":{"fraction":round(rating,4),"weight":.15,"points":round(.15*rating,4)},
        "etaFit":{"fraction":round(eta_fit,4),"weight":.15,"points":round(.15*eta_fit,4)},
        "studentFriendlyPriceBand":{"fraction":round(student_price,4),"weight":.10,"points":round(.10*student_price,4)},
    }
    score = sum(value["points"] for value in breakdown.values())
    flags = []
    for member in members:
        has_fit = any(item["price"] <= member["parsedIntent"]["maxPrice"] and _diet_ok(member["parsedIntent"]["diet"], {item["diet"]}) for item in menu)
        if not has_fit:
            flags.append(f"{member['name']} may exceed their budget")
    return {"restaurant": restaurant, "score": round(score, 4), "breakdown":breakdown, "flags": flags,
            "reason": f"{restaurant['name']} covers every diet, fits {int(budget*100)}% of budgets, and averages {restaurant.get('etaMinutes')} min delivery."}


def rank_restaurants(restaurants: list[dict[str, Any]], members: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    ranked = [result for r in restaurants if (result := score_restaurant(r, members)) is not None]
    return sorted(ranked, key=lambda r: (-r["score"], r["restaurant"]["id"]))[:limit]


def proposal_analysis(restaurants: list[dict[str, Any]], members: list[dict[str, Any]], limit: int = 3) -> dict[str, Any]:
    ranked=[]
    rejected=[]
    for restaurant in restaurants:
        menu=restaurant.get("menu",[])
        unserved=[member["name"] for member in members if not any(_diet_ok(member["parsedIntent"]["diet"],{item["diet"]}) for item in menu)]
        if unserved:
            rejected.append({"restaurant":restaurant["name"],"reason":"No menu item satisfies the diet constraint for: "+", ".join(unserved)})
        else:
            ranked.append(score_restaurant(restaurant,members))
    ordered=sorted((item for item in ranked if item is not None),key=lambda item:(-item["score"],item["restaurant"]["id"]))
    return {"proposals":ordered[:limit],"hardFilterResults":rejected,
            "scoreWeights":{"cuisineOverlap":.35,"budgetFit":.25,"rating":.15,"etaFit":.15,"studentFriendlyPriceBand":.10}}
