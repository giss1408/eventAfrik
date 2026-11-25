"""Payment providers behind one interface. A live aggregator adapter (Hub2, CinetPay, PayDunya...) implements `PaymentProvider.charge`
and posts signed webhooks to /v1/webhooks/payments/{provider}; nothing in the app trusts a payment until that webhook says so.

`SandboxProvider` records the charge and does nothing else: the test endpoint /v1/public/contributions/{ref}/sandbox-settle settles it,
and only outside production (config refuses `payment_mode=sandbox` in prod).
"""

from dataclasses import dataclass
from typing import Protocol

from app.config import get_settings
from app.errors import Unavailable


@dataclass
class Charge:
    provider_ref: str
    pay_url: str | None = None  # where the donor completes payment (aggregator checkout) or None for a push to her phone


class PaymentProvider(Protocol):
    name: str

    async def charge(self, *, public_ref: str, amount_xof: int, donor_phone: str | None, currency: str = "XOF", amount_minor: int | None = None, method: str = "mobile_money") -> Charge: ...


class SandboxProvider:
    name = "sandbox"

    async def charge(self, *, public_ref: str, amount_xof: int, donor_phone: str | None, currency: str = "XOF", amount_minor: int | None = None, method: str = "mobile_money") -> Charge:
        return Charge(provider_ref=f"sbx_{public_ref}")


def get_provider(method: str = "mobile_money") -> PaymentProvider:
    s = get_settings()
    if s.payment_mode == "sandbox":
        return SandboxProvider()
    if method == "card" and not s.card_provider:
        raise Unavailable("card_not_configured", "Le paiement par carte n'est pas encore disponible.")
    # A real adapter is registered here when the aggregator contract is signed (owner decision, see docs/payments.md).
    raise Unavailable("payment_provider_not_configured")
