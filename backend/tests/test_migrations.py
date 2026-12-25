"""SC-11.18: the schema moves forward by migrations and keeps every row. SYNTHETIC."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

import pce.api  # noqa: F401  (registers every model on Base, CRM included)
from pce.db import Base, alembic_config, make_session_factory, migrate


def head(engine) -> str | None:
    with engine.connect() as c:
        return MigrationContext.configure(c).get_current_revision()


def test_migrations_build_exactly_the_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.sqlite'}")
    migrate(engine)
    migrate(engine)  # a second start changes nothing
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
        newest = ScriptDirectory.from_config(alembic_config(c)).get_current_head()
    assert head(engine) == newest


def test_database_from_before_migrations_keeps_its_rows(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.sqlite'}")
    # what create_all made on main before SC-11.17: every table but the later ones, no alembic_version
    later = {"firm_settings", "user_mfa_recovery", "report_config", "client_access"}  # revisions 0002 to 0005
    Base.metadata.create_all(engine, tables=[t for n, t in Base.metadata.tables.items() if n not in later])
    with engine.begin() as c:
        for column in ("decision", "score", "band", "verdict", "cost_known"):  # revision 0006
            c.execute(text(f"ALTER TABLE approval DROP COLUMN {column}"))
        c.execute(text("DROP INDEX ix_audit_event_client"))  # revision 0007
        c.execute(text("CREATE INDEX ix_audit_event_tenant_id ON audit_event (tenant_id)"))
        c.execute(
            text(
                "INSERT INTO prospect (tenant_id, code, label, domicile, base_ccy, synthetic, created_at,"
                " proposal) VALUES ('t', 'OLD-1', 'SYNTHETIC', 'CH', 'CHF', 1, '2026-12-01', '{}')"
            )
        )
    migrate(engine)
    assert later <= set(inspect(engine).get_table_names())
    with engine.connect() as c:
        assert c.execute(text("SELECT code FROM prospect")).scalars().all() == ["OLD-1"]
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []


def test_two_first_requests_at_once_both_get_a_database(tmp_path):
    """The first sign-ins after a restart arrive together; Alembic broke one of them (500)."""
    engines = [create_engine(f"sqlite:///{tmp_path / f'{i}.sqlite'}") for i in range(6)]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(migrate, engines))  # raises if any of them failed
    assert len({head(e) for e in engines}) == 1


def test_sqlite_refuses_a_row_that_points_to_nothing(tmp_path):
    with make_session_factory(f"sqlite:///{tmp_path / 'fk.sqlite'}")() as s, pytest.raises(IntegrityError):
        s.execute(
            text(
                "INSERT INTO crm_activity (tenant_id, contact_id, kind, summary, at, user)"
                " VALUES ('t', 99, 'note', 'SYNTHETIC', '2026-12-25', 'u')"
            )
        )
