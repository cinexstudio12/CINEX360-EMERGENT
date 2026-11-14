import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric,
    SmallInteger, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base

LEAD_TYPES = ("demo", "early_access", "get_started", "sales", "contact")
USER_ROLES = ("owner", "manager", "staff")
INVITE_ROLES = ("manager", "staff")
AUTH_TOKEN_PURPOSES = ("verify_email", "reset_password")
# Where a customer first came from (first-touch attribution)
ACQUISITION_CHANNELS = (
    "walk_in", "qr", "instagram", "facebook", "google", "whatsapp",
    "referral", "delivery", "import", "wifi", "receipt", "feedback", "other",
)
# Where on the premises (or online) a customer signed up: table card, receipt, delivery bag...
SIGNUP_PLACEMENTS = ("table", "counter", "receipt", "delivery", "feedback", "wifi", "whatsapp", "poster", "link", "staff")
IMPORT_KINDS = ("csv", "photo", "api")
# Where automatic POS imports come from: a file link fetched daily, emailed reports, or a POS API
POS_SOURCE_KINDS = ("url", "email", "square")
# Stock is kept in base units: grams, millilitres or pieces
BASE_UNITS = ("g", "ml", "pc")
# opening / count: a counted level (delta = counted - calculated); the rest change stock by delta
STOCK_MOVEMENT_KINDS = ("opening", "delivery", "count", "usage", "waste", "adjustment")
SUMMARY_SOURCES = ("photo", "manual", "csv")
CONSENT_CHANNELS = ("whatsapp", "sms", "email")
CONSENT_STATUSES = ("granted", "withdrawn")
CAPTURE_SOURCES = ("staff_entry", "qr", "web_form", "import", "pos", "whatsapp", "wifi", "stamp", "claim", "feedback")
MESSAGE_CHANNELS = ("whatsapp", "sms", "email")
MESSAGE_STATUSES = ("sent", "logged", "failed")
VOUCHER_KINDS = ("welcome", "campaign", "stamp_reward", "feedback", "claim", "manual")
DISCOUNT_TYPES = ("percent", "amount", "item")
CAMPAIGN_KINDS = ("welcome", "winback", "birthday", "quiet_hours", "vip", "custom")
CAMPAIGN_STATUSES = ("draft", "active", "paused", "ended")
# "offer": got the message; "control": randomly held back to measure what the campaign caused
RECIPIENT_ARMS = ("offer", "control")
RECIPIENT_STATUSES = ("sent", "logged", "failed", "held_back")
AD_PLATFORMS = ("meta", "google", "tiktok", "other")


def one_of(column: str, values: tuple, name: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")", name=name)


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        one_of("type", LEAD_TYPES, "ck_leads_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    type: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    business: Mapped[Optional[str]] = mapped_column(String(160))
    business_type: Mapped[Optional[str]] = mapped_column(String(60))
    outlets: Mapped[Optional[str]] = mapped_column(String(40))
    message: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[str]] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(160))
    # Short, unguessable ID used in public links and QR codes (/join/<slug>)
    public_slug: Mapped[str] = mapped_column(String(40), unique=True)
    # Capture settings: welcome offer, consent wording, stamp card, feedback reward, WhatsApp
    settings: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users: Mapped[list["User"]] = relationship(back_populates="business")
    outlets: Mapped[list["Outlet"]] = relationship(back_populates="business")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", USER_ROLES, "ck_users_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    # Always stored lower-cased; see auth.normalize_email
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), server_default="owner")
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Bumped to sign the user out everywhere: sessions carry the version they were issued with
    session_version: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    business: Mapped[Business] = relationship(back_populates="users", lazy="joined")


class AuthToken(Base):
    """Single-use token sent by email (verify email, reset password). Only its hash is stored."""

    __tablename__ = "auth_tokens"
    __table_args__ = (one_of("purpose", AUTH_TOKEN_PURPOSES, "ck_auth_tokens_purpose"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Invitation(Base):
    """An invitation for someone to join a business's team. Only the token's hash is stored."""

    __tablename__ = "invitations"
    __table_args__ = (
        one_of("role", INVITE_ROLES, "ck_invitations_role"),
        Index("ix_invitations_business", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginAttempt(Base):
    """Failed logins (and password-reset requests), used for rate limiting."""

    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_login_attempts_email_time", "email", "created_at"),
        Index("ix_login_attempts_ip_time", "ip", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # "login_failed" or "reset_request"
    email: Mapped[str] = mapped_column(String(320))
    ip: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- CRM -------------------------------------------------------------------
# Every CRM table carries business_id. Child rows reference their parent through
# (business_id, id) composite keys, so the database itself refuses links across
# businesses (e.g. a visit pointing at another business's customer).


class Outlet(Base):
    __tablename__ = "outlets"
    __table_args__ = (UniqueConstraint("business_id", "id", name="uq_outlets_business_id_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    address: Mapped[Optional[str]] = mapped_column(String(300))
    timezone: Mapped[str] = mapped_column(String(64), server_default="Asia/Singapore")
    # Archived outlets keep their history but can't receive new visits or imports
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    business: Mapped[Business] = relationship(back_populates="outlets")


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_customers_business_id_id"),
        CheckConstraint(
            "phone IS NOT NULL OR email IS NOT NULL OR pos_customer_ref IS NOT NULL", name="ck_customers_contact"
        ),
        one_of("acquisition_channel", ACQUISITION_CHANNELS, "ck_customers_acquisition_channel"),
        # One customer per phone / email / POS customer ID within a business
        Index("uq_customers_business_phone", "business_id", "phone", unique=True,
              postgresql_where=text("phone IS NOT NULL")),
        Index("uq_customers_business_email", "business_id", "email", unique=True,
              postgresql_where=text("email IS NOT NULL")),
        Index("uq_customers_business_pos_ref", "business_id", "pos_customer_ref", unique=True,
              postgresql_where=text("pos_customer_ref IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    # E.164 format, e.g. +6591234567
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    # Always stored lower-cased
    email: Mapped[Optional[str]] = mapped_column(String(320))
    full_name: Mapped[Optional[str]] = mapped_column(String(120))
    birthday: Mapped[Optional[date]] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    acquisition_channel: Mapped[Optional[str]] = mapped_column(String(20))
    # The customer / member ID the restaurant's POS uses, when an import provides one
    pos_customer_ref: Mapped[Optional[str]] = mapped_column(String(100))
    # Where they signed up (table card, receipt, delivery bag...) and any campaign tag on the link
    signup_placement: Mapped[Optional[str]] = mapped_column(String(20))
    signup_ref: Mapped[Optional[str]] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CustomerConsent(Base):
    """Append-only consent log. A customer's current consent for a channel is
    their most recent row for that channel."""

    __tablename__ = "customer_consents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_customer_consents_customer",
        ),
        one_of("channel", CONSENT_CHANNELS, "ck_customer_consents_channel"),
        one_of("status", CONSENT_STATUSES, "ck_customer_consents_status"),
        one_of("source", CAPTURE_SOURCES, "ck_customer_consents_source"),
        Index("ix_customer_consents_customer_channel", "customer_id", "channel", "captured_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    # Evidence of how consent was given, e.g. the wording shown on the QR sign-up form
    evidence: Mapped[Optional[str]] = mapped_column(Text)
    captured_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_tags_business_id_id"),
        UniqueConstraint("business_id", "name", name="uq_tags_business_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CustomerTag(Base):
    __tablename__ = "customer_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_customer_tags_customer",
        ),
        ForeignKeyConstraint(
            ["business_id", "tag_id"], ["tags.business_id", "tags.id"],
            ondelete="CASCADE", name="fk_customer_tags_tag",
        ),
        Index("ix_customer_tags_tag", "tag_id"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Visit(Base):
    """One customer visit / bill. Deleting a customer is blocked while visits
    still point at them: for a PDPA erasure, set those visits' customer_id to
    NULL first so revenue history is kept without the personal data."""

    __tablename__ = "visits"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            name="fk_visits_customer",
        ),
        ForeignKeyConstraint(
            ["business_id", "outlet_id"], ["outlets.business_id", "outlets.id"],
            name="fk_visits_outlet",
        ),
        one_of("source", CAPTURE_SOURCES, "ck_visits_source"),
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_visits_amount"),
        CheckConstraint("party_size IS NULL OR party_size > 0", name="ck_visits_party_size"),
        # Re-importing the same POS export must not create duplicate visits
        Index("uq_visits_external_ref", "business_id", "source", "external_ref", unique=True,
              postgresql_where=text("external_ref IS NOT NULL")),
        # Imports without bill numbers are de-duplicated on a fingerprint instead
        Index("uq_visits_dedupe_key", "business_id", "dedupe_key", unique=True,
              postgresql_where=text("dedupe_key IS NOT NULL")),
        Index("ix_visits_customer_time", "customer_id", "visited_at"),
        Index("ix_visits_business_time", "business_id", "visited_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    visited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), server_default="SGD")
    party_size: Mapped[Optional[int]] = mapped_column(SmallInteger)
    source: Mapped[str] = mapped_column(String(20))
    # Bill / receipt number from the restaurant's own POS, if known
    external_ref: Mapped[Optional[str]] = mapped_column(String(100))
    # "ref:<bill no>" or "fp:<hash of time, amount, customer>" for imported bills
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(80))
    payment_method: Mapped[Optional[str]] = mapped_column(String(40))
    # Line items when the import has them: [{"name", "category", "quantity", "amount"}]
    items: Mapped[Optional[list]] = mapped_column(JSONB)
    recorded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Set for visits that came from a POS import; undoing the import deletes them
    import_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("pos_imports.id", ondelete="CASCADE", name="fk_visits_import"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- POS data ----------------------------------------------------------------


class PosImport(Base):
    """One upload of POS sales (a CSV file or a photographed report)."""

    __tablename__ = "pos_imports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "outlet_id"], ["outlets.business_id", "outlets.id"],
            ondelete="CASCADE", name="fk_pos_imports_outlet",
        ),
        one_of("kind", IMPORT_KINDS, "ck_pos_imports_kind"),
        Index("ix_pos_imports_business_time", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(10))
    filename: Mapped[Optional[str]] = mapped_column(String(255))
    rows_total: Mapped[int] = mapped_column(server_default="0")
    imported_count: Mapped[int] = mapped_column(server_default="0")
    duplicate_count: Mapped[int] = mapped_column(server_default="0")
    error_count: Mapped[int] = mapped_column(server_default="0")
    customers_matched: Mapped[int] = mapped_column(server_default="0")
    customers_created: Mapped[int] = mapped_column(server_default="0")
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PosDailySummary(Base):
    """A day's totals for an outlet, e.g. from a photographed end-of-day (Z) report."""

    __tablename__ = "pos_daily_summaries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "outlet_id"], ["outlets.business_id", "outlets.id"],
            ondelete="CASCADE", name="fk_pos_daily_summaries_outlet",
        ),
        UniqueConstraint("outlet_id", "business_date", name="uq_pos_daily_summaries_outlet_date"),
        one_of("source", SUMMARY_SOURCES, "ck_pos_daily_summaries_source"),
        CheckConstraint("gross_sales >= 0", name="ck_pos_daily_summaries_sales"),
        Index("ix_pos_daily_summaries_business_date", "business_id", "business_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    business_date: Mapped[date] = mapped_column(Date)
    gross_sales: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    bill_count: Mapped[Optional[int]] = mapped_column()
    covers: Mapped[Optional[int]] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3), server_default="SGD")
    source: Mapped[str] = mapped_column(String(10))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PosImportFile(Base):
    """An uploaded export, kept in staging: its raw rows and the mapping used."""

    __tablename__ = "pos_import_files"
    __table_args__ = (Index("ix_pos_import_files_business_time", "business_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    filename: Mapped[Optional[str]] = mapped_column(String(255))
    file_format: Mapped[str] = mapped_column(String(10))
    # Fingerprint of the column layout, used to find a saved mapping
    fingerprint: Mapped[str] = mapped_column(String(64))
    headers: Mapped[list] = mapped_column(JSONB)
    rows: Mapped[list] = mapped_column(JSONB)
    # Rows above the header and footer rows that were skipped, for transparency
    skipped: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    mapping: Mapped[Optional[dict]] = mapped_column(JSONB)
    import_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("pos_imports.id", ondelete="SET NULL"))
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PosImportLayout(Base):
    """A remembered column mapping for one export layout, so the next upload maps itself."""

    __tablename__ = "pos_import_layouts"
    __table_args__ = (UniqueConstraint("business_id", "fingerprint", name="uq_pos_import_layouts_fingerprint"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    headers: Mapped[list] = mapped_column(JSONB)
    mapping: Mapped[dict] = mapped_column(JSONB)
    use_count: Mapped[int] = mapped_column(server_default="1")
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntegrationRequest(Base):
    """A business asking for a POS integration we don't offer yet."""

    __tablename__ = "integration_requests"
    __table_args__ = (UniqueConstraint("business_id", "provider", name="uq_integration_requests_provider"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(40))
    note: Mapped[Optional[str]] = mapped_column(Text)
    requested_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Customer capture, vouchers and messaging ----------------------------------


class Campaign(Base):
    """A marketing campaign: who gets it, the offer, the message and how it's measured."""

    __tablename__ = "campaigns"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_campaigns_business_id_id"),
        one_of("kind", CAMPAIGN_KINDS, "ck_campaigns_kind"),
        one_of("channel", MESSAGE_CHANNELS, "ck_campaigns_channel"),
        one_of("status", CAMPAIGN_STATUSES, "ck_campaigns_status"),
        CheckConstraint("control_pct >= 0 AND control_pct <= 50", name="ck_campaigns_control_pct"),
        Index("ix_campaigns_business", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), server_default="draft")
    # Who receives it, e.g. {"inactive_days": 30} or {"segment": "VIP"}; see campaigns.py
    audience: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The voucher each recipient gets, or null for a message without an offer
    offer: Mapped[Optional[dict]] = mapped_column(JSONB)
    message: Mapped[str] = mapped_column(Text)
    # Approved WhatsApp template name, needed to start conversations on WhatsApp
    whatsapp_template: Mapped[Optional[str]] = mapped_column(String(120))
    control_pct: Mapped[int] = mapped_column(SmallInteger, server_default="10")
    attribution_days: Mapped[int] = mapped_column(SmallInteger, server_default="14")
    # Automatic campaigns run every day for newly eligible customers; others are sent once
    automatic: Mapped[bool] = mapped_column(server_default=text("false"))
    cooldown_days: Mapped[int] = mapped_column(SmallInteger, server_default="60")
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Voucher(Base):
    """An offer issued to one customer, redeemed once at the counter with the bill amount."""

    __tablename__ = "vouchers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_vouchers_customer",
        ),
        UniqueConstraint("business_id", "code", name="uq_vouchers_business_code"),
        one_of("kind", VOUCHER_KINDS, "ck_vouchers_kind"),
        one_of("discount_type", DISCOUNT_TYPES, "ck_vouchers_discount_type"),
        Index("ix_vouchers_customer", "customer_id"),
        Index("ix_vouchers_campaign", "campaign_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    campaign_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"))
    # What staff type at the counter, e.g. "K7XQ2M"
    code: Mapped[str] = mapped_column(String(12))
    # Unguessable token for the customer's voucher page (/v/<token>)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(160))
    discount_type: Mapped[str] = mapped_column(String(10))
    discount_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    min_spend: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    # Null means any outlet
    outlet_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("outlets.id", ondelete="SET NULL"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    redeemed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    redeemed_visit_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("visits.id", ondelete="SET NULL"))
    redeemed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Value of the discount given, worked out at redemption from the bill amount
    discount_given: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    # Only usable on these days/hours (Singapore time), e.g. {"days": [0,1,2,3], "from": "14:00", "to": "17:00"}
    valid_times: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Stamp(Base):
    """One stamp on a customer's digital stamp card (at most one per day)."""

    __tablename__ = "stamps"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_stamps_customer",
        ),
        UniqueConstraint("customer_id", "stamp_date", name="uq_stamps_customer_day"),
        Index("ix_stamps_customer_card", "customer_id", "card_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    # Which card this stamp is on; a new card starts after each reward
    card_number: Mapped[int] = mapped_column(server_default="1")
    stamp_date: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20))  # "code" (customer scanned) or "staff"
    reward_voucher_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("vouchers.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReceiptClaim(Base):
    """A customer saying "this bill was mine". Matched to an imported bill now or when it arrives."""

    __tablename__ = "receipt_claims"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_receipt_claims_customer",
        ),
        UniqueConstraint("business_id", "bill_ref", name="uq_receipt_claims_bill"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    bill_ref: Mapped[str] = mapped_column(String(100))
    matched_visit_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("visits.id", ondelete="SET NULL"))
    matched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Feedback(Base):
    """Private feedback from the feedback QR code."""

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        Index("ix_feedback_business_time", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("outlets.id", ondelete="SET NULL"))
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OutboundMessage(Base):
    """Every WhatsApp, SMS or email sent to a customer (or, locally, logged instead of sent)."""

    __tablename__ = "outbound_messages"
    __table_args__ = (
        one_of("channel", MESSAGE_CHANNELS, "ck_outbound_messages_channel"),
        one_of("status", MESSAGE_STATUSES, "ck_outbound_messages_status"),
        Index("ix_outbound_messages_business_time", "business_id", "created_at"),
        Index("ix_outbound_messages_campaign", "campaign_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    campaign_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"))
    voucher_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("vouchers.id", ondelete="SET NULL"))
    channel: Mapped[str] = mapped_column(String(20))
    to: Mapped[str] = mapped_column(String(320))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10))
    provider: Mapped[str] = mapped_column(String(20))
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(120))
    error: Mapped[Optional[str]] = mapped_column(Text)
    # Estimated cost in SGD, used for campaign return
    cost: Mapped[Decimal] = mapped_column(Numeric(8, 4), server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CampaignRecipient(Base):
    """One customer picked for one campaign run: messaged ("offer") or held back ("control")."""

    __tablename__ = "campaign_recipients"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "campaign_id"], ["campaigns.business_id", "campaigns.id"],
            ondelete="CASCADE", name="fk_campaign_recipients_campaign",
        ),
        ForeignKeyConstraint(
            ["business_id", "customer_id"], ["customers.business_id", "customers.id"],
            ondelete="CASCADE", name="fk_campaign_recipients_customer",
        ),
        one_of("arm", RECIPIENT_ARMS, "ck_campaign_recipients_arm"),
        one_of("status", RECIPIENT_STATUSES, "ck_campaign_recipients_status"),
        Index("ix_campaign_recipients_campaign", "campaign_id", "sent_at"),
        Index("ix_campaign_recipients_customer", "customer_id", "sent_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    campaign_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    arm: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    channel: Mapped[str] = mapped_column(String(20))
    voucher_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("vouchers.id", ondelete="SET NULL"))
    message_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("outbound_messages.id", ondelete="SET NULL"))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdSpend(Base):
    """A day's ad spend on one platform, from a CSV export or typed in.
    `ref` is the tag on the ad's link (?ref=...), matched to customers.signup_ref."""

    __tablename__ = "ad_spend"
    __table_args__ = (
        UniqueConstraint("business_id", "platform", "spend_date", "ref", name="uq_ad_spend_day"),
        one_of("platform", AD_PLATFORMS, "ck_ad_spend_platform"),
        CheckConstraint("amount >= 0", name="ck_ad_spend_amount"),
        Index("ix_ad_spend_business_date", "business_id", "spend_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    platform: Mapped[str] = mapped_column(String(10))
    spend_date: Mapped[date] = mapped_column(Date)
    ref: Mapped[str] = mapped_column(String(80), server_default="")
    campaign_name: Mapped[Optional[str]] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    clicks: Mapped[Optional[int]] = mapped_column()
    impressions: Mapped[Optional[int]] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WifiLogin(Base):
    """A guest signing in to the restaurant's WiFi through the captive portal (splash page).
    Holds the one-time code check and the device details the access point sent."""

    __tablename__ = "wifi_logins"
    __table_args__ = (
        Index("ix_wifi_logins_business_time", "business_id", "created_at"),
        CheckConstraint("attempts >= 0", name="ck_wifi_logins_attempts"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    customer_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"))
    # The phone (E.164) or email the code was sent to
    contact: Mapped[str] = mapped_column(String(320))
    name: Mapped[Optional[str]] = mapped_column(String(120))
    # Marketing channels agreed to; separate from WiFi access, which never depends on it
    consents: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    code_hash: Mapped[Optional[str]] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # From the access point's redirect: client device MAC, AP MAC, network name, where to go afterwards
    device: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    authorized: Mapped[bool] = mapped_column(server_default=text("false"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    client_ip: Mapped[Optional[str]] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PosSource(Base):
    """An automatic POS import: a file link fetched daily, an address the POS emails reports to,
    or a POS connected by API. Files use the column layout saved the first time it was imported."""

    __tablename__ = "pos_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "outlet_id"], ["outlets.business_id", "outlets.id"],
            ondelete="CASCADE", name="fk_pos_sources_outlet",
        ),
        one_of("kind", POS_SOURCE_KINDS, "ck_pos_sources_kind"),
        Index("ix_pos_sources_business", "business_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(120))
    # url: {"url"}; email: {}; square: {"access_token", "location_id", "environment"}
    config: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The secret part of the inbound address for emailed reports: pos-<token>@<domain>
    inbound_token: Mapped[Optional[str]] = mapped_column(String(40), unique=True)
    create_customers: Mapped[bool] = mapped_column(server_default=text("true"))
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # ok | no_new | needs_mapping | error
    last_status: Mapped[Optional[str]] = mapped_column(String(20))
    last_message: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Menu, recipes and stock (optional module) -----------------------------------


class MenuItem(Base):
    """A dish or drink on the menu, with the names it appears under in POS exports."""

    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_menu_items_business_id_id"),
        Index("uq_menu_items_business_name", "business_id", text("lower(name)"), unique=True),
        CheckConstraint("price IS NULL OR price >= 0", name="ck_menu_items_price"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[Optional[str]] = mapped_column(String(80))
    price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    # Other names for this dish in POS exports, e.g. ["Laksa (L)", "LAKSA LARGE"]
    aliases: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Typical sales per day, for estimating usage without daily data: {"weekday": 40, "weekend": 55}
    typical_sales: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Ingredient(Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_ingredients_business_id_id"),
        Index("uq_ingredients_business_name", "business_id", text("lower(name)"), unique=True),
        one_of("unit", BASE_UNITS, "ck_ingredients_unit"),
        CheckConstraint("wastage_pct >= 0 AND wastage_pct < 90", name="ck_ingredients_wastage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(4))
    # Cost per base unit (per g / ml / piece), optional
    cost_per_unit: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 5))
    # Trimming and spillage: a recipe needing 100 g uses 100 / (1 - wastage) g
    wastage_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default="0")
    supplier: Mapped[Optional[str]] = mapped_column(String(120))
    supplier_email: Mapped[Optional[str]] = mapped_column(String(320))
    reorder_point: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 3))
    lead_time_days: Mapped[int] = mapped_column(SmallInteger, server_default="2")
    # Orders are rounded up to whole packs, e.g. 1000 g bags
    pack_size: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RecipeLine(Base):
    """How much of one ingredient goes into one portion of a dish (in the ingredient's base unit)."""

    __tablename__ = "recipe_lines"
    __table_args__ = (
        ForeignKeyConstraint(["business_id", "menu_item_id"], ["menu_items.business_id", "menu_items.id"],
                             ondelete="CASCADE", name="fk_recipe_lines_menu_item"),
        ForeignKeyConstraint(["business_id", "ingredient_id"], ["ingredients.business_id", "ingredients.id"],
                             ondelete="CASCADE", name="fk_recipe_lines_ingredient"),
        UniqueConstraint("menu_item_id", "ingredient_id", name="uq_recipe_lines_item_ingredient"),
        CheckConstraint("quantity > 0", name="ck_recipe_lines_quantity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    menu_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))


class StockMovement(Base):
    """The stock ledger. Current stock of an ingredient at an outlet is the sum of `delta`."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        ForeignKeyConstraint(["business_id", "ingredient_id"], ["ingredients.business_id", "ingredients.id"],
                             ondelete="CASCADE", name="fk_stock_movements_ingredient"),
        ForeignKeyConstraint(["business_id", "outlet_id"], ["outlets.business_id", "outlets.id"],
                             ondelete="CASCADE", name="fk_stock_movements_outlet"),
        one_of("kind", STOCK_MOVEMENT_KINDS, "ck_stock_movements_kind"),
        Index("ix_stock_movements_ingredient", "ingredient_id", "outlet_id", "occurred_at"),
        # Usage worked out from the same sales, or the same day's averages, is recorded once
        Index("uq_stock_movements_reference", "outlet_id", "ingredient_id", "reference", unique=True,
              postgresql_where=text("reference IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    outlet_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    ingredient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(12))
    # Change in stock (base units); negative for usage and waste
    delta: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    # For counts: the level counted
    counted: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 3))
    # e.g. "import:<id>" or "avg:2026-10-27", so the same usage isn't recorded twice
    reference: Mapped[Optional[str]] = mapped_column(String(80))
    # Undoing a POS import removes the usage worked out from it
    import_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("pos_imports.id", ondelete="CASCADE"))
    estimated: Mapped[bool] = mapped_column(server_default=text("false"))
    note: Mapped[Optional[str]] = mapped_column(String(300))
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Growth workspace: autonomy, credits, media, content, reviews, Today ---------------------

AUDIT_ACTORS = ("user", "system", "ai")
CREDIT_KINDS = ("allowance", "grant", "topup", "use", "refund", "adjustment")
MEDIA_KINDS = ("upload", "quick_fix", "enhanced", "generated")
CONTENT_STATUSES = ("draft", "approved", "scheduled", "published", "failed", "skipped")
REVIEW_SOURCES = ("google", "manual")
REPLY_STATUSES = ("none", "draft", "approved", "posted")
TODAY_STATUSES = ("pending", "approved", "skipped", "done", "failed")


class AuditEvent(Base):
    """Everything that was approved, sent, published, blocked or changed, and by whom."""

    __tablename__ = "audit_events"
    __table_args__ = (
        one_of("actor", AUDIT_ACTORS, "ck_audit_events_actor"),
        Index("ix_audit_events_business_time", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    actor: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # e.g. "campaign.sent", "content.approved", "guardrail.blocked", "settings.autonomy"
    action: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(String(300))
    target_type: Mapped[Optional[str]] = mapped_column(String(40))
    target_id: Mapped[Optional[str]] = mapped_column(String(60))
    details: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CreditEntry(Base):
    """Credit ledger. A business's balance is the sum of `delta`; entries are never edited."""

    __tablename__ = "credit_entries"
    __table_args__ = (
        one_of("kind", CREDIT_KINDS, "ck_credit_entries_kind"),
        Index("ix_credit_entries_business_time", "business_id", "created_at"),
        # One monthly allowance per business per month
        Index("uq_credit_entries_allowance", "business_id", "reference", unique=True,
              postgresql_where=text("kind = 'allowance'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(12))
    delta: Mapped[int] = mapped_column()
    balance_after: Mapped[int] = mapped_column()
    # What it was for, e.g. "image.enhance"; for allowances, the month ("2026-11")
    reference: Mapped[Optional[str]] = mapped_column(String(80))
    note: Mapped[Optional[str]] = mapped_column(String(300))
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MediaAsset(Base):
    """A photo in the business's library: uploaded, fixed up, enhanced by AI, or generated by AI."""

    __tablename__ = "media_assets"
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_media_assets_business_id_id"),
        one_of("kind", MEDIA_KINDS, "ck_media_assets_kind"),
        Index("ix_media_assets_business_time", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))
    # The photo this one was made from (quick fix / AI enhance)
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"))
    title: Mapped[Optional[str]] = mapped_column(String(160))
    # Where the file is kept (see media.py); the public URL uses the unguessable token
    storage_key: Mapped[str] = mapped_column(String(200))
    token: Mapped[str] = mapped_column(String(64), unique=True)
    width: Mapped[int] = mapped_column()
    height: Mapped[int] = mapped_column()
    size_bytes: Mapped[int] = mapped_column()
    # True when an image model drew or changed the picture: it must be labelled as AI
    ai_generated: Mapped[bool] = mapped_column(server_default=text("false"))
    prompt: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ContentPost(Base):
    """An Instagram post: drafted (by AI or a template), approved by the owner, then published."""

    __tablename__ = "content_posts"
    __table_args__ = (
        one_of("status", CONTENT_STATUSES, "ck_content_posts_status"),
        Index("ix_content_posts_business_time", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), server_default="draft")
    channel: Mapped[str] = mapped_column(String(20), server_default="instagram")
    caption: Mapped[str] = mapped_column(Text)
    hashtags: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    media_ids: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # The calendar occasion it was written for, e.g. "deepavali-2026"
    occasion: Mapped[Optional[str]] = mapped_column(String(80))
    idea: Mapped[Optional[str]] = mapped_column(Text)
    # "ai" (Claude), "template" (no AI key), "owner"
    source: Mapped[str] = mapped_column(String(10), server_default="ai")
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # "manual" when the owner posted it themselves (Instagram not connected)
    published_via: Mapped[Optional[str]] = mapped_column(String(10))
    external_id: Mapped[Optional[str]] = mapped_column(String(80))
    error: Mapped[Optional[str]] = mapped_column(Text)
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Review(Base):
    """A public review (Google, or pasted in by the owner) and the reply to it."""

    __tablename__ = "reviews"
    __table_args__ = (
        one_of("source", REVIEW_SOURCES, "ck_reviews_source"),
        one_of("reply_status", REPLY_STATUSES, "ck_reviews_reply_status"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        Index("uq_reviews_external", "business_id", "source", "external_id", unique=True,
              postgresql_where=text("external_id IS NOT NULL")),
        Index("ix_reviews_business_time", "business_id", "reviewed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(10))
    external_id: Mapped[Optional[str]] = mapped_column(String(200))
    author: Mapped[Optional[str]] = mapped_column(String(120))
    rating: Mapped[int] = mapped_column(SmallInteger)
    text: Mapped[Optional[str]] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reply_text: Mapped[Optional[str]] = mapped_column(Text)
    reply_status: Mapped[str] = mapped_column(String(10), server_default="none")
    reply_source: Mapped[Optional[str]] = mapped_column(String(10))
    replied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalendarEvent(Base):
    """Something the owner added to the calendar: a local event, a closure, their own promotion."""

    __tablename__ = "calendar_events"
    __table_args__ = (Index("ix_calendar_events_business_date", "business_id", "event_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    event_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(12), server_default="event")
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TodayAction(Base):
    """One of the day's suggested actions, with what approving it will do."""

    __tablename__ = "today_actions"
    __table_args__ = (
        one_of("status", TODAY_STATUSES, "ck_today_actions_status"),
        UniqueConstraint("business_id", "day", "key", name="uq_today_actions_day_key"),
        Index("ix_today_actions_business_day", "business_id", "day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    # Identifies the suggestion, e.g. "festival:deepavali-2026" or "winback", so it isn't suggested twice
    key: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    payload: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    priority: Mapped[int] = mapped_column(SmallInteger, server_default="50")
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    result: Mapped[Optional[dict]] = mapped_column(JSONB)
    decided_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    """An in-app notification for the owners and managers of a business."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_business_time", "business_id", "created_at"),
        Index("uq_notifications_dedupe", "business_id", "dedupe_key", unique=True,
              postgresql_where=text("dedupe_key IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[Optional[str]] = mapped_column(Text)
    # Where it leads in the app, e.g. {"module": "today"}
    link: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Avoids repeating the same notification, e.g. "credits-low:2026-11"
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(80))
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
