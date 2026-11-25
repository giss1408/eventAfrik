"""The one call this product makes back to the platform `auth` service: is a session still alive. Fails closed. Never logs a key or a phone."""

import httpx

from app.config import get_settings


async def session_active(sid: str) -> bool:
    """Money actions need a live session: an unreachable auth means NO."""
    s = get_settings()
    if not s.auth_url or not s.service_key:
        return False
    try:
        async with httpx.AsyncClient(base_url=s.auth_url, headers={"X-Service-Key": s.service_key}, timeout=8) as c:
            r = await c.post("/v1/sessions/check", json={"sid": sid})
        return r.status_code == 200 and bool(r.json().get("active"))
    except httpx.HTTPError:
        return False
