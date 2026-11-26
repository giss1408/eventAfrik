"""Direct Mobile Money (see services/direct.py): the receiving numbers, the payer's page and declaration, the recipient's confirmation."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from regisse_kit.phone import mask_phone
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.db import get_session
from app.deps import Me, current_me
from app.errors import Conflict, Forbidden, NotFound
from app.kinds import TONE, requesters, signers
from app.models import Contribution, DirectTransfer, Event, EventMember, Invoice, InvoicePayment, Quote, Vendor, Wallet
from app.schemas import DeclareIn, WalletIn
from app.routers.quotes import my_vendor
from app.services import access, audit, direct, docs

router = APIRouter(prefix="/v1", tags=["direct payments"])
_STATUSES = "^(pending|declared|succeeded|disputed|expired)$"


def wallet_out(w: Wallet, **extra) -> dict:
    return {"id": w.id, "operator": w.operator, "number": security.decrypt(w.number_enc), "holder_name": w.holder_name, "status": w.status, **extra}


def new_wallet(body: WalletIn, *, status: str = "active", **owner) -> Wallet:
    return Wallet(operator=body.operator, number_enc=security.encrypt(body.number), holder_name=body.holder_name, status=status, **owner)


async def retire(db: AsyncSession, *, operator: str, status: str, **owner) -> None:
    """Retire this owner's number(s) for an operator, and flush so the 'one active number' rule holds when the next one is written."""
    q = select(Wallet).where(Wallet.operator == operator, Wallet.status == status, *(getattr(Wallet, k) == v for k, v in owner.items()))
    for w in (await db.scalars(q.with_for_update())).all():
        w.status = "retired"
    await db.flush()


# ---- the family's receiving numbers -------------------------------------------------------------------------------------------------------

def _not_suspended(a: access.Access) -> None:
    if a.event.status == "suspended":
        raise Forbidden("event_suspended", "Cet événement est suspendu par l'équipe eventAfrik.")


def _event_wallet_out(w: Wallet, a: access.Access, holder: str) -> dict:
    mine = w.member_id == a.member.id
    return wallet_out(w, member_name=holder, mine=mine, can_approve=w.status == "proposed" and not mine and a.member.role in signers(a.event.kind))


@router.get("/events/{event_id}/wallets")
async def event_wallets(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    rows = (await db.execute(select(Wallet, EventMember.display_name).join(EventMember, EventMember.id == Wallet.member_id)
                             .where(Wallet.event_id == event_id, Wallet.status != "retired").order_by(Wallet.id))).all()
    await db.commit()
    return [_event_wallet_out(w, a, name) for w, name in rows]


async def _money_change(db: AsyncSession, m: Me, event_id: int, roles_of) -> access.Access:
    """Changing where money goes: the right role, a password re-proved minutes ago, under the event's lock."""
    a = await access.load(db, m, event_id, access.MONEY_VIEW, for_update=True)
    _not_suspended(a)
    if a.member.role not in roles_of(a.event.kind):
        raise Forbidden("forbidden_role", "Seuls le chef de famille ou le trésorier peuvent gérer le numéro qui reçoit." if a.event.kind == "funeral" else "Seul l'organisateur principal peut gérer le numéro qui reçoit.")
    await m.require_recent_password()
    return a


@router.post("/events/{event_id}/wallets", status_code=201)
async def add_event_wallet(event_id: int, body: WalletIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The number is the requester's own phone: she confirms what arrives on it. A funeral number waits for the second signature."""
    a = await _money_change(db, m, event_id, requesters)
    status = "proposed" if len(signers(a.event.kind)) > 1 else "active"
    await retire(db, operator=body.operator, status=status, event_id=event_id)
    w = new_wallet(body, status=status, owner_kind="event", event_id=event_id, member_id=a.member.id, created_by=str(m.id))
    db.add(w)
    await db.flush()
    if status == "active":
        a.event.verified_at = None  # the team verified a page with another number: the badge must be earned again
    audit.record(db, actor=str(m.id), action=f"wallet.{status}", event_id=event_id, entity="wallet", entity_id=w.id, operator=w.operator)
    await db.commit()
    return _event_wallet_out(w, a, a.member.display_name)


async def _event_wallet(db: AsyncSession, event_id: int, wallet_id: int) -> Wallet:
    w = await db.scalar(select(Wallet).where(Wallet.id == wallet_id, Wallet.event_id == event_id, Wallet.status != "retired").with_for_update())
    if w is None:
        raise NotFound()
    return w


@router.post("/events/{event_id}/wallets/{wallet_id}/approve")
async def approve_event_wallet(event_id: int, wallet_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await _money_change(db, m, event_id, signers)
    w = await _event_wallet(db, event_id, wallet_id)
    if w.status != "proposed":
        raise Conflict("not_pending", "Ce numéro n'attend pas de validation.")
    if w.member_id == a.member.id:
        raise Forbidden("second_signature_required", "La deuxième signature doit venir d'une autre personne.")
    await retire(db, operator=w.operator, status="active", event_id=event_id)
    w.status, w.approved_by, a.event.verified_at = "active", str(m.id), None
    audit.record(db, actor=str(m.id), action="wallet.approved", event_id=event_id, entity="wallet", entity_id=w.id)
    holder = await db.get(EventMember, w.member_id)
    await db.commit()
    return _event_wallet_out(w, a, holder.display_name)


@router.delete("/events/{event_id}/wallets/{wallet_id}", status_code=204)
async def remove_event_wallet(event_id: int, wallet_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    await _money_change(db, m, event_id, requesters)
    w = await _event_wallet(db, event_id, wallet_id)
    w.status = "retired"
    audit.record(db, actor=str(m.id), action="wallet.retired", event_id=event_id, entity="wallet", entity_id=w.id)
    await db.commit()
    return Response(status_code=204)


# ---- the family confirms ------------------------------------------------------------------------------------------------------------------

def _may_decide(w: Wallet, holder: EventMember, me: EventMember, kind: str) -> bool:
    """The holder of the number: only she sees whether the money arrived. If she left the committee, someone who may manage the money."""
    if holder.status == "removed":
        return me.role in requesters(kind)
    return holder.id == me.id


@router.get("/events/{event_id}/transfers")
async def event_transfers(event_id: int, status: str = Query(default="declared", pattern=_STATUSES), limit: int = Query(default=100, ge=1, le=500),
                          m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    base = select(DirectTransfer, Contribution, Wallet, EventMember).join(Contribution, Contribution.id == DirectTransfer.contribution_id).join(Wallet, Wallet.id == DirectTransfer.wallet_id).join(EventMember, EventMember.id == Wallet.member_id).where(Contribution.event_id == event_id)
    rows = (await db.execute(base.where(Contribution.status == status).order_by(DirectTransfer.declared_at.nulls_last(), DirectTransfer.id).limit(limit))).all()
    used = dict((await db.execute(select(func.lower(DirectTransfer.txn_id), func.count()).join(Contribution, Contribution.id == DirectTransfer.contribution_id)
                                  .where(Contribution.event_id == event_id, DirectTransfer.txn_id.is_not(None)).group_by(func.lower(DirectTransfer.txn_id)))).all())
    items = []
    for t, c, w, holder in rows:
        mine = _may_decide(w, holder, a.member, a.event.kind)
        phone = security.decrypt(t.payer_phone_enc) if t.payer_phone_enc else None
        item = {"ref": t.public_ref, "reference": direct.reference(t.public_ref), "status": c.status, "amount_xof": c.amount_xof, "operator": w.operator, "to_number": mask_phone(security.decrypt(w.number_enc)),
                "holder_name": w.holder_name, "from_name": c.donor_name, "from_phone": (phone if mine else mask_phone(phone)) if phone else None, "txn_id": t.txn_id,
                "duplicate_txn": bool(t.txn_id) and used.get(t.txn_id.lower(), 0) > 1, "declared_at": t.declared_at, "decided_at": t.decided_at, "mine": mine}
        if mine and c.status == "succeeded":
            item["thank_you"] = direct.thank_contribution(c, t, a.event)
        items.append(item)
    await db.commit()
    return {"items": items}


async def _event_decision(db: AsyncSession, m: Me, event_id: int, ref: str):
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    row = (await db.execute(select(DirectTransfer, Contribution).join(Contribution, Contribution.id == DirectTransfer.contribution_id)
                            .where(DirectTransfer.public_ref == ref, Contribution.event_id == event_id).with_for_update())).first()
    if row is None:
        raise NotFound()
    t, c = row
    w = await db.get(Wallet, t.wallet_id)
    if not _may_decide(w, await db.get(EventMember, w.member_id), a.member, a.event.kind):
        raise Forbidden("not_wallet_holder", "Seule la personne qui détient le numéro ayant reçu l'argent peut répondre.")
    return a, t, c


@router.post("/events/{event_id}/transfers/{ref}/confirm")
async def confirm_event_transfer(event_id: int, ref: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a, t, c = await _event_decision(db, m, event_id, ref)
    if direct.confirm(c, t, str(m.id)):
        audit.record(db, actor=str(m.id), action="contribution.confirmed_by_recipient", event_id=event_id, entity="contribution", entity_id=c.id, amount=c.amount_xof)
    await db.commit()
    return {"ref": ref, "status": c.status, "thank_you": direct.thank_contribution(c, t, a.event)}


@router.post("/events/{event_id}/transfers/{ref}/not-received")
async def reject_event_transfer(event_id: int, ref: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    _, t, c = await _event_decision(db, m, event_id, ref)
    direct.not_received(c, t, str(m.id))
    audit.record(db, actor=str(m.id), action="contribution.not_received", event_id=event_id, entity="contribution", entity_id=c.id)
    await db.commit()
    return {"ref": ref, "status": c.status}


@router.get("/me/to-confirm")
async def to_confirm(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    """The recipient's inbox: declared payments waiting for HER answer."""
    seats = {s.event_id: s for s in (await db.scalars(select(EventMember).where(
        EventMember.status != "removed", or_(EventMember.person_id == m.id, (EventMember.person_id.is_(None)) & (EventMember.phone_hash == m.person.phone_hash))))).all()}
    out: dict[int, dict] = {}
    if seats:
        rows = (await db.execute(select(Contribution.event_id, Wallet, EventMember, Event).join(DirectTransfer, DirectTransfer.contribution_id == Contribution.id)
                                 .join(Wallet, Wallet.id == DirectTransfer.wallet_id).join(EventMember, EventMember.id == Wallet.member_id).join(Event, Event.id == Contribution.event_id)
                                 .where(Contribution.event_id.in_(seats), Contribution.status == "declared").order_by(Contribution.event_id))).all()
        for event_id, w, holder, e in rows:
            if seats[event_id].role in access.MONEY_VIEW and _may_decide(w, holder, seats[event_id], e.kind):
                out.setdefault(event_id, {"scope": "event", "id": event_id, "title": e.title, "count": 0})["count"] += 1
    vendor = await db.scalar(select(Vendor).where(Vendor.owner_id == m.id))
    result = list(out.values())
    if vendor:
        n = await db.scalar(select(func.count()).select_from(InvoicePayment).join(Invoice, Invoice.id == InvoicePayment.invoice_id)
                            .where(Invoice.vendor_id == vendor.id, InvoicePayment.provider == "direct", InvoicePayment.status == "declared"))
        if n:
            result.append({"scope": "vendor", "id": vendor.id, "title": vendor.business_name, "count": n})
    return result


# ---- the payer (no account) ---------------------------------------------------------------------------------------------------------------

async def _public_transfer(db: AsyncSession, ref: str, *, lock: bool = False):
    """A contribution's or an invoice's transfer, found by its unguessable reference. Platform fees are never reachable here."""
    if not (8 <= len(ref) <= 20):
        raise NotFound()
    q = select(DirectTransfer).where(DirectTransfer.public_ref == ref, DirectTransfer.fee_id.is_(None))
    t = await db.scalar(q.with_for_update() if lock else q)
    if t is None:
        raise NotFound()
    model, key = (Contribution, t.contribution_id) if t.contribution_id else (InvoicePayment, t.invoice_payment_id)
    return t, await db.get(model, key, with_for_update=lock)


async def _transfer_out(db: AsyncSession, t: DirectTransfer, p: Contribution | InvoicePayment) -> dict:
    w = await db.get(Wallet, t.wallet_id)
    if t.contribution_id:
        e = await db.get(Event, p.event_id)
        return {**direct.instructions(p, t, w, country=e.country), "scope": "contribution", "event": {"title": e.title, "host_names": e.host_names, "tone": TONE[e.kind], "slug": e.slug}}
    inv = await db.get(Invoice, p.invoice_id)
    v = await db.get(Vendor, inv.vendor_id)
    return {**direct.instructions(p, t, w), "scope": "invoice", "invoice": {"number": docs.invoice_number(inv), "vendor": v.business_name}}


@router.get("/public/transfers/{ref}")
async def public_transfer(ref: str, db: AsyncSession = Depends(get_session)) -> dict:
    t, p = await _public_transfer(db, ref)
    return await _transfer_out(db, t, p)


@router.post("/public/transfers/{ref}/declare")
async def declare_transfer(ref: str, body: DeclareIn | None = None, db: AsyncSession = Depends(get_session)) -> dict:
    """'I have paid.' Nothing is credited: the recipient now sees it and checks her wallet."""
    t, p = await _public_transfer(db, ref, lock=True)
    if direct.declare(p, t, body.txn_id if body else None):
        if t.contribution_id:
            audit.record(db, actor="public", action="contribution.declared", event_id=p.event_id, entity="contribution", entity_id=p.id)
        else:
            audit.record(db, actor="client", action="invoice_payment.declared", entity="invoice", entity_id=p.invoice_id)
    await db.commit()
    return await _transfer_out(db, t, p)


# ---- a vendor's number and confirmations --------------------------------------------------------------------------------------------------

@router.get("/vendor/wallets")
async def vendor_wallets(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    v = await my_vendor(db, m)
    return [wallet_out(w) for w in await direct.active_wallets(db, vendor_id=v.id)]


@router.post("/vendor/wallets", status_code=201)
async def add_vendor_wallet(body: WalletIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    await m.require_recent_password()
    await db.execute(select(Vendor.id).where(Vendor.id == v.id).with_for_update())
    await retire(db, operator=body.operator, status="active", vendor_id=v.id)
    w = new_wallet(body, owner_kind="vendor", vendor_id=v.id, created_by=str(m.id))
    db.add(w)
    await db.flush()
    audit.record(db, actor=f"vendor:{m.id}", action="wallet.active", entity="wallet", entity_id=w.id, operator=w.operator)
    await db.commit()
    return wallet_out(w)


@router.delete("/vendor/wallets/{wallet_id}", status_code=204)
async def remove_vendor_wallet(wallet_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    v = await my_vendor(db, m)
    await m.require_recent_password()
    w = await db.scalar(select(Wallet).where(Wallet.id == wallet_id, Wallet.vendor_id == v.id, Wallet.status == "active").with_for_update())
    if w is None:
        raise NotFound()
    w.status = "retired"
    audit.record(db, actor=f"vendor:{m.id}", action="wallet.retired", entity="wallet", entity_id=w.id)
    await db.commit()
    return Response(status_code=204)


def _thank_client(p: InvoicePayment, t: DirectTransfer, inv: Invoice, q: Quote, v: Vendor) -> dict | None:
    return direct.thank_invoice(p, t, client_name=q.client_name, invoice_number=docs.invoice_number(inv), business_name=v.business_name,
                                token=security.decrypt(q.token_enc) if q.token_enc else None)


@router.get("/vendor/transfers")
async def vendor_transfers(status: str = Query(default="declared", pattern=_STATUSES), limit: int = Query(default=100, ge=1, le=500),
                           m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    base = select(DirectTransfer, InvoicePayment, Invoice, Quote, Wallet).join(InvoicePayment, InvoicePayment.id == DirectTransfer.invoice_payment_id).join(Invoice, Invoice.id == InvoicePayment.invoice_id).join(Quote, Quote.id == Invoice.quote_id).join(Wallet, Wallet.id == DirectTransfer.wallet_id)
    rows = (await db.execute(base.where(Invoice.vendor_id == v.id, InvoicePayment.status == status).order_by(DirectTransfer.declared_at.nulls_last(), DirectTransfer.id).limit(limit))).all()
    used = dict((await db.execute(select(func.lower(DirectTransfer.txn_id), func.count()).join(InvoicePayment, InvoicePayment.id == DirectTransfer.invoice_payment_id)
                                  .join(Invoice, Invoice.id == InvoicePayment.invoice_id).where(Invoice.vendor_id == v.id, DirectTransfer.txn_id.is_not(None)).group_by(func.lower(DirectTransfer.txn_id)))).all())
    items = []
    for t, p, inv, q, w in rows:
        item = {"ref": t.public_ref, "reference": direct.reference(t.public_ref), "status": p.status, "amount_xof": p.amount_xof, "operator": w.operator, "to_number": mask_phone(security.decrypt(w.number_enc)),
                "holder_name": w.holder_name, "from_name": q.client_name, "from_phone": security.decrypt(t.payer_phone_enc) if t.payer_phone_enc else None, "txn_id": t.txn_id,
                "duplicate_txn": bool(t.txn_id) and used.get(t.txn_id.lower(), 0) > 1, "declared_at": t.declared_at, "decided_at": t.decided_at, "mine": True,
                "invoice_id": inv.id, "invoice_number": docs.invoice_number(inv)}
        if p.status == "succeeded":
            item["thank_you"] = _thank_client(p, t, inv, q, v)
        items.append(item)
    return {"items": items}


async def _vendor_decision(db: AsyncSession, m: Me, ref: str):
    v = await my_vendor(db, m)
    row = (await db.execute(select(DirectTransfer, InvoicePayment.invoice_id).join(InvoicePayment, InvoicePayment.id == DirectTransfer.invoice_payment_id)
                            .join(Invoice, Invoice.id == InvoicePayment.invoice_id).where(DirectTransfer.public_ref == ref, Invoice.vendor_id == v.id))).first()
    if row is None:
        raise NotFound()
    t, invoice_id = row
    t = await db.get(DirectTransfer, t.id, with_for_update=True)  # same order as the payer's declaration: transfer, then payment
    inv = await db.get(Invoice, invoice_id, with_for_update=True)  # the invoice first, like every other path that adds money to it
    p = await db.get(InvoicePayment, t.invoice_payment_id, with_for_update=True)
    return v, t, p, inv


@router.post("/vendor/transfers/{ref}/confirm")
async def confirm_vendor_transfer(ref: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v, t, p, inv = await _vendor_decision(db, m, ref)
    if p.status != "succeeded" and await docs.paid_of(db, inv.id) + p.amount_xof > inv.total_xof:
        p.status, t.decided_at, t.decided_by = "disputed", datetime.now().astimezone(), str(m.id)
        audit.record(db, actor=f"vendor:{m.id}", action="invoice_payment.overpaid", entity="invoice", entity_id=inv.id, amount=p.amount_xof)
        await db.commit()
        raise Conflict("exceeds_due", "Ce paiement dépasse ce qui reste à régler : il n'est pas ajouté à la facture. Voyez le remboursement avec votre client.")
    if direct.confirm(p, t, str(m.id)):
        await db.flush()
        if await docs.paid_of(db, inv.id) >= inv.total_xof:
            inv.status = "paid"
        audit.record(db, actor=f"vendor:{m.id}", action="invoice_payment.confirmed_by_recipient", entity="invoice", entity_id=inv.id, amount=p.amount_xof)
    q = await db.get(Quote, inv.quote_id)
    await db.commit()
    return {"ref": ref, "status": p.status, "thank_you": _thank_client(p, t, inv, q, v)}


@router.post("/vendor/transfers/{ref}/not-received")
async def reject_vendor_transfer(ref: str, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    _, t, p, inv = await _vendor_decision(db, m, ref)
    direct.not_received(p, t, str(m.id))
    audit.record(db, actor=f"vendor:{m.id}", action="invoice_payment.not_received", entity="invoice", entity_id=inv.id)
    await db.commit()
    return {"ref": ref, "status": p.status}
