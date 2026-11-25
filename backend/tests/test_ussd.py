import pytest

from app.config import get_settings
from tests.conftest import headers, make_event

SECRET = "u" * 32
PHONE = "+2250707070707"


async def dial(client, text="", phone=PHONE, session="sess-1", secret=SECRET):
    r = await client.post(f"/v1/ussd/{secret}", data={"sessionId": session, "serviceCode": "*384*55#", "phoneNumber": phone, "text": text})
    return r


async def code_of(client, e, phone=None):
    return (await client.get(f"/v1/events/{e['id']}", headers=headers(phone) if phone else headers())).json().get("ussd_code")


@pytest.fixture
def manual(monkeypatch):
    """The operator's approval is NOT simulated: the payment stays pending, as in production."""
    monkeypatch.setattr(get_settings(), "ussd_sandbox_autosettle", False)


async def test_publishing_gives_the_event_a_random_five_digit_code_that_never_changes(client):
    e = await make_event(client)
    code = await code_of(client, e)
    assert code and len(code) == 5 and code.isdigit() and code[0] != "0"
    assert (await client.post(f"/v1/events/{e['id']}/ussd-code", headers=headers())).json() == {"ussd_code": code}
    other = await make_event(client, phone="+2250703030303")
    assert await code_of(client, other, "+2250703030303") not in (None, code)
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["ussd"] == {"service_code": "*384*55#", "code": code}


async def test_the_menu_walks_a_guest_from_the_code_to_a_confirmed_gift(client, manual):
    e = await make_event(client, title="Mariage de Awa et Yao")
    code = await code_of(client, e)
    r = await dial(client, "")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain") and r.headers["cache-control"] == "no-store"
    assert r.text.startswith("CON eventAfrik") and "1. Contribuer" in r.text
    assert (await dial(client, "1")).text.startswith("CON Code de l'événement")
    menu = (await dial(client, f"1*{code}")).text
    assert menu.startswith("CON Mariage de Awa et Yao") and "2. 10 000 FCFA" in menu and "5. Autre montant" in menu
    ask = (await dial(client, f"1*{code}*2")).text
    assert ask.startswith("CON Confirmer 10 000 FCFA") and "1. Oui" in ask
    done = await dial(client, f"1*{code}*2*1")
    assert done.text.startswith("END Validez le paiement sur votre téléphone") and "Réf. " in done.text
    row = (await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"][0]
    assert row["amount_xof"] == 10_000 and row["method"] == "ussd" and row["status"] == "pending" and row["donor_phone"].endswith("07") and "070707" not in str(row)


async def test_other_amount_and_the_sandbox_confirms_it_at_once(client):
    e = await make_event(client)
    code = await code_of(client, e)
    assert (await dial(client, f"1*{code}*5")).text.startswith("CON Montant en FCFA")
    assert (await dial(client, f"1*{code}*5*15000")).text.startswith("CON Confirmer 15 000 FCFA")
    done = await dial(client, f"1*{code}*5*15000*1")
    assert done.text.startswith("END Paiement reçu (test)")
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 15_000


async def test_declining_charges_nothing_and_bad_input_ends_politely(client):
    e = await make_event(client)
    code = await code_of(client, e)
    assert (await dial(client, f"1*{code}*1*2")).text == "END Annulé. Rien n'a été débité."
    for text, word in ((f"1*{code}*9", "Choix non valide"), ("1*99999", "Code inconnu"), ("1*abcde", "Requête non valide"), (f"1*{code}*5*abc", "Requête non valide"), (f"1*{code}*5*50", "Le montant doit être"),
                       (f"1*{code}*5*9999999999", "Montant non valide"), (f"1*{code}*1*7", "Choix non valide"), ("3", "Choix non valide")):
        r = await dial(client, text)
        assert r.text.startswith("END") and word in r.text, (text, r.text)
    assert (await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"] == []  # nothing was created by any of that


async def test_a_closed_unpublished_or_cagnotte_less_event_cannot_be_reached(client):
    closed = await make_event(client)
    code = await code_of(client, closed)
    await client.post(f"/v1/events/{closed['id']}/close", headers=headers())
    assert "Code inconnu" in (await dial(client, f"1*{code}")).text
    nogift = await make_event(client, cagnotte_enabled=False)
    assert await code_of(client, nogift) is None


async def test_a_hommage_speaks_its_own_language_is_anonymous_and_takes_no_commission(client):
    f = await make_event(client, kind="funeral")
    code = await code_of(client, f)
    menu = (await dial(client, f"1*{code}")).text
    assert "Dons de condoléances" in menu and "Awa & Yao" in menu and "mariage" not in menu.lower()
    await dial(client, f"1*{code}*3*1")
    row = (await client.get(f"/v1/events/{f['id']}/contributions", headers=headers())).json()["items"][0]
    assert row["anonymous"] is True and row["donor_name"] is None and row["fee_xof"] == 0 and row["net_xof"] == 25_000


async def test_without_the_secret_the_route_does_not_exist(client, monkeypatch):
    assert (await dial(client, "", secret="wrong" * 8)).status_code == 404
    assert (await dial(client, "", secret="u" * 31)).status_code == 404
    monkeypatch.setattr(get_settings(), "ussd_secret", "")
    assert (await dial(client, "")).status_code == 404  # USSD switched off: nothing answers, even to the old secret
    e = await make_event(client)
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["ussd"] is None  # and invitations stop advertising it


async def test_hostile_or_malformed_requests_end_cleanly(client):
    e = await make_event(client)
    code = await code_of(client, e)
    for text in ("1*" + "9" * 200, "1;DROP TABLE", "1\n2", "<b>", "1*12345*5*1e9"):
        assert (await dial(client, text)).text == "END Requête non valide.", text
    big = await client.post(f"/v1/ussd/{SECRET}", content=b"x=" + b"y" * 5000, headers={"content-type": "application/x-www-form-urlencoded"})
    assert big.text == "END Requête non valide."
    assert (await client.post(f"/v1/ussd/{SECRET}", data={"sessionId": "", "phoneNumber": PHONE, "text": ""})).text == "END Requête non valide."  # no session
    assert (await dial(client, "", phone="0033612345678")).text == "END Numéro non pris en charge."
    assert (await dial(client, "", phone="not a phone")).text == "END Numéro non pris en charge."
    assert (await dial(client, f"1*{code}", session="a b;c!")).text.startswith("CON")  # a session id is cleaned, not trusted


async def test_the_operator_replaying_the_last_step_does_not_charge_twice(client, manual):
    e = await make_event(client)
    code = await code_of(client, e)
    a = await dial(client, f"1*{code}*1*1", session="replay-1")
    b = await dial(client, f"1*{code}*1*1", session="replay-1")
    assert a.text == b.text and "Réf. " in a.text
    assert len((await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"]) == 1
    await dial(client, f"1*{code}*1*1", session="replay-2")  # a NEW session is a new gift
    assert len((await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"]) == 2


async def test_a_phone_cannot_start_more_than_five_payments_an_hour(client, manual):
    e = await make_event(client)
    code = await code_of(client, e)
    ends = [(await dial(client, f"1*{code}*1*1", session=f"s{i}")).text for i in range(6)]
    assert all("Validez le paiement" in t for t in ends[:5]) and ends[5] == "END Trop de demandes. Réessayez plus tard."
    assert "Validez" in (await dial(client, f"1*{code}*1*1", phone="+2250708080808", session="other")).text  # another number is unaffected


async def test_a_live_provider_that_is_not_configured_ends_with_an_apology_and_keeps_nothing(client, monkeypatch):
    e = await make_event(client)
    code = await code_of(client, e)
    s = get_settings()
    monkeypatch.setattr(s, "payment_mode", "live"); monkeypatch.setattr(s, "payment_webhook_secret", "w" * 40)
    r = await dial(client, f"1*{code}*1*1")
    assert r.text.startswith("END Service momentanément indisponible")
    assert (await client.get(f"/v1/events/{e['id']}/contributions", headers=headers())).json()["items"] == []
