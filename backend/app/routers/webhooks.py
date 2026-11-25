from fastapi import APIRouter, Depends, Header, Request
from pydantic import ValidationError
from regisse_kit.observability import security_event
from regisse_kit.webhooks import verify_hmac_sha256
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.errors import BadRequest, NotFound, Unauthorized
from app.schemas import WebhookIn
from app.services import settlement

router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])
MAX_BODY = 16_384


@router.post("/payments/{provider}")
async def payment_webhook(provider: str, request: Request, x_signature: str | None = Header(default=None), db: AsyncSession = Depends(get_session)) -> dict:
    """The aggregator tells us a payment settled. Authenticity = HMAC-SHA256 of the raw body with the shared secret (constant time).
    The secret and the provider name come from configuration: an unsigned or wrongly signed call changes nothing."""
    s = get_settings()
    if s.payment_mode != "live" or provider != s.payment_provider:
        raise NotFound()
    body = await request.body()
    if len(body) > MAX_BODY:
        raise BadRequest("too_large")
    if not verify_hmac_sha256(x_signature, body, s.payment_webhook_secret):
        security_event("eventafrik", "webhook_bad_signature")
        raise Unauthorized("bad_signature")
    try:
        w = WebhookIn.model_validate_json(body)
    except ValidationError:
        raise BadRequest("bad_payload") from None
    outcome = await settlement.settle(db, provider=provider, provider_event_id=w.event_id, provider_ref=w.provider_ref, status=w.status, amount_xof=w.amount_xof or 0, amount_minor=w.amount_minor, currency=w.currency)
    await db.commit()
    return {"outcome": outcome}  # 200 for duplicates and unknown refs too: the provider must stop retrying
