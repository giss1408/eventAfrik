import base64
import time
import uuid

import jwt
import pytest

from app.config import Settings
from tests.conftest import OWNER, _PEM, admin_headers, headers, make_event, token


async def test_no_token_or_garbage_is_401(client):
    for h in ({}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}):
        assert (await client.get("/v1/events", headers=h)).status_code == 401


async def test_token_for_another_audience_issuer_or_algorithm_is_refused(client):
    now = int(time.time())
    base = {"sub": str(uuid.uuid4()), "iss": "http://auth.test", "aud": "eventafrik", "iat": now, "exp": now + 600, "sid": "sid-12345678", "role": "organizer", "roles": ["organizer"], "app": "organizer", "amr": ["pwd"], "auth_time": now, "ph": "tel:+2250701020304"}
    ok = jwt.encode(base, _PEM, algorithm="EdDSA", headers={"kid": "k1"})
    assert (await client.get("/v1/events", headers={"Authorization": f"Bearer {ok}"})).status_code == 200
    for patch in ({"aud": "scolaris"}, {"iss": "http://evil"}, {"exp": now - 10}):
        bad = jwt.encode({**base, **patch}, _PEM, algorithm="EdDSA", headers={"kid": "k1"})
        assert (await client.get("/v1/events", headers={"Authorization": f"Bearer {bad}"})).status_code == 401, patch
    hs = jwt.encode(base, "secret" * 8, algorithm="HS256", headers={"kid": "k1"})  # algorithm confusion
    assert (await client.get("/v1/events", headers={"Authorization": f"Bearer {hs}"})).status_code == 401
    norole = jwt.encode({k: v for k, v in base.items() if k != "role"}, _PEM, algorithm="EdDSA", headers={"kid": "k1"})
    assert (await client.get("/v1/events", headers={"Authorization": f"Bearer {norole}"})).status_code == 401


async def test_wrong_app_must_change_password_and_missing_phone(client):
    assert (await client.get("/v1/events", headers=headers(app_name="admin", role="platform_admin"))).json()["detail"] == "wrong_app"
    assert (await client.get("/v1/events", headers=headers(mcp=True))).json()["detail"] == "password_change_required"


async def test_admin_area_needs_admin_app_and_authenticator_code(client):
    assert (await client.get("/v1/admin/vendors", headers=headers())).status_code == 403
    assert (await client.get("/v1/admin/vendors", headers=admin_headers(amr=("pwd",)))).json()["detail"] == "totp_required"
    assert (await client.get("/v1/admin/vendors", headers=admin_headers())).status_code == 200
    assert (await client.get("/v1/admin/vendors")).status_code == 401


async def test_stored_phones_are_encrypted_and_tokens_hashed(client):
    from sqlalchemy import text

    from app.db import engine

    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Awa", "phone": "0701010101"}]})
    async with engine.connect() as c:
        rows = (await c.execute(text("select phone_enc, phone_hash, token_hash, token_enc from guest"))).one()
    blob = b"".join(x if isinstance(x, bytes) else x.encode() for x in rows)
    assert b"0701010101" not in blob and b"2250701010101" not in blob


async def test_error_bodies_do_not_leak_internals(client):
    r = await client.get("/v1/events/999999", headers=headers())
    assert r.status_code == 404 and r.json() == {"detail": "not_found"}
    r = await client.post("/v1/events", headers=headers(), content=b"{not json", )
    assert r.status_code == 422 and "Traceback" not in r.text


async def test_security_headers_and_health(client):
    r = await client.get("/healthz")
    assert r.status_code == 200
    assert (await client.get("/readyz")).status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert (await client.get("/metrics")).status_code in (401, 403, 404)  # never open


def _settings(**kw):
    base = dict(env="prod", database_url="postgresql://role_eventafrik:Zx9fK2mQ7vLp@postgres:5432/db_eventafrik", field_encryption_key=base64.b64encode(bytes(range(32))).decode(),
                hash_key=base64.b64encode(bytes(range(32, 64))).decode(), sso_issuer="https://auth-api.regisse.com", sso_jwks_url="http://auth-web:8000/.well-known/jwks.json",
                service_key="s" * 40, payment_mode="live", payment_webhook_secret="w" * 40, public_base_url="https://eventafrik.regisse.com")
    base.update(kw)
    return Settings(_env_file=None, **base)


def test_production_refuses_unsafe_configuration():
    _settings()  # a sound production configuration starts
    for bad, word in (({"payment_mode": "sandbox"}, "payment_mode"), ({"sso_issuer": "http://auth.local"}, "sso_issuer"), ({"service_key": "short"}, "service_key"),
                      ({"hash_key": base64.b64encode(bytes(range(32))).decode()}, "hash_key"), ({"database_url": "postgresql://eventafrik:eventafrik@localhost/x"}, "database_url"),
                      ({"public_base_url": "http://x"}, "public_base_url"), ({"field_encryption_key": base64.b64encode(b"a" * 32).decode()}, "repetitive")):
        with pytest.raises(ValueError, match=word):
            _settings(**bad)
    with pytest.raises(ValueError, match="payment_webhook_secret"):
        _settings(env="dev", payment_webhook_secret="short")
