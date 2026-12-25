"""SC-11.41: a database moves between SQLite and PostgreSQL without losing or changing a row. SYNTHETIC.

With ``PCE_TEST_POSTGRES`` set, the copy goes through a real PostgreSQL server; without it, through SQLite.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, make_url, select, text

from pce import audit
from pce.copy_database import CopyError, copy
from pce.crm.models import Contact
from pce.db import AuditEvent, AuthSession, Prospect, database_url, make_engine, make_session_factory


@pytest.fixture
def middle(tmp_path) -> str:
    server = os.environ.get("PCE_TEST_POSTGRES")
    if not server:
        return f"sqlite:///{tmp_path / 'middle.sqlite'}"
    name = f"copy_{uuid.uuid4().hex}"
    url = make_url(server).set(drivername="postgresql+pg8000")
    with create_engine(url, isolation_level="AUTOCOMMIT").connect() as c:
        # sorts text by language, as most servers do, not by byte as SQLite does
        c.execute(
            text(f"CREATE DATABASE \"{name}\" TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'en-US'")
        )
    return url.set(database=name).render_as_string(hide_password=False)


def test_there_and_back_keeps_every_row(tmp_path, middle):
    old = f"sqlite:///{tmp_path / 'old.sqlite'}"
    with make_session_factory(old)() as s:
        for i in range(1, 1203):  # more than two statements' worth
            s.add(Prospect(tenant_id="f", code=f"C-{i}", label="SYNTHETIC Zoë 李", proposal={"vat": "8.1"}))
        s.flush()
        s.add(Contact(tenant_id="f", name="SYNTHETIC", owner="ale", prospect_id=7, current_banks=["A", "B"]))
        for sid in ("a1", "B1", "_x", "Z", "é"):
            s.add(
                AuthSession(
                    sid=sid, username="ale", created_at=1.1, last_seen=1798156597.123456, expires_at=2
                )
            )
        audit.record(s, "f", "ale", "test.done", 7, figures=[1, "2.50", None])
        s.commit()
    counts = copy(old, middle)
    assert counts["prospect"] == 1202 and counts["crm_contact"] == counts["audit_event"] == 1
    with make_session_factory(middle)() as s:
        assert audit.verify(s, "f")["ok"] and audit.verify(s, "f")["checked"] == 1  # the seals still match
        p = Prospect(tenant_id="f", code="new", label="SYNTHETIC")
        s.add(p)
        s.commit()
        assert p.id == 1203  # new rows continue after the copied ones
    back = f"sqlite:///{tmp_path / 'back.sqlite'}"
    assert copy(middle, back)["prospect"] == 1203
    with make_session_factory(back)() as s:
        assert s.scalar(select(AuditEvent.detail)) == {"figures": [1, "2.50", None]}


def test_a_database_with_data_is_never_overwritten(tmp_path, middle):
    old = f"sqlite:///{tmp_path / 'old.sqlite'}"
    for url in (old, middle):
        with make_session_factory(url)() as s:
            s.add(Prospect(tenant_id="f", code=url[:5], label="SYNTHETIC"))
            s.commit()
    with pytest.raises(CopyError, match="already holds data"):
        copy(old, middle)
    with make_session_factory(middle)() as s:
        assert len(s.scalars(select(Prospect)).all()) == 1
    with pytest.raises(CopyError, match="same database"):
        copy(old, old)


def test_postgres_addresses_use_our_driver_and_check_certificates(monkeypatch):
    monkeypatch.setenv("PCE_DATABASE_URL", "postgres://u:p@db.example/feelens?sslmode=require")
    assert database_url().drivername == "postgresql+pg8000"
    engine = make_engine(database_url())
    assert "sslmode" not in engine.url.query
    # the plain address that --to and PCE_COPY_TO get
    assert make_engine("postgresql://u:p@db.example/feelens").url.drivername == "postgresql+pg8000"
    with pytest.raises(FileNotFoundError):  # the firm's own authority is really read
        make_engine("postgresql://u:p@db.example/f?sslmode=verify-full&sslrootcert=/nowhere.crt")
    with pytest.raises(ValueError, match="sslmode"):
        make_engine("postgresql://u:p@db.example/f?sslrootcert=/nowhere.crt")
