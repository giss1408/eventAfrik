"""eventAfrik data model.

Money is an integer number of FCFA (XOF has no decimals). Financial rows are never deleted: a contribution keeps its status history in
`AuditLog`, a withdrawal ends as `paid`, `rejected` or `cancelled`. Phone numbers (guests, donors, payout wallets) are encrypted at rest
and looked up by keyed hash. No table references another product's data; users are referenced by the opaque auth user id only.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now().astimezone()


def _ts() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), default=_now)


class Person(Base):
    """Whoever signs in at auth with the organizer app. Created on first use from the token; no email, no password here."""

    __tablename__ = "person"
    id: Mapped[int] = mapped_column(primary_key=True)
    auth_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    display_name: Mapped[str] = mapped_column(String(80), default="Organisateur")
    created_at: Mapped[datetime] = _ts()


class Event(Base):
    __tablename__ = "event"
    __table_args__ = (
        CheckConstraint("kind in ('wedding','baptism','ceremony','funeral','corporate')", name="ck_event_kind"),
        CheckConstraint("status in ('draft','published','closed','suspended')", name="ck_event_status"),
        CheckConstraint("cagnotte_goal_xof is null or cagnotte_goal_xof > 0", name="ck_event_goal"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(24), unique=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("person.id"))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))
    host_names: Mapped[str] = mapped_column(String(160))  # the couple, the family, the company; for a funeral: the person honoured
    description: Mapped[str | None] = mapped_column(Text)
    starts_on: Mapped[date | None] = mapped_column(Date)
    death_date: Mapped[date | None] = mapped_column(Date)  # hommage only
    city: Mapped[str | None] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(2), default="CI")
    status: Mapped[str] = mapped_column(String(12), default="draft")
    cagnotte_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    cagnotte_goal_xof: Mapped[int | None] = mapped_column(BigInteger)
    show_total_public: Mapped[bool] = mapped_column(Boolean, default=True)
    card_template: Mapped[str] = mapped_column(String(16), default="indigo")
    music: Mapped[str | None] = mapped_column(String(16))  # None = silence
    ussd_code: Mapped[str | None] = mapped_column(String(8), unique=True)  # what a guest types after dialling the USSD service code
    album_mode: Mapped[str] = mapped_column(String(10), default="off")  # off | open (photos appear at once) | moderated (the organizers approve first)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # set by the eventAfrik team after checking the committee
    photo: Mapped[bytes | None] = mapped_column(LargeBinary)  # the couple, the family, the person honoured: a small WebP (the browser shrinks it before sending)
    photo_type: Mapped[str | None] = mapped_column(String(12))
    photo_ver: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=_now, onupdate=_now)


class EventSession(Base):
    """One ceremony of a multi-day event (coutumier, civil, religieux, réception). The exact pin matters: postal addresses are rare."""

    __tablename__ = "event_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(80))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    venue_name: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(String(200))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    __table_args__ = (
        CheckConstraint("(lat is null) = (lng is null)", name="ck_session_pin_pair"),
        CheckConstraint("lat is null or (lat between -90 and 90 and lng between -180 and 180)", name="ck_session_pin_range"),
    )


class EventMember(Base):
    """The committee. Added by phone number; the person joins when she signs in with that number (her token carries it)."""

    __tablename__ = "event_member"
    __table_args__ = (
        UniqueConstraint("event_id", "phone_hash", name="uq_member_event_phone"),
        CheckConstraint("role in ('owner','lead','treasurer','member')", name="ck_member_role"),
        CheckConstraint("status in ('invited','active','removed')", name="ck_member_status"),
        # one owner per event, one lead and one treasurer at a time
        Index("uq_member_unique_role", "event_id", "role", unique=True, postgresql_where=text("status <> 'removed' and role in ('owner','lead','treasurer')")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"), index=True)
    phone_hash: Mapped[str] = mapped_column(String(64))
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary)
    display_name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="invited")
    created_at: Mapped[datetime] = _ts()


class Guest(Base):
    __tablename__ = "guest"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_guest_token"),
        Index("uq_guest_event_phone", "event_id", "phone_hash", unique=True, postgresql_where=text("phone_hash is not null")),
        CheckConstraint("rsvp in ('pending','yes','no','maybe')", name="ck_guest_rsvp"),
        CheckConstraint("party_size between 1 and 20", name="ck_guest_party"),
        CheckConstraint("rsvp_party is null or rsvp_party between 0 and 20", name="ck_guest_rsvp_party"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    display_name: Mapped[str] = mapped_column(String(80))
    group_label: Mapped[str | None] = mapped_column(String(40))
    phone_hash: Mapped[str | None] = mapped_column(String(64))
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    party_size: Mapped[int] = mapped_column(Integer, default=1)  # seats offered by the organizer
    token_hash: Mapped[str] = mapped_column(String(64))
    token_enc: Mapped[bytes] = mapped_column(LargeBinary)
    rsvp: Mapped[str] = mapped_column(String(8), default="pending")
    rsvp_party: Mapped[int | None] = mapped_column(Integer)  # how many will come
    rsvp_session_ids: Mapped[list | None] = mapped_column(JSONB)
    rsvp_note: Mapped[str | None] = mapped_column(String(300))
    rsvp_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    open_count: Mapped[int] = mapped_column(Integer, default=0)
    table_id: Mapped[int | None] = mapped_column(ForeignKey("seat_table.id", ondelete="SET NULL"), index=True)
    clicks: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))  # {"rsvp": 2, "gift": 1, "map": 3, "calendar": 0}
    created_at: Mapped[datetime] = _ts()


class Contribution(Base):
    """A gift to the cagnotte (wedding) or a condolence donation (funeral). Settled only by the payment provider's signed webhook."""

    __tablename__ = "contribution"
    __table_args__ = (
        CheckConstraint("amount_xof > 0", name="ck_contribution_amount"),
        CheckConstraint("fee_xof >= 0 and fee_xof <= amount_xof", name="ck_contribution_fee"),
        CheckConstraint("status in ('pending','declared','succeeded','failed','expired','disputed')", name="ck_contribution_status"),
        CheckConstraint("message_status in ('none','pending','approved','hidden')", name="ck_contribution_msg"),
        UniqueConstraint("provider", "provider_ref", name="uq_contribution_provider_ref"),
        UniqueConstraint("event_id", "idempotency_key", name="uq_contribution_idem"),
        Index("ix_contribution_event_status", "event_id", "status"),
        Index("ix_contribution_ip", "ip_hash", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    public_ref: Mapped[str] = mapped_column(String(20), unique=True)  # unguessable: the donor's receipt link
    donor_name: Mapped[str | None] = mapped_column(String(80))
    donor_phone_hash: Mapped[str | None] = mapped_column(String(64))
    donor_phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    show_amount: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[str | None] = mapped_column(String(500))
    message_status: Mapped[str] = mapped_column(String(10), default="none")
    amount_xof: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="XOF")  # what the donor pays in; the ledger always works in francs (amount_xof)
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)  # the donor's amount in cents (EUR, USD); None for francs
    fx_rate: Mapped[float | None] = mapped_column(Numeric(18, 6))  # francs per unit of that currency, frozen at the moment of the payment
    method: Mapped[str] = mapped_column(String(12), default="mobile_money")  # mobile_money | card | ussd
    fee_xof: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    provider: Mapped[str] = mapped_column(String(20))
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    item_id: Mapped[int | None] = mapped_column(ForeignKey("registry_item.id", name="fk_contribution_item"), index=True)  # a gift of the registry this money is for
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _ts()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentEvent(Base):
    """Every webhook delivery, once: a replayed delivery is recognised by (provider, provider_event_id) and changes nothing."""

    __tablename__ = "payment_event"
    __table_args__ = (UniqueConstraint("provider", "provider_event_id", name="uq_payment_event"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    provider_event_id: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(24))  # applied | ignored | mismatch | unknown_ref
    received_at: Mapped[datetime] = _ts()


class Withdrawal(Base):
    """Money leaving the cagnotte. Needs the signatures its event kind requires (see kinds.signers); paid out by the platform team."""

    __tablename__ = "withdrawal"
    __table_args__ = (
        CheckConstraint("amount_xof > 0", name="ck_withdrawal_amount"),
        CheckConstraint("status in ('requested','approved','paid','rejected','cancelled')", name="ck_withdrawal_status"),
        CheckConstraint("provider in ('wave','orange','mtn','moov')", name="ck_withdrawal_provider"),
        Index("ix_withdrawal_event_status", "event_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("event_member.id"))
    amount_xof: Mapped[int] = mapped_column(BigInteger)
    provider: Mapped[str] = mapped_column(String(10))
    wallet_enc: Mapped[bytes] = mapped_column(LargeBinary)
    wallet_masked: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="requested")
    payout_ref: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = _ts()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WithdrawalSignature(Base):
    __tablename__ = "withdrawal_signature"
    __table_args__ = (
        UniqueConstraint("withdrawal_id", "member_id", name="uq_signature_member"),
        UniqueConstraint("withdrawal_id", "role", name="uq_signature_role"),
        CheckConstraint("decision in ('approve','reject')", name="ck_signature_decision"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    withdrawal_id: Mapped[int] = mapped_column(ForeignKey("withdrawal.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("event_member.id"))
    role: Mapped[str] = mapped_column(String(10))
    decision: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = _ts()


class Vendor(Base):
    __tablename__ = "vendor"
    __table_args__ = (
        CheckConstraint("status in ('pending','verified','suspended')", name="ck_vendor_status"),
        Index("ix_vendor_listing", "status", "category", "city"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("person.id"), unique=True)
    slug: Mapped[str] = mapped_column(String(24), unique=True)
    business_name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(16))
    city: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(2), default="CI")
    description: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str] = mapped_column(String(20))  # a business line shown to organizers (E.164)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = _ts()


class VendorBlockedDate(Base):
    __tablename__ = "vendor_blocked_date"
    __table_args__ = (UniqueConstraint("vendor_id", "day", name="uq_vendor_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendor.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class AuditLog(Base):
    """Who did what, to what. Append only: the application never updates or deletes these rows."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = _ts()
    event_id: Mapped[int | None] = mapped_column(index=True)
    actor: Mapped[str | None] = mapped_column(String(64))  # person id, `admin:<auth id>`, `provider:<name>` or `system`
    action: Mapped[str] = mapped_column(String(48))
    entity: Mapped[str | None] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column()
    detail: Mapped[dict | None] = mapped_column(JSONB)


class Quote(Base):
    """A vendor's quote (devis). Editable while a draft; once sent it is locked (withdraw it to change it), once accepted it is the contract."""

    __tablename__ = "quote"
    __table_args__ = (
        UniqueConstraint("vendor_id", "year", "seq", name="uq_quote_seq"),
        UniqueConstraint("token_hash", name="uq_quote_token"),
        CheckConstraint("status in ('draft','sent','accepted','declined')", name="ck_quote_status"),
        CheckConstraint("vat_bps in (0, 1800)", name="ck_quote_vat"),
        CheckConstraint("deposit_bps between 0 and 10000", name="ck_quote_deposit"),
        CheckConstraint("subtotal_xof >= 0 and vat_xof >= 0 and total_xof = subtotal_xof + vat_xof", name="ck_quote_totals"),
        Index("ix_quote_vendor_status", "vendor_id", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendor.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    client_name: Mapped[str] = mapped_column(String(80))
    client_phone_hash: Mapped[str | None] = mapped_column(String(64))
    client_phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    subject: Mapped[str] = mapped_column(String(160))
    event_date: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    vat_bps: Mapped[int] = mapped_column(Integer, default=0)
    deposit_bps: Mapped[int] = mapped_column(Integer, default=3000)
    notes: Mapped[str | None] = mapped_column(String(1000))
    subtotal_xof: Mapped[int] = mapped_column(BigInteger, default=0)
    vat_xof: Mapped[int] = mapped_column(BigInteger, default=0)
    total_xof: Mapped[int] = mapped_column(BigInteger, default=0)
    token_hash: Mapped[str | None] = mapped_column(String(64))
    token_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_name: Mapped[str | None] = mapped_column(String(80))
    accepted_ip_hash: Mapped[str | None] = mapped_column(String(64))
    declined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=_now, onupdate=_now)


class QuoteLine(Base):
    __tablename__ = "quote_line"
    __table_args__ = (CheckConstraint("quantity between 1 and 100000 and unit_price_xof between 0 and 1000000000", name="ck_line_amounts"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_xof: Mapped[int] = mapped_column(BigInteger)


class Invoice(Base):
    """Created when the client accepts a quote; its lines are the quote's (locked). Numbered in sequence per vendor and year; never deleted."""

    __tablename__ = "invoice"
    __table_args__ = (
        UniqueConstraint("quote_id", name="uq_invoice_quote"),
        UniqueConstraint("vendor_id", "year", "seq", name="uq_invoice_seq"),
        CheckConstraint("status in ('open','paid')", name="ck_invoice_status"),
        CheckConstraint("fulfillment in ('received','preparing','delivered')", name="ck_invoice_fulfillment"),
        CheckConstraint("deposit_xof between 0 and total_xof", name="ck_invoice_deposit"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendor.id"), index=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id"))
    year: Mapped[int] = mapped_column(Integer)
    seq: Mapped[int] = mapped_column(Integer)
    total_xof: Mapped[int] = mapped_column(BigInteger)
    deposit_xof: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(8), default="open")
    fulfillment: Mapped[str] = mapped_column(String(10), default="received")
    fulfillment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class InvoicePayment(Base):
    """Money towards an invoice: online (settled only by the signed webhook, like a contribution) or recorded by the vendor (cash, outside the platform)."""

    __tablename__ = "invoice_payment"
    __table_args__ = (
        CheckConstraint("amount_xof > 0", name="ck_ipay_amount"),
        CheckConstraint("fee_xof >= 0 and fee_xof <= amount_xof", name="ck_ipay_fee"),
        CheckConstraint("kind in ('deposit','balance','other')", name="ck_ipay_kind"),
        CheckConstraint("status in ('pending','declared','succeeded','failed','expired','disputed')", name="ck_ipay_status"),
        UniqueConstraint("provider", "provider_ref", name="uq_ipay_provider_ref"),
        UniqueConstraint("invoice_id", "idempotency_key", name="uq_ipay_idem"),
        Index("ix_ipay_ip", "ip_hash", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoice.id"), index=True)
    public_ref: Mapped[str] = mapped_column(String(20), unique=True)
    amount_xof: Mapped[int] = mapped_column(BigInteger)
    fee_xof: Mapped[int] = mapped_column(BigInteger, default=0)
    kind: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    provider: Mapped[str] = mapped_column(String(20))
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(String(120))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _ts()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SeatTable(Base):
    __tablename__ = "seat_table"
    __table_args__ = (CheckConstraint("capacity between 1 and 40", name="ck_table_capacity"), UniqueConstraint("event_id", "name", name="uq_table_name"))
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    capacity: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)


class SeatRule(Base):
    """A known tension or wish between two GROUPS of guests (the label the organizer gave: 'Famille Koné', 'Collègues'). apart = never at the same table."""

    __tablename__ = "seat_rule"
    __table_args__ = (
        CheckConstraint("kind in ('apart','together')", name="ck_rule_kind"),
        CheckConstraint("a_group <> b_group", name="ck_rule_distinct"),
        UniqueConstraint("event_id", "kind", "a_group", "b_group", name="uq_rule"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    a_group: Mapped[str] = mapped_column(String(40))
    b_group: Mapped[str] = mapped_column(String(40))


class RegistryItem(Base):
    """A gift on the wedding registry: guests either pledge to give it themselves (reserve) or put money towards it (a contribution with this item)."""

    __tablename__ = "registry_item"
    __table_args__ = (CheckConstraint("target_xof between 1000 and 100000000", name="ck_item_target"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(String(200))
    target_xof: Mapped[int] = mapped_column(BigInteger)
    position: Mapped[int] = mapped_column(Integer, default=0)
    reserved_by_guest_id: Mapped[int | None] = mapped_column(ForeignKey("guest.id", name="fk_item_reserved_by", ondelete="SET NULL"))
    reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts()


class AlbumPhoto(Base):
    """A guest's photo of the day. Two small images sent by her phone (a thumbnail and the picture, both already shrunk and stripped of metadata by the browser)."""

    __tablename__ = "album_photo"
    __table_args__ = (CheckConstraint("status in ('pending','approved','hidden')", name="ck_album_status"), Index("ix_album_event_status", "event_id", "status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"))
    guest_id: Mapped[int | None] = mapped_column(ForeignKey("guest.id", name="fk_album_guest", ondelete="SET NULL"), index=True)  # None: uploaded by the organizers
    uploader_name: Mapped[str] = mapped_column(String(80))
    caption: Mapped[str | None] = mapped_column(String(120))
    thumb: Mapped[bytes] = mapped_column(LargeBinary)
    full: Mapped[bytes] = mapped_column(LargeBinary)
    thumb_type: Mapped[str] = mapped_column(String(12))
    full_type: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(10), default="approved")
    created_at: Mapped[datetime] = _ts()


class Ride(Base):
    """A carpool: a guest offers seats or asks for a lift, for a neighbourhood and a rough time. Phone numbers stay hidden until the driver accepts a request."""

    __tablename__ = "ride"
    __table_args__ = (CheckConstraint("kind in ('offer','request')", name="ck_ride_kind"), CheckConstraint("seats between 1 and 8", name="ck_ride_seats"), CheckConstraint("status in ('open','closed')", name="ck_ride_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"), index=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guest.id", name="fk_ride_guest", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    area: Mapped[str] = mapped_column(String(80))
    seats: Mapped[int] = mapped_column(Integer)
    leaves: Mapped[str | None] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(8), default="open")
    created_at: Mapped[datetime] = _ts()


class RideContact(Base):
    __tablename__ = "ride_contact"
    __table_args__ = (
        UniqueConstraint("ride_id", "guest_id", name="uq_ride_contact"),
        CheckConstraint("status in ('pending','accepted','declined')", name="ck_contact_status"),
        CheckConstraint("seats between 1 and 8", name="ck_contact_seats"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("ride.id", ondelete="CASCADE"), index=True)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guest.id", name="fk_contact_guest", ondelete="CASCADE"), index=True)
    seats: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = _ts()


class Wallet(Base):
    """A Mobile Money number that RECEIVES money directly: a family's (per event), a vendor's, or eventAfrik's own (platform).
    A row is never edited: changing the number makes a new row, so a payment already started keeps pointing at the number the payer was shown."""

    __tablename__ = "wallet"
    __table_args__ = (
        CheckConstraint("operator in ('wave','orange','mtn','moov')", name="ck_wallet_operator"),
        CheckConstraint("status in ('proposed','active','retired')", name="ck_wallet_status"),
        CheckConstraint("(owner_kind = 'event' and event_id is not null and vendor_id is null and member_id is not null) or "
                        "(owner_kind = 'vendor' and vendor_id is not null and event_id is null) or "
                        "(owner_kind = 'platform' and event_id is null and vendor_id is null)", name="ck_wallet_owner"),
        Index("uq_wallet_event_active", "event_id", "operator", unique=True, postgresql_where=text("status = 'active' and owner_kind = 'event'")),
        Index("uq_wallet_vendor_active", "vendor_id", "operator", unique=True, postgresql_where=text("status = 'active' and owner_kind = 'vendor'")),
        Index("uq_wallet_platform_active", "operator", unique=True, postgresql_where=text("status = 'active' and owner_kind = 'platform'")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_kind: Mapped[str] = mapped_column(String(8))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"), index=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendor.id"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("event_member.id"))  # an event wallet: whose phone it is, so who confirms
    operator: Mapped[str] = mapped_column(String(10))
    number_enc: Mapped[bytes] = mapped_column(LargeBinary)
    holder_name: Mapped[str] = mapped_column(String(80))  # the name the operator shows the payer: lets her check she pays the right person
    status: Mapped[str] = mapped_column(String(8), default="active")
    created_by: Mapped[str] = mapped_column(String(64))
    approved_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _ts()


class PlatformFee(Base):
    """What a family (per event) or a vendor (per month) pays eventAfrik in direct mode. Confirmed by the team when the money is on its wallet."""

    __tablename__ = "platform_fee"
    __table_args__ = (
        CheckConstraint("amount_xof > 0", name="ck_fee_amount"),
        CheckConstraint("status in ('pending','declared','succeeded','expired','disputed')", name="ck_fee_status"),
        CheckConstraint("(kind = 'event' and event_id is not null and vendor_id is null) or (kind = 'vendor_month' and vendor_id is not null and event_id is null)", name="ck_fee_subject"),
        Index("ix_fee_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    public_ref: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[str] = mapped_column(String(12))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"), index=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendor.id"), index=True)
    amount_xof: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    payer_id: Mapped[int] = mapped_column(ForeignKey("person.id"), index=True)
    payer_phone_enc: Mapped[bytes] = mapped_column(LargeBinary)
    covers_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # a vendor's month: paid until then
    created_at: Mapped[datetime] = _ts()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DirectTransfer(Base):
    """The wallet-to-wallet part of one payment: where it was sent and what happened. The STATUS lives on the payment it belongs to
    (exactly one of: a contribution, an invoice payment, a platform fee)."""

    __tablename__ = "direct_transfer"
    __table_args__ = (CheckConstraint("num_nonnulls(contribution_id, invoice_payment_id, fee_id) = 1", name="ck_transfer_one_subject"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    public_ref: Mapped[str] = mapped_column(String(20), unique=True)  # the payment's own unguessable reference
    wallet_id: Mapped[int] = mapped_column(ForeignKey("wallet.id"), index=True)
    contribution_id: Mapped[int | None] = mapped_column(ForeignKey("contribution.id"), unique=True)
    invoice_payment_id: Mapped[int | None] = mapped_column(ForeignKey("invoice_payment.id"), unique=True)
    fee_id: Mapped[int | None] = mapped_column(ForeignKey("platform_fee.id"), unique=True)
    payer_phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # where the thank-you goes
    txn_id: Mapped[str | None] = mapped_column(String(40))  # the operator's transaction number, typed by the payer
    declared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _ts()


class PlatformPrice(Base):
    """What eventAfrik charges in direct mode, set by the team in the admin screen (one row, id = 1; no row = everything free).
    Every change is in the audit log with the old and the new price."""

    __tablename__ = "platform_price"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_price_single_row"),
        CheckConstraint("event_fee_xof between 0 and 10000000 and vendor_monthly_fee_xof between 0 and 10000000", name="ck_price_range"),
    )
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    event_fee_xof: Mapped[int] = mapped_column(BigInteger, default=0)  # once per event; funerals are always free
    vendor_monthly_fee_xof: Mapped[int] = mapped_column(BigInteger, default=0)  # per 30 days
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
