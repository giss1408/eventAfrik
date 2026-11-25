"""Background housekeeping: pending contributions that never got a confirmation expire after a day (late money is still credited by settle())."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import func, update

from app.config import get_settings
from app.db import SessionLocal
from app.models import Contribution

log = logging.getLogger("eventafrik.scheduler")


async def expire_pending() -> int:
    async with SessionLocal() as db:
        r = await db.execute(update(Contribution).where(Contribution.status == "pending", Contribution.created_at < func.now() - timedelta(hours=get_settings().contribution_expiry_hours)).values(status="expired"))
        await db.commit()
        return r.rowcount or 0


async def run_forever(every: int = 300) -> None:
    while True:
        try:
            n = await expire_pending()
            if n:
                log.info("expired %s pending contributions", n)
        except Exception:  # noqa: BLE001  the loop must survive a database blip
            log.exception("scheduler pass failed")
        await asyncio.sleep(every)
