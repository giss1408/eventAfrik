"""USSD: a guest without internet dials the service code and gives to the cagnotte from the menu of any phone.
The operator (or the aggregator, e.g. Africa's Talking) posts each step as a form: sessionId, serviceCode, phoneNumber, and `text`, the whole
answer path so far joined by `*`. We answer `CON <screen>` to continue or `END <screen>` to finish. The route is stateless and sits behind a secret path.

    1 Contribuer > event code (5 digits) > 1 to 4 (a preset amount) or 5 (another) > the amount > 1 to confirm

The phone number is the one the OPERATOR reports (not typed), so it cannot be forged by the caller. One payment per session (replays do not charge twice)."""

import hmac
import re
from datetime import timedelta
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Request, Response
from regisse_kit.phone import InvalidPhone, normalize_ci_phone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.db import get_session
from app.errors import NotFound, Unavailable
from app.kinds import TONE
from app.models import Contribution, Event
from app.routers.public import _ref
from app.services import audit, payments, settlement

router = APIRouter(prefix="/v1/ussd", tags=["ussd"])
PRESETS = (5_000, 10_000, 25_000, 50_000)
PER_PHONE_HOUR = 5
_PATH = re.compile(r"^[0-9*]{0,60}$")


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def con(*lines: str) -> str:
    return "CON " + "\n".join(lines)


def end(*lines: str) -> str:
    return "END " + "\n".join(lines)


async def _event(db: AsyncSession, code: str) -> Event | None:
    if not re.fullmatch(r"\d{5}", code):
        return None
    e = await db.scalar(select(Event).where(Event.ussd_code == code))
    return e if e and e.status == "published" and e.cagnotte_enabled else None


def _heading(e: Event) -> str:
    return f"Dons de condoléances\n{e.host_names[:32]}" if TONE[e.kind] == "hommage" else e.title[:36]


async def step(db: AsyncSession, phone: str, session: str, parts: list[str]) -> str:
    s = get_settings()
    if not parts:
        return con("eventAfrik", "1. Contribuer", "2. Quitter")
    if parts[0] == "2":
        return end("Merci et à bientôt.")
    if parts[0] != "1":
        return end("Choix non valide.")
    if len(parts) == 1:
        return con("Code de l'événement", "(5 chiffres) :")
    e = await _event(db, parts[1])
    if e is None:
        return end("Code inconnu ou événement fermé.", "Vérifiez le code sur l'invitation.")
    if len(parts) == 2:
        return con(_heading(e), *(f"{i}. {fmt(a)} FCFA" for i, a in enumerate(PRESETS, 1)), "5. Autre montant")
    choice = parts[2]
    if choice in "1234" and len(choice) == 1:
        amount, rest = PRESETS[int(choice) - 1], parts[3:]
    elif choice == "5":
        if len(parts) == 3:
            return con("Montant en FCFA :")
        if not parts[3].isdigit() or len(parts[3]) > 9:
            return end("Montant non valide.")
        amount, rest = int(parts[3]), parts[4:]
    else:
        return end("Choix non valide.")
    if not (s.contribution_min_xof <= amount <= s.contribution_max_xof):
        return end(f"Le montant doit être entre {fmt(s.contribution_min_xof)} et {fmt(s.contribution_max_xof)} FCFA.")
    if not rest:
        return con(f"Confirmer {fmt(amount)} FCFA", f"pour {_heading(e).splitlines()[-1]} ?", "1. Oui", "2. Non")
    if rest[0] == "2":
        return end("Annulé. Rien n'a été débité.")
    if rest[0] != "1" or len(rest) > 1:
        return end("Choix non valide.")

    # confirmed: one payment per session (the operator may replay the last step), a few per phone per hour
    key = f"ussd-{session}"[:64]
    prior = await db.scalar(select(Contribution).where(Contribution.event_id == e.id, Contribution.idempotency_key == key))
    if prior is not None:
        return end("Validez le paiement sur votre téléphone.", f"Réf. {prior.public_ref[:8]}")
    h = security.phone_hash(phone)
    recent = await db.scalar(select(func.count()).select_from(Contribution).where(Contribution.donor_phone_hash == h, Contribution.method == "ussd", Contribution.created_at > func.now() - timedelta(hours=1)))
    if recent >= PER_PHONE_HOUR:
        return end("Trop de demandes. Réessayez plus tard.")
    hommage = TONE[e.kind] == "hommage"
    c = Contribution(event_id=e.id, public_ref=_ref(), is_anonymous=hommage, show_amount=False, amount_xof=amount, currency="XOF", method="ussd", provider=s.payment_provider if s.payment_mode == "live" else "sandbox",
                     message_status="none", donor_phone_hash=h, donor_phone_enc=security.encrypt(phone), idempotency_key=key)
    db.add(c)
    await db.flush()
    try:
        charge = await payments.get_provider("mobile_money").charge(public_ref=c.public_ref, amount_xof=amount, donor_phone=phone, currency="XOF", method="ussd")
    except Unavailable:
        await db.rollback()
        return end("Service momentanément indisponible. Réessayez plus tard.")
    c.provider_ref = charge.provider_ref
    audit.record(db, actor="ussd", action="contribution.created", event_id=e.id, entity="contribution", entity_id=c.id, amount=amount)
    if s.sandbox_enabled and s.ussd_sandbox_autosettle and c.provider == "sandbox":  # staging only: stands in for the operator's approval on the phone
        await settlement.settle(db, provider="sandbox", provider_event_id=f"sbx-evt-{c.public_ref}", provider_ref=c.provider_ref, status="succeeded", amount_xof=amount)
        await db.commit()
        return end("Paiement reçu (test). Merci !", f"Réf. {c.public_ref[:8]}")
    await db.commit()
    return end("Validez le paiement sur votre téléphone.", f"Réf. {c.public_ref[:8]}")


@router.post("/{secret}")
async def callback(secret: str, request: Request, db: AsyncSession = Depends(get_session)) -> Response:
    s = get_settings()
    if get_settings().direct or not s.ussd_secret or not hmac.compare_digest(secret.encode(), s.ussd_secret.encode()):
        raise NotFound()  # without the secret the route does not exist
    raw = await request.body()
    plain = lambda t: Response(t, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store"})  # noqa: E731
    if len(raw) > 2048:
        return plain(end("Requête non valide."))
    form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "ignore")).items() if v}
    text = form.get("text", "")
    session = re.sub(r"[^A-Za-z0-9_.:-]", "", form.get("sessionId", ""))[:48]
    if not _PATH.fullmatch(text) or not session:
        return plain(end("Requête non valide."))
    try:
        phone = normalize_ci_phone(form.get("phoneNumber", ""), allow_test_numbers=s.test_numbers)
    except InvalidPhone:
        return plain(end("Numéro non pris en charge."))
    return plain(await step(db, phone, session, text.split("*") if text else []))
