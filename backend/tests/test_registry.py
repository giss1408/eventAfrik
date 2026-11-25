from tests.conftest import STRANGER, headers, make_event, pay

R = "/v1/events/{}/registry"


async def invite_tokens(client, e, names):
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": n} for n in names]})
    rows = (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers())).json()["items"]
    return {r["display_name"]: r["link"].rsplit("/", 1)[1] for r in rows}


async def add(client, e, name="Mixeur", target=45_000, note=None):
    r = await client.post(R.format(e["id"]), headers=headers(), json={"name": name, "target_xof": target, **({"note": note} if note else {})})
    assert r.status_code == 201, r.text
    return r.json()


async def test_the_organizer_builds_the_list_and_guests_see_progress_without_names(client):
    e = await make_event(client)
    it = await add(client, e, "Mixeur", 45_000, "Couleur blanche si possible")
    assert it["funded_xof"] == 0 and it["reserved"] is False and it["reserved_by"] is None
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["registry"] == [{"id": it["id"], "name": "Mixeur", "note": "Couleur blanche si possible", "target_xof": 45_000, "funded_xof": 0, "gifts": 0, "reserved": False, "complete": False}]
    assert (await client.patch(R.format(e["id"]) + f"/{it['id']}", headers=headers(), json={"target_xof": 50_000})).json()["target_xof"] == 50_000


async def test_money_towards_a_gift_counts_in_its_progress_and_in_the_cagnotte(client):
    e = await make_event(client)
    it = await add(client, e, "Mixeur", 45_000)
    await pay(client, e["slug"], 10_000, item_id=it["id"], donor_name="Tonton Jean")
    await pay(client, e["slug"], 5_000)  # a plain gift to the cagnotte: not for the mixer
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()["registry"][0]
    assert page["funded_xof"] == 10_000 and page["gifts"] == 1 and page["complete"] is False
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers())).json()["gross_xof"] == 15_000  # all of it is the couple's money


async def test_a_funded_gift_takes_no_more_money_and_a_foreign_gift_is_a_404(client):
    e = await make_event(client)
    other = await make_event(client, phone="+2250703030303")
    it = await add(client, e, "Mixeur", 2_000)
    await pay(client, e["slug"], 2_000, item_id=it["id"])
    r = await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 1000, "item_id": it["id"]})
    assert r.status_code == 409 and r.json()["detail"] == "item_funded" and "financé" in r.json()["message"]
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["registry"][0]["complete"] is True
    # a gift of ANOTHER event cannot be funded through this event's page
    assert (await client.post(f"/v1/public/events/{other['slug']}/contributions", json={"amount_xof": 1000, "item_id": it["id"]})).status_code == 404
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 1000, "item_id": 99999})).status_code == 404


async def test_a_guest_pledges_a_gift_from_her_own_link_and_nobody_else_can_take_it(client):
    e = await make_event(client)
    tok = await invite_tokens(client, e, ["Tante Awa", "Oncle Paul"])
    it = await add(client, e)
    url = f"/v1/public/invitations/{tok['Tante Awa']}/registry/{it['id']}/reserve"
    assert (await client.post(url)).json()["reserved"] is True
    assert (await client.post(url)).status_code == 200  # asking twice is harmless
    r = await client.post(f"/v1/public/invitations/{tok['Oncle Paul']}/registry/{it['id']}/reserve")
    assert r.status_code == 409 and r.json()["detail"] == "already_reserved"
    public = (await client.get(f"/v1/public/events/{e['slug']}")).json()["registry"][0]
    assert public["reserved"] is True and "reserved_by" not in public  # others see "taken", never by whom
    assert (await client.get(R.format(e["id"]), headers=headers())).json()[0]["reserved_by"] == "Tante Awa"  # the couple do
    mine = (await client.get(f"/v1/public/invitations/{tok['Tante Awa']}/registry")).json()
    assert mine["mine"] == [it["id"]] and (await client.get(f"/v1/public/invitations/{tok['Oncle Paul']}/registry")).json()["mine"] == []
    assert (await client.delete(f"/v1/public/invitations/{tok['Oncle Paul']}/registry/{it['id']}/reserve")).status_code == 404  # not hers to release
    assert (await client.delete(url)).status_code == 204
    assert (await client.post(f"/v1/public/invitations/{tok['Oncle Paul']}/registry/{it['id']}/reserve")).status_code == 200


async def test_no_pledge_without_an_invitation_and_a_cap_per_guest(client):
    e = await make_event(client)
    tok = await invite_tokens(client, e, ["Tante Awa"])
    its = [await add(client, e, f"Cadeau {i}", 5000) for i in range(4)]
    assert (await client.post(f"/v1/public/events/{e['slug']}/registry/{its[0]['id']}/reserve")).status_code in (404, 405)
    assert (await client.post(f"/v1/public/invitations/{'x' * 22}/registry/{its[0]['id']}/reserve")).status_code == 404
    for i in range(3):
        assert (await client.post(f"/v1/public/invitations/{tok['Tante Awa']}/registry/{its[i]['id']}/reserve")).status_code == 200
    r = await client.post(f"/v1/public/invitations/{tok['Tante Awa']}/registry/{its[3]['id']}/reserve")
    assert r.status_code == 400 and r.json()["detail"] == "too_many_reservations"


async def test_a_funded_gift_cannot_be_deleted_or_lowered_below_what_was_given(client):
    e = await make_event(client)
    it = await add(client, e, "Mixeur", 45_000)
    await pay(client, e["slug"], 10_000, item_id=it["id"])
    assert (await client.delete(R.format(e["id"]) + f"/{it['id']}", headers=headers())).json()["detail"] == "item_has_gifts"
    assert (await client.patch(R.format(e["id"]) + f"/{it['id']}", headers=headers(), json={"target_xof": 5_000})).json()["detail"] == "target_below_funded"
    empty = await add(client, e, "Vase", 8_000)
    assert (await client.delete(R.format(e["id"]) + f"/{empty['id']}", headers=headers())).status_code == 204


async def test_the_organizer_can_free_a_gift_pledged_by_mistake(client):
    e = await make_event(client)
    tok = await invite_tokens(client, e, ["Tante Awa"])
    it = await add(client, e)
    await client.post(f"/v1/public/invitations/{tok['Tante Awa']}/registry/{it['id']}/reserve")
    assert (await client.delete(R.format(e["id"]) + f"/{it['id']}/reservation", headers=headers())).status_code == 204
    assert (await client.get(R.format(e["id"]), headers=headers())).json()[0]["reserved"] is False


async def test_a_funeral_has_no_registry(client):
    f = await make_event(client, kind="funeral")
    assert (await client.post(R.format(f["id"]), headers=headers(), json={"name": "Un cadeau", "target_xof": 5000})).json()["detail"] == "no_registry_for_hommage"
    assert "registry" not in (await client.get(f"/v1/public/events/{f['slug']}")).json()
    r = await client.post(f"/v1/public/events/{f['slug']}/contributions", json={"amount_xof": 1000, "item_id": 1})
    assert r.status_code == 404


async def test_only_people_who_edit_the_event_manage_the_list_and_strangers_see_nothing(client):
    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": "+2250702000003", "display_name": "Cousin", "role": "member"})
    assert (await client.post(R.format(e["id"]), headers=headers("+2250702000003"), json={"name": "Mixeur", "target_xof": 5000})).status_code == 403
    assert (await client.get(R.format(e["id"]), headers=headers(STRANGER))).status_code == 404
    assert (await client.post(R.format(e["id"]), headers=headers(), json={"name": "Mixeur", "target_xof": 500})).status_code == 422  # a gift worth less than 1 000 FCFA is not a gift
