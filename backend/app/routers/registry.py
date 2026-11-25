"""The wedding registry (liste de cadeaux). The organizer lists what the couple would like; a guest, from her own invitation, pledges to give one
or puts money towards one (that money is a contribution to the cagnotte, tagged with the gift). A funeral has no registry."""

from datetime import datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, NotFound
from app.models import Contribution, Event, Guest, RegistryItem
from app.routers.public import _guest_by_token
from app.schemas import ItemIn, ItemPatch
from app.services import access, audit
from app.kinds import TONE

router = APIRouter(tags=["registry"])
MAX_ITEMS = 60
MAX_RESERVED_PER_GUEST = 3


async def funded(db: AsyncSession, item_id: int) -> tuple[int, int]:
    n, total = (await db.execute(select(func.count(), func.coalesce(func.sum(Contribution.amount_xof), 0)).where(Contribution.item_id == item_id, Contribution.status == "succeeded"))).one()
    return int(n), int(total)


async def item_out(db: AsyncSession, it: RegistryItem, *, private: bool = False) -> dict:
    n, total = await funded(db, it.id)
    out = {"id": it.id, "name": it.name, "note": it.note, "target_xof": it.target_xof, "funded_xof": total, "gifts": n, "reserved": it.reserved_by_guest_id is not None, "complete": total >= it.target_xof}
    if private:
        g = await db.get(Guest, it.reserved_by_guest_id) if it.reserved_by_guest_id else None
        out["reserved_by"] = g.display_name if g else None
    return out


async def public_items(db: AsyncSession, event_id: int) -> list[dict]:
    rows = (await db.scalars(select(RegistryItem).where(RegistryItem.event_id == event_id).order_by(RegistryItem.position, RegistryItem.id))).all()
    return [await item_out(db, r) for r in rows]


def _no_funeral(e: Event) -> None:
    if TONE[e.kind] == "hommage":
        raise BadRequest("no_registry_for_hommage", "Il n'y a pas de liste de cadeaux pour un hommage.")


# ---- organizer -----------------------------------------------------------------------------------------------------------------------

@router.get("/v1/events/{event_id}/registry")
async def list_items(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    a = await access.load(db, m, event_id, access.READ)
    _no_funeral(a.event)
    rows = (await db.scalars(select(RegistryItem).where(RegistryItem.event_id == event_id).order_by(RegistryItem.position, RegistryItem.id))).all()
    out = [await item_out(db, r, private=True) for r in rows]
    await db.commit()
    return out


@router.post("/v1/events/{event_id}/registry", status_code=201)
async def add_item(event_id: int, body: ItemIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.EDIT)
    _no_funeral(a.event)
    n = await db.scalar(select(func.count()).select_from(RegistryItem).where(RegistryItem.event_id == event_id))
    if n >= MAX_ITEMS:
        raise BadRequest("too_many_items", f"Une liste compte {MAX_ITEMS} cadeaux au plus.")
    it = RegistryItem(event_id=event_id, name=body.name, note=body.note, target_xof=body.target_xof, position=n)
    db.add(it)
    audit.record(db, actor=str(m.id), action="registry.item_added", event_id=event_id, entity="item")
    await db.commit()
    return await item_out(db, it, private=True)


async def _item(db: AsyncSession, event_id: int, item_id: int) -> RegistryItem:
    it = await db.scalar(select(RegistryItem).where(RegistryItem.id == item_id, RegistryItem.event_id == event_id))
    if it is None:
        raise NotFound()
    return it


@router.patch("/v1/events/{event_id}/registry/{item_id}")
async def patch_item(event_id: int, item_id: int, body: ItemPatch, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.EDIT)
    it = await _item(db, event_id, item_id)
    ch = body.model_dump(exclude_unset=True)
    if ch.get("target_xof") is not None and ch["target_xof"] < (await funded(db, it.id))[1]:
        raise BadRequest("target_below_funded", "L'objectif ne peut pas être inférieur à ce qui a déjà été offert.")
    for k, v in ch.items():
        if v is not None or k == "note":
            setattr(it, k, v)
    await db.commit()
    return await item_out(db, it, private=True)


@router.delete("/v1/events/{event_id}/registry/{item_id}", status_code=204)
async def delete_item(event_id: int, item_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """A gift that already received money stays (it is a record); the others can go. Unfinished payments for it are detached, not lost."""
    await access.load(db, m, event_id, access.EDIT)
    it = await _item(db, event_id, item_id)
    if (await funded(db, it.id))[0] > 0:
        raise Conflict("item_has_gifts", "Ce cadeau a déjà reçu de l'argent : il ne peut pas être supprimé.")
    for c in (await db.scalars(select(Contribution).where(Contribution.item_id == it.id))).all():
        c.item_id = None
    await db.delete(it)
    audit.record(db, actor=str(m.id), action="registry.item_deleted", event_id=event_id, entity="item", entity_id=item_id)
    await db.commit()
    return Response(status_code=204)


@router.delete("/v1/events/{event_id}/registry/{item_id}/reservation", status_code=204)
async def clear_reservation(event_id: int, item_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """The organizer frees a gift that was pledged by mistake (or by someone who cannot come)."""
    await access.load(db, m, event_id, access.EDIT)
    it = await _item(db, event_id, item_id)
    it.reserved_by_guest_id = it.reserved_at = None
    await db.commit()
    return Response(status_code=204)


# ---- the guest, from her own invitation ---------------------------------------------------------------------------------------------------

async def _guest_event(db: AsyncSession, token: str, *, lock: bool = False) -> tuple[Guest, Event]:
    g = await _guest_by_token(db, token, lock=lock)
    e = await db.get(Event, g.event_id)
    if e.status != "published":
        raise Conflict("registry_closed", "La liste n'accepte plus de réservations.")
    _no_funeral(e)
    return g, e


@router.post("/v1/public/invitations/{token}/registry/{item_id}/reserve")
async def reserve(token: str, item_id: int, db: AsyncSession = Depends(get_session)) -> dict:
    """'Je l'offre': the gift is marked as taken, so two guests do not buy the same one. Only a guest with her own link can pledge (no anonymous griefing)."""
    g, e = await _guest_event(db, token, lock=True)
    it = await db.scalar(select(RegistryItem).where(RegistryItem.id == item_id, RegistryItem.event_id == e.id).with_for_update())
    if it is None:
        raise NotFound()
    if it.reserved_by_guest_id == g.id:
        return await item_out(db, it)
    if it.reserved_by_guest_id is not None:
        raise Conflict("already_reserved", "Quelqu'un a déjà choisi d'offrir ce cadeau.")
    if (await funded(db, it.id))[1] >= it.target_xof:
        raise Conflict("item_funded", "Ce cadeau est déjà entièrement financé.")
    mine = await db.scalar(select(func.count()).select_from(RegistryItem).where(RegistryItem.event_id == e.id, RegistryItem.reserved_by_guest_id == g.id))
    if mine >= MAX_RESERVED_PER_GUEST:
        raise BadRequest("too_many_reservations", f"Vous pouvez réserver {MAX_RESERVED_PER_GUEST} cadeaux au plus.")
    it.reserved_by_guest_id, it.reserved_at = g.id, datetime.now().astimezone()
    audit.record(db, actor="guest", action="registry.reserved", event_id=e.id, entity="item", entity_id=it.id)
    await db.commit()
    return await item_out(db, it)


@router.delete("/v1/public/invitations/{token}/registry/{item_id}/reserve", status_code=204)
async def release(token: str, item_id: int, db: AsyncSession = Depends(get_session)) -> Response:
    g, e = await _guest_event(db, token, lock=True)
    it = await db.scalar(select(RegistryItem).where(RegistryItem.id == item_id, RegistryItem.event_id == e.id).with_for_update())
    if it is None or it.reserved_by_guest_id != g.id:
        raise NotFound()
    it.reserved_by_guest_id = it.reserved_at = None
    await db.commit()
    return Response(status_code=204)


@router.get("/v1/public/invitations/{token}/registry")
async def my_registry(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    g = await _guest_by_token(db, token)
    e = await db.get(Event, g.event_id)
    if TONE[e.kind] == "hommage" or e.status not in ("published", "closed"):
        return {"items": [], "mine": []}
    items = await public_items(db, e.id)
    mine = [i["id"] for i in items if (await db.scalar(select(RegistryItem.reserved_by_guest_id).where(RegistryItem.id == i["id"]))) == g.id]
    return {"items": items, "mine": mine}
