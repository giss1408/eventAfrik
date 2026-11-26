"""Organizer side: events, ceremonies (sessions), committee."""

import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, Request, Response
from regisse_kit.phone import mask_phone, wa_link
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.kinds import DEFAULT_TEMPLATE, TONE, music_ok, template_ok
from app.models import Event, EventMember, EventSession, Wallet
from app.schemas import EventIn, EventPatch, MemberIn, SessionIn
from app.services import access, audit, fees
from app.services.ussd_code import ensure_code

router = APIRouter(prefix="/v1", tags=["events"])


def event_url(e: Event) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/e/{e.slug}"


def session_out(s: EventSession) -> dict:
    return {"id": s.id, "label": s.label, "starts_at": s.starts_at, "ends_at": s.ends_at, "venue_name": s.venue_name, "address": s.address, "lat": s.lat, "lng": s.lng}


def event_out(e: Event, role: str | None = None, sessions: list[EventSession] | None = None) -> dict:
    out = {
        "id": e.id, "slug": e.slug, "kind": e.kind, "tone": TONE[e.kind], "title": e.title, "host_names": e.host_names, "description": e.description,
        "starts_on": e.starts_on, "death_date": e.death_date, "city": e.city, "country": e.country, "status": e.status,
        "cagnotte_enabled": e.cagnotte_enabled, "cagnotte_goal_xof": e.cagnotte_goal_xof, "show_total_public": e.show_total_public,
        "public_url": event_url(e), "my_role": role, "card_template": e.card_template, "verified": e.verified_at is not None, "photo_ver": e.photo_ver if e.photo else 0, "music": e.music, "album_mode": e.album_mode, "ussd_code": e.ussd_code,
    }
    if sessions is not None:
        out["sessions"] = [session_out(s) for s in sessions]
    return out


async def _sessions(db: AsyncSession, event_id: int) -> list[EventSession]:
    return list((await db.scalars(select(EventSession).where(EventSession.event_id == event_id).order_by(EventSession.starts_at, EventSession.id))).all())


def _not_suspended(e: Event) -> None:
    if e.status == "suspended":
        raise Forbidden("event_suspended", "Cet événement est suspendu par l'équipe eventAfrik.")


@router.post("/events", status_code=201)
async def create_event(body: EventIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    data = body.model_dump()
    data["card_template"] = data.get("card_template") or DEFAULT_TEMPLATE[TONE[body.kind]]
    e = Event(owner_id=m.id, slug=secrets.token_urlsafe(8).replace("_", "x").replace("-", "y"), **data)
    db.add(e)
    await db.flush()
    db.add(EventMember(event_id=e.id, person_id=m.id, phone_hash=m.person.phone_hash, phone_enc=security.encrypt(m.principal.phone_key[4:]), display_name=m.person.display_name, role="owner", status="active"))
    audit.record(db, actor=str(m.id), action="event.created", event_id=e.id, entity="event", entity_id=e.id, kind=e.kind)
    await db.commit()
    return event_out(e, "owner", [])


@router.get("/events")
async def my_events(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    seats = (await db.scalars(select(EventMember).where(EventMember.status != "removed", or_(EventMember.person_id == m.id, (EventMember.person_id.is_(None)) & (EventMember.phone_hash == m.person.phone_hash))))).all()
    for s in seats:  # an invitation by phone number becomes a seat on first sight
        if s.person_id is None:
            s.person_id, s.status = m.id, "active"
    await db.commit()
    roles = {s.event_id: s.role for s in seats}
    if not roles:
        return []
    events = (await db.scalars(select(Event).where(Event.id.in_(roles)).order_by(Event.starts_on.nulls_last(), Event.id.desc()))).all()
    return [event_out(e, roles[e.id]) for e in events]


@router.get("/events/{event_id}")
async def get_event(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id)
    await db.commit()
    return event_out(a.event, a.member.role, await _sessions(db, event_id))


@router.patch("/events/{event_id}")
async def patch_event(event_id: int, body: EventPatch, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    changes = body.model_dump(exclude_unset=True)
    if a.event.kind == "funeral" and changes.get("cagnotte_goal_xof"):
        raise BadRequest("no_goal_for_funeral")
    if changes.get("death_date") and a.event.kind != "funeral":
        raise BadRequest("death_date_only_for_funeral")
    if changes.get("card_template") is not None and not template_ok(a.event.kind, changes["card_template"]):
        raise BadRequest("template_not_for_this_event", "Ce modèle n'est pas disponible pour ce type d'événement.")
    if changes.get("card_template") is None:
        changes.pop("card_template", None)
    if changes.get("album_mode") is None:
        changes.pop("album_mode", None)
    if changes.pop("clear_music", False):
        changes["music"] = None
    elif changes.get("music") is None:
        changes.pop("music", None)
    elif not music_ok(a.event.kind, changes["music"]):
        raise BadRequest("music_not_for_this_event", "Cette musique n'est pas disponible pour ce type d'événement.")
    for k, v in changes.items():
        setattr(a.event, k, v)
    if a.event.verified_at and {"title", "host_names", "death_date"} & set(changes):  # what the team checked has changed: it must be checked again
        a.event.verified_at = None
        audit.record(db, actor="system", action="event.verification_reset", event_id=event_id, entity="event", entity_id=event_id)
    audit.record(db, actor=str(m.id), action="event.updated", event_id=event_id, entity="event", entity_id=event_id, fields=sorted(changes))
    await db.commit()
    return event_out(a.event, a.member.role, await _sessions(db, event_id))


@router.post("/events/{event_id}/publish")
async def publish(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    sessions = await _sessions(db, event_id)
    if not sessions and not a.event.starts_on:
        raise BadRequest("needs_date_or_session", "Ajoutez une date ou au moins une cérémonie avant de publier.")
    if a.event.status != "published":
        await fees.require_event(db, a.event)
    a.event.status = "published"
    if a.event.cagnotte_enabled:
        await ensure_code(db, a.event)  # the USSD code of the cagnotte exists from the day the page is public
    audit.record(db, actor=str(m.id), action="event.published", event_id=event_id, entity="event", entity_id=event_id)
    await db.commit()
    return event_out(a.event, a.member.role, sessions)


@router.post("/events/{event_id}/close")
async def close(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """No more RSVPs or contributions. The page stays readable (a hommage page stays online indefinitely)."""
    a = await access.load(db, m, event_id, ("owner",))
    _not_suspended(a.event)
    a.event.status = "closed"
    audit.record(db, actor=str(m.id), action="event.closed", event_id=event_id, entity="event", entity_id=event_id)
    await db.commit()
    return event_out(a.event, a.member.role)


# ---- ceremonies -----------------------------------------------------------------------------------------------------------------------

@router.post("/events/{event_id}/sessions", status_code=201)
async def add_session(event_id: int, body: SessionIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    if len(await _sessions(db, event_id)) >= 12:
        raise BadRequest("too_many_sessions")
    s = EventSession(event_id=event_id, **body.model_dump())
    db.add(s)
    audit.record(db, actor=str(m.id), action="session.added", event_id=event_id, entity="session")
    await db.commit()
    return session_out(s)


@router.put("/events/{event_id}/sessions/{session_id}")
async def put_session(event_id: int, session_id: int, body: SessionIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    s = await db.scalar(select(EventSession).where(EventSession.id == session_id, EventSession.event_id == event_id))
    if s is None:
        raise NotFound()
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    audit.record(db, actor=str(m.id), action="session.updated", event_id=event_id, entity="session", entity_id=s.id)
    await db.commit()
    return session_out(s)


@router.delete("/events/{event_id}/sessions/{session_id}", status_code=204)
async def delete_session(event_id: int, session_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    s = await db.scalar(select(EventSession).where(EventSession.id == session_id, EventSession.event_id == event_id))
    if s is None:
        raise NotFound()
    await db.delete(s)
    audit.record(db, actor=str(m.id), action="session.deleted", event_id=event_id, entity="session", entity_id=session_id)
    await db.commit()
    return Response(status_code=204)


# ---- committee ------------------------------------------------------------------------------------------------------------------------

def member_out(x: EventMember) -> dict:
    return {"id": x.id, "display_name": x.display_name, "role": x.role, "status": x.status, "phone": mask_phone(security.decrypt(x.phone_enc))}


@router.get("/events/{event_id}/members")
async def members(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    await access.load(db, m, event_id)
    rows = (await db.scalars(select(EventMember).where(EventMember.event_id == event_id, EventMember.status != "removed").order_by(EventMember.id))).all()
    await db.commit()
    return [member_out(x) for x in rows]


@router.post("/events/{event_id}/members", status_code=201)
async def add_member(event_id: int, body: MemberIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The owner seats someone on the committee by phone number. She joins when she signs in with that number; the owner sends her the link."""
    a = await access.load(db, m, event_id, ("owner",))
    _not_suspended(a.event)
    x = EventMember(event_id=event_id, phone_hash=security.phone_hash(body.phone), phone_enc=security.encrypt(body.phone), display_name=body.display_name, role=body.role, status="invited")
    db.add(x)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("member_or_role_taken", "Ce numéro est déjà au comité, ou ce rôle est déjà attribué.") from None
    audit.record(db, actor=str(m.id), action="member.added", event_id=event_id, entity="member", entity_id=x.id, role=x.role)
    await db.commit()
    text = f"Bonjour {x.display_name}, vous êtes invité(e) au comité d'organisation de « {a.event.title} » sur eventAfrik. Connectez-vous avec ce numéro : {event_url(a.event)}"
    return {**member_out(x), "whatsapp_link": wa_link(body.phone, text)}


@router.delete("/events/{event_id}/members/{member_id}", status_code=204)
async def remove_member(event_id: int, member_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    a = await access.load(db, m, event_id, ("owner",))
    _not_suspended(a.event)
    x = await db.scalar(select(EventMember).where(EventMember.id == member_id, EventMember.event_id == event_id, EventMember.status != "removed"))
    if x is None:
        raise NotFound()
    if x.role == "owner":
        raise BadRequest("cannot_remove_owner")
    x.status = "removed"
    # her phone stops receiving the event's money with her seat; payments already sent to it can still be answered by a signer
    for w in (await db.scalars(select(Wallet).where(Wallet.member_id == x.id, Wallet.status != "retired").with_for_update())).all():
        w.status, a.event.verified_at = "retired", None
        audit.record(db, actor=str(m.id), action="wallet.retired", event_id=event_id, entity="wallet", entity_id=w.id)
    audit.record(db, actor=str(m.id), action="member.removed", event_id=event_id, entity="member", entity_id=x.id, role=x.role)
    await db.commit()
    return Response(status_code=204)


# ---- the photo ------------------------------------------------------------------------------------------------------------------------

MAX_PHOTO = 300_000  # bytes: the page must open on 3G, and a guest pays for her data


def sniff_image(b: bytes) -> str | None:
    """The type from the content, not from what the sender claims. WebP is what the browser makes; JPEG and PNG are accepted for old browsers."""
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return None


@router.put("/events/{event_id}/photo")
async def put_photo(event_id: int, request: Request, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    data = await request.body()
    if not data:
        raise BadRequest("empty_image", "Aucune image reçue.")
    if len(data) > MAX_PHOTO:
        raise BadRequest("image_too_large", "La photo est trop lourde (300 Ko au plus) : elle doit s'ouvrir vite sur un téléphone.")
    kind = sniff_image(data)
    if kind is None:
        raise BadRequest("image_format", "Format non accepté : utilisez une photo WebP, JPEG ou PNG.")
    a.event.photo, a.event.photo_type, a.event.photo_ver = data, kind, (a.event.photo_ver or 0) + 1
    audit.record(db, actor=str(m.id), action="event.photo_set", event_id=event_id, entity="event", entity_id=event_id, bytes=len(data))
    await db.commit()
    return {"photo_ver": a.event.photo_ver, "bytes": len(data), "type": kind}


@router.delete("/events/{event_id}/photo", status_code=204)
async def delete_photo(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    a = await access.load(db, m, event_id, access.EDIT)
    a.event.photo = a.event.photo_type = None
    a.event.photo_ver = (a.event.photo_ver or 0) + 1
    audit.record(db, actor=str(m.id), action="event.photo_removed", event_id=event_id, entity="event", entity_id=event_id)
    await db.commit()
    return Response(status_code=204)


@router.post("/events/{event_id}/ussd-code")
async def make_ussd_code(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """For an event published before USSD existed: gives it its code (and keeps it: the same answer every time)."""
    a = await access.load(db, m, event_id, access.EDIT)
    _not_suspended(a.event)
    code = await ensure_code(db, a.event)
    await db.commit()
    return {"ussd_code": code}
