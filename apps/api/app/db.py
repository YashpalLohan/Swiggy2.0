import json
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Field, Session, SQLModel, create_engine, select, delete


class StoredEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    entity_type: str = Field(index=True)
    entity_id: str = Field(index=True)
    payload: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)


def _make_engine():
    url = os.getenv("DATABASE_URL", "sqlite:///./swiggy_squad.db")
    connect_args = {"check_same_thread":False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


engine = _make_engine()
_initialized = False


def init_db() -> None:
    global _initialized
    SQLModel.metadata.create_all(engine)
    _initialized = True


def log_event(entity_type: str, entity_id: str, payload: dict) -> None:
    if not _initialized:
        init_db()
    with Session(engine) as session:
        session.add(StoredEvent(entity_type=entity_type, entity_id=entity_id, payload=json.dumps(payload, ensure_ascii=False)))
        session.commit()


def read_events(entity_type: str | None = None) -> list[dict]:
    if not _initialized:
        init_db()
    with Session(engine) as session:
        query = select(StoredEvent).order_by(StoredEvent.created_at)
        if entity_type:
            query = query.where(StoredEvent.entity_type == entity_type)
        return [{"id":e.id,"entityType":e.entity_type,"entityId":e.entity_id,
                 "payload":json.loads(e.payload),"createdAt":e.created_at.isoformat()}
                for e in session.exec(query).all()]


def clear_events() -> None:
    if not _initialized:
        init_db()
    with Session(engine) as session:
        session.exec(delete(StoredEvent))
        session.commit()
