import json

import pytest

from app.config import get_settings
from tests.conftest import LEAD, OWNER, STRANGER, TREAS, WEBHOOK_SECRET, admin_headers, committee, headers, make_event, pay, sign


async def test_contribution_settles_only_through_settlement_and_credits_net_of_commission(client):
    e = await make_event(client)
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 20_000, "donor_name": "Tonton Jean", "message": "Félicitations !", "show_amount": True})
    c = r.json()
    assert c["status"] == "pending" and len(c["ref"]) == 16
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["available_xof"] == 0  # pending is not money
    done = (await client.post(f"/v1/public/contributions/{c['ref']}/sandbox-settle")).json()
    assert done["status"] == "succeeded" and done["receipt"]["number"] == "EA-" + c["ref"][:8]
    b = (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()
    assert b["gross_xof"] == 20_000 and b["fees_xof"] == 500 and b["available_xof"] == 19_500  # 2.5% on a wedding
    wall = (await client.get(f"/v1/public/events/{e['slug']}/contributors")).json()
    assert wall["donors"][0] == {"name": "Tonton Jean", "amount_xof": 20_000, "at": wall["donors"][0]["at"]} and wall["messages"][0]["text"] == "Félicitations !"
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["cagnotte"]["total_xof"] == 20_000 and page["cagnotte"]["count"] == 1


async def test_funeral_has_no_commission_anonymous_default_and_messages_wait_for_the_family(client):
    e = await make_event(client, kind="funeral")
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 25_000, "donor_name": "Voisin", "donor_phone": "0701010101", "message": "Toutes mes condoléances."})
    ref = r.json()["ref"]
    await client.post(f"/v1/public/contributions/{ref}/sandbox-settle")
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["available_xof"] == 25_000  # no commission
    row = (await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"][0]
    assert row["anonymous"] is True and row["donor_name"] is None and row["message_status"] == "pending"
    wall = (await client.get(f"/v1/public/events/{e['slug']}/contributors")).json()
    assert wall == {"donors": [], "messages": []}  # nothing public until the family approves
    assert (await client.put(f"/v1/events/{e['id']}/contributions/{row['id']}/message", headers=headers(), json={"visible": True})).status_code == 200
    wall = (await client.get(f"/v1/public/events/{e['slug']}/contributors")).json()
    assert wall["messages"][0]["from"] is None and wall["messages"][0]["text"] == "Toutes mes condoléances."
    # the funeral page never shows a goal
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["cagnotte"]["goal_xof"] is None


async def test_amount_limits_and_ip_rate_limit(client):
    e = await make_event(client)
    for amount in (50, 6_000_000):
        r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": amount})
        assert r.status_code == 400 and r.json()["detail"] == "amount_out_of_range" and "FCFA" in r.json()["message"]
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": -5})).status_code == 422
    get_settings().contributions_per_ip_hour = 3
    try:
        codes = [(await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 1000})).status_code for _ in range(5)]
    finally:
        get_settings().contributions_per_ip_hour = 10
    assert codes == [201, 201, 201, 400, 400]


async def test_idempotency_key_prevents_a_double_charge(client):
    e = await make_event(client)
    h = {"Idempotency-Key": "abcdefgh-12345"}
    a = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 5000}, headers=h)
    b = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 5000}, headers=h)
    assert a.json()["ref"] == b.json()["ref"]
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 9000}, headers=h)).status_code == 409


async def test_receipt_is_unguessable_and_leaks_no_other_donor_data(client):
    e = await make_event(client)
    done = await pay(client, e["slug"], donor_name="Tonton Jean", donor_phone="0701010101")
    got = (await client.get(f"/v1/public/contributions/{done['ref']}")).json()
    assert "0701010101" not in json.dumps(got) and got["receipt"]["donor_name"] == "Tonton Jean"
    assert (await client.get("/v1/public/contributions/AAAAAAAAAAAAAAAA")).status_code == 404


async def test_ledger_csv_is_excel_safe(client):
    e = await make_event(client)
    await pay(client, e["slug"], 10_000, donor_name="=HYPERLINK(\"http://evil\")", message="+cmd|' /C calc'!A0")
    r = await client.get(f"/v1/events/{e['id']}/contributions.csv", headers=headers())
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "'=HYPERLINK" in r.text and "'+cmd" in r.text and "Montant FCFA" in r.text
    assert (await client.get(f"/v1/events/{e['id']}/contributions.csv", headers=headers(STRANGER))).status_code == 404


# ---- webhooks -------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def live(monkeypatch):
    """A live provider whose adapter we fake: charges are created, settlement only through the signed webhook."""
    from app.services import payments

    s = get_settings()
    monkeypatch.setattr(s, "payment_mode", "live")
    monkeypatch.setattr(s, "payment_provider", "hub2")
    monkeypatch.setattr(s, "payment_webhook_secret", WEBHOOK_SECRET)

    class Fake:
        name = "hub2"

        async def charge(self, *, public_ref, amount_xof, donor_phone, **kw):
            return payments.Charge(provider_ref=f"h2_{public_ref}", pay_url="https://pay.example/x")

    monkeypatch.setattr(payments, "get_provider", lambda *a, **k: Fake())


async def _hook(client, body: dict, signature: str | None = "auto", provider: str = "hub2"):
    raw = json.dumps(body).encode()
    h = {"Content-Type": "application/json"}
    if signature:
        h["X-Signature"] = sign(raw) if signature == "auto" else signature
    return await client.post(f"/v1/webhooks/payments/{provider}", content=raw, headers=h)


async def test_webhook_requires_a_valid_signature(live, client):
    e = await make_event(client)
    c = (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 10_000})).json()
    assert c["pay_url"] == "https://pay.example/x"
    body = {"event_id": "evt1", "provider_ref": f"h2_{c['ref']}", "status": "succeeded", "amount_xof": 10_000}
    assert (await _hook(client, body, signature=None)).status_code == 401
    assert (await _hook(client, body, signature="sha256=" + "0" * 64)).status_code == 401
    assert (await _hook(client, body, provider="other")).status_code == 404
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json()["status"] == "pending"
    assert (await _hook(client, body)).json() == {"outcome": "applied"}
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json()["status"] == "succeeded"
    # the sandbox shortcut does not exist next to a live provider
    assert (await client.post(f"/v1/public/contributions/{c['ref']}/sandbox-settle")).status_code == 404


async def test_webhook_replay_and_late_failure_change_nothing(live, client):
    e = await make_event(client)
    c = (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 10_000})).json()
    ok = {"event_id": "evt1", "provider_ref": f"h2_{c['ref']}", "status": "succeeded", "amount_xof": 10_000}
    assert (await _hook(client, ok)).json()["outcome"] == "applied"
    assert (await _hook(client, ok)).json()["outcome"] == "duplicate"
    assert (await _hook(client, {**ok, "event_id": "evt2", "status": "failed"})).json()["outcome"] == "ignored"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 10_000  # credited once


async def test_webhook_amount_mismatch_is_disputed_not_credited(live, client):
    e = await make_event(client)
    c = (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 10_000})).json()
    r = await _hook(client, {"event_id": "evt1", "provider_ref": f"h2_{c['ref']}", "status": "succeeded", "amount_xof": 100})
    assert r.json()["outcome"] == "mismatch"
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json()["status"] == "disputed"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 0


async def test_webhook_unknown_reference_and_bad_payload(live, client):
    assert (await _hook(client, {"event_id": "e", "provider_ref": "nope", "status": "succeeded", "amount_xof": 1000})).json()["outcome"] == "unknown_ref"
    assert (await _hook(client, {"hello": "world"})).status_code == 400


async def test_late_money_after_expiry_is_still_credited(live, client):
    from sqlalchemy import text

    from app.db import engine
    from app.services import scheduler

    e = await make_event(client)
    c = (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 10_000})).json()
    async with engine.begin() as conn:
        await conn.execute(text("update contribution set created_at = now() - interval '2 days'"))
    assert await scheduler.expire_pending() == 1
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json()["status"] == "expired"
    assert (await _hook(client, {"event_id": "late", "provider_ref": f"h2_{c['ref']}", "status": "succeeded", "amount_xof": 10_000})).json()["outcome"] == "applied"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 10_000


# ---- withdrawals ----------------------------------------------------------------------------------------------------------------------

W = {"amount_xof": 10_000, "provider": "wave", "wallet_phone": "0701010101", "reason": "Acompte traiteur"}


async def test_wedding_owner_withdraws_alone_with_step_up_then_platform_pays(client):
    e = await make_event(client)
    await pay(client, e["slug"], 50_000)
    base = f"/v1/events/{e['id']}/withdrawals"
    stale = headers(auth_time=1, amr=("pwd",))  # password proved long ago: a stolen session alone cannot move money
    assert (await client.post(base, headers=stale, json=W)).json()["detail"] == "step_up_required"
    pytest.session_state["alive"] = False
    assert (await client.post(base, headers=headers(), json=W)).json()["detail"] == "session_ended"
    pytest.session_state["alive"] = True
    r = await client.post(base, headers=headers(), json=W)
    assert r.status_code == 201 and r.json()["status"] == "approved" and r.json()["wallet"].endswith("01") and "0701010101" not in r.text
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["available_xof"] == 48_750 - 10_000
    wid = r.json()["id"]
    # the platform team pays: needs the authenticator code, a recent password, and sees the full wallet (audited)
    assert (await client.post(f"/v1/admin/withdrawals/{wid}/paid", headers=admin_headers(amr=("pwd",)), json={"payout_ref": "WAVE-123"})).status_code == 403
    assert (await client.get(f"/v1/admin/withdrawals/{wid}", headers=admin_headers())).json()["wallet"] == "+2250701010101"
    assert (await client.post(f"/v1/admin/withdrawals/{wid}/paid", headers=admin_headers(), json={"payout_ref": "WAVE-123"})).json()["status"] == "paid"
    assert (await client.post(f"/v1/admin/withdrawals/{wid}/paid", headers=admin_headers(), json={"payout_ref": "WAVE-124"})).status_code == 409


async def test_cannot_withdraw_more_than_available_nor_spend_it_twice(client):
    e = await make_event(client)
    await pay(client, e["slug"], 10_000)  # net 9 750
    base = f"/v1/events/{e['id']}/withdrawals"
    assert (await client.post(base, headers=headers(), json={**W, "amount_xof": 9_751})).json()["detail"] == "insufficient_balance"
    assert (await client.post(base, headers=headers(), json={**W, "amount_xof": 500})).json()["detail"] == "amount_too_small"
    assert (await client.post(base, headers=headers(), json={**W, "amount_xof": 9_000})).status_code == 201
    assert (await client.post(base, headers=headers(), json={**W, "amount_xof": 9_000})).json()["detail"] == "insufficient_balance"


async def test_funeral_needs_lead_and_treasurer_signatures(client):
    e = await make_event(client, kind="funeral")
    await committee(client, e["id"])
    await pay(client, e["slug"], 100_000)
    base = f"/v1/events/{e['id']}/withdrawals"
    # the owner alone cannot ask for money from a condolence cash box
    assert (await client.post(base, headers=headers(), json=W)).status_code == 403
    r = await client.post(base, headers=headers(TREAS), json=W)
    assert r.status_code == 201 and r.json()["status"] == "requested" and r.json()["waiting_for_roles"] == ["lead"] and r.json()["signed_by_roles"] == ["treasurer"]
    wid = r.json()["id"]
    assert (await client.post(f"{base}/{wid}/approve", headers=headers(TREAS))).status_code == 409  # cannot sign twice
    assert (await client.post(f"{base}/{wid}/approve", headers=headers())).status_code == 403  # the owner is not a signer here
    assert (await client.post(f"{base}/{wid}/approve", headers=headers(LEAD, auth_time=1))).json()["detail"] == "step_up_required"
    ok = await client.post(f"{base}/{wid}/approve", headers=headers(LEAD))
    assert ok.json()["status"] == "approved" and ok.json()["waiting_for_roles"] == []
    assert (await client.post(f"{base}/{wid}/approve", headers=headers(LEAD))).status_code == 409  # no longer pending


async def test_signer_can_refuse_and_requester_can_cancel(client):
    e = await make_event(client, kind="funeral")
    await committee(client, e["id"])
    await pay(client, e["slug"], 100_000)
    base = f"/v1/events/{e['id']}/withdrawals"
    w1 = (await client.post(base, headers=headers(TREAS), json=W)).json()["id"]
    assert (await client.post(f"{base}/{w1}/reject", headers=headers(LEAD))).json()["status"] == "rejected"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["available_xof"] == 100_000  # the money stayed
    w2 = (await client.post(base, headers=headers(TREAS), json=W)).json()["id"]
    assert (await client.post(f"{base}/{w2}/cancel", headers=headers(LEAD))).status_code == 403
    assert (await client.post(f"{base}/{w2}/cancel", headers=headers(TREAS))).json()["status"] == "cancelled"
    assert (await client.post(f"/v1/admin/withdrawals/{w2}/paid", headers=admin_headers(), json={"payout_ref": "X-1"})).status_code == 409  # only fully signed ones are paid


async def test_money_views_are_closed_to_plain_members_and_strangers(client):
    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": "+2250702000003", "display_name": "Cousin", "role": "member"})
    base = f"/v1/events/{e['id']}"
    for url in (f"{base}/cagnotte", f"{base}/contributions", f"{base}/contributions.csv", f"{base}/withdrawals"):
        assert (await client.get(url, headers=headers("+2250702000003"))).status_code == 403, url
        assert (await client.get(url, headers=headers(STRANGER))).status_code == 404, url
    assert (await client.post(f"{base}/withdrawals", headers=headers(STRANGER), json=W)).status_code == 404


async def test_a_suspended_event_freezes_withdrawals(client):
    e = await make_event(client)
    await pay(client, e["slug"], 50_000)
    await client.post(f"/v1/admin/events/{e['id']}/suspend", headers=admin_headers(), json={"reason": "plainte en cours"})
    assert (await client.post(f"/v1/events/{e['id']}/withdrawals", headers=headers(), json=W)).json()["detail"] == "event_suspended"
