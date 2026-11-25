import json
from datetime import date, timedelta

import pytest

from app.config import get_settings
from tests.conftest import WEBHOOK_SECRET, admin_headers, headers, sign

MARIAM = "+2250705050505"
OTHER = "+2250706060606"
V = {"business_name": "Traiteur Chez Mariam", "category": "traiteur", "city": "Abidjan", "description": "Grands volumes", "contact_phone": "0701020304"}


async def vendor(client, phone=MARIAM, verified=True, name="Traiteur Chez Mariam") -> dict:
    v = (await client.post("/v1/vendor/me", headers=headers(phone), json={**V, "business_name": name})).json()
    if verified:
        vid = next(x["id"] for x in (await client.get("/v1/admin/vendors", headers=admin_headers())).json() if x["slug"] == v["slug"])
        assert (await client.post(f"/v1/admin/vendors/{vid}/verify", headers=admin_headers())).status_code == 200
    return v


def body(**over) -> dict:
    return {"client_name": "Awa Koné", "client_phone": "0709090909", "subject": "Buffet mariage du 11 juillet, 200 personnes", "event_date": "2027-07-11", "vat_bps": 0, "deposit_bps": 3000,
            "lines": [{"description": "Buffet ivoirien (par personne)", "quantity": 200, "unit_price_xof": 4500}, {"description": "Service et vaisselle", "quantity": 1, "unit_price_xof": 100000}], **over}


async def sent(client, phone=MARIAM, **over) -> tuple[dict, str]:
    q = (await client.post("/v1/vendor/quotes", headers=headers(phone), json=body(**over))).json()
    r = await client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(phone))
    assert r.status_code == 200, r.text
    return r.json(), r.json()["link"].rsplit("/", 1)[1]


async def accepted(client, phone=MARIAM, **over) -> tuple[dict, str]:
    q, token = await sent(client, phone, **over)
    r = await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Awa Koné"})
    assert r.status_code == 200, r.text
    return q, token


# ---- drafting -------------------------------------------------------------------------------------------------------------------------

async def test_totals_are_computed_by_the_server(client):
    await vendor(client)
    r = await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body(vat_bps=1800, subtotal_xof=1, total_xof=1))  # forged totals are refused, not trusted
    assert r.status_code == 422
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body(vat_bps=1800))).json()
    assert (q["subtotal_xof"], q["vat_xof"], q["total_xof"]) == (1_000_000, 180_000, 1_180_000) and q["deposit_xof"] == 354_000
    assert q["number"] == f"DV-{date.today().year}-0001" and q["status"] == "draft" and "link" not in q and q["client_phone"].endswith("09") and q["client_phone_full"] == "+2250709090909"
    listed = (await client.get("/v1/vendor/quotes", headers=headers(MARIAM))).json()["items"][0]
    assert "client_phone_full" not in listed and "0709090909" not in json.dumps(listed)  # the list only ever shows a masked number


async def test_numbers_follow_each_other_per_vendor_even_after_a_draft_is_deleted(client):
    await vendor(client)
    await vendor(client, OTHER, name="Fleurs de Cocody")
    ids = [(await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json() for _ in range(3)]
    assert [q["number"][-4:] for q in ids] == ["0001", "0002", "0003"]
    assert (await client.delete(f"/v1/vendor/quotes/{ids[1]['id']}", headers=headers(MARIAM))).status_code == 204
    assert (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()["number"].endswith("0004")  # no number is reused
    assert (await client.post("/v1/vendor/quotes", headers=headers(OTHER), json=body())).json()["number"].endswith("0001")  # each vendor counts alone


@pytest.mark.parametrize("patch", [
    {"lines": []}, {"lines": [{"description": "x", "quantity": 1, "unit_price_xof": 10}]}, {"lines": [{"description": "Plat", "quantity": 0, "unit_price_xof": 10}]},
    {"lines": [{"description": "Plat", "quantity": 1, "unit_price_xof": -5}]}, {"lines": [{"description": "Plat", "quantity": 100_000, "unit_price_xof": 1_000_000_000}]},
    {"vat_bps": 500}, {"deposit_bps": 10_001}, {"client_phone": "123"}, {"unknown": 1}, {"lines": [{"description": "Plat", "quantity": 1, "unit_price_xof": 10}] * 51},
])
async def test_hostile_or_silly_quotes_are_refused(client, patch):
    await vendor(client)
    assert (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body(**patch))).status_code == 422


async def test_a_person_without_a_vendor_profile_has_no_quotes(client):
    r = await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())
    assert r.status_code == 404 and r.json()["detail"] == "no_vendor_profile"
    assert (await client.get("/v1/vendor/quotes")).status_code == 401


async def test_draft_can_be_edited_duplicated_and_deleted(client):
    await vendor(client)
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()
    r = await client.put(f"/v1/vendor/quotes/{q['id']}", headers=headers(MARIAM), json=body(lines=[{"description": "Menu simple", "quantity": 10, "unit_price_xof": 3000}]))
    assert r.json()["total_xof"] == 30_000 and len(r.json()["lines"]) == 1
    d = (await client.post(f"/v1/vendor/quotes/{q['id']}/duplicate", headers=headers(MARIAM))).json()
    assert d["number"].endswith("0002") and d["total_xof"] == 30_000 and d["status"] == "draft"
    assert (await client.delete(f"/v1/vendor/quotes/{d['id']}", headers=headers(MARIAM))).status_code == 204
    assert (await client.get(f"/v1/vendor/quotes/{d['id']}", headers=headers(MARIAM))).status_code == 404


# ---- sending --------------------------------------------------------------------------------------------------------------------------

async def test_only_a_verified_vendor_can_send(client):
    await vendor(client, verified=False)
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()  # drafting is allowed
    r = await client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(MARIAM))
    assert r.status_code == 403 and r.json()["detail"] == "vendor_not_verified" and "vérifié" in r.json()["message"]


async def test_sending_gives_a_link_and_a_ready_whatsapp_message_then_locks_the_quote(client):
    await vendor(client)
    q, token = await sent(client)
    assert q["status"] == "sent" and q["link"].startswith("https://eventafrik.test/d/") and q["whatsapp_link"].startswith("https://wa.me/2250709090909?text=") and "Chez Mariam" in q["message"]
    again = (await client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(MARIAM))).json()
    assert again["link"] == q["link"]  # sending twice does not change the link
    assert (await client.put(f"/v1/vendor/quotes/{q['id']}", headers=headers(MARIAM), json=body())).json()["detail"] == "quote_locked"
    assert (await client.delete(f"/v1/vendor/quotes/{q['id']}", headers=headers(MARIAM))).json()["detail"] == "quote_kept"
    w = (await client.post(f"/v1/vendor/quotes/{q['id']}/withdraw", headers=headers(MARIAM))).json()
    assert w["status"] == "draft" and "link" not in w
    assert (await client.get(f"/v1/public/deals/{token}")).status_code == 404  # the old link died with the withdrawal
    assert (await client.put(f"/v1/vendor/quotes/{q['id']}", headers=headers(MARIAM), json=body(subject="Buffet corrigé"))).status_code == 200
    new = (await client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(MARIAM))).json()["link"]
    assert new != q["link"]


async def test_an_expired_validity_blocks_sending(client):
    await vendor(client)
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body(valid_until=(date.today() - timedelta(days=1)).isoformat()))).json()
    assert (await client.post(f"/v1/vendor/quotes/{q['id']}/send", headers=headers(MARIAM))).json()["detail"] == "validity_in_the_past"


async def test_vendors_never_see_each_others_quotes(client):
    await vendor(client)
    await vendor(client, OTHER, name="Fleurs de Cocody")
    q, _ = await sent(client)
    for method, url in (("get", f"/v1/vendor/quotes/{q['id']}"), ("post", f"/v1/vendor/quotes/{q['id']}/send"), ("post", f"/v1/vendor/quotes/{q['id']}/withdraw"), ("post", f"/v1/vendor/quotes/{q['id']}/duplicate"), ("delete", f"/v1/vendor/quotes/{q['id']}")):
        assert (await getattr(client, method)(url, headers=headers(OTHER))).status_code == 404, url
    assert (await client.get("/v1/vendor/quotes", headers=headers(OTHER))).json()["items"] == []


# ---- the client's side ----------------------------------------------------------------------------------------------------------------

async def test_the_client_reads_the_quote_without_an_account_and_sees_no_internals(client):
    await vendor(client)
    q, token = await sent(client, vat_bps=1800)
    d = (await client.get(f"/v1/public/deals/{token}")).json()
    assert d["vendor"]["business_name"] == "Traiteur Chez Mariam" and d["quote"]["total_xof"] == 1_180_000 and d["quote"]["lines"][0]["amount_xof"] == 900_000 and d["can_accept"] is True and d["invoice"] is None
    assert "0709090909" not in json.dumps(d) and "client_phone" not in json.dumps(d) and "id" not in d["quote"]
    for bad in ("short", "x" * 22, "../etc/passwd"):
        assert (await client.get(f"/v1/public/deals/{bad}")).status_code == 404


async def test_a_draft_is_not_reachable_even_with_a_guessed_link(client):
    await vendor(client)
    q = (await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())).json()
    assert "link" not in q and (await client.get("/v1/public/deals/" + "a" * 22)).status_code == 404


async def test_accepting_creates_one_invoice_and_asking_twice_returns_the_same(client):
    await vendor(client)
    q, token = await sent(client)
    a = (await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Awa Koné"})).json()
    assert a["quote"]["status"] == "accepted" and a["invoice"]["number"] == f"FA-{date.today().year}-0001" and a["invoice"]["deposit_xof"] == 300_000 and a["invoice"]["fulfillment"] == "received"
    b = (await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Autre Nom"})).json()
    assert b["invoice"]["number"] == a["invoice"]["number"] and b["quote"]["accepted_name"] == "Awa Koné"  # the first answer stands
    assert (await client.post(f"/v1/public/deals/{token}/decline")).json()["detail"] == "quote_accepted"
    inv = (await client.get("/v1/vendor/invoices", headers=headers(MARIAM))).json()["items"]
    assert len(inv) == 1 and inv[0]["remaining_xof"] == 1_000_000


async def test_declining_closes_the_quote_and_it_can_be_copied(client):
    await vendor(client)
    q, token = await sent(client)
    assert (await client.post(f"/v1/public/deals/{token}/decline")).json()["quote"]["status"] == "declined"
    assert (await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Awa"})).json()["detail"] == "quote_declined"
    assert (await client.get("/v1/vendor/quotes?status=declined", headers=headers(MARIAM))).json()["total"] == 1
    assert (await client.post(f"/v1/vendor/quotes/{q['id']}/duplicate", headers=headers(MARIAM))).status_code == 201


async def test_a_quote_past_its_validity_cannot_be_accepted(client):
    await vendor(client)
    q, token = await sent(client, valid_until=(date.today() + timedelta(days=1)).isoformat())
    from sqlalchemy import text

    from app.db import engine
    async with engine.begin() as c:
        await c.execute(text("update quote set valid_until = current_date - 1"))
    d = (await client.get(f"/v1/public/deals/{token}")).json()
    assert d["quote"]["status"] == "expired" and d["can_accept"] is False
    r = await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Awa"})
    assert r.status_code == 409 and r.json()["detail"] == "quote_expired" and "plus valable" in r.json()["message"]
    assert (await client.get("/v1/vendor/quotes?status=expired", headers=headers(MARIAM))).json()["total"] == 1


async def test_a_suspended_vendor_stops_taking_new_deals(client):
    v = await vendor(client)
    q, token = await sent(client)
    vid = next(x["id"] for x in (await client.get("/v1/admin/vendors?status=verified", headers=admin_headers())).json() if x["slug"] == v["slug"])
    await client.post(f"/v1/admin/vendors/{vid}/suspend", headers=admin_headers())
    assert (await client.post(f"/v1/public/deals/{token}/accept", json={"name": "Awa"})).json()["detail"] == "vendor_unavailable"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["can_accept"] is False


# ---- paying ---------------------------------------------------------------------------------------------------------------------------

async def pay(client, token, kind, key=None):
    h = {"Idempotency-Key": key} if key else {}
    r = await client.post(f"/v1/public/deals/{token}/pay", json={"kind": kind}, headers=h)
    return r


async def settle(client, ref):
    r = await client.post(f"/v1/public/invoice-payments/{ref}/sandbox-settle")
    assert r.status_code == 200, r.text
    return r.json()


async def test_the_server_decides_the_amount_deposit_then_balance_with_commission(client):
    await vendor(client)
    q, token = await accepted(client)
    assert (await client.post(f"/v1/public/deals/{token}/pay", json={"kind": "deposit", "amount_xof": 1})).status_code == 422  # no amount from the client
    d = (await pay(client, token, "deposit")).json()
    assert d["amount_xof"] == 300_000 and d["status"] == "pending"
    inv = (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]
    assert inv["paid_xof"] == 0 and inv["payments"][0]["status"] == "pending"  # pending is not paid
    done = await settle(client, d["ref"])
    assert done["status"] == "succeeded" and done["receipt_number"].startswith("EA-")
    inv = (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]
    assert inv["paid_xof"] == 300_000 and inv["remaining_xof"] == 700_000 and inv["deposit_due_xof"] == 0 and inv["status"] == "open"
    assert (await pay(client, token, "deposit")).json()["detail"] == "deposit_paid"
    b = (await pay(client, token, "balance")).json()
    assert b["amount_xof"] == 700_000
    await settle(client, b["ref"])
    inv = (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]
    assert inv["status"] == "paid" and inv["remaining_xof"] == 0 and inv["can_pay"] is False
    assert (await pay(client, token, "balance")).json()["detail"] == "already_paid"
    me = (await client.get("/v1/vendor/overview", headers=headers(MARIAM))).json()
    assert me["owed_by_clients_xof"] == 0 and me["collected_online_net_xof"] == 1_000_000 - 80_000  # 8 % commission


async def test_paying_before_accepting_is_refused(client):
    await vendor(client)
    q, token = await sent(client)
    assert (await pay(client, token, "deposit")).json()["detail"] == "not_accepted"


async def test_idempotency_key_prevents_a_double_charge(client):
    await vendor(client)
    q, token = await accepted(client)
    a = await pay(client, token, "deposit", "abcdefgh-12345")
    b = await pay(client, token, "deposit", "abcdefgh-12345")
    assert a.json()["ref"] == b.json()["ref"]


async def test_payment_status_and_receipts_are_unguessable(client):
    await vendor(client)
    q, token = await accepted(client)
    p = (await pay(client, token, "deposit")).json()
    assert (await client.get(f"/v1/public/invoice-payments/{p['ref']}")).json()["status"] == "pending"
    assert (await client.get("/v1/public/invoice-payments/AAAAAAAAAAAAAAAA")).status_code == 404


@pytest.fixture
def live(monkeypatch):
    from app.services import payments

    s = get_settings()
    monkeypatch.setattr(s, "payment_mode", "live"); monkeypatch.setattr(s, "payment_provider", "hub2"); monkeypatch.setattr(s, "payment_webhook_secret", WEBHOOK_SECRET)

    class Fake:
        name = "hub2"

        async def charge(self, *, public_ref, amount_xof, donor_phone, **kw):
            return payments.Charge(provider_ref=f"h2_{public_ref}", pay_url="https://pay.example/x")

    monkeypatch.setattr(payments, "get_provider", lambda *a, **k: Fake())


async def hook(client, payload: dict, sig=True):
    raw = json.dumps(payload).encode()
    h = {"Content-Type": "application/json", **({"X-Signature": sign(raw)} if sig else {})}
    return await client.post("/v1/webhooks/payments/hub2", content=raw, headers=h)


async def test_live_invoice_payments_settle_only_by_signed_webhook_once(live, client):
    await vendor(client)
    q, token = await accepted(client)
    p = (await pay(client, token, "deposit")).json()
    assert p["pay_url"] == "https://pay.example/x"
    ev = {"event_id": "e1", "provider_ref": f"h2_{p['ref']}", "status": "succeeded", "amount_xof": 300_000}
    assert (await hook(client, ev, sig=False)).status_code == 401
    assert (await client.post(f"/v1/public/invoice-payments/{p['ref']}/sandbox-settle")).status_code == 404  # no shortcut next to a live provider
    assert (await hook(client, ev)).json()["outcome"] == "applied"
    assert (await hook(client, ev)).json()["outcome"] == "duplicate"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["paid_xof"] == 300_000


async def test_a_wrong_amount_is_disputed_and_credits_nothing(live, client):
    await vendor(client)
    q, token = await accepted(client)
    p = (await pay(client, token, "deposit")).json()
    r = await hook(client, {"event_id": "e1", "provider_ref": f"h2_{p['ref']}", "status": "succeeded", "amount_xof": 1000})
    assert r.json()["outcome"] == "mismatch"
    assert (await client.get(f"/v1/public/invoice-payments/{p['ref']}")).json()["status"] == "disputed"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["paid_xof"] == 0


async def test_money_that_would_overpay_the_invoice_is_disputed(live, client):
    await vendor(client)
    q, token = await accepted(client)
    a = (await pay(client, token, "balance", "key-aaaaaaaa")).json()  # two payments started for the whole amount (a double tap on two phones)
    b = (await pay(client, token, "balance", "key-bbbbbbbb")).json()
    assert (await hook(client, {"event_id": "e1", "provider_ref": f"h2_{a['ref']}", "status": "succeeded", "amount_xof": 1_000_000})).json()["outcome"] == "applied"
    assert (await hook(client, {"event_id": "e2", "provider_ref": f"h2_{b['ref']}", "status": "succeeded", "amount_xof": 1_000_000})).json()["outcome"] == "mismatch"
    inv = (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]
    assert inv["paid_xof"] == 1_000_000 and inv["status"] == "paid"
    assert (await client.get(f"/v1/public/invoice-payments/{b['ref']}")).json()["status"] == "disputed"


async def test_per_address_limit_on_payment_attempts(client):
    await vendor(client)
    q, token = await accepted(client)
    get_settings().contributions_per_ip_hour = 2
    try:
        codes = [(await pay(client, token, "deposit", f"key-{i}-abcdefgh")).status_code for i in range(4)]
    finally:
        get_settings().contributions_per_ip_hour = 10
    assert codes == [201, 201, 400, 400]


# ---- following the order, cash, isolation ---------------------------------------------------------------------------------------------

async def test_the_vendor_moves_the_order_forward_only_and_the_client_sees_it(client):
    await vendor(client)
    q, token = await accepted(client)
    iid = (await client.get("/v1/vendor/invoices", headers=headers(MARIAM))).json()["items"][0]["id"]
    assert (await client.post(f"/v1/vendor/invoices/{iid}/fulfillment", headers=headers(MARIAM), json={"status": "preparing"})).json()["fulfillment"] == "preparing"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["fulfillment"] == "preparing"
    assert (await client.post(f"/v1/vendor/invoices/{iid}/fulfillment", headers=headers(MARIAM), json={"status": "preparing"})).json()["detail"] == "progress_forward_only"
    assert (await client.post(f"/v1/vendor/invoices/{iid}/fulfillment", headers=headers(MARIAM), json={"status": "delivered"})).json()["fulfillment"] == "delivered"
    assert (await client.post(f"/v1/vendor/invoices/{iid}/fulfillment", headers=headers(MARIAM), json={"status": "received"})).status_code == 422


async def test_cash_recorded_by_the_vendor_counts_without_commission_and_cannot_exceed_the_balance(client):
    await vendor(client)
    q, token = await accepted(client)
    iid = (await client.get("/v1/vendor/invoices", headers=headers(MARIAM))).json()["items"][0]["id"]
    r = await client.post(f"/v1/vendor/invoices/{iid}/payments", headers=headers(MARIAM), json={"amount_xof": 400_000, "kind": "deposit", "note": "Espèces à la remise des clés"})
    assert r.status_code == 201 and r.json()["paid_xof"] == 400_000 and r.json()["payments"][0]["online"] is False and r.json()["payments"][0]["fee_xof"] == 0
    assert (await client.post(f"/v1/vendor/invoices/{iid}/payments", headers=headers(MARIAM), json={"amount_xof": 700_000})).json()["detail"] == "exceeds_due"
    assert (await client.get(f"/v1/public/deals/{token}")).json()["invoice"]["deposit_due_xof"] == 0  # the deposit is covered
    done = await client.post(f"/v1/vendor/invoices/{iid}/payments", headers=headers(MARIAM), json={"amount_xof": 600_000})
    assert done.json()["status"] == "paid"
    assert (await client.get("/v1/vendor/overview", headers=headers(MARIAM))).json()["collected_online_net_xof"] == 0  # nothing went through the platform


async def test_invoices_belong_to_their_vendor_only(client):
    await vendor(client)
    await vendor(client, OTHER, name="Fleurs de Cocody")
    q, token = await accepted(client)
    iid = (await client.get("/v1/vendor/invoices", headers=headers(MARIAM))).json()["items"][0]["id"]
    for method, url, js in (("get", f"/v1/vendor/invoices/{iid}", None), ("post", f"/v1/vendor/invoices/{iid}/fulfillment", {"status": "preparing"}), ("post", f"/v1/vendor/invoices/{iid}/payments", {"amount_xof": 1000})):
        r = await getattr(client, method)(url, headers=headers(OTHER), **({"json": js} if js else {}))
        assert r.status_code == 404, url
    assert (await client.get("/v1/vendor/invoices", headers=headers(OTHER))).json()["items"] == []


async def test_overview_counts_what_needs_attention(client):
    await vendor(client)
    await client.post("/v1/vendor/quotes", headers=headers(MARIAM), json=body())
    await sent(client)
    await accepted(client)
    o = (await client.get("/v1/vendor/overview", headers=headers(MARIAM))).json()
    assert (o["drafts"], o["awaiting_answer"], o["open_invoices"], o["owed_by_clients_xof"]) == (1, 1, 1, 1_000_000) and o["verified"] is True
