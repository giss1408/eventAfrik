from tests.conftest import LEAD, OWNER, TREAS, admin_headers, committee, headers, make_event


async def _guest_token(client, e) -> str:
    g = (await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": "Tante Awa", "phone": "0701010101"}]})).json()["created"][0]
    return (await client.get(f"/v1/events/{e['id']}/guests/{g['id']}/invite", headers=headers())).json()["link"].rsplit("/", 1)[1]


async def test_every_event_gets_its_tones_default_template(client):
    assert (await make_event(client))["card_template"] == "indigo"
    assert (await make_event(client, kind="funeral"))["card_template"] == "sobre"


async def test_a_template_must_belong_to_the_events_tone(client):
    for tpl in ("kente", "wax", "ivoire"):
        assert (await make_event(client, card_template=tpl))["card_template"] == tpl
    for tpl in ("bougie", "olivier"):
        assert (await make_event(client, kind="funeral", card_template=tpl))["card_template"] == tpl
    # a funeral never wears a wedding card, and a wedding never a hommage one
    r = await client.post("/v1/events", headers=headers(), json={"kind": "funeral", "title": "Hommage", "host_names": "Papa", "card_template": "kente"})
    assert r.status_code == 422
    r = await client.post("/v1/events", headers=headers(), json={"kind": "wedding", "title": "Mariage", "host_names": "A & B", "card_template": "bougie"})
    assert r.status_code == 422
    r = await client.post("/v1/events", headers=headers(), json={"kind": "wedding", "title": "Mariage", "host_names": "A & B", "card_template": "../etc"})
    assert r.status_code == 422


async def test_changing_the_template_later_follows_the_same_rule(client):
    e = await make_event(client)
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"card_template": "wax"})).json()["card_template"] == "wax"
    r = await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"card_template": "bougie"})
    assert r.status_code == 400 and r.json()["detail"] == "template_not_for_this_event"
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"title": "Autre titre"})).json()["card_template"] == "wax"  # untouched when not mentioned
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["card_template"] == "wax"


async def test_click_counters_count_what_guests_tap_and_nothing_else(client):
    e = await make_event(client)
    token = await _guest_token(client, e)
    for t in ("map", "map", "gift", "rsvp", "calendar"):
        assert (await client.post(f"/v1/public/invitations/{token}/click", json={"target": t})).status_code == 204
    assert (await client.post(f"/v1/public/invitations/{token}/click", json={"target": "evil"})).status_code == 422
    assert (await client.post(f"/v1/public/invitations/{token}/click", json={"target": "map", "extra": 1})).status_code == 422
    assert (await client.post("/v1/public/invitations/" + "x" * 22 + "/click", json={"target": "map"})).status_code == 404
    s = (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()
    assert s["clicks"] == {"rsvp": 1, "gift": 1, "map": 2, "calendar": 1}
    row = (await client.get(f"/v1/events/{e['id']}/guests", headers=headers())).json()["items"][0]
    assert row["clicks"]["map"] == 2


async def test_click_counters_are_capped(client):
    from sqlalchemy import text

    from app.db import engine

    e = await make_event(client)
    token = await _guest_token(client, e)
    async with engine.begin() as c:
        await c.execute(text("""update guest set clicks = '{"map": 1000}'::jsonb"""))
    await client.post(f"/v1/public/invitations/{token}/click", json={"target": "map"})
    assert (await client.get(f"/v1/events/{e['id']}/stats", headers=headers())).json()["clicks"]["map"] == 1000


async def test_only_the_team_verifies_and_a_funeral_needs_its_two_signers(client):
    e = await make_event(client, kind="funeral")
    assert (await client.post(f"/v1/admin/events/{e['id']}/verify", headers=headers())).status_code == 403  # an organizer cannot badge her own page
    r = await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())
    assert r.status_code == 409 and r.json()["detail"] == "committee_incomplete"
    # seated but nobody signed in with their number yet: still not enough
    for phone, role in ((LEAD, "lead"), (TREAS, "treasurer")):
        await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": phone, "display_name": role, "role": role})
    assert (await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())).status_code == 409
    for phone in (LEAD, TREAS):
        await client.get(f"/v1/events/{e['id']}", headers=headers(phone))
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["verified"] is False
    assert (await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())).json() == {"id": e["id"], "verified": True}
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["verified"] is True
    assert (await client.get(f"/v1/events/{e['id']}", headers=headers())).json()["verified"] is True


async def test_changing_what_was_checked_removes_the_badge(client):
    e = await make_event(client, kind="funeral")
    await committee(client, e["id"])
    await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"city": "Bouaké"})).json()["verified"] is True  # a city does not matter
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"host_names": "Une autre personne"})).json()["verified"] is False
    await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())
    assert (await client.post(f"/v1/admin/events/{e['id']}/unverify", headers=admin_headers())).json()["verified"] is False


async def test_a_draft_cannot_be_verified(client):
    e = await make_event(client, publish=False)
    assert (await client.post(f"/v1/admin/events/{e['id']}/verify", headers=admin_headers())).json()["detail"] == "not_published"


WEBP = b"RIFF" + (1200).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"x" * 1190
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 500
JPG = b"\xff\xd8\xff\xe0" + b"x" * 500


async def test_the_photo_is_light_sniffed_and_served_with_a_version(client):
    e = await make_event(client)
    page = (await client.get(f"/v1/public/events/{e['slug']}")).json()
    assert page["photo_ver"] == 0 and (await client.get(f"/v1/public/events/{e['slug']}/photo")).status_code == 404
    r = await client.put(f"/v1/events/{e['id']}/photo", headers={**headers(), "Content-Type": "application/octet-stream"}, content=WEBP)
    assert r.status_code == 200 and r.json() == {"photo_ver": 1, "bytes": len(WEBP), "type": "image/webp"}
    got = await client.get(f"/v1/public/events/{e['slug']}/photo")
    assert got.status_code == 200 and got.headers["content-type"] == "image/webp" and got.content == WEBP and "max-age" in got.headers["cache-control"] and got.headers["x-content-type-options"] == "nosniff"
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["photo_ver"] == 1
    assert (await client.put(f"/v1/events/{e['id']}/photo", headers=headers(), content=PNG)).json()["type"] == "image/png"  # a new version each time
    assert (await client.get(f"/v1/events/{e['id']}", headers=headers())).json()["photo_ver"] == 2
    assert (await client.delete(f"/v1/events/{e['id']}/photo", headers=headers())).status_code == 204
    assert (await client.get(f"/v1/public/events/{e['slug']}/photo")).status_code == 404 and (await client.get(f"/v1/public/events/{e['slug']}")).json()["photo_ver"] == 0


async def test_heavy_wrong_or_empty_images_are_refused_in_french(client):
    e = await make_event(client)
    url = f"/v1/events/{e['id']}/photo"
    r = await client.put(url, headers=headers(), content=WEBP + b"x" * 300_000)
    assert r.status_code == 400 and r.json()["detail"] == "image_too_large" and "300 Ko" in r.json()["message"]
    assert (await client.put(url, headers=headers(), content=b"GIF89a" + b"x" * 100)).json()["detail"] == "image_format"
    assert (await client.put(url, headers=headers(), content=b"<svg onload=alert(1)>")).json()["detail"] == "image_format"  # no SVG: it can run scripts
    assert (await client.put(url, headers=headers(), content=b"")).json()["detail"] == "empty_image"


async def test_only_those_who_edit_the_event_set_its_photo_and_drafts_are_not_public(client):
    e = await make_event(client)
    await client.post(f"/v1/events/{e['id']}/members", headers=headers(), json={"phone": "+2250702000003", "display_name": "Cousin", "role": "member"})
    assert (await client.put(f"/v1/events/{e['id']}/photo", headers=headers("+2250702000003"), content=WEBP)).status_code == 403  # a plain member cannot
    assert (await client.put(f"/v1/events/{e['id']}/photo", headers=headers("+2250709999001"), content=WEBP)).status_code == 404  # a stranger cannot even see it exists
    d = await make_event(client, publish=False)
    await client.put(f"/v1/events/{d['id']}/photo", headers=headers(), content=WEBP)
    assert (await client.get(f"/v1/public/events/{d['slug']}/photo")).status_code == 404  # a draft's picture is private


async def test_music_is_silent_by_default_and_belongs_to_the_events_tone(client):
    assert (await make_event(client))["music"] is None
    assert (await make_event(client, music="kora"))["music"] == "kora"
    assert (await make_event(client, kind="funeral", music="recueil"))["music"] == "recueil"
    for kind, track in (("wedding", "recueil"), ("funeral", "kora"), ("funeral", "fete"), ("wedding", "../etc")):
        r = await client.post("/v1/events", headers=headers(), json={"kind": kind, "title": "Un titre", "host_names": "A & B", "music": track})
        assert r.status_code == 422, (kind, track)


async def test_music_can_be_changed_and_switched_off_later(client):
    e = await make_event(client)
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"music": "fete"})).json()["music"] == "fete"
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["music"] == "fete"
    r = await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"music": "recueil"})
    assert r.status_code == 400 and r.json()["detail"] == "music_not_for_this_event"
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"title": "Autre titre"})).json()["music"] == "fete"  # not mentioned: untouched
    assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"clear_music": True})).json()["music"] is None
    assert (await client.get(f"/v1/public/events/{e['slug']}")).json()["music"] is None
