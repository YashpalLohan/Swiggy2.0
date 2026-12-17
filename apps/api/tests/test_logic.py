from app.logic.cart import build_cart, split_rupees
from app.logic.intents import fallback_parse, parse_intent
from app.logic.ranking import rank_restaurants
from app.seed import RESTAURANTS, SQUAD


def members():
    return [m.model_dump() for m in SQUAD.members]


def test_fallback_parser_extracts_price_diet_and_food():
    parsed = fallback_parse("Jain paneer wrap, not spicy, under ₹190", "veg")
    assert parsed.diet == "jain"
    assert parsed.maxPrice == 190
    assert "paneer" in parsed.mustHave
    assert parsed.spice == "mild"


def test_parser_retries_once_then_falls_back():
    attempts = []
    def invalid(text, attempt):
        attempts.append(attempt)
        return {"wrong": True}
    assert parse_intent("crispy dosa under 150", llm=invalid).maxPrice == 150
    assert attempts == [0, 1]


def test_ranking_returns_top_three_and_excludes_unsatisfied_diet():
    ranked = rank_restaurants(RESTAURANTS, members())
    assert ranked and len(ranked) <= 3
    impossible = [{**members()[0], "parsedIntent": {**members()[0]["parsedIntent"], "diet": "jain"}}]
    assert rank_restaurants([RESTAURANTS[0]], impossible) == []


def test_cart_is_deterministic_and_fee_split_sums_exactly():
    cart = build_cart(RESTAURANTS[0], members(), 17)
    assert cart["fees"] == 17
    assert sum(x["feeShare"] for x in cart["items"]) == 17
    assert cart == build_cart(RESTAURANTS[0], members(), 17)
    assert split_rupees(3, [1, 1, 1]) == [1, 1, 1]
