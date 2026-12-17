from typing import Literal

from .db import log_event

AnalyticsEventName = Literal[
    "squad_created", "intent_submitted", "proposal_viewed", "pool_joined",
    "pool_locked", "payment_collected", "checkout_confirmed", "order_delivered", "table_booked",
]
ANALYTICS_EVENT_NAMES: tuple[str, ...] = (
    "squad_created", "intent_submitted", "proposal_viewed", "pool_joined",
    "pool_locked", "payment_collected", "checkout_confirmed", "order_delivered", "table_booked",
)


def emit_analytics_event(name: AnalyticsEventName, entity_id: str, properties: dict) -> None:
    if name not in ANALYTICS_EVENT_NAMES:
        raise ValueError(f"Unsupported analytics event: {name}")
    log_event("analytics", entity_id, {"event": name, "properties": properties})
