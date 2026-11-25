"""Carpooling between guests of one event, from their own invitation links. A guest is shown by first name only; her number stays hidden until the
driver accepts, and then each side gets a ready WhatsApp message (built here) to the other. Nothing is shown to people outside the guest list."""

from fastapi import APIRouter, Depends
from regisse_kit.phone import wa_link
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.db import get_session
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.models import Event, Guest, Ride, RideContact
from app.routers.public import _guest_by_token
from app.schemas import RideContactIn, RideIn
from app.services import audit

router = APIRouter(prefix="/v1/public/invitations/{token}/rides", tags=["carpool"])
MAX_OPEN_RIDES = 3
MAX_PENDING_CONTACTS = 5


def first(g: Guest) -> str:
    return (g.display_name or "").strip().split(" ")[0][:30] or "Invité"


async def _ctx(db: AsyncSession, token: str, *, lock: bool = False) -> tuple[Guest, Event]:
    g = await _guest_by_token(db, token, lock=lock)
    e = await db.get(Event, g.event_id)
    if e.status != "published":
        raise Conflict("carpool_closed", "Le covoiturage n'est pas ouvert.")
    return g, e


def _wa(to: Guest, me: Guest, ride: Ride, event: Event) -> str | None:
    if not to.phone_enc:
        return None
    text = f"Bonjour {first(to)}, c'est {first(me)}, invité(e) à « {event.title} ». Pour le covoiturage ({ride.area}) : "
    return wa_link(security.decrypt(to.phone_enc), text)


async def seats_left(db: AsyncSession, ride: Ride) -> int:
    taken = int(await db.scalar(select(func.coalesce(func.sum(RideContact.seats), 0)).where(RideContact.ride_id == ride.id, RideContact.status == "accepted")) or 0)
    return ride.seats - taken if ride.kind == "offer" else ride.seats


async def _ride_out(db: AsyncSession, r: Ride, owner: Guest, me: Guest, e: Event) -> dict:
    mine = r.guest_id == me.id
    out = {"id": r.id, "kind": r.kind, "area": r.area, "seats": r.seats, "seats_left": await seats_left(db, r), "leaves": r.leaves, "note": r.note, "by": first(owner), "mine": mine, "status": r.status}
    contacts = (await db.scalars(select(RideContact).where(RideContact.ride_id == r.id).order_by(RideContact.id))).all()
    if mine:
        out["contacts"] = []
        for c in contacts:
            who = await db.get(Guest, c.guest_id)
            out["contacts"].append({"id": c.id, "who": first(who), "seats": c.seats, "status": c.status, "whatsapp_link": _wa(who, me, r, e) if c.status == "accepted" else None})
    else:
        mc = next((c for c in contacts if c.guest_id == me.id), None)
        out["my_contact"] = None if mc is None else {"id": mc.id, "status": mc.status, "seats": mc.seats, "whatsapp_link": _wa(owner, me, r, e) if mc.status == "accepted" else None}
    return out


@router.get("")
async def list_rides(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    g, e = await _ctx(db, token)
    rows = (await db.scalars(select(Ride).where(Ride.event_id == e.id, Ride.status == "open").order_by(Ride.id.desc()).limit(200))).all()
    mine_closed = (await db.scalars(select(Ride).where(Ride.event_id == e.id, Ride.guest_id == g.id, Ride.status == "closed"))).all()
    out = []
    for r in rows:
        out.append(await _ride_out(db, r, await db.get(Guest, r.guest_id), g, e))
    return {"can_use": g.phone_enc is not None, "rides": [x for x in out if not x["mine"]], "mine": [x for x in out if x["mine"]], "closed": len(mine_closed)}


@router.post("", status_code=201)
async def create(token: str, body: RideIn, db: AsyncSession = Depends(get_session)) -> dict:
    g, e = await _ctx(db, token, lock=True)
    if g.phone_enc is None:
        raise Forbidden("phone_needed", "Pour covoiturer, l'organisateur doit avoir votre numéro WhatsApp : demandez-lui de l'ajouter à votre invitation.")
    open_n = await db.scalar(select(func.count()).select_from(Ride).where(Ride.guest_id == g.id, Ride.status == "open"))
    if open_n >= MAX_OPEN_RIDES:
        raise Conflict("too_many_rides", f"Vous pouvez avoir {MAX_OPEN_RIDES} annonces ouvertes au plus.")
    r = Ride(event_id=e.id, guest_id=g.id, kind=body.kind, area=body.area, seats=body.seats, leaves=body.leaves, note=body.note)
    db.add(r)
    audit.record(db, actor="guest", action="ride.created", event_id=e.id, entity="ride", kind=body.kind)
    await db.commit()
    return await _ride_out(db, r, g, g, e)


@router.delete("/{ride_id}", status_code=204)
async def close(token: str, ride_id: int, db: AsyncSession = Depends(get_session)):
    from fastapi import Response

    g, e = await _ctx(db, token, lock=True)
    r = await db.scalar(select(Ride).where(Ride.id == ride_id, Ride.event_id == e.id, Ride.guest_id == g.id))
    if r is None:
        raise NotFound()
    r.status = "closed"
    await db.commit()
    return Response(status_code=204)


@router.post("/{ride_id}/contact", status_code=201)
async def contact(token: str, ride_id: int, body: RideContactIn, db: AsyncSession = Depends(get_session)) -> dict:
    """'Je veux covoiturer' (or 'I can take you'): the other person is told, and decides. Her number is not shown to you yet."""
    g, e = await _ctx(db, token, lock=True)
    r = await db.scalar(select(Ride).where(Ride.id == ride_id, Ride.event_id == e.id, Ride.status == "open"))
    if r is None:
        raise NotFound()
    if r.guest_id == g.id:
        raise BadRequest("own_ride", "C'est votre propre annonce.")
    if g.phone_enc is None:
        raise Forbidden("phone_needed", "Pour covoiturer, l'organisateur doit avoir votre numéro WhatsApp : demandez-lui de l'ajouter à votre invitation.")
    if r.kind == "offer" and body.seats > await seats_left(db, r):
        raise Conflict("not_enough_seats", "Il ne reste pas assez de places.")
    if await db.scalar(select(RideContact.id).where(RideContact.ride_id == r.id, RideContact.guest_id == g.id)):
        raise Conflict("already_asked", "Vous avez déjà fait cette demande.")
    pending = await db.scalar(select(func.count()).select_from(RideContact).where(RideContact.guest_id == g.id, RideContact.status == "pending"))
    if pending >= MAX_PENDING_CONTACTS:
        raise Conflict("too_many_requests", f"Vous avez déjà {MAX_PENDING_CONTACTS} demandes en attente.")
    c = RideContact(ride_id=r.id, guest_id=g.id, seats=body.seats if r.kind == "offer" else 1)
    db.add(c)
    audit.record(db, actor="guest", action="ride.contact", event_id=e.id, entity="ride", entity_id=r.id)
    await db.commit()
    return {"id": c.id, "status": c.status}


async def _answer(db: AsyncSession, token: str, contact_id: int, status: str) -> dict:
    g, e = await _ctx(db, token, lock=True)
    c = await db.scalar(select(RideContact).where(RideContact.id == contact_id).with_for_update())
    r = await db.get(Ride, c.ride_id) if c else None
    if c is None or r is None or r.event_id != e.id or r.guest_id != g.id:
        raise NotFound()  # only the owner of the ride answers
    if c.status != "pending":
        raise Conflict("already_answered", "Vous avez déjà répondu.")
    if status == "accepted" and r.kind == "offer" and c.seats > await seats_left(db, r):
        raise Conflict("not_enough_seats", "Il ne reste pas assez de places.")
    c.status = status
    audit.record(db, actor="guest", action=f"ride.{status}", event_id=e.id, entity="ride", entity_id=r.id)
    await db.commit()
    return await _ride_out(db, r, g, g, e)


@router.post("/contacts/{contact_id}/accept")
async def accept(token: str, contact_id: int, db: AsyncSession = Depends(get_session)) -> dict:
    return await _answer(db, token, contact_id, "accepted")


@router.post("/contacts/{contact_id}/decline")
async def decline(token: str, contact_id: int, db: AsyncSession = Depends(get_session)) -> dict:
    return await _answer(db, token, contact_id, "declined")
