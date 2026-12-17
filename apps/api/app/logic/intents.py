import re
import inspect
from typing import Any

from pydantic import ValidationError

from ..models import Intent

PRICE_RE = re.compile(r"(?:under|max(?:imum)?|below|upto|up to)\s*[₹r]?\s*(\d+)", re.I)


def fallback_parse(text: str, diet: str = "veg") -> Intent:
    """Reliable rules-only parser used when no LLM is configured or output is invalid."""
    lower = text.casefold()
    cuisines = [name for name in ("north indian", "south indian", "biryani", "street food", "chinese", "italian") if name in lower]
    max_price = int(PRICE_RE.search(lower).group(1)) if PRICE_RE.search(lower) else 250
    spice = "mild" if any(term in lower for term in ("mild", "not spicy", "less spicy")) else "hot" if any(term in lower for term in ("spicy", "hot", "extra chilli")) else "medium"
    avoid = [term for term in ("onion", "garlic", "peanut", "dairy", "gluten") if f"no {term}" in lower or f"without {term}" in lower]
    must_have = [term for term in ("paneer", "chicken", "egg", "crispy", "wrap", "biryani", "dosa") if term in lower]
    detected_diet = next((d for d in ("jain", "nonveg", "egg", "veg") if d in lower), diet)
    mood = next((m for m in ("comfort", "light", "celebratory", "healthy", "hungry") if m in lower), "hungry")
    return Intent(cuisines=cuisines, diet=detected_diet, maxPrice=max_price, spice=spice, avoid=avoid, mustHave=must_have, mood=mood)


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
