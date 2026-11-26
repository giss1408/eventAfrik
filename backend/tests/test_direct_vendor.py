"""Direct Mobile Money for invoices: the client sends to the vendor's own number, the vendor confirms."""

import time
from urllib.parse import unquote

import pytest

from app.config import get_settings
from tests.conftest import STRANGER, headers
from tests.test_quotes import MARIAM, OTHER, accepted, vendor

W = {"operator": "wave", "number": "0705050505", "holder_name": "Mariam Diallo"}


@pytest.fixture(autouse=True)
def direct_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "payment_mode", "direct")


async def wallet(client, phone=MARIAM, **over) -> dict:
    r = await client.post("/v1/vendor/wallets", headers=headers(phone), json={**W, **over})
    assert r.status_code == 201, r.text
    return r.json()


async def invoice(client) -> str:
    await vendor(client)
    await wallet(client)
    _, token = await accepted(client)
    return token


async def pay(client, token, kind="deposit", **body):
    return await client.post(f"/v1/public/deals/{token}/pay", json={"kind": kind, **body})


async def decide(client, ref, what="confirm", phone=MARIAM):
    return await client.post(f"/v1/vendor/transfers/{ref}/{what}", headers=headers(phone))


async def test_the_vendor_manages_her_number_with_a_fresh_password(client):
    await vendor(client)
    r = await client.post("/v1/vendor/wallets", headers=headers(MARIAM, auth_time=time.time() - 3600), json=W)
    assert r.status_code == 403 and r.json()["detail"] == "step_up_required"
    w = await wallet(client)
    await wallet(client, number="0706060606")
    listed = (await client.get("/v1/vendor/wallets", headers=headers(MARIAM))).json()
    assert [x["number"] for x in listed] == ["+2250706060606"] and listed[0]["id"] != w["id"]
    assert (await client.delete(f"/v1/vendor/wallets/{listed[0]['id']}", headers=headers(MARIAM))).status_code == 204
    assert (await client.get("/v1/vendor/wallets", headers=headers(MARIAM))).json() == []
    assert (await client.get("/v1/vendor/wallets", headers=headers(STRANGER))).status_code == 404


async def test_a_vendor_cannot_touch_another_vendors_number(client):
    await vendor(client)
    await vendor(client, OTHER, name="Fleurs de Cocody")
    w = await wallet(client)
    assert (await client.delete(f"/v1/vendor/wallets/{w['id']}", headers=headers(OTHER))).status_code == 404


async def test_without_a_number_the_client_cannot_pay(client):
    await vendor(client)
    _, token = await accepted(client)
    deal = (await client.get(f"/v1/public/deals/{token}")).json()
    assert deal["invoice"]["can_pay"] is False and deal["invoice"]["operators"] == []
    r = await pay(client, token)
    assert r.status_code == 409 and r.json()["detail"] == "vendor_not_ready"


async def test_pay_declare_confirm(client):
    token = await invoice(client)
    deal = (await client.get(f"/v1/public/deals/{token}")).json()
    assert deal["invoice"]["direct"] is True and deal["invoice"]["needs_phone"] is False and deal["invoice"]["can_pay"] is True and deal["invoice"]["operators"] == ["wave"]
    r = await pay(client, token)
    assert r.status_code == 201, r.text
    ref, amount = r.json()["ref"], r.json()["amount_xof"]
    assert r.json()["direct"] is True and amount == 300_000
    t = (await client.get(f"/v1/public/transfers/{ref}")).json()
    assert t["scope"] == "invoice" and t["to"]["number"] == "+2250705050505" and t["invoice"]["vendor"] == "Traiteur Chez Mariam" and t["amount_xof"] == amount
    assert (await pay(client, token)).json()["ref"] == ref  # asking again does not open a second payment
    assert (await client.post(f"/v1/public/transfers/{ref}/declare", json={"txn_id": "T1"})).json()["status"] == "declared"
    r = await pay(client, token, "balance")
    assert r.status_code == 409 and r.json()["detail"] == "awaiting_confirmation"

    waiting = (await client.get("/v1/me/to-confirm", headers=headers(MARIAM))).json()
    assert waiting[0]["scope"] == "vendor" and waiting[0]["count"] == 1
    item = (await client.get("/v1/vendor/transfers", headers=headers(MARIAM))).json()["items"][0]
    assert item["from_name"] == "Awa Koné" and item["from_phone"] == "+2250709090909" and item["txn_id"] == "T1" and item["invoice_number"].startswith("FA-")
    r = await decide(client, ref)
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    msg = unquote(r.json()["thank_you"]["whatsapp_link"])
    assert msg.startswith("https://wa.me/2250709090909?") and "300 000 FCFA" in msg and f"/d/{token}" in msg
    deal = (await client.get(f"/v1/public/deals/{token}")).json()
    assert deal["invoice"]["paid_xof"] == 300_000 and deal["invoice"]["status"] == "open"
    over = (await client.get("/v1/vendor/overview", headers=headers(MARIAM))).json()
    assert over["direct"] is True and over["collected_online_net_xof"] == 0 and over["collected_direct_xof"] == 300_000  # nothing is held by the platform

    last = (await pay(client, token, "balance")).json()["ref"]
    await client.post(f"/v1/public/transfers/{last}/declare")
    await decide(client, last)
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["status"] == "paid"


async def test_only_that_vendor_confirms_and_can_say_not_received(client):
    token = await invoice(client)
    await vendor(client, OTHER, name="Fleurs de Cocody")
    ref = (await pay(client, token)).json()["ref"]
    await client.post(f"/v1/public/transfers/{ref}/declare")
    assert (await decide(client, ref, phone=OTHER)).status_code == 404
    assert (await decide(client, ref, "not-received")).json()["status"] == "disputed"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["paid_xof"] == 0


async def test_money_above_the_total_is_flagged_not_credited(client):
    token = await invoice(client)
    ref = (await pay(client, token, "balance")).json()["ref"]
    inv = (await client.get("/v1/vendor/invoices", headers=headers(MARIAM))).json()["items"][0]
    await client.post(f"/v1/vendor/invoices/{inv['id']}/payments", headers=headers(MARIAM), json={"amount_xof": 1000})  # cash recorded meanwhile
    await client.post(f"/v1/public/transfers/{ref}/declare")
    r = await decide(client, ref)
    assert r.status_code == 409 and r.json()["detail"] == "exceeds_due"
    assert (await client.get(f"/v1/public/transfers/{ref}")).json()["status"] == "disputed"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["paid_xof"] == 1000


async def test_the_payer_phone_is_asked_when_the_quote_has_none(client):
    await vendor(client)
    await wallet(client)
    _, token = await accepted(client, client_phone=None)
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["needs_phone"] is True
    r = await pay(client, token)
    assert r.status_code == 400 and r.json()["detail"] == "phone_required"
    assert (await pay(client, token, payer_phone="0701010101")).status_code == 201


async def test_a_double_tap_stays_a_direct_payment(client):
    token = await invoice(client)
    send = lambda: client.post(f"/v1/public/deals/{token}/pay", json={"kind": "deposit"}, headers={"idempotency-key": "tap-12345678"})
    first, second = (await send()).json(), (await send()).json()
    assert second["ref"] == first["ref"] and second["direct"] is True  # the second answer must lead to the same payment page
