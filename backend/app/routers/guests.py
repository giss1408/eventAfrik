"""Organizer side: guest list, invitation links, RSVP statistics."""

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from regisse_kit.phone import mask_phone, wa_link
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.deps import Me, current_me
from app.errors import NotFound
from app.kinds import TONE
from app.models import Event, Guest, Ride, RideContact
from app.schemas import GuestPatch, GuestsBulkIn
from app.services import access, audit, ledger

router = APIRouter(prefix="/v1", tags=["guests"])


def invite_url(e: Event, g: Guest) -> str:
    return get_settings().public_base_url.rstrip("/") + "/i/" + security.decrypt(g.token_enc)


def invite_text(e: Event, g: Guest) -> str:
    """Wording lives on the server, in French, and never mixes the joyful and the hommage tone."""
    link = invite_url(e, g)
    if TONE[e.kind] == "hommage":
        return f"Bonjour {g.display_name}, la famille vous informe du décès de {e.host_names}. Programme des cérémonies et hommage : {link}"
    return f"Bonjour {g.display_name}, vous êtes invité(e) à « {e.title} ». Découvrez l'invitation et confirmez votre présence : {link}"


def guest_out(g: Guest, e: Event | None = None) -> dict:
    out = {
        "id": g.id, "display_name": g.display_name, "group_label": g.group_label, "party_size": g.party_size,
        "phone": mask_phone(security.decrypt(g.phone_enc)) if g.phone_enc else None,
        "rsvp": g.rsvp, "rsvp_party": g.rsvp_party, "rsvp_session_ids": g.rsvp_session_ids, "rsvp_note": g.rsvp_note, "rsvp_at": g.rsvp_at,
        "invited_at": g.invited_at, "first_opened_at": g.first_opened_at, "last_opened_at": g.last_opened_at, "open_count": g.open_count,
        "clicks": g.clicks or {},
    }
    return out


@router.post("/events/{event_id}/guests", status_code=201)
async def add_guests(event_id: int, body: GuestsBulkIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.GUESTS)
    existing = {h for (h,) in (await db.execute(select(Guest.phone_hash).where(Guest.event_id == event_id, Guest.phone_hash.is_not(None)))).all()}
    total = await db.scalar(select(func.count()).select_from(Guest).where(Guest.event_id == event_id))
    if total + len(body.guests) > 2000:
        from app.errors import BadRequest

        raise BadRequest("guest_limit", "Une liste est limitée à 2000 invités.")
    created, skipped = [], []
    for gi in body.guests:
        h = security.phone_hash(gi.phone) if gi.phone else None
        if h and h in existing:
            skipped.append({"display_name": gi.display_name, "reason": "phone_already_on_list"})
            continue
        token = security.new_token()
        g = Guest(event_id=event_id, display_name=gi.display_name, group_label=gi.group_label, party_size=gi.party_size, phone_hash=h,
                  phone_enc=security.encrypt(gi.phone) if gi.phone else None, token_hash=security.token_lookup(token), token_enc=security.encrypt(token))
        if h:
            existing.add(h)
        db.add(g)
        created.append(g)
    await db.flush()
    audit.record(db, actor=str(m.id), action="guests.added", event_id=event_id, entity="guest", count=len(created))
    await db.commit()
    return {"created": [guest_out(g) for g in created], "skipped": skipped}


@router.get("/events/{event_id}/guests")
async def list_guests(
    event_id: int, rsvp: str | None = Query(default=None, pattern="^(pending|yes|no|maybe)$"), group: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=200, ge=1, le=500), offset: int = Query(default=0, ge=0),
    links: bool = Query(default=False, description="add each guest's personal link and ready WhatsApp message (for the organizer's list)"),
    m: Me = Depends(current_me), db: AsyncSession = Depends(get_session),
) -> dict:
    a = await access.load(db, m, event_id)
    q = select(Guest).where(Guest.event_id == event_id)
    if rsvp:
        q = q.where(Guest.rsvp == rsvp)
    if group:
        q = q.where(Guest.group_label == group)
    total = await db.scalar(select(func.count()).select_from(q.subquery()))
    rows = (await db.scalars(q.order_by(Guest.display_name, Guest.id).limit(limit).offset(offset))).all()
    await db.commit()
    items = [guest_out(g) for g in rows]
    if links:
        for item, g in zip(items, rows):
            text = invite_text(a.event, g)
            item.update(link=invite_url(a.event, g), message=text, whatsapp_link=wa_link(security.decrypt(g.phone_enc), text) if g.phone_enc else None)
    return {"total": total, "items": items}


async def _guest(db: AsyncSession, event_id: int, guest_id: int) -> Guest:
    g = await db.scalar(select(Guest).where(Guest.id == guest_id, Guest.event_id == event_id))
    if g is None:
        raise NotFound()
    return g


@router.patch("/events/{event_id}/guests/{guest_id}")
async def patch_guest(event_id: int, guest_id: int, body: GuestPatch, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    g = await _guest(db, event_id, guest_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(g, k, v)
    await db.commit()
    return guest_out(g)


@router.delete("/events/{event_id}/guests/{guest_id}", status_code=204)
async def delete_guest(event_id: int, guest_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    await access.load(db, m, event_id, access.GUESTS)
    await db.delete(await _guest(db, event_id, guest_id))
    audit.record(db, actor=str(m.id), action="guest.deleted", event_id=event_id, entity="guest", entity_id=guest_id)
    await db.commit()
    return Response(status_code=204)


@router.get("/events/{event_id}/guests/{guest_id}/invite")
async def get_invite(event_id: int, guest_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The personal link and the ready-to-send WhatsApp message (built here; the organizer only taps Send)."""
    a = await access.load(db, m, event_id, access.GUESTS)
    g = await _guest(db, event_id, guest_id)
    text = invite_text(a.event, g)
    await db.commit()
    return {"link": invite_url(a.event, g), "message": text, "whatsapp_link": wa_link(security.decrypt(g.phone_enc), text) if g.phone_enc else None}


@router.post("/events/{event_id}/guests/{guest_id}/invited")
async def mark_invited(event_id: int, guest_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    g = await _guest(db, event_id, guest_id)
    g.invited_at = datetime.now().astimezone()
    await db.commit()
    return guest_out(g)


@router.post("/events/{event_id}/guests/{guest_id}/rotate-link")
async def rotate_link(event_id: int, guest_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """A link that leaked is replaced: the old one stops working at once."""
    a = await access.load(db, m, event_id, access.GUESTS)
    g = await _guest(db, event_id, guest_id)
    token = security.new_token()
    g.token_hash, g.token_enc = security.token_lookup(token), security.encrypt(token)
    audit.record(db, actor=str(m.id), action="guest.link_rotated", event_id=event_id, entity="guest", entity_id=guest_id)
    await db.commit()
    return {"link": invite_url(a.event, g)}


def _cell(v) -> str:
    """Excel runs a cell starting with = + - @ as a formula: neutralise it."""
    t = "" if v is None else str(v)
    return "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r") else t


@router.get("/events/{event_id}/guests.csv")
async def guests_csv(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """For the caterer, the venue and the door: who comes, how many, in which group. Opens in Excel (semicolon, UTF-8 with BOM)."""
    a = await access.load(db, m, event_id, access.GUESTS)
    rows = (await db.scalars(select(Guest).where(Guest.event_id == event_id).order_by(Guest.group_label, Guest.display_name))).all()
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Nom", "Groupe", "Places offertes", "Réponse", "Personnes confirmées", "Note", "Invitation envoyée", "Ouverte"])
    label = {"pending": "En attente", "yes": "Oui", "no": "Non", "maybe": "Peut-être"}
    for g in rows:
        w.writerow([_cell(g.display_name), _cell(g.group_label), g.party_size, label[g.rsvp], g.rsvp_party if g.rsvp_party is not None else "", _cell(g.rsvp_note), "Oui" if g.invited_at else "Non", "Oui" if g.first_opened_at else "Non"])
    audit.record(db, actor=str(m.id), action="guests.exported", event_id=event_id, entity="event", entity_id=event_id)
    await db.commit()
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="invites-{a.event.slug}.csv"'})


@router.get("/events/{event_id}/stats")
async def stats(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id)
    rows = (await db.execute(select(Guest.rsvp, func.count(), func.coalesce(func.sum(Guest.rsvp_party), 0), func.coalesce(func.sum(Guest.party_size), 0)).where(Guest.event_id == event_id).group_by(Guest.rsvp))).all()
    by = {r: {"guests": n, "confirmed_people": int(p), "seats_offered": int(s)} for r, n, p, s in rows}
    invited, opened = (await db.execute(select(func.count(Guest.invited_at), func.count(Guest.first_opened_at)).where(Guest.event_id == event_id))).one()
    clicks: dict[str, int] = {}
    for (c,) in (await db.execute(select(Guest.clicks).where(Guest.event_id == event_id))).all():
        for k, v in (c or {}).items():
            clicks[k] = clicks.get(k, 0) + int(v)
    out = {
        "clicks": {k: clicks.get(k, 0) for k in ("rsvp", "gift", "map", "calendar")},
        "rsvp": {k: by.get(k, {"guests": 0, "confirmed_people": 0, "seats_offered": 0}) for k in ("pending", "yes", "maybe", "no")},
        "guests": sum(v["guests"] for v in by.values()), "invited": invited, "opened": opened,
        "expected_people": by.get("yes", {}).get("confirmed_people", 0),
    }
    offers = await db.scalar(select(func.count()).select_from(Ride).where(Ride.event_id == event_id, Ride.status == "open", Ride.kind == "offer"))
    requests = await db.scalar(select(func.count()).select_from(Ride).where(Ride.event_id == event_id, Ride.status == "open", Ride.kind == "request"))
    matched = await db.scalar(select(func.count()).select_from(RideContact).join(Ride, Ride.id == RideContact.ride_id).where(Ride.event_id == event_id, RideContact.status == "accepted"))
    out["carpool"] = {"offers": offers, "requests": requests, "matched": matched}
    if a.member.role in access.MONEY_VIEW and a.event.cagnotte_enabled:
        b = await ledger.balance(db, event_id)
        out["cagnotte"] = {"contributions": b["contributions"], "gross_xof": b["gross_xof"], "available_xof": b["available_xof"]}
    await db.commit()
    return out
