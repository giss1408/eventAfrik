import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event


async def ensure_code(db: AsyncSession, e: Event) -> str:
    """The 5-digit code a guest types after dialling the USSD service code. Unique, random (not a counter: nobody can walk through the events), kept for good."""
    if e.ussd_code:
        return e.ussd_code
    for _ in range(20):
        code = str(secrets.randbelow(90_000) + 10_000)
        if await db.scalar(select(Event.id).where(Event.ussd_code == code)) is None:
            e.ussd_code = code
            return code
    raise RuntimeError("no free USSD code")
