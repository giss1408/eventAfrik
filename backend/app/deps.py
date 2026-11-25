"""Who is calling: a verified `auth` token mapped to a Person (organizer app) or to the platform team (admin app, authenticator code)."""

import uuid
from dataclasses import dataclass
from functools import lru_cache

import httpx
from anyio import to_thread
from fastapi import Depends, Header
from regisse_kit.sso import Principal, SsoError, SsoVerifier
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.errors import Forbidden, Unauthorized
from app.models import Person
from app.security import phone_hash
from app.services import auth_client


@lru_cache
def verifier() -> SsoVerifier:
    s = get_settings()
    return SsoVerifier(issuer=s.sso_issuer, audience=s.sso_audience, jwks_fetch=lambda: httpx.get(s.sso_jwks_url, timeout=5).raise_for_status().json())


def reset_verifier() -> None:
    verifier.cache_clear()


async def _principal(authorization: str | None) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("missing_token")
    try:
        p = await to_thread.run_sync(verifier().verify, authorization[7:].strip())
    except (SsoError, httpx.HTTPError, ValueError):
        raise Unauthorized("invalid_token") from None
    if p.must_change_password:
        raise Forbidden("password_change_required")
    return p


async def _require_live_step_up(p: Principal) -> None:
    """Money actions: the password was re-proved a few minutes ago AND the auth session is still alive (a stolen token alone is not enough)."""
    try:
        p.require_step_up(get_settings().step_up_seconds, amr="pwd")
    except SsoError:
        raise Forbidden("step_up_required") from None
    if not await auth_client.session_active(p.sid):
        raise Forbidden("session_ended")


@dataclass
class Me:
    person: Person
    principal: Principal

    @property
    def id(self) -> int:
        return self.person.id

    async def require_recent_password(self) -> None:
        await _require_live_step_up(self.principal)


async def current_me(authorization: str | None = Header(default=None), db: AsyncSession = Depends(get_session)) -> Me:
    p = await _principal(authorization)
    if p.app != "organizer" or p.role != "organizer":
        raise Forbidden("wrong_app")
    try:
        uid = uuid.UUID(p.sub)
    except ValueError:
        raise Unauthorized("invalid_token") from None
    if not p.phone_key.startswith("tel:+"):
        raise Forbidden("no_phone")
    # First use opens the profile. ON CONFLICT: two parallel first requests must not fail.
    await db.execute(insert(Person).values(auth_user_id=uid, phone_hash=phone_hash(p.phone_key[4:])).on_conflict_do_nothing(index_elements=["auth_user_id"]))
    person = await db.scalar(select(Person).where(Person.auth_user_id == uid))
    await db.commit()
    return Me(person=person, principal=p)


@dataclass
class AdminMe:
    """The eventAfrik team: signed in at auth in the `admin` app, with her authenticator code. Not a member of any event."""

    principal: Principal

    @property
    def id(self) -> str:
        return self.principal.sub

    async def require_recent_password(self) -> None:
        await _require_live_step_up(self.principal)


async def current_admin(authorization: str | None = Header(default=None)) -> AdminMe:
    p = await _principal(authorization)
    if p.app != get_settings().admin_audience_app or p.role != "platform_admin":
        raise Forbidden("not_platform_admin")
    if "totp" not in p.amr:  # the authenticator code is part of this role's sign-in; a token without it is refused
        raise Forbidden("totp_required")
    return AdminMe(principal=p)
