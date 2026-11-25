"""Event access. A person reaches an event only through a committee seat; everything else answers 404 (existence is not revealed)."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import Me
from app.errors import Forbidden, NotFound
from app.models import Event, EventMember

READ = ("owner", "lead", "treasurer", "member")
EDIT = ("owner", "lead")
GUESTS = ("owner", "lead", "member")
MONEY_VIEW = ("owner", "lead", "treasurer")


@dataclass
class Access:
    event: Event
    member: EventMember


async def member_of(db: AsyncSession, me: Me, event_id: int) -> EventMember | None:
    """Her seat on this event: linked to her account, or invited with the phone number of her account (linked on the spot)."""
    rows = (await db.scalars(select(EventMember).where(EventMember.event_id == event_id, EventMember.status != "removed"))).all()
    for m in rows:
        if m.person_id == me.id:
            return m
    for m in rows:
        if m.person_id is None and m.phone_hash == me.person.phone_hash:
            m.person_id, m.status = me.id, "active"
            await db.flush()
            return m
    return None


async def load(db: AsyncSession, me: Me, event_id: int, roles: tuple[str, ...] = READ, *, for_update: bool = False) -> Access:
    q = select(Event).where(Event.id == event_id)
    if for_update:
        q = q.with_for_update()
    event = await db.scalar(q)
    member = await member_of(db, me, event_id) if event else None
    if event is None or member is None:
        raise NotFound()
    if member.role not in roles:
        raise Forbidden("forbidden_role")
    return Access(event=event, member=member)
