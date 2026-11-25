from tests.conftest import headers, make_event


async def setup(client, names=("Awa Koné", "Yao Traoré", "Fanta Diallo"), phones=True, publish=True):
    e = await make_event(client, publish=publish)
    rows = [{"display_name": n, **({"phone": f"07010101{i:02d}"} if phones else {})} for i, n in enumerate(names)]
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": rows})
    items = (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers())).json()["items"]
    return e, {r["display_name"]: r["link"].rsplit("/", 1)[1] for r in items}


def R(tok):
    return f"/v1/public/invitations/{tok}/rides"


OFFER = {"kind": "offer", "area": "Cocody Angré", "seats": 3, "leaves": "vers 14h", "note": "Berline, bagages ok"}


async def test_a_driver_offers_seats_and_other_guests_see_a_first_name_and_no_number(client):
    e, tok = await setup(client)
    r = await client.post(R(tok["Awa Koné"]), json=OFFER)
    assert r.status_code == 201 and r.json()["mine"] is True and r.json()["seats_left"] == 3
    seen = (await client.get(R(tok["Yao Traoré"]))).json()
    assert len(seen["rides"]) == 1 and seen["mine"] == [] and seen["can_use"] is True
    ride = seen["rides"][0]
    assert ride["by"] == "Awa" and ride["area"] == "Cocody Angré" and ride["my_contact"] is None
    blob = str(seen)
    assert "Koné" not in blob and "0701010100" not in blob and "wa.me" not in blob  # no surname, no number, no link yet


async def test_asking_for_a_seat_then_the_driver_accepts_and_each_side_gets_a_whatsapp_link(client):
    e, tok = await setup(client)
    rid = (await client.post(R(tok["Awa Koné"]), json=OFFER)).json()["id"]
    c = await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={"seats": 2})
    assert c.status_code == 201 and c.json()["status"] == "pending"
    mine = (await client.get(R(tok["Awa Koné"]))).json()["mine"][0]
    assert mine["contacts"] == [{"id": c.json()["id"], "who": "Yao", "seats": 2, "status": "pending", "whatsapp_link": None}]  # she sees who asks, not his number
    assert (await client.get(R(tok["Yao Traoré"]))).json()["rides"][0]["my_contact"]["whatsapp_link"] is None
    acc = (await client.post(f"{R(tok['Awa Koné'])}/contacts/{c.json()['id']}/accept")).json()
    assert acc["seats_left"] == 1 and acc["contacts"][0]["status"] == "accepted" and acc["contacts"][0]["whatsapp_link"].startswith("https://wa.me/2250701010101?text=")
    back = (await client.get(R(tok["Yao Traoré"]))).json()["rides"][0]
    assert back["seats_left"] == 1 and back["my_contact"]["status"] == "accepted" and back["my_contact"]["whatsapp_link"].startswith("https://wa.me/2250701010100?text=")


async def test_declining_reveals_nothing_and_seats_cannot_be_overbooked(client):
    e, tok = await setup(client)
    rid = (await client.post(R(tok["Awa Koné"]), json={**OFFER, "seats": 2})).json()["id"]
    assert (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={"seats": 3})).json()["detail"] == "not_enough_seats"
    c1 = (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={"seats": 2})).json()["id"]
    c2 = (await client.post(f"{R(tok['Fanta Diallo'])}/{rid}/contact", json={"seats": 1})).json()["id"]
    await client.post(f"{R(tok['Awa Koné'])}/contacts/{c1}/accept")
    assert (await client.post(f"{R(tok['Awa Koné'])}/contacts/{c2}/accept")).json()["detail"] == "not_enough_seats"
    d = (await client.post(f"{R(tok['Awa Koné'])}/contacts/{c2}/decline")).json()
    assert [c["status"] for c in d["contacts"]] == ["accepted", "declined"] and d["contacts"][1]["whatsapp_link"] is None
    assert (await client.get(R(tok["Fanta Diallo"]))).json()["rides"][0]["my_contact"]["whatsapp_link"] is None
    assert (await client.post(f"{R(tok['Awa Koné'])}/contacts/{c2}/accept")).json()["detail"] == "already_answered"


async def test_someone_who_needs_a_lift_and_a_driver_who_offers(client):
    e, tok = await setup(client)
    rid = (await client.post(R(tok["Fanta Diallo"]), json={"kind": "request", "area": "Yopougpn", "seats": 2})).json()["id"]
    c = (await client.post(f"{R(tok['Awa Koné'])}/{rid}/contact", json={})).json()
    acc = (await client.post(f"{R(tok['Fanta Diallo'])}/contacts/{c['id']}/accept")).json()
    assert acc["contacts"][0]["who"] == "Awa" and acc["contacts"][0]["whatsapp_link"].startswith("https://wa.me/")


async def test_only_the_owner_answers_closes_or_sees_contacts(client):
    e, tok = await setup(client)
    rid = (await client.post(R(tok["Awa Koné"]), json=OFFER)).json()["id"]
    c = (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={})).json()["id"]
    assert (await client.post(f"{R(tok['Fanta Diallo'])}/contacts/{c}/accept")).status_code == 404  # a third guest cannot accept
    assert (await client.post(f"{R(tok['Yao Traoré'])}/contacts/{c}/accept")).status_code == 404  # nor can the asker
    assert (await client.delete(f"{R(tok['Yao Traoré'])}/{rid}")).status_code == 404
    assert "contacts" not in (await client.get(R(tok["Fanta Diallo"]))).json()["rides"][0]
    assert (await client.post(f"{R(tok['Awa Koné'])}/{rid}/contact", json={})).json()["detail"] == "own_ride"
    assert (await client.delete(f"{R(tok['Awa Koné'])}/{rid}")).status_code == 204
    assert (await client.get(R(tok["Yao Traoré"]))).json()["rides"] == []  # a closed ride disappears
    assert (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={})).status_code == 404


async def test_limits_duplicates_and_a_guest_without_a_number(client):
    e, tok = await setup(client)
    for _ in range(3):
        assert (await client.post(R(tok["Awa Koné"]), json=OFFER)).status_code == 201
    assert (await client.post(R(tok["Awa Koné"]), json=OFFER)).json()["detail"] == "too_many_rides"
    rid = (await client.get(R(tok["Yao Traoré"]))).json()["rides"][0]["id"]
    assert (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={})).status_code == 201
    assert (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={})).json()["detail"] == "already_asked"
    e2, tok2 = await setup(client, names=("Sans Numéro",), phones=False)
    r = await client.post(R(tok2["Sans Numéro"]), json=OFFER)
    assert r.status_code == 403 and r.json()["detail"] == "phone_needed" and "numéro" in r.json()["message"]
    assert (await client.get(R(tok2["Sans Numéro"]))).json()["can_use"] is False


async def test_carpooling_is_for_guests_of_that_event_only_and_inputs_are_checked(client):
    a, tok = await setup(client)
    b, tokb = await setup(client, names=("Autre Invité",))
    rid = (await client.post(R(tok["Awa Koné"]), json=OFFER)).json()["id"]
    assert (await client.get(R("x" * 22))).status_code == 404
    assert (await client.post(f"{R(tokb['Autre Invité'])}/{rid}/contact", json={})).status_code == 404  # a guest of another event cannot reach this ride
    assert (await client.get(R(tokb["Autre Invité"]))).json()["rides"] == []
    for bad in ({"kind": "taxi", "area": "Cocody"}, {"kind": "offer", "area": "x"}, {"kind": "offer", "area": "Cocody", "seats": 20}, {"kind": "offer", "area": "Cocody", "extra": 1}):
        assert (await client.post(R(tok["Awa Koné"]), json=bad)).status_code == 422, bad
    d, tokd = await setup(client, publish=False)
    assert (await client.get(R(tokd["Awa Koné"]))).json()["detail"] == "carpool_closed"


async def test_the_organizer_only_sees_counts(client):
    e, tok = await setup(client)
    rid = (await client.post(R(tok["Awa Koné"]), json=OFFER)).json()["id"]
    await client.post(R(tok["Fanta Diallo"]), json={"kind": "request", "area": "Yopougon"})
    c = (await client.post(f"{R(tok['Yao Traoré'])}/{rid}/contact", json={})).json()["id"]
    await client.post(f"{R(tok['Awa Koné'])}/contacts/{c}/accept")
    s = (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()
    assert s["carpool"] == {"offers": 1, "requests": 1, "matched": 1} and "wa.me" not in str(s)
