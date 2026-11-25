"""The seating chart: how many seats a guest takes, what clashes, and a greedy suggestion that keeps groups together and tensions apart."""

from collections import defaultdict
from dataclasses import dataclass

from app.models import Guest, SeatRule, SeatTable


def seats(g: Guest) -> int:
    """A guest who said no takes no seat; one who said yes takes the people she confirmed; everyone else takes the seats offered to her."""
    if g.rsvp == "no":
        return 0
    if g.rsvp == "yes" and g.rsvp_party is not None:
        return g.rsvp_party
    return g.party_size


def _key(label: str | None) -> str:
    return (label or "").strip().lower()


def apart_pairs(rules: list[SeatRule]) -> set[frozenset[str]]:
    return {frozenset((_key(r.a_group), _key(r.b_group))) for r in rules if r.kind == "apart"}


def together_pairs(rules: list[SeatRule]) -> set[frozenset[str]]:
    return {frozenset((_key(r.a_group), _key(r.b_group))) for r in rules if r.kind == "together"}


def conflicts_at(table_guests: list[Guest], rules: list[SeatRule]) -> list[tuple[str, str]]:
    """The (group, group) pairs seated at one table that the organizer said must be apart. Labels come back as typed by the organizer."""
    apart = apart_pairs(rules)
    shown: dict[str, str] = {}
    for g in table_guests:
        if g.group_label:
            shown.setdefault(_key(g.group_label), g.group_label)
    keys = sorted(shown)
    return [(shown[a], shown[b]) for i, a in enumerate(keys) for b in keys[i + 1:] if frozenset((a, b)) in apart]


@dataclass
class Plan:
    placements: dict[int, int]  # guest id -> table id
    unplaced: list[int]


def suggest(tables: list[SeatTable], guests: list[Guest], rules: list[SeatRule]) -> Plan:
    """Greedy and predictable. Already seated guests stay where they are. The others, group by group (biggest first):
    a whole group goes to one table with room and no 'apart' clash, preferring a table that already holds a 'together' partner or the same group;
    a group too big for any table is split across tables; whoever still finds no clash-free seat is left unplaced for a human."""
    apart, together = apart_pairs(rules), together_pairs(rules)
    free = {t.id: t.capacity for t in tables}
    groups_at: dict[int, set[str]] = {t.id: set() for t in tables}
    for g in guests:
        if g.table_id in free:
            free[g.table_id] -= seats(g)
            if g.group_label:
                groups_at[g.table_id].add(_key(g.group_label))
    todo = [g for g in guests if g.table_id is None and seats(g) > 0]
    by_group: dict[str, list[Guest]] = defaultdict(list)
    for g in todo:
        by_group[_key(g.group_label) or f"~{g.id}"].append(g)  # a guest with no group is a group of one
    order = sorted(by_group.items(), key=lambda kv: (-sum(seats(g) for g in kv[1]), kv[0]))
    placements: dict[int, int] = {}
    unplaced: list[int] = []

    def clash(tid: int, key: str) -> bool:
        return any(frozenset((key, other)) in apart for other in groups_at[tid])

    def score(tid: int, key: str) -> tuple:
        kin = key in groups_at[tid]
        friend = any(frozenset((key, o)) in together for o in groups_at[tid])
        return (0 if kin else 1 if friend else 2, free[tid], tid)  # kin first, then partners, then the tightest fit (keeps big tables for big groups)

    for key, members in order:
        need = sum(seats(g) for g in members)
        real = None if key.startswith("~") else key
        whole = [t.id for t in tables if free[t.id] >= need and not (real and clash(t.id, real))]
        if whole:
            tid = min(whole, key=lambda t: score(t, real or ""))
            for g in members:
                placements[g.id] = tid
            free[tid] -= need
            if real:
                groups_at[tid].add(real)
            continue
        for g in sorted(members, key=lambda g: -seats(g)):  # too big for one table: split, biggest parties first
            n = seats(g)
            fits = [t.id for t in tables if free[t.id] >= n and not (real and clash(t.id, real))]
            if not fits:
                unplaced.append(g.id)
                continue
            tid = min(fits, key=lambda t: score(t, real or ""))
            placements[g.id] = tid
            free[tid] -= n
            if real:
                groups_at[tid].add(real)
    return Plan(placements, unplaced)
