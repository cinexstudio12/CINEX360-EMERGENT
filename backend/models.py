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
# Where a customer first came from (first-touch attribution)
ACQUISITION_CHANNELS = (
    "walk_in", "qr", "instagram", "facebook", "google", "whatsapp",
    "referral", "delivery", "import", "other",
)
IMPORT_KINDS = ("csv", "photo")
SUMMARY_SOURCES = ("photo", "manual", "csv")
CONSENT_CHANNELS = ("whatsapp", "sms", "email")
CONSENT_STATUSES = ("granted", "withdrawn")
CAPTURE_SOURCES = ("staff_entry", "qr", "web_form", "import", "pos")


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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    business: Mapped[Business] = relationship(back_populates="users", lazy="joined")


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
