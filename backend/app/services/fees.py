"""What eventAfrik charges in `direct` mode, where no commission can be taken: a family pays once per event, a vendor per month. Funerals are free.
In the other modes (sandbox, aggregator) the commission model applies and nothing here is charged."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import Conflict
from app.kinds import TONE
from app.models import Event, PlatformFee

MONTH = timedelta(days=30)


def event_price(e: Event) -> int:
    s = get_settings()
    return s.event_fee_xof if s.direct and TONE[e.kind] != "hommage" else 0


def vendor_price() -> int:
    s = get_settings()
    return s.vendor_monthly_fee_xof if s.direct else 0


async def paid_until(db: AsyncSession, vendor_id: int) -> datetime | None:
    return await db.scalar(select(func.max(PlatformFee.covers_until)).where(PlatformFee.vendor_id == vendor_id, PlatformFee.status == "succeeded"))


async def event_due(db: AsyncSession, e: Event) -> bool:
    if not event_price(e):
        return False
    return await db.scalar(select(PlatformFee.id).where(PlatformFee.event_id == e.id, PlatformFee.status == "succeeded").limit(1)) is None


async def vendor_due(db: AsyncSession, vendor_id: int) -> bool:
    if not vendor_price():
        return False
    until = await paid_until(db, vendor_id)
    return until is None or until <= datetime.now().astimezone()


async def require_event(db: AsyncSession, e: Event) -> None:
    if await event_due(db, e):
        raise Conflict("event_fee_due", "Réglez les frais de l'événement pour le publier. La publication s'ouvre dès que l'équipe confirme la réception.")


async def require_vendor(db: AsyncSession, vendor_id: int) -> None:
    if await vendor_due(db, vendor_id):
        raise Conflict("subscription_due", "Votre abonnement n'est pas à jour. Il est activé dès que l'équipe confirme la réception de votre paiement.")
