"""The seating chart: tables, who sits where, known tensions, a suggestion, and the printable list. Everything is scoped to one event."""

import csv
import io

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, NotFound
from app.models import Guest, SeatRule, SeatTable
from app.schemas import AssignIn, RuleIn, TableIn, TablePatch
from app.services import access, audit
from app.services.seating import conflicts_at, seats, suggest

router = APIRouter(prefix="/v1/events/{event_id}/seating", tags=["seating"])
MAX_TABLES = 60


async def _tables(db: AsyncSession, event_id: int) -> list[SeatTable]:
    return list((await db.scalars(select(SeatTable).where(SeatTable.event_id == event_id).order_by(SeatTable.position, SeatTable.id))).all())


async def _guests(db: AsyncSession, event_id: int) -> list[Guest]:
    return list((await db.scalars(select(Guest).where(Guest.event_id == event_id).order_by(Guest.group_label, Guest.display_name, Guest.id))).all())


async def _rules(db: AsyncSession, event_id: int) -> list[SeatRule]:
    return list((await db.scalars(select(SeatRule).where(SeatRule.event_id == event_id).order_by(SeatRule.id))).all())


def _guest_out(g: Guest) -> dict:
    return {"id": g.id, "name": g.display_name, "group": g.group_label, "seats": seats(g), "rsvp": g.rsvp}


async def board(db: AsyncSession, event_id: int) -> dict:
    tables, guests, rules = await _tables(db, event_id), await _guests(db, event_id), await _rules(db, event_id)
    by_table: dict[int, list[Guest]] = {t.id: [] for t in tables}
    loose = []
    for g in guests:
        if g.table_id in by_table:
            by_table[g.table_id].append(g)
        elif seats(g) > 0:
            loose.append(g)
    out_tables = []
    for t in tables:
        used = sum(seats(g) for g in by_table[t.id])
        out_tables.append({"id": t.id, "name": t.name, "capacity": t.capacity, "used": used, "over": max(0, used - t.capacity), "guests": [_guest_out(g) for g in by_table[t.id]],
                           "conflicts": [{"a": a, "b": b} for a, b in conflicts_at(by_table[t.id], rules)]})
    return {
        "tables": out_tables, "unassigned": [_guest_out(g) for g in loose],
        "rules": [{"id": r.id, "kind": r.kind, "a_group": r.a_group, "b_group": r.b_group} for r in rules],
        "groups": sorted({g.group_label for g in guests if g.group_label}),
        "totals": {"capacity": sum(t.capacity for t in tables), "seated": sum(t["used"] for t in out_tables), "unseated": sum(seats(g) for g in loose),
                   "conflicts": sum(len(t["conflicts"]) for t in out_tables), "over_capacity": sum(t["over"] for t in out_tables)},
    }


@router.get("")
async def get_board(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    out = await board(db, event_id)
    await db.commit()
    return out


@router.post("/tables", status_code=201)
async def add_table(event_id: int, body: TableIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    n = await db.scalar(select(func.count()).select_from(SeatTable).where(SeatTable.event_id == event_id))
    if n >= MAX_TABLES:
        raise BadRequest("too_many_tables", f"Un plan compte {MAX_TABLES} tables au plus.")
    t = SeatTable(event_id=event_id, name=body.name, capacity=body.capacity, position=n)
    db.add(t)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("table_name_taken", "Une table porte déjà ce nom.") from None
    audit.record(db, actor=str(m.id), action="seating.table_added", event_id=event_id, entity="table", entity_id=t.id)
    await db.commit()
    return {"id": t.id, "name": t.name, "capacity": t.capacity}


@router.post("/tables/bulk", status_code=201)
async def add_tables(event_id: int, count: int, capacity: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Ten tables of ten in one go: 'Table 1' to 'Table 10'. The usual start of a plan."""
    await access.load(db, m, event_id, access.GUESTS)
    if not (1 <= count <= MAX_TABLES and 1 <= capacity <= 40):
        raise BadRequest("bad_bulk", "Entre 1 et 60 tables, de 1 à 40 places.")
    have = await _tables(db, event_id)
    if len(have) + count > MAX_TABLES:
        raise BadRequest("too_many_tables", f"Un plan compte {MAX_TABLES} tables au plus.")
    names = {t.name for t in have}
    n, made = len(have), 0
    while made < count:
        n += 1
        if f"Table {n}" in names:
            continue
        db.add(SeatTable(event_id=event_id, name=f"Table {n}", capacity=capacity, position=len(have) + made))
        made += 1
    audit.record(db, actor=str(m.id), action="seating.tables_added", event_id=event_id, count=count)
    await db.commit()
    return {"created": made}


async def _table(db: AsyncSession, event_id: int, tid: int) -> SeatTable:
    t = await db.scalar(select(SeatTable).where(SeatTable.id == tid, SeatTable.event_id == event_id))
    if t is None:
        raise NotFound()
    return t


@router.patch("/tables/{table_id}")
async def patch_table(event_id: int, table_id: int, body: TablePatch, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    t = await _table(db, event_id, table_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(t, k, v)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("table_name_taken", "Une table porte déjà ce nom.") from None
    await db.commit()
    return {"id": t.id, "name": t.name, "capacity": t.capacity}


@router.delete("/tables/{table_id}", status_code=204)
async def delete_table(event_id: int, table_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """Its guests go back to the list of those without a table."""
    await access.load(db, m, event_id, access.GUESTS)
    t = await _table(db, event_id, table_id)
    await db.execute(update(Guest).where(Guest.table_id == t.id).values(table_id=None))
    await db.delete(t)
    audit.record(db, actor=str(m.id), action="seating.table_deleted", event_id=event_id, entity="table", entity_id=table_id)
    await db.commit()
    return Response(status_code=204)


@router.put("/guests/{guest_id}")
async def assign(event_id: int, guest_id: int, body: AssignIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Put a guest at a table (or back to nobody). Going over the table's capacity is allowed, and shown, because a plan is often squeezed on the day."""
    await access.load(db, m, event_id, access.GUESTS)
    g = await db.scalar(select(Guest).where(Guest.id == guest_id, Guest.event_id == event_id))
    if g is None:
        raise NotFound()
    if body.table_id is not None:
        await _table(db, event_id, body.table_id)  # a table of ANOTHER event is a 404, never an assignment
    g.table_id = body.table_id
    await db.commit()
    return await board(db, event_id)


@router.post("/rules", status_code=201)
async def add_rule(event_id: int, body: RuleIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    # group names are matched without regard to case, and stored the way the guests' own label is spelled
    spelled = {(g.group_label or "").strip().lower(): g.group_label for g in await _guests(db, event_id) if g.group_label}
    a, b = sorted((spelled.get(body.a_group.strip().lower(), body.a_group), spelled.get(body.b_group.strip().lower(), body.b_group)), key=str.lower)
    if any(r.kind == body.kind and {r.a_group.lower(), r.b_group.lower()} == {a.lower(), b.lower()} for r in await _rules(db, event_id)):
        raise Conflict("rule_exists", "Cette règle existe déjà.")
    db.add(SeatRule(event_id=event_id, kind=body.kind, a_group=a, b_group=b))
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("rule_exists", "Cette règle existe déjà.") from None
    audit.record(db, actor=str(m.id), action="seating.rule_added", event_id=event_id, kind=body.kind)
    await db.commit()
    return await board(db, event_id)


@router.delete("/rules/{rule_id}")
async def delete_rule(event_id: int, rule_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    r = await db.scalar(select(SeatRule).where(SeatRule.id == rule_id, SeatRule.event_id == event_id))
    if r is None:
        raise NotFound()
    await db.delete(r)
    await db.commit()
    return await board(db, event_id)


@router.post("/auto")
async def auto(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Seat everyone who has no table yet, group by group. Whoever is already seated stays. Nothing here is final: move anyone afterwards."""
    await access.load(db, m, event_id, access.GUESTS)
    tables, guests, rules = await _tables(db, event_id), await _guests(db, event_id), await _rules(db, event_id)
    if not tables:
        raise BadRequest("no_tables", "Créez d'abord vos tables.")
    plan = suggest(tables, guests, rules)
    by_id = {g.id: g for g in guests}
    for gid, tid in plan.placements.items():
        by_id[gid].table_id = tid
    audit.record(db, actor=str(m.id), action="seating.auto", event_id=event_id, placed=len(plan.placements), unplaced=len(plan.unplaced))
    await db.commit()
    out = await board(db, event_id)
    out["auto"] = {"placed": len(plan.placements), "unplaced": len(plan.unplaced)}
    return out


@router.post("/clear")
async def clear(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.GUESTS)
    await db.execute(update(Guest).where(Guest.event_id == event_id).values(table_id=None))
    audit.record(db, actor=str(m.id), action="seating.cleared", event_id=event_id)
    await db.commit()
    return await board(db, event_id)


def _cell(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/plan.csv")
async def plan_csv(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """For the venue and the door: one line per guest with her table. Opens in Excel."""
    a = await access.load(db, m, event_id, access.GUESTS)
    b = await board(db, event_id)
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Table", "Invité", "Groupe", "Places"])
    for t in b["tables"]:
        for g in t["guests"]:
            w.writerow([_cell(t["name"]), _cell(g["name"]), _cell(g["group"]), g["seats"]])
    for g in b["unassigned"]:
        w.writerow(["(sans table)", _cell(g["name"]), _cell(g["group"]), g["seats"]])
    await db.commit()
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="plan-de-table-{a.event.slug}.csv"'})
