"""What eventAfrik charges in direct mode: families per event, vendors per month, paid to eventAfrik's own number and confirmed by the team."""

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest
from sqlalchemy import text

from app.config import get_settings
from app.db import engine
from tests.conftest import OWNER, STRANGER, admin_headers, headers, make_event
from tests.test_quotes import MARIAM, body, vendor

OURS = {"operator": "wave", "number": "0708080808", "holder_name": "eventAfrik SARL"}


async def set_prices(client, event: int = 5_000, vendor_month: int = 10_000) -> dict:
    r = await client.put("/v1/admin/prices", headers=admin_headers(), json={"event_fee_xof": event, "vendor_monthly_fee_xof": vendor_month})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
async def direct_mode(monkeypatch, client, _clean):
    monkeypatch.setattr(get_settings(), "payment_mode", "direct")
    await set_prices(client)


async def platform_wallet(client) -> None:
    r = await client.post("/v1/admin/wallets", headers=admin_headers(), json=OURS)
    assert r.status_code == 201, r.text


async def draft(client, kind="wedding") -> dict:
    e = await make_event(client, kind, publish=False, starts_on="2027-07-11")
    return e


async def publish(client, e):
    return await client.post(f"/v1/events/{e['id']}/publish", headers=headers(OWNER))


async def team_confirms(client, ref, what="confirm"):
    return await client.post(f"/v1/admin/fees/{ref}/{what}", headers=admin_headers())


async def test_only_the_team_sets_our_number(client):
    assert (await client.post("/v1/admin/wallets", headers=headers(OWNER), json=OURS)).status_code == 403
    r = await client.post("/v1/admin/wallets", headers=admin_headers(auth_time=time.time() - 3600), json=OURS)
    assert r.status_code == 403
    await platform_wallet(client)
    listed = (await client.get("/v1/admin/wallets", headers=admin_headers())).json()
    assert [w["number"] for w in listed] == ["+2250708080808"]
    assert (await client.delete(f"/v1/admin/wallets/{listed[0]['id']}", headers=admin_headers())).status_code == 204


async def test_an_event_is_published_once_its_fee_is_confirmed(client):
    await platform_wallet(client)
    e = await draft(client)
    r = await publish(client, e)
    assert r.status_code == 409 and r.json()["detail"] == "event_fee_due"
    st = (await client.get(f"/v1/fees/events/{e['id']}", headers=headers(OWNER))).json()
    assert st["due"] is True and st["amount_xof"] == 5_000 and st["fee"] is None and st["operators"] == ["wave"]

    r = await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={"operator": "wave"})
    assert r.status_code == 201, r.text
    fee = r.json()
    assert fee["to"] == {"number": "+2250708080808", "holder": "eventAfrik SARL"} and fee["amount_xof"] == 5_000 and fee["reference"].startswith("EA-")
    again = (await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})).json()
    assert again["ref"] == fee["ref"]  # one open fee at a time
    assert (await client.get(f"/v1/public/transfers/{fee['ref']}")).status_code == 404  # never public

    r = await client.post(f"/v1/fees/{fee['ref']}/declare", headers=headers(OWNER), json={"txn_id": "F1"})
    assert r.json()["status"] == "declared"
    assert (await publish(client, e)).status_code == 409  # declared is not paid

    waiting = (await client.get("/v1/admin/fees", headers=admin_headers())).json()
    assert waiting[0]["ref"] == fee["ref"] and waiting[0]["txn_id"] == "F1" and waiting[0]["from_phone"] == OWNER
    stale = await client.post(f"/v1/admin/fees/{fee['ref']}/confirm", headers=admin_headers(auth_time=time.time() - 3600))
    assert stale.status_code == 403
    r = await team_confirms(client, fee["ref"])
    assert r.status_code == 200 and "wa.me/2250701020304" in r.json()["thank_you"]["whatsapp_link"] and "5 000 FCFA" in unquote(r.json()["thank_you"]["whatsapp_link"])
    assert (await client.get(f"/v1/fees/{fee['ref']}", headers=headers(OWNER))).json()["status"] == "succeeded"
    st = (await client.get(f"/v1/fees/events/{e['id']}", headers=headers(OWNER))).json()
    assert st["due"] is False
    assert (await publish(client, e)).status_code == 200
    assert (await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})).status_code == 409  # nothing left to pay


async def test_a_fee_belongs_to_its_payer(client):
    await platform_wallet(client)
    e = await draft(client)
    ref = (await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})).json()["ref"]
    assert (await client.get(f"/v1/fees/{ref}", headers=headers(STRANGER))).status_code == 404
    assert (await client.post(f"/v1/fees/{ref}/declare", headers=headers(STRANGER))).status_code == 404
    assert (await client.get(f"/v1/fees/events/{e['id']}", headers=headers(STRANGER))).status_code == 404


async def test_not_received(client):
    await platform_wallet(client)
    e = await draft(client)
    ref = (await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})).json()["ref"]
    await client.post(f"/v1/fees/{ref}/declare", headers=headers(OWNER))
    assert (await team_confirms(client, ref, "not-received")).json()["status"] == "disputed"
    assert (await publish(client, e)).status_code == 409


async def test_funerals_are_free(client):
    e = await draft(client, "funeral")
    assert (await publish(client, e)).status_code == 200
    assert (await client.get(f"/v1/fees/events/{e['id']}", headers=headers(OWNER))).json()["due"] is False


async def test_nothing_is_charged_when_the_price_is_zero_or_outside_direct_mode(client, monkeypatch):
    await set_prices(client, event=0)
    assert (await publish(client, await draft(client))).status_code == 200
    await set_prices(client)
    monkeypatch.setattr(get_settings(), "payment_mode", "sandbox")
    assert (await publish(client, await draft(client))).status_code == 200


async def test_without_our_number_the_fee_cannot_be_started(client):
    e = await draft(client)
    r = await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})
    assert r.status_code == 409 and r.json()["detail"] == "platform_not_ready"


async def test_a_vendor_sends_quotes_while_her_month_is_paid_and_renewals_add_up(client):
    await platform_wallet(client)
    await vendor(client)
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()
    send = lambda: client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(MARIAM))
    r = await send()
    assert r.status_code == 409 and r.json()["detail"] == "subscription_due"

    async def month() -> dict:
        ref = (await client.post("/v1/fees/vendor", headers=headers(MARIAM), json={})).json()["ref"]
        await client.post(f"/v1/fees/{ref}/declare", headers=headers(MARIAM))
        assert (await team_confirms(client, ref)).status_code == 200
        return (await client.get("/v1/fees/vendor", headers=headers(MARIAM))).json()

    first = datetime.fromisoformat((await month())["paid_until"])
    assert timedelta(days=29) < first - datetime.now(timezone.utc) <= timedelta(days=30)
    assert (await send()).status_code == 200
    second = datetime.fromisoformat((await month())["paid_until"])
    assert second - first == timedelta(days=30)  # paying early loses nothing

    async with engine.begin() as c:
        await c.execute(text("update platform_fee set covers_until = now() - interval '1 day'"))
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()
    assert (await send()).status_code == 409
    st = (await client.get("/v1/fees/vendor", headers=headers(MARIAM))).json()
    assert st["due"] is True and st["amount_xof"] == 10_000


# ---- the team sets the prices ------------------------------------------------------------------------------------------------------------

async def test_everything_is_free_until_the_team_sets_a_price(client):
    async with engine.begin() as c:
        await c.execute(text("delete from platform_price"))
    r = await client.get("/v1/admin/prices", headers=admin_headers())
    assert r.status_code == 200 and (r.json()["event_fee_xof"], r.json()["vendor_monthly_fee_xof"], r.json()["updated_at"]) == (0, 0, None)
    assert (await publish(client, await draft(client))).status_code == 200


async def test_only_the_team_with_a_fresh_proof_changes_prices(client):
    new = {"event_fee_xof": 1, "vendor_monthly_fee_xof": 1}
    assert (await client.get("/v1/admin/prices", headers=headers(OWNER))).status_code == 403
    assert (await client.put("/v1/admin/prices", headers=headers(OWNER), json=new)).status_code == 403
    assert (await client.put("/v1/admin/prices", headers=admin_headers(amr=("pwd",)), json=new)).status_code == 403  # no authenticator code
    r = await client.put("/v1/admin/prices", headers=admin_headers(auth_time=time.time() - 3600), json=new)
    assert r.status_code == 403 and r.json()["detail"] == "step_up_required"
    assert (await client.get("/v1/admin/prices", headers=admin_headers())).json()["event_fee_xof"] == 5_000


@pytest.mark.parametrize("bad", [{"event_fee_xof": -1, "vendor_monthly_fee_xof": 0}, {"event_fee_xof": 0, "vendor_monthly_fee_xof": 10_000_001}, {"event_fee_xof": 5000}, {"event_fee_xof": 1.5, "vendor_monthly_fee_xof": 0}])
async def test_silly_prices_are_refused(client, bad):
    assert (await client.put("/v1/admin/prices", headers=admin_headers(), json=bad)).status_code == 422


async def test_a_price_change_is_audited_and_applies_to_unpaid_fees_only(client):
    await platform_wallet(client)
    waiting, declared = await draft(client), await draft(client)
    start = lambda e: client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})
    await start(waiting)
    ref = (await start(declared)).json()["ref"]
    await client.post(f"/v1/fees/{ref}/declare", headers=headers(OWNER))
    out = await set_prices(client, event=7_500)
    assert out["event_fee_xof"] == 7_500 and out["updated_at"]
    assert (await start(waiting)).json()["amount_xof"] == 7_500  # not paid yet: today's price
    assert (await start(declared)).json()["amount_xof"] == 5_000  # already sent: what she was asked to send
    async with engine.connect() as c:
        detail = (await c.execute(text("select detail from audit_log where action = 'prices.changed' order by id desc limit 1"))).scalar_one()
    assert detail == {"event_fee_xof": [5_000, 7_500], "vendor_monthly_fee_xof": [10_000, 10_000]}


async def test_confirmed_payments_come_with_their_thank_you_newest_first(client):
    await platform_wallet(client)
    refs = []
    for _ in range(2):
        e = await draft(client)
        ref = (await client.post(f"/v1/fees/events/{e['id']}", headers=headers(OWNER), json={})).json()["ref"]
        await client.post(f"/v1/fees/{ref}/declare", headers=headers(OWNER))
        await team_confirms(client, ref)
        refs.append(ref)
    done = (await client.get("/v1/admin/fees?status=succeeded", headers=admin_headers())).json()
    assert [f["ref"] for f in done] == refs[::-1] and "wa.me/2250701020304" in done[0]["thank_you"]["whatsapp_link"]
    assert all("thank_you" not in f for f in (await client.get("/v1/admin/fees", headers=admin_headers())).json())
