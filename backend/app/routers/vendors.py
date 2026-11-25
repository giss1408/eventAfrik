"""Vendors (traiteurs, fleuristes, salles...): a profile organizers can find, and a calendar that shows when they are free.
A vendor is a person with a profile; the eventAfrik team verifies it before it is listed (trust is what organizers pay for)."""

import secrets
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, NotFound
from app.models import Vendor, VendorBlockedDate
from app.schemas import BlockedDatesIn, VendorIn, VendorPatch
from app.services import audit

router = APIRouter(prefix="/v1", tags=["vendors"])
MAX_RANGE_DAYS = 366


def vendor_out(v: Vendor, *, private: bool = False) -> dict:
    out = {"slug": v.slug, "business_name": v.business_name, "category": v.category, "city": v.city, "country": v.country, "description": v.description, "contact_phone": v.contact_phone}
    if private:
        out["status"] = v.status
    return out


async def _mine(db: AsyncSession, m: Me) -> Vendor:
    v = await db.scalar(select(Vendor).where(Vendor.owner_id == m.id))
    if v is None:
        raise NotFound("no_vendor_profile", "Créez d'abord votre profil prestataire.")
    return v


@router.post("/vendor/me", status_code=201)
async def create(body: VendorIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = Vendor(owner_id=m.id, slug=secrets.token_urlsafe(8).replace("_", "x").replace("-", "y"), **body.model_dump())
    db.add(v)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("vendor_exists", "Vous avez déjà un profil prestataire.") from None
    audit.record(db, actor=str(m.id), action="vendor.created", entity="vendor", entity_id=v.id)
    await db.commit()
    return vendor_out(v, private=True)


@router.get("/vendor/me")
async def get_mine(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    return vendor_out(await _mine(db, m), private=True)


@router.patch("/vendor/me")
async def patch_mine(body: VendorPatch, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await _mine(db, m)
    for k, val in body.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(v, k, val)
    await db.commit()
    return vendor_out(v, private=True)


def _range(start: date | None, end: date | None) -> tuple[date, date]:
    start = start or date.today()
    end = end or start + timedelta(days=90)
    if end < start or (end - start).days > MAX_RANGE_DAYS:
        raise BadRequest("bad_range", "La période doit être de 366 jours au plus.")
    return start, end


@router.put("/vendor/me/blocked-dates")
async def set_blocked(body: BlockedDatesIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Mark days as booked or unavailable (and free them again). Idempotent: blocking a blocked day is fine."""
    v = await _mine(db, m)
    have = {d for (d,) in (await db.execute(select(VendorBlockedDate.day).where(VendorBlockedDate.vendor_id == v.id))).all()}
    for d in set(body.add) - have:
        db.add(VendorBlockedDate(vendor_id=v.id, day=d))
    for row in (await db.scalars(select(VendorBlockedDate).where(VendorBlockedDate.vendor_id == v.id, VendorBlockedDate.day.in_(set(body.remove))))).all():
        await db.delete(row)
    await db.commit()
    return {"blocked": await _blocked(db, v.id, *_range(None, date.today() + timedelta(days=MAX_RANGE_DAYS)))}


@router.get("/vendor/me/blocked-dates")
async def get_blocked(start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"), m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Her own calendar, whatever her verification status (the public availability route only serves verified vendors)."""
    v = await _mine(db, m)
    s_, e_ = _range(start, end)
    return {"from": s_, "to": e_, "blocked": await _blocked(db, v.id, s_, e_)}


async def _blocked(db: AsyncSession, vendor_id: int, start: date, end: date) -> list[date]:
    return [d for (d,) in (await db.execute(select(VendorBlockedDate.day).where(VendorBlockedDate.vendor_id == vendor_id, VendorBlockedDate.day.between(start, end)).order_by(VendorBlockedDate.day))).all()]


# ---- public directory -----------------------------------------------------------------------------------------------------------------

@router.get("/vendors")
async def directory(category: str | None = Query(default=None, max_length=16), city: str | None = Query(default=None, max_length=80), country: str | None = Query(default=None, pattern="^(CI|CM|SN)$"),
                    available_on: date | None = None, limit: int = Query(default=30, ge=1, le=100), offset: int = Query(default=0, ge=0), db: AsyncSession = Depends(get_session)) -> dict:
    """Verified vendors only. `available_on` hides those who blocked that day: the organizer sees who can actually serve her date."""
    q = select(Vendor).where(Vendor.status == "verified")
    if category:
        q = q.where(Vendor.category == category)
    if country:
        q = q.where(Vendor.country == country)
    if city:
        q = q.where(Vendor.city.ilike(city.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%", escape="\\"))
    if available_on:
        q = q.where(~Vendor.id.in_(select(VendorBlockedDate.vendor_id).where(VendorBlockedDate.day == available_on)))
    rows = (await db.scalars(q.order_by(Vendor.business_name).limit(limit).offset(offset))).all()
    return {"items": [vendor_out(v) for v in rows]}


async def _public(db: AsyncSession, slug: str) -> Vendor:
    v = await db.scalar(select(Vendor).where(Vendor.slug == slug, Vendor.status == "verified"))
    if v is None:
        raise NotFound()
    return v


@router.get("/vendors/{slug}")
async def public_profile(slug: str, db: AsyncSession = Depends(get_session)) -> dict:
    return vendor_out(await _public(db, slug))


@router.get("/vendors/{slug}/availability")
async def availability(slug: str, start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"), db: AsyncSession = Depends(get_session)) -> dict:
    v = await _public(db, slug)
    s, e = _range(start, end)
    return {"from": s, "to": e, "unavailable": await _blocked(db, v.id, s, e)}
