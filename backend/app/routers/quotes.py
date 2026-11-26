"""Vendor side of quotes (devis) and invoices (factures): draft, send by WhatsApp, follow the order, record cash. Totals are always computed here."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response
from regisse_kit.phone import mask_phone, wa_link
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.models import Invoice, InvoicePayment, Quote, QuoteLine, Vendor
from app.schemas import FulfillmentIn, ManualPaymentIn, QuoteIn
from app.services import audit, docs, fees

router = APIRouter(prefix="/v1/vendor", tags=["quotes"])
_ORDER = ["received", "preparing", "delivered"]


async def my_vendor(db: AsyncSession, m: Me) -> Vendor:
    v = await db.scalar(select(Vendor).where(Vendor.owner_id == m.id))
    if v is None:
        raise NotFound("no_vendor_profile", "Créez d'abord votre profil prestataire.")
    return v


def deal_url(token: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/d/{token}"


async def quote_out(db: AsyncSession, q: Quote, v: Vendor, *, with_lines: bool = True) -> dict:
    out = {
        "id": q.id, "number": docs.quote_number(q), "status": docs.effective_status(q), "client_name": q.client_name,
        "client_phone": mask_phone(security.decrypt(q.client_phone_enc)) if q.client_phone_enc else None, "subject": q.subject,
        "event_date": q.event_date, "valid_until": q.valid_until, "vat_bps": q.vat_bps, "deposit_bps": q.deposit_bps, "notes": q.notes,
        "subtotal_xof": q.subtotal_xof, "vat_xof": q.vat_xof, "total_xof": q.total_xof, "deposit_xof": docs.deposit_for(q.total_xof, q.deposit_bps),
        "created_at": q.created_at, "sent_at": q.sent_at, "accepted_at": q.accepted_at, "accepted_name": q.accepted_name, "declined_at": q.declined_at,
        "invoice_id": await db.scalar(select(Invoice.id).where(Invoice.quote_id == q.id)),
    }
    if with_lines:
        out["client_phone_full"] = security.decrypt(q.client_phone_enc) if q.client_phone_enc else None  # her own entry, for editing; lists stay masked
        out["lines"] = [{"description": l.description, "quantity": l.quantity, "unit_price_xof": l.unit_price_xof, "amount_xof": l.quantity * l.unit_price_xof} for l in await docs.lines_of(db, q.id)]
    if q.token_enc:
        link = deal_url(security.decrypt(q.token_enc))
        text = f"Bonjour {q.client_name}, voici votre devis {docs.quote_number(q)} de {v.business_name} : {link}"
        out.update(link=link, message=text, whatsapp_link=wa_link(security.decrypt(q.client_phone_enc), text) if q.client_phone_enc else None)
    return out


def _apply(q: Quote, body: QuoteIn) -> None:
    t = docs.totals([(l.quantity, l.unit_price_xof) for l in body.lines], body.vat_bps)
    q.client_name, q.subject, q.event_date, q.valid_until = body.client_name, body.subject, body.event_date, body.valid_until
    q.vat_bps, q.deposit_bps, q.notes = body.vat_bps, body.deposit_bps, body.notes
    q.subtotal_xof, q.vat_xof, q.total_xof = t.subtotal, t.vat, t.total
    q.client_phone_hash = security.phone_hash(body.client_phone) if body.client_phone else None
    q.client_phone_enc = security.encrypt(body.client_phone) if body.client_phone else None


async def _replace_lines(db: AsyncSession, q: Quote, body: QuoteIn) -> None:
    for old in await docs.lines_of(db, q.id):
        await db.delete(old)
    await db.flush()
    for i, l in enumerate(body.lines):
        db.add(QuoteLine(quote_id=q.id, position=i, description=l.description, quantity=l.quantity, unit_price_xof=l.unit_price_xof))


async def _mine(db: AsyncSession, v: Vendor, quote_id: int, *, lock: bool = False) -> Quote:
    q = await db.scalar(select(Quote).where(Quote.id == quote_id, Quote.vendor_id == v.id).with_for_update() if lock else select(Quote).where(Quote.id == quote_id, Quote.vendor_id == v.id))
    if q is None:
        raise NotFound()
    return q


@router.post("/quotes", status_code=201)
async def create_quote(body: QuoteIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    year = date.today().year
    q = Quote(vendor_id=v.id, year=year, seq=await docs.next_seq(db, Quote, v.id, year))
    _apply(q, body)
    db.add(q)
    await db.flush()
    await _replace_lines(db, q, body)
    audit.record(db, actor=f"vendor:{m.id}", action="quote.created", entity="quote", entity_id=q.id)
    await db.commit()
    return await quote_out(db, q, v)


@router.get("/quotes")
async def list_quotes(status: str | None = Query(default=None, pattern="^(draft|sent|accepted|declined|expired)$"), limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
                      m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    rows = (await db.scalars(select(Quote).where(Quote.vendor_id == v.id).order_by(Quote.id.desc()).limit(500))).all()
    items = [await quote_out(db, q, v, with_lines=False) for q in rows]
    if status:
        items = [i for i in items if i["status"] == status]
    return {"total": len(items), "items": items[offset:offset + limit]}


@router.get("/quotes/{quote_id}")
async def get_quote(quote_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    return await quote_out(db, await _mine(db, v, quote_id), v)


@router.put("/quotes/{quote_id}")
async def update_quote(quote_id: int, body: QuoteIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    q = await _mine(db, v, quote_id, lock=True)
    if q.status != "draft":
        raise Conflict("quote_locked", "Ce devis est envoyé : retirez-le d'abord pour le modifier.")
    _apply(q, body)
    await _replace_lines(db, q, body)
    audit.record(db, actor=f"vendor:{m.id}", action="quote.updated", entity="quote", entity_id=q.id)
    await db.commit()
    return await quote_out(db, q, v)


@router.delete("/quotes/{quote_id}", status_code=204)
async def delete_quote(quote_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """Only a draft that was never sent: a sent or accepted quote is a financial record and stays."""
    v = await my_vendor(db, m)
    q = await _mine(db, v, quote_id, lock=True)
    if q.status != "draft" or q.sent_at is not None:
        raise Conflict("quote_kept", "Un devis envoyé ne peut pas être supprimé.")
    await db.delete(q)
    audit.record(db, actor=f"vendor:{m.id}", action="quote.deleted", entity="quote", entity_id=quote_id)
    await db.commit()
    return Response(status_code=204)


@router.post("/quotes/{quote_id}/send")
async def send_quote(quote_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Only a verified vendor sends: the link carries eventAfrik's name and an unverified profile must not be able to use it."""
    v = await my_vendor(db, m)
    if v.status != "verified":
        raise Forbidden("vendor_not_verified", "Votre profil doit être vérifié par l'équipe eventAfrik avant d'envoyer un devis.")
    q = await _mine(db, v, quote_id, lock=True)
    if q.status in ("accepted", "declined"):
        raise Conflict("quote_closed", "Ce devis a déjà reçu une réponse.")
    if q.status == "draft":
        await fees.require_vendor(db, v.id)
        if q.valid_until and q.valid_until < date.today():
            raise BadRequest("validity_in_the_past", "La date de validité est dépassée : modifiez-la avant d'envoyer.")
        token, h, enc = docs.new_link_token()
        q.token_hash, q.token_enc, q.status, q.sent_at = h, enc, "sent", datetime.now().astimezone()
        audit.record(db, actor=f"vendor:{m.id}", action="quote.sent", entity="quote", entity_id=q.id, total=q.total_xof)
    await db.commit()
    return await quote_out(db, q, v)


@router.post("/quotes/{quote_id}/withdraw")
async def withdraw_quote(quote_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Take a sent quote back to draft to change it. The old link stops working at once; sending again makes a new one."""
    v = await my_vendor(db, m)
    q = await _mine(db, v, quote_id, lock=True)
    if q.status != "sent":
        raise Conflict("not_sent", "Seul un devis envoyé et sans réponse peut être retiré.")
    q.status, q.token_hash, q.token_enc = "draft", None, None
    audit.record(db, actor=f"vendor:{m.id}", action="quote.withdrawn", entity="quote", entity_id=q.id)
    await db.commit()
    return await quote_out(db, q, v)


@router.post("/quotes/{quote_id}/duplicate", status_code=201)
async def duplicate_quote(quote_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    src = await _mine(db, v, quote_id)
    year = date.today().year
    q = Quote(vendor_id=v.id, year=year, seq=await docs.next_seq(db, Quote, v.id, year), client_name=src.client_name, client_phone_hash=src.client_phone_hash, client_phone_enc=src.client_phone_enc,
              subject=src.subject, event_date=src.event_date, vat_bps=src.vat_bps, deposit_bps=src.deposit_bps, notes=src.notes, subtotal_xof=src.subtotal_xof, vat_xof=src.vat_xof, total_xof=src.total_xof)
    db.add(q)
    await db.flush()
    for l in await docs.lines_of(db, src.id):
        db.add(QuoteLine(quote_id=q.id, position=l.position, description=l.description, quantity=l.quantity, unit_price_xof=l.unit_price_xof))
    audit.record(db, actor=f"vendor:{m.id}", action="quote.duplicated", entity="quote", entity_id=q.id, source=src.id)
    await db.commit()
    return await quote_out(db, q, v)


# ---- invoices -------------------------------------------------------------------------------------------------------------------------

async def invoice_out(db: AsyncSession, i: Invoice, q: Quote, v: Vendor, *, detail: bool = False) -> dict:
    paid = await docs.paid_of(db, i.id)
    out = {
        "id": i.id, "number": docs.invoice_number(i), "quote_number": docs.quote_number(q), "status": i.status, "fulfillment": i.fulfillment, "fulfillment_at": i.fulfillment_at,
        "client_name": q.client_name, "subject": q.subject, "event_date": q.event_date, "total_xof": i.total_xof, "deposit_xof": i.deposit_xof, "paid_xof": paid,
        "remaining_xof": i.total_xof - paid, "deposit_paid": paid >= i.deposit_xof, "created_at": i.created_at, "quote_id": q.id,
    }
    if detail:
        pays = (await db.scalars(select(InvoicePayment).where(InvoicePayment.invoice_id == i.id).order_by(InvoicePayment.id))).all()
        out["payments"] = [{"id": p.id, "ref": p.public_ref, "amount_xof": p.amount_xof, "fee_xof": p.fee_xof, "net_xof": p.amount_xof - p.fee_xof if p.status == "succeeded" else 0, "kind": p.kind,
                            "status": p.status, "online": p.provider != "manual", "note": p.note, "created_at": p.created_at, "completed_at": p.completed_at} for p in pays]
        out["lines"] = (await quote_out(db, q, v))["lines"]
        out.update(subtotal_xof=q.subtotal_xof, vat_xof=q.vat_xof, vat_bps=q.vat_bps, notes=q.notes)
        if q.token_enc:
            out["link"] = deal_url(security.decrypt(q.token_enc))
    return out


async def _my_invoice(db: AsyncSession, v: Vendor, invoice_id: int, *, lock: bool = False) -> tuple[Invoice, Quote]:
    q = select(Invoice).where(Invoice.id == invoice_id, Invoice.vendor_id == v.id)
    i = await db.scalar(q.with_for_update() if lock else q)
    if i is None:
        raise NotFound()
    return i, await db.get(Quote, i.quote_id)


@router.get("/invoices")
async def list_invoices(status: str | None = Query(default=None, pattern="^(open|paid)$"), m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    q = select(Invoice).where(Invoice.vendor_id == v.id)
    if status:
        q = q.where(Invoice.status == status)
    rows = (await db.scalars(q.order_by(Invoice.id.desc()).limit(200))).all()
    return {"items": [await invoice_out(db, i, await db.get(Quote, i.quote_id), v) for i in rows]}


@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    v = await my_vendor(db, m)
    i, q = await _my_invoice(db, v, invoice_id)
    return await invoice_out(db, i, q, v, detail=True)


@router.post("/invoices/{invoice_id}/fulfillment")
async def set_fulfillment(invoice_id: int, body: FulfillmentIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Order progress: received, preparing, delivered. Forward only, so the client's page never goes backwards."""
    v = await my_vendor(db, m)
    i, q = await _my_invoice(db, v, invoice_id, lock=True)
    if _ORDER.index(body.status) <= _ORDER.index(i.fulfillment):
        raise Conflict("progress_forward_only", "L'avancement ne peut qu'avancer.")
    i.fulfillment, i.fulfillment_at = body.status, datetime.now().astimezone()
    audit.record(db, actor=f"vendor:{m.id}", action="invoice.fulfillment", entity="invoice", entity_id=i.id, status=body.status)
    await db.commit()
    return await invoice_out(db, i, q, v, detail=True)


@router.post("/invoices/{invoice_id}/payments", status_code=201)
async def record_payment(invoice_id: int, body: ManualPaymentIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The client paid in cash or outside the platform: the vendor records it. No commission, and it cannot exceed what is still due."""
    import secrets as _s
    from app.routers.public import _REF_ALPHABET

    v = await my_vendor(db, m)
    i, q = await _my_invoice(db, v, invoice_id, lock=True)
    due = i.total_xof - await docs.paid_of(db, i.id)
    if body.amount_xof > due:
        raise BadRequest("exceeds_due", f"Il reste {due} FCFA à régler sur cette facture.")
    ref = "".join(_s.choice(_REF_ALPHABET) for _ in range(16))
    now = datetime.now().astimezone()
    db.add(InvoicePayment(invoice_id=i.id, public_ref=ref, amount_xof=body.amount_xof, fee_xof=0, kind=body.kind, status="succeeded", provider="manual", provider_ref=f"manual-{ref}", note=body.note, completed_at=now))
    await db.flush()
    if await docs.paid_of(db, i.id) >= i.total_xof:
        i.status = "paid"
    audit.record(db, actor=f"vendor:{m.id}", action="invoice.payment_recorded", entity="invoice", entity_id=i.id, amount=body.amount_xof)
    await db.commit()
    return await invoice_out(db, i, q, v, detail=True)


@router.get("/overview")
async def overview(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """What the vendor needs at a glance: quotes waiting for an answer, what clients still owe, and what the platform holds for her."""
    v = await my_vendor(db, m)
    pending = await db.scalar(select(func.count()).select_from(Quote).where(Quote.vendor_id == v.id, Quote.status == "sent"))
    drafts = await db.scalar(select(func.count()).select_from(Quote).where(Quote.vendor_id == v.id, Quote.status == "draft"))
    invs = (await db.scalars(select(Invoice).where(Invoice.vendor_id == v.id))).all()
    owed = 0
    for i in invs:
        owed += i.total_xof - await docs.paid_of(db, i.id)
    online_net = int(await db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount_xof - InvoicePayment.fee_xof), 0)).join(Invoice, Invoice.id == InvoicePayment.invoice_id)
                                     .where(Invoice.vendor_id == v.id, InvoicePayment.status == "succeeded", InvoicePayment.provider.not_in(("manual", "direct")))))
    direct_total = int(await db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount_xof), 0)).join(Invoice, Invoice.id == InvoicePayment.invoice_id)
                                       .where(Invoice.vendor_id == v.id, InvoicePayment.status == "succeeded", InvoicePayment.provider == "direct")))
    return {"drafts": drafts, "awaiting_answer": pending, "open_invoices": sum(1 for i in invs if i.status == "open"), "owed_by_clients_xof": owed, "collected_online_net_xof": online_net, "collected_direct_xof": direct_total, "direct": get_settings().direct,
            "verified": v.status == "verified"}
