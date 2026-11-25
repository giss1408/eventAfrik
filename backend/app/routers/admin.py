"""The eventAfrik team: verify vendors, suspend an abusive event, pay out approved withdrawals. Authenticator code required (see deps.current_admin);
money actions need a recent password and a live session on top."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from regisse_kit.phone import mask_phone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.db import get_session
from app.deps import AdminMe, current_admin
from app.errors import BadRequest, Conflict, NotFound
from app.models import Event, EventMember, Vendor, Withdrawal
from app.schemas import PaidIn, Strict
from app.services import audit
from pydantic import Field

router = APIRouter(prefix="/v1/admin", tags=["admin"])


class ReasonIn(Strict):
    reason: str = Field(min_length=3, max_length=200)


@router.get("/vendors")
async def vendors(status: str = Query(default="pending", pattern="^(pending|verified|suspended)$"), limit: int = Query(default=50, ge=1, le=200), _: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await db.scalars(select(Vendor).where(Vendor.status == status).order_by(Vendor.id).limit(limit))).all()
    return [{"id": v.id, "slug": v.slug, "business_name": v.business_name, "category": v.category, "city": v.city, "contact_phone": v.contact_phone, "description": v.description, "status": v.status} for v in rows]


async def _vendor_status(db: AsyncSession, admin: AdminMe, vendor_id: int, status: str) -> dict:
    v = await db.get(Vendor, vendor_id)
    if v is None:
        raise NotFound()
    v.status = status
    audit.record(db, actor=f"admin:{admin.id}", action=f"vendor.{status}", entity="vendor", entity_id=v.id)
    await db.commit()
    return {"id": v.id, "status": v.status}


@router.post("/vendors/{vendor_id}/verify")
async def verify_vendor(vendor_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    return await _vendor_status(db, a, vendor_id, "verified")


@router.post("/vendors/{vendor_id}/suspend")
async def suspend_vendor(vendor_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    return await _vendor_status(db, a, vendor_id, "suspended")


@router.post("/events/{event_id}/suspend")
async def suspend_event(event_id: int, body: ReasonIn, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    """Fraud or abuse: the public page disappears and money stops moving. Nothing is deleted."""
    e = await db.get(Event, event_id)
    if e is None:
        raise NotFound()
    e.status = "suspended"
    audit.record(db, actor=f"admin:{a.id}", action="event.suspended", event_id=e.id, entity="event", entity_id=e.id, reason=body.reason)
    await db.commit()
    return {"id": e.id, "status": e.status}


@router.post("/events/{event_id}/restore")
async def restore_event(event_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    e = await db.get(Event, event_id)
    if e is None or e.status != "suspended":
        raise NotFound()
    e.status = "draft"  # the organizers publish it again deliberately
    audit.record(db, actor=f"admin:{a.id}", action="event.restored", event_id=e.id, entity="event", entity_id=e.id)
    await db.commit()
    return {"id": e.id, "status": e.status}


@router.post("/events/{event_id}/verify")
async def verify_event(event_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    """The 'page vérifiée' badge. A funeral can only be verified once the family lead AND the treasurer have each signed in with their own number
    (the two signatures that move the money exist for real); any event must be published. The check is the team's, the badge is public."""
    e = await db.get(Event, event_id)
    if e is None:
        raise NotFound()
    if e.status != "published":
        raise Conflict("not_published", "Seul un événement publié peut être vérifié.")
    if e.kind == "funeral":
        active = {r for (r,) in (await db.execute(select(EventMember.role).where(EventMember.event_id == event_id, EventMember.status == "active", EventMember.person_id.is_not(None)))).all()}
        missing = [r for r in ("lead", "treasurer") if r not in active]
        if missing:
            raise Conflict("committee_incomplete", "Le chef de famille et le trésorier doivent être au comité et s'être connectés avec leur propre numéro.")
    e.verified_at = datetime.now().astimezone()
    audit.record(db, actor=f"admin:{a.id}", action="event.verified", event_id=e.id, entity="event", entity_id=e.id)
    await db.commit()
    return {"id": e.id, "verified": True}


@router.post("/events/{event_id}/unverify")
async def unverify_event(event_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    e = await db.get(Event, event_id)
    if e is None:
        raise NotFound()
    e.verified_at = None
    audit.record(db, actor=f"admin:{a.id}", action="event.unverified", event_id=e.id, entity="event", entity_id=e.id)
    await db.commit()
    return {"id": e.id, "verified": False}


@router.get("/withdrawals")
async def to_pay(status: str = Query(default="approved", pattern="^(requested|approved|paid|rejected|cancelled)$"), _: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> list[dict]:
    rows = (await db.scalars(select(Withdrawal).where(Withdrawal.status == status).order_by(Withdrawal.id).limit(200))).all()
    return [{"id": w.id, "event_id": w.event_id, "amount_xof": w.amount_xof, "provider": w.provider, "wallet": w.wallet_masked, "status": w.status, "decided_at": w.decided_at} for w in rows]


@router.get("/withdrawals/{withdrawal_id}")
async def to_pay_detail(withdrawal_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    """The full wallet number, to pay it. Every read is audited."""
    w = await db.get(Withdrawal, withdrawal_id)
    if w is None:
        raise NotFound()
    audit.record(db, actor=f"admin:{a.id}", action="withdrawal.wallet_read", event_id=w.event_id, entity="withdrawal", entity_id=w.id)
    await db.commit()
    return {"id": w.id, "event_id": w.event_id, "amount_xof": w.amount_xof, "provider": w.provider, "wallet": security.decrypt(w.wallet_enc), "status": w.status, "reason": w.reason}


@router.post("/withdrawals/{withdrawal_id}/paid")
async def mark_paid(withdrawal_id: int, body: PaidIn, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    await a.require_recent_password()
    w = await db.scalar(select(Withdrawal).where(Withdrawal.id == withdrawal_id).with_for_update())
    if w is None:
        raise NotFound()
    if w.status != "approved":
        raise Conflict("not_approved", "Seul un retrait signé par tous les signataires peut être payé.")
    w.status, w.payout_ref, w.paid_at = "paid", body.payout_ref, datetime.now().astimezone()
    audit.record(db, actor=f"admin:{a.id}", action="withdrawal.paid", event_id=w.event_id, entity="withdrawal", entity_id=w.id, payout_ref=body.payout_ref)
    await db.commit()
    return {"id": w.id, "status": w.status}
