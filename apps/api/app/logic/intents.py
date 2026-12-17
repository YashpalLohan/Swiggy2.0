import re
import inspect
from typing import Any

from pydantic import ValidationError

from ..models import Intent


_PRICE = re.compile(
    r"(?:under|below|max(?:imum)?|upto|up to|budget|<=|under|less than)\s*[₹r]?\s*(\d+)"
    r"|(?:₹|rs\.?\s*)(\d+)\s*(?:ke andar|tak|max)?"
    r"|(\d+)\s*(?:ke andar|tak|rup(?:ay|ees)?|rs\.?|₹)", re.I
)
_HINDI_PRICES = {
    "pachas": 50, "pachaas": 50, "sau": 100, "ek sau": 100,
    "dedh sau": 150, "derh sau": 150, "ek sau pachas": 150,
    "ek sau pachaas": 150, "do sau": 200, "teen sau": 300,
    "char sau": 400, "chaar sau": 400, "paanch sau": 500,
}
_AVOIDS = {
    "onion": ("onion", "pyaz"), "garlic": ("garlic", "lehsun"),
    "peanut": ("peanut", "moongfali"), "dairy": ("dairy", "milk", "doodh"),
    "gluten": ("gluten",), "tomato": ("tomato", "tamatar"),
    "chilli": ("chilli", "chili", "mirchi"),
}
_FOODS = {
    "paneer": ("paneer",), "chicken": ("chicken",), "egg": ("egg", "anda"),
    "crispy": ("crispy", "crunchy", "kurkura"), "wrap": ("wrap", "roll", "rolls", "frankie"),
    "biryani": ("biryani", "biriyani"), "dosa": ("dosa",), "pizza": ("pizza",),
    "burger": ("burger",), "rice": ("rice", "chawal"), "dal": ("dal", "daal"),
}


def _price_from_text(lower: str) -> int | None:
    match = _PRICE.search(lower)
    if match:
        return int(next(value for value in match.groups() if value))
    for phrase, amount in sorted(_HINDI_PRICES.items(), key=lambda item: -len(item[0])):
        if re.search(rf"\b{re.escape(phrase)}\b", lower):
            return amount
    return None


def fallback_parse(text: str, diet: str = "veg") -> Intent:
    """Parse English, Roman Hindi and Hinglish deterministically, without network access."""
    lower = re.sub(r"\s+", " ", text.casefold()).strip()
    cuisines = []
    cuisine_patterns = {
        "north indian": ("north indian", "punjabi"),
        "south indian": ("south indian", "dosa", "idli", "uttapam"),
        "biryani": ("biryani", "biriyani"),
        "street food": ("street food", "roll", "rolls", "frankie", "chaat"),
        "chinese": ("chinese", "indo chinese", "manchurian"),
        "italian": ("italian", "pizza", "pasta"),
    }
    for cuisine, terms in cuisine_patterns.items():
        if any(term in lower for term in terms):
            cuisines.append(cuisine)

    max_price = _price_from_text(lower) or 250
    mild = any(term in lower for term in ("not spicy", "less spicy", "mild", "kam teekha", "kam tikha", "mirchi kam", "no spice"))
    spice = "mild" if mild else "hot" if any(term in lower for term in ("spicy", "teekha", "tikha", "extra chilli", "extra chili", "masaledar")) else "medium"

    avoid = []
    for term, aliases in _AVOIDS.items():
        if any(re.search(rf"\b(?:no|without|bina|avoid)\b[^,;.]*\b{re.escape(alias)}\b", lower) or re.search(rf"\b{re.escape(alias)}\b[^,;.]*\bnahi\s+chahiye\b", lower) for alias in aliases):
            avoid.append(term)

    if re.search(r"\bjain\b", lower):
        detected_diet = "jain"
    elif re.search(r"\b(non[ -]?veg|nonvegetarian|chicken|mutton|meat)\b", lower):
        detected_diet = "nonveg"
    elif re.search(r"\b(egg|anda|eggetarian)\b", lower):
        detected_diet = "egg"
    elif re.search(r"\b(veg|vegetarian|shakahari)\b", lower):
        detected_diet = "veg"
    else:
        detected_diet = diet

    must_have = [food for food, terms in _FOODS.items() if any(re.search(rf"\b{re.escape(term)}\b", lower) for term in terms)]
    mood = next((mood for mood, terms in (
        ("light", ("light", "halka", "halki", "simple")),
        ("healthy", ("healthy", "healthier", "sehat")),
        ("comfort", ("comfort", "ghar jaisa", "ghar ka")),
        ("celebratory", ("celebratory", "treat", "party")),
    ) if any(term in lower for term in terms)), "hungry")
    return Intent(cuisines=cuisines, diet=detected_diet, maxPrice=max_price, spice=spice,
                  avoid=avoid, mustHave=must_have, mood=mood)


def parse_intent(text: str, diet: str = "veg", llm: Any = None) -> Intent:
    """Validate structured provider output, make one retry after schema/parse failure, then fallback."""
    if llm is None:
        return fallback_parse(text, diet)
    for attempt in range(2):
        try:
            raw = llm(text, attempt=attempt)
            if isinstance(raw, str):
                import json
                raw = json.loads(raw)
            return Intent.model_validate(raw)
        except (ValueError, TypeError, ValidationError, KeyError):
            continue
    return fallback_parse(text, diet)


async def parse_intent_async(text: str, diet: str = "veg", llm: Any = None) -> Intent:
    """Async structured parser with one retry, then a deterministic local fallback."""
    if llm is None:
        return fallback_parse(text, diet)
    for attempt in range(2):
        try:
            raw = llm(text, attempt=attempt)
            if inspect.isawaitable(raw):
                raw = await raw
            if isinstance(raw, str):
                import json
                raw = json.loads(raw)
            return Intent.model_validate(raw)
        except Exception:
            continue
    return fallback_parse(text, diet)
