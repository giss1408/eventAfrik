from tests.conftest import admin_headers, headers

V = {"business_name": "Traiteur Chez Mariam", "category": "traiteur", "city": "Abidjan", "description": "Grands volumes, cuisine ivoirienne", "contact_phone": "0701020304"}
MARIAM = "+2250705050505"


async def _verified(client, phone=MARIAM, **over) -> dict:
    v = (await client.post("/v1/vendor/me", headers=headers(phone), json={**V, **over})).json()
    vid = (await client.get("/v1/admin/vendors", headers=admin_headers())).json()
    vid = next(x["id"] for x in vid if x["slug"] == v["slug"])
    assert (await client.post(f"/v1/admin/vendors/{vid}/verify", headers=admin_headers())).status_code == 200
    return v


async def test_vendor_is_listed_only_after_verification(client):
    r = await client.post("/v1/vendor/me", headers=headers(MARIAM), json=V)
    assert r.status_code == 201 and r.json()["status"] == "pending"
    assert (await client.post("/v1/vendor/me", headers=headers(MARIAM), json=V)).status_code == 409
    assert (await client.get("/v1/vendors")).json()["items"] == []
    assert (await client.get(f"/v1/vendors/{r.json()['slug']}")).status_code == 404
    await _verified(client, "+2250706060606", business_name="Fleurs de Cocody", category="fleuriste")
    names = [v["business_name"] for v in (await client.get("/v1/vendors")).json()["items"]]
    assert names == ["Fleurs de Cocody"]


async def test_directory_filters_and_availability(client):
    v = await _verified(client)
    await _verified(client, "+2250706060606", business_name="Fleurs de Cocody", category="fleuriste", city="Abidjan")
    assert len((await client.get("/v1/vendors?category=traiteur")).json()["items"]) == 1
    assert len((await client.get("/v1/vendors?city=abi")).json()["items"]) == 2
    assert (await client.get("/v1/vendors?city=%25")).json()["items"] == []  # wildcards are literal
    r = await client.put("/v1/vendor/me/blocked-dates", headers=headers(MARIAM), json={"add": ["2027-07-12", "2027-07-13", "2027-07-12"]})
    assert r.status_code == 200
    free = (await client.get("/v1/vendors?available_on=2027-07-12")).json()["items"]
    assert [x["business_name"] for x in free] == ["Fleurs de Cocody"]  # the organizer only sees who can serve her date
    av = (await client.get(f"/v1/vendors/{v['slug']}/availability?from=2027-07-01&to=2027-07-31")).json()
    assert av["unavailable"] == ["2027-07-12", "2027-07-13"]
    await client.put("/v1/vendor/me/blocked-dates", headers=headers(MARIAM), json={"remove": ["2027-07-12"]})
    assert (await client.get(f"/v1/vendors/{v['slug']}/availability?from=2027-07-01&to=2027-07-31")).json()["unavailable"] == ["2027-07-13"]
    assert (await client.get(f"/v1/vendors/{v['slug']}/availability?from=2027-01-01&to=2029-01-01")).status_code == 400


async def test_suspended_vendor_disappears_and_only_admins_moderate(client):
    v = await _verified(client)
    vid = (await client.get("/v1/admin/vendors?status=verified", headers=admin_headers())).json()[0]["id"]
    assert (await client.post(f"/v1/admin/vendors/{vid}/suspend", headers=headers(MARIAM))).status_code == 403
    assert (await client.post(f"/v1/admin/vendors/{vid}/suspend", headers=admin_headers())).status_code == 200
    assert (await client.get(f"/v1/vendors/{v['slug']}")).status_code == 404


async def test_vendor_profile_validation(client):
    assert (await client.post("/v1/vendor/me", headers=headers(MARIAM), json={**V, "category": "magie"})).status_code == 422
    assert (await client.post("/v1/vendor/me", headers=headers(MARIAM), json={**V, "contact_phone": "abc"})).status_code == 422
    assert (await client.get("/v1/vendor/me", headers=headers(MARIAM))).json()["detail"] == "no_vendor_profile"


async def test_vendor_reads_her_own_calendar_before_verification(client):
    await client.post("/v1/vendor/me", headers=headers(MARIAM), json=V)  # still pending
    await client.put("/v1/vendor/me/blocked-dates", headers=headers(MARIAM), json={"add": ["2027-07-12", "2027-08-01"]})
    r = await client.get("/v1/vendor/me/blocked-dates?from=2027-07-01&to=2027-07-31", headers=headers(MARIAM))
    assert r.status_code == 200 and r.json()["blocked"] == ["2027-07-12"]
    assert (await client.get("/v1/vendor/me/blocked-dates?from=2027-01-01&to=2029-01-01", headers=headers(MARIAM))).status_code == 400
    # someone without a profile gets a clear answer, and nobody reads another vendor's calendar through this route
    assert (await client.get("/v1/vendor/me/blocked-dates", headers=headers("+2250709999001"))).json()["detail"] == "no_vendor_profile"
