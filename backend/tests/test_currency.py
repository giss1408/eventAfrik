import json

import pytest

from app.config import get_settings
from tests.conftest import WEBHOOK_SECRET, headers, make_event, sign


def eur(cents, **extra):
    return {"currency": "EUR", "amount_minor": cents, "method": "card", **extra}


async def give(client, e, body):
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_the_page_tells_the_donor_which_currencies_and_rates_apply(client):
    e = await make_event(client)
    o = (await client.get(f"/v1/public/events/{e['slug']}")).json()["payment_options"]
    assert o["card"] is True and o["currencies"] == ["XOF", "EUR", "USD"] and o["rates"]["EUR"] == 655.957 and o["card_extra_pct"] == 3.0


async def test_a_card_gift_in_euros_is_converted_once_at_the_peg_and_keeps_both_amounts(client):
    e = await make_event(client)
    c = await give(client, e, eur(2500, donor_name="Cousine Fanta (Paris)"))
    assert c["amount_xof"] == 16_398 and c["currency"] == "EUR" and c["method"] == "card" and c["original"] == {"currency": "EUR", "amount_minor": 2500, "rate": 655.957}
    done = (await client.post(f"/v1/public/contributions/{c['ref']}/sandbox-settle")).json()
    assert done["status"] == "succeeded" and done["receipt"]["amount_xof"] == 16_398
    row = (await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"][0]
    # the family sees what the card cost: 2.5 % commission + 3 % for the card, on the franc amount
    assert row["currency"] == "EUR" and row["amount_minor"] == 2500 and row["method"] == "card" and row["fee_xof"] == 409 + 491 and row["net_xof"] == 16_398 - 900
    b = (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()
    assert b["gross_xof"] == 16_398 and b["available_xof"] == 16_398 - 900  # the ledger only ever works in francs
    csv = (await client.get(f"/v1/events/{e['id']}/contributions.csv", headers=headers())).text
    assert "Carte;25.00 EUR" in csv


async def test_the_dollar_uses_the_rate_the_team_sets_and_the_rate_is_frozen_with_the_gift(client, monkeypatch):
    e = await make_event(client)
    monkeypatch.setattr(get_settings(), "fx_usd_xof", 610.0)
    c = await give(client, e, {"currency": "USD", "amount_minor": 1000, "method": "card"})
    assert c["amount_xof"] == 6_100 and c["original"]["rate"] == 610.0
    monkeypatch.setattr(get_settings(), "fx_usd_xof", 580.0)  # the rate moves later: what was paid stays what it was
    assert (await client.get(f"/v1/public/contributions/{c['ref']}")).json()["amount_xof"] == 6_100


async def test_a_card_gift_in_francs_also_carries_the_card_cost(client):
    f = await make_event(client, kind="funeral")  # a hommage: no commission, but a card still costs money
    c = await give(client, f, {"amount_xof": 20_000, "method": "card"})
    await client.post(f"/v1/public/contributions/{c['ref']}/sandbox-settle")
    row = (await client.get(f"/v1/events/{f['id']}/contributions", headers=headers())).json()["items"][0]
    assert row["fee_xof"] == 600 and row["net_xof"] == 19_400 and row["currency"] == "XOF"


@pytest.mark.parametrize("body", [
    {"currency": "EUR", "amount_minor": 2500},                                  # a foreign currency is paid by card
    {"currency": "EUR", "amount_minor": 2500, "method": "mobile_money"},
    {"currency": "EUR", "amount_xof": 16000, "method": "card"},                 # cents, not francs
    {"currency": "XOF", "amount_xof": 5000, "amount_minor": 5000},              # francs are not cents
    {"currency": "GBP", "amount_minor": 2500, "method": "card"},
    {"currency": "EUR", "amount_minor": 0, "method": "card"},
    {"currency": "EUR", "amount_minor": -5, "method": "card"},
    {"method": "bitcoin", "amount_xof": 5000},
    {},
])
async def test_silly_currency_combinations_are_refused(client, body):
    e = await make_event(client)
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json=body)).status_code == 422


async def test_the_limits_apply_to_the_franc_value_and_cards_can_be_switched_off(client, monkeypatch):
    e = await make_event(client)
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(10))  # 0.10 EUR = 65 FCFA: too small
    assert r.status_code == 400 and r.json()["detail"] == "amount_out_of_range"
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(100_000_00))).status_code == 400  # 100 000 EUR: too large
    s = get_settings()
    monkeypatch.setattr(s, "payment_mode", "live"); monkeypatch.setattr(s, "payment_webhook_secret", WEBHOOK_SECRET)
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(2500))
    assert r.status_code == 409 and r.json()["detail"] == "card_unavailable" and "carte" in r.json()["message"]
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()["payment_options"]
    assert page["card"] is False and page["currencies"] == ["XOF"] and page["rates"] == {}  # the page stops offering what does not work


@pytest.fixture
def live_cards(monkeypatch):
    from app.services import payments

    s = get_settings()
    monkeypatch.setattr(s, "payment_mode", "live"); monkeypatch.setattr(s, "payment_provider", "stripeish"); monkeypatch.setattr(s, "card_provider", "stripeish"); monkeypatch.setattr(s, "payment_webhook_secret", WEBHOOK_SECRET)

    class Fake:
        name = "stripeish"

        async def charge(self, *, public_ref, amount_xof, donor_phone, **kw):
            return payments.Charge(provider_ref=f"st_{public_ref}", pay_url="https://checkout.example/x")

    monkeypatch.setattr(payments, "get_provider", lambda *a, **k: Fake())


async def hook(client, payload):
    raw = json.dumps(payload).encode()
    return await client.post("/v1/webhooks/payments/stripeish", content=raw, headers={"Content-Type": "application/json", "X-Signature": sign(raw)})


async def test_a_live_card_payment_settles_only_when_the_provider_reports_the_donors_own_amount(live_cards, client):
    e = await make_event(client)
    c = await give(client, e, eur(2500))
    assert c["pay_url"] == "https://checkout.example/x"
    ref = f"st_{c['ref']}"
    # reporting francs for a euro payment, the wrong cents, or the wrong currency all credit nothing
    assert (await hook(client, {"event_id": "e1", "provider_ref": ref, "status": "succeeded", "amount_xof": 16_398})).json()["outcome"] == "mismatch"
    c2 = await give(client, e, eur(2500))
    assert (await hook(client, {"event_id": "e2", "provider_ref": f"st_{c2['ref']}", "status": "succeeded", "currency": "EUR", "amount_minor": 2400})).json()["outcome"] == "mismatch"
    c3 = await give(client, e, eur(2500))
    assert (await hook(client, {"event_id": "e3", "provider_ref": f"st_{c3['ref']}", "status": "succeeded", "currency": "USD", "amount_minor": 2500})).json()["outcome"] == "mismatch"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 0
    c4 = await give(client, e, eur(2500))
    assert (await hook(client, {"event_id": "e4", "provider_ref": f"st_{c4['ref']}", "status": "succeeded", "currency": "EUR", "amount_minor": 2500})).json()["outcome"] == "applied"
    assert (await hook(client, {"event_id": "e4", "provider_ref": f"st_{c4['ref']}", "status": "succeeded", "currency": "EUR", "amount_minor": 2500})).json()["outcome"] == "duplicate"
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 16_398


async def test_a_webhook_must_carry_some_amount(live_cards, client):
    assert (await hook(client, {"event_id": "e1", "provider_ref": "x", "status": "succeeded"})).status_code == 400


async def test_an_idempotency_key_still_prevents_a_double_charge_in_euros(client):
    e = await make_event(client)
    h = {"Idempotency-Key": "abcdefgh-12345"}
    a = await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(2500), headers=h)
    b = await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(2500), headers=h)
    assert a.json()["ref"] == b.json()["ref"]
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json=eur(5000), headers=h)).status_code == 409
