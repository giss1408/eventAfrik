from tests.conftest import OWNER, STRANGER, headers, make_event

MEMBER = "+2250702000003"


async def guests(client, e, rows):
    r = await client.post(f"/v1/events/{e['id']}/guests", headers=headers(), json={"guests": [{"display_name": n, "group_label": g, "party_size": p} for n, g, p in rows]})
    return {x["display_name"]: x["id"] for x in r.json()["created"]}


async def tables(client, e, count=3, cap=4):
    assert (await client.post(f"/v1/events/{e['id']}/seating/tables/bulk?count={count}&capacity={cap}", headers=headers())).status_code == 201


def S(e):
    return f"/v1/events/{e['id']}/seating"


async def test_empty_board_then_bulk_tables_and_unassigned_guests(client):
    e = await make_event(client)
    ids = await guests(client, e, [("Awa", "Koné", 2), ("Yao", "Koné", 1)])
    b = (await client.get(S(e), headers=headers())).json()
    assert b["tables"] == [] and len(b["unassigned"]) == 2 and b["totals"]["unseated"] == 3
    await tables(client, e)
    b = (await client.get(S(e), headers=headers())).json()
    assert [t["name"] for t in b["tables"]] == ["Table 1", "Table 2", "Table 3"] and b["totals"]["capacity"] == 12 and b["groups"] == ["Koné"]
    assert (await client.post(f"{S(e)}/tables/bulk?count=99&capacity=4", headers=headers())).status_code == 400
    assert (await client.post(f"{S(e)}/tables", headers=headers(), json={"name": "Table 1", "capacity": 8})).json()["detail"] == "table_name_taken"


async def test_drag_a_guest_to_a_table_and_back_with_capacity_shown(client):
    e = await make_event(client)
    ids = await guests(client, e, [("Awa", "Koné", 3), ("Yao", "Koné", 3)])
    await tables(client, e, 2, 4)
    t1 = (await client.get(S(e), headers=headers())).json()["tables"][0]["id"]
    b = (await client.put(f"{S(e)}/guests/{ids['Awa']}", headers=headers(), json={"table_id": t1})).json()
    assert b["tables"][0]["used"] == 3 and b["tables"][0]["over"] == 0 and len(b["unassigned"]) == 1
    b = (await client.put(f"{S(e)}/guests/{ids['Yao']}", headers=headers(), json={"table_id": t1})).json()
    assert b["tables"][0]["used"] == 6 and b["tables"][0]["over"] == 2 and b["totals"]["over_capacity"] == 2  # squeezed, and said so
    b = (await client.put(f"{S(e)}/guests/{ids['Yao']}", headers=headers(), json={"table_id": None})).json()
    assert b["tables"][0]["used"] == 3 and b["totals"]["over_capacity"] == 0


async def test_an_rsvp_no_takes_no_seat_and_a_yes_takes_what_was_confirmed(client):
    e = await make_event(client)
    ids = await guests(client, e, [("Awa", None, 4), ("Yao", None, 2)])
    g = (await client.get(f"/v1/events/{e['id']}/guests?links=true", headers=headers())).json()["items"]
    tok = {x["display_name"]: x["link"].rsplit("/", 1)[1] for x in g}
    await client.post(f"/v1/public/invitations/{tok['Awa']}/rsvp", json={"answer": "yes", "party": 2})
    await client.post(f"/v1/public/invitations/{tok['Yao']}/rsvp", json={"answer": "no"})
    b = (await client.get(S(e), headers=headers())).json()
    assert [(x["name"], x["seats"]) for x in b["unassigned"]] == [("Awa", 2)] and b["totals"]["unseated"] == 2  # Yao is not on the plan at all


async def test_known_tensions_raise_a_conflict_alert(client):
    e = await make_event(client)
    ids = await guests(client, e, [("Awa", "Famille Koné", 1), ("Moussa", "Famille Traoré", 1)])
    await tables(client, e, 1, 8)
    t = (await client.get(S(e), headers=headers())).json()["tables"][0]["id"]
    await client.put(f"{S(e)}/guests/{ids['Awa']}", headers=headers(), json={"table_id": t})
    await client.put(f"{S(e)}/guests/{ids['Moussa']}", headers=headers(), json={"table_id": t})
    assert (await client.get(S(e), headers=headers())).json()["totals"]["conflicts"] == 0
    b = (await client.post(f"{S(e)}/rules", headers=headers(), json={"kind": "apart", "a_group": "Famille Traoré", "b_group": "famille koné"})).json()
    assert b["totals"]["conflicts"] == 1 and b["tables"][0]["conflicts"][0] in ({"a": "Famille Koné", "b": "Famille Traoré"}, {"a": "Famille Traoré", "b": "Famille Koné"})
    assert {b["rules"][0]["a_group"], b["rules"][0]["b_group"]} == {"Famille Koné", "Famille Traoré"}  # stored as the guests spell them, not as typed
    assert (await client.post(f"{S(e)}/rules", headers=headers(), json={"kind": "apart", "a_group": "Famille Koné", "b_group": "Famille Traoré"})).json()["detail"] == "rule_exists"
    assert (await client.post(f"{S(e)}/rules", headers=headers(), json={"kind": "apart", "a_group": "Koné", "b_group": "koné"})).status_code == 422
    rid = b["rules"][0]["id"]
    assert (await client.delete(f"{S(e)}/rules/{rid}", headers=headers())).json()["totals"]["conflicts"] == 0


async def test_automatic_suggestion_keeps_groups_together_and_tensions_apart(client):
    e = await make_event(client)
    await guests(client, e, [("A1", "Koné", 2), ("A2", "Koné", 2), ("B1", "Traoré", 2), ("B2", "Traoré", 2), ("C1", "Amis", 1), ("C2", "Amis", 1)])
    await tables(client, e, 3, 4)
    await client.post(f"{S(e)}/rules", headers=headers(), json={"kind": "apart", "a_group": "Koné", "b_group": "Traoré"})
    b = (await client.post(f"{S(e)}/auto", headers=headers())).json()
    assert b["auto"] == {"placed": 6, "unplaced": 0} and b["totals"]["unseated"] == 0 and b["totals"]["conflicts"] == 0 and b["totals"]["over_capacity"] == 0
    where = {g["group"]: {t["name"] for t in b["tables"] if any(x["group"] == g["group"] for x in t["guests"])} for t in b["tables"] for g in t["guests"]}
    assert len(where["Koné"]) == 1 and len(where["Traoré"]) == 1 and where["Koné"] != where["Traoré"]
    # running it again changes nothing: whoever is seated stays
    again = (await client.post(f"{S(e)}/auto", headers=headers())).json()
    assert again["auto"]["placed"] == 0


async def test_auto_needs_tables_and_reports_who_could_not_be_placed(client):
    e = await make_event(client)
    await guests(client, e, [("Aa", "Gg", 3), ("Bb", "Hh", 3)])
    assert (await client.post(f"{S(e)}/auto", headers=headers())).json()["detail"] == "no_tables"
    await client.post(f"{S(e)}/tables", headers=headers(), json={"name": "Petite", "capacity": 3})
    b = (await client.post(f"{S(e)}/auto", headers=headers())).json()
    assert b["auto"] == {"placed": 1, "unplaced": 1} and b["totals"]["unseated"] == 3


async def test_deleting_a_table_frees_its_guests_and_clear_empties_the_plan(client):
    e = await make_event(client)
    await guests(client, e, [("Aa", "Gg", 2), ("Bb", "Gg", 2)])
    await tables(client, e, 2, 4)
    await client.post(f"{S(e)}/auto", headers=headers())
    b = (await client.get(S(e), headers=headers())).json()
    t = next(t for t in b["tables"] if t["guests"])
    assert (await client.delete(f"{S(e)}/tables/{t['id']}", headers=headers())).status_code == 204
    b = (await client.get(S(e), headers=headers())).json()
    assert len(b["tables"]) == 1 and b["totals"]["unseated"] == 4
    await client.post(f"{S(e)}/auto", headers=headers())
    assert (await client.post(f"{S(e)}/clear", headers=headers())).json()["totals"]["seated"] == 0


async def test_csv_lists_every_guest_with_her_table_and_is_excel_safe(client):
    e = await make_event(client)
    await guests(client, e, [("=SUM(A1)", "Koné", 1), ("Awa", "Amis", 2)])
    await tables(client, e, 1, 6)
    await client.post(f"{S(e)}/auto", headers=headers())
    r = await client.get(f"{S(e)}/plan.csv", headers=headers())
    assert r.status_code == 200 and r.text.startswith("﻿Table;Invité") and "Table 1;'=SUM(A1);Koné;1" in r.text and "Table 1;Awa;Amis;2" in r.text


async def test_event_isolation_and_roles(client):
    a = await make_event(client)
    b = await make_event(client, phone="+2250703030303")
    await guests(client, a, [("Awa", "G", 1)])
    await tables(client, a, 1, 4)
    await client.post(f"/v1/events/{b['id']}/seating/tables", headers=headers("+2250703030303"), json={"name": "B1", "capacity": 4})
    tb = (await client.get(S(b), headers=headers("+2250703030303"))).json()["tables"][0]["id"]
    ga = (await client.get(S(a), headers=headers())).json()["unassigned"][0]["id"]
    # organizer B cannot read A's plan, and cannot seat A's guest, nor seat his own guest at A's table
    assert (await client.get(S(a), headers=headers("+2250703030303"))).status_code == 404
    assert (await client.put(f"{S(b)}/guests/{ga}", headers=headers("+2250703030303"), json={"table_id": tb})).status_code == 404
    ta = (await client.get(S(a), headers=headers())).json()["tables"][0]["id"]
    gb = (await client.post(f"/v1/events/{b['id']}/guests", headers=headers("+2250703030303"), json={"guests": [{"display_name": "Yao"}]})).json()["created"][0]["id"]
    assert (await client.put(f"{S(b)}/guests/{gb}", headers=headers("+2250703030303"), json={"table_id": ta})).status_code == 404
    assert (await client.get(S(a), headers=headers(STRANGER))).status_code == 404
    assert (await client.delete(f"{S(a)}/tables/{ta}", headers=headers("+2250703030303"))).status_code == 404
    # the treasurer sees money, not the plan: she is not in the guests' roles
    await client.post(f"/v1/events/{a['id']}/members", headers=headers(), json={"phone": "+2250702000002", "display_name": "Trésorier", "role": "treasurer"})
    assert (await client.get(S(a), headers=headers("+2250702000002"))).status_code == 403
