"""Balances. The cagnotte balance is derived, never stored: succeeded contributions net of commission, minus withdrawals that hold or took money."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contribution, Withdrawal

HOLDING = ("requested", "approved", "paid")


async def balance(db: AsyncSession, event_id: int) -> dict:
    gross, fees, n = (await db.execute(
        select(func.coalesce(func.sum(Contribution.amount_xof), 0), func.coalesce(func.sum(Contribution.fee_xof), 0), func.count())
        .where(Contribution.event_id == event_id, Contribution.status == "succeeded", Contribution.provider != "direct")
    )).one()
    # Direct money went straight to the family's own wallet: it is counted, but the platform never holds it, so it can never be withdrawn here.
    direct, direct_n = (await db.execute(
        select(func.coalesce(func.sum(Contribution.amount_xof), 0), func.count())
        .where(Contribution.event_id == event_id, Contribution.status == "succeeded", Contribution.provider == "direct")
    )).one()
    held = {s: v for s, v in (await db.execute(
        select(Withdrawal.status, func.coalesce(func.sum(Withdrawal.amount_xof), 0)).where(Withdrawal.event_id == event_id, Withdrawal.status.in_(HOLDING)).group_by(Withdrawal.status)
    )).all()}
    pending_out = int(held.get("requested", 0)) + int(held.get("approved", 0))
    paid_out = int(held.get("paid", 0))
    net = int(gross) - int(fees)  # what the platform holds
    return {"contributions": int(n) + int(direct_n), "direct_xof": int(direct), "gross_xof": int(gross) + int(direct), "fees_xof": int(fees), "net_xof": net, "withdrawn_xof": paid_out, "pending_withdrawals_xof": pending_out,
            "available_xof": net - paid_out - pending_out}


async def public_total(db: AsyncSession, event_id: int) -> tuple[int, int]:
    """(count, gross) of succeeded contributions: what a public page may show when the family agreed."""
    n, gross = (await db.execute(select(func.count(), func.coalesce(func.sum(Contribution.amount_xof), 0)).where(Contribution.event_id == event_id, Contribution.status == "succeeded"))).one()
    return int(n), int(gross)
