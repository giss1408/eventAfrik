"""Currencies for card payments. The ledger works in francs only; a foreign amount is converted ONCE, at the moment of the payment, and the rate is kept
with the contribution. EUR is pegged to the franc (655.957); USD floats and its rate is set by the team in configuration."""

from decimal import ROUND_FLOOR, Decimal

from app.config import get_settings

SUPPORTED = ("XOF", "EUR", "USD")
SYMBOL = {"XOF": "FCFA", "EUR": "€", "USD": "$"}


def rate(currency: str) -> Decimal:
    s = get_settings()
    if currency == "XOF":
        return Decimal(1)
    if currency == "EUR":
        return Decimal(str(s.fx_eur_xof))
    if currency == "USD":
        return Decimal(str(s.fx_usd_xof))
    raise ValueError("unsupported_currency")


def to_xof(currency: str, minor: int) -> int:
    """Francs from cents, rounded DOWN to the franc (the family is credited what the donor's money is certainly worth). 25.00 EUR = 16 398 FCFA."""
    if currency == "XOF":
        return minor
    return int((Decimal(minor) * rate(currency) / Decimal(100)).to_integral_value(rounding=ROUND_FLOOR))


def rates() -> dict[str, float]:
    return {c: float(rate(c)) for c in SUPPORTED if c != "XOF"}
