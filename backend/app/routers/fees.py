"""Paying eventAfrik itself, the same way as everyone else: our number, the amount and a reference; the payer declares; the TEAM confirms
when the money is on our wallet (authenticator code, fresh password, audit)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.deps import AdminMe, Me, current_admin, current_me
from app.errors import Conflict, NotFound
from app.models import DirectTransfer, Event, PlatformFee, PlatformPrice, Vendor, Wallet
from app.routers.direct import new_wallet, retire, wallet_out
from app.routers.public import _ref
from app.routers.quotes import my_vendor
from app.schemas import DeclareIn, FeeIn, PricesIn, WalletIn
from app.services import access, audit, direct, fees

router = APIRouter(prefix="/v1", tags=["fees"])
_OPEN = ("pending", "declared", "disputed")


# ---- our prices ----------------------------------------------------------------------------------------------------------------------------

def _prices_out(p: PlatformPrice | None) -> dict:
    return {"event_fee_xof": p.event_fee_xof if p else 0, "vendor_monthly_fee_xof": p.vendor_monthly_fee_xof if p else 0, "updated_at": p.updated_at if p else None,
            "charged": get_settings().direct}  # prices only apply in direct mode (the other modes take a commission)


@router.get("/admin/prices")
async def get_prices(_: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    return _prices_out(await fees.prices(db))


@router.put("/admin/prices")
async def set_prices(body: PricesIn, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    """A new price applies to everything not yet sent: a payment already declared keeps the amount the payer was asked for."""
    await a.require_recent_password()
    await db.execute(insert(PlatformPrice).values(id=1, event_fee_xof=0, vendor_monthly_fee_xof=0, updated_by=f"admin:{a.id}", updated_at=datetime.now().astimezone()).on_conflict_do_nothing())
    p = await db.scalar(select(PlatformPrice).where(PlatformPrice.id == 1).with_for_update())
    changes = {k: [getattr(p, k), getattr(body, k)] for k in ("event_fee_xof", "vendor_monthly_fee_xof")}
    p.event_fee_xof, p.vendor_monthly_fee_xof = body.event_fee_xof, body.vendor_monthly_fee_xof
    p.updated_by, p.updated_at = f"admin:{a.id}", datetime.now().astimezone()
    audit.record(db, actor=f"admin:{a.id}", action="prices.changed", entity="price", entity_id=1, **changes)
    await db.commit()
    return _prices_out(p)


# ---- our own numbers ----------------------------------------------------------------------------------------------------------------------

@router.get("/admin/wallets")
async def platform_wallets(_: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> list[dict]:
    return [wallet_out(w) for w in await direct.active_wallets(db, owner_kind="platform")]


@router.post("/admin/wallets", status_code=201)
async def add_platform_wallet(body: WalletIn, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    await a.require_recent_password()
    await retire(db, operator=body.operator, status="active", owner_kind="platform")
    w = new_wallet(body, owner_kind="platform", created_by=f"admin:{a.id}")
    db.add(w)
    await db.flush()
    audit.record(db, actor=f"admin:{a.id}", action="wallet.active", entity="wallet", entity_id=w.id, operator=w.operator)
    await db.commit()
    return wallet_out(w)


@router.delete("/admin/wallets/{wallet_id}", status_code=204)
async def remove_platform_wallet(wallet_id: int, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> Response:
    await a.require_recent_password()
    w = await db.scalar(select(Wallet).where(Wallet.id == wallet_id, Wallet.owner_kind == "platform", Wallet.status == "active"))
    if w is None:
        raise NotFound()
    w.status = "retired"
    audit.record(db, actor=f"admin:{a.id}", action="wallet.retired", entity="wallet", entity_id=w.id)
    await db.commit()
    return Response(status_code=204)


# ---- the payer ----------------------------------------------------------------------------------------------------------------------------

async def _transfer_of(db: AsyncSession, fee_id: int, *, lock: bool = False) -> DirectTransfer:
    q = select(DirectTransfer).where(DirectTransfer.fee_id == fee_id)
    return await db.scalar(q.with_for_update() if lock else q)


async def _fee_out(db: AsyncSession, f: PlatformFee) -> dict:
    t = await _transfer_of(db, f.id)
    return {**direct.instructions(f, t, await db.get(Wallet, t.wallet_id)), "kind": f.kind, "event_id": f.event_id, "paid_until": f.covers_until}


async def _latest(db: AsyncSession, *where) -> PlatformFee | None:
    return await db.scalar(select(PlatformFee).where(*where).order_by(PlatformFee.id.desc()).limit(1))


async def _state(db: AsyncSession, *, due: bool, price: int, where) -> dict:
    f = await _latest(db, *where)
    return {"due": due, "amount_xof": price, "operators": [w.operator for w in await direct.active_wallets(db, owner_kind="platform")], "fee": await _fee_out(db, f) if f else None}


async def _start(db: AsyncSession, m: Me, operator: str | None, price: int, *where, **subject) -> dict:
    """One open payment per subject. Until the payer declares it, it follows the current price and the operator she picks."""
    f = await db.scalar(select(PlatformFee).where(PlatformFee.status.in_(_OPEN), *where).with_for_update())
    if f is not None and f.status != "pending":
        return await _fee_out(db, f)
    t = await _transfer_of(db, f.id, lock=True) if f else None
    if f is not None and operator is None:
        operator = (await db.get(Wallet, t.wallet_id)).operator
    wallet = await direct.choose_wallet(db, operator, not_ready="platform_not_ready", owner_kind="platform")
    phone = security.encrypt(m.principal.phone_key[4:])
    if f is None:
        f = PlatformFee(public_ref=_ref(), amount_xof=price, payer_id=m.id, payer_phone_enc=phone, **subject)
        db.add(f)
        await db.flush()
        db.add(DirectTransfer(public_ref=f.public_ref, wallet_id=wallet.id, fee_id=f.id, payer_phone_enc=phone))
        audit.record(db, actor=str(m.id), action="fee.created", event_id=f.event_id, entity="fee", entity_id=f.id, amount=price)
    else:
        f.amount_xof, f.payer_id, f.payer_phone_enc = price, m.id, phone
        t.wallet_id, t.payer_phone_enc = wallet.id, phone
    await db.flush()
    out = await _fee_out(db, f)
    await db.commit()
    return out


async def _event(db: AsyncSession, m: Me, event_id: int, *, lock: bool = False) -> access.Access:
    return await access.load(db, m, event_id, access.MONEY_VIEW, for_update=lock)


@router.get("/fees/events/{event_id}")
async def event_fee(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await _event(db, m, event_id)
    out = await _state(db, due=await fees.event_due(db, a.event), price=await fees.event_price(db, a.event), where=(PlatformFee.event_id == event_id,))
    await db.commit()
    return out


@router.post("/fees/events/{event_id}", status_code=201)
async def start_event_fee(event_id: int, body: FeeIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await _event(db, m, event_id, lock=True)
    if not await fees.event_due(db, a.event):
        raise Conflict("nothing_due", "Rien à payer pour cet événement.")
    return await _start(db, m, body.operator, await fees.event_price(db, a.event), PlatformFee.event_id == event_id, kind="event", event_id=event_id)


@router.get("/fees/vendor")
async def vendor_fee(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    out = await _state(db, due=await fees.vendor_due(db, v.id), price=await fees.vendor_price(db), where=(PlatformFee.vendor_id == v.id,))
    return {**out, "paid_until": await fees.paid_until(db, v.id)}


@router.post("/fees/vendor", status_code=201)
async def start_vendor_fee(body: FeeIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The next month, also before the current one ends: paid days are added, none are lost."""
    v = await my_vendor(db, m)
    await db.execute(select(Vendor.id).where(Vendor.id == v.id).with_for_update())
    price = await fees.vendor_price(db)
    if not price:
        raise Conflict("nothing_due", "L'abonnement est gratuit pour le moment.")
    return await _start(db, m, body.operator, price, PlatformFee.vendor_id == v.id, kind="vendor_month", vendor_id=v.id)


async def _my_fee(db: AsyncSession, m: Me, ref: str, *, lock: bool = False) -> PlatformFee:
    """Her own payment, or one for an event whose money she manages, or for her vendor profile. Anything else does not exist."""
    q = select(PlatformFee).where(PlatformFee.public_ref == ref)
    f = await db.scalar(q.with_for_update() if lock else q)
    if f is None:
        raise NotFound()
    if f.payer_id != m.id:
        if f.event_id is None:
            v = await db.get(Vendor, f.vendor_id)
            if v.owner_id != m.id:
                raise NotFound()
        else:
            await _event(db, m, f.event_id)
    return f


@router.get("/fees/{ref}")
async def get_fee(ref: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    out = await _fee_out(db, await _my_fee(db, m, ref))
    await db.commit()
    return out


@router.post("/fees/{ref}/declare")
async def declare_fee(ref: str, body: DeclareIn | None = None, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    f = await _my_fee(db, m, ref, lock=True)
    if direct.declare(f, await _transfer_of(db, f.id, lock=True), body.txn_id if body else None):
        audit.record(db, actor=str(m.id), action="fee.declared", event_id=f.event_id, entity="fee", entity_id=f.id)
    out = await _fee_out(db, f)
    await db.commit()
    return out


# ---- the team confirms ----------------------------------------------------------------------------------------------------------------------

@router.get("/admin/fees")
async def fees_waiting(status: str = Query(default="declared", pattern="^(pending|declared|succeeded|disputed)$"), limit: int = Query(default=100, ge=1, le=500),
                       _: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> list[dict]:
    # what waits: oldest first; what is confirmed: newest first, with the thank-you to send
    order = (PlatformFee.completed_at.desc(),) if status == "succeeded" else (DirectTransfer.declared_at.nulls_last(), PlatformFee.id)
    rows = (await db.execute(select(PlatformFee, DirectTransfer, Wallet).join(DirectTransfer, DirectTransfer.fee_id == PlatformFee.id).join(Wallet, Wallet.id == DirectTransfer.wallet_id)
                             .where(PlatformFee.status == status).order_by(*order).limit(limit))).all()
    out = []
    for f, t, w in rows:
        subject = (await db.get(Event, f.event_id)).title if f.event_id else (await db.get(Vendor, f.vendor_id)).business_name
        out.append({"ref": f.public_ref, "reference": direct.reference(f.public_ref), "status": f.status, "kind": f.kind, "subject": subject, "event_id": f.event_id, "vendor_id": f.vendor_id,
                    "amount_xof": f.amount_xof, "operator": w.operator, "to_number": security.decrypt(w.number_enc), "from_phone": security.decrypt(f.payer_phone_enc),
                    "txn_id": t.txn_id, "declared_at": t.declared_at, "completed_at": f.completed_at,
                    **({"thank_you": direct.thank_fee(f, t)} if f.status == "succeeded" else {})})
    return out


async def _team_fee(db: AsyncSession, ref: str) -> tuple[PlatformFee, DirectTransfer]:
    f = await db.scalar(select(PlatformFee).where(PlatformFee.public_ref == ref).with_for_update())
    if f is None:
        raise NotFound()
    return f, await _transfer_of(db, f.id, lock=True)


@router.post("/admin/fees/{ref}/confirm")
async def confirm_fee(ref: str, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    await a.require_recent_password()
    f, t = await _team_fee(db, ref)
    until = None
    if f.vendor_id and f.status != "succeeded":
        await db.execute(select(Vendor.id).where(Vendor.id == f.vendor_id).with_for_update())
        until = max(filter(None, (await fees.paid_until(db, f.vendor_id), datetime.now().astimezone()))) + fees.MONTH
    if direct.confirm(f, t, f"admin:{a.id}"):
        f.covers_until = until
        audit.record(db, actor=f"admin:{a.id}", action="fee.confirmed", event_id=f.event_id, entity="fee", entity_id=f.id, amount=f.amount_xof)
    await db.commit()
    return {"ref": ref, "status": f.status, "thank_you": direct.thank_fee(f, t)}


@router.post("/admin/fees/{ref}/not-received")
async def reject_fee(ref: str, a: AdminMe = Depends(current_admin), db: AsyncSession = Depends(get_session)) -> dict:
    await a.require_recent_password()
    f, t = await _team_fee(db, ref)
    direct.not_received(f, t, f"admin:{a.id}")
    audit.record(db, actor=f"admin:{a.id}", action="fee.not_received", event_id=f.event_id, entity="fee", entity_id=f.id)
    await db.commit()
    return {"ref": ref, "status": f.status}
