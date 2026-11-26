"""Direct mobile money: the money goes wallet to wallet, the payer declares it, the RECIPIENT confirms it."""

import base64
import time
from datetime import timedelta
from urllib.parse import unquote

import pytest
from sqlalchemy import text

from app.config import get_settings
from app.db import engine
from app.services import scheduler
from tests.conftest import LEAD, MEMBER, OWNER, STRANGER, TREAS, admin_headers, committee, headers, make_event

DONOR = "+2250707111111"
WAVE = {"operator": "wave", "number": "0701020304", "holder_name": "Awa Koné"}


@pytest.fixture(autouse=True)
def direct_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "payment_mode", "direct")


async def wallet(client, event_id: int, phone: str = OWNER, **over) -> dict:
    r = await client.post(f"/v1/events/{event_id}/wallets", headers=headers(phone), json={**WAVE, **over})
    assert r.status_code == 201, r.text
    return r.json()


async def give(client, slug: str, amount: int = 10_000, **over) -> dict:
    r = await client.post(f"/v1/public/events/{slug}/contributions", json={"amount_xof": amount, "donor_phone": DONOR, "donor_name": "Koffi", "anonymous": False, "operator": "wave", **over})
    assert r.status_code == 201, r.text
    return r.json()


async def ready(client, kind: str = "wedding") -> dict:
    e = await make_event(client, kind)
    if kind == "funeral":
        await committee(client, e["id"])
        w = await wallet(client, e["id"], TREAS)
        assert (await client.post(f"/v1/events/{e['id']}/wallets/{w['id']}/approve", headers=headers(LEAD))).status_code == 200
    else:
        await wallet(client, e["id"])
    return e


async def decide(client, event_id: int, ref: str, what: str = "confirm", phone: str = OWNER):
    return await client.post(f"/v1/events/{event_id}/transfers/{ref}/{what}", headers=headers(phone))


async def declare(client, ref: str, **body):
    return await client.post(f"/v1/public/transfers/{ref}/declare", json=body)


# ---- the receiving number -------------------------------------------------------------------------------------------------------------

async def test_the_page_offers_payment_only_once_a_receiving_number_exists(client):
    e = await make_event(client)
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["cagnotte"]["enabled"] is False and page["payment_options"]["direct"] is True and page["payment_options"]["operators"] == [] and page["ussd"] is None
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 5000, "donor_phone": DONOR})
    assert r.status_code == 409 and r.json()["detail"] == "cagnotte_not_ready"
    await wallet(client, e["id"])
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["cagnotte"]["enabled"] is True and page["payment_options"]["operators"] == ["wave"] and page["payment_options"]["card"] is False
    assert "0701020304" not in str(page)  # the number is only shown to someone who starts a payment


async def test_only_the_organizer_with_a_fresh_password_sets_the_receiving_number(client):
    e = await make_event(client)
    await committee(client, e["id"], funeral=False)
    url = f"/v1/events/{e['id']}/wallets"
    assert (await client.post(url, headers=headers(TREAS), json=WAVE)).status_code == 403
    assert (await client.post(url, headers=headers(STRANGER), json=WAVE)).status_code == 404
    r = await client.post(url, headers=headers(OWNER, auth_time=time.time() - 3600), json=WAVE)
    assert r.status_code == 403 and r.json()["detail"] == "step_up_required"
    assert (await client.post(url, headers=headers(OWNER), json={**WAVE, "number": "123"})).status_code == 422
    w = await wallet(client, e["id"])
    assert w["status"] == "active" and w["number"] == "+2250701020304" and w["mine"] is True
    async with engine.connect() as c:
        assert "0701020304" not in str((await c.execute(text("select * from wallet"))).all()) and "0701020304" not in str((await c.execute(text("select * from audit_log"))).all())


async def test_a_funeral_number_needs_the_second_signature(client):
    e = await make_event(client, "funeral")
    await committee(client, e["id"])
    assert (await client.post(f"/v1/events/{e['id']}/wallets", headers=headers(OWNER), json=WAVE)).status_code == 403
    w = await wallet(client, e["id"], TREAS)
    assert w["status"] == "proposed"
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["cagnotte"]["enabled"] is False
    url = f"/v1/events/{e['id']}/wallets/{w['id']}/approve"
    assert (await client.post(url, headers=headers(TREAS))).status_code == 403  # not her own proposal
    r = await client.post(url, headers=headers(LEAD))
    assert r.status_code == 200 and r.json()["status"] == "active"


async def test_changing_the_number_keeps_pending_payments_on_the_old_one(client):
    e = await ready(client)
    first = await give(client, e["slug"])
    await wallet(client, e["id"], number="0705050505")
    second = await give(client, e["slug"])
    assert (await client.get(f"/v1/public/transfers/{first['ref']}")).json()["to"]["number"] == "+2250701020304"
    assert (await client.get(f"/v1/public/transfers/{second['ref']}")).json()["to"]["number"] == "+2250705050505"
    listed = (await client.get(f"/v1/events/{e['id']}/wallets", headers=headers(OWNER))).json()
    assert [w["number"] for w in listed] == ["+2250705050505"]


async def test_a_removed_number_takes_no_new_payment(client):
    e = await make_event(client)
    w = await wallet(client, e["id"])
    assert (await client.delete(f"/v1/events/{e['id']}/wallets/{w['id']}", headers=headers(OWNER))).status_code == 204
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 5000, "donor_phone": DONOR})
    assert r.status_code == 409


# ---- paying ---------------------------------------------------------------------------------------------------------------------------

async def test_the_payer_gets_number_amount_and_reference(client):
    e = await ready(client)
    c = await give(client, e["slug"], 15_000)
    assert c["status"] == "pending" and c["direct"] is True
    t = (await client.get(f"/v1/public/transfers/{c['ref']}")).json()
    assert t["amount_xof"] == 15_000 and t["operator"] == "wave" and t["reference"] == f"EA-{c['ref'][:8]}"
    assert t["to"] == {"number": "+2250701020304", "holder": "Awa Koné"} and t["dial"] is None and t["status"] == "pending"


async def test_ussd_menu_code_for_the_operators_that_have_one(client):
    e = await make_event(client)
    await wallet(client, e["id"], operator="orange")
    c = await give(client, e["slug"], operator="orange")
    assert (await client.get(f"/v1/public/transfers/{c['ref']}")).json()["dial"] == "#144#"


async def test_phone_and_a_known_operator_are_required(client):
    e = await ready(client)
    url = f"/v1/public/events/{e['slug']}/contributions"
    r = await client.post(url, json={"amount_xof": 5000})
    assert r.status_code == 400 and r.json()["detail"] == "phone_required"
    r = await client.post(url, json={"amount_xof": 5000, "donor_phone": DONOR, "operator": "mtn"})
    assert r.status_code == 400 and r.json()["detail"] == "operator_unavailable"
    r = await client.post(url, json={"amount_xof": 5000, "donor_phone": DONOR})  # one number only: no need to choose
    assert r.status_code == 201
    await wallet(client, e["id"], operator="mtn")
    r = await client.post(url, json={"amount_xof": 5000, "donor_phone": DONOR})
    assert r.status_code == 400 and r.json()["detail"] == "operator_required"


async def test_declaring_does_not_count_as_money(client):
    e = await ready(client)
    c = await give(client, e["slug"])
    r = await declare(client, c["ref"], txn_id="TX123456")
    assert r.status_code == 200 and r.json()["status"] == "declared" and r.json()["txn_id"] == "TX123456"
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json().get("receipt") is None
    b = (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers(OWNER))).json()
    assert b["contributions"] == 0 and b["direct_xof"] == 0
    assert (await declare(client, c["ref"])).json()["txn_id"] == "TX123456"  # asking again keeps what she typed
    assert (await declare(client, c["ref"], txn_id="x" * 60)).status_code == 422


async def test_a_declared_payment_never_expires_and_a_late_one_can_still_be_declared(client):
    e = await ready(client)
    a, b = await give(client, e["slug"]), await give(client, e["slug"])
    await declare(client, a["ref"])
    async with engine.begin() as con:
        await con.execute(text("update contribution set created_at = now() - interval '3 days'"))
    assert await scheduler.expire_pending() == 1
    assert (await client.get(f"/v1/public/transfers/{a['ref']}")).json()["status"] == "declared"
    assert (await declare(client, b["ref"])).json()["status"] == "declared"


# ---- the recipient decides ------------------------------------------------------------------------------------------------------------

async def test_the_recipient_sees_what_to_check_and_confirms(client):
    e = await ready(client)
    c = await give(client, e["slug"], 20_000)
    await declare(client, c["ref"], txn_id="TX999")
    waiting = (await client.get("/v1/me/to-confirm", headers=headers(OWNER))).json()
    assert waiting == [{"scope": "event", "id": e["id"], "title": e["title"], "count": 1}]
    item = (await client.get(f"/v1/events/{e['id']}/transfers", headers=headers(OWNER))).json()["items"][0]
    assert item["from_name"] == "Koffi" and item["from_phone"] == DONOR and item["amount_xof"] == 20_000 and item["txn_id"] == "TX999" and item["mine"] is True and item["duplicate_txn"] is False

    r = await decide(client, e["id"], c["ref"])
    assert r.status_code == 200 and r.json()["status"] == "succeeded"
    link = unquote(r.json()["thank_you"]["whatsapp_link"])
    assert link.startswith("https://wa.me/2250707111111?") and "Koffi" in link and "20 000 FCFA" in link and f"https://eventafrik.test/r/{c['ref']}" in link
    seen = (await client.get(f"/v1/public/contributions/{c['ref']}")).json()
    assert seen["status"] == "succeeded" and seen["receipt"]["amount_xof"] == 20_000
    assert (await client.get("/v1/me/to-confirm", headers=headers(OWNER))).json() == []
    assert (await decide(client, e["id"], c["ref"])).json()["status"] == "succeeded"  # twice is once
    done = (await client.get(f"/v1/events/{e['id']}/transfers?status=succeeded", headers=headers(OWNER))).json()["items"]
    assert len(done) == 1 and done[0]["thank_you"]["whatsapp_link"]


async def test_only_the_holder_of_the_number_confirms(client):
    e = await ready(client, "funeral")  # the treasurer's number
    c = await give(client, e["slug"])
    await declare(client, c["ref"])
    for phone in (OWNER, LEAD):
        r = await decide(client, e["id"], c["ref"], phone=phone)
        assert r.status_code == 403 and r.json()["detail"] == "not_wallet_holder"
    seen = (await client.get(f"/v1/events/{e['id']}/transfers", headers=headers(LEAD))).json()["items"][0]
    assert seen["mine"] is False and seen["from_phone"] != DONOR  # masked for the others
    assert (await decide(client, e["id"], c["ref"], phone=STRANGER)).status_code == 404
    r = await decide(client, e["id"], c["ref"], phone=TREAS)
    assert r.status_code == 200 and "remercie" in unquote(r.json()["thank_you"]["whatsapp_link"])
    assert "!" not in r.json()["thank_you"]["message"]  # an hommage is not a party


async def test_if_the_holder_left_the_committee_a_signer_confirms(client):
    e = await ready(client, "funeral")
    c = await give(client, e["slug"])
    await declare(client, c["ref"])
    async with engine.begin() as con:
        await con.execute(text("update event_member set status='removed' where role='treasurer'"))
    assert (await decide(client, e["id"], c["ref"], phone=LEAD)).status_code == 200


async def test_another_events_payment_cannot_be_confirmed(client):
    e1 = await ready(client)
    e2 = await ready(client)
    c = await give(client, e1["slug"])
    assert (await decide(client, e2["id"], c["ref"])).status_code == 404


async def test_not_received_then_found(client):
    e = await ready(client)
    c = await give(client, e["slug"])
    r = await decide(client, e["id"], c["ref"], "not-received")
    assert r.status_code == 409 and r.json()["detail"] == "not_declared"
    await declare(client, c["ref"])
    assert (await decide(client, e["id"], c["ref"], "not-received")).json()["status"] == "disputed"
    assert (await declare(client, c["ref"], txn_id="TX42")).json()["status"] == "declared"  # she adds the proof
    assert (await decide(client, e["id"], c["ref"])).json()["status"] == "succeeded"
    r = await decide(client, e["id"], c["ref"], "not-received")
    assert r.status_code == 409  # money confirmed stays confirmed
    assert (await declare(client, c["ref"], txn_id="OTHER1")).json()["txn_id"] == "TX42"


async def test_money_seen_before_the_payer_declared_can_be_confirmed(client):
    e = await ready(client)
    c = await give(client, e["slug"])
    assert (await decide(client, e["id"], c["ref"])).json()["status"] == "succeeded"


async def test_a_reused_transaction_number_is_flagged(client):
    e = await ready(client)
    a, b = await give(client, e["slug"]), await give(client, e["slug"])
    await declare(client, a["ref"], txn_id="SAME123")
    await declare(client, b["ref"], txn_id="same123")
    items = (await client.get(f"/v1/events/{e['id']}/transfers", headers=headers(OWNER))).json()["items"]
    assert [i["duplicate_txn"] for i in items] == [True, True]


async def test_direct_money_is_never_withdrawable_and_carries_no_commission(client):
    e = await ready(client)
    c = await give(client, e["slug"], 100_000)
    await declare(client, c["ref"])
    await decide(client, e["id"], c["ref"])
    b = (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers(OWNER))).json()
    assert (b["contributions"], b["direct_xof"], b["gross_xof"], b["fees_xof"], b["available_xof"]) == (1, 100_000, 100_000, 0, 0) and b["direct"] is True
    assert (await client.get(f"/v1/events/{e['id']}/stats", headers=headers(OWNER))).json()["cagnotte"]["gross_xof"] == 100_000  # the dashboard shows it
    r = await client.post(f"/v1/events/{e['id']}/withdrawals", headers=headers(OWNER), json={"amount_xof": 5000, "provider": "wave", "wallet_phone": "0701020304"})
    assert r.status_code == 400 and r.json()["detail"] == "insufficient_balance"
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["cagnotte"]["total_xof"] == 100_000  # the public total counts it
    csv = (await client.get(f"/v1/events/{e['id']}/contributions.csv", headers=headers(OWNER))).text
    assert "Direct (Wave)" in csv


async def test_a_member_without_money_rights_sees_nothing(client):
    e = await ready(client)
    await client.post(f"/v1/events/{e['id']}/members", headers=headers(OWNER), json={"phone": MEMBER, "display_name": "Cousin", "role": "member"})
    for path in ("wallets", "transfers"):
        assert (await client.get(f"/v1/events/{e['id']}/{path}", headers=headers(MEMBER))).status_code == 403


async def test_no_test_settlement_or_ussd_for_direct_payments(client):
    e = await ready(client)
    c = await give(client, e["slug"])
    assert (await client.post(f"/v1/public/contributions/{c['ref']}/sandbox-settle")).status_code == 404
    r = await client.post(f"/v1/ussd/{'u' * 32}", data={"sessionId": "s1", "phoneNumber": DONOR, "text": ""})
    assert r.status_code == 404


async def test_a_number_leaves_with_its_holder(client):
    e = await ready(client, "funeral")  # the treasurer's number
    member = next(m for m in (await client.get(f"/v1/events/{e['id']}/members", headers=headers(OWNER))).json() if m["role"] == "treasurer")
    assert (await client.delete(f"/v1/events/{e['id']}/members/{member['id']}", headers=headers(OWNER))).status_code in (200, 204)
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["cagnotte"]["enabled"] is False
    assert (await client.get(f"/v1/events/{e['id']}/wallets", headers=headers(OWNER))).json() == []


async def test_changing_where_money_goes_removes_the_verified_badge(client):
    e = await ready(client)
    assert (await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())).status_code == 200
    await wallet(client, e["id"], number="0705050505")
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["verified"] is False


def test_production_accepts_direct_payments_without_an_aggregator():
    from app.config import Settings

    base = dict(env="prod", database_url="postgresql://u:p@db:5432/x", field_encryption_key=base64.b64encode(bytes(range(32))).decode(), hash_key=base64.b64encode(bytes(range(32, 64))).decode(),
                service_key="s" * 32, sso_issuer="https://auth.example", sso_jwks_url="http://auth/jwks", public_base_url="https://eventafrik.example", metrics_token="")
    assert Settings(_env_file=None, payment_mode="direct", **base).direct
    with pytest.raises(ValueError, match="live or direct"):
        Settings(_env_file=None, payment_mode="sandbox", **base)
