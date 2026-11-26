"""Direct Mobile Money: no third party holds the money. The payer sends it from her operator app to the recipient's own number, DECLARES it here,
and only the RECIPIENT (who sees her wallet) turns it into money by confirming. A declaration is a claim, never a payment.

    pending --declare--> declared --confirm--> succeeded (final)
                            |  ^
              not received  v  | declare again
                          disputed

`confirm` is also allowed from pending, disputed and expired: if the recipient sees the money, it arrived."""

from datetime import datetime

from regisse_kit.phone import wa_link
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import security
from app.config import get_settings
from app.errors import BadRequest, Conflict
from app.kinds import DIAL_CODES_CI, TONE
from app.models import DirectTransfer, Wallet

OPEN = ("pending", "declared", "disputed", "expired")


def reference(public_ref: str) -> str:
    """What the payer may quote and what both sides see: the same number as the receipt."""
    return f"EA-{public_ref[:8]}"


def fcfa(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " FCFA"


async def active_wallets(db: AsyncSession, **owner) -> list[Wallet]:
    q = select(Wallet).where(Wallet.status == "active", *(getattr(Wallet, k) == v for k, v in owner.items()))
    return list((await db.scalars(q.order_by(Wallet.id))).all())


async def choose_wallet(db: AsyncSession, operator: str | None, *, not_ready: str, **owner) -> Wallet:
    """The recipient's number for the operator the payer picked (no choice to make when there is only one)."""
    wallets = await active_wallets(db, **owner)
    if not wallets:
        raise Conflict(not_ready, "Le numéro Mobile Money du bénéficiaire n'est pas encore enregistré.")
    if operator is None:
        if len(wallets) > 1:
            raise BadRequest("operator_required", "Choisissez votre moyen de paiement.")
        return wallets[0]
    for w in wallets:
        if w.operator == operator:
            return w
    raise BadRequest("operator_unavailable", "Le bénéficiaire ne reçoit pas sur cet opérateur.")


def declare(payment, t: DirectTransfer, txn_id: str | None) -> bool:
    """The payer says she paid. Returns whether anything changed; a confirmed payment never moves again."""
    if payment.status not in OPEN:
        return False
    txn = (txn_id or "").strip() or None
    changed = payment.status != "declared" or (txn is not None and txn != t.txn_id)
    payment.status = "declared"
    t.txn_id = txn or t.txn_id
    t.declared_at = t.declared_at or datetime.now().astimezone()
    return changed


def confirm(payment, t: DirectTransfer, actor: str) -> bool:
    """The recipient saw the money. Idempotent."""
    if payment.status == "succeeded":
        return False
    if payment.status not in OPEN:
        raise Conflict("not_pending", "Ce paiement n'est plus en attente.")
    now = datetime.now().astimezone()
    payment.status, payment.completed_at = "succeeded", now
    t.decided_at, t.decided_by = now, actor
    return True


def not_received(payment, t: DirectTransfer, actor: str) -> None:
    if payment.status != "declared":
        raise Conflict("not_declared", "Seul un paiement signalé comme envoyé peut être marqué comme non reçu.")
    payment.status = "disputed"
    t.decided_at, t.decided_by = datetime.now().astimezone(), actor


def instructions(payment, t: DirectTransfer, w: Wallet, *, country: str = "CI") -> dict:
    """Everything the payer needs on one screen."""
    return {
        "ref": t.public_ref, "reference": reference(t.public_ref), "status": payment.status, "amount_xof": payment.amount_xof, "operator": w.operator,
        "to": {"number": security.decrypt(w.number_enc), "holder": w.holder_name}, "dial": DIAL_CODES_CI.get(w.operator) if country == "CI" else None,
        "txn_id": t.txn_id, "declared_at": t.declared_at,
    }


def _link(t: DirectTransfer, text: str) -> dict | None:
    if not t.payer_phone_enc:
        return None
    return {"message": text, "whatsapp_link": wa_link(security.decrypt(t.payer_phone_enc), text)}


def _base() -> str:
    return get_settings().public_base_url.rstrip("/")


def thank_contribution(c, t: DirectTransfer, event) -> dict | None:
    """The thank-you the recipient sends with one tap, from her own WhatsApp. A hommage has no festive words and no exclamation marks."""
    hello = f"Bonjour {c.donor_name}" if c.donor_name else "Bonjour"
    receipt = f"{_base()}/r/{c.public_ref}"
    if TONE[event.kind] == "hommage":
        text = f"{hello}, nous avons bien reçu votre don de {fcfa(c.amount_xof)}. La famille {event.host_names} vous remercie pour votre soutien. Votre reçu : {receipt}"
    else:
        text = f"{hello}, nous avons bien reçu votre contribution de {fcfa(c.amount_xof)} pour {event.title}. Merci de tout cœur ! Votre reçu : {receipt} — {event.host_names}"
    return _link(t, text)


def thank_invoice(p, t: DirectTransfer, *, client_name: str, invoice_number: str, business_name: str, token: str | None) -> dict | None:
    follow = f" Suivre votre commande : {_base()}/d/{token}" if token else ""
    return _link(t, f"Bonjour {client_name}, nous avons bien reçu votre paiement de {fcfa(p.amount_xof)} pour la facture {invoice_number}. Merci !{follow} — {business_name}")


def thank_fee(fee, t: DirectTransfer) -> dict | None:
    return _link(t, f"Bonjour, eventAfrik a bien reçu votre paiement de {fcfa(fee.amount_xof)} (réf. {reference(t.public_ref)}). Merci pour votre confiance !")
