from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Me, current_me
from app.models import Vendor
from app.schemas import MeIn

router = APIRouter(prefix="/v1", tags=["me"])


@router.get("/me")
async def get_me(m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    vendor = await db.scalar(select(Vendor.slug).where(Vendor.owner_id == m.id))
    return {"id": m.id, "display_name": m.person.display_name, "vendor_slug": vendor}


@router.put("/me")
async def put_me(body: MeIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    m.person.display_name = body.display_name
    db.add(m.person)
    await db.commit()
    return {"id": m.id, "display_name": m.person.display_name}
