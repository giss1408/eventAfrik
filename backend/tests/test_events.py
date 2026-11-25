from tests.conftest import LEAD, MEMBER, OWNER, STRANGER, headers, make_event


async def test_create_and_publish_needs_a_date(client):
    e = await make_event(client, publish=False)
    assert e["status"] == "draft" and e["my_role"] == "owner" and e["tone"] == "joyful"
    r = await client.post(f"/v1/events/{e['id']}/publish", headers=headers())
    assert r.status_code == 400 and r.json()["detail"] == "needs_date_or_session"
    e = await make_event(client, kind="wedding", starts_on="2027-07-12")  # a date alone is enough
    assert e["status"] == "published"


async def test_funeral_is_hommage_and_has_no_goal(client):
    e = await make_event(client, kind="funeral", death_date="2027-01-03")
    assert e["tone"] == "hommage"
    r = await client.post("/v1/events", headers=headers(), json={"kind": "funeral", "title": "Hommage", "host_names": "Papa", "cagnotte_goal_xof": 5000})
    assert r.status_code == 422
    r = await client.post("/v1/events", headers=headers(), json={"kind": "wedding", "title": "Mariage", "host_names": "A & B", "death_date": "2027-01-03"})
    assert r.status_code == 422


async def test_unknown_fields_and_bad_input_are_refused(client):
    r = await client.post("/v1/events", headers=headers(), json={"kind": "wedding", "title": "Mariage", "host_names": "A & B", "owner_id": 99})
    assert r.status_code == 422
    r = await client.post("/v1/events", headers=headers(), json={"kind": "rave", "title": "Mariage", "host_names": "A & B"})
    assert r.status_code == 422


async def test_events_are_invisible_to_strangers(client):
    e = await make_event(client)
    for method, url in (("get", f"/v1/events/{e['id']}"), ("get", f"/v1/events/{e['id']}/guests"), ("get", f"/v1/events/{e['id']}/stats"), ("get", f"/v1/events/{e['id']}/cagnotte"), ("get", f"/v1/events/{e['id']}/members")):
        assert (await getattr(client, method)(url, headers=headers(STRANGER))).status_code == 404, url
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(STRANGER), json={"title": "Pirate"})).status_code == 404
    assert (await client.get("/v1/events", headers=headers(STRANGER))).json() == []


async def test_committee_roles_and_phone_linking(client):
    e = await make_event(client)
    r = await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": MEMBER, "display_name": "Cousin Koffi", "role": "member"})
    assert r.status_code == 201 and r.json()["whatsapp_link"].startswith("https://wa.me/") and "0702000003" not in r.json()["phone"]
    # she signs in with that number: the seat is hers, no code to type
    mine = (await client.get("/v1/events", headers=headers(MEMBER))).json()
    assert [x["my_role"] for x in mine] == ["member"]
    # a plain member can read and manage guests but not edit the event, nor see money
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(MEMBER), json={"title": "Autre titre"})).status_code == 403
    assert (await client.get(f"/v1/events/{e['id']}/cagnotte", headers=headers(MEMBER))).status_code == 403
    assert (await client.post(f"/v1/events/{e['id']}/guests", headers=headers(MEMBER), json={"guests": [{"display_name": "Tante Awa"}]})).status_code == 201
    # one lead at a time, and the same number twice is refused
    assert (await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": LEAD, "display_name": "Chef", "role": "lead"})).status_code == 201
    r = await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": "+2250702000009", "display_name": "Autre chef", "role": "lead"})
    assert r.status_code == 409
    assert (await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": MEMBER, "display_name": "Encore", "role": "member"})).status_code == 409
    # only the owner seats people
    assert (await client.post(f"/v1/events/{e['id']}/members", headers=headers(MEMBER), json={"phone": "+2250702000010", "display_name": "Intrus", "role": "member"})).status_code == 403


async def test_removed_member_loses_access(client):
    e = await make_event(client)
    m = (await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": MEMBER, "display_name": "Cousin Koffi", "role": "member"})).json()
    assert (await client.get(f"/v1/events/{e['id']}", headers=headers(MEMBER))).status_code == 200
    assert (await client.delete(f"/v1/events/{e['id']}/members/{m['id']}", headers=headers())).status_code == 204
    assert (await client.get(f"/v1/events/{e['id']}", headers=headers(MEMBER))).status_code == 404


async def test_sessions_validation_and_public_page(client):
    e = await make_event(client)
    bad = {"label": "Dot", "starts_at": "2027-07-11T10:00:00", "lat": 5.3}
    assert (await client.post(f"/v1/events/{e['id']}/sessions", headers=headers(), json=bad)).status_code == 422  # no timezone, half a pin
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["country"] == "CI" and page["sessions"][0]["maps_url"].startswith("https://www.google.com/maps") and "owner_id" not in page and page["tone"] == "joyful"
    ics = await client.get(f"/v1/public/events/{e['slug']}/calendar.ics")
    assert ics.status_code == 200 and "BEGIN:VEVENT" in ics.text and ics.headers["content-type"].startswith("text/calendar")


async def test_draft_and_unknown_pages_are_404(client):
    e = await make_event(client, publish=False)
    assert (await client.get(f"/v1/public/events/{e['slug']}")).status_code == 404
    assert (await client.get("/v1/public/events/nope")).status_code == 404


async def test_close_keeps_page_but_stops_rsvp_and_money(client):
    e = await make_event(client)
    g = (await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Tante Awa"}]})).json()["created"][0]
    link = (await client.get(f"/v1/events/{e['id']}/guests/{g['id']}/invite", headers=headers())).json()["link"]
    token = link.rsplit("/", 1)[1]
    assert (await client.post(f"/v1/events/{e['id']}/close", headers=headers())).status_code == 200
    assert (await client.get(f"/v1/public/events/{e['slug']}")).status_code == 200
    assert (await client.post(f"/v1/public/invitations/{token}/rsvp", json={"answer": "yes"})).status_code == 409
    assert (await client.post(f"/v1/public/events/{e['slug']}/contributions", json={"amount_xof": 5000})).status_code == 409


async def test_suspended_event_disappears_and_cannot_be_edited(client):
    from tests.conftest import admin_headers

    e = await make_event(client)
    assert (await client.post(f"/v1/admin/events/{e['id']}/suspend", headers=headers(), json={"reason": "fraude"})).status_code == 403  # organizers are not admins
    assert (await client.post(f"/v1/admin/events/{e['id']}/suspend", headers=admin_headers(), json={"reason": "fraude signalée"})).status_code == 200
    assert (await client.get(f"/v1/public/events/{e['slug']}")).status_code == 404
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"title": "Nouveau titre"})).status_code == 403
