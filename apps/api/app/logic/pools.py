from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from uuid import uuid4


class PoolStatus(StrEnum):
    OPEN = "open"
    LOCKED = "locked"
    PLACED = "placed"
    DELIVERED = "delivered"


@dataclass
class Pool:
    id: str
    restaurant_id: str
    gate_id: str
    window_start: datetime
    window_end: datetime
    status: PoolStatus = PoolStatus.OPEN
    orders: list[dict] = field(default_factory=list)
    solo_fee: int = 35
    pooled_fee: int = 20
    minimum_orders: int = 2
    solo_fallback: bool = False
    fallback_recomputed: bool = False

    @property
    def savings(self) -> int:
        if self.solo_fallback:
            return 0
        order_count = sum(order.get("memberCount", 1) for order in self.orders)
        return max(0, order_count * self.solo_fee - self.pooled_fee)

    def join(self, order: dict, now: datetime | None = None, max_size: int = 8) -> None:
        now = now or datetime.now(timezone.utc)
        self.advance(now)
        if self.status != PoolStatus.OPEN or len(self.orders) >= max_size:
            raise ValueError("This pool is closed to new squads")
        if any(existing["squadId"] == order["squadId"] for existing in self.orders):
            raise ValueError("This squad already joined the pool")
        self.orders.append(order)
        if len(self.orders) >= max_size:
            self.status = PoolStatus.LOCKED

    def advance(self, now: datetime | None = None) -> PoolStatus:
        now = now or datetime.now(timezone.utc)
        if self.status == PoolStatus.OPEN and now >= self.window_end:
            self.status = PoolStatus.LOCKED
            self.solo_fallback = len(self.orders) < self.minimum_orders
        return self.status

    def place(self) -> None:
        if self.status != PoolStatus.LOCKED:
            raise ValueError("Pool must be locked before checkout")
        self.status = PoolStatus.PLACED


class PoolEngine:
    def __init__(self, solo_fee: int = 35, pooled_fee: int = 20, max_size: int = 8, minimum_orders: int = 2):
        self.solo_fee = solo_fee
        self.pooled_fee = pooled_fee
        self.max_size = max_size
        self.minimum_orders = minimum_orders
        self.pools: dict[str, Pool] = {}

    def open_or_get(self, restaurant_id: str, gate_id: str, order: dict, now: datetime | None = None) -> Pool:
        now = now or datetime.now(timezone.utc)
        for pool in self.pools.values():
            pool.advance(now)
            if pool.restaurant_id == restaurant_id and pool.gate_id == gate_id and pool.status == PoolStatus.OPEN and pool.window_end > now:
                pool.join(order, now, self.max_size)
                return pool
        pool = Pool(str(uuid4()), restaurant_id, gate_id, now, now + timedelta(minutes=15), solo_fee=self.solo_fee, pooled_fee=self.pooled_fee, minimum_orders=self.minimum_orders)
        pool.join(order, now, self.max_size)
        self.pools[pool.id] = pool
        return pool

    def get(self, pool_id: str) -> Pool | None:
        return self.pools.get(pool_id)

