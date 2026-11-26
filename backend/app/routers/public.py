"""Guests and donors: no account, no app. Everything here is reachable from a WhatsApp link, so every input is hostile."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.errors import BadRequest, Conflict, NotFound
from app.kinds import TONE
from app.models import Contribution, DirectTransfer, Event, EventSession, Guest
from app.schemas import ClickIn, ContributionIn, RsvpIn
from app.services import audit, direct, fx, ledger, payments, settlement

router = APIRouter(prefix="/v1/public", tags=["public"])
_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _maps(lat, lng) -> str | None:
    return f"https://www.google.com/maps/search/?api=1&query={lat},{lng}" if lat is not None else None


async def _published(db: AsyncSession, slug: str) -> Event:
    e = await db.scalar(select(Event).where(Event.slug == slug, Event.status.in_(("published", "closed"))))
    if e is None:
        raise NotFound()
    return e


async def _sessions(db: AsyncSession, event_id: int) -> list[EventSession]:
    return list((await db.scalars(select(EventSession).where(EventSession.event_id == event_id).order_by(EventSession.starts_at))).all())


async def _page(db: AsyncSession, e: Event) -> dict:
    out = {
        "slug": e.slug, "kind": e.kind, "tone": TONE[e.kind], "title": e.title, "host_names": e.host_names, "description": e.description,
        "starts_on": e.starts_on, "death_date": e.death_date if e.kind == "funeral" else None, "city": e.city, "country": e.country, "status": e.status,
        "card_template": e.card_template, "verified": e.verified_at is not None, "photo_ver": e.photo_ver if e.photo else 0, "music": e.music, "album_mode": e.album_mode,
        "sessions": [{"id": s.id, "label": s.label, "starts_at": s.starts_at, "ends_at": s.ends_at, "venue_name": s.venue_name, "address": s.address,
                      "lat": s.lat, "lng": s.lng, "maps_url": _maps(s.lat, s.lng)} for s in await _sessions(db, e.id)],
        "cagnotte": {"enabled": e.cagnotte_enabled and e.status == "published", "goal_xof": e.cagnotte_goal_xof if e.kind != "funeral" else None},
    }
    st = get_settings()
    out["payment_options"] = {"mobile_money": True, "card": st.card_enabled, "currencies": list(fx.SUPPORTED) if st.card_enabled else ["XOF"], "rates": fx.rates() if st.card_enabled else {}, "card_extra_pct": st.card_extra_bps / 100}
    out["ussd"] = {"service_code": st.ussd_service_code, "code": e.ussd_code} if st.ussd_secret and e.ussd_code and e.cagnotte_enabled else None
    if st.direct:  # no third party: payment is offered only once the family has registered the number that receives it
        operators = [w.operator for w in await direct.active_wallets(db, event_id=e.id)]
        out["payment_options"].update(direct=True, operators=operators)
        out["cagnotte"]["enabled"] = out["cagnotte"]["enabled"] and bool(operators)
        out["ussd"] = None
    if TONE[e.kind] != "hommage":
        from app.routers.registry import public_items

        out["registry"] = await public_items(db, e.id)
    if e.cagnotte_enabled and e.show_total_public:
        n, gross = await ledger.public_total(db, e.id)
        out["cagnotte"].update(count=n, total_xof=gross)
    return out


@router.get("/events/{slug}/photo")
async def event_photo(slug: str, db: AsyncSession = Depends(get_session)) -> Response:
    """The picture on the card. Cached by browsers for an hour (the address carries a version, so a new photo shows at once)."""
    e = await _published(db, slug)
    if not e.photo:
        raise NotFound()
    return Response(e.photo, media_type=e.photo_type or "image/webp", headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.get("/events/{slug}")
async def event_page(slug: str, db: AsyncSession = Depends(get_session)) -> dict:
    return await _page(db, await _published(db, slug))


# ---- invitation + RSVP ---------------------------------------------------------------------------------------------------------------

async def _guest_by_token(db: AsyncSession, token: str, *, lock: bool = False) -> Guest:
    if not (16 <= len(token) <= 64):
        raise NotFound()
    q = select(Guest).where(Guest.token_hash == security.token_lookup(token))
    g = await db.scalar(q.with_for_update() if lock else q)
    if g is None:
        raise NotFound()
    return g


@router.get("/invitations/{token}")
async def invitation(token: str, db: AsyncSession = Depends(get_session)) -> dict:
    """Reading does not count as an opening: WhatsApp link previews and crawlers fetch this. The page calls /open once a browser renders it."""
    g = await _guest_by_token(db, token)
    e = await db.get(Event, g.event_id)
    if e.status not in ("published", "closed"):
        raise NotFound()
    return {"guest": {"display_name": g.display_name, "party_size": g.party_size, "rsvp": g.rsvp, "rsvp_party": g.rsvp_party, "rsvp_session_ids": g.rsvp_session_ids, "rsvp_note": g.rsvp_note},
            "event": await _page(db, e), "rsvp_open": e.status == "published"}


@router.post("/invitations/{token}/open", status_code=204)
async def opened(token: str, db: AsyncSession = Depends(get_session)) -> Response:
    g = await _guest_by_token(db, token, lock=True)
    now = datetime.now(timezone.utc)
    g.first_opened_at = g.first_opened_at or now
    g.last_opened_at, g.open_count = now, g.open_count + 1
    await db.commit()
    return Response(status_code=204)


@router.post("/invitations/{token}/click", status_code=204)
async def clicked(token: str, body: ClickIn, db: AsyncSession = Depends(get_session)) -> Response:
    """Which buttons a guest taps (RSVP, gift fund, map, calendar), so the organizer knows what works. Counters only, capped: no history, no address."""
    g = await _guest_by_token(db, token, lock=True)
    counts = dict(g.clicks or {})
    counts[body.target] = min(1000, int(counts.get(body.target, 0)) + 1)
    g.clicks = counts
    await db.commit()
    return Response(status_code=204)


@router.post("/invitations/{token}/rsvp")
async def rsvp(token: str, body: RsvpIn, db: AsyncSession = Depends(get_session)) -> dict:
    g = await _guest_by_token(db, token, lock=True)
    e = await db.get(Event, g.event_id)
    if e.status != "published":
        raise Conflict("rsvp_closed", "Les réponses sont closes pour cet événement.")
    party = 0 if body.answer == "no" else (body.party if body.party is not None else g.party_size)
    if body.answer == "yes" and party < 1:
        raise BadRequest("party_required", "Indiquez combien de personnes viendront.")
    if party > g.party_size:
        raise BadRequest("party_exceeds_invitation", f"Votre invitation est valable pour {g.party_size} personne(s) au plus.")
    if body.session_ids:
        valid = {s.id for s in await _sessions(db, e.id)}
        if not set(body.session_ids) <= valid:
            raise BadRequest("unknown_session")
    g.rsvp, g.rsvp_party, g.rsvp_note = body.answer, party, body.note
    g.rsvp_session_ids = sorted(set(body.session_ids)) if body.session_ids and body.answer != "no" else None
    g.rsvp_at = datetime.now(timezone.utc)
    await db.commit()
    return {"rsvp": g.rsvp, "rsvp_party": g.rsvp_party}


# ---- calendar -------------------------------------------------------------------------------------------------------------------------

def _ics_text(v: str | None) -> str:
    return (v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


@router.get("/events/{slug}/calendar.ics")
async def calendar(slug: str, db: AsyncSession = Depends(get_session)) -> Response:
    e = await _published(db, slug)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//eventAfrik//FR", "CALSCALE:GREGORIAN"]
    for s in await _sessions(db, e.id):
        lines += ["BEGIN:VEVENT", f"UID:{s.id}.{e.slug}@eventafrik", f"DTSTAMP:{stamp}", f"DTSTART:{s.starts_at.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}"]
        if s.ends_at:
            lines.append(f"DTEND:{s.ends_at.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}")
        lines += [f"SUMMARY:{_ics_text(e.title + ' - ' + s.label)}", f"LOCATION:{_ics_text(', '.join(x for x in (s.venue_name, s.address) if x))}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{e.slug}.ics"'})


# ---- contributions (cagnotte / condolence donations) ----------------------------------------------------------------------------------

def _ref() -> str:
    return "".join(secrets.choice(_REF_ALPHABET) for _ in range(16))  # 80 bits: the donor's receipt link is unguessable


def contribution_out(c: Contribution, e: Event) -> dict:
    out = {**({"direct": True} if c.provider == "direct" else {}), "ref": c.public_ref, "status": c.status, "amount_xof": c.amount_xof, "currency": c.currency, "method": c.method,
           **({"original": {"currency": c.currency, "amount_minor": c.amount_minor, "rate": float(c.fx_rate)}} if c.currency != "XOF" else {}), "event": {"title": e.title, "host_names": e.host_names, "kind": e.kind, "tone": TONE[e.kind]},
           "created_at": c.created_at, "completed_at": c.completed_at}
    if c.status == "succeeded":  # the receipt: number, payer's own name if she gave one, amount, date. The family's ledger is separate.
        out["receipt"] = {"number": f"EA-{c.public_ref[:8]}", "donor_name": c.donor_name, "amount_xof": c.amount_xof, "currency": "XOF", "paid_at": c.completed_at}
    return out


@router.post("/events/{slug}/contributions", status_code=201)
async def contribute(slug: str, body: ContributionIn, request: Request, idempotency_key: str | None = Header(default=None, min_length=8, max_length=64), db: AsyncSession = Depends(get_session)) -> dict:
    s = get_settings()
    e = await _published(db, slug)
    if e.status != "published" or not e.cagnotte_enabled:
        raise Conflict("cagnotte_closed", "La cagnotte n'accepte plus de contributions.")
    if (body.currency != "XOF" or body.method == "card") and not s.card_enabled:
        raise Conflict("card_unavailable", "Le paiement par carte n'est pas disponible pour le moment.")
    amount_xof = fx.to_xof(body.currency, body.amount_minor) if body.currency != "XOF" else body.amount_xof
    if not (s.contribution_min_xof <= amount_xof <= s.contribution_max_xof):
        raise BadRequest("amount_out_of_range", f"Le montant doit être entre {s.contribution_min_xof} et {s.contribution_max_xof} FCFA.")
    if idempotency_key:  # a double tap or a retry returns the same contribution instead of charging twice
        prior = await db.scalar(select(Contribution).where(Contribution.event_id == e.id, Contribution.idempotency_key == idempotency_key))
        if prior is not None:
            if prior.amount_xof != amount_xof:
                raise Conflict("idempotency_key_reused")
            return {**contribution_out(prior, e), "pay_url": None}
    ip = security.keyed_hash(request.client.host if request.client else "unknown", "ip")
    recent = await db.scalar(select(func.count()).select_from(Contribution).where(Contribution.ip_hash == ip, Contribution.created_at > func.now() - timedelta(hours=1)))
    if recent >= s.contributions_per_ip_hour:
        raise BadRequest("too_many_attempts", "Trop de tentatives. Réessayez plus tard.")
    item = None
    if body.item_id is not None:
        from app.models import RegistryItem
        from app.routers.registry import funded

        item = await db.scalar(select(RegistryItem).where(RegistryItem.id == body.item_id, RegistryItem.event_id == e.id))
        if item is None or TONE[e.kind] == "hommage":
            raise NotFound()
        if (await funded(db, item.id))[1] >= item.target_xof:
            raise Conflict("item_funded", "Ce cadeau est déjà entièrement financé. Merci !")
    wallet = None
    if s.direct:
        if not body.donor_phone:
            raise BadRequest("phone_required", "Indiquez votre numéro Mobile Money : le bénéficiaire retrouve ainsi votre paiement et vous remercie.")
        wallet = await direct.choose_wallet(db, body.operator, not_ready="cagnotte_not_ready", event_id=e.id)
    anonymous = body.anonymous if body.anonymous is not None else TONE[e.kind] == "hommage"
    msg = body.message
    c = Contribution(
        event_id=e.id, public_ref=_ref(), is_anonymous=anonymous, show_amount=body.show_amount and not anonymous, amount_xof=amount_xof, currency=body.currency, amount_minor=body.amount_minor, fx_rate=float(fx.rate(body.currency)) if body.currency != "XOF" else None, method=body.method, provider="direct" if wallet else s.payment_provider if s.payment_mode == "live" else "sandbox",
        donor_name=None if anonymous else body.donor_name, message=msg, message_status="none" if not msg else ("pending" if TONE[e.kind] == "hommage" else "approved"),
        donor_phone_hash=security.phone_hash(body.donor_phone) if body.donor_phone else None, donor_phone_enc=security.encrypt(body.donor_phone) if body.donor_phone else None,
        idempotency_key=idempotency_key, ip_hash=ip, item_id=item.id if item else None,
    )
    db.add(c)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise Conflict("duplicate_request") from None
    if wallet:
        c.provider_ref = f"direct-{c.public_ref}"
        db.add(DirectTransfer(public_ref=c.public_ref, wallet_id=wallet.id, contribution_id=c.id, payer_phone_enc=c.donor_phone_enc))
        pay_url = None
    else:
        charge = await payments.get_provider(body.method).charge(public_ref=c.public_ref, amount_xof=c.amount_xof, donor_phone=body.donor_phone, currency=c.currency, amount_minor=c.amount_minor, method=c.method)  # raises Unavailable: nothing is kept
        c.provider_ref, pay_url = charge.provider_ref, charge.pay_url
    audit.record(db, actor="public", action="contribution.created", event_id=e.id, entity="contribution", entity_id=c.id, amount=c.amount_xof)
    await db.commit()
    return {**contribution_out(c, e), "pay_url": pay_url}


async def _contribution(db: AsyncSession, ref: str) -> tuple[Contribution, Event]:
    if not (8 <= len(ref) <= 20):
        raise NotFound()
    c = await db.scalar(select(Contribution).where(Contribution.public_ref == ref))
    if c is None:
        raise NotFound()
    return c, await db.get(Event, c.event_id)


@router.get("/contributions/{ref}")
async def get_contribution(ref: str, db: AsyncSession = Depends(get_session)) -> dict:
    c, e = await _contribution(db, ref)
    return contribution_out(c, e)


@router.post("/contributions/{ref}/sandbox-settle")
async def sandbox_settle(ref: str, db: AsyncSession = Depends(get_session)) -> dict:
    """Test aid: pretends the provider confirmed payment. Does not exist in production or with a live provider."""
    if not get_settings().sandbox_enabled:
        raise NotFound()
    c, e = await _contribution(db, ref)
    if c.provider != "sandbox":
        raise NotFound()
    await settlement.settle(db, provider="sandbox", provider_event_id=f"sbx-evt-{c.public_ref}", provider_ref=c.provider_ref, status="succeeded", amount_xof=c.amount_xof, amount_minor=c.amount_minor, currency=c.currency)
    await db.commit()
    await db.refresh(c)
    return contribution_out(c, e)


@router.get("/events/{slug}/contributors")
async def contributors(slug: str, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), db: AsyncSession = Depends(get_session)) -> dict:
    """The public wall / livre d'or: only named donors, only approved messages, amounts only when the donor chose to show hers."""
    e = await _published(db, slug)
    rows = (await db.scalars(select(Contribution).where(Contribution.event_id == e.id, Contribution.status == "succeeded", Contribution.is_anonymous.is_(False), Contribution.donor_name.is_not(None))
                             .order_by(Contribution.completed_at.desc()).limit(limit).offset(offset))).all()
    book = (await db.scalars(select(Contribution).where(Contribution.event_id == e.id, Contribution.status == "succeeded", Contribution.message_status == "approved", Contribution.message.is_not(None))
                             .order_by(Contribution.completed_at.desc()).limit(limit))).all()
    return {"donors": [{"name": c.donor_name, "amount_xof": c.amount_xof if c.show_amount else None, "at": c.completed_at} for c in rows],
            "messages": [{"from": None if c.is_anonymous else c.donor_name, "text": c.message, "at": c.completed_at} for c in book]}
