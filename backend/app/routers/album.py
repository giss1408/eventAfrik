"""The photo album. Guests add photos from their own invitation; the organizers approve (or not) and can remove anything. The server never decodes a
picture: it checks the real type from the first bytes, the sizes, and the counts. Metadata (location, camera) is stripped by the guest's browser when
it shrinks the picture, and nothing here reads faces."""

import urllib.parse

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, NotFound
from app.models import AlbumPhoto, Event, Guest
from app.routers.events import sniff_image
from app.routers.public import _guest_by_token, _published
from app.schemas import AlbumStatusIn, clean
from app.services import access, audit

router = APIRouter(tags=["album"])
MAX_PHOTOS = 150
MAX_PER_GUEST = 20
MAX_FULL = 220_000
MAX_THUMB = 40_000
HEADERS = {"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"}


def first_name(name: str) -> str:
    return (name or "").strip().split(" ")[0][:30] or "Invité"


def split_upload(data: bytes) -> tuple[bytes, bytes]:
    """The body is: 4 bytes (the length of the thumbnail, big-endian), the thumbnail, then the picture."""
    if len(data) < 8:
        raise BadRequest("bad_upload", "Photo non reçue.")
    n = int.from_bytes(data[:4], "big")
    thumb, full = data[4:4 + n], data[4 + n:]
    if n == 0 or not full:
        raise BadRequest("bad_upload", "Photo non reçue.")
    return thumb, full


async def _store(db: AsyncSession, e: Event, *, guest: Guest | None, name: str, data: bytes, caption: str | None, status: str) -> AlbumPhoto:
    thumb, full = split_upload(data)
    if len(full) > MAX_FULL or len(thumb) > MAX_THUMB:
        raise BadRequest("image_too_large", "La photo est trop lourde : elle doit rester légère pour tout le monde.")
    tt, ft = sniff_image(thumb), sniff_image(full)
    if tt is None or ft is None:
        raise BadRequest("image_format", "Format non accepté : utilisez une photo WebP, JPEG ou PNG.")
    n = await db.scalar(select(func.count()).select_from(AlbumPhoto).where(AlbumPhoto.event_id == e.id))
    if n >= MAX_PHOTOS:
        raise Conflict("album_full", "L'album est plein.")
    if guest is not None:
        mine = await db.scalar(select(func.count()).select_from(AlbumPhoto).where(AlbumPhoto.event_id == e.id, AlbumPhoto.guest_id == guest.id))
        if mine >= MAX_PER_GUEST:
            raise Conflict("too_many_photos", f"Vous pouvez ajouter {MAX_PER_GUEST} photos au plus.")
    p = AlbumPhoto(event_id=e.id, guest_id=guest.id if guest else None, uploader_name=name, caption=clean(caption)[:120] if caption else None, thumb=thumb, full=full, thumb_type=tt, full_type=ft, status=status)
    db.add(p)
    await db.flush()
    return p


def photo_out(p: AlbumPhoto, *, private: bool = False) -> dict:
    out = {"id": p.id, "caption": p.caption, "by": first_name(p.uploader_name), "created_at": p.created_at}
    if private:
        out.update(status=p.status, by_full=p.uploader_name, kb=round((len(p.thumb) + len(p.full)) / 1024), own=p.guest_id is None)
    return out


# ---- a guest ----------------------------------------------------------------------------------------------------------------------------

@router.post("/v1/public/invitations/{token}/album", status_code=201)
async def upload(token: str, request: Request, caption: str | None = Query(default=None, max_length=300), db: AsyncSession = Depends(get_session)) -> dict:
    g = await _guest_by_token(db, token, lock=True)
    e = await db.get(Event, g.event_id)
    if e.status != "published" or e.album_mode == "off":
        raise Conflict("album_closed", "L'album n'est pas ouvert.")
    body = await request.body()
    if len(body) > MAX_FULL + MAX_THUMB + 8:
        raise BadRequest("image_too_large", "La photo est trop lourde : elle doit rester légère pour tout le monde.")
    p = await _store(db, e, guest=g, name=g.display_name, data=body, caption=urllib.parse.unquote(caption) if caption else None, status="approved" if e.album_mode == "open" else "pending")
    audit.record(db, actor="guest", action="album.uploaded", event_id=e.id, entity="photo", entity_id=p.id)
    await db.commit()
    return {"id": p.id, "status": p.status}


@router.get("/v1/public/invitations/{token}/album")
async def my_photos(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    """Her own uploads and what is waiting for approval, so she is not left wondering where a photo went."""
    g = await _guest_by_token(db, token)
    rows = (await db.scalars(select(AlbumPhoto).where(AlbumPhoto.guest_id == g.id).order_by(AlbumPhoto.id.desc()))).all()
    return {"items": [{"id": p.id, "status": p.status} for p in rows]}


# ---- everyone who opens the page -----------------------------------------------------------------------------------------------------------

@router.get("/v1/public/events/{slug}/album")
async def gallery(slug: str, limit: int = Query(default=60, ge=1, le=150), db: AsyncSession = Depends(get_session)) -> dict:
    e = await _published(db, slug)
    if e.album_mode == "off":
        return {"open": False, "mode": "off", "items": []}
    rows = (await db.scalars(select(AlbumPhoto).where(AlbumPhoto.event_id == e.id, AlbumPhoto.status == "approved").order_by(AlbumPhoto.id.desc()).limit(limit))).all()
    return {"open": e.status == "published", "mode": e.album_mode, "items": [photo_out(p) for p in rows]}


@router.get("/v1/public/events/{slug}/album/{photo_id}/{kind}")
async def public_image(slug: str, photo_id: int, kind: str, db: AsyncSession = Depends(get_session)) -> Response:
    if kind not in ("thumb", "full"):
        raise NotFound()
    e = await _published(db, slug)
    p = await db.scalar(select(AlbumPhoto).where(AlbumPhoto.id == photo_id, AlbumPhoto.event_id == e.id, AlbumPhoto.status == "approved"))
    if p is None or e.album_mode == "off":
        raise NotFound()
    return Response(p.thumb if kind == "thumb" else p.full, media_type=p.thumb_type if kind == "thumb" else p.full_type, headers=HEADERS)


# ---- the organizers --------------------------------------------------------------------------------------------------------------------------

@router.get("/v1/events/{event_id}/album")
async def organizer_list(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.GUESTS)
    rows = (await db.scalars(select(AlbumPhoto).where(AlbumPhoto.event_id == event_id).order_by(AlbumPhoto.id.desc()))).all()
    await db.commit()
    return {"mode": a.event.album_mode, "items": [photo_out(p, private=True) for p in rows], "limits": {"photos": MAX_PHOTOS, "per_guest": MAX_PER_GUEST}}


@router.post("/v1/events/{event_id}/album", status_code=201)
async def organizer_upload(event_id: int, request: Request, caption: str | None = Query(default=None, max_length=300), m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.GUESTS)
    p = await _store(db, a.event, guest=None, name=m.person.display_name, data=await request.body(), caption=urllib.parse.unquote(caption) if caption else None, status="approved")
    audit.record(db, actor=str(m.id), action="album.uploaded", event_id=event_id, entity="photo", entity_id=p.id)
    await db.commit()
    return {"id": p.id, "status": p.status}


async def _photo(db: AsyncSession, event_id: int, pid: int) -> AlbumPhoto:
    p = await db.scalar(select(AlbumPhoto).where(AlbumPhoto.id == pid, AlbumPhoto.event_id == event_id))
    if p is None:
        raise NotFound()
    return p


@router.get("/v1/events/{event_id}/album/{photo_id}/{kind}")
async def organizer_image(event_id: int, photo_id: int, kind: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """Any status: the organizers must see a photo before approving it."""
    await access.load(db, m, event_id, access.GUESTS)
    if kind not in ("thumb", "full"):
        raise NotFound()
    p = await _photo(db, event_id, photo_id)
    return Response(p.thumb if kind == "thumb" else p.full, media_type=p.thumb_type if kind == "thumb" else p.full_type, headers={**HEADERS, "Cache-Control": "private, max-age=600"})


@router.put("/v1/events/{event_id}/album/{photo_id}")
async def moderate(event_id: int, photo_id: int, body: AlbumStatusIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.EDIT)
    p = await _photo(db, event_id, photo_id)
    p.status = body.status
    audit.record(db, actor=str(m.id), action="album.moderated", event_id=event_id, entity="photo", entity_id=p.id, status=p.status)
    await db.commit()
    return photo_out(p, private=True)


@router.delete("/v1/events/{event_id}/album/{photo_id}", status_code=204)
async def remove(event_id: int, photo_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    await access.load(db, m, event_id, access.EDIT)
    p = await _photo(db, event_id, photo_id)
    await db.delete(p)
    audit.record(db, actor=str(m.id), action="album.removed", event_id=event_id, entity="photo", entity_id=photo_id)
    await db.commit()
    return Response(status_code=204)
