"""The client's side of a quote and its invoice, from one secret link (no account): read it, accept or decline, pay the deposit and the balance."""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.errors import BadRequest, Conflict, NotFound
from app.models import DirectTransfer, Invoice, InvoicePayment, Quote, Vendor
from app.routers.public import _ref
from app.schemas import AcceptIn, PayIn
from app.services import audit, direct, docs, payments, settlement

router = APIRouter(prefix="/v1/public", tags=["deals"])


async def _deal(db: AsyncSession, token: str, *, lock: bool = False) -> tuple[Quote, Vendor]:
    if not (16 <= len(token) <= 64):
        raise NotFound()
    q = select(Quote).where(Quote.token_hash == security.token_lookup(token), Quote.status.in_(("sent", "accepted", "declined")))
    quote = await db.scalar(q.with_for_update() if lock else q)
    if quote is None:
        raise NotFound()
    return quote, await db.get(Vendor, quote.vendor_id)


async def _invoice(db: AsyncSession, q: Quote, *, lock: bool = False) -> Invoice | None:
    s = select(Invoice).where(Invoice.quote_id == q.id)
    return await db.scalar(s.with_for_update() if lock else s)


async def deal_out(db: AsyncSession, q: Quote, v: Vendor) -> dict:
    inv = await _invoice(db, q)
    eff = docs.effective_status(q)
    out = {
        "vendor": {"business_name": v.business_name, "city": v.city, "contact_phone": v.contact_phone, "verified": v.status == "verified"},
        "quote": {
            "number": docs.quote_number(q), "status": eff, "client_name": q.client_name, "subject": q.subject, "event_date": q.event_date, "valid_until": q.valid_until,
            "vat_bps": q.vat_bps, "deposit_bps": q.deposit_bps, "notes": q.notes, "subtotal_xof": q.subtotal_xof, "vat_xof": q.vat_xof, "total_xof": q.total_xof,
            "deposit_xof": docs.deposit_for(q.total_xof, q.deposit_bps), "accepted_at": q.accepted_at, "accepted_name": q.accepted_name, "sent_at": q.sent_at,
            "lines": [{"description": l.description, "quantity": l.quantity, "unit_price_xof": l.unit_price_xof, "amount_xof": l.quantity * l.unit_price_xof} for l in await docs.lines_of(db, q.id)],
        },
        "invoice": None,
        "can_accept": eff == "sent" and v.status == "verified",
    }
    if inv:
        paid = await docs.paid_of(db, inv.id)
        pays = (await db.scalars(select(InvoicePayment).where(InvoicePayment.invoice_id == inv.id, InvoicePayment.status.in_(("succeeded", "pending", "declared", "disputed") if get_settings().direct else ("succeeded", "pending"))).order_by(InvoicePayment.id))).all()
        out["invoice"] = {
            "number": docs.invoice_number(inv), "status": inv.status, "fulfillment": inv.fulfillment, "fulfillment_at": inv.fulfillment_at, "total_xof": inv.total_xof, "deposit_xof": inv.deposit_xof,
            "paid_xof": paid, "remaining_xof": inv.total_xof - paid, "deposit_due_xof": max(0, inv.deposit_xof - paid), "created_at": inv.created_at,
            "payments": [{"ref": p.public_ref, "amount_xof": p.amount_xof, "kind": p.kind, "status": p.status, "at": p.completed_at or p.created_at} for p in pays],
            "can_pay": inv.status == "open" and v.status == "verified",
        }
        if get_settings().direct:  # the client sends to the vendor's own number: nothing to pay to until the vendor has registered one
            operators = [w.operator for w in await direct.active_wallets(db, vendor_id=v.id)]
            out["invoice"].update(direct=True, needs_phone=q.client_phone_enc is None, operators=operators, can_pay=out["invoice"]["can_pay"] and bool(operators))
    return out


@router.get("/deals/{token}")
async def view_deal(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    q, v = await _deal(db, token)
    return await deal_out(db, q, v)


@router.post("/deals/{token}/accept")
async def accept(token: str, body: AcceptIn, request: Request, db: AsyncSession = Depends(get_session)) -> dict:
    """Accepting turns the quote into an invoice. Asking twice returns the same invoice."""
    q, v = await _deal(db, token, lock=True)
    if q.status == "accepted":
        return await deal_out(db, q, v)
    if q.status == "declined":
        raise Conflict("quote_declined", "Ce devis a été refusé.")
    if docs.effective_status(q) == "expired":
        raise Conflict("quote_expired", "Ce devis n'est plus valable. Demandez-en un nouveau au prestataire.")
    if v.status != "verified":
        raise Conflict("vendor_unavailable", "Ce prestataire n'est pas disponible pour le moment.")
    now = datetime.now().astimezone()
    q.status, q.accepted_at, q.accepted_name = "accepted", now, body.name
    q.accepted_ip_hash = security.keyed_hash(request.client.host if request.client else "unknown", "ip")
    await db.flush()
    year = date.today().year
    inv = Invoice(vendor_id=v.id, quote_id=q.id, year=year, seq=await docs.next_seq(db, Invoice, v.id, year), total_xof=q.total_xof, deposit_xof=docs.deposit_for(q.total_xof, q.deposit_bps))
    db.add(inv)
    audit.record(db, actor="client", action="quote.accepted", entity="quote", entity_id=q.id, total=q.total_xof)
    await db.commit()
    return await deal_out(db, q, v)


@router.post("/deals/{token}/decline")
async def decline(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    q, v = await _deal(db, token, lock=True)
    if q.status == "accepted":
        raise Conflict("quote_accepted", "Ce devis a déjà été accepté.")
    if q.status == "sent":
        q.status, q.declined_at = "declined", datetime.now().astimezone()
        audit.record(db, actor="client", action="quote.declined", entity="quote", entity_id=q.id)
        await db.commit()
    return await deal_out(db, q, v)


@router.post("/deals/{token}/pay", status_code=201)
async def pay(token: str, body: PayIn, request: Request, idempotency_key: str | None = Header(default=None, min_length=8, max_length=64), db: AsyncSession = Depends(get_session)) -> dict:
    """The client picks WHAT to pay (deposit or everything that is left); the AMOUNT is always ours."""
    s = get_settings()
    q, v = await _deal(db, token)
    inv = await _invoice(db, q, lock=True)
    if inv is None or q.status != "accepted":
        raise Conflict("not_accepted", "Acceptez d'abord le devis.")
    if v.status != "verified":
        raise Conflict("vendor_unavailable", "Ce prestataire n'est pas disponible pour le moment.")
    if idempotency_key:
        prior = await db.scalar(select(InvoicePayment).where(InvoicePayment.invoice_id == inv.id, InvoicePayment.idempotency_key == idempotency_key))
        if prior is not None:
            return {"ref": prior.public_ref, "status": prior.status, "amount_xof": prior.amount_xof, "pay_url": None, **({"direct": True} if prior.provider == "direct" else {})}
    paid = await docs.paid_of(db, inv.id)
    if inv.status == "paid" or paid >= inv.total_xof:
        raise Conflict("already_paid", "Cette facture est déjà réglée.")
    if body.kind == "deposit":
        amount = inv.deposit_xof - paid
        if amount <= 0:
            raise Conflict("deposit_paid", "L'acompte est déjà réglé.")
    else:
        amount = inv.total_xof - paid
    wallet = phone_enc = None
    if s.direct:
        if await db.scalar(select(InvoicePayment.id).where(InvoicePayment.invoice_id == inv.id, InvoicePayment.provider == "direct", InvoicePayment.status == "declared").limit(1)):
            raise Conflict("awaiting_confirmation", "Un paiement attend déjà la confirmation du prestataire.")
        phone_enc = security.encrypt(body.payer_phone) if body.payer_phone else q.client_phone_enc
        if phone_enc is None:
            raise BadRequest("phone_required", "Indiquez votre numéro Mobile Money : le prestataire retrouve ainsi votre paiement.")
        wallet = await direct.choose_wallet(db, body.operator, not_ready="vendor_not_ready", vendor_id=v.id)
        same = await db.scalar(select(InvoicePayment).join(DirectTransfer, DirectTransfer.invoice_payment_id == InvoicePayment.id)
                               .where(InvoicePayment.invoice_id == inv.id, InvoicePayment.status == "pending", InvoicePayment.amount_xof == amount, DirectTransfer.wallet_id == wallet.id).limit(1))
        if same is not None:  # the same payment asked again: do not open a second one the client could pay twice
            return {"ref": same.public_ref, "status": same.status, "amount_xof": same.amount_xof, "pay_url": None, "direct": True}
    ip = security.keyed_hash(request.client.host if request.client else "unknown", "ip")
    recent = await db.scalar(select(func.count()).select_from(InvoicePayment).where(InvoicePayment.ip_hash == ip, InvoicePayment.created_at > func.now() - timedelta(hours=1)))
    if recent >= s.contributions_per_ip_hour:
        raise BadRequest("too_many_attempts", "Trop de tentatives. Réessayez plus tard.")
    p = InvoicePayment(invoice_id=inv.id, public_ref=_ref(), amount_xof=amount, kind=body.kind, provider="direct" if wallet else s.payment_provider if s.payment_mode == "live" else "sandbox", idempotency_key=idempotency_key, ip_hash=ip)
    db.add(p)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("duplicate_request") from None
    if wallet:
        p.provider_ref, pay_url = f"direct-{p.public_ref}", None
        db.add(DirectTransfer(public_ref=p.public_ref, wallet_id=wallet.id, invoice_payment_id=p.id, payer_phone_enc=phone_enc))
    else:
        charge = await payments.get_provider().charge(public_ref=p.public_ref, amount_xof=p.amount_xof, donor_phone=None)  # raises Unavailable: nothing is kept
        p.provider_ref, pay_url = charge.provider_ref, charge.pay_url
    audit.record(db, actor="client", action="invoice_payment.created", entity="invoice", entity_id=inv.id, amount=amount, kind=body.kind)
    await db.commit()
    return {"ref": p.public_ref, "status": p.status, "amount_xof": p.amount_xof, "pay_url": pay_url, **({"direct": True} if wallet else {})}


async def _payment(db: AsyncSession, ref: str) -> tuple[InvoicePayment, Invoice]:
    if not (8 <= len(ref) <= 20):
        raise NotFound()
    p = await db.scalar(select(InvoicePayment).where(InvoicePayment.public_ref == ref, InvoicePayment.provider != "manual"))
    if p is None:
        raise NotFound()
    return p, await db.get(Invoice, p.invoice_id)


@router.get("/invoice-payments/{ref}")
async def payment_status(ref: str, db: AsyncSession = Depends(get_session)) -> dict:
    p, inv = await _payment(db, ref)
    v = await db.get(Vendor, inv.vendor_id)
    return {"ref": p.public_ref, "status": p.status, "amount_xof": p.amount_xof, "kind": p.kind, "invoice_number": docs.invoice_number(inv), "vendor": v.business_name,
            "paid_at": p.completed_at, **({"direct": True} if p.provider == "direct" else {}), "receipt_number": f"EA-{p.public_ref[:8]}" if p.status == "succeeded" else None}


@router.post("/invoice-payments/{ref}/sandbox-settle")
async def sandbox_settle_invoice(ref: str, db: AsyncSession = Depends(get_session)) -> dict:
    """Test aid, like the cagnotte's: absent in production and next to a live provider."""
    if not get_settings().sandbox_enabled:
        raise NotFound()
    p, _ = await _payment(db, ref)
    if p.provider != "sandbox":
        raise NotFound()
    await settlement.settle(db, provider="sandbox", provider_event_id=f"sbx-evt-{p.public_ref}", provider_ref=p.provider_ref, status="succeeded", amount_xof=p.amount_xof)
    await db.commit()
    await db.refresh(p)
    return await payment_status(ref, db)
