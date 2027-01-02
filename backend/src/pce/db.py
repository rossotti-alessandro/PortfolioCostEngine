"""Persistence (SQLAlchemy 2) in SQLite, or PostgreSQL when ``PCE_DATABASE_URL`` names one (SC-11.41).
Every prospect-scoped row carries tenant_id and every query in the API filters by it. Raw documents are
immutable: identified by SHA-256, never overwritten; corrections live in fact values + review rows, originals
are kept."""

from __future__ import annotations

import json
import os
import ssl
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar

from alembic import command
from alembic.config import Config
from sqlalchemy import (
    JSON,
    URL,
    Connection,
    Engine,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    make_url,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def now_exact() -> str:
    """To the microsecond: SQLite gives a deleted row's id out again, so ``erasure.replay`` needs the time to
    tell the erased client or document from one added in the same second."""
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {dict: JSON, list: JSON}


class Prospect(Base):
    __tablename__ = "prospect"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    domicile: Mapped[str] = mapped_column(String(2), default="CH")
    base_ccy: Mapped[str] = mapped_column(String(3), default="CHF")
    synthetic: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[str] = mapped_column(String(32), default=now_exact)
    proposal: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)


class Document(Base):
    __tablename__ = "document"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospect.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    media_type: Mapped[str] = mapped_column(String(100))
    storage_path: Mapped[str] = mapped_column(Text)
    doc_type: Mapped[str] = mapped_column(String(40))
    doc_type_override: Mapped[str | None] = mapped_column(String(40), nullable=True)
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    pages: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="extracted")
    extractor_version: Mapped[str] = mapped_column(String(40), default="")
    uploaded_at: Mapped[str] = mapped_column(String(32), default=now_exact)
    uploaded_by: Mapped[str] = mapped_column(String(100), default="analyst")
    __table_args__ = (UniqueConstraint("tenant_id", "prospect_id", "sha256"),)


class FactRow(Base):
    __tablename__ = "fact"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    key: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))
    field: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(Text)
    value_extracted: Mapped[str | None] = mapped_column(String(60), nullable=True)
    value_current: Mapped[str | None] = mapped_column(String(60), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    fee_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    measurement: Mapped[str | None] = mapped_column(String(20), nullable=True)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(
        String(20), default="extracted"
    )  # extracted|accepted|corrected|rejected|manual


class Review(Base):
    __tablename__ = "review"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    fact_id: Mapped[int] = mapped_column(ForeignKey("fact.id"), index=True)
    action: Mapped[str] = mapped_column(String(20))
    old_value: Mapped[str | None] = mapped_column(String(60), nullable=True)
    new_value: Mapped[str | None] = mapped_column(String(60), nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    user: Mapped[str] = mapped_column(String(100))
    at: Mapped[str] = mapped_column(String(32), default=now)


class AuditEvent(Base):
    __tablename__ = "audit_event"
    # the client list asks for each client's newest change, whatever the size of the log
    __table_args__ = (Index("ix_audit_event_client", "tenant_id", "prospect_id", "action", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    prospect_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    at: Mapped[str] = mapped_column(String(32), default=now)
    user: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class AuditSeal(Base):
    """HMAC of one audit_event row (SC-11.8). A changed, deleted or hand-inserted event fails the check."""

    __tablename__ = "audit_seal"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key_id: Mapped[str] = mapped_column(String(16))
    mac: Mapped[str] = mapped_column(String(64))


class UploadJob(Base):
    """One uploaded file waiting to be read (SC-5.15). Bytes wait in storage; the job survives a restart."""

    __tablename__ = "upload_job"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(Text)  # the waiting bytes; removed once the document is stored
    # queued | running | done | duplicate | rejected
    status: Mapped[str] = mapped_column(String(20), default="queued")
    document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    updated_at: Mapped[str] = mapped_column(String(32), default=now)


class TableLayout(Base):
    """The columns of a holdings table that a person confirmed on one page (SC-5.80), used again on this
    firm's documents that print the same titles. Places and titles only, no figures. A title can carry the
    account name, so a layout goes when its client is erased."""

    __tablename__ = "table_layout"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    document_id: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    columns: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    __table_args__ = (UniqueConstraint("tenant_id", "document_id", "page"),)


class RequestState(Base):
    __tablename__ = "request_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    key: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))  # open|sent|waived
    updated_at: Mapped[str] = mapped_column(String(32), default=now)
    __table_args__ = (UniqueConstraint("tenant_id", "prospect_id", "key"),)


class ProposalVersion(Base):
    __tablename__ = "proposal_version"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSON)
    user: Mapped[str] = mapped_column(String(100))
    at: Mapped[str] = mapped_column(String(32), default=now)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)


class FirmSettings(Base):
    """How strict the automatic result is for one firm (SC-11.17). Absent row = defaults."""

    __tablename__ = "firm_settings"
    tenant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[str] = mapped_column(String(32), default=now)


class ReportConfig(Base):
    """One review's own report sections and note to the client (SC-8.45). Absent row = the firm's choice."""

    __tablename__ = "report_config"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[str] = mapped_column(String(32), default=now)
    __table_args__ = (UniqueConstraint("tenant_id", "prospect_id"),)


class ClientAccess(Base):
    """A person assigned to a client (SC-11.42); counts when the firm limits people to their own clients."""

    __tablename__ = "client_access"
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospect.id"), primary_key=True)
    username: Mapped[str] = mapped_column(String(100), primary_key=True, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64))


class Approval(Base):
    __tablename__ = "approval"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(Integer, index=True)
    user: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(40))
    at: Mapped[str] = mapped_column(String(32), default=now)
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved")
    score: Mapped[int | None] = mapped_column(Integer)  # these four as they were at the decision
    band: Mapped[str | None] = mapped_column(String(20))
    verdict: Mapped[str | None] = mapped_column(String(20))
    cost_known: Mapped[str | None] = mapped_column(String(40))


class UserAccount(Base):
    """A named person (SC-11.12). The env admin is not stored here: it is the break-glass account."""

    __tablename__ = "user_account"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)  # global: sign-in has no tenant field
    display_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    roles: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    created_by: Mapped[str] = mapped_column(String(100), default="")


class UserMfa(Base):
    """A named person's authenticator-app key (TOTP, SC-11.7). Own table: user_account needs no migration."""

    __tablename__ = "user_mfa"
    username: Mapped[str] = mapped_column(String(100), primary_key=True)
    secret: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class UserMfaRecovery(Base):
    """Single-use recovery codes for a lost authenticator (SC-11.24). Keyed hashes only, never the code."""

    __tablename__ = "user_mfa_recovery"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(100), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    used_at: Mapped[str | None] = mapped_column(String(32), nullable=True)


class AuthSession(Base):
    """Server-side record of a sign-in, so sign-out, idle timeout and revocation take effect at once."""

    __tablename__ = "auth_session"
    sid: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(100), index=True)
    created_at: Mapped[float] = mapped_column()
    last_seen: Mapped[float] = mapped_column()
    expires_at: Mapped[float] = mapped_column()
    revoked: Mapped[bool] = mapped_column(default=False)


# Book of record (SC-7.12): the family's accounts and dated positions as rows, so costs can attach to real
# objects. Rebuilt from the analysis on every compute, so it is derived data: deleting it loses nothing.
class Account(Base):
    """One booking relationship: a prospect's holdings at one institution."""

    __tablename__ = "account"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospect.id"), index=True)
    institution: Mapped[str] = mapped_column(String(200))
    jurisdiction: Mapped[str | None] = mapped_column(String(2), nullable=True)
    __table_args__ = (UniqueConstraint("tenant_id", "prospect_id", "institution"),)


class Instrument(Base):
    """Public reference data, keyed by ISIN and shared across tenants. Never holds client data: no
    quantity, value or account, only what a public register would say about the security."""

    __tablename__ = "instrument"
    isin: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    asset_class: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)


class Position(Base):
    """One line of a statement of assets, at the statement date."""

    __tablename__ = "position"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospect.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"), index=True)
    isin: Mapped[str | None] = mapped_column(ForeignKey("instrument.isin"), nullable=True)
    name: Mapped[str] = mapped_column(Text)
    asset_class: Mapped[str] = mapped_column(String(20))
    as_of: Mapped[str | None] = mapped_column(String(10), nullable=True)
    currency: Mapped[str] = mapped_column(String(3))
    value_ccy: Mapped[str] = mapped_column(String(40))  # Decimal as string, in the position's currency
    value_base: Mapped[str | None] = mapped_column(String(40), nullable=True)  # None: no printed FX rate
    fact_id: Mapped[int] = mapped_column(Integer)  # no FK: re-parsing replaces facts, then this row
    __table_args__ = (UniqueConstraint("tenant_id", "fact_id"),)


class Transaction(Base):
    """One trade or FX conversion from a transaction list (SC-7.18): the turnover trading costs scale with."""

    __tablename__ = "transaction"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospect.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"), index=True)
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)  # None for an FX conversion
    booking_date: Mapped[str] = mapped_column(String(10))
    side: Mapped[str] = mapped_column(String(8))  # buy | sell | fx
    quantity: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )  # None: not printed or not consistent
    currency: Mapped[str] = mapped_column(String(3))
    gross_ccy: Mapped[str] = mapped_column(String(40))  # Decimal as string, in ``currency``
    fact_id: Mapped[int] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("tenant_id", "fact_id"),)


BASELINE = "0001"  # the schema every database had before migrations (main, 2026-12-09)


def data_dir() -> Path:
    d = Path(os.environ.get("PCE_DATA_DIR", Path(__file__).resolve().parents[3] / "var"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def database_url() -> URL:
    """``PCE_DATABASE_URL``, else a SQLite file in the data folder. Any PostgreSQL address uses our driver."""
    return _with_driver(
        make_url(os.environ.get("PCE_DATABASE_URL") or f"sqlite:///{data_dir() / 'pce.sqlite'}")
    )


def _with_driver(url: URL) -> URL:
    return url.set(drivername="postgresql+pg8000") if url.drivername in ("postgres", "postgresql") else url


def make_engine(url: str | URL | None = None) -> Engine:
    url = _with_driver(make_url(url)) if url else database_url()
    options: dict[str, Any] = {"json_serializer": lambda o: json.dumps(o, default=str)}
    if url.get_backend_name() == "sqlite":
        # timeout: a writer waits up to 30 s for SQLite's single write lock instead of failing after 5 s.
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 30}, **options)
    # The driver has no sslmode: anything but "disable" means TLS with a checked certificate. sslrootcert: the
    # file of the firm's own certificate authority; without it the public ones count.
    tls = url.query.get("sslmode", "disable") != "disable"
    authority = url.query.get("sslrootcert")
    if authority and not tls:
        raise ValueError("sslrootcert needs sslmode=verify-full")  # never fall back to a plain connection
    engine = create_engine(
        url.difference_update_query(["sslmode", "sslrootcert"]),
        connect_args={"ssl_context": ssl.create_default_context(cafile=authority)} if tls else {},
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,  # the database may restart while the app keeps running
        **options,
    )

    @event.listens_for(engine, "connect")
    def _wait_like_sqlite(connection, _record) -> None:
        connection.cursor().execute("SET lock_timeout = '30s'")
        connection.commit()

    return engine


def make_session_factory(url: str | None = None):
    engine = make_engine(url)
    migrate(engine)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "checkout")  # after the migrations, which rebuild tables
        def _foreign_keys(connection, _record, _proxy) -> None:
            """Refuse a row that points to nothing, as PostgreSQL always does."""
            connection.execute("PRAGMA foreign_keys=ON")

    return sessionmaker(engine, expire_on_commit=False)


def alembic_config(connection: Connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = connection
    return cfg


_migrating = threading.Lock()  # Alembic keeps its context in module globals: one run at a time per process


def migrate(engine: Engine) -> None:
    """Bring the schema to the latest revision, keeping every row (SC-11.18).

    A database made before migrations existed (tables, no ``alembic_version``) is marked as the baseline
    first, so its rows stay and only the later revisions run.
    """
    with _migrating, engine.begin() as conn:
        cfg = alembic_config(conn)
        tables = inspect(conn).get_table_names()
        if "prospect" in tables and "alembic_version" not in tables:
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")
