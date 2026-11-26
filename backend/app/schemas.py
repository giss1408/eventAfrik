import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from regisse_kit.phone import InvalidPhone, normalize_ci_phone

from app.config import get_settings
from app.kinds import CLICK_TARGETS, COUNTRIES, KINDS, PAYOUT_PROVIDERS, VENDOR_CATEGORIES, music_ok, template_ok

_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean(v: str | None) -> str | None:
    """Trim, drop control characters, collapse to None when empty. Output is escaped by the clients; this keeps logs and exports tidy."""
    if v is None:
        return None
    v = _CTRL.sub("", v).strip()
    return v or None


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def phone_e164(raw: str) -> str:
    try:
        return normalize_ci_phone(raw, allow_test_numbers=get_settings().test_numbers)
    except InvalidPhone:
        raise ValueError("invalid_phone") from None


class MeIn(Strict):
    display_name: str = Field(min_length=2, max_length=80)

    @field_validator("display_name")
    @classmethod
    def _c(cls, v: str) -> str:
        return clean(v) or ""


class EventIn(Strict):
    kind: Literal[*KINDS]  # type: ignore[valid-type]
    title: str = Field(min_length=3, max_length=120)
    host_names: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    starts_on: date | None = None
    death_date: date | None = None
    city: str | None = Field(default=None, max_length=80)
    country: Literal[*COUNTRIES] = "CI"  # type: ignore[valid-type]
    cagnotte_enabled: bool = True
    cagnotte_goal_xof: int | None = Field(default=None, gt=0, le=1_000_000_000)
    show_total_public: bool = True
    card_template: str | None = Field(default=None, max_length=16)  # None: the tone's default
    music: str | None = Field(default=None, max_length=16)  # None: silence
    album_mode: Literal["off", "open", "moderated"] = "off"

    @field_validator("title", "host_names", "description", "city")
    @classmethod
    def _c(cls, v):
        return clean(v)

    @model_validator(mode="after")
    def _kind_rules(self) -> "EventIn":
        if self.death_date and self.kind != "funeral":
            raise ValueError("death_date_only_for_funeral")
        if self.kind == "funeral" and self.cagnotte_goal_xof:
            raise ValueError("no_goal_for_funeral")  # a goal on condolence donations is not shown: dignity
        if self.card_template is not None and not template_ok(self.kind, self.card_template):
            raise ValueError("template_not_for_this_event")
        if self.music is not None and not music_ok(self.kind, self.music):
            raise ValueError("music_not_for_this_event")
        return self


class EventPatch(Strict):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    host_names: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    starts_on: date | None = None
    death_date: date | None = None
    city: str | None = Field(default=None, max_length=80)
    cagnotte_enabled: bool | None = None
    cagnotte_goal_xof: int | None = Field(default=None, gt=0, le=1_000_000_000)
    show_total_public: bool | None = None
    card_template: str | None = Field(default=None, max_length=16)
    music: str | None = Field(default=None, max_length=16)
    clear_music: bool = False  # music: null means "not mentioned" in a patch; this is how to switch it off
    album_mode: Literal["off", "open", "moderated"] | None = None

    @field_validator("title", "host_names", "description", "city")
    @classmethod
    def _c(cls, v):
        return clean(v)


class SessionIn(Strict):
    label: str = Field(min_length=2, max_length=80)
    starts_at: datetime
    ends_at: datetime | None = None
    venue_name: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=200)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("label", "venue_name", "address")
    @classmethod
    def _c(cls, v):
        return clean(v)

    @model_validator(mode="after")
    def _rules(self) -> "SessionIn":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("pin_needs_lat_and_lng")
        if self.starts_at.tzinfo is None or (self.ends_at and self.ends_at.tzinfo is None):
            raise ValueError("timezone_required")
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_before_start")
        return self


class MemberIn(Strict):
    phone: str
    display_name: str = Field(min_length=2, max_length=80)
    role: Literal["lead", "treasurer", "member"]

    @field_validator("phone")
    @classmethod
    def _p(cls, v: str) -> str:
        return phone_e164(v)

    @field_validator("display_name")
    @classmethod
    def _c(cls, v):
        return clean(v)


class GuestIn(Strict):
    display_name: str = Field(min_length=2, max_length=80)
    phone: str | None = None
    group_label: str | None = Field(default=None, max_length=40)
    party_size: int = Field(default=1, ge=1, le=20)

    @field_validator("phone")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return phone_e164(v) if v else None

    @field_validator("display_name", "group_label")
    @classmethod
    def _c(cls, v):
        return clean(v)


class GuestsBulkIn(Strict):
    guests: list[GuestIn] = Field(min_length=1, max_length=500)


class GuestPatch(Strict):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    group_label: str | None = Field(default=None, max_length=40)
    party_size: int | None = Field(default=None, ge=1, le=20)

    @field_validator("display_name", "group_label")
    @classmethod
    def _c(cls, v):
        return clean(v)


class RsvpIn(Strict):
    answer: Literal["yes", "no", "maybe"]
    party: int | None = Field(default=None, ge=0, le=20)
    session_ids: list[int] | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=300)

    @field_validator("note")
    @classmethod
    def _c(cls, v):
        return clean(v)


class ContributionIn(Strict):
    amount_xof: int | None = Field(default=None, gt=0, le=1_000_000_000)  # francs (mobile money, USSD, or a card payment in francs)
    currency: Literal["XOF", "EUR", "USD"] = "XOF"
    amount_minor: int | None = Field(default=None, gt=0, le=100_000_000)  # cents, for EUR and USD
    method: Literal["mobile_money", "card"] = "mobile_money"
    operator: Literal[*PAYOUT_PROVIDERS] | None = None  # type: ignore[valid-type]  # direct mode: which of the recipient's numbers
    donor_name: str | None = Field(default=None, max_length=80)
    donor_phone: str | None = None
    item_id: int | None = Field(default=None, gt=0)  # a gift of the registry
    anonymous: bool | None = None  # default: anonymous for an hommage, named for a joyful event
    show_amount: bool = False
    message: str | None = Field(default=None, max_length=500)

    @field_validator("donor_phone")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return phone_e164(v) if v else None

    @field_validator("donor_name", "message")
    @classmethod
    def _c(cls, v):
        return clean(v)

    @model_validator(mode="after")
    def _currency_rules(self) -> "ContributionIn":
        if self.currency == "XOF":
            if self.amount_xof is None or self.amount_minor is not None:
                raise ValueError("amount_xof_required")  # francs are sent as amount_xof, never as cents
        else:
            if self.method != "card":
                raise ValueError("foreign_currency_needs_card")  # mobile money pays in francs
            if self.amount_minor is None or self.amount_xof is not None:
                raise ValueError("amount_minor_required")
        return self


class MessageModeration(Strict):
    visible: bool


class WithdrawalIn(Strict):
    amount_xof: int = Field(gt=0, le=1_000_000_000)
    provider: Literal[*PAYOUT_PROVIDERS]  # type: ignore[valid-type]
    wallet_phone: str
    reason: str | None = Field(default=None, max_length=200)

    @field_validator("wallet_phone")
    @classmethod
    def _p(cls, v: str) -> str:
        return phone_e164(v)

    @field_validator("reason")
    @classmethod
    def _c(cls, v):
        return clean(v)


class VendorIn(Strict):
    business_name: str = Field(min_length=2, max_length=120)
    category: Literal[*VENDOR_CATEGORIES]  # type: ignore[valid-type]
    city: str = Field(min_length=2, max_length=80)
    country: Literal[*COUNTRIES] = "CI"  # type: ignore[valid-type]
    description: str | None = Field(default=None, max_length=2000)
    contact_phone: str

    @field_validator("contact_phone")
    @classmethod
    def _p(cls, v: str) -> str:
        return phone_e164(v)

    @field_validator("business_name", "city", "description")
    @classmethod
    def _c(cls, v):
        return clean(v)


class VendorPatch(Strict):
    business_name: str | None = Field(default=None, min_length=2, max_length=120)
    category: Literal[*VENDOR_CATEGORIES] | None = None  # type: ignore[valid-type]
    city: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    contact_phone: str | None = None

    @field_validator("contact_phone")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return phone_e164(v) if v else None

    @field_validator("business_name", "city", "description")
    @classmethod
    def _c(cls, v):
        return clean(v)


class BlockedDatesIn(Strict):
    add: list[date] = Field(default_factory=list, max_length=366)
    remove: list[date] = Field(default_factory=list, max_length=366)


class PaidIn(Strict):
    payout_ref: str = Field(min_length=3, max_length=80)


class WebhookIn(BaseModel):
    """What an aggregator tells us. Unknown fields are ignored (providers add fields); the signature covers the raw body.
    A payment in francs says `amount_xof`; a card payment in another currency says `currency` and `amount_minor` (cents)."""

    event_id: str = Field(min_length=1, max_length=80)
    provider_ref: str = Field(min_length=1, max_length=80)
    status: Literal["succeeded", "failed"]
    amount_xof: int | None = Field(default=None, gt=0)
    currency: Literal["XOF", "EUR", "USD"] | None = None
    amount_minor: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _one_amount(self) -> "WebhookIn":
        if self.amount_xof is None and self.amount_minor is None:
            raise ValueError("amount_required")
        return self


# ---- quotes and invoices ---------------------------------------------------------------------------------------------------------------

class LineIn(Strict):
    description: str = Field(min_length=2, max_length=200)
    quantity: int = Field(ge=1, le=100_000)
    unit_price_xof: int = Field(ge=0, le=1_000_000_000)

    @field_validator("description")
    @classmethod
    def _c(cls, v):
        return clean(v)


class QuoteIn(Strict):
    client_name: str = Field(min_length=2, max_length=80)
    client_phone: str | None = None
    subject: str = Field(min_length=3, max_length=160)
    event_date: date | None = None
    valid_until: date | None = None
    vat_bps: Literal[0, 1800] = 0
    deposit_bps: int = Field(default=3000, ge=0, le=10_000)
    notes: str | None = Field(default=None, max_length=1000)
    lines: list[LineIn] = Field(min_length=1, max_length=50)

    @field_validator("client_phone")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return phone_e164(v) if v else None

    @field_validator("client_name", "subject", "notes")
    @classmethod
    def _c(cls, v):
        return clean(v)

    @model_validator(mode="after")
    def _rules(self) -> "QuoteIn":
        if sum(l.quantity * l.unit_price_xof for l in self.lines) > get_settings().deal_max_total_xof:
            raise ValueError("total_too_large")
        return self


class FulfillmentIn(Strict):
    status: Literal["preparing", "delivered"]


class ManualPaymentIn(Strict):
    amount_xof: int = Field(gt=0, le=1_000_000_000)
    kind: Literal["deposit", "balance", "other"] = "other"
    note: str | None = Field(default=None, max_length=120)

    @field_validator("note")
    @classmethod
    def _c(cls, v):
        return clean(v)


class AcceptIn(Strict):
    name: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def _c(cls, v):
        return clean(v) or ""


class PayIn(Strict):
    kind: Literal["deposit", "balance"]
    operator: Literal[*PAYOUT_PROVIDERS] | None = None  # type: ignore[valid-type]
    payer_phone: str | None = None  # direct mode, when the quote carries no client number

    @field_validator("payer_phone")
    @classmethod
    def _p(cls, v: str | None) -> str | None:
        return phone_e164(v) if v else None


class WalletIn(Strict):
    operator: Literal[*PAYOUT_PROVIDERS]  # type: ignore[valid-type]
    number: str
    holder_name: str = Field(min_length=2, max_length=80)

    @field_validator("number")
    @classmethod
    def _p(cls, v: str) -> str:
        return phone_e164(v)

    @field_validator("holder_name")
    @classmethod
    def _c(cls, v):
        return clean(v) or ""


class DeclareIn(Strict):
    txn_id: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9 ._/-]*$")


class PricesIn(Strict):
    event_fee_xof: int = Field(ge=0, le=10_000_000)
    vendor_monthly_fee_xof: int = Field(ge=0, le=10_000_000)


class FeeIn(Strict):
    operator: Literal[*PAYOUT_PROVIDERS] | None = None  # type: ignore[valid-type]


class ClickIn(Strict):
    target: Literal[*CLICK_TARGETS]  # type: ignore[valid-type]


# ---- seating chart ---------------------------------------------------------------------------------------------------------------------

class TableIn(Strict):
    name: str = Field(min_length=1, max_length=40)
    capacity: int = Field(ge=1, le=40)

    @field_validator("name")
    @classmethod
    def _c(cls, v):
        return clean(v)


class TablePatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    capacity: int | None = Field(default=None, ge=1, le=40)

    @field_validator("name")
    @classmethod
    def _c(cls, v):
        return clean(v)


class AssignIn(Strict):
    table_id: int | None = None


class RuleIn(Strict):
    kind: Literal["apart", "together"]
    a_group: str = Field(min_length=1, max_length=40)
    b_group: str = Field(min_length=1, max_length=40)

    @field_validator("a_group", "b_group")
    @classmethod
    def _c(cls, v):
        return clean(v)

    @model_validator(mode="after")
    def _distinct(self) -> "RuleIn":
        if (self.a_group or "").lower() == (self.b_group or "").lower():
            raise ValueError("groups_must_differ")
        return self


class ItemIn(Strict):
    name: str = Field(min_length=2, max_length=80)
    note: str | None = Field(default=None, max_length=200)
    target_xof: int = Field(ge=1000, le=100_000_000)

    @field_validator("name", "note")
    @classmethod
    def _c(cls, v):
        return clean(v)


class ItemPatch(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    note: str | None = Field(default=None, max_length=200)
    target_xof: int | None = Field(default=None, ge=1000, le=100_000_000)

    @field_validator("name", "note")
    @classmethod
    def _c(cls, v):
        return clean(v)


class AlbumStatusIn(Strict):
    status: Literal["approved", "hidden"]


class RideIn(Strict):
    kind: Literal["offer", "request"]
    area: str = Field(min_length=2, max_length=80)
    seats: int = Field(default=1, ge=1, le=8)
    leaves: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=160)

    @field_validator("area", "leaves", "note")
    @classmethod
    def _c(cls, v):
        return clean(v)


class RideContactIn(Strict):
    seats: int = Field(default=1, ge=1, le=8)
