from tests.conftest import STRANGER, headers, make_event

WEBP = b"RIFF" + (1200).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"x" * 1190
THUMB = b"RIFF" + (300).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"y" * 290
JPEG = b"\xff\xd8\xff\xe0" + b"z" * 600


def pack(thumb=THUMB, full=WEBP) -> bytes:
    return len(thumb).to_bytes(4, "big") + thumb + full


async def setup(client, mode="open", kind="wedding", names=("Tante Awa",)):
    e = await make_event(client, kind=kind)
    if mode != "off":
        assert (await client.patch(f"/v1/events/{e['id']}", headers=headers(), json={"album_mode": mode})).json()["album_mode"] == mode
    await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": n} for n in names]})
    rows = (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers())).json()["items"]
    return e, {r["display_name"]: r["link"].rsplit("/", 1)[1] for r in rows}


def up(tok, caption=None):
    return f"/v1/public/invitations/{tok}/album" + (f"?caption={caption}" if caption else "")


async def test_the_album_is_closed_until_the_organizer_opens_it(client):
    e, tok = await setup(client, "off")
    r = await client.post(up(tok["Tante Awa"]), content=pack())
    assert r.status_code == 409 and r.json()["detail"] == "album_closed"
    assert (await client.get(f"/v1/public/events/{e['slug']}/album")).json() == {"open": False, "mode": "off", "items": []}


async def test_an_open_album_shows_a_guests_photo_at_once_with_her_first_name_only(client):
    e, tok = await setup(client, "open", names=("Tante Awa Koné",))
    r = await client.post(up(tok["Tante Awa Koné"], "Les%20mari%C3%A9s%20%C3%A0%20la%20mairie"), content=pack())
    assert r.status_code == 201 and r.json()["status"] == "approved"
    g = (await client.get(f"/v1/public/events/{e['slug']}/album")).json()
    assert g["open"] is True and len(g["items"]) == 1 and g["items"][0]["by"] == "Tante" and g["items"][0]["caption"] == "Les mariés à la mairie"
    pid = g["items"][0]["id"]
    img = await client.get(f"/v1/public/events/{e['slug']}/album/{pid}/thumb")
    assert img.status_code == 200 and img.content == THUMB and img.headers["content-type"] == "image/webp" and "max-age" in img.headers["cache-control"] and img.headers["x-content-type-options"] == "nosniff"
    assert (await client.get(f"/v1/public/events/{e['slug']}/album/{pid}/full")).content == WEBP
    assert (await client.get(f"/v1/public/events/{e['slug']}/album/{pid}/huge")).status_code == 404


async def test_a_moderated_album_hides_photos_until_approved_and_the_guest_can_see_hers_waiting(client):
    e, tok = await setup(client, "moderated", kind="funeral")
    pid = (await client.post(up(tok["Tante Awa"]), content=pack())).json()["id"]
    assert (await client.get(f"/v1/public/events/{e['slug']}/album")).json()["items"] == []
    assert (await client.get(f"/v1/public/events/{e['slug']}/album/{pid}/thumb")).status_code == 404  # not even by address
    assert (await client.get(f"/v1/public/invitations/{tok['Tante Awa']}/album")).json()["items"] == [{"id": pid, "status": "pending"}]
    org = await client.get(f"/v1/events/{e['id']}/album", headers=headers())
    assert org.json()["items"][0]["status"] == "pending" and org.json()["items"][0]["by_full"] == "Tante Awa"
    assert (await client.get(f"/v1/events/{e['id']}/album/{pid}/thumb", headers=headers())).status_code == 200  # the organizer sees it to decide
    assert (await client.put(f"/v1/events/{e['id']}/album/{pid}", headers=headers(), json={"status": "approved"})).json()["status"] == "approved"
    assert len((await client.get(f"/v1/public/events/{e['slug']}/album")).json()["items"]) == 1
    await client.put(f"/v1/events/{e['id']}/album/{pid}", headers=headers(), json={"status": "hidden"})
    assert (await client.get(f"/v1/public/events/{e['slug']}/album")).json()["items"] == []
    assert (await client.delete(f"/v1/events/{e['id']}/album/{pid}", headers=headers())).status_code == 204


async def test_pictures_are_checked_by_their_real_type_size_and_shape(client):
    e, tok = await setup(client)
    u = up(tok["Tante Awa"])
    assert (await client.post(u, content=pack(full=b"GIF89a" + b"x" * 500))).json()["detail"] == "image_format"
    assert (await client.post(u, content=pack(full=b"<svg onload=alert(1)>" + b"x" * 200))).json()["detail"] == "image_format"  # no SVG: it can run scripts
    assert (await client.post(u, content=pack(thumb=b"not an image at all"))).json()["detail"] == "image_format"
    assert (await client.post(u, content=pack(full=WEBP + b"x" * 230_000))).json()["detail"] == "image_too_large"
    assert (await client.post(u, content=pack(thumb=THUMB + b"x" * 50_000))).json()["detail"] == "image_too_large"
    assert (await client.post(u, content=b"")).json()["detail"] == "bad_upload"
    assert (await client.post(u, content=(0).to_bytes(4, "big") + WEBP)).json()["detail"] == "bad_upload"  # no thumbnail
    assert (await client.post(u, content=(99999).to_bytes(4, "big") + WEBP)).json()["detail"] == "bad_upload"  # a length that lies
    assert (await client.post(u, content=pack(full=JPEG))).status_code == 201  # JPEG is fine (old browsers)


async def test_per_guest_and_per_album_limits(client):
    e, tok = await setup(client, names=("Tante Awa", "Oncle Paul"))
    for _ in range(20):
        assert (await client.post(up(tok["Tante Awa"]), content=pack())).status_code == 201
    r = await client.post(up(tok["Tante Awa"]), content=pack())
    assert r.status_code == 409 and r.json()["detail"] == "too_many_photos"
    assert (await client.post(up(tok["Oncle Paul"]), content=pack())).status_code == 201  # others are not affected


async def test_no_upload_without_an_invitation_and_none_on_a_closed_event(client):
    e, tok = await setup(client)
    assert (await client.post(up("x" * 22), content=pack())).status_code == 404
    await client.post(f"/v1/events/{e['id']}/close", headers=headers())
    assert (await client.post(up(tok["Tante Awa"]), content=pack())).json()["detail"] == "album_closed"
    assert (await client.get(f"/v1/public/events/{e['slug']}/album")).json()["open"] is False  # viewable, no longer open to uploads


async def test_albums_are_isolated_between_events_and_only_editors_moderate(client):
    a, tok = await setup(client)
    b = await make_event(client, phone="+2250703030303")
    pid = (await client.post(up(tok["Tante Awa"]), content=pack())).json()["id"]
    assert (await client.get(f"/v1/events/{b['id']}/album/{pid}/thumb", headers=headers("+2250703030303"))).status_code == 404
    assert (await client.put(f"/v1/events/{b['id']}/album/{pid}", headers=headers("+2250703030303"), json={"status": "hidden"})).status_code == 404
    assert (await client.get(f"/v1/events/{a['id']}/album", headers=headers(STRANGER))).status_code == 404
    assert (await client.get(f"/v1/public/events/{b['slug']}/album/{pid}/thumb")).status_code == 404  # a photo of event A is not served by event B's address
    await client.post(f"/v1/events/{a['id']}/members", headers=headers(), json={"phone": "+2250702000003", "display_name": "Cousin", "role": "member"})
    assert (await client.put(f"/v1/events/{a['id']}/album/{pid}", headers=headers("+2250702000003"), json={"status": "hidden"})).status_code == 403  # a plain member can look, not decide


async def test_the_organizer_adds_photos_too_and_they_are_approved(client):
    e, _ = await setup(client, "moderated")
    r = await client.post(f"/v1/events/{e['id']}/album?caption=Pr%C3%A9paratifs", headers=headers(), content=pack())
    assert r.status_code == 201 and r.json()["status"] == "approved"
    assert (await client.get(f"/v1/public/events/{e['slug']}/album")).json()["items"][0]["caption"] == "Préparatifs"
