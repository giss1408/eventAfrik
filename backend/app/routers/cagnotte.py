"""Organizer side of the money: balance, ledger, condolence-message moderation, withdrawals with the signatures the event kind requires."""

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from regisse_kit.phone import mask_phone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.deps import Me, current_me
from app.errors import BadRequest, Conflict, Forbidden, NotFound
from app.kinds import requesters, signers
from app.kinds import OPERATOR_NAMES
from app.models import Contribution, DirectTransfer, EventMember, Wallet, Withdrawal, WithdrawalSignature
from app.schemas import MessageModeration, WithdrawalIn
from app.services import access, audit, ledger

router = APIRouter(prefix="/v1", tags=["cagnotte"])


def _suspended(a: access.Access) -> None:
    if a.event.status == "suspended":
        raise Forbidden("event_suspended", "Cet événement est suspendu par l'équipe eventAfrik.")


@router.get("/events/{event_id}/cagnotte")
async def cagnotte(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    b = await ledger.balance(db, event_id)
    await db.commit()
    return {**b, "goal_xof": a.event.cagnotte_goal_xof, "currency": "XOF", "direct": get_settings().direct, "signers_required": list(signers(a.event.kind)), "can_request": a.member.role in requesters(a.event.kind)}


def contribution_row(c: Contribution) -> dict:
    return {"id": c.id, "ref": c.public_ref, "status": c.status, "amount_xof": c.amount_xof, "currency": c.currency, "amount_minor": c.amount_minor, "method": c.method, "fee_xof": c.fee_xof, "net_xof": c.amount_xof - c.fee_xof if c.status == "succeeded" else 0,
            "donor_name": c.donor_name, "anonymous": c.is_anonymous, "donor_phone": mask_phone(security.decrypt(c.donor_phone_enc)) if c.donor_phone_enc else None,
            "message": c.message, "message_status": c.message_status, "created_at": c.created_at, "completed_at": c.completed_at}


@router.get("/events/{event_id}/contributions")
async def contributions(event_id: int, status: str | None = Query(default=None, pattern="^(pending|declared|succeeded|failed|expired|disputed)$"),
                        limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    await access.load(db, m, event_id, access.MONEY_VIEW)
    q = select(Contribution).where(Contribution.event_id == event_id)
    if status:
        q = q.where(Contribution.status == status)
    rows = (await db.scalars(q.order_by(Contribution.id.desc()).limit(limit).offset(offset))).all()
    await db.commit()
    return {"items": [contribution_row(c) for c in rows]}


def _csv_cell(v) -> str:
    """CSV injection: a cell starting with = + - @ would run as a formula when opened in Excel."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/events/{event_id}/contributions.csv")
async def contributions_csv(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> Response:
    """The family's (or the company's) accountable record: opens in Excel, one row per payment, commission shown."""
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    rows = (await db.scalars(select(Contribution).where(Contribution.event_id == event_id, Contribution.status == "succeeded").order_by(Contribution.completed_at))).all()
    direct_operator = dict((await db.execute(select(DirectTransfer.contribution_id, Wallet.operator).join(Wallet, Wallet.id == DirectTransfer.wallet_id).where(Wallet.event_id == event_id))).all())
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Reçu", "Date", "Donateur", "Montant FCFA", "Commission FCFA", "Net FCFA", "Moyen", "Montant payé", "Message"])
    for c in rows:
        w.writerow([f"EA-{c.public_ref[:8]}", c.completed_at.strftime("%Y-%m-%d %H:%M"), _csv_cell("Anonyme" if c.is_anonymous or not c.donor_name else c.donor_name), c.amount_xof, c.fee_xof, c.amount_xof - c.fee_xof,
                    f"Direct ({OPERATOR_NAMES[direct_operator[c.id]]})" if c.id in direct_operator else {"mobile_money": "Mobile Money", "card": "Carte", "ussd": "USSD"}.get(c.method, c.method), f"{c.amount_minor / 100:.2f} {c.currency}" if c.currency != "XOF" else "",
                    _csv_cell(c.message if c.message_status == "approved" else "")])
    audit.record(db, actor=str(m.id), action="ledger.exported", event_id=event_id, entity="event", entity_id=event_id)
    await db.commit()
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="cagnotte-{a.event.slug}.csv"'})


@router.put("/events/{event_id}/contributions/{contribution_id}/message")
async def moderate(event_id: int, contribution_id: int, body: MessageModeration, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """The family approves or hides a message before the public sees it (strict moderation of the livre d'or)."""
    await access.load(db, m, event_id, access.EDIT)
    c = await db.scalar(select(Contribution).where(Contribution.id == contribution_id, Contribution.event_id == event_id))
    if c is None or not c.message:
        raise NotFound()
    c.message_status = "approved" if body.visible else "hidden"
    audit.record(db, actor=str(m.id), action="message.moderated", event_id=event_id, entity="contribution", entity_id=c.id, visible=body.visible)
    await db.commit()
    return contribution_row(c)


# ---- withdrawals ----------------------------------------------------------------------------------------------------------------------

async def _sigs(db: AsyncSession, wid: int) -> list[WithdrawalSignature]:
    return list((await db.scalars(select(WithdrawalSignature).where(WithdrawalSignature.withdrawal_id == wid).order_by(WithdrawalSignature.id))).all())


async def withdrawal_out(db: AsyncSession, w: Withdrawal, kind: str) -> dict:
    sigs = await _sigs(db, w.id)
    done = {s.role for s in sigs if s.decision == "approve"}
    return {"id": w.id, "amount_xof": w.amount_xof, "provider": w.provider, "wallet": w.wallet_masked, "reason": w.reason, "status": w.status, "created_at": w.created_at, "decided_at": w.decided_at,
            "paid_at": w.paid_at, "signed_by_roles": sorted(done), "waiting_for_roles": [r for r in signers(kind) if r not in done] if w.status == "requested" else []}


async def _finalise(db: AsyncSession, w: Withdrawal, kind: str) -> None:
    done = {s.role for s in await _sigs(db, w.id) if s.decision == "approve"}
    if set(signers(kind)) <= done:
        w.status, w.decided_at = "approved", datetime.now().astimezone()


@router.post("/events/{event_id}/withdrawals", status_code=201)
async def request_withdrawal(event_id: int, body: WithdrawalIn, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Money leaves only with step-up (password re-proved minutes ago, live session), under a row lock so two requests cannot spend the same balance."""
    a = await access.load(db, m, event_id, access.MONEY_VIEW, for_update=True)
    _suspended(a)
    if a.member.role not in requesters(a.event.kind):
        raise Forbidden("forbidden_role", "Seuls le chef de famille ou le trésorier peuvent demander un retrait." if a.event.kind == "funeral" else "Seul l'organisateur principal peut demander un retrait.")
    await m.require_recent_password()
    s = get_settings()
    if body.amount_xof < s.withdrawal_min_xof:
        raise BadRequest("amount_too_small", f"Le retrait minimum est de {s.withdrawal_min_xof} FCFA.")
    b = await ledger.balance(db, event_id)
    if body.amount_xof > b["available_xof"]:
        raise BadRequest("insufficient_balance", f"Solde disponible : {b['available_xof']} FCFA.")
    w = Withdrawal(event_id=event_id, requested_by=a.member.id, amount_xof=body.amount_xof, provider=body.provider, wallet_enc=security.encrypt(body.wallet_phone),
                   wallet_masked=mask_phone(body.wallet_phone), reason=body.reason)
    db.add(w)
    await db.flush()
    db.add(WithdrawalSignature(withdrawal_id=w.id, member_id=a.member.id, role=a.member.role, decision="approve"))  # asking is the first signature
    await db.flush()
    await _finalise(db, w, a.event.kind)
    audit.record(db, actor=str(m.id), action="withdrawal.requested", event_id=event_id, entity="withdrawal", entity_id=w.id, amount=w.amount_xof, provider=w.provider)
    await db.commit()
    return await withdrawal_out(db, w, a.event.kind)


@router.get("/events/{event_id}/withdrawals")
async def list_withdrawals(event_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> list[dict]:
    a = await access.load(db, m, event_id, access.MONEY_VIEW)
    rows = (await db.scalars(select(Withdrawal).where(Withdrawal.event_id == event_id).order_by(Withdrawal.id.desc()))).all()
    out = [await withdrawal_out(db, w, a.event.kind) for w in rows]
    await db.commit()
    return out


async def _open_withdrawal(db: AsyncSession, event_id: int, wid: int) -> Withdrawal:
    w = await db.scalar(select(Withdrawal).where(Withdrawal.id == wid, Withdrawal.event_id == event_id).with_for_update())
    if w is None:
        raise NotFound()
    if w.status != "requested":
        raise Conflict("not_pending", "Cette demande n'est plus en attente.")
    return w


@router.post("/events/{event_id}/withdrawals/{withdrawal_id}/approve")
async def approve(event_id: int, withdrawal_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.MONEY_VIEW, for_update=True)
    _suspended(a)
    w = await _open_withdrawal(db, event_id, withdrawal_id)
    if a.member.role not in signers(a.event.kind):
        raise Forbidden("forbidden_role", "Votre rôle ne permet pas de signer ce retrait.")
    await m.require_recent_password()
    sigs = await _sigs(db, w.id)
    if any(x.member_id == a.member.id for x in sigs) or any(x.role == a.member.role for x in sigs):
        raise Conflict("already_signed", "Cette signature est déjà enregistrée.")
    db.add(WithdrawalSignature(withdrawal_id=w.id, member_id=a.member.id, role=a.member.role, decision="approve"))
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("already_signed", "Cette signature est déjà enregistrée.") from None
    if (await ledger.balance(db, event_id))["available_xof"] < 0:
        raise BadRequest("insufficient_balance")
    await _finalise(db, w, a.event.kind)
    audit.record(db, actor=str(m.id), action="withdrawal.signed", event_id=event_id, entity="withdrawal", entity_id=w.id, role=a.member.role, now=w.status)
    await db.commit()
    return await withdrawal_out(db, w, a.event.kind)


@router.post("/events/{event_id}/withdrawals/{withdrawal_id}/reject")
async def reject(event_id: int, withdrawal_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    """Any signer may refuse: the money stays in the cagnotte."""
    a = await access.load(db, m, event_id, access.MONEY_VIEW, for_update=True)
    w = await _open_withdrawal(db, event_id, withdrawal_id)
    if a.member.role not in signers(a.event.kind):
        raise Forbidden("forbidden_role")
    await m.require_recent_password()
    w.status, w.decided_at = "rejected", datetime.now().astimezone()
    audit.record(db, actor=str(m.id), action="withdrawal.rejected", event_id=event_id, entity="withdrawal", entity_id=w.id, role=a.member.role)
    await db.commit()
    return await withdrawal_out(db, w, a.event.kind)


@router.post("/events/{event_id}/withdrawals/{withdrawal_id}/cancel")
async def cancel(event_id: int, withdrawal_id: int, m: Me = Depends(current_me), db: AsyncSession = Depends(get_session)) -> dict:
    a = await access.load(db, m, event_id, access.MONEY_VIEW, for_update=True)
    w = await _open_withdrawal(db, event_id, withdrawal_id)
    if w.requested_by != a.member.id:
        raise Forbidden("not_requester", "Seule la personne qui a fait la demande peut l'annuler.")
    w.status, w.decided_at = "cancelled", datetime.now().astimezone()
    audit.record(db, actor=str(m.id), action="withdrawal.cancelled", event_id=event_id, entity="withdrawal", entity_id=w.id)
    await db.commit()
    return await withdrawal_out(db, w, a.event.kind)
