from typing import Any

from .ranking import _diet_ok


def build_cart(restaurant: dict[str, Any], members: list[dict[str, Any]], pooled_fee: int = 20, platform_fee: int = 0) -> dict[str, Any]:
    menu = restaurant["menu"]
    lines = []
    for member in members:
        intent = member["parsedIntent"]
        candidates = [item for item in menu if item["price"] <= intent["maxPrice"] and _diet_ok(intent["diet"], {item["diet"]})]
        candidates.sort(key=lambda item: (not any(tag in item["tags"] for tag in intent["mustHave"]), item["price"], item["id"]))
        if not candidates:
            raise ValueError(f"No item fits {member['name']} within diet and budget constraints")
        item = candidates[0]
        lines.append({"memberId": member["id"], "memberName": member["name"], "item": item, "subtotal": item["price"]})
    fees = split_rupees(pooled_fee + platform_fee, [line["subtotal"] for line in lines])
    for line, fee in zip(lines, fees):
        line["feeShare"] = fee
        line["total"] = line["subtotal"] + fee
    return {"restaurantId": restaurant["id"], "restaurantName": restaurant["name"], "items": lines,
            "subtotal": sum(x["subtotal"] for x in lines), "deliveryFee": pooled_fee, "platformFee": platform_fee,
            "fees": pooled_fee + platform_fee, "total": sum(x["total"] for x in lines)}


def split_rupees(amount: int, weights: list[int]) -> list[int]:
    """Proportional whole-rupee shares; deterministic largest remainder, exact sum."""
    if not weights:
        return []
    total_weight = sum(weights)
    if total_weight <= 0:
        quotient, remainder = divmod(amount, len(weights))
        return [quotient + (i < remainder) for i in range(len(weights))]
    quotients = [divmod(amount * w, total_weight) for w in weights]
    shares = [quotient for quotient, _ in quotients]
    remainder = amount - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: (-quotients[i][1], i))
    for i in order[:remainder]:
        shares[i] += 1
    return shares
