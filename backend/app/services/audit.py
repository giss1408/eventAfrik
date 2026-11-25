from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


def record(db: AsyncSession, *, actor: str | None, action: str, event_id: int | None = None, entity: str | None = None, entity_id: int | None = None, **detail) -> None:
    """Add an audit row to the current transaction. Details must never hold a phone number, a token or a wallet."""
    db.add(AuditLog(actor=actor, action=action, event_id=event_id, entity=entity, entity_id=entity_id, detail=detail or None))
