import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from collections.abc import AsyncIterator

os.environ.update({
    "EVA_ENV": "test",
    "EVA_SCHEDULER": "false",
    "EVA_DATABASE_URL": "postgresql+asyncpg://eventafrik:eventafrik@localhost:5441/eventafrik_test",
    "EVA_FIELD_ENCRYPTION_KEY": base64.b64encode(b"e" * 32).decode(),
    "EVA_HASH_KEY": base64.b64encode(b"h" * 32).decode(),
    "EVA_SSO_ISSUER": "http://auth.test",
    "EVA_METRICS_TOKEN": "t" * 40,
    "EVA_PUBLIC_BASE_URL": "https://eventafrik.test",
    "EVA_USSD_SECRET": "u" * 32,
})

import asyncpg  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from regisse_kit.sso import SsoVerifier  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import deps  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import auth_client  # noqa: E402

_KEY = Ed25519PrivateKey.generate()
_PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
_X = base64.urlsafe_b64encode(_KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()
JWKS = {"keys": [{"kty": "OKP", "crv": "Ed25519", "kid": "k1", "x": _X}]}
WEBHOOK_SECRET = "w" * 40


def token(*, phone: str = "+2250701020304", user: uuid.UUID | None = None, app_name: str = "organizer", role: str = "organizer", amr=("pwd",), auth_time: float | None = None, mcp: bool = False, sid: str = "sid-12345678") -> str:
    now = int(time.time())
    claims = {"sub": str(user or uuid.uuid5(uuid.NAMESPACE_URL, phone)), "iss": "http://auth.test", "aud": "eventafrik", "iat": now, "exp": now + 600, "sid": sid, "role": role, "roles": [role],
              "app": app_name, "amr": list(amr), "auth_time": int(auth_time if auth_time is not None else now), "ph": "tel:" + phone, "mcp": mcp}
    return jwt.encode(claims, _PEM, algorithm="EdDSA", headers={"kid": "k1"})


def headers(phone: str = "+2250701020304", **kw) -> dict:
    return {"Authorization": f"Bearer {token(phone=phone, **kw)}"}


def admin_headers(**kw) -> dict:
    return {"Authorization": f"Bearer {token(phone='+2250799999999', app_name='admin', role='platform_admin', amr=kw.pop('amr', ('pwd', 'totp')), **kw)}"}


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture(scope="session", autouse=True)
def _create_test_db() -> None:
    import asyncio

    async def setup() -> None:
        conn = await asyncpg.connect("postgresql://eventafrik:eventafrik@localhost:5441/eventafrik")
        await conn.execute("DROP DATABASE IF EXISTS eventafrik_test WITH (FORCE)")
        await conn.execute("CREATE DATABASE eventafrik_test")
        await conn.close()
        async with engine.begin() as c:
            await c.run_sync(Base.metadata.create_all)

    asyncio.run(setup())


@pytest.fixture(autouse=True)
async def _clean(monkeypatch) -> AsyncIterator[None]:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with engine.begin() as c:
        await c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    deps.verifier.cache_clear()
    monkeypatch.setattr(deps, "verifier", lambda: SsoVerifier(issuer="http://auth.test", audience="eventafrik", jwks_fetch=lambda: JWKS))
    state = {"alive": True}

    async def alive(sid: str) -> bool:
        return state["alive"]

    monkeypatch.setattr(auth_client, "session_active", alive)
    pytest.session_state = state
    yield


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ---- builders -------------------------------------------------------------------------------------------------------------------------

OWNER = "+2250701020304"
LEAD = "+2250702000001"
TREAS = "+2250702000002"
MEMBER = "+2250702000003"
STRANGER = "+2250709999001"


async def make_event(client, kind: str = "wedding", phone: str = OWNER, publish: bool = True, **extra) -> dict:
    r = await client.post("/v1/events", headers=headers(phone), json={"kind": kind, "title": "Mariage Awa et Yao" if kind != "funeral" else "Hommage à Papa N'Guessan", "host_names": "Awa & Yao", "city": "Abidjan", **extra})
    assert r.status_code == 201, r.text
    e = r.json()
    if publish:
        r = await client.post(f"/v1/events/{e['id']}/sessions", headers=headers(phone), json={"label": "Cérémonie", "starts_at": "2027-07-12T15:00:00+00:00", "lat": 5.35, "lng": -4.0})
        assert r.status_code == 201, r.text
        r = await client.post(f"/v1/events/{e['id']}/publish", headers=headers(phone))
        assert r.status_code == 200, r.text
        e = r.json()
    return e


async def pay(client, slug: str, amount: int = 10_000, **extra) -> dict:
    r = await client.post(f"/v1/public/events/{slug}/contributions", json={"amount_xof": amount, **extra})
    assert r.status_code == 201, r.text
    ref = r.json()["ref"]
    r = await client.post(f"/v1/public/contributions/{ref}/sandbox-settle")
    assert r.status_code == 200, r.text
    return r.json()


async def committee(client, event_id: int, funeral: bool = True) -> None:
    """Seat the lead and treasurer, and make each sign in once so the seat becomes theirs."""
    for phone, role, name in ((LEAD, "lead", "Chef de famille"), (TREAS, "treasurer", "Trésorier")):
        r = await client.post(f"/v1/events/{event_id}/members", headers=headers(OWNER), json={"phone": phone, "display_name": name, "role": role})
        assert r.status_code == 201, r.text
        assert (await client.get(f"/v1/events/{event_id}", headers=headers(phone))).status_code == 200
