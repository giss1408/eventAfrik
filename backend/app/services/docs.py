"""Quotes and invoices: totals, numbering and the client's secret link. Every amount is computed HERE, from the lines, never taken from a client."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.models import Invoice, InvoicePayment, Quote, QuoteLine, Vendor


@dataclass(frozen=True)
class Totals:
    subtotal: int
    vat: int
    total: int


def totals(lines: list[tuple[int, int]], vat_bps: int) -> Totals:
    """Sum of quantity x unit price, plus VAT rounded to the franc (half up). XOF has no decimals."""
    subtotal = sum(q * p for q, p in lines)
    vat = (subtotal * vat_bps + 5_000) // 10_000
    return Totals(subtotal, vat, subtotal + vat)


def deposit_for(total: int, deposit_bps: int) -> int:
    """The deposit is rounded UP to the franc and never above the total."""
    return min(total, -(-total * deposit_bps // 10_000))


def quote_number(q: Quote) -> str:
    return f"DV-{q.year}-{q.seq:04d}"


def invoice_number(i: Invoice) -> str:
    return f"FA-{i.year}-{i.seq:04d}"


def effective_status(q: Quote, today: date | None = None) -> str:
    """A sent quote past its validity date reads as expired (nothing is stored: the date decides)."""
    if q.status == "sent" and q.valid_until and q.valid_until < (today or date.today()):
        return "expired"
    return q.status


async def next_seq(db: AsyncSession, model, vendor_id: int, year: int) -> int:
    """Next number for this vendor and year. The vendor row is locked first, so two requests cannot take the same number."""
    await db.execute(select(Vendor.id).where(Vendor.id == vendor_id).with_for_update())
    last = await db.scalar(select(func.max(model.seq)).where(model.vendor_id == vendor_id, model.year == year))
    return (last or 0) + 1


async def lines_of(db: AsyncSession, quote_id: int) -> list[QuoteLine]:
    return list((await db.scalars(select(QuoteLine).where(QuoteLine.quote_id == quote_id).order_by(QuoteLine.position))).all())


async def paid_of(db: AsyncSession, invoice_id: int) -> int:
    return int(await db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount_xof), 0)).where(InvoicePayment.invoice_id == invoice_id, InvoicePayment.status == "succeeded")))


def new_link_token() -> tuple[str, str, bytes]:
    """(token for the client's link, its lookup hash, the token encrypted so the vendor can re-share the link)."""
    token = security.new_token()
    return token, security.token_lookup(token), security.encrypt(token)
