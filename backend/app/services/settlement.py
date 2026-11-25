"""The ONE place a contribution becomes money. Webhooks and the sandbox both come through here.

Rules: a delivery is processed once (PaymentEvent); only the provider's amount equal to ours settles (otherwise `disputed`, nothing credited);
a succeeded contribution never changes again; late money wins over our own expiry (a donor who paid after 24 h is credited).
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.kinds import commission
from app.models import Contribution, Event, PaymentEvent
from app.services import audit


async def settle(db: AsyncSession, *, provider: str, provider_event_id: str, provider_ref: str, status: str, amount_xof: int) -> str:
    """Returns the outcome: duplicate | unknown_ref | applied | ignored | mismatch. Caller commits."""
    first = await db.scalar(insert(PaymentEvent).values(provider=provider, provider_event_id=provider_event_id, outcome="received")
                            .on_conflict_do_nothing(constraint="uq_payment_event").returning(PaymentEvent.id))
    if first is None:
        return "duplicate"
    pe = await db.get(PaymentEvent, first)
    c = await db.scalar(select(Contribution).where(Contribution.provider == provider, Contribution.provider_ref == provider_ref).with_for_update())
    if c is None:
        pe.outcome = "unknown_ref"
        return "unknown_ref"
    actor = f"provider:{provider}"
    if c.status == "succeeded" or c.status == "disputed":
        pe.outcome = "ignored"
        return "ignored"
    if status == "failed":
        if c.status == "pending":
            c.status = "failed"
            audit.record(db, actor=actor, action="contribution.failed", event_id=c.event_id, entity="contribution", entity_id=c.id)
            pe.outcome = "applied"
            return "applied"
        pe.outcome = "ignored"
        return "ignored"
    if amount_xof != c.amount_xof:
        c.status = "disputed"
        audit.record(db, actor=actor, action="contribution.amount_mismatch", event_id=c.event_id, entity="contribution", entity_id=c.id, expected=c.amount_xof, got=amount_xof)
        pe.outcome = "mismatch"
        return "mismatch"
    event = await db.get(Event, c.event_id)
    c.status, c.fee_xof, c.completed_at = "succeeded", commission(event.kind, c.amount_xof), datetime.now().astimezone()
    audit.record(db, actor=actor, action="contribution.succeeded", event_id=c.event_id, entity="contribution", entity_id=c.id, amount=c.amount_xof)
    pe.outcome = "applied"
    return "applied"
