"""The ONE place a contribution becomes money. Webhooks and the sandbox both come through here.

Rules: a delivery is processed once (PaymentEvent); only the provider's amount equal to ours settles (otherwise `disputed`, nothing credited);
a succeeded contribution never changes again; late money wins over our own expiry (a donor who paid after 24 h is credited).
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.kinds import commission
from app.config import get_settings
from app.models import Contribution, Event, Invoice, InvoicePayment, PaymentEvent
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
        p = await db.scalar(select(InvoicePayment).where(InvoicePayment.provider == provider, InvoicePayment.provider_ref == provider_ref).with_for_update())
        if p is None:
            pe.outcome = "unknown_ref"
            return "unknown_ref"
        pe.outcome = await _settle_invoice_payment(db, p, provider, status, amount_xof)
        return pe.outcome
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


async def _settle_invoice_payment(db: AsyncSession, p: InvoicePayment, provider: str, status: str, amount_xof: int) -> str:
    """A client's payment towards an invoice. Same rules as a contribution, plus: the invoice is locked, and money that would take the
    invoice above its total is `disputed` (it arrived, so it is not lost, but it is not credited: it needs a human and a refund)."""
    actor = f"provider:{provider}"
    if p.status in ("succeeded", "disputed"):
        return "ignored"
    if status == "failed":
        if p.status == "pending":
            p.status = "failed"
            audit.record(db, actor=actor, action="invoice_payment.failed", entity="invoice", entity_id=p.invoice_id)
            return "applied"
        return "ignored"
    inv = await db.scalar(select(Invoice).where(Invoice.id == p.invoice_id).with_for_update())
    if amount_xof != p.amount_xof:
        p.status = "disputed"
        audit.record(db, actor=actor, action="invoice_payment.amount_mismatch", entity="invoice", entity_id=inv.id, expected=p.amount_xof, got=amount_xof)
        return "mismatch"
    from app.services import docs

    if await docs.paid_of(db, inv.id) + p.amount_xof > inv.total_xof:
        p.status = "disputed"
        audit.record(db, actor=actor, action="invoice_payment.overpaid", entity="invoice", entity_id=inv.id, amount=p.amount_xof)
        return "mismatch"
    p.status, p.fee_xof, p.completed_at = "succeeded", p.amount_xof * get_settings().vendor_commission_bps // 10_000, datetime.now().astimezone()
    await db.flush()
    if await docs.paid_of(db, inv.id) >= inv.total_xof:
        inv.status = "paid"
    audit.record(db, actor=actor, action="invoice_payment.succeeded", entity="invoice", entity_id=inv.id, amount=p.amount_xof)
    return "applied"
