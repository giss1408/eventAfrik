from tests.conftest import OWNER, headers, make_event


async def _guest(client, e, **g) -> tuple[dict, str]:
    r = await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Tante Awa", **g}]})
    assert r.status_code == 201, r.text
    gd = r.json()["created"][0]
    inv = (await client.get(f"/v1/events/{e['id']}/guests/{gd['id']}/invite", headers=headers())).json()
    return gd, inv["link"].rsplit("/", 1)[1]


async def test_bulk_add_dedupes_by_phone_and_masks_numbers(client):
    e = await make_event(client)
    r = await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [
        {"display_name": "Awa", "phone": "0701010101", "group_label": "famille"}, {"display_name": "Awa bis", "phone": "+2250701010101"}, {"display_name": "Sans numéro"}]})
    body = r.json()
    assert len(body["created"]) == 2 and body["skipped"] == [{"display_name": "Awa bis", "reason": "phone_already_on_list"}]
    assert "0701010101" not in str(body) and body["created"][0]["phone"].endswith("01")
    again = await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Awa", "phone": "07 01 01 01 01"}]})
    assert again.json()["created"] == [] and len(again.json()["skipped"]) == 1


async def test_invalid_phone_is_a_clear_422(client):
    e = await make_event(client)
    r = await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Awa", "phone": "12345"}]})
    assert r.status_code == 422


async def test_invitation_flow_open_rsvp_and_stats(client):
    e = await make_event(client)
    g, token = await _guest(client, e, party_size=3, phone="0701010101")
    inv = await client.get(f"/v1/public/invitations/{token}")
    assert inv.status_code == 200 and inv.json()["guest"]["display_name"] == "Tante Awa" and inv.json()["rsvp_open"] is True
    # reading (a WhatsApp preview does this) is not an opening
    assert (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()["opened"] == 0
    assert (await client.post(f"/v1/public/invitations/{token}/open")).status_code == 204
    assert (await client.post(f"/v1/public/invitations/{token}/open")).status_code == 204
    s = (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()
    assert s["opened"] == 1 and s["rsvp"]["pending"]["guests"] == 1
    r = await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "yes", "party": 2, "session_ids": [], "note": "Nous viendrons en voiture"})
    assert r.status_code == 200 and r.json() == {"rsvp": "yes", "rsvp_party": 2}
    s = (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()
    assert s["expected_people"] == 2 and s["rsvp"]["yes"]["guests"] == 1 and s["rsvp"]["pending"]["guests"] == 0
    row = (await client.get(f"/v1/events/{e['id']}/guests?rsvp=yes", headers=headers())).json()["items"][0]
    assert row["open_count"] == 2 and row["rsvp_note"] == "Nous viendrons en voiture"
    # she changes her mind
    assert (await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "no"})).json()["rsvp_party"] == 0


async def test_rsvp_cannot_exceed_the_invitation_or_use_foreign_sessions(client):
    e = await make_event(client)
    _, token = await _guest(client, e, party_size=2)
    r = await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "yes", "party": 5})
    assert r.status_code == 400 and r.json()["detail"] == "party_exceeds_invitation" and "2" in r.json()["message"]
    assert (await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "yes", "session_ids": [99999]})).status_code == 400
    assert (await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "yes", "party": 0})).status_code == 400


async def test_tokens_are_unguessable_and_rotatable(client):
    e = await make_event(client)
    g, token = await _guest(client, e)
    assert (await client.get("/v1/public/invitations/short")).status_code == 404
    assert (await client.get(f"/v1/public/invitations/{'x' * 22}")).status_code == 404
    new = (await client.post(f"/v1/events/{e['id']}/guests/{g['id']}/rotate-link", headers=headers())).json()["link"].rsplit("/", 1)[1]
    assert new != token
    assert (await client.get(f"/v1/public/invitations/{token}")).status_code == 404
    assert (await client.get(f"/v1/public/invitations/{new}")).status_code == 200


async def test_invitation_wording_follows_the_tone_and_whatsapp_link_is_built_server_side(client):
    e = await make_event(client)
    _, _ = await _guest(client, e, phone="0701010101")
    gid = (await client.get(f"/v1/events/{e['id']}/guests", headers=headers())).json()["items"][0]["id"]
    inv = (await client.get(f"/v1/events/{e['id']}/guests/{gid}/invite", headers=headers())).json()
    assert inv["whatsapp_link"].startswith("https://wa.me/2250701010101?text=") and "invité" in inv["message"] and inv["link"].startswith("https://eventafrik.test/i/")
    f = await make_event(client, kind="funeral")
    r = await client.post(f"/v1/events/{f['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Oncle Paul"}]})
    gid = r.json()["created"][0]["id"]
    msg = (await client.get(f"/v1/events/{f['id']}/guests/{gid}/invite", headers=headers())).json()["message"]
    assert "décès" in msg and "invité" not in msg and "🎉" not in msg


async def test_guest_lists_are_isolated_between_events(client):
    a = await make_event(client)
    b = await make_event(client, phone="+2250703030303")
    g, _ = await _guest(client, a)
    # organizer B cannot read, change or delete A's guest by id, even through his own event path
    assert (await client.patch(f"/v1/events/{b['id']}/guests/{g['id']}", headers=headers("+2250703030303"), json={"display_name": "Pirate"})).status_code == 404
    assert (await client.delete(f"/v1/events/{b['id']}/guests/{g['id']}", headers=headers("+2250703030303"))).status_code == 404
    assert (await client.get(f"/v1/events/{b['id']}/guests/{g['id']}/invite", headers=headers("+2250703030303"))).status_code == 404


async def test_guest_csv_for_the_caterer_is_excel_safe(client):
    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "=SUM(A1)", "group_label": "famille", "party_size": 4}, {"display_name": "Awa", "group_label": "amis"}]})
    r = await client.get(f"/v1/events/{e['id']}/guests.csv", headers=headers())
    assert r.status_code == 200 and r.text.startswith("﻿Nom;Groupe") and "'=SUM(A1)" in r.text and "En attente" in r.text
    assert (await client.get(f"/v1/events/{e['id']}/guests.csv", headers=headers("+2250709999001"))).status_code == 404


async def test_list_with_links_gives_each_guest_a_ready_whatsapp_message(client):
    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Awa", "phone": "0701010101"}, {"display_name": "Sans numéro"}]})
    plain = (await client.get(f"/v1/events/{e['id']}/guests", headers=headers())).json()["items"]
    assert all("link" not in g for g in plain)  # secrets only on request
    rows = {g["display_name"]: g for g in (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers())).json()["items"]}
    assert rows["Awa"]["link"].startswith("https://eventafrik.test/i/") and rows["Awa"]["whatsapp_link"].startswith("https://wa.me/2250701010101?text=")
    assert rows["Sans numéro"]["whatsapp_link"] is None and rows["Sans numéro"]["link"]
    assert (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers("+2250709999001"))).status_code == 404
